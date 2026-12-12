"""Approvals — the human-in-the-loop authority gate (document 09 §5).

Approval decisions are bound to the authenticated user server-side. The
`decided_by_user_id` is never taken from the client. Granting/rejecting re-queues
the waiting workflow so the worker finishes (grant) or cancels (reject) the
execution.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.api.deps import CurrentUser, current_user, get_event_store
from app.db import get_session
from app.events import EventStore
from app.events.envelope import Actor, Aggregate
from app.events.registry import build_event

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApprovalView(BaseModel):
    id: str
    mission_id: str
    execution_id: str | None
    action_class: str
    status: str
    requested_at: datetime
    decided_by_user_id: str | None
    decided_at: datetime | None
    rationale: str | None


class ApprovalList(BaseModel):
    items: list[ApprovalView]
    next_cursor: str | None = None


class DecideRequest(BaseModel):
    decision: str = Field(pattern="^(grant|reject)$")
    rationale: str | None = Field(default=None, max_length=1000)


def _view(a: models.Approval) -> ApprovalView:
    return ApprovalView(
        id=str(a.id),
        mission_id=str(a.mission_id),
        execution_id=str(a.execution_id) if a.execution_id else None,
        action_class=a.action_class,
        status=a.status,
        requested_at=a.requested_at,
        decided_by_user_id=str(a.decided_by_user_id) if a.decided_by_user_id else None,
        decided_at=a.decided_at,
        rationale=a.rationale,
    )


async def _get_scoped_approval(
    session: AsyncSession, principal: CurrentUser, approval_id: uuid.UUID
) -> models.Approval:
    approval = await session.get(models.Approval, approval_id)
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "not_found"})
    mission = await session.get(models.Mission, approval.mission_id)
    if mission is None or mission.org_id != principal.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "not_found"})
    return approval


@router.get("", response_model=ApprovalList)
async def list_approvals(
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    status_filter: str | None = None,
) -> ApprovalList:
    stmt = select(models.Approval).join(models.Mission, models.Mission.id == models.Approval.mission_id)
    stmt = stmt.where(models.Mission.org_id == principal.org_id)
    if status_filter:
        stmt = stmt.where(models.Approval.status == status_filter)
    else:
        stmt = stmt.where(models.Approval.status == "pending")
    stmt = stmt.order_by(models.Approval.requested_at.desc())
    rows = (await session.execute(stmt)).scalars().all()
    return ApprovalList(items=[_view(a) for a in rows])


@router.get("/{approval_id}", response_model=ApprovalView)
async def get_approval(
    approval_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> ApprovalView:
    return _view(await _get_scoped_approval(session, principal, approval_id))


@router.post("/{approval_id}/decide", response_model=ApprovalView)
async def decide_approval(
    approval_id: uuid.UUID,
    body: DecideRequest,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> ApprovalView:
    approval = await _get_scoped_approval(session, principal, approval_id)
    if approval.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"code": "state_conflict", "message": "Approval is no longer pending."})

    # Server-side authority: the decision is bound to the authenticated user.
    approval.status = "granted" if body.decision == "grant" else "rejected"
    approval.decided_by_user_id = principal.user.id
    approval.decided_at = datetime.now(timezone.utc)
    approval.rationale = body.rationale

    event_type = "approval.granted" if body.decision == "grant" else "approval.rejected"
    event = build_event(
        event_type,
        aggregate=Aggregate(type="approval", id=approval.id, version=2),
        actor=Actor(type="user", id=principal.user.id),
        correlation_id=approval.mission_id,
        payload={"approval_id": str(approval.id), "decided_by_user_id": str(principal.user.id)},
    )
    await store.append([event], session=session, commit=False)

    # Re-queue the waiting workflow so the worker resumes (grant) or cancels (reject).
    runs = (
        await session.execute(
            select(models.WorkflowRun).where(
                models.WorkflowRun.mission_id == approval.mission_id,
                models.WorkflowRun.status == "waiting_approval",
            )
        )
    ).scalars().all()
    for run in runs:
        state = run.state if isinstance(run.state, dict) else {}
        pending = state.get("pending") or {}
        if pending.get("execution_id") == str(approval.execution_id):
            pending["decision"] = body.decision
            state["pending"] = pending
            run.state = state
            run.status = "running"
            run.next_run_at = datetime.now(timezone.utc)

    await session.commit()
    return _view(approval)
