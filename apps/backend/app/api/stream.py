"""SSE event streams (document 05 §10, document 06 §8).

Format per event:
    id: <seq>
    event: <event.type>
    data: <json envelope>

Clients reconnect with the `Last-Event-ID` header (set automatically by the
browser's EventSource on reconnect); we replay any events after that seq before
streaming live. A comment heartbeat keeps proxies alive and lets clients detect
dead connections.
"""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.api.deps import CurrentUser, current_user, get_event_store, get_hub
from app.db import get_session
from app.events import EventStore, StreamHub
from app.events.envelope import EventEnvelope

router = APIRouter(tags=["stream"])

_HEARTBEAT_SECONDS = 15.0
_REPLAY_LIMIT = 500


def _sse_format(event) -> str:
    envelope = EventEnvelope.from_event(event)
    data = envelope.model_dump_json()
    return f"id: {envelope.seq}\nevent: {envelope.type}\ndata: {data}\n\n"


async def _scope_mission(session: AsyncSession, principal: CurrentUser, mission_id: uuid.UUID) -> None:
    mission = await session.get(models.Mission, mission_id)
    if mission is None or mission.org_id != principal.org_id:
        # The generator runs inside StreamingResponse; raise a StopAsyncIteration
        # via a sentinel rather than an HTTPException mid-stream.
        raise PermissionError("mission_not_found")


@router.get("/stream")
async def global_stream(
    request: Request,
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
    hub: StreamHub = Depends(get_hub),
) -> StreamingResponse:
    return StreamingResponse(
        _stream(request, store, hub, principal, mission_id=None),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/missions/{mission_id}/stream")
async def mission_stream(
    mission_id: uuid.UUID,
    request: Request,
    principal: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: EventStore = Depends(get_event_store),
    hub: StreamHub = Depends(get_hub),
) -> StreamingResponse:
    await _scope_mission(session, principal, mission_id)
    return StreamingResponse(
        _stream(request, store, hub, principal, mission_id=mission_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream(
    request: Request,
    store: EventStore,
    hub: StreamHub,
    principal: CurrentUser,
    mission_id: uuid.UUID | None,
):
    last_event_id = request.headers.get("Last-Event-ID")
    after_seq = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0

    queue = hub.subscribe(mission_id)
    try:
        # 1. Replay missed events (if reconnecting).
        if after_seq > 0:
            missed = await store.replay(
                mission_id=mission_id, after_seq=after_seq, limit=_REPLAY_LIMIT
            )
            for event in missed:
                yield _sse_format(event)

        # 2. Stream live events with a heartbeat.
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(queue.get(), timeout=_HEARTBEAT_SECONDS)
                yield _sse_format(event)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    finally:
        hub.unsubscribe(queue, mission_id)
