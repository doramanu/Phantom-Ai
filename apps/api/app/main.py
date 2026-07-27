from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.core.config import settings
from app.core.security import get_current_user
from app.core.supabase_client import supabase_admin
from app.services.llm.groq_provider import GroqProvider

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


class ChatRequest(BaseModel):
    messages: list[dict]


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    user: dict = Depends(get_current_user),
):
    """
    Protected streaming chat endpoint. Takes a list of {role, content}
    messages and streams back the AI response chunk by chunk using
    Server-Sent Events style plain text streaming. Currently wired to
    Groq -- swapping to Gemini or any future provider is a one-line
    change here, thanks to the LLMProvider interface.
    """
    provider = GroqProvider()

    async def event_stream():
        async for chunk in provider.stream_chat(request.messages):
            yield chunk

    return StreamingResponse(event_stream(), media_type="text/plain")
