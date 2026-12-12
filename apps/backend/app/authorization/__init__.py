"""Authorization — action classification (document 09 §5).

The backend, and only the backend, assigns an action class to every execution
and enforces approvals. Agents and the frontend are never trusted to set
`action_class` or `approved`/`authorized`/`verified` flags.
"""

from app.authorization.classification import (
    ACTION_CLASSES,
    ActionClass,
    classify_action,
    is_known_tool,
    requires_approval,
)

__all__ = [
    "ACTION_CLASSES",
    "ActionClass",
    "classify_action",
    "is_known_tool",
    "requires_approval",
]
