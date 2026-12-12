"""Local desktop bridge agent.

Runs on the machine where BAND Desktop is open. It:
  1. finds the BAND Desktop window,
  2. captures that window's rectangle as JPEG frames,
  3. sends frames to the imove backend over WebSocket,
  4. receives input events and injects them into the same window.

Windows-only (uses Win32 via ctypes). The bridge never reads arbitrary files and
never injects input into windows other than the matched process.

Run:  python -m app.desktop.bridge --url http://localhost:8000 --token <bridge-token>
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import time
from typing import Any

from app.desktop.relay import Rect, to_screen_point

try:
    import ctypes
    from ctypes import wintypes

    from PIL import ImageGrab
    import websockets
except ImportError as exc:  # pragma: no cover - platform/dependency guard
    raise SystemExit(
        "The desktop bridge requires Windows, pillow and websockets.\n"
        "Install with: pip install pillow websockets"
    ) from exc


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# Virtual-key map for named keys (single characters fall back to ord(char)).
_VK: dict[str, int] = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10,
    "control": 0x11, "ctrl": 0x11, "alt": 0x12, "escape": 0x1B, "esc": 0x1B,
    "space": 0x20, "pageup": 0x21, "pagedown": 0x22, "end": 0x23,
    "home": 0x24, "arrowleft": 0x25, "arrowup": 0x26, "arrowright": 0x27,
    "arrowdown": 0x28, "delete": 0x2E,
}

_KEYEVENTF_KEYUP = 0x0002
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_WHEEL = 0x0800


def _process_name(pid: int) -> str:
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    buf = ctypes.create_unicode_buffer(260)
    size = wintypes.DWORD(len(buf))
    ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    if not ok:
        return ""
    return buf.value.rsplit("\\", 1)[-1].lower()


def find_window(process_substring: str) -> tuple[int, Rect] | None:
    """Find the largest visible window belonging to a process whose name matches."""
    found: list[tuple[int, Rect]] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = _process_name(pid.value)
        if process_substring.lower() in name:
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            if rect.right > rect.left and rect.bottom > rect.top:
                found.append((hwnd, (rect.left, rect.top, rect.right, rect.bottom)))
        return True

    user32.EnumWindows(_WNDENUMPROC(callback), 0)
    if not found:
        return None
    return max(found, key=lambda item: (item[1][2] - item[1][0]) * (item[1][3] - item[1][1]))


def current_rect(hwnd: int) -> Rect:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return (rect.left, rect.top, rect.right, rect.bottom)


def inject(hwnd: int, message: dict[str, Any]) -> None:
    action = message.get("action")
    rect = current_rect(hwnd)

    if action == "focus":
        user32.SetForegroundWindow(hwnd)
        return

    if action == "move":
        x, y = to_screen_point(float(message["x"]), float(message["y"]), rect)
        user32.SetCursorPos(x, y)
        return

    if action in ("leftup", "leftdown", "click", "rightup", "rightdown", "scroll"):
        if action == "scroll":
            user32.mouse_event(_MOUSEEVENTF_WHEEL, 0, 0, int(message.get("delta", 0)) * 120, 0)
            return
        flag = {
            "leftdown": _MOUSEEVENTF_LEFTDOWN,
            "leftup": _MOUSEEVENTF_LEFTUP,
            "click": _MOUSEEVENTF_LEFTDOWN,
            "rightdown": _MOUSEEVENTF_RIGHTDOWN,
            "rightup": _MOUSEEVENTF_RIGHTUP,
        }[action]
        if action == "click":
            user32.mouse_event(_MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            time.sleep(0.03)
            user32.mouse_event(_MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        else:
            user32.mouse_event(flag, 0, 0, 0, 0)
        return

    if action in ("keydown", "keyup", "type"):
        if action == "type":
            for char in str(message.get("text", "")):
                _key(char, "keydown")
                _key(char, "keyup")
        else:
            _key(str(message.get("key", "")), action)
        return


def _key(key: str, action: str) -> None:
    lowered = key.lower()
    vk = _VK.get(lowered)
    if vk is None and len(key) == 1:
        vk = ord(key.upper())
    if vk is None:
        return
    flags = _KEYEVENTF_KEYUP if action == "keyup" else 0
    user32.keybd_event(vk, 0, flags, 0)


async def capture_loop(ws: Any, process: str, fps: float, quality: int) -> None:
    interval = 1.0 / max(fps, 1.0)
    last_error = ""
    while True:
        match = find_window(process)
        if match is None:
            message = "bridge: target window not found"
            if message != last_error:
                await ws.send(json.dumps({"type": "status", "message": message}))
                last_error = message
            await asyncio.sleep(1.0)
            continue

        hwnd, rect = match
        try:
            image = ImageGrab.grab(bbox=rect, all_screens=True)
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=quality)
            frame = base64.b64encode(buffer.getvalue()).decode("ascii")
            await ws.send(
                json.dumps(
                    {
                        "type": "frame",
                        "data": frame,
                        "width": image.width,
                        "height": image.height,
                        "ts": time.time(),
                    }
                )
            )
            if last_error:
                last_error = ""
                await ws.send(json.dumps({"type": "status", "message": "bridge: connected"}))
        except Exception as exc:  # noqa: BLE001 - transient capture errors retried
            message = f"bridge: capture error: {exc}"
            if message != last_error:
                await ws.send(json.dumps({"type": "status", "message": message}))
                last_error = message
        await asyncio.sleep(interval)


async def input_loop(ws: Any, process: str) -> None:
    async for raw in ws:
        try:
            message = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if message.get("type") != "input":
            continue
        match = find_window(process)
        if match is None:
            continue
        inject(match[0], message)


async def run(args: argparse.Namespace) -> None:
    url = args.url.rstrip("/") + "/api/v1/desktop/ws/bridge"
    url += f"?session={args.session}&token={args.token}"
    print(f"[imove] bridge connecting to {args.url} (session={args.session})")
    async with websockets.connect(url, max_size=2**22) as ws:
        await asyncio.gather(
            capture_loop(ws, args.process, args.fps, args.quality),
            input_loop(ws, args.process),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="imove desktop bridge (Windows)")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--session", default="default")
    parser.add_argument("--token", required=True, help="Desktop bridge token")
    parser.add_argument("--process", default="band-desktop", help="Process name substring to capture")
    parser.add_argument("--fps", type=float, default=12.0)
    parser.add_argument("--quality", type=int, default=70)
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
