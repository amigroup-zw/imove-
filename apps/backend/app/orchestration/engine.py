"""Durable orchestration engine (document 08 §2).

Lease-based workers claim `workflow_runs` with `FOR UPDATE SKIP LOCKED`; only the
lease holder processes a run. Each `process` call advances exactly one step in a
single transaction (DB writes + events + outbox), so a crash resumes cleanly.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import models
from app.config import settings
from app.events import EventStore
from app.tools.gateway import ToolGateway


class OrchestrationEngine:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        event_store: EventStore,
        tool_gateway: ToolGateway,
    ) -> None:
        self.session_factory = session_factory
        self.store = event_store
        self.gateway = tool_gateway

    async def claim_due_run(self, worker_id: str) -> models.WorkflowRun | None:
        """Claim the next runnable workflow. Returns a detached copy or None."""
        now = datetime.now(timezone.utc)
        async with self.session_factory() as session:
            stmt = (
                select(models.WorkflowRun)
                .where(
                    models.WorkflowRun.status == "running",
                    or_(
                        models.WorkflowRun.next_run_at.is_(None),
                        models.WorkflowRun.next_run_at <= now,
                    ),
                    or_(
                        models.WorkflowRun.lease_until.is_(None),
                        models.WorkflowRun.lease_until <= now,
                    ),
                )
                .order_by(models.WorkflowRun.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            run = (await session.execute(stmt)).scalars().first()
            if run is None:
                return None
            run.lease_owner = worker_id
            run.lease_until = now + timedelta(seconds=settings.worker_lease_seconds)
            run.next_run_at = None
            await session.commit()
            await session.refresh(run)
            return run

    async def process(self, run_id: uuid.UUID, worker_id: str) -> None:
        """Advance one step of the run, atomically."""
        from app.orchestration.pipeline import handle_step

        async with self.session_factory() as session:
            run = (
                await session.execute(
                    select(models.WorkflowRun)
                    .where(models.WorkflowRun.id == run_id)
                    .with_for_update()
                )
            ).scalars().one_or_none()
            if run is None or run.lease_owner != worker_id or run.status != "running":
                return  # lost lease or already handled

            await handle_step(session, run, engine=self)
            await session.commit()

    async def enqueue(self, mission_id: uuid.UUID, kind: str, initial_state: dict) -> models.WorkflowRun:
        """Create a workflow run for a mission."""
        async with self.session_factory() as session:
            run = models.WorkflowRun(
                mission_id=mission_id,
                kind=kind,
                state=initial_state,
                status="running",
            )
            session.add(run)
            await session.commit()
            await session.refresh(run)
            return run
