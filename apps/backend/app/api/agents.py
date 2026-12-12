"""Agent registry endpoints (document 07)."""

from __future__ import annotations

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

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    specialization: str = Field(min_length=1, max_length=64)
    description: str | None = None
    mandate: str | None = None
    runtime_adapter: str = "deterministic"
    capabilities: list[str] = Field(default_factory=list)


class AgentView(BaseModel):
    id: str
    name: str
    specialization: str
    description: str | None
    mandate: str | None
    runtime_adapter: str
    status: str
    capabilities: list[str]


def _view(a: models.Agent, capabilities: list[str] | None = None) -> AgentView:
    return AgentView(
        id=str(a.id),
        name=a.name,
        specialization=a.specialization,
        description=a.description,
        mandate=a.mandate,
        runtime_adapter=a.runtime_adapter,
        status=a.status,
        capabilities=capabilities or [],
    )


@router.get("", response_model=list[AgentView])
async def list_agents(session: AsyncSession = Depends(get_session)) -> list[AgentView]:
    agents = (await session.execute(select(models.Agent))).scalars().all()
    caps = (await session.execute(select(models.AgentCapability))).scalars().all()
    by_agent: dict = {}
    for c in caps:
        by_agent.setdefault(c.agent_id, []).append(c.capability)
    return [_view(a, by_agent.get(a.id, [])) for a in agents]


@router.post("", response_model=AgentView, status_code=status.HTTP_201_CREATED)
async def register_agent(
    body: AgentCreate,
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
    store: EventStore = Depends(get_event_store),
) -> AgentView:
    if principal.role not in ("owner",):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "role_required"})

    agent = models.Agent(
        name=body.name,
        specialization=body.specialization,
        description=body.description,
        mandate=body.mandate,
        runtime_adapter=body.runtime_adapter,
        status="registered",
    )
    session.add(agent)
    await session.flush()

    for capability in body.capabilities:
        session.add(models.AgentCapability(agent_id=agent.id, capability=capability))

    event = build_event(
        "agent.registered",
        aggregate=Aggregate(type="agent", id=agent.id, version=1),
        actor=Actor(type="user", id=principal.user.id),
        correlation_id=agent.id,  # global event; correlation to agent id
        payload={"agent_id": str(agent.id), "specialization": agent.specialization, "capabilities": body.capabilities},
    )
    await store.append([event], session=session, commit=True)

    return _view(agent, body.capabilities)
