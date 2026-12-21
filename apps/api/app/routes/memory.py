from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.security import get_current_user
from app.services.memory import store

router = APIRouter(prefix="/api/memory", tags=["memory"])


class MemorySettings(BaseModel):
    enabled: bool


@router.get("")
def my_memory(user: dict = Depends(get_current_user)):
    user_id = user["sub"]
    return {
        "enabled": store.is_enabled(user_id),
        "memories": store.list_memories(user_id),
    }


@router.put("/settings")
def update_settings(body: MemorySettings, user: dict = Depends(get_current_user)):
    store.set_enabled(user["sub"], body.enabled)
    return {"enabled": body.enabled}


@router.delete("", status_code=204)
def forget_everything(user: dict = Depends(get_current_user)):
    store.delete_all(user["sub"])


@router.delete("/{memory_id}", status_code=204)
def forget_one(memory_id: UUID, user: dict = Depends(get_current_user)):
    # 404 (not 403) for someone else's memory, so ids can't be probed.
    if not store.delete_memory(str(memory_id), user["sub"]):
        raise HTTPException(status_code=404, detail="Memory not found")
