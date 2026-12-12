"""Tests for the mission/task state machines and task-graph resolution (pure)."""

from __future__ import annotations

import pytest

from app.orchestration.machine import (
    can_transition_mission,
    can_transition_task,
    assert_transition_mission,
)
from app.orchestration.tasks import PlannedTask, has_cycle, ready_tasks


def test_mission_happy_path() -> None:
    path = ["DRAFT", "UNDERSTANDING", "PLANNING", "READY", "EXECUTING", "VERIFYING", "COMPLETED"]
    for current, nxt in zip(path, path[1:]):
        assert can_transition_mission(current, nxt), f"{current} -> {nxt}"


def test_mission_illegal_transition_rejected() -> None:
    assert not can_transition_mission("DRAFT", "EXECUTING")
    assert not can_transition_mission("COMPLETED", "EXECUTING")
    with pytest.raises(ValueError):
        assert_transition_mission("READY", "DRAFT")


def test_mission_pause_resume() -> None:
    assert can_transition_mission("EXECUTING", "PAUSED")
    assert can_transition_mission("PAUSED", "EXECUTING")


def test_task_transitions() -> None:
    assert can_transition_task("pending", "ready")
    assert can_transition_task("in_progress", "done")
    assert can_transition_task("in_progress", "failed")
    assert can_transition_task("failed", "ready")
    assert can_transition_task("done", "ready")  # correction re-open
    assert not can_transition_task("done", "in_progress")


def test_ready_tasks_respects_dependencies() -> None:
    tasks = [
        PlannedTask(0, "a", "", "researcher", []),
        PlannedTask(1, "b", "", "writer", [0]),
        PlannedTask(2, "c", "", "verifier", [1]),
    ]
    assert ready_tasks(tasks, set()) == [0]
    assert ready_tasks(tasks, {0}) == [1]
    assert ready_tasks(tasks, {0, 1}) == [2]
    assert ready_tasks(tasks, {0, 1, 2}) == []


def test_has_cycle() -> None:
    acyclic = [PlannedTask(0, "a", "", "x", [1]), PlannedTask(1, "b", "", "x", [])]
    assert not has_cycle(acyclic)

    cyclic = [PlannedTask(0, "a", "", "x", [1]), PlannedTask(1, "b", "", "x", [0])]
    assert has_cycle(cyclic)
