"""In-process event fan-out for SSE subscribers.

A single StreamHub lives in the API process. Subscribers register a queue for
either the global stream (mission_id=None) or a per-mission stream. Publishing
is non-blocking; slow subscribers are dropped (bounded queue) rather than
back-pressuring the event pipeline.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Iterator

from app.events.envelope import Event

_QUEUE_SIZE = 1000


class StreamHub:
    def __init__(self) -> None:
        self._global: set[asyncio.Queue[Event]] = set()
        self._mission: dict[uuid.UUID, set[asyncio.Queue[Event]]] = defaultdict(set)

    def subscribe(self, mission_id: uuid.UUID | None = None) -> asyncio.Queue[Event]:
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=_QUEUE_SIZE)
        if mission_id is None:
            self._global.add(queue)
        else:
            self._mission[mission_id].add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event], mission_id: uuid.UUID | None = None) -> None:
        if mission_id is None:
            self._global.discard(queue)
        else:
            bucket = self._mission.get(mission_id)
            if bucket is not None:
                bucket.discard(queue)
                if not bucket:
                    self._mission.pop(mission_id, None)

    def publish(self, event: Event) -> None:
        for queue in list(self._global):
            self._offer(queue, event)
        bucket = self._mission.get(event.correlation_id)
        if bucket:
            for queue in list(bucket):
                self._offer(queue, event)

    def subscriber_count(self) -> int:
        return len(self._global) + sum(len(b) for b in self._mission.values())

    @staticmethod
    def _offer(queue: asyncio.Queue[Event], event: Event) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            # Drop for a slow consumer; it can recover via Last-Event-ID replay.
            pass

    def __iter__(self) -> Iterator:
        raise TypeError("StreamHub is not iterable; use subscribe/publish.")
