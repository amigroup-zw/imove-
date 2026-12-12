"""Task-graph dependency resolution (pure).

Tasks reference their dependencies by index (`depends_on`) in the planner output;
the durable `task_dependencies` table stores hard edges. This module computes
which tasks are ready given the set of completed tasks.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlannedTask:
    index: int
    title: str
    description: str
    requires: str
    depends_on: list[int]


def ready_tasks(tasks: list[PlannedTask], completed_indices: set[int]) -> list[int]:
    """Indices of tasks whose hard dependencies are all complete and which are
    not themselves complete."""
    ready: list[int] = []
    for task in tasks:
        if task.index in completed_indices:
            continue
        if all(dep in completed_indices for dep in task.depends_on):
            ready.append(task.index)
    return ready


def next_task_indices(
    tasks: list[PlannedTask],
    completed_indices: set[int],
    in_progress_indices: set[int],
) -> list[int]:
    """Ready tasks that are not already in progress (for assignment)."""
    in_any = completed_indices | in_progress_indices
    return [i for i in ready_tasks(tasks, completed_indices) if i not in in_progress_indices]


def has_cycle(tasks: list[PlannedTask]) -> bool:
    """Detect dependency cycles (defensive; planner output must be a DAG)."""
    n = len(tasks)
    color = [0] * n  # 0 = white, 1 = gray, 2 = black

    def visit(i: int) -> bool:
        color[i] = 1
        for dep in tasks[i].depends_on:
            if dep < 0 or dep >= n:
                return True  # out-of-range dependency is also invalid
            if color[dep] == 1:
                return True
            if color[dep] == 0 and visit(dep):
                return True
        color[i] = 2
        return False

    for i in range(n):
        if color[i] == 0 and visit(i):
            return True
    return False
