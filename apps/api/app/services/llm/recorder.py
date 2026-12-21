import asyncio
import logging

from app.core.supabase_client import supabase_admin
from app.services.llm.router import RequestLog

logger = logging.getLogger(__name__)


class SupabaseRecorder:
    """Writes one row per provider attempt to `llm_requests`.

    Best-effort: logging must never break a chat, so failures (for example the
    table not being migrated yet) are logged and swallowed.
    """

    async def record(self, log: RequestLog) -> None:
        try:
            await asyncio.to_thread(
                lambda: (
                    supabase_admin.table("llm_requests").insert(log.to_row()).execute()
                )
            )
        except Exception:
            logger.warning("Could not record LLM request", exc_info=True)
