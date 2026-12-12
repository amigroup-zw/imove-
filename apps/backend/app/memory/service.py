"""Persistent memory (document 01 §6, document 04 §9).

Records are never hard-updated: corrections insert a new row superseding the old;
deletion marks the record deleted. Each change is a durable event.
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


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def create_record(
    session: AsyncSession,
    store: EventStore,
    *,
    org_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    kind: str,
    content: str,
    confidence: float = 1.0,
    provenance: dict | None = None,
) -> models.MemoryRecord:
    rec = models.MemoryRecord(
        org_id=org_id,
        user_id=user_id,
        kind=kind,
        content=content,
        confidence=confidence,
        provenance=provenance,
        status="active",
    )
    session.add(rec)
    await session.flush()

    event = build_event(
        "memory.record.created",
        aggregate=Aggregate(type="memory", id=rec.id, version=1),
        actor=Actor(type="system"),
        correlation_id=org_id or user_id or rec.id,
        payload={"memory_id": str(rec.id), "kind": kind, "confidence": confidence},
    )
    await store.append([event], session=session, commit=False)
    return rec


async def correct_record(
    session: AsyncSession,
    store: EventStore,
    *,
    record_id: uuid.UUID,
    content: str,
    confidence: float | None = None,
) -> models.MemoryRecord:
    original = await session.get(models.MemoryRecord, record_id)
    if original is None:
        raise ValueError("record not found")

    corrected = models.MemoryRecord(
        org_id=original.org_id,
        user_id=original.user_id,
        kind=original.kind,
        content=content,
        confidence=confidence if confidence is not None else original.confidence,
        provenance=original.provenance,
        status="active",
        supersedes_id=original.id,
    )
    original.status = "superseded"
    session.add(corrected)
    await session.flush()

    event = build_event(
        "memory.record.corrected",
        aggregate=Aggregate(type="memory", id=corrected.id, version=1),
        actor=Actor(type="system"),
        correlation_id=original.org_id or original.user_id or corrected.id,
        payload={"memory_id": str(corrected.id), "supersedes_id": str(original.id)},
    )
    await store.append([event], session=session, commit=False)
    return corrected


async def delete_record(
    session: AsyncSession,
    store: EventStore,
    *,
    record_id: uuid.UUID,
) -> models.MemoryRecord:
    rec = await session.get(models.MemoryRecord, record_id)
    if rec is None:
        raise ValueError("record not found")
    rec.status = "deleted"
    rec.updated_at = _now()

    event = build_event(
        "memory.record.deleted",
        aggregate=Aggregate(type="memory", id=rec.id, version=2),
        actor=Actor(type="system"),
        correlation_id=rec.org_id or rec.user_id or rec.id,
        payload={"memory_id": str(rec.id)},
    )
    await store.append([event], session=session, commit=False)
    return rec
