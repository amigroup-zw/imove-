"""Background worker entry point.

Runs the durable orchestration loop: claim due workflow runs, advance them one
step, repeat. Also drains the outbox so events appended by the worker are
delivered to subscribers. Lease-based concurrency means multiple workers are safe
(`FOR UPDATE SKIP LOCKED`).

Run: `python -m app.worker`
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket

from app.db import SessionLocal, engine as db_engine
from app.events import EventStore, StreamHub
from app.orchestration.engine import OrchestrationEngine
from app.tools.gateway import ToolGateway


def _worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}"


async def main() -> None:
    hub = StreamHub()
    store = EventStore(SessionLocal)
    gateway = ToolGateway()
    orch = OrchestrationEngine(SessionLocal, store, gateway)
    worker_id = _worker_id()
    print(f"[imove] worker {worker_id} started.")

    try:
        while True:
            try:
                run = await orch.claim_due_run(worker_id)
                if run is not None:
                    await orch.process(run.id, worker_id)
                else:
                    await store.drain_outbox(hub)
                    await asyncio.sleep(0.2)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - transient errors are retried
                print(f"[imove] worker error: {exc}")
                await asyncio.sleep(0.5)
    finally:
        await db_engine.dispose()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
