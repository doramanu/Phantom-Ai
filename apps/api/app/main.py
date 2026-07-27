from fastapi import FastAPI, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.core.config import settings
from app.core.security import get_current_user
from app.core.supabase_client import supabase_admin
from app.services.llm.groq_provider import GroqProvider
from app.services.chat.conversations import (
    create_conversation,
    get_conversations,
    get_messages,
    save_message,
)
from app.services.chat.titles import generate_and_save_title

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
)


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
    return get_messages(conversation_id)


class ChatRequest(BaseModel):
    conversation_id: str
    messages: list[dict]


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
):
    """
    Streaming chat endpoint. Saves the user's message, streams back the
    AI response, saves the complete response, and -- if this was the
    first message in the conversation -- kicks off background title
    generation without blocking the response.
    """
    provider = GroqProvider()

    is_first_message = len(request.messages) == 1
    last_user_message = request.messages[-1]
    save_message(request.conversation_id, "user", last_user_message["content"])

    async def event_stream():
        full_response = ""
        async for chunk in provider.stream_chat(request.messages):
            full_response += chunk
            yield chunk
        save_message(request.conversation_id, "assistant", full_response)

        if is_first_message:
            background_tasks.add_task(
                generate_and_save_title,
                request.conversation_id,
                last_user_message["content"],
            )

    return StreamingResponse(event_stream(), media_type="text/plain")
