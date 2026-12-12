"""In-memory relay rooms for desktop control.

One room per session id. A single bridge (capture/input agent) publishes frames
and consumes input; one or more viewers receive frames and submit input. All
delivery is at-most-once with bounded queues — a slow viewer is dropped rather
 than backpressuring the stream.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from fastapi import WebSocket


@dataclass
class Room:
    id: str
    bridge: WebSocket | None = None
    viewers: dict[str, asyncio.Queue[dict]] = field(default_factory=dict)
    input_queue: asyncio.Queue[dict] = field(default_factory=lambda: asyncio.Queue(maxsize=256))
    latest_frame: dict | None = None
    frame_count: int = 0


class DesktopRelay:
    def __init__(self, viewer_queue_size: int = 8) -> None:
        self._rooms: dict[str, Room] = {}
        self._viewer_queue_size = viewer_queue_size

    def room(self, session_id: str) -> Room:
        if session_id not in self._rooms:
            self._rooms[session_id] = Room(id=session_id)
        return self._rooms[session_id]

    def attach_bridge(self, session_id: str, ws: WebSocket) -> Room:
        room = self.room(session_id)
        room.bridge = ws
        return room

    def detach_bridge(self, session_id: str, ws: WebSocket) -> None:
        room = self._rooms.get(session_id)
        if room and room.bridge is ws:
            room.bridge = None

    def has_bridge(self, session_id: str) -> bool:
        room = self._rooms.get(session_id)
        return room is not None and room.bridge is not None

    def add_viewer(self, session_id: str, viewer_id: str) -> tuple[Room, asyncio.Queue[dict]]:
        room = self.room(session_id)
        queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=self._viewer_queue_size)
        room.viewers[viewer_id] = queue
        return room, queue

    def remove_viewer(self, session_id: str, viewer_id: str) -> None:
        room = self._rooms.get(session_id)
        if room:
            room.viewers.pop(viewer_id, None)

    async def broadcast_frame(self, room: Room, frame: dict) -> None:
        room.latest_frame = frame
        room.frame_count += 1
        for queue in list(room.viewers.values()):
            try:
                queue.put_nowait(frame)
            except asyncio.QueueFull:
                # Drop the oldest frame for slow clients, then enqueue the new one.
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    queue.put_nowait(frame)
                except asyncio.QueueFull:
                    pass

    async def queue_input(self, room: Room, message: dict) -> None:
        try:
            room.input_queue.put_nowait(message)
        except asyncio.QueueFull:
            try:
                room.input_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            room.input_queue.put_nowait(message)


# Pure geometry helpers (documented and testable).
Rect = tuple[int, int, int, int]  # left, top, right, bottom


def to_screen_point(nx: float, ny: float, rect: Rect) -> tuple[int, int]:
    """Convert a normalized (0..1) point in the frame to a screen coordinate."""
    left, top, right, bottom = rect
    width = max(right - left, 1)
    height = max(bottom - top, 1)
    nx = min(max(nx, 0.0), 1.0)
    ny = min(max(ny, 0.0), 1.0)
    return (int(left + nx * width), int(top + ny * height))


def normalize_point(x: int, y: int, rect: Rect) -> tuple[float, float]:
    left, top, right, bottom = rect
    width = max(right - left, 1)
    height = max(bottom - top, 1)
    return ((x - left) / width, (y - top) / height)
