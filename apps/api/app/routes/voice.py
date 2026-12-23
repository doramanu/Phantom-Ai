"""Spoken questions about the report. The browser turns speech into text and back, so
no recording ever reaches this server."""

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.security import get_current_user
from app.services.guides.spoken import answer

router = APIRouter(tags=["voice"])


class Item(BaseModel):
    job_id: UUID
    statement_id: UUID


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    item: Item | None = None  # the problem that the last answer was about


@router.post("/api/voice")
def ask(body: Question, user: dict = Depends(get_current_user)):
    """Only reads. Nothing can be approved or changed here."""
    item = body.item.model_dump(mode="json") if body.item else None
    return answer(body.question, item, user["sub"])
