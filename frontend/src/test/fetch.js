// Fake fetch for tests: mockFetch({"POST /auth/login": {status: 200, body: {...}}, "GET /auth/me": ...})
// A value can also be a function (url, init) -> {status, body}. Unknown routes answer 404.
import { vi } from "vitest";

export const API = "http://api.test";

export function mockFetch(routes) {
  const fn = vi.fn(async (url, init = {}) => {
    const u = new URL(url);
    const key = `${(init.method || "GET").toUpperCase()} ${u.pathname}`;
    let r = routes[key] ?? { status: 404, body: { error: `no mock for ${key}` } };
    if (typeof r === "function") r = r(url, init);
    const status = r.status ?? 200;
    return new Response(r.body === undefined ? null : JSON.stringify(r.body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

export const users = {
  driver: { id: 3, email: "driver1@demo.in", name: "Ravi", role: "driver", is_active: true, created_at: "2026-12-17T08:00:00Z" },
  inspector: { id: 2, email: "insp@demo.in", name: "Meena", role: "inspector", is_active: true, created_at: "2026-12-17T08:00:00Z" },
  admin: { id: 1, email: "admin@demo.in", name: "Admin", role: "admin", is_active: true, created_at: "2026-12-17T08:00:00Z" },
};

export function loginAs(role) {
  localStorage.setItem("token", `token-${role}`);
  return { "GET /auth/me": { body: users[role] } };
}
