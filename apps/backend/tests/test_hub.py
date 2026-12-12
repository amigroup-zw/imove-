"""Tests for the StreamHub fan-out (pure, no DB)."""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.events.envelope import Actor, Aggregate, Event
from app.events.hub import StreamHub


def make_event(mission_id: uuid.UUID) -> Event:
    return Event(
        type="mission.created",
        correlation_id=mission_id,
        actor=Actor(type="system"),
        aggregate=Aggregate(type="mission", id=mission_id, version=1),
        payload={},
    )


async def test_global_and_mission_fanout() -> None:
    hub = StreamHub()
    m1 = uuid.uuid4()
    m2 = uuid.uuid4()

    global_q = hub.subscribe()
    mission_q = hub.subscribe(m1)

    hub.publish(make_event(m1))

    assert (await asyncio.wait_for(global_q.get(), timeout=1)).correlation_id == m1
    assert (await asyncio.wait_for(mission_q.get(), timeout=1)).correlation_id == m1

    # A mission-2 event reaches the global queue but NOT the mission-1 queue.
    hub.publish(make_event(m2))
    assert (await asyncio.wait_for(global_q.get(), timeout=1)).correlation_id == m2
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(mission_q.get(), timeout=0.1)

    hub.unsubscribe(mission_q, m1)
    hub.unsubscribe(global_q)


async def test_unsubscribe_stops_delivery() -> None:
    hub = StreamHub()
    m = uuid.uuid4()
    q = hub.subscribe(m)
    hub.unsubscribe(q, m)
    hub.publish(make_event(m))
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(q.get(), timeout=0.1)
