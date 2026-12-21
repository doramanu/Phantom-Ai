from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_user
from app.services import trace_store

router = APIRouter(prefix="/api/traces", tags=["traces"])


@router.get("")
def my_traces(
    limit: int = Query(50, ge=1, le=100), user: dict = Depends(get_current_user)
):
    return {"traces": trace_store.list_traces(user["sub"], limit)}


@router.get("/{trace_id}")
def one_trace(trace_id: UUID, user: dict = Depends(get_current_user)):
    # 404 (not 403) for someone else's trace, so ids can't be probed.
    trace = trace_store.get_trace(user["sub"], str(trace_id))
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    return trace
