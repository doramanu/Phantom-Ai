"""Does the night work once and stops, without the web app:

    uv run python -m app.worker

With NIGHT_WORK=true the web app does the same by itself while it is running. Both can
run at once: the database gives each job to one of them."""

import asyncio
import logging

from app.services.guides.night import run_once
from app.services.llm.factory import get_router


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs full addresses
    count = await run_once(get_router())
    print(f"Worked on {count} {'job' if count == 1 else 'jobs'}.")


if __name__ == "__main__":
    asyncio.run(main())
