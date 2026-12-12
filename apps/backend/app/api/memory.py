"""Memory endpoints (document 06 §4.8)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.api.deps import CurrentUser, current_user, get_event_store
from app.db import get_session
from app.events import EventStore
from app.memory import service as memory

router = APIRouter(prefix="/memory", tags=["memory"])


class MemoryCreate(BaseModel):
    kind: str = Field(pattern="^(fact|context|inference|claim|lesson)$")
    content: str = Field(min_length=1)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    provenance: dict | None = None


class MemoryView(BaseModel):
    id: str
    kind: str
    content: str
    confidence: float
    status: str
    supersedes_id: str | None


def _view(r: models.MemoryRecord) -> MemoryView:
    return MemoryView(
        id=str(r.id),
        kind=r.kind,
        content=r.content,
        confidence=float(r.confidence),
        status=r.status,
        supersedes_id=str(r.supersedes_id) if r.supersedes_id else None,
    )


@router.get("", response_model=list[MemoryView])
async def list_memory(
    kind: str | None = None,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[MemoryView]:
    stmt = select(models.MemoryRecord).where(
        models.MemoryRecord.org_id == principal.org_id,
        models.MemoryRecord.status == "active",
    )
    if kind:
        stmt = stmt.where(models.MemoryRecord.kind == kind)
    rows = (await session.execute(stmt)).scalars().all()
    return [_view(r) for r in rows]


@router.post("", response_model=MemoryView, status_code=status.HTTP_201_CREATED)
async def create_memory(
    body: MemoryCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> MemoryView:
    rec = await memory.create_record(
        session,
        store,
        org_id=principal.org_id,
        user_id=principal.user.id,
        kind=body.kind,
        content=body.content,
        confidence=body.confidence,
        provenance=body.provenance,
    )
    await session.commit()
    return _view(rec)


@router.post("/{record_id}/correct", response_model=MemoryView)
async def correct_memory(
    record_id: uuid.UUID,
    body: MemoryCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> MemoryView:
    try:
        rec = await memory.correct_record(
            session, store, record_id=record_id, content=body.content, confidence=body.confidence
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "not_found", "message": str(exc)}) from exc
    await session.commit()
    return _view(rec)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    record_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> None:
    if principal.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "role_required"})
    try:
        await memory.delete_record(session, store, record_id=record_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "not_found", "message": str(exc)}) from exc
    await session.commit()
