import asyncio
import base64
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Literal
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app.core.config import settings
from app.core.security import NO_CONNECTION, get_current_user
from app.core.supabase_client import supabase_admin
from app.routes.checks import router as checks_router
from app.routes.documents import router as documents_router
from app.routes.fixes import router as fixes_router
from app.routes.memory import router as memory_router
from app.routes.night import router as night_router
from app.routes.projects import router as projects_router
from app.routes.traces import router as traces_router
from app.routes.voice import router as voice_router
from app.services import trace_store, tracing
from app.services.agent.loop import run_agent
from app.services.agent.team import run_research
from app.services.agent.tools import ToolContext, default_tools
from app.services.chat.conversations import (
    create_conversation,
    get_conversations,
    get_messages,
    save_message,
    user_owns_conversation,
)
from app.services.chat.titles import generate_and_save_title
from app.services.guides.night import run_forever
from app.services.llm.factory import get_router
from app.services.llm.router import AllProvidersFailed, LLMRouter, StreamInterrupted
from app.services.memory.service import recall, remember, with_memories
from app.services.rag.embeddings import Embedder, EmbeddingError, get_embedder
from app.services.rag.retrieval import (
    build_query,
    build_rag_messages,
    retrieve,
    sources_payload,
)
from app.services.usage import get_usage_rows, summarize

logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    """Does the night work beside the web app, if it is switched on."""
    work = None
    if settings.NIGHT_WORK:
        work = asyncio.create_task(run_forever(get_router()))
    yield
    if work:
        work.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await work


app = FastAPI(
    lifespan=lifespan,
    title="Phantom API",
    description="Finds the sentences in guides that a software update made wrong.",
    version="0.1.0",
    # Counted while a request arrives, also before the login is checked. A file comes
    # with a little text around it.
    max_body_size=(settings.MAX_UPLOAD_MB + 1) * 1024 * 1024,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Sources"],  # lets the browser read citations
)
app.include_router(documents_router)
app.include_router(checks_router)
app.include_router(fixes_router)
app.include_router(night_router)
app.include_router(projects_router)
app.include_router(voice_router)
app.include_router(memory_router)
app.include_router(traces_router)


@app.exception_handler(httpx.TransportError)
async def no_connection(request: Request, exc: httpx.TransportError) -> JSONResponse:
    """The database was not reached. As an unknown error, the browser got no readable
    answer, and pages said that Phantom's server is not running."""
    logger.warning("No connection in %s: %r", request.url.path, exc)
    return JSONResponse({"detail": NO_CONNECTION}, status_code=503)


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "phantom-ai-api",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/api/me")
def get_me(user: dict = Depends(get_current_user)):
    user_id = user.get("sub")
    result = (
        supabase_admin.table("profiles")
        .select("*")
        .eq("id", user_id)
        .single()
        .execute()
    )
    return {
        "user_id": user_id,
        "email": user.get("email"),
        "profile": result.data,
    }


@app.get("/api/conversations")
def list_conversations(user: dict = Depends(get_current_user)):
    return get_conversations(user.get("sub"))


@app.post("/api/conversations")
def new_conversation(user: dict = Depends(get_current_user)):
    return create_conversation(user.get("sub"))


@app.get("/api/conversations/{conversation_id}/messages")
def conversation_messages(
    conversation_id: UUID, user: dict = Depends(get_current_user)
):
    _require_ownership(str(conversation_id), user.get("sub"))
    return get_messages(str(conversation_id))


def _require_ownership(conversation_id: str, user_id: str) -> None:
    # 404 (not 403) so we don't reveal which conversation ids exist.
    if not user_owns_conversation(conversation_id, user_id):
        raise HTTPException(status_code=404, detail="Conversation not found")


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str = Field(min_length=1, max_length=20_000)


class ChatRequest(BaseModel):
    conversation_id: UUID
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    # Answer from the user's uploaded documents (RAG), optionally a subset.
    use_documents: bool = False
    # Agent mode: the model may call tools (documents, web, calculator). Streams
    # NDJSON events instead of plain text and takes precedence over use_documents.
    agent: bool = False
    # Research mode: a planner, parallel researchers, a writer and a critic.
    # Takes precedence over agent and use_documents.
    research: bool = False
    document_ids: list[UUID] | None = Field(default=None, max_length=20)


@app.get("/api/usage")
def usage(days: int = Query(30, ge=1, le=90), user: dict = Depends(get_current_user)):
    """Aggregated LLM usage (tokens, latency, fallbacks) for the current user."""
    return {"days": days, **summarize(get_usage_rows(user.get("sub"), days))}


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    user: dict = Depends(get_current_user),
    router: LLMRouter = Depends(get_router),
    embedder: Embedder = Depends(get_embedder),
):
    """
    Streaming chat endpoint. The router picks a model and falls back to
    another provider if the first fails before producing text. The user's
    message and the full reply are saved, and -- on the first message of a
    conversation -- a title is generated in the background. All of that also
    happens if the browser leaves before the end.
    """
    user_id, conversation_id = user.get("sub"), str(request.conversation_id)
    await asyncio.to_thread(_require_ownership, conversation_id, user_id)

    last_user_message = request.messages[-1]
    if last_user_message.role != "user":
        raise HTTPException(
            status_code=422, detail="The last message must be from the user"
        )

    is_first_message = len(request.messages) == 1
    trace = tracing.start_trace(
        user_id,
        conversation_id,
        "research"
        if request.research
        else "agent"
        if request.agent
        else "rag"
        if request.use_documents
        else "chat",
        last_user_message.content,
    )
    if request.agent or request.research:
        return await _agent_chat(
            request,
            user_id,
            router,
            embedder,
            is_first_message,
            trace,
        )
    # Only role/content go to the LLM -- drops ids/timestamps the UI sends back.
    llm_messages = [m.model_dump() for m in request.messages]

    route_options: dict = {
        "user_id": user_id,
        "conversation_id": conversation_id,
    }
    sources: list[dict] = []
    # Recalling memories and searching documents are independent: run them
    # side by side (the traces showed recall adding ~0.6 s after retrieval).
    memories_task = asyncio.create_task(
        recall(user_id, last_user_message.content, embedder)
    )
    if request.use_documents:
        try:
            hits = await retrieve(
                user_id,
                build_query(llm_messages),
                embedder,
                settings.RAG_TOP_K,
                [str(d) for d in request.document_ids]
                if request.document_ids
                else None,
            )
        except EmbeddingError:
            memories_task.cancel()
            _end_trace(trace, "document search unavailable")
            raise HTTPException(
                status_code=503,
                detail="Document search is unavailable right now. Please try again.",
            ) from None
        llm_messages = build_rag_messages(llm_messages, hits)
        sources = sources_payload(hits)
        route_options["tier"] = "smart"  # grounded answers deserve the better model

    llm_messages = with_memories(llm_messages, await memories_task)

    stream = router.stream_chat(llm_messages, **route_options)
    # Pull the first chunk now so "every provider is down" becomes a real 503
    # instead of a 200 with an empty body.
    try:
        first_chunk = await anext(stream)
    except AllProvidersFailed:
        _end_trace(trace, "all providers failed")
        raise HTTPException(
            status_code=503,
            detail="AI providers are unavailable right now. Please try again shortly.",
        ) from None

    await asyncio.to_thread(
        save_message, conversation_id, "user", last_user_message.content
    )

    state: dict = {"error": None}

    async def event_stream():
        full_response = first_chunk
        yield first_chunk
        try:
            async for chunk in stream:
                full_response += chunk
                yield chunk
        except StreamInterrupted:
            state["error"] = "stream interrupted"
            note = "\n\n_[Response interrupted -- please try again.]_"
            full_response += note
            yield note
        await asyncio.to_thread(
            save_message,
            conversation_id,
            "assistant",
            full_response,
            **({"sources": sources} if sources else {}),
        )
        state["saved"] = True

    headers = {}
    if sources:
        # Sent before the body, so the UI can show citations while text streams.
        headers["X-Sources"] = base64.b64encode(json.dumps(sources).encode()).decode()
    return _answer(
        _traced(event_stream(), trace, state),
        _afterwards(
            state,
            conversation_id,
            last_user_message.content,
            user_id,
            router,
            embedder,
            is_first_message,
        ),
        media_type="text/plain",
        headers=headers,
    )


def _afterwards(
    state: dict,
    conversation_id: str,
    text: str,
    user_id: str,
    router: LLMRouter,
    embedder: Embedder,
    is_first_message: bool,
) -> Callable[[], Awaitable[None]]:
    """What a saved answer leads to: a title for a new chat, and new memories."""

    async def run() -> None:
        if not state.get("saved"):
            return
        if is_first_message:
            await generate_and_save_title(conversation_id, text, user_id)
        await remember(user_id, conversation_id, text, router, embedder)

    return run


_answers: set[asyncio.Task] = set()


def _answer(
    pieces: AsyncIterator[str], afterwards: Callable[[], Awaitable[None]], **options
) -> StreamingResponse:
    """Sends an answer while it is being written. The writing does not belong to the
    connection: if the browser leaves, it goes on, and the answer is saved."""
    queue: asyncio.Queue[str | Exception | None] = asyncio.Queue()

    async def write() -> None:
        try:
            async for piece in pieces:
                queue.put_nowait(piece)
        except Exception as exc:
            logger.warning("An answer stopped early", exc_info=True)
            queue.put_nowait(exc)
            return
        finally:
            queue.put_nowait(None)
        try:
            await afterwards()
        except Exception:
            logger.warning("The work after an answer failed", exc_info=True)

    async def send() -> AsyncIterator[str]:
        while (piece := await queue.get()) is not None:
            if isinstance(piece, Exception):
                raise piece
            yield piece

    task = asyncio.create_task(write())
    _answers.add(task)  # keep a reference so it isn't garbage-collected
    task.add_done_callback(_answers.discard)
    return StreamingResponse(
        send(), background=BackgroundTask(asyncio.wait, [task]), **options
    )


def _end_trace(trace, error: str | None = None) -> None:
    """Closes the request trace and saves it in the background."""
    trace_store.submit(tracing.finish(trace, "error" if error else "ok", error))


async def _traced(stream, trace, state: dict):
    """Passes a response stream through and always closes the trace, even if the
    server stops or the stream fails part-way."""
    try:
        async for piece in stream:
            yield piece
    except BaseException:
        state["error"] = state["error"] or "request aborted"
        raise
    finally:
        _end_trace(trace, state["error"])


def _ndjson(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


async def _agent_chat(
    request: ChatRequest,
    user_id: str,
    router: LLMRouter,
    embedder: Embedder,
    is_first_message: bool,
    trace,
):
    """Runs the tool-using agent and streams its steps as NDJSON events."""
    conversation_id = str(request.conversation_id)
    user_text = request.messages[-1].content
    messages = [m.model_dump() for m in request.messages]
    messages = with_memories(messages, await recall(user_id, user_text, embedder))
    shared = {
        "router": router,
        "tools": default_tools(),
        "ctx": ToolContext(user_id, embedder, settings.RAG_TOP_K),
        "conversation_id": conversation_id,
        "tool_timeout_s": settings.AGENT_TOOL_TIMEOUT_S,
    }
    if request.research:
        events = run_research(
            messages,
            max_questions=settings.RESEARCH_MAX_QUESTIONS,
            max_steps_per_researcher=settings.RESEARCH_MAX_STEPS,
            concurrency=settings.RESEARCH_CONCURRENCY,
            **shared,
        )
    else:
        events = run_agent(messages, max_steps=settings.AGENT_MAX_STEPS, **shared)
    first = await anext(events)
    if first["type"] == "error":
        _end_trace(trace, first["message"])
        raise HTTPException(status_code=503, detail=first["message"])

    await asyncio.to_thread(save_message, conversation_id, "user", user_text)

    state: dict = {"error": None}

    async def stream():
        answer = ""
        done: dict | None = None
        yield _ndjson(first)
        async for event in events:
            if event["type"] == "token":
                answer += event["text"]
            elif event["type"] == "done":
                done = event
            elif event["type"] == "error":
                state["error"] = event["message"]
            yield _ndjson(event)
        if done is None:
            state["error"] = state["error"] or "no answer"
        if done is not None:
            trace = done["trace"]
            if isinstance(trace, list):  # agent mode: keep only steps that used a tool
                trace = [step for step in trace if step.get("tool")]
            await asyncio.to_thread(
                save_message,
                conversation_id,
                "assistant",
                answer,
                **({"sources": done["sources"]} if done["sources"] else {}),
                **({"trace": trace} if trace else {}),
            )
            state["saved"] = True

    return _answer(
        _traced(stream(), trace, state),
        _afterwards(
            state,
            conversation_id,
            user_text,
            user_id,
            router,
            embedder,
            is_first_message,
        ),
        media_type="application/x-ndjson",
    )
