from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.security import get_current_user
from app.core.supabase_client import supabase_admin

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
    Protected route. Fetches the authenticated user's profile row from
    the database, rather than just returning raw JWT claims -- this is
    the real pattern we will reuse for every future protected route.
    """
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
