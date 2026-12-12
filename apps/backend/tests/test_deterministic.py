"""Tests for the deterministic agent adapter (pure)."""

from __future__ import annotations

import pytest

from app.agents.base import StepInput
from app.agents.deterministic import DeterministicAdapter

pytestmark = pytest.mark.asyncio


def _step(specialization: str, **ctx) -> StepInput:
    return StepInput(
        instruction="Research the topic",
        specialization=specialization,
        mission_id="00000000-0000-0000-0000-000000000001",
        context=ctx,
    )


async def test_planner_returns_tasks() -> None:
    adapter = DeterministicAdapter()
    result = await adapter.run_step(_step("planner"))
    assert result.ok
    assert len(result.output["tasks"]) == 2
    # dependency structure: draft depends on research
    assert result.output["tasks"][1]["depends_on"] == ["0"]


async def test_verifier_passes_relevant_output() -> None:
    adapter = DeterministicAdapter()
    result = await adapter.run_step(
        _step("verifier", execution={"result": "Research the topic: done"})
    )
    assert result.output["verdict"] == "passed"


async def test_verifier_rejects_irrelevant_output() -> None:
    adapter = DeterministicAdapter()
    result = await adapter.run_step(_step("verifier", execution={"result": "something else"}))
    assert result.output["verdict"] == "rejected"


async def test_evaluator_requires_evidence() -> None:
    adapter = DeterministicAdapter()
    no_evidence = await adapter.run_step(_step("evaluator", proposal={"title": "x"}))
    assert no_evidence.output["verdict"] == "abstain"

    with_evidence = await adapter.run_step(
        _step("evaluator", proposal={"title": "x"}, evidence_ids=["e1"])
    )
    assert with_evidence.output["verdict"] == "support"


async def test_supports_only_known_specialisations() -> None:
    adapter = DeterministicAdapter()
    assert adapter.supports("planner")
    assert not adapter.supports("unknown_thing")
