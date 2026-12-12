"""Agent runtime adapters.

imove owns orchestration; adapters own *how a single reasoning/execution step is
computed*. Adapters are stateless between calls, receive no secrets, and get
tool access only through the Tool Gateway (document 07 §7).
"""

from app.agents.base import (
    AgentRuntimeAdapter,
    StepInput,
    StepResult,
    ToolCall,
)
from app.agents.deterministic import DeterministicAdapter
from app.agents.registry import get_adapter, register_adapter

__all__ = [
    "AgentRuntimeAdapter",
    "StepInput",
    "StepResult",
    "ToolCall",
    "DeterministicAdapter",
    "get_adapter",
    "register_adapter",
]
