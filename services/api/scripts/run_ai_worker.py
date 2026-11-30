import argparse
import asyncio
import os
import socket
from uuid import UUID

from app.ai.jobs import AIJobWorker
from app.ai.groq import GroqConversationBackend
from app.core.config import get_settings
from app.db.session import SessionFactory


async def run(tenant_id: UUID, *, once: bool, poll_seconds: float) -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    settings = get_settings()
    backend = GroqConversationBackend(settings) if settings.groq_enabled else None
    worker = AIJobWorker(
        SessionFactory, tenant_id=tenant_id, worker_id=worker_id, backend=backend
    )
    while True:
        processed = await worker.process_once()
        if once:
            return
        if not processed:
            await asyncio.sleep(poll_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one tenant-scoped AI draft worker")
    parser.add_argument("--tenant-id", type=UUID, required=True)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    args = parser.parse_args()
    if not 0.5 <= args.poll_seconds <= 60:
        parser.error("--poll-seconds must be between 0.5 and 60")
    asyncio.run(run(args.tenant_id, once=args.once, poll_seconds=args.poll_seconds))


if __name__ == "__main__":
    main()
