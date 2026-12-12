import { API_BASE, getToken } from "./api";

/** Build a WebSocket URL from the API base (http -> ws). */
export function wsUrl(path: string, params: Record<string, string> = {}): string {
  const base = API_BASE.replace(/^http/, "ws").replace(/\/$/, "");
  const search = new URLSearchParams({ token: getToken() ?? "", ...params });
  return `${base}${path}?${search.toString()}`;
}
