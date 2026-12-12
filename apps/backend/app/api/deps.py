"""FastAPI dependencies: authentication and shared service access."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.security import hash_token
from app.db import get_session
from app.events import EventStore, StreamHub


@dataclass
class CurrentUser:
    user: models.User
    org_id: uuid.UUID
    role: str


async def current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> CurrentUser:
    """Resolve the authenticated user from the bearer token (server-side only)."""
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized"})
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized"})

    token_hash = hash_token(token)
    result = await session.execute(
        select(models.Session).where(models.Session.token_hash == token_hash)
    )
    session_row = result.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if (
        session_row is None
        or session_row.revoked_at is not None
        or session_row.expires_at <= now
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized"})

    user = await session.get(models.User, session_row.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized"})

    membership = (
        (
            await session.execute(
                select(models.Membership).where(models.Membership.user_id == user.id)
            )
        )
        .scalars()
        .first()
    )
    if membership is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "No organisation membership."},
        )

    return CurrentUser(user=user, org_id=membership.org_id, role=membership.role)


def require_role(*roles: str):
    """Role guard (server-enforced)."""

    async def _guard(principal: CurrentUser = Depends(current_user)) -> CurrentUser:
        if principal.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail={"code": "role_required", "message": f"Requires role in {roles}."},
            )
        return principal

    return _guard


def get_event_store(request: Request) -> EventStore:
    return request.app.state.event_store


def get_hub(request: Request) -> StreamHub:
    return request.app.state.hub


def get_engine(request: Request):
    from app.orchestration.engine import OrchestrationEngine

    return request.app.state.engine  # type: OrchestrationEngine
