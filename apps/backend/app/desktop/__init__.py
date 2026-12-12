"""Remote desktop control: relay, local bridge agent, and pure geometry helpers."""

from app.desktop.relay import DesktopRelay, Room, normalize_point, to_screen_point

__all__ = ["DesktopRelay", "Room", "normalize_point", "to_screen_point"]
