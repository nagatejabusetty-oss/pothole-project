import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";
import { api } from "./api";
import { API, loginAs, mockFetch, users } from "./test/fetch";
import { renderAt } from "./test/render";

beforeEach(() => vi.stubEnv("VITE_API_URL", API));

const where = () => screen.getByTestId("where").textContent;

async function logIn(email = "x@demo.in", password = "secret123") {
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText(/email/i), email);
  await u.type(screen.getByLabelText(/password/i), password);
  await u.click(screen.getByRole("button", { name: /log in/i }));
}

describe("login sends each role to its page", () => {
  test.each([
    ["driver", "/drive"],
    ["inspector", "/inspect"],
    ["admin", "/admin"],
  ])("%s goes to %s", async (role, page) => {
    mockFetch({
      "POST /auth/login": { body: { access_token: `token-${role}`, token_type: "bearer", user: users[role] } },
      "GET /auth/me": { body: users[role] },
    });
    renderAt("/login");
    await logIn();
    await waitFor(() => expect(where()).toBe(page));
    expect(localStorage.getItem("token")).toBe(`token-${role}`);
  });
});

test("wrong password shows the server error and stays on /login", async () => {
  mockFetch({ "POST /auth/login": { status: 401, body: { error: "wrong email or password" } } });
  renderAt("/login");
  await logIn();
  expect(await screen.findByRole("alert")).toHaveTextContent("wrong email or password");
  expect(where()).toBe("/login");
});

test("401 from any call sends the user back to /login and removes the token", async () => {
  mockFetch({ "GET /auth/me": { status: 401, body: { error: "invalid or expired token" } } });
  localStorage.setItem("token", "old-token");
  renderAt("/admin");
  await waitFor(() => expect(where()).toBe("/login"));
  expect(localStorage.getItem("token")).toBeNull();
});

test("a 401 later (not at load) also logs out", async () => {
  mockFetch(loginAs("admin"));
  renderAt("/admin");
  await waitFor(() => expect(where()).toBe("/admin"));
  mockFetch({ "GET /anything": { status: 401, body: { error: "expired" } } });
  await expect(api("/anything")).rejects.toThrow("expired");
  await waitFor(() => expect(where()).toBe("/login"));
  expect(localStorage.getItem("token")).toBeNull();
});

test("driver opening /admin is sent away to /drive", async () => {
  mockFetch(loginAs("driver"));
  renderAt("/admin");
  await waitFor(() => expect(where()).toBe("/drive"));
});

test("inspector opening /admin/users is sent away to /inspect", async () => {
  mockFetch(loginAs("inspector"));
  renderAt("/admin/users");
  await waitFor(() => expect(where()).toBe("/inspect"));
});

test("no token opening a page goes to /login", async () => {
  mockFetch({});
  renderAt("/drive");
  await waitFor(() => expect(where()).toBe("/login"));
});

test("logged-in user opening /login goes to their page", async () => {
  mockFetch(loginAs("inspector"));
  renderAt("/login");
  await waitFor(() => expect(where()).toBe("/inspect"));
});

test("register makes a driver account, logs in and opens /drive", async () => {
  const f = mockFetch({
    "POST /auth/register": { status: 201, body: users.driver },
    "POST /auth/login": { body: { access_token: "t", token_type: "bearer", user: users.driver } },
    "GET /auth/me": { body: users.driver },
  });
  renderAt("/register");
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText(/name/i), "Ravi");
  await u.type(screen.getByLabelText(/email/i), "driver1@demo.in");
  await u.type(screen.getByLabelText(/password/i), "secret123");
  await u.click(screen.getByRole("button", { name: /create account/i }));
  await waitFor(() => expect(where()).toBe("/drive"));
  const reg = f.mock.calls.find(([url]) => url.endsWith("/auth/register"));
  expect(JSON.parse(reg[1].body)).toEqual({ name: "Ravi", email: "driver1@demo.in", password: "secret123" });
});

test("register error (duplicate email) is shown", async () => {
  mockFetch({ "POST /auth/register": { status: 409, body: { error: "email already registered" } } });
  renderAt("/register");
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText(/name/i), "Ravi");
  await u.type(screen.getByLabelText(/email/i), "driver1@demo.in");
  await u.type(screen.getByLabelText(/password/i), "secret123");
  await u.click(screen.getByRole("button", { name: /create account/i }));
  expect(await screen.findByRole("alert")).toHaveTextContent("email already registered");
});

describe("api.js", () => {
  test("adds the Authorization header and uses VITE_API_URL", async () => {
    const f = mockFetch({ "GET /api/auth/me": { body: users.admin } }); // base URL ends in /api
    localStorage.setItem("token", "abc");
    vi.stubEnv("VITE_API_URL", "https://example.in/api");
    await api("/auth/me");
    const [url, init] = f.mock.calls[0];
    expect(url).toBe("https://example.in/api/auth/me");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer abc");
  });

  test("no token -> no Authorization header", async () => {
    const f = mockFetch({ "POST /auth/login": { body: {} } });
    await api("/auth/login", { method: "POST", body: { a: 1 } });
    expect(new Headers(f.mock.calls[0][1].headers).has("Authorization")).toBe(false);
  });

  test("error JSON becomes an Error with the server text and status", async () => {
    mockFetch({ "GET /potholes/9": { status: 404, body: { error: "pothole not found" } } });
    await expect(api("/potholes/9")).rejects.toMatchObject({ message: "pothole not found", status: 404 });
  });
});
