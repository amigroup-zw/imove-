"""Event type registry and canonical event constructors.

The registry is the single place that knows which event types exist and how to
build them. Event types follow the `{aggregate}.{action_past_tense}` convention
(document 05 §1).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from app.events.envelope import Actor, Aggregate, Event

# Canonical event types for the first release (document 05 §3).
CANONICAL_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "mission.created",
        "mission.objective.interpreted",
        "mission.context.collected",
        "mission.planned",
        "mission.task.created",
        "mission.status.changed",
        "mission.blocked",
        "mission.completed",
        "mission.failed",
        "mission.cancelled",
        "agent.registered",
        "agent.assigned",
        "agent.state.changed",
        "agent.investigation.started",
        "agent.message.sent",
        "agent.proposal.submitted",
        "agent.proposal.revised",
        "agent.objection.raised",
        "agent.evaluation.completed",
        "agent.delegation.created",
        "evidence.discovered",
        "execution.proposed",
        "execution.authorization.requested",
        "execution.authorization.granted",
        "execution.authorization.denied",
        "execution.started",
        "execution.completed",
        "execution.failed",
        "verification.requested",
        "verification.passed",
        "verification.rejected",
        "decision.recorded",
        "approval.requested",
        "approval.granted",
        "approval.rejected",
        "memory.record.created",
        "memory.record.corrected",
        "memory.record.deleted",
    }
)


class EventRegistry:
    """Maps event type -> builder. Unknown types are rejected at append time."""

    def __init__(self) -> None:
        self._builders: dict[str, Callable[..., Event]] = {}

    def register(self, event_type: str, builder: Callable[..., Event]) -> None:
        if event_type not in CANONICAL_EVENT_TYPES:
            raise ValueError(f"Unknown event type: {event_type}")
        self._builders[event_type] = builder

    def build(
        self,
        event_type: str,
        *,
        aggregate: Aggregate,
        actor: Actor,
        correlation_id: uuid.UUID,
        causation_id: uuid.UUID | None = None,
        payload: dict[str, Any] | None = None,
        version: int = 1,
    ) -> Event:
        if event_type not in CANONICAL_EVENT_TYPES:
            raise ValueError(f"Unknown event type: {event_type}")
        return Event(
            type=event_type,
            version=version,
            aggregate=aggregate,
            actor=actor,
            correlation_id=correlation_id,
            causation_id=causation_id,
            payload=payload or {},
        )


# Convenience: a single shared registry that builds events generically.
registry = EventRegistry()


def build_event(
    event_type: str,
    *,
    aggregate: Aggregate,
    actor: Actor,
    correlation_id: uuid.UUID,
    causation_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
    version: int = 1,
) -> Event:
    """Build a validated event."""
    return registry.build(
        event_type,
        aggregate=aggregate,
        actor=actor,
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload,
        version=version,
    )
