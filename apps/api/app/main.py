import base64
import json
from typing import Literal
from uuid import UUID

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import get_current_user
from app.core.supabase_client import supabase_admin
from app.routes.documents import router as documents_router
from app.services.chat.conversations import (
    create_conversation,
    get_conversations,
    get_messages,
    save_message,
    user_owns_conversation,
)
from app.services.chat.titles import generate_and_save_title
from app.services.llm.factory import get_router
from app.services.llm.router import AllProvidersFailed, LLMRouter, StreamInterrupted
from app.services.rag.embeddings import Embedder, EmbeddingError, get_embedder
from app.services.rag.retrieval import (
    build_query,
    build_rag_messages,
    retrieve,
    sources_payload,
)
from app.services.usage import get_usage_rows, summarize

app = FastAPI(
    title="Phantom AI API",
    description="Backend API for Phantom AI",
    version="0.1.0",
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


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "phantom-ai-api",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/api/me")
async def get_me(user: dict = Depends(get_current_user)):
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
async def list_conversations(user: dict = Depends(get_current_user)):
    return get_conversations(user.get("sub"))


@app.post("/api/conversations")
async def new_conversation(user: dict = Depends(get_current_user)):
    return create_conversation(user.get("sub"))


@app.get("/api/conversations/{conversation_id}/messages")
async def conversation_messages(
    conversation_id: str, user: dict = Depends(get_current_user)
):
    _require_ownership(conversation_id, user.get("sub"))
    return get_messages(conversation_id)


def _require_ownership(conversation_id: str, user_id: str) -> None:
    # 404 (not 403) so we don't reveal which conversation ids exist.
    if not user_owns_conversation(conversation_id, user_id):
        raise HTTPException(status_code=404, detail="Conversation not found")


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str = Field(min_length=1, max_length=20_000)


class ChatRequest(BaseModel):
    conversation_id: str
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    # Answer from the user's uploaded documents (RAG), optionally a subset.
    use_documents: bool = False
    document_ids: list[UUID] | None = Field(default=None, max_length=20)


@app.get("/api/usage")
async def usage(
    days: int = Query(30, ge=1, le=90), user: dict = Depends(get_current_user)
):
    """Aggregated LLM usage (tokens, latency, fallbacks) for the current user."""
    return {"days": days, **summarize(get_usage_rows(user.get("sub"), days))}


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    router: LLMRouter = Depends(get_router),
    embedder: Embedder = Depends(get_embedder),
):
    """
    Streaming chat endpoint. The router picks a model and falls back to
    another provider if the first fails before producing text. The user's
    message and the full reply are saved, and -- on the first message of a
    conversation -- a title is generated in the background.
    """
    user_id = user.get("sub")
    _require_ownership(request.conversation_id, user_id)

    last_user_message = request.messages[-1]
    if last_user_message.role != "user":
        raise HTTPException(
            status_code=422, detail="The last message must be from the user"
        )

    is_first_message = len(request.messages) == 1
    # Only role/content go to the LLM -- drops ids/timestamps the UI sends back.
    llm_messages = [m.model_dump() for m in request.messages]

    route_options: dict = {
        "user_id": user_id,
        "conversation_id": request.conversation_id,
    }
    sources: list[dict] = []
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
            raise HTTPException(
                status_code=503,
                detail="Document search is unavailable right now. Please try again.",
            ) from None
        llm_messages = build_rag_messages(llm_messages, hits)
        sources = sources_payload(hits)
        route_options["tier"] = "smart"  # grounded answers deserve the better model

    stream = router.stream_chat(llm_messages, **route_options)
    # Pull the first chunk now so "every provider is down" becomes a real 503
    # instead of a 200 with an empty body.
    try:
        first_chunk = await anext(stream)
    except AllProvidersFailed:
        raise HTTPException(
            status_code=503,
            detail="AI providers are unavailable right now. Please try again shortly.",
        ) from None

    save_message(request.conversation_id, "user", last_user_message.content)

    async def event_stream():
        full_response = first_chunk
        yield first_chunk
        try:
            async for chunk in stream:
                full_response += chunk
                yield chunk
        except StreamInterrupted:
            note = "\n\n_[Response interrupted -- please try again.]_"
            full_response += note
            yield note
        save_message(
            request.conversation_id,
            "assistant",
            full_response,
            **({"sources": sources} if sources else {}),
        )

        if is_first_message:
            background_tasks.add_task(
                generate_and_save_title,
                request.conversation_id,
                last_user_message.content,
                user_id,
            )

    headers = {}
    if sources:
        # Sent before the body, so the UI can show citations while text streams.
        headers["X-Sources"] = base64.b64encode(json.dumps(sources).encode()).decode()
    return StreamingResponse(event_stream(), media_type="text/plain", headers=headers)
