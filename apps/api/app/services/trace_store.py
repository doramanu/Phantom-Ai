"""Saving and reading traces (service-role client: every function takes and
filters on user_id). Saving is best-effort and never raises."""

import asyncio
import logging

from app.core.config import settings
from app.core.supabase_client import supabase_admin

logger = logging.getLogger(__name__)

SUMMARY_COLUMNS = (
    "id, conversation_id, kind, status, error, input_preview, duration_ms, "
    "span_count, llm_calls, created_at"
)
_pending: set[asyncio.Task] = set()


def insert_trace(row: dict) -> None:
    supabase_admin.table("traces").insert(row).execute()


def prune(user_id: str, keep: int) -> None:
    """Keeps only the user's newest `keep` traces (free-tier storage is small)."""
    old = (
        supabase_admin.table("traces")
        .select("id")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .range(keep, keep + 500)
        .execute()
        .data
    )
    if old:
        supabase_admin.table("traces").delete().eq("user_id", user_id).in_(
            "id", [r["id"] for r in old]
        ).execute()


def list_traces(user_id: str, limit: int = 50) -> list[dict]:
    return (
        supabase_admin.table("traces")
        .select(SUMMARY_COLUMNS)
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )


def get_trace(user_id: str, trace_id: str) -> dict | None:
    rows = (
        supabase_admin.table("traces")
        .select(f"{SUMMARY_COLUMNS}, spans")
        .eq("user_id", user_id)
        .eq("id", trace_id)
        .execute()
        .data
    )
    return rows[0] if rows else None


async def _save(row: dict) -> None:
    try:
        await asyncio.to_thread(insert_trace, row)
        await asyncio.to_thread(prune, row["user_id"], settings.TRACE_MAX_PER_USER)
    except Exception:
        logger.warning("Could not save trace", exc_info=True)


def submit(row: dict | None) -> None:
    """Saves a finished trace in the background (fire and forget)."""
    if row is None or not settings.TRACING_ENABLED:
        return
    task = asyncio.create_task(_save(row))
    _pending.add(task)  # hold a reference so it isn't garbage-collected
    task.add_done_callback(_pending.discard)
