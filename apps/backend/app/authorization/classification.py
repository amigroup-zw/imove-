"""Action classification (document 04 §7, document 09 §5).

The classification is a single, testable pure function. It maps a tool to one of
five action classes and decides whether human approval is required.
"""

from __future__ import annotations

from typing import Literal

ActionClass = Literal[
    "read_only",
    "reversible",
    "external_communication",
    "irreversible",
    "financial",
]

ACTION_CLASSES: tuple[ActionClass, ...] = (
    "read_only",
    "reversible",
    "external_communication",
    "irreversible",
    "financial",
)

# Tool -> action class. Tools not listed here are denied by the Tool Gateway.
TOOL_CLASSES: dict[str, ActionClass] = {
    # read-only
    "web_search": "read_only",
    "read_file": "read_only",
    "list_files": "read_only",
    "search_knowledge": "read_only",
    "query_database": "read_only",
    # reversible
    "write_file": "reversible",
    "create_draft": "reversible",
    "create_note": "reversible",
    "edit_file": "reversible",
    # external communication
    "send_email": "external_communication",
    "post_message": "external_communication",
    "send_webhook": "external_communication",
    # irreversible
    "delete_file": "irreversible",
    "delete_record": "irreversible",
    "overwrite_source": "irreversible",
    "publish": "irreversible",
    "execute_shell": "irreversible",
    # financial / sensitive
    "spend": "financial",
    "transfer": "financial",
    "make_payment": "financial",
    "use_credential": "financial",
}


def classify_action(tool: str) -> ActionClass | None:
    """Return the action class for a tool, or None if the tool is unknown."""
    return TOOL_CLASSES.get(tool)


def requires_approval(action_class: ActionClass) -> bool:
    """Whether this class requires human approval before execution."""
    return action_class in ("external_communication", "irreversible", "financial")


def is_known_tool(tool: str) -> bool:
    return tool in TOOL_CLASSES
