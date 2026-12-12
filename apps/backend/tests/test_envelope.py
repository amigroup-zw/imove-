"""Tests for the event envelope (pure, no DB)."""

from __future__ import annotations

import uuid

from app.events.envelope import Actor, Aggregate, Event, EventEnvelope


def test_event_defaults() -> None:
    event = Event(
        type="mission.created",
        correlation_id=uuid.uuid4(),
        actor=Actor(type="system"),
        aggregate=Aggregate(type="mission", id=uuid.uuid4(), version=1),
    )
    assert event.version == 1
    assert event.payload == {}
    assert event.seq is None


def test_envelope_requires_seq() -> None:
    event = Event(
        type="mission.created",
        correlation_id=uuid.uuid4(),
        actor=Actor(type="system"),
        aggregate=Aggregate(type="mission", id=uuid.uuid4(), version=1),
    )
    try:
        EventEnvelope.from_event(event)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_envelope_round_trip() -> None:
    mission_id = uuid.uuid4()
    agg_id = uuid.uuid4()
    event = Event(
        id=uuid.uuid4(),
        type="mission.created",
        correlation_id=mission_id,
        actor=Actor(type="user", id=uuid.uuid4()),
        aggregate=Aggregate(type="mission", id=agg_id, version=1),
        payload={"title": "hello"},
        seq=7,
    )
    envelope = EventEnvelope.from_event(event)
    data = envelope.model_dump()
    assert data["seq"] == 7
    assert data["correlation_id"] == mission_id
    assert data["payload"]["title"] == "hello"
