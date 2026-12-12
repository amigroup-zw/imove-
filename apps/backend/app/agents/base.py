"""Agent runtime adapter contract (document 07 §7)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    """A tool invocation the agent requests; validated by the Tool Gateway."""

    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class StepInput:
    """Everything a single agent step needs. No secrets, no DB access."""

    instruction: str
    specialization: str
    mission_id: str
    task_id: str | None = None
    context: dict[str, Any] = field(default_factory=dict)
    allowed_tools: list[str] = field(default_factory=list)


@dataclass
class StepResult:
    """A structured result. `output` is the typed payload the pipeline consumes."""

    output: dict[str, Any]
    tool_calls: list[ToolCall] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class AgentRuntimeAdapter(ABC):
    """Stateless adapter that computes one step."""

    name: str = "base"

    @abstractmethod
    def supports(self, capability: str) -> bool:
        """Whether this adapter can serve the given capability/specialisation."""

    @abstractmethod
    async def run_step(self, step: StepInput) -> StepResult:
        """Execute one reasoning/execution step and return a structured result."""
