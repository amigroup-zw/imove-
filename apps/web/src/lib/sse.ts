/** SSE client via fetch streaming.

Using fetch (rather than the browser EventSource) lets us send the bearer token
in the Authorization header and manage `Last-Event-ID` reconnect explicitly
(document 05 §10, document 06 §8).
*/

import { API_BASE, getToken } from "./api";
import type { EventEnvelope } from "./types";

export interface StreamOptions {
  onEvent: (event: EventEnvelope) => void;
  onStatus?: (connected: boolean) => void;
}

interface ParsedEvent {
  id?: string;
  event?: string;
  data?: string;
}

export class EventStream {
  private controller: AbortController | null = null;
  private closed = false;
  private lastEventId: string | null = null;
  private retryDelay = 500;

  constructor(
    private path: string,
    private options: StreamOptions,
  ) {}

  start(): void {
    this.closed = false;
    void this.connect();
  }

  private async connect(): Promise<void> {
    if (this.closed) return;

    this.controller = new AbortController();
    const headers: Record<string, string> = {
      Accept: "text/event-stream",
      "Cache-Control": "no-cache",
    };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (this.lastEventId) headers["Last-Event-ID"] = this.lastEventId;

    try {
      const res = await fetch(`${API_BASE}${this.path}`, {
        headers,
        signal: this.controller.signal,
      });

      if (!res.ok || !res.body) {
        throw new Error(`stream error ${res.status}`);
      }

      this.options.onStatus?.(true);
      this.retryDelay = 500;

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (!this.closed) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let boundary = buffer.indexOf("\n\n");
        while (boundary !== -1) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          this.handleBlock(this.parseBlock(block));
          boundary = buffer.indexOf("\n\n");
        }
      }
    } catch (err) {
      if (this.closed) return;
      this.options.onStatus?.(false);
      this.retryDelay = Math.min(this.retryDelay * 2, 15000);
      await new Promise((r) => setTimeout(r, this.retryDelay));
      void this.connect();
    }
  }

  private parseBlock(block: string): ParsedEvent {
    const parsed: ParsedEvent = { data: "" };
    const lines = block.split("\n");
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith(":")) continue; // comment / heartbeat
      const colon = line.indexOf(":");
      if (colon === -1) continue;
      const field = line.slice(0, colon);
      const value = line.slice(colon + 1).replace(/^ /, "");
      if (field === "id") parsed.id = value;
      else if (field === "event") parsed.event = value;
      else if (field === "data") dataLines.push(value);
    }
    parsed.data = dataLines.join("\n");
    return parsed;
  }

  private handleBlock(block: ParsedEvent): void {
    if (block.id) this.lastEventId = block.id;
    if (!block.data) return;
    try {
      const event = JSON.parse(block.data) as EventEnvelope;
      if (event && event.type) this.options.onEvent(event);
    } catch {
      /* ignore malformed payload */
    }
  }

  close(): void {
    this.closed = true;
    this.controller?.abort();
    this.controller = null;
  }
}

export function openStream(path: string, options: StreamOptions): EventStream {
  const stream = new EventStream(path, options);
  stream.start();
  return stream;
}
