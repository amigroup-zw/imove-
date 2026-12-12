"""Tests for the EventStore (requires Postgres; skips otherwise).

Set TEST_DATABASE_URL to run, e.g.:
    TEST_DATABASE_URL=postgresql+asyncpg://imove:imove@localhost:5432/imove_test pytest
"""

from __future__ import annotations

import uuid

import pytest

from app.events import EventStore, StreamHub
from app.events.envelope import Actor, Aggregate, Event

pytestmark = pytest.mark.asyncio


def make_event(mission_id: uuid.UUID, version: int = 1) -> Event:
    return Event(
        type="mission.created",
        correlation_id=mission_id,
        actor=Actor(type="user", id=uuid.uuid4()),
        aggregate=Aggregate(type="mission", id=mission_id, version=version),
        payload={"title": "hello"},
    )


async def test_append_assigns_seq_and_persists(db_session_factory) -> None:
    store = EventStore(db_session_factory)
    mission_id = uuid.uuid4()

    events = await store.append([make_event(mission_id)])

    assert events[0].seq is not None
    assert events[0].seq > 0

    replayed = await store.replay(mission_id=mission_id)
    assert len(replayed) == 1
    assert replayed[0].seq == events[0].seq
    assert replayed[0].type == "mission.created"


async def test_replay_after_seq(db_session_factory) -> None:
    store = EventStore(db_session_factory)
    mission_id = uuid.uuid4()

    first = (await store.append([make_event(mission_id, version=1)]))[0]
    second = (await store.append([make_event(mission_id, version=2)]))[0]

    after_first = await store.replay(mission_id=mission_id, after_seq=first.seq)
    assert [e.seq for e in after_first] == [second.seq]


async def test_outbox_drained_and_published(db_session_factory) -> None:
    store = EventStore(db_session_factory)
    hub = StreamHub()
    mission_id = uuid.uuid4()

    queue = hub.subscribe(mission_id)

    await store.append([make_event(mission_id)])

    # Before drain: nothing delivered, outbox pending.
    assert await store.pending_outbox_count() > 0

    dispatched = await store.drain_outbox(hub)
    assert dispatched == 1
    assert await store.pending_outbox_count() == 0

    received = await queue.get()
    assert received.correlation_id == mission_id

    # Idempotent: draining again dispatches nothing.
    assert await store.drain_outbox(hub) == 0

    hub.unsubscribe(queue, mission_id)


async def test_duplicate_event_id_is_rejected(db_session_factory) -> None:
    from sqlalchemy.exc import IntegrityError

    store = EventStore(db_session_factory)
    mission_id = uuid.uuid4()
    event = make_event(mission_id)

    await store.append([event])

    duplicate = make_event(mission_id)
    duplicate.id = event.id  # same id -> idempotency conflict

    with pytest.raises(IntegrityError):
        await store.append([duplicate])
