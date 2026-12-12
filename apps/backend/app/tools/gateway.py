"""Tool Gateway — the single choke point for agent tool calls (document 09 §7).

Validates every tool request against the capability allow-list and action
classification. In this foundation it enforces policy and classifies actions;
actual tool *execution* is delegated to registered tool implementations (or is
declined with a clear result when no implementation exists).
"""

from __future__ import annotations

from typing import Any

from app.authorization.classification import (
    ActionClass,
    classify_action,
    is_known_tool,
)

__all__ = ["ToolGateway", "ToolError", "classify_tool"]


class ToolError(Exception):
    """Raised when a tool request is denied by policy."""


def classify_tool(tool: str) -> ActionClass | None:
    return classify_action(tool)


class ToolGateway:
    """Validates and (where implemented) executes agent tool calls."""

    def __init__(self) -> None:
        self._implementations: dict[str, Any] = {}

    def register(self, tool: str, impl: Any) -> None:
        self._implementations[tool] = impl

    def validate(
        self,
        tool: str,
        *,
        allowed_tools: list[str],
    ) -> ActionClass:
        """Validate a tool request. Raises ToolError if denied."""
        if not is_known_tool(tool):
            raise ToolError(f"Unknown tool: {tool}")
        if allowed_tools and tool not in allowed_tools:
            raise ToolError(f"Tool '{tool}' not in agent's allow-list.")
        action_class = classify_action(tool)
        if action_class is None:
            raise ToolError(f"Unclassified tool: {tool}")
        return action_class

    async def execute(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Execute a validated tool. Returns a result dict (never raises)."""
        impl = self._implementations.get(tool)
        if impl is None:
            return {"status": "declined", "tool": tool, "reason": "no implementation registered"}
        try:
            result = impl(args)
            if hasattr(result, "__await__"):
                result = await result
            return {"status": "ok", "tool": tool, "result": result}
        except Exception as exc:  # noqa: BLE001 - tool output is untrusted data
            return {"status": "error", "tool": tool, "error": str(exc)}
