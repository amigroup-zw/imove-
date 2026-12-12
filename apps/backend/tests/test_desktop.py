"""Tests for the desktop relay geometry helpers (pure)."""

from __future__ import annotations

import pytest

from app.desktop.relay import normalize_point, to_screen_point

RECT = (100, 200, 1100, 800)  # 1000 x 600


def test_center_of_frame_maps_to_center_of_window() -> None:
    assert to_screen_point(0.5, 0.5, RECT) == (600, 500)


def test_corners_map_to_window_corners() -> None:
    assert to_screen_point(0.0, 0.0, RECT) == (100, 200)
    assert to_screen_point(1.0, 1.0, RECT) == (1100, 800)


def test_points_are_clamped() -> None:
    assert to_screen_point(-1.0, 2.0, RECT) == (100, 800)


def test_normalize_round_trip() -> None:
    nx, ny = normalize_point(600, 500, RECT)
    assert nx == pytest.approx(0.5)
    assert ny == pytest.approx(0.5)
    assert to_screen_point(nx, ny, RECT) == (600, 500)


def test_degenerate_rect_does_not_crash() -> None:
    assert to_screen_point(0.5, 0.5, (0, 0, 0, 0)) == (0, 0)
