"""Collaborative reasoning endpoints (document 06 §4.4)."""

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
from app.reasoning import service as reasoning

router = APIRouter(tags=["reasoning"])


class ProposalCreate(BaseModel):
    mission_id: uuid.UUID
    task_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)


class ProposalView(BaseModel):
    id: str
    mission_id: str
    task_id: str | None
    author_agent_id: str | None
    title: str
    content: str
    status: str
    supersedes_id: str | None


class ObjectionCreate(BaseModel):
    proposal_id: uuid.UUID
    content: str = Field(min_length=1)
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)


class EvaluationCreate(BaseModel):
    proposal_id: uuid.UUID
    evaluator_agent_id: uuid.UUID
    verdict: str = Field(pattern="^(support|oppose|abstain)$")
    rationale: str | None = None
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)


class DecisionCreate(BaseModel):
    mission_id: uuid.UUID
    proposal_id: uuid.UUID | None = None
    decision: str = Field(min_length=1)
    rationale: str | None = None
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)


def _proposal_view(p: models.Proposal) -> ProposalView:
    return ProposalView(
        id=str(p.id),
        mission_id=str(p.mission_id),
        task_id=str(p.task_id) if p.task_id else None,
        author_agent_id=str(p.author_agent_id) if p.author_agent_id else None,
        title=p.title,
        content=p.content,
        status=p.status,
        supersedes_id=str(p.supersedes_id) if p.supersedes_id else None,
    )


@router.post("/proposals", response_model=ProposalView, status_code=status.HTTP_201_CREATED)
async def create_proposal(
    body: ProposalCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> ProposalView:
    proposal = await reasoning.submit_proposal(
        session,
        store,
        mission_id=body.mission_id,
        task_id=body.task_id,
        author_agent_id=None,
        title=body.title,
        content=body.content,
        evidence_ids=body.evidence_ids,
    )
    await session.commit()
    return _proposal_view(proposal)


@router.get("/missions/{mission_id}/proposals", response_model=list[ProposalView])
async def list_proposals(
    mission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> list[ProposalView]:
    rows = (
        await session.execute(
            select(models.Proposal).where(models.Proposal.mission_id == mission_id)
        )
    ).scalars().all()
    return [_proposal_view(p) for p in rows]


@router.post("/objections", status_code=status.HTTP_201_CREATED)
async def create_objection(
    body: ObjectionCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> dict:
    try:
        objection = await reasoning.raise_objection(
            session,
            store,
            proposal_id=body.proposal_id,
            author_agent_id=None,
            content=body.content,
            evidence_ids=body.evidence_ids,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "not_found", "message": str(exc)}) from exc
    await session.commit()
    return {"id": str(objection.id), "proposal_id": str(objection.proposal_id), "status": objection.status}


@router.post("/evaluations", status_code=status.HTTP_201_CREATED)
async def create_evaluation(
    body: EvaluationCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> dict:
    try:
        evaluation = await reasoning.submit_evaluation(
            session,
            store,
            proposal_id=body.proposal_id,
            evaluator_agent_id=body.evaluator_agent_id,
            verdict=body.verdict,
            rationale=body.rationale,
            evidence_ids=body.evidence_ids,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"code": "invalid_evaluation", "message": str(exc)}) from exc
    await session.commit()
    return {"id": str(evaluation.id), "verdict": evaluation.verdict}


@router.post("/decisions", status_code=status.HTTP_201_CREATED)
async def create_decision(
    body: DecisionCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> dict:
    rec = await reasoning.record_decision(
        session,
        store,
        mission_id=body.mission_id,
        proposal_id=body.proposal_id,
        decided_by="user",
        decision=body.decision,
        rationale=body.rationale,
        evidence_ids=body.evidence_ids,
    )
    await session.commit()
    return {"id": str(rec.id), "decided_by": rec.decided_by}
