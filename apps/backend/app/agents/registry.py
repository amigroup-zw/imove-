"""Adapter registry — maps `agents.runtime_adapter` strings to adapters.

`deterministic` is always available. `pydanticai` is registered lazily so that
the backend runs without the optional PydanticAI dependency installed.
"""

from __future__ import annotations

from app.agents.base import AgentRuntimeAdapter
from app.agents.deterministic import DeterministicAdapter

_registry: dict[str, AgentRuntimeAdapter] = {}

register_adapter = _registry.__setitem__

register_adapter("deterministic", DeterministicAdapter())


def get_adapter(name: str) -> AgentRuntimeAdapter:
    if name not in _registry:
        if name == "pydanticai":
            _load_pydanticai()
        if name not in _registry:
            available = ", ".join(sorted(_registry))
            raise KeyError(
                f"Unknown runtime adapter '{name}'. Available: {available}"
            )
    return _registry[name]


def available_adapters() -> list[str]:
    return sorted(_registry)


def _load_pydanticai() -> None:
    """Import and register the PydanticAI adapter on first use."""
    from app.agents.pydanticai_adapter import PydanticAIAgentAdapter

    register_adapter("pydanticai", PydanticAIAgentAdapter())
