"""Remote desktop control WebSocket endpoints.

Bridge (local agent): publishes JPEG frames, consumes input events.
Viewer (browser): receives frames, submits input events.

WebSockets are now justified — this is genuinely bidirectional, low-latency
communication (see ADR-014). Tokens travel in the query string because browser
WebSockets cannot set arbitrary headers; TLS is required in production.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import models
from app.config import settings
from app.core.security import hash_token
from app.db import SessionLocal
from app.desktop.relay import DesktopRelay, Room

router = APIRouter(prefix="/desktop", tags=["desktop"])


async def _valid_session(token: str) -> bool:
    if not token:
        return False
    try:
        async with SessionLocal() as session:
            row = (
                await session.execute(
                    select(models.Session).where(models.Session.token_hash == hash_token(token))
                )
            ).scalar_one_or_none()
            if row is None or row.revoked_at is not None:
                return False
            return row.expires_at > datetime.now(timezone.utc)
    except Exception:  # noqa: BLE001 - fail closed when the DB is unavailable
        return False


def _relay(websocket: WebSocket) -> DesktopRelay:
    return websocket.app.state.desktop_relay


@router.websocket("/ws/bridge")
async def bridge_socket(websocket: WebSocket, session: str = "default", token: str = "") -> None:
    # Fail closed: no token configured -> no bridge can ever attach.
    if not settings.desktop_bridge_token or token != settings.desktop_bridge_token:
        await websocket.close(code=4401, reason="unauthorized")
        return

    await websocket.accept()
    relay = _relay(websocket)
    room = relay.attach_bridge(session, websocket)

    async def receive() -> None:
        try:
            while True:
                raw = await websocket.receive_text()
                message = json.loads(raw)
                if message.get("type") == "frame":
                    await relay.broadcast_frame(room, message)
                elif message.get("type") == "status":
                    for queue in list(room.viewers.values()):
                        try:
                            queue.put_nowait(message)
                        except asyncio.QueueFull:
                            pass
        except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
            return

    async def send() -> None:
        try:
            while True:
                message = await room.input_queue.get()
                await websocket.send_text(json.dumps(message))
        except (WebSocketDisconnect, RuntimeError):
            return

    try:
        await asyncio.gather(receive(), send())
    finally:
        relay.detach_bridge(session, websocket)


@router.websocket("/ws/viewer")
async def viewer_socket(websocket: WebSocket, session: str = "default", token: str = "") -> None:
    if not await _valid_session(token):
        await websocket.close(code=4401, reason="unauthorized")
        return

    await websocket.accept()
    relay = _relay(websocket)
    viewer_id = uuid.uuid4().hex
    room, queue = relay.add_viewer(session, viewer_id)

    async def send() -> None:
        try:
            if room.latest_frame is not None:
                await websocket.send_json(room.latest_frame)
            while True:
                message = await queue.get()
                await websocket.send_json(message)
        except (WebSocketDisconnect, RuntimeError):
            return

    async def receive() -> None:
        try:
            while True:
                raw = await websocket.receive_text()
                message = json.loads(raw)
                if message.get("type") == "input":
                    await relay.queue_input(room, message)
                elif message.get("type") == "ping":
                    await websocket.send_json({"type": "pong", "has_bridge": relay.has_bridge(session)})
        except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
            return

    try:
        await asyncio.gather(send(), receive())
    finally:
        relay.remove_viewer(session, viewer_id)
