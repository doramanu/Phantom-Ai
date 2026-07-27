from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.security import get_current_user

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
    """
    Protected route -- only reachable with a valid Supabase JWT.
    Returns the authenticated user's ID and email straight from the token.
    """
    return {
        "user_id": user.get("sub"),
        "email": user.get("email"),
    }
