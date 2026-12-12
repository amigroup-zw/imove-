"""Tests for the event type registry (pure, no DB)."""

from __future__ import annotations

import uuid

import pytest

from app.events.envelope import Actor, Aggregate
from app.events.registry import build_event


def test_build_valid_event() -> None:
    mission_id = uuid.uuid4()
    event = build_event(
        "mission.created",
        aggregate=Aggregate(type="mission", id=mission_id, version=1),
        actor=Actor(type="user", id=uuid.uuid4()),
        correlation_id=mission_id,
        payload={"mission_id": str(mission_id)},
    )
    assert event.type == "mission.created"
    assert event.correlation_id == mission_id


def test_reject_unknown_event_type() -> None:
    with pytest.raises(ValueError):
        build_event(
            "fabricated.event",
            aggregate=Aggregate(type="mission", id=uuid.uuid4(), version=1),
            actor=Actor(type="system"),
            correlation_id=uuid.uuid4(),
        )


def test_reject_malformed_type() -> None:
    # Future tense / present tense names are rejected by the registry convention.
    with pytest.raises(ValueError):
        build_event(
            "mission.create",  # present tense, not canonical
            aggregate=Aggregate(type="mission", id=uuid.uuid4(), version=1),
            actor=Actor(type="system"),
            correlation_id=uuid.uuid4(),
        )
