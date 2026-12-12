"""Mission pipeline stage handlers (document 08).

Each `handle_step` advances the mission pipeline exactly one step, inside the
caller's transaction. Stages: understand → plan → (await user start) →
execute → verify. Every stage appends durable events and mutates DB state.

Event versioning: mission events use `mission.version` (monotonically bumped);
execution events use `execution.event_version` (bumped per event). This keeps the
`(aggregate_type, aggregate_id, aggregate_version)` uniqueness invariant intact.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.agents.base import StepInput
from app.agents.registry import get_adapter
from app.authorization.classification import classify_action, requires_approval
from app.events.envelope import Actor, Aggregate, Event
from app.events.registry import build_event
from app.objectstore import object_store
from app.orchestration.machine import assert_transition_mission, assert_transition_task

if TYPE_CHECKING:
    from app.orchestration.engine import OrchestrationEngine

_SYSTEM = Actor(type="system")

# Action specialisations -> tool whose class gates the execution.
_ACTION_TOOL = {
    "researcher": "web_search",
    "writer": "write_file",
    "executor": "write_file",
}

MAX_VERIFY_ATTEMPTS = 2


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Ctx:
    session: AsyncSession
    run: models.WorkflowRun
    engine: "OrchestrationEngine"
    now: datetime
    events: list[Event] = field(default_factory=list)
    state: dict = field(default_factory=dict)

    def emit(
        self,
        event_type: str,
        *,
        aggregate_type: str,
        aggregate_id: uuid.UUID,
        aggregate_version: int,
        actor: Actor = _SYSTEM,
        payload: dict | None = None,
    ) -> None:
        self.events.append(
            build_event(
                event_type,
                aggregate=Aggregate(type=aggregate_type, id=aggregate_id, version=aggregate_version),
                actor=actor,
                correlation_id=self.run.mission_id,
                payload=payload or {},
            )
        )

    def mission_event(
        self,
        mission: models.Mission,
        event_type: str,
        payload: dict | None = None,
        actor: Actor = _SYSTEM,
    ) -> None:
        """Emit a mission-scoped event with a fresh, monotonically increasing version."""
        mission.version += 1
        self.emit(
            event_type,
            aggregate_type="mission",
            aggregate_id=mission.id,
            aggregate_version=mission.version,
            actor=actor,
            payload=payload,
        )


def _bump_exec(execution: models.Execution) -> int:
    execution.event_version += 1
    return execution.event_version


async def handle_step(session: AsyncSession, run: models.WorkflowRun, engine: "OrchestrationEngine") -> None:
    ctx = Ctx(
        session=session,
        run=run,
        engine=engine,
        now=_now(),
        state=run.state if isinstance(run.state, dict) else {},
    )

    stage = ctx.state.get("stage", "understand")

    if stage == "understand":
        await _stage_understand(ctx)
    elif stage == "plan":
        await _stage_plan(ctx)
    elif stage == "execute":
        await _stage_execute(ctx)
    elif stage == "verify":
        await _stage_verify(ctx)
    else:
        run.status = "done"

    if ctx.events:
        await engine.store.append(ctx.events, session=session, commit=False)

    run.state = ctx.state


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


async def _get_mission(ctx: Ctx) -> models.Mission:
    mission = await ctx.session.get(models.Mission, ctx.run.mission_id)
    if mission is None:
        raise RuntimeError(f"Mission {ctx.run.mission_id} not found")
    return mission


async def _find_agent(ctx: Ctx, specialization: str | None) -> models.Agent | None:
    if not specialization:
        return None
    return (
        await ctx.session.execute(
            select(models.Agent)
            .where(models.Agent.specialization == specialization, models.Agent.status == "registered")
            .limit(1)
        )
    ).scalars().first()


async def _run_agent(ctx: Ctx, agent: models.Agent, instruction: str, context: dict) -> dict:
    adapter = get_adapter(agent.runtime_adapter)
    step = StepInput(
        instruction=instruction,
        specialization=agent.specialization,
        mission_id=str(ctx.run.mission_id),
        context=context,
    )
    result = await adapter.run_step(step)
    if not result.ok:
        raise RuntimeError(result.error or "agent step failed")
    return result.output


def _transition_mission(ctx: Ctx, mission: models.Mission, target: str, reason: str | None = None) -> None:
    old = mission.status
    assert_transition_mission(old, target)
    mission.status = target
    mission.updated_at = ctx.now
    ctx.mission_event(
        mission,
        "mission.status.changed",
        payload={"from": old, "to": target, "reason": reason},
    )


async def _transition_task(ctx: Ctx, task: models.MissionTask, target: str) -> None:
    assert_transition_task(task.status, target)
    task.status = target
    task.updated_at = ctx.now


def _fail_mission(ctx: Ctx, mission: models.Mission, reason: str) -> None:
    _transition_mission(ctx, mission, "FAILED", reason)
    ctx.run.status = "done"


# --------------------------------------------------------------------------- #
# Understand
# --------------------------------------------------------------------------- #


async def _stage_understand(ctx: Ctx) -> None:
    mission = await _get_mission(ctx)
    agent = await _find_agent(ctx, "interpreter")
    if agent is None:
        _fail_mission(ctx, mission, "no interpreter agent")
        return

    output = await _run_agent(
        ctx, agent, mission.raw_intention, {"raw_intention": mission.raw_intention}
    )
    mission.objective = output.get("objective") or mission.raw_intention
    ctx.mission_event(
        mission,
        "mission.objective.interpreted",
        payload={"objective": mission.objective, "ambiguities": output.get("ambiguities", [])},
        actor=Actor(type="agent", id=agent.id),
    )

    _transition_mission(ctx, mission, "PLANNING", "objective interpreted")
    ctx.state["stage"] = "plan"
    ctx.run.next_run_at = ctx.now


# --------------------------------------------------------------------------- #
# Plan
# --------------------------------------------------------------------------- #


async def _stage_plan(ctx: Ctx) -> None:
    mission = await _get_mission(ctx)
    agent = await _find_agent(ctx, "planner")
    if agent is None:
        _fail_mission(ctx, mission, "no planner agent")
        return

    output = await _run_agent(
        ctx,
        agent,
        mission.objective or mission.raw_intention,
        {"objective": mission.objective, "raw_intention": mission.raw_intention},
    )

    planned = output.get("tasks", [])
    if not planned:
        _fail_mission(ctx, mission, "planner produced no tasks")
        return

    task_records: list[dict] = []
    for index, spec in enumerate(planned):
        task = models.MissionTask(
            mission_id=mission.id,
            title=spec.get("title") or f"Task {index}",
            description=spec.get("description"),
            required_specialization=spec.get("requires"),
            status="pending",
            order=index,
        )
        ctx.session.add(task)
        await ctx.session.flush()
        task_records.append(
            {
                "id": str(task.id),
                "index": index,
                "depends_on": [int(d) for d in spec.get("depends_on", [])],
                "requires": spec.get("requires"),
            }
        )

    # Persist hard dependencies.
    for rec in task_records:
        for dep_index in rec["depends_on"]:
            if 0 <= dep_index < len(task_records):
                ctx.session.add(
                    models.TaskDependency(
                        task_id=uuid.UUID(rec["id"]),
                        depends_on_task_id=uuid.UUID(task_records[dep_index]["id"]),
                        kind="hard",
                    )
                )

    ctx.mission_event(
        mission,
        "mission.planned",
        payload={
            "task_count": len(task_records),
            "root_task_ids": [t["id"] for t in task_records if not t["depends_on"]],
        },
        actor=Actor(type="agent", id=agent.id),
    )
    for task in task_records:
        ctx.emit(
            "mission.task.created",
            aggregate_type="mission_task",
            aggregate_id=uuid.UUID(task["id"]),
            aggregate_version=1,
            actor=Actor(type="agent", id=agent.id),
            payload={"task_id": task["id"], "title": task.get("title", "")},
        )

    _transition_mission(ctx, mission, "READY", "plan produced")
    ctx.state["tasks"] = task_records
    ctx.state["verify_attempts"] = {}
    ctx.state["stage"] = "await_start"
    ctx.run.status = "done"


# --------------------------------------------------------------------------- #
# Execute
# --------------------------------------------------------------------------- #


async def _stage_execute(ctx: Ctx) -> None:
    # Resume a previously approval-gated execution before picking new work.
    if ctx.state.get("pending"):
        await _resume_pending(ctx)
        ctx.run.next_run_at = ctx.now
        return

    mission = await _get_mission(ctx)
    task_records = ctx.state.get("tasks", [])

    if not task_records:
        _fail_mission(ctx, mission, "no tasks recorded")
        return

    task_ids = [uuid.UUID(t["id"]) for t in task_records]
    tasks = {
        str(t.id): t
        for t in (
            await ctx.session.execute(
                select(models.MissionTask).where(models.MissionTask.id.in_(task_ids))
            )
        ).scalars()
    }

    def deps_done(rec: dict) -> bool:
        for dep_index in rec["depends_on"]:
            if 0 <= dep_index < len(task_records):
                dep = tasks.get(task_records[dep_index]["id"])
                if dep is None or dep.status != "done":
                    return False
        return True

    ready = None
    for rec in task_records:
        task = tasks.get(rec["id"])
        if task is None or task.status in ("done", "failed"):
            continue
        if deps_done(rec):
            ready = rec
            break

    if ready is None:
        await _finish_or_block_execute(ctx, mission, tasks)
        return

    await _run_one_task(ctx, mission, tasks[ready["id"]], ready)


async def _finish_or_block_execute(
    ctx: Ctx,
    mission: models.Mission,
    tasks: dict[str, models.MissionTask],
) -> None:
    statuses = [t.status for t in tasks.values()]

    if all(s == "done" for s in statuses):
        _transition_mission(ctx, mission, "VERIFYING", "all tasks executed")
        ctx.state["stage"] = "verify"
        ctx.run.next_run_at = ctx.now
        return

    _transition_mission(ctx, mission, "BLOCKED", "tasks failed with no ready successor")
    ctx.mission_event(
        mission,
        "mission.blocked",
        payload={"blocking_task_ids": [tid for tid, t in tasks.items() if t.status == "failed"]},
    )
    ctx.run.status = "done"


async def _run_one_task(ctx: Ctx, mission: models.Mission, task: models.MissionTask, rec: dict) -> None:
    specialization = rec.get("requires") or task.required_specialization
    agent = await _find_agent(ctx, specialization)

    if agent is None:
        await _transition_task(ctx, task, "failed")
        ctx.emit(
            "execution.failed",
            aggregate_type="execution",
            aggregate_id=uuid.uuid4(),
            aggregate_version=1,
            payload={"task_id": str(task.id), "error": f"no agent for specialisation '{specialization}'"},
        )
        ctx.run.next_run_at = ctx.now
        return

    await _transition_task(ctx, task, "in_progress")

    assignment = models.AgentAssignment(
        mission_id=mission.id,
        agent_id=agent.id,
        task_id=task.id,
        state="EXECUTING",
        current_activity=task.title,
    )
    ctx.session.add(assignment)
    await ctx.session.flush()

    ctx.emit(
        "agent.assigned",
        aggregate_type="agent_assignment",
        aggregate_id=assignment.id,
        aggregate_version=1,
        actor=Actor(type="agent", id=agent.id),
        payload={"agent_id": str(agent.id), "assignment_id": str(assignment.id), "task_id": str(task.id)},
    )

    tool = (agent.config or {}).get("force_tool") or _ACTION_TOOL.get(specialization or "", "write_file")
    action_class = classify_action(tool) or "read_only"

    execution = models.Execution(
        mission_id=mission.id,
        task_id=task.id,
        agent_assignment_id=assignment.id,
        action_class=action_class,
        action_summary=f"{specialization}: {task.title}",
        status="proposed",
        tool=tool,
    )
    ctx.session.add(execution)
    await ctx.session.flush()

    ctx.emit(
        "execution.proposed",
        aggregate_type="execution",
        aggregate_id=execution.id,
        aggregate_version=_bump_exec(execution),
        actor=Actor(type="agent", id=agent.id),
        payload={"execution_id": str(execution.id), "action_class": action_class, "action_summary": execution.action_summary},
    )

    # Approval gate (document 09 §5).
    if requires_approval(action_class):
        approval = models.Approval(
            mission_id=mission.id,
            execution_id=execution.id,
            action_class=action_class,
            requested_by_agent_id=agent.id,
            status="pending",
            requested_at=ctx.now,
        )
        ctx.session.add(approval)
        await ctx.session.flush()

        assignment.state = "WAITING"
        ctx.emit(
            "approval.requested",
            aggregate_type="approval",
            aggregate_id=approval.id,
            aggregate_version=1,
            actor=Actor(type="agent", id=agent.id),
            payload={"approval_id": str(approval.id), "execution_id": str(execution.id), "action_class": action_class},
        )
        ctx.emit(
            "execution.authorization.requested",
            aggregate_type="execution",
            aggregate_id=execution.id,
            aggregate_version=_bump_exec(execution),
            actor=Actor(type="agent", id=agent.id),
            payload={"execution_id": str(execution.id), "approval_id": str(approval.id)},
        )
        ctx.state["pending"] = {
            "task_id": str(task.id),
            "execution_id": str(execution.id),
            "assignment_id": str(assignment.id),
            "agent_id": str(agent.id),
            "approval_id": str(approval.id),
            "tool": tool,
            "specialization": specialization,
        }
        ctx.run.status = "waiting_approval"
        ctx.run.next_run_at = None
        return

    await _finish_execution(ctx, mission, task, assignment, execution, agent, tool, specialization or "")


async def _finish_execution(
    ctx: Ctx,
    mission: models.Mission,
    task: models.MissionTask,
    assignment: models.AgentAssignment,
    execution: models.Execution,
    agent: models.Agent,
    tool: str,
    specialization: str,
) -> None:
    execution.status = "running"
    execution.started_at = ctx.now
    ctx.emit(
        "execution.started",
        aggregate_type="execution",
        aggregate_id=execution.id,
        aggregate_version=_bump_exec(execution),
        actor=Actor(type="agent", id=agent.id),
        payload={"execution_id": str(execution.id), "tool": tool},
    )

    instruction = task.title
    if task.description:
        instruction += f": {task.description}"

    try:
        output = await _run_agent(
            ctx, agent, instruction, {"objective": mission.objective, "task_title": task.title}
        )
    except Exception as exc:  # noqa: BLE001 - agent failure is handled
        execution.status = "failed"
        execution.error = str(exc)
        execution.finished_at = ctx.now
        assignment.state = "FAILED"
        await _transition_task(ctx, task, "failed")
        ctx.emit(
            "execution.failed",
            aggregate_type="execution",
            aggregate_id=execution.id,
            aggregate_version=_bump_exec(execution),
            actor=Actor(type="agent", id=agent.id),
            payload={"execution_id": str(execution.id), "error": str(exc)},
        )
        ctx.run.next_run_at = ctx.now
        return

    execution.status = "succeeded"
    execution.result = output
    execution.finished_at = ctx.now
    assignment.state = "COMPLETED"

    if specialization == "researcher":
        for item in output.get("evidence", []):
            evidence = models.Evidence(
                mission_id=mission.id,
                kind=item.get("kind", "observation"),
                source=item.get("source"),
                content=str(item.get("content", "")),
                verification_status="unverified",
                created_by_agent_id=agent.id,
            )
            ctx.session.add(evidence)
            await ctx.session.flush()
            ctx.emit(
                "evidence.discovered",
                aggregate_type="evidence",
                aggregate_id=evidence.id,
                aggregate_version=1,
                actor=Actor(type="agent", id=agent.id),
                payload={"evidence_id": str(evidence.id), "kind": evidence.kind, "source": evidence.source},
            )

    if specialization == "writer":
        content = output.get("content", "")
        data = content.encode("utf-8")
        object_key = await object_store.put_bytes(data, "text/plain")
        ctx.session.add(
            models.Artifact(
                mission_id=mission.id,
                kind=output.get("artifact_kind", "document"),
                object_key=object_key or f"inline://{execution.id}",
                mime_type="text/plain",
                size_bytes=len(data),
                sha256=object_store.sha256(data),
                created_by_agent_id=agent.id,
            )
        )

    await _transition_task(ctx, task, "done")
    summary = str(output.get("result") or output.get("findings") or output.get("content", ""))[:200]
    ctx.emit(
        "execution.completed",
        aggregate_type="execution",
        aggregate_id=execution.id,
        aggregate_version=_bump_exec(execution),
        actor=Actor(type="agent", id=agent.id),
        payload={"execution_id": str(execution.id), "result_summary": summary},
    )
    ctx.run.next_run_at = ctx.now


# --------------------------------------------------------------------------- #
# Verify
# --------------------------------------------------------------------------- #


async def _stage_verify(ctx: Ctx) -> None:
    mission = await _get_mission(ctx)
    verifier = await _find_agent(ctx, "verifier")
    if verifier is None:
        _fail_mission(ctx, mission, "no verifier agent")
        return

    attempts: dict[str, int] = ctx.state.get("verify_attempts", {})

    executions = (
        await ctx.session.execute(
            select(models.Execution).where(
                models.Execution.mission_id == mission.id,
                models.Execution.status == "succeeded",
            )
        )
    ).scalars().all()

    verified_ids = {
        v.execution_id
        for v in (
            await ctx.session.execute(
                select(models.Verification).where(models.Verification.mission_id == mission.id)
            )
        ).scalars()
    }

    pending = [e for e in executions if e.id not in verified_ids]

    if not pending:
        _transition_mission(ctx, mission, "COMPLETED", "all outcomes verified")
        ctx.mission_event(mission, "mission.completed", payload={"summary": "verified"})
        ctx.run.status = "done"
        return

    execution = pending[0]
    task = await ctx.session.get(models.MissionTask, execution.task_id) if execution.task_id else None

    output = await _run_agent(
        ctx,
        verifier,
        task.title if task else (execution.action_summary or ""),
        {"execution": execution.result or {}, "instruction": (task.description or task.title) if task else ""},
    )

    verdict = output.get("verdict", "rejected")
    verification = models.Verification(
        mission_id=mission.id,
        execution_id=execution.id,
        verifier_agent_id=verifier.id,
        criteria={"required": task.title if task else None},
        status="passed" if verdict == "passed" else "rejected",
        findings={"items": output.get("findings", [])},
    )
    ctx.session.add(verification)
    await ctx.session.flush()

    if verdict == "passed":
        ctx.emit(
            "verification.passed",
            aggregate_type="verification",
            aggregate_id=verification.id,
            aggregate_version=1,
            actor=Actor(type="agent", id=verifier.id),
            payload={"verification_id": str(verification.id), "execution_id": str(execution.id)},
        )
        ctx.run.next_run_at = ctx.now
        return

    ctx.emit(
        "verification.rejected",
        aggregate_type="verification",
        aggregate_id=verification.id,
        aggregate_version=1,
        actor=Actor(type="agent", id=verifier.id),
        payload={"verification_id": str(verification.id), "execution_id": str(execution.id), "findings": output.get("findings", [])},
    )

    key = str(execution.task_id or execution.id)
    attempt = attempts.get(key, 0) + 1
    attempts[key] = attempt
    ctx.state["verify_attempts"] = attempts

    if attempt >= MAX_VERIFY_ATTEMPTS:
        if task is not None:
            await _transition_task(ctx, task, "failed")
        _transition_mission(ctx, mission, "BLOCKED", "verification failed repeatedly")
        ctx.mission_event(
            mission,
            "mission.blocked",
            payload={"blocking_task_ids": [str(execution.task_id)] if execution.task_id else []},
        )
        ctx.run.status = "done"
        return

    if task is not None:
        await _transition_task(ctx, task, "ready")
    _transition_mission(ctx, mission, "EXECUTING", "correction required")
    ctx.state["stage"] = "execute"
    ctx.run.next_run_at = ctx.now


# --------------------------------------------------------------------------- #
# Resume after approval (executed by the worker for durability)
# --------------------------------------------------------------------------- #


async def _resume_pending(ctx: Ctx) -> None:
    pending = ctx.state.get("pending") or {}
    decision = pending.get("decision")

    execution = await ctx.session.get(models.Execution, uuid.UUID(pending["execution_id"]))
    task = await ctx.session.get(models.MissionTask, uuid.UUID(pending["task_id"]))
    assignment = await ctx.session.get(models.AgentAssignment, uuid.UUID(pending["assignment_id"]))
    agent = await ctx.session.get(models.Agent, uuid.UUID(pending["agent_id"])) if pending.get("agent_id") else None

    if execution is None or task is None or assignment is None or agent is None:
        ctx.state.pop("pending", None)
        return

    tool = pending.get("tool", "write_file")
    specialization = pending.get("specialization", "executor")

    if decision == "grant":
        ctx.emit(
            "execution.authorization.granted",
            aggregate_type="execution",
            aggregate_id=execution.id,
            aggregate_version=_bump_exec(execution),
            actor=Actor(type="user"),
            payload={"execution_id": str(execution.id), "approval_id": pending.get("approval_id")},
        )
        await _finish_execution(ctx, await _get_mission(ctx), task, assignment, execution, agent, tool, specialization)
    else:
        execution.status = "cancelled"
        execution.finished_at = ctx.now
        assignment.state = "BLOCKED"
        await _transition_task(ctx, task, "failed")
        ctx.emit(
            "execution.authorization.denied",
            aggregate_type="execution",
            aggregate_id=execution.id,
            aggregate_version=_bump_exec(execution),
            actor=Actor(type="user"),
            payload={"execution_id": str(execution.id), "approval_id": pending.get("approval_id")},
        )

    ctx.state.pop("pending", None)
