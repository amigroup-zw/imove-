"""Mission and task state machines (pure, no I/O) — document 08 §1.

These are deterministic and exhaustively testable. The durable engine (engine.py)
uses these to validate transitions before persisting them.
"""

from __future__ import annotations

MISSION_STATES = (
    "DRAFT",
    "UNDERSTANDING",
    "PLANNING",
    "READY",
    "EXECUTING",
    "VERIFYING",
    "PAUSED",
    "COMPLETED",
    "BLOCKED",
    "FAILED",
    "CANCELLED",
)

TASK_STATES = ("pending", "ready", "in_progress", "blocked", "done", "failed", "cancelled")

# Legal mission transitions (document 08 §1 diagram).
MISSION_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"UNDERSTANDING", "CANCELLED"},
    "UNDERSTANDING": {"PLANNING", "FAILED", "CANCELLED"},
    "PLANNING": {"READY", "FAILED", "CANCELLED"},
    "READY": {"EXECUTING", "PAUSED", "CANCELLED"},
    "EXECUTING": {"VERIFYING", "BLOCKED", "FAILED", "PAUSED", "CANCELLED"},
    "VERIFYING": {"COMPLETED", "EXECUTING", "BLOCKED", "FAILED", "PAUSED", "CANCELLED"},
    "PAUSED": {"EXECUTING", "CANCELLED"},
    "BLOCKED": {"EXECUTING", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    "FAILED": set(),
    "CANCELLED": set(),
}

# Legal task transitions.
TASK_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"ready", "cancelled"},
    "ready": {"in_progress", "cancelled"},
    "in_progress": {"done", "failed", "blocked", "cancelled"},
    "blocked": {"ready", "in_progress", "cancelled"},
    "done": {"ready"},  # a verified-but-correctable task may be reopened
    "failed": {"ready", "cancelled"},  # a failed task may be retried
    "cancelled": set(),
}

# Terminal mission states.
TERMINAL_MISSION_STATES = {"COMPLETED", "FAILED", "CANCELLED"}


def can_transition_mission(current: str, target: str) -> bool:
    return current in MISSION_TRANSITIONS and target in MISSION_TRANSITIONS[current]


def assert_transition_mission(current: str, target: str) -> None:
    if not can_transition_mission(current, target):
        raise ValueError(f"Illegal mission transition: {current} -> {target}")


def can_transition_task(current: str, target: str) -> bool:
    return current in TASK_TRANSITIONS and target in TASK_TRANSITIONS[current]


def assert_transition_task(current: str, target: str) -> None:
    if not can_transition_task(current, target):
        raise ValueError(f"Illegal task transition: {current} -> {target}")
