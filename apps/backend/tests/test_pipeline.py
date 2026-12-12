"""End-to-end mission pipeline test (requires Postgres; skips otherwise).

Proves the real machinery: create → understand → plan → (user start) → execute →
verify → completed, with all events recorded and the deterministic adapter
driving every stage. Set TEST_DATABASE_URL to run.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app import models
from app.events import EventStore
from app.events.envelope import Actor
from app.orchestration.engine import OrchestrationEngine
from app.orchestration.service import task_records_from_db, transition_mission
from app.tools.gateway import ToolGateway

pytestmark = pytest.mark.asyncio

_SPECIALISATIONS = ["interpreter", "context_collector", "planner", "researcher", "writer", "executor", "verifier", "evaluator"]


async def _seed(db_session_factory) -> tuple[uuid.UUID, uuid.UUID]:
    async with db_session_factory() as session:
        org = models.Organization(name="Test Org", slug=f"test-{uuid.uuid4().hex[:8]}")
        session.add(org)
        await session.flush()

        user = models.User(email=f"u-{uuid.uuid4().hex[:8]}@test.local", name="Tester")
        session.add(user)
        await session.flush()

        for spec in _SPECIALISATIONS:
            session.add(
                models.Agent(
                    name=f"{spec}-agent",
                    specialization=spec,
                    runtime_adapter="deterministic",
                    status="registered",
                )
            )

        mission = models.Mission(
            org_id=org.id,
            title="Test mission",
            raw_intention="Research and draft a summary",
            status="DRAFT",
            created_by=user.id,
        )
        session.add(mission)
        await session.flush()
        mission_id = mission.id
        await session.commit()
    return org.id, mission_id


async def _run_until_idle(engine: OrchestrationEngine, worker_id: str, max_iters: int = 200) -> None:
    for _ in range(max_iters):
        run = await engine.claim_due_run(worker_id)
        if run is None:
            return
        await engine.process(run.id, worker_id)


async def test_full_mission_lifecycle(db_session_factory) -> None:
    store = EventStore(db_session_factory)
    gateway = ToolGateway()
    engine = OrchestrationEngine(db_session_factory, store, gateway)
    org_id, mission_id = await _seed(db_session_factory)

    # 1. User requests a plan: DRAFT -> UNDERSTANDING, enqueue pipeline.
    async with db_session_factory() as session:
        mission = await session.get(models.Mission, mission_id)
        await transition_mission(session, store, mission, "UNDERSTANDING", actor=Actor(type="user"), reason="plan requested")
        session.add(models.WorkflowRun(mission_id=mission_id, kind="mission_pipeline", state={"stage": "understand"}, status="running"))
        await session.commit()

    await _run_until_idle(engine, "test-worker")

    async with db_session_factory() as session:
        mission = await session.get(models.Mission, mission_id)
        assert mission.status == "READY", f"expected READY, got {mission.status}"
        assert mission.objective is not None
        tasks = (await session.execute(select(models.MissionTask).where(models.MissionTask.mission_id == mission_id))).scalars().all()
        assert len(tasks) == 2

    # 2. User starts: READY -> EXECUTING, enqueue execute pipeline.
    async with db_session_factory() as session:
        mission = await session.get(models.Mission, mission_id)
        task_records = await task_records_from_db(session, mission_id)
        await transition_mission(session, store, mission, "EXECUTING", actor=Actor(type="user"), reason="start requested")
        session.add(
            models.WorkflowRun(
                mission_id=mission_id,
                kind="mission_pipeline",
                state={"stage": "execute", "tasks": task_records, "verify_attempts": {}},
                status="running",
            )
        )
        await session.commit()

    await _run_until_idle(engine, "test-worker", max_iters=400)

    async with db_session_factory() as session:
        mission = await session.get(models.Mission, mission_id)
        assert mission.status == "COMPLETED", f"expected COMPLETED, got {mission.status}"

        executions = (await session.execute(select(models.Execution).where(models.Execution.mission_id == mission_id))).scalars().all()
        assert all(e.status == "succeeded" for e in executions)

        verifications = (await session.execute(select(models.Verification).where(models.Verification.mission_id == mission_id))).scalars().all()
        assert verifications
        assert all(v.status == "passed" for v in verifications)

        evidence = (await session.execute(select(models.Evidence).where(models.Evidence.mission_id == mission_id))).scalars().all()
        assert evidence, "researcher should have produced evidence"

    # 3. The event log contains the full lifecycle.
    events = await store.replay(mission_id=mission_id, limit=1000)
    event_types = [e.type for e in events]
    assert "mission.created" in event_types
    assert "mission.objective.interpreted" in event_types
    assert "mission.planned" in event_types
    assert "execution.completed" in event_types
    assert "verification.passed" in event_types
    assert "mission.completed" in event_types


async def test_approval_gate_blocks_risky_action(db_session_factory) -> None:
    """A risky (irreversible) action must not execute without approval."""
    store = EventStore(db_session_factory)
    gateway = ToolGateway()
    engine = OrchestrationEngine(db_session_factory, store, gateway)
    org_id, mission_id = await _seed(db_session_factory)

    # Give the writer an irreversible tool so its execution requires approval.
    async with db_session_factory() as session:
        writer = (
            await session.execute(select(models.Agent).where(models.Agent.specialization == "writer"))
        ).scalars().first()
        writer.config = {"force_tool": "delete_file"}
        await session.commit()

    async with db_session_factory() as session:
        mission = await session.get(models.Mission, mission_id)
        await transition_mission(session, store, mission, "UNDERSTANDING", actor=Actor(type="user"))
        session.add(models.WorkflowRun(mission_id=mission_id, kind="mission_pipeline", state={"stage": "understand"}, status="running"))
        await session.commit()

    await _run_until_idle(engine, "test-worker")

    async with db_session_factory() as session:
        mission = await session.get(models.Mission, mission_id)
        assert mission.status == "READY"
        task_records = await task_records_from_db(session, mission_id)
        await transition_mission(session, store, mission, "EXECUTING", actor=Actor(type="user"))
        session.add(
            models.WorkflowRun(
                mission_id=mission_id,
                kind="mission_pipeline",
                state={"stage": "execute", "tasks": task_records, "verify_attempts": {}},
                status="running",
            )
        )
        await session.commit()

    await _run_until_idle(engine, "test-worker")

    async with db_session_factory() as session:
        approvals = (await session.execute(select(models.Approval).where(models.Approval.mission_id == mission_id))).scalars().all()
        # The writer step (delete_file) is irreversible -> approval required.
        assert approvals, "expected an approval to be created for the irreversible action"
        assert all(a.status == "pending" for a in approvals)
