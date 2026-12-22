"""Approving, rejecting and downloading agent actions; the user's notes."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.core.security import get_current_user
from app.services.actions import store
from app.services.actions.tools import ActionTool, action_tools
from app.services.agent.tools import ToolError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["actions"])

EXPIRES_AFTER = timedelta(hours=24)
# Every action is a quick database write or file build. One still "executing"
# after this long was interrupted.
STUCK_AFTER = timedelta(minutes=2)
# We cannot tell whether the change happened, so say that instead of guessing.
OUTCOME_UNKNOWN = {
    "error": "This was interrupted, so it may or may not have happened. "
    "Check before asking again.",
    "outcome_unknown": True,
}


def _not_found() -> HTTPException:
    # 404 for someone else's rows too, so ids can't be probed.
    return HTTPException(status_code=404, detail="Not found")


@router.get("/actions")
def my_actions(
    conversation_id: str | None = Query(None, max_length=64),
    user: dict = Depends(get_current_user),
):
    store.close_stuck(user["sub"], datetime.now(UTC) - STUCK_AFTER, OUTCOME_UNKNOWN)
    return {"actions": store.list_actions(user["sub"], conversation_id)}


@router.post("/actions/{action_id}/approve")
def approve(action_id: UUID, user: dict = Depends(get_current_user)):
    user_id = user["sub"]
    action = store.get_action(user_id, str(action_id))
    if action is None:
        raise _not_found()
    if datetime.now(UTC) - datetime.fromisoformat(action["created_at"]) > EXPIRES_AFTER:
        store.claim_pending(user_id, str(action_id), "rejected")
        raise HTTPException(status_code=409, detail="This request expired.")

    claimed = store.claim_pending(user_id, str(action_id), "executing")
    if claimed is None:
        raise HTTPException(status_code=409, detail="This was already decided.")

    tool = action_tools().get(claimed["tool"])
    try:
        if not isinstance(tool, ActionTool):
            raise ToolError("Unknown action.")
        # Validate again: the stored row is what runs, and it must still be sane.
        result = tool.execute(
            {**claimed["args"], **tool.validate(claimed["args"])}, user_id
        )
        status = "executed"
    except ToolError as exc:
        status, result = "failed", {"error": str(exc)}
    except Exception:
        logger.exception("Action %s failed", claimed["tool"])
        # An unexpected crash can come after the write already happened.
        status, result = "failed", OUTCOME_UNKNOWN
    store.finish_action(user_id, str(action_id), status, result)
    return {**claimed, "status": status, "result": result}


@router.post("/actions/{action_id}/reject")
def reject(action_id: UUID, user: dict = Depends(get_current_user)):
    if store.get_action(user["sub"], str(action_id)) is None:
        raise _not_found()
    claimed = store.claim_pending(user["sub"], str(action_id), "rejected")
    if claimed is None:
        raise HTTPException(status_code=409, detail="This was already decided.")
    return claimed


@router.get("/actions/{action_id}/download")
def download(action_id: UUID, user: dict = Depends(get_current_user)):
    action = store.get_action(user["sub"], str(action_id))
    result = (action or {}).get("result") or {}
    if not action or action["status"] != "executed" or "content" not in result:
        raise _not_found()
    return Response(
        content=result["content"],
        media_type=result["media_type"],
        headers={"Content-Disposition": f'attachment; filename="{result["filename"]}"'},
    )


@router.get("/notes")
def my_notes(user: dict = Depends(get_current_user)):
    return {"notes": store.list_notes(user["sub"])}


@router.delete("/notes/{note_id}", status_code=204)
def remove_note(note_id: UUID, user: dict = Depends(get_current_user)):
    if not store.delete_note(user["sub"], str(note_id)):
        raise _not_found()
