import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type WheelEvent } from "react";
import { Monitor, Plug, PlugZap, Wifi, WifiOff } from "lucide-react";

import { getToken } from "@/lib/api";
import { wsUrl } from "@/lib/ws";
import { StatusDot } from "@/components/ui/status";
import { cn } from "@/lib/utils";

type Connection = "connecting" | "connected" | "disconnected";

interface Frame {
  data: string;
  width: number;
  height: number;
}

/** Desktop Control — remote GUI control of the local BAND Desktop (document 10 §3D). */
export function DesktopControl() {
  const [session, setSession] = useState("default");
  const [connection, setConnection] = useState<Connection>("disconnected");
  const [bridgeOnline, setBridgeOnline] = useState(false);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [frameCount, setFrameCount] = useState(0);
  const [typed, setTyped] = useState("");
  const [message, setMessage] = useState("");

  const socketRef = useRef<WebSocket | null>(null);
  const surfaceRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setConnection("disconnected");
      return;
    }

    const socket = new WebSocket(wsUrl("/api/v1/desktop/ws/viewer", { session }));
    socketRef.current = socket;
    setConnection("connecting");

    socket.onopen = () => {
      setConnection("connected");
      socket.send(JSON.stringify({ type: "ping" }));
    };

    socket.onclose = () => {
      setConnection("disconnected");
      setBridgeOnline(false);
    };

    socket.onerror = () => setConnection("disconnected");

    socket.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data as string);
        if (parsed.type === "frame") {
          setFrame({ data: parsed.data, width: parsed.width, height: parsed.height });
          setFrameCount((n) => n + 1);
        } else if (parsed.type === "pong") {
          setBridgeOnline(Boolean(parsed.has_bridge));
        } else if (parsed.type === "status") {
          setMessage(String(parsed.message ?? ""));
        }
      } catch {
        /* ignore malformed messages */
      }
    };

    return () => {
      socket.close();
      socketRef.current = null;
    };
  }, [session]);

  const send = useCallback((input: Record<string, unknown>) => {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) return;
    socket.send(JSON.stringify({ type: "input", ...input }));
  }, []);

  const pointFrom = (clientX: number, clientY: number) => {
    const rect = surfaceRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return { x: 0.5, y: 0.5 };
    return {
      x: Math.min(Math.max((clientX - rect.left) / rect.width, 0), 1),
      y: Math.min(Math.max((clientY - rect.top) / rect.height, 0), 1),
    };
  };

  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const p = pointFrom(e.clientX, e.clientY);
    send({ action: "move", ...p });
  };

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    e.currentTarget.focus();
    const p = pointFrom(e.clientX, e.clientY);
    send({ action: e.button === 2 ? "rightdown" : "leftdown", ...p });
  };

  const onPointerUp = (e: PointerEvent<HTMLDivElement>) => {
    const p = pointFrom(e.clientX, e.clientY);
    send({ action: e.button === 2 ? "rightup" : "leftup", ...p });
  };

  const onWheel = (e: WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    send({ action: "scroll", delta: e.deltaY < 0 ? 1 : -1 });
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (["Tab", " ", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Backspace"].includes(e.key)) {
      e.preventDefault();
    }
    send({ action: "keydown", key: e.key.toLowerCase() });
  };

  const onKeyUp = (e: KeyboardEvent<HTMLDivElement>) => {
    send({ action: "keyup", key: e.key.toLowerCase() });
  };

  return (
    <div className="p-6">
      <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Desktop Control</h1>
          <p className="mt-1 text-sm text-fg-muted">
            Remote GUI control of the local BAND Desktop, relayed over WebSocket.
          </p>
        </div>
        <div className="flex items-center gap-3 rounded-md border border-line bg-graphite-900 px-3 py-2">
          <StatusDot state={connection === "connected" ? "COMPLETED" : connection === "connecting" ? "WAITING" : "FAILED"} pulse={connection === "connected"} />
          <span className="mono text-[10px] uppercase tracking-wide text-fg-muted">{connection}</span>
          <span className="h-4 w-px bg-line" />
          <span className="flex items-center gap-1.5 mono text-[10px] text-fg-dim">
            {bridgeOnline ? <Wifi className="h-3.5 w-3.5 text-ok" /> : <WifiOff className="h-3.5 w-3.5 text-err" />}
            bridge {bridgeOnline ? "online" : "offline"}
          </span>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-4">
        <div className="space-y-4 xl:col-span-3">
          <div
            ref={surfaceRef}
            tabIndex={0}
            onPointerMove={onPointerMove}
            onPointerDown={onPointerDown}
            onPointerUp={onPointerUp}
            onWheel={onWheel}
            onKeyDown={onKeyDown}
            onKeyUp={onKeyUp}
            onContextMenu={(e) => e.preventDefault()}
            className={cn(
              "relative flex h-[560px] items-center justify-center overflow-hidden rounded-lg border border-line bg-navy-950 outline-none",
              bridgeOnline && "cursor-crosshair",
            )}
          >
            {frame ? (
              <img
                src={`data:image/jpeg;base64,${frame.data}`}
                alt="BAND Desktop"
                draggable={false}
                className="max-h-full max-w-full select-none object-contain"
              />
            ) : (
              <div className="flex flex-col items-center gap-2 text-center">
                <Monitor className="h-8 w-8 text-fg-dim" />
                <p className="text-sm text-fg-muted">
                  {connection === "connected" ? "Waiting for the bridge…" : "Connect the bridge to see the desktop."}
                </p>
                <p className="mono max-w-md text-[10px] text-fg-dim">
                  python -m app.desktop.bridge --url http://&lt;backend&gt; --token &lt;DESKTOP_BRIDGE_TOKEN&gt;
                </p>
              </div>
            )}

            {message && (
              <div className="absolute bottom-3 left-3 rounded border border-line bg-graphite-950/90 px-2.5 py-1.5 mono text-[10px] text-fg-muted">
                {message}
              </div>
            )}
          </div>

          {frame && (
            <div className="flex items-center justify-between mono text-[10px] text-fg-dim">
              <span>{frame.width}×{frame.height}</span>
              <span>{frameCount} frames received</span>
            </div>
          )}
        </div>

        <div className="space-y-4">
          <div className="panel p-4">
            <div className="mb-3 text-[10px] font-semibold uppercase tracking-widest text-fg-dim">Session</div>
            <input
              value={session}
              onChange={(e) => setSession(e.target.value)}
              className="h-9 w-full rounded-md border border-line bg-graphite-950 px-3 mono text-xs focus:border-accent/50 focus:outline-none"
            />
            <p className="mt-2 text-[10px] text-fg-dim">Must match the bridge's --session value.</p>
          </div>

          <div className="panel p-4">
            <div className="mb-3 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-widest text-fg-dim">
              <PlugZap className="h-3.5 w-3.5 text-accent" /> Send text
            </div>
            <div className="flex gap-2">
              <input
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && typed) {
                    send({ action: "type", text: typed });
                    setTyped("");
                  }
                }}
                placeholder="Type into BAND…"
                className="h-9 min-w-0 flex-1 rounded-md border border-line bg-graphite-950 px-3 text-xs focus:border-accent/50 focus:outline-none"
              />
              <button
                onClick={() => {
                  if (typed) {
                    send({ action: "type", text: typed });
                    setTyped("");
                  }
                }}
                className="inline-flex h-9 items-center gap-1.5 rounded-md bg-accent px-3 text-xs font-medium text-graphite-950 hover:bg-accent-soft"
              >
                <Plug className="h-3.5 w-3.5" /> Send
              </button>
            </div>
          </div>

          <div className="panel p-4">
            <div className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-fg-dim">Controls</div>
            <ul className="space-y-1.5 text-[11px] text-fg-muted">
              <li>Click the screen to focus BAND Desktop.</li>
              <li>Mouse movement and clicks are relayed live.</li>
              <li>Type in the screen or use the text box above.</li>
              <li>Right-click is relayed as a right-button press.</li>
            </ul>
            <div className="mt-3 border-t border-line pt-3 mono text-[9px] leading-relaxed text-fg-dim">
              Input is scoped to the matched process window. All events are rate-limited on the server.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
