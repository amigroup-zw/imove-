"""Event envelope — the common schema every event carries (document 05 §2)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

ActorType = Literal["user", "agent", "system"]


class Actor(BaseModel):
    type: ActorType
    id: uuid.UUID | None = None


class Aggregate(BaseModel):
    type: str
    id: uuid.UUID
    version: int


class Event(BaseModel):
    """An immutable domain event (the in-memory representation)."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    type: str
    version: int = 1
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: uuid.UUID
    causation_id: uuid.UUID | None = None
    actor: Actor
    aggregate: Aggregate
    payload: dict[str, Any] = Field(default_factory=dict)

    # Assigned by the store after persistence (global ordering).
    seq: int | None = None


class EventEnvelope(BaseModel):
    """The wire format sent to the frontend over SSE (document 05 §2)."""

    id: uuid.UUID
    type: str
    version: int
    occurred_at: datetime
    correlation_id: uuid.UUID
    causation_id: uuid.UUID | None = None
    actor: Actor
    aggregate: Aggregate
    payload: dict[str, Any] = Field(default_factory=dict)
    seq: int

    @classmethod
    def from_event(cls, event: Event) -> "EventEnvelope":
        if event.seq is None:
            raise ValueError("Event must be persisted (have a seq) before serialisation.")
        return cls(
            id=event.id,
            type=event.type,
            version=event.version,
            occurred_at=event.occurred_at,
            correlation_id=event.correlation_id,
            causation_id=event.causation_id,
            actor=event.actor,
            aggregate=event.aggregate,
            payload=event.payload,
            seq=event.seq,
        )
