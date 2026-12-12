"""Event store: append-only persistence + transactional outbox.

Events are written to `events` together with `outbox` rows in a single
transaction (atomicity). The outbox is then drained by a dispatcher that
publishes to the StreamHub (and later, to other transports). This keeps event
delivery durable and at-least-once, with idempotent consumers (document 05).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import models
from app.events.envelope import Event
from app.events.hub import StreamHub


def _to_row(event: Event) -> models.Event:
    return models.Event(
        id=event.id,
        type=event.type,
        version=event.version,
        aggregate_type=event.aggregate.type,
        aggregate_id=event.aggregate.id,
        aggregate_version=event.aggregate.version,
        correlation_id=event.correlation_id,
        causation_id=event.causation_id,
        actor_type=event.actor.type,
        actor_id=event.actor.id,
        payload=event.payload,
        occurred_at=event.occurred_at,
    )


def _from_row(row: models.Event) -> Event:
    from app.events.envelope import Actor, Aggregate

    return Event(
        id=row.id,
        type=row.type,
        version=row.version,
        occurred_at=row.occurred_at,
        correlation_id=row.correlation_id,
        causation_id=row.causation_id,
        actor=Actor(type=row.actor_type, id=row.actor_id),
        aggregate=Aggregate(type=row.aggregate_type, id=row.aggregate_id, version=row.aggregate_version),
        payload=row.payload,
        seq=row.seq,
    )


class EventStore:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    # ------------------------------------------------------------------ #
    # Append
    # ------------------------------------------------------------------ #

    async def append(
        self,
        events: list[Event],
        *,
        session: AsyncSession | None = None,
        commit: bool = True,
    ) -> list[Event]:
        """Persist events + outbox rows atomically; return events with `seq` set.

        If `session` is provided, the caller owns the transaction (append joins
        it and does NOT commit unless `commit=True`). Otherwise a session is
        created and committed here.
        """
        owns = session is None
        if session is None:
            session = self._session_factory()

        try:
            rows = [_to_row(e) for e in events]

            # Assign global seq explicitly (portable across Postgres + SQLite).
            max_seq = (await session.execute(select(func.max(models.Event.seq)))).scalar() or 0
            for i, row in enumerate(rows, start=1):
                row.seq = max_seq + i

            session.add_all(rows)
            await session.flush()

            for row in rows:
                session.add(models.Outbox(event_id=row.id))

            if commit:
                await session.commit()

            for event, row in zip(events, rows):
                event.seq = row.seq
            return events
        finally:
            if owns:
                await session.close()

    # ------------------------------------------------------------------ #
    # Outbox draining
    # ------------------------------------------------------------------ #

    async def drain_outbox(
        self,
        hub: StreamHub,
        *,
        batch_size: int = 100,
        now: datetime | None = None,
    ) -> int:
        """Claim pending outbox rows, publish their events, mark dispatched.

        Returns the number of events dispatched. Idempotent: publishing the same
        event twice is harmless because consumers key on event id.
        """
        now = now or datetime.utcnow()
        dispatched = 0

        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(models.Outbox)
                        .where(models.Outbox.dispatched_at.is_(None))
                        .order_by(models.Outbox.created_at)
                        .limit(batch_size)
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )

            if not rows:
                return 0

            event_ids = [r.event_id for r in rows]
            event_rows = (
                (
                    await session.execute(
                        select(models.Event).where(models.Event.id.in_(event_ids))
                    )
                )
                .scalars()
                .all()
            )
            by_id = {r.id: r for r in event_rows}

            for outbox_row in rows:
                event_row = by_id.get(outbox_row.event_id)
                if event_row is None:
                    # Event vanished (should not happen with FK); mark dispatched to avoid loop.
                    outbox_row.dispatched_at = now
                    outbox_row.attempts += 1
                    continue

                hub.publish(_from_row(event_row))
                outbox_row.dispatched_at = now
                dispatched += 1

            await session.commit()

        return dispatched

    # ------------------------------------------------------------------ #
    # Replay / query
    # ------------------------------------------------------------------ #

    async def replay(
        self,
        *,
        mission_id: uuid.UUID | None = None,
        after_seq: int = 0,
        limit: int = 200,
    ) -> list[Event]:
        stmt = select(models.Event).where(models.Event.seq > after_seq)
        if mission_id is not None:
            stmt = stmt.where(models.Event.correlation_id == mission_id)
        stmt = stmt.order_by(models.Event.seq).limit(limit)

        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).scalars().all()
        return [_from_row(r) for r in rows]

    async def pending_outbox_count(self) -> int:
        async with self._session_factory() as session:
            result = await session.execute(
                select(models.Outbox.id).where(models.Outbox.dispatched_at.is_(None)).limit(1)
            )
            # Cheap "is there anything pending" check without a full COUNT(*).
            row = result.first()
            if row is None:
                return 0
            count = await session.execute(
                select(models.Outbox.id).where(models.Outbox.dispatched_at.is_(None))
            )
            return len(count.scalars().all())
