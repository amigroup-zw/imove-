"""FastAPI application entry point.

Wires the shared singletons (EventStore, StreamHub) onto app.state, starts the
outbox dispatcher as a background task, and mounts the API router.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import settings
from app.db import SessionLocal, engine
from app.events import EventStore, StreamHub
from app.orchestration.engine import OrchestrationEngine
from app.tools.gateway import ToolGateway


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.hub = StreamHub()
        app.state.event_store = EventStore(SessionLocal)
        app.state.tool_gateway = ToolGateway()
        app.state.engine = OrchestrationEngine(
            SessionLocal, app.state.event_store, app.state.tool_gateway
        )
        from app.desktop.relay import DesktopRelay

        app.state.desktop_relay = DesktopRelay()

        dispatcher_task = asyncio.create_task(_dispatcher_loop(app))

        # Dev convenience: ensure tables exist before seeding. Alembic is the
        # canonical migration path (`alembic upgrade head`); this bootstrap is
        # idempotent and matches migration 0001 (create_all from Base.metadata).
        try:
            import app.models  # noqa: F401  (register all models)
            from app.db import Base

            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        except Exception as exc:  # pragma: no cover - depends on DB availability
            print(f"[imove] schema bootstrap skipped: {exc}")

        # Ensure the demo seed exists (idempotent) for a usable dev experience.
        # Seed failure (e.g. DB not ready) must not crash the app; /readyz reports it.
        try:
            await _seed_demo(app)
        except Exception as exc:  # pragma: no cover - depends on DB availability
            print(f"[imove] demo seed skipped: {exc}")

        yield

        dispatcher_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await dispatcher_task
        await engine.dispose()

    app = FastAPI(title="imove", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Last-Event-ID"],
        allow_private_network=True,
    )

    # Chrome Private Network Access: the Vercel (HTTPS) frontend calls a local
    # backend at http://localhost. Chrome sends a preflight requesting access
    # to the private network; grant it explicitly (mixed-content allows loopback).
    @app.middleware("http")
    async def private_network_access(request, call_next):
        response = await call_next(request)
        if request.headers.get("Access-Control-Request-Private-Network") == "true":
            response.headers["Access-Control-Allow-Private-Network"] = "true"
        return response

    app.include_router(api_router)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> dict:
        try:
            from sqlalchemy import text

            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as exc:  # pragma: no cover
            return {"status": "unavailable", "reason": str(exc)}
        return {"status": "ok"}

    return app


async def _dispatcher_loop(app: FastAPI) -> None:
    """Drain the outbox and publish to the hub (at-least-once, idempotent)."""
    store: EventStore = app.state.event_store
    hub: StreamHub = app.state.hub
    while True:
        try:
            dispatched = await store.drain_outbox(hub)
            if dispatched == 0:
                await asyncio.sleep(0.25)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - transient errors retried next loop
            await asyncio.sleep(1.0)


async def _seed_demo(app: FastAPI) -> None:
    """Create a demo user/org + deterministic agents if none exist.

    This is a development convenience only; it is idempotent and never overrides
    existing data. The demo password is for local development.
    """
    from sqlalchemy import select

    from app import models
    from app.core.security import hash_password

    async with SessionLocal() as session:
        existing = (
            (await session.execute(select(models.User).limit(1))).scalars().first()
        )
        if existing is not None:
            return

        org = models.Organization(name="Personal", slug="personal")
        session.add(org)
        await session.flush()

        user = models.User(
            email="demo@imove.local",
            name="Demo Owner",
            password_hash=hash_password("imove-demo"),
        )
        session.add(user)
        await session.flush()

        session.add(
            models.Membership(org_id=org.id, user_id=user.id, role="owner")
        )

        # Deterministic starter agents (document 07 §2).
        specs = [
            ("interpreter", "Interprets objectives and surfaces ambiguities.", "read_only"),
            ("context_collector", "Gathers relevant context.", "read_only"),
            ("planner", "Decomposes objectives into task graphs.", "reversible"),
            ("researcher", "Investigates and produces evidence.", "read_only"),
            ("writer", "Drafts documents and artifacts.", "reversible"),
            ("executor", "Carries out authorised actions.", "reversible"),
            ("verifier", "Independently validates outputs.", "read_only"),
            ("evaluator", "Independently evaluates proposals.", "read_only"),
        ]
        for name, desc, mandate in specs:
            session.add(
                models.Agent(
                    name=f"{name}-agent",
                    specialization=name,
                    description=desc,
                    mandate=mandate,
                    runtime_adapter="deterministic",
                    status="registered",
                )
            )

        await session.commit()


app = create_app()
