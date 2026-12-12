"""Event package: durable, structured event backbone."""

from app.events.envelope import Actor, Aggregate, Event, EventEnvelope
from app.events.hub import StreamHub
from app.events.registry import EventRegistry, build_event
from app.events.store import EventStore

__all__ = [
    "Actor",
    "Aggregate",
    "Event",
    "EventEnvelope",
    "StreamHub",
    "EventRegistry",
    "EventStore",
    "build_event",
]
