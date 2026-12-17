// The ONE helper for backend calls. Adds the JWT, turns {"error": "..."} into an Error,
// and on any 401 (except a wrong-password login) removes the token and tells the app to log out.
export const TOKEN_KEY = "token";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Read at call time (not at import), so tests and builds can set VITE_API_URL.
export function baseUrl() {
  return (import.meta.env.VITE_API_URL || "http://localhost:4000").replace(/\/$/, "");
}

/**
 * api("/potholes", { method, body, headers, raw })
 * body is sent as JSON unless raw = true (then it is sent as is, e.g. gzip bytes).
 */
export async function api(path, { method = "GET", body, headers = {}, raw = false, signal } = {}) {
  const h = new Headers(headers);
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) h.set("Authorization", `Bearer ${token}`);
  let payload = body;
  if (body !== undefined && !raw) {
    h.set("Content-Type", "application/json");
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(baseUrl() + path, { method, headers: h, body: payload, signal });
  } catch (e) {
    if (e?.name === "AbortError") throw e;
    throw new ApiError("Cannot reach the server. Check your internet.", 0);
  }
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/login")) {
      localStorage.removeItem(TOKEN_KEY);
      window.dispatchEvent(new Event("auth:logout"));
    }
    throw new ApiError(data?.error || `Request failed (${res.status})`, res.status);
  }
  return data;
}
