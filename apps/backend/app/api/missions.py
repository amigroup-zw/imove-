"""Mission endpoints — commands, queries, lifecycle and workspace detail.

Lifecycle transitions are server-side only, validated by the state machine, and
recorded as `mission.status.changed` events (document 08 §6).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.api.deps import CurrentUser, current_user, get_event_store, get_engine
from app.config import settings
from app.db import get_session
from app.events import EventStore
from app.events.envelope import Actor, Aggregate
from app.events.registry import build_event
from app.orchestration.machine import can_transition_mission
from app.orchestration.service import task_records_from_db, transition_mission

router = APIRouter(prefix="/missions", tags=["missions"])


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #


class MissionCreate(BaseModel):
    intention: str = Field(min_length=1, max_length=10000)
    title: str | None = Field(default=None, max_length=255)


class MissionView(BaseModel):
    id: str
    org_id: str
    title: str
    status: str
    raw_intention: str
    objective: str | None
    budget_minor: int | None
    created_at: datetime


class MissionList(BaseModel):
    items: list[MissionView]
    next_cursor: str | None = None


class TaskView(BaseModel):
    id: str
    title: str
    description: str | None
    required_specialization: str | None
    status: str
    order: int


class AssignmentView(BaseModel):
    id: str
    agent_id: str
    task_id: str | None
    state: str
    current_activity: str | None


class ExecutionView(BaseModel):
    id: str
    task_id: str | None
    action_class: str
    action_summary: str | None
    status: str
    tool: str | None
    result: dict | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class VerificationView(BaseModel):
    id: str
    execution_id: str | None
    status: str
    findings: dict | None
    created_at: datetime


class EvidenceView(BaseModel):
    id: str
    kind: str
    source: str | None
    content: str | None
    verification_status: str


class ArtifactView(BaseModel):
    id: str
    kind: str
    mime_type: str | None
    size_bytes: int | None
    sha256: str | None


class HistoryItem(BaseModel):
    seq: int
    type: str
    occurred_at: datetime
    actor_type: str
    actor_id: str | None
    aggregate_type: str
    aggregate_id: str
    payload: dict


def _view(m: models.Mission) -> MissionView:
    return MissionView(
        id=str(m.id),
        org_id=str(m.org_id),
        title=m.title,
        status=m.status,
        raw_intention=m.raw_intention,
        objective=m.objective,
        budget_minor=m.budget_minor,
        created_at=m.created_at,
    )


async def _get_scoped_mission(
    session: AsyncSession, principal: CurrentUser, mission_id: uuid.UUID
) -> models.Mission:
    mission = await session.get(models.Mission, mission_id)
    if mission is None or mission.org_id != principal.org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "not_found"})
    return mission


def _user(principal: CurrentUser) -> Actor:
    return Actor(type="user", id=principal.user.id)


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #


@router.post("", response_model=MissionView, status_code=status.HTTP_201_CREATED)
async def create_mission(
    body: MissionCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> MissionView:
    title = body.title or _derive_title(body.intention)
    mission = models.Mission(
        org_id=principal.org_id,
        title=title,
        raw_intention=body.intention,
        status="DRAFT",
        budget_minor=settings.default_mission_budget_minor,
        created_by=principal.user.id,
    )
    session.add(mission)
    await session.flush()

    event = build_event(
        "mission.created",
        aggregate=Aggregate(type="mission", id=mission.id, version=1),
        actor=_user(principal),
        correlation_id=mission.id,
        payload={"mission_id": str(mission.id), "title": title, "raw_intention": body.intention},
    )
    await store.append([event], session=session, commit=True)
    return _view(mission)


@router.post("/{mission_id}/plan", response_model=MissionView)
async def plan_mission(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
    engine=Depends(get_engine),
) -> MissionView:
    mission = await _get_scoped_mission(session, principal, mission_id)
    if mission.status != "DRAFT":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "invalid_state_transition", "message": f"Cannot plan from {mission.status}."})

    await transition_mission(session, store, mission, "UNDERSTANDING", actor=_user(principal), reason="plan requested")
    session.add(models.WorkflowRun(mission_id=mission.id, kind="mission_pipeline", state={"stage": "understand"}, status="running"))
    await session.commit()
    return _view(mission)


@router.post("/{mission_id}/start", response_model=MissionView)
async def start_mission(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
    engine=Depends(get_engine),
) -> MissionView:
    mission = await _get_scoped_mission(session, principal, mission_id)
    if mission.status != "READY":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "invalid_state_transition", "message": f"Cannot start from {mission.status}."})

    tasks = await task_records_from_db(session, mission.id)
    if not tasks:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "no_plan", "message": "Mission has no plan."})

    await transition_mission(session, store, mission, "EXECUTING", actor=_user(principal), reason="start requested")
    session.add(
        models.WorkflowRun(
            mission_id=mission.id,
            kind="mission_pipeline",
            state={"stage": "execute", "tasks": tasks, "verify_attempts": {}},
            status="running",
        )
    )
    await session.commit()
    return _view(mission)


@router.post("/{mission_id}/pause", response_model=MissionView)
async def pause_mission(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> MissionView:
    mission = await _get_scoped_mission(session, principal, mission_id)
    if not can_transition_mission(mission.status, "PAUSED"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "invalid_state_transition", "message": f"Cannot pause from {mission.status}."})
    await transition_mission(session, store, mission, "PAUSED", actor=_user(principal), reason="paused by user")
    await session.commit()
    return _view(mission)


@router.post("/{mission_id}/resume", response_model=MissionView)
async def resume_mission(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
    engine=Depends(get_engine),
) -> MissionView:
    mission = await _get_scoped_mission(session, principal, mission_id)
    if mission.status != "PAUSED":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "invalid_state_transition", "message": f"Cannot resume from {mission.status}."})

    tasks = await task_records_from_db(session, mission.id)
    await transition_mission(session, store, mission, "EXECUTING", actor=_user(principal), reason="resumed by user")
    session.add(
        models.WorkflowRun(
            mission_id=mission.id,
            kind="mission_pipeline",
            state={"stage": "execute", "tasks": tasks, "verify_attempts": {}},
            status="running",
        )
    )
    await session.commit()
    return _view(mission)


@router.post("/{mission_id}/cancel", response_model=MissionView)
async def cancel_mission(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> MissionView:
    mission = await _get_scoped_mission(session, principal, mission_id)
    if not can_transition_mission(mission.status, "CANCELLED"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "invalid_state_transition", "message": f"Cannot cancel from {mission.status}."})
    await transition_mission(session, store, mission, "CANCELLED", actor=_user(principal), reason="cancelled by user")
    await session.commit()
    return _view(mission)


# --------------------------------------------------------------------------- #
# Queries
# --------------------------------------------------------------------------- #


@router.get("", response_model=MissionList)
async def list_missions(
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    status_filter: str | None = None,
    limit: int = 50,
) -> MissionList:
    stmt = select(models.Mission).where(models.Mission.org_id == principal.org_id)
    if status_filter:
        stmt = stmt.where(models.Mission.status == status_filter)
    stmt = stmt.order_by(models.Mission.created_at.desc()).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return MissionList(items=[_view(m) for m in rows])


@router.get("/{mission_id}", response_model=MissionView)
async def get_mission(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> MissionView:
    mission = await _get_scoped_mission(session, principal, mission_id)
    return _view(mission)


@router.get("/{mission_id}/history", response_model=list[HistoryItem])
async def mission_history(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
    after_seq: int = 0,
    limit: int = 200,
) -> list[HistoryItem]:
    await _get_scoped_mission(session, principal, mission_id)
    events = await store.replay(mission_id=mission_id, after_seq=after_seq, limit=limit)
    return [
        HistoryItem(
            seq=e.seq or 0,
            type=e.type,
            occurred_at=e.occurred_at,
            actor_type=e.actor.type,
            actor_id=str(e.actor.id) if e.actor.id else None,
            aggregate_type=e.aggregate.type,
            aggregate_id=str(e.aggregate.id),
            payload=e.payload,
        )
        for e in events
    ]


@router.get("/{mission_id}/tasks", response_model=list[TaskView])
async def mission_tasks(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[TaskView]:
    await _get_scoped_mission(session, principal, mission_id)
    rows = (
        await session.execute(
            select(models.MissionTask)
            .where(models.MissionTask.mission_id == mission_id)
            .order_by(models.MissionTask.order)
        )
    ).scalars().all()
    return [
        TaskView(
            id=str(t.id),
            title=t.title,
            description=t.description,
            required_specialization=t.required_specialization,
            status=t.status,
            order=t.order,
        )
        for t in rows
    ]


@router.get("/{mission_id}/agents", response_model=list[AssignmentView])
async def mission_agents(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[AssignmentView]:
    await _get_scoped_mission(session, principal, mission_id)
    rows = (
        await session.execute(
            select(models.AgentAssignment).where(models.AgentAssignment.mission_id == mission_id)
        )
    ).scalars().all()
    return [
        AssignmentView(
            id=str(a.id),
            agent_id=str(a.agent_id),
            task_id=str(a.task_id) if a.task_id else None,
            state=a.state,
            current_activity=a.current_activity,
        )
        for a in rows
    ]


@router.get("/{mission_id}/executions", response_model=list[ExecutionView])
async def mission_executions(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[ExecutionView]:
    await _get_scoped_mission(session, principal, mission_id)
    rows = (
        await session.execute(
            select(models.Execution)
            .where(models.Execution.mission_id == mission_id)
            .order_by(models.Execution.created_at)
        )
    ).scalars().all()
    return [
        ExecutionView(
            id=str(e.id),
            task_id=str(e.task_id) if e.task_id else None,
            action_class=e.action_class,
            action_summary=e.action_summary,
            status=e.status,
            tool=e.tool,
            result=e.result,
            error=e.error,
            started_at=e.started_at,
            finished_at=e.finished_at,
        )
        for e in rows
    ]


@router.get("/{mission_id}/verifications", response_model=list[VerificationView])
async def mission_verifications(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[VerificationView]:
    await _get_scoped_mission(session, principal, mission_id)
    rows = (
        await session.execute(
            select(models.Verification).where(models.Verification.mission_id == mission_id)
        )
    ).scalars().all()
    return [
        VerificationView(id=str(v.id), execution_id=str(v.execution_id) if v.execution_id else None, status=v.status, findings=v.findings, created_at=v.created_at)
        for v in rows
    ]


@router.get("/{mission_id}/evidence", response_model=list[EvidenceView])
async def mission_evidence(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[EvidenceView]:
    await _get_scoped_mission(session, principal, mission_id)
    rows = (
        await session.execute(
            select(models.Evidence).where(models.Evidence.mission_id == mission_id)
        )
    ).scalars().all()
    return [
        EvidenceView(id=str(e.id), kind=e.kind, source=e.source, content=e.content, verification_status=e.verification_status)
        for e in rows
    ]


@router.get("/{mission_id}/artifacts", response_model=list[ArtifactView])
async def mission_artifacts(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[ArtifactView]:
    await _get_scoped_mission(session, principal, mission_id)
    rows = (
        await session.execute(
            select(models.Artifact).where(models.Artifact.mission_id == mission_id)
        )
    ).scalars().all()
    return [
        ArtifactView(id=str(a.id), kind=a.kind, mime_type=a.mime_type, size_bytes=a.size_bytes, sha256=a.sha256)
        for a in rows
    ]


def _derive_title(intention: str) -> str:
    title = intention.strip().splitlines()[0].strip() if intention.strip() else "Untitled mission"
    return title[:255]
