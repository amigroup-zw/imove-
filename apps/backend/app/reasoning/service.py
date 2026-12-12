"""Structured collaborative reasoning (document 07 §6).

Rules enforced here:
- A proposal without evidence is marked `unverified` (not authoritative).
- An objection without evidence is recorded with an empty `evidence_ids`
  (an "opinion", not a supported counterargument).
- An evaluation must come from an agent other than the proposal's author.
- A revision supersedes the prior proposal (chain preserved).
- A decision records who decided, why, and with what evidence.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.events import EventStore
from app.events.envelope import Actor, Aggregate
from app.events.registry import build_event


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def submit_proposal(
    session: AsyncSession,
    store: EventStore,
    *,
    mission_id: uuid.UUID,
    task_id: uuid.UUID | None,
    author_agent_id: uuid.UUID | None,
    title: str,
    content: str,
    evidence_ids: list[uuid.UUID] | None = None,
) -> models.Proposal:
    evidence_ids = evidence_ids or []
    status = "proposed" if evidence_ids else "unverified"
    proposal = models.Proposal(
        mission_id=mission_id,
        task_id=task_id,
        author_agent_id=author_agent_id,
        title=title,
        content=content,
        status=status,
    )
    session.add(proposal)
    await session.flush()

    event = build_event(
        "agent.proposal.submitted",
        aggregate=Aggregate(type="proposal", id=proposal.id, version=1),
        actor=Actor(type="agent", id=author_agent_id) if author_agent_id else Actor(type="system"),
        correlation_id=mission_id,
        payload={"proposal_id": str(proposal.id), "task_id": str(task_id) if task_id else None, "evidence_ids": [str(e) for e in evidence_ids], "status": status},
    )
    await store.append([event], session=session, commit=False)
    return proposal


async def revise_proposal(
    session: AsyncSession,
    store: EventStore,
    *,
    proposal_id: uuid.UUID,
    author_agent_id: uuid.UUID | None,
    title: str,
    content: str,
    evidence_ids: list[uuid.UUID] | None = None,
) -> models.Proposal:
    original = await session.get(models.Proposal, proposal_id)
    if original is None:
        raise ValueError("proposal not found")
    evidence_ids = evidence_ids or []
    status = "proposed" if evidence_ids else "unverified"
    revised = models.Proposal(
        mission_id=original.mission_id,
        task_id=original.task_id,
        author_agent_id=author_agent_id or original.author_agent_id,
        title=title,
        content=content,
        status=status,
        supersedes_id=original.id,
    )
    original.status = "superseded"
    session.add(revised)
    await session.flush()

    event = build_event(
        "agent.proposal.revised",
        aggregate=Aggregate(type="proposal", id=revised.id, version=1),
        actor=Actor(type="agent", id=revised.author_agent_id) if revised.author_agent_id else Actor(type="system"),
        correlation_id=original.mission_id,
        payload={"proposal_id": str(revised.id), "supersedes_id": str(original.id), "evidence_ids": [str(e) for e in evidence_ids]},
    )
    await store.append([event], session=session, commit=False)
    return revised


async def raise_objection(
    session: AsyncSession,
    store: EventStore,
    *,
    proposal_id: uuid.UUID,
    author_agent_id: uuid.UUID | None,
    content: str,
    evidence_ids: list[uuid.UUID] | None = None,
) -> models.Objection:
    evidence_ids = evidence_ids or []
    proposal = await session.get(models.Proposal, proposal_id)
    if proposal is None:
        raise ValueError("proposal not found")
    objection = models.Objection(
        proposal_id=proposal_id,
        author_agent_id=author_agent_id,
        content=content,
        evidence_ids=evidence_ids or None,
        status="open",
    )
    session.add(objection)
    await session.flush()

    event = build_event(
        "agent.objection.raised",
        aggregate=Aggregate(type="objection", id=objection.id, version=1),
        actor=Actor(type="agent", id=author_agent_id) if author_agent_id else Actor(type="system"),
        correlation_id=proposal.mission_id,
        payload={"proposal_id": str(proposal_id), "objection_id": str(objection.id), "evidence_ids": [str(e) for e in evidence_ids]},
    )
    await store.append([event], session=session, commit=False)
    return objection


async def submit_evaluation(
    session: AsyncSession,
    store: EventStore,
    *,
    proposal_id: uuid.UUID,
    evaluator_agent_id: uuid.UUID,
    verdict: str,
    rationale: str | None,
    evidence_ids: list[uuid.UUID] | None = None,
) -> models.Evaluation:
    proposal = await session.get(models.Proposal, proposal_id)
    if proposal is None:
        raise ValueError("proposal not found")
    if proposal.author_agent_id == evaluator_agent_id:
        raise ValueError("evaluator must be independent of the proposal author")

    evaluation = models.Evaluation(
        proposal_id=proposal_id,
        evaluator_agent_id=evaluator_agent_id,
        verdict=verdict,
        rationale=rationale,
        evidence_ids=evidence_ids or None,
    )
    session.add(evaluation)
    await session.flush()

    event = build_event(
        "agent.evaluation.completed",
        aggregate=Aggregate(type="evaluation", id=evaluation.id, version=1),
        actor=Actor(type="agent", id=evaluator_agent_id),
        correlation_id=proposal.mission_id,
        payload={"proposal_id": str(proposal_id), "verdict": verdict},
    )
    await store.append([event], session=session, commit=False)
    return evaluation


async def record_decision(
    session: AsyncSession,
    store: EventStore,
    *,
    mission_id: uuid.UUID,
    proposal_id: uuid.UUID | None,
    decided_by: str,
    decision: str,
    rationale: str | None,
    evidence_ids: list[uuid.UUID] | None = None,
) -> models.Decision:
    rec = models.Decision(
        mission_id=mission_id,
        proposal_id=proposal_id,
        decided_by=decided_by,
        decision=decision,
        rationale=rationale,
        evidence_ids=evidence_ids or None,
    )
    session.add(rec)
    await session.flush()

    event = build_event(
        "decision.recorded",
        aggregate=Aggregate(type="decision", id=rec.id, version=1),
        actor=Actor(type="user") if decided_by == "user" else Actor(type="system"),
        correlation_id=mission_id,
        payload={"decision_id": str(rec.id), "decided_by": decided_by, "evidence_ids": [str(e) for e in (evidence_ids or [])]},
    )
    await store.append([event], session=session, commit=False)
    return rec
