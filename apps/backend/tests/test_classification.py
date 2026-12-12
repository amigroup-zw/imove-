"""Tests for action classification (pure)."""

from __future__ import annotations

from app.authorization.classification import classify_action, requires_approval


def test_classify_read_only() -> None:
    assert classify_action("web_search") == "read_only"
    assert classify_action("read_file") == "read_only"


def test_classify_reversible() -> None:
    assert classify_action("write_file") == "reversible"
    assert classify_action("create_draft") == "reversible"


def test_classify_risky() -> None:
    assert classify_action("send_email") == "external_communication"
    assert classify_action("delete_file") == "irreversible"
    assert classify_action("make_payment") == "financial"


def test_unknown_tool_is_none() -> None:
    assert classify_action("do_whatever") is None


def test_requires_approval() -> None:
    assert not requires_approval("read_only")
    assert not requires_approval("reversible")
    assert requires_approval("external_communication")
    assert requires_approval("irreversible")
    assert requires_approval("financial")
