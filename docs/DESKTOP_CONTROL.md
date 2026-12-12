# Remote Desktop Control (BAND Desktop)

A local **bridge agent** captures the BAND Desktop window and injects input; the
FastAPI backend relays frames/input over WebSockets; the web app's **Desktop
Control** screen renders the stream from a remote browser.

This is why WebSockets were adopted — see **ADR-013** in `13-ARCHITECTURE_DECISION_RECORDS.md`.

```
Browser (viewer)  ── WebSocket ──▶  imove backend relay  ── WebSocket ──▶  local bridge
     frames ◀────────────────────────   (room per session)   ─────────────  JPEG frames
     input  ─────────────────────────▶                       ─────────────▶  Win32 input
```

## Setup

### 1. Generate a bridge token

```bash
openssl rand -hex 24
```

Set it on the backend as `DESKTOP_BRIDGE_TOKEN` (e.g. in `.env` or your Docker
environment). With no token configured, the bridge endpoint **fails closed**.

### 2. Start the bridge on the Windows machine running BAND Desktop

```powershell
cd apps\backend
.venv\Scripts\python.exe -m app.desktop.bridge `
  --url http://<backend-host>:8000 `
  --session default `
  --token <DESKTOP_BRIDGE_TOKEN> `
  --process band-desktop `
  --fps 12 --quality 70
```

- `--process` is a substring of the target process name (`band-desktop` by default).
- The bridge captures only that process's largest visible window.
- Input is injected only into that same window.

### 3. Open the web UI

Sign in, open **Desktop Control**, ensure the session matches (`default`), and
wait for `bridge online`. Click the screen to focus BAND Desktop, then use the
mouse/keyboard or the "Send text" box.

## Security notes

- Bridge token is a shared secret; viewers use their authenticated session.
- Tokens travel in the WebSocket query string — **use TLS in production**.
- Input is rate-limited and scoped to the matched process window.
- The bridge cannot read arbitrary files or inject into other windows.

## Verification

- `tests/test_desktop.py` covers the pure coordinate mapping.
- Both WS endpoints were verified to reject bad tokens with close code `4401`.
- The bridge was verified to detect a running `band-desktop` window on Windows.
