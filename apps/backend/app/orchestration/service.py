"""Mission service helpers used by the API layer.

These operate at the API boundary (human-initiated transitions) rather than
inside the pipeline. They share the same state-machine rules and event emission.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.events import EventStore
from app.events.envelope import Actor, Aggregate
from app.events.registry import build_event
from app.orchestration.machine import assert_transition_mission


async def transition_mission(
    session: AsyncSession,
    store: EventStore,
    mission: models.Mission,
    target: str,
    *,
    actor: Actor,
    reason: str | None = None,
) -> None:
    """Transition a mission and append the status-changed event (caller commits)."""
    old = mission.status
    assert_transition_mission(old, target)
    mission.version += 1
    mission.status = target
    mission.updated_at = datetime.now(timezone.utc)
    event = build_event(
        "mission.status.changed",
        aggregate=Aggregate(type="mission", id=mission.id, version=mission.version),
        actor=actor,
        correlation_id=mission.id,
        payload={"from": old, "to": target, "reason": reason},
    )
    await store.append([event], session=session, commit=False)


async def task_records_from_db(session: AsyncSession, mission_id: uuid.UUID) -> list[dict]:
    """Reconstruct the ordered task plan (with dependencies) from persisted rows."""
    tasks = (
        await session.execute(
            select(models.MissionTask)
            .where(models.MissionTask.mission_id == mission_id)
            .order_by(models.MissionTask.order)
        )
    ).scalars().all()

    by_id = {t.id: t for t in tasks}
    records: list[dict] = []
    for index, task in enumerate(tasks):
        deps = (
            await session.execute(
                select(models.TaskDependency).where(models.TaskDependency.task_id == task.id)
            )
        ).scalars().all()
        dep_indices = []
        for dep in deps:
            for i, other in enumerate(tasks):
                if other.id == dep.depends_on_task_id:
                    dep_indices.append(i)
                    break
        records.append(
            {
                "id": str(task.id),
                "index": index,
                "depends_on": dep_indices,
                "requires": task.required_specialization,
            }
        )
    return records
