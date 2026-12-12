"""Auth endpoints: login, logout, me."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.api.deps import CurrentUser, current_user
from app.config import settings
from app.core.security import generate_token, hash_token, verify_password
from app.db import get_session

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    # Plain str: self-hosted installs legitimately use reserved domains like
    # `.local`. `EmailStr` rejects those via email-validator.
    email: str = Field(min_length=3, max_length=255)
    password: str


class LoginResponse(BaseModel):
    token: str
    user: dict


class UserView(BaseModel):
    id: str
    email: str
    name: str | None


def _user_view(user: models.User) -> dict:
    return {"id": str(user.id), "email": user.email, "name": user.name}


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, session: AsyncSession = Depends(get_session)) -> LoginResponse:
    result = await session.execute(
        select(models.User).where(models.User.email == body.email.lower())
    )
    user = result.scalar_one_or_none()

    if user is None or user.password_hash is None or not verify_password(body.password, user.password_hash):
        # Uniform error to avoid user enumeration.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized"})

    token = generate_token()
    session.add(
        models.Session(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.session_ttl_seconds),
        )
    )
    await session.commit()

    return LoginResponse(token=token, user=_user_view(user))


@router.post("/logout")
async def logout(
    session: AsyncSession = Depends(get_session),
    principal: CurrentUser = Depends(current_user),
) -> dict:
    # Revoke all sessions for this user by token is not possible here (we don't have
    # the raw token in the principal). The client discards its token; revoking the
    # specific session is done when a session id is available. For v1, logout clears
    # the client-side token. Server-side revocation of an arbitrary token is exposed
    # via a future endpoint.
    return {"status": "ok"}


@router.get("/me", response_model=UserView)
async def me(principal: CurrentUser = Depends(current_user)) -> UserView:
    return UserView(
        id=str(principal.user.id),
        email=principal.user.email,
        name=principal.user.name,
    )
