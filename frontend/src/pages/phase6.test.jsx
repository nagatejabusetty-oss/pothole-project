import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";
import { StatusBadge, SeverityBadge, STATUS_LABEL } from "../components/Badges";
import { detail, noNotes, pothole, summary } from "../test/data";
import { API, loginAs, mockFetch, users } from "../test/fetch";
import { renderAt } from "../test/render";
import { setScreenWidth } from "../test/screen";

beforeEach(() => {
  vi.stubEnv("VITE_API_URL", API);
  vi.stubGlobal("confirm", () => true);
});

const body = (f, method, path) => {
  const call = f.mock.calls.find(([u, i]) => new URL(u).pathname === path && (i?.method || "GET") === method);
  expect(call, `${method} ${path} was not called`).toBeTruthy();
  return JSON.parse(call[1].body);
};

const adminDashboard = (over = {}) => ({
  ...loginAs("admin"), ...noNotes,
  "GET /dashboard/summary": { body: summary },
  "GET /potholes/nearby": { body: [pothole(), pothole({ id: 13, status: "confirmed", severity_level: "high", vehicle_count: 5 })] },
  ...over,
});

// ---------- badges ----------

describe("status badge shows text and colour for every status", () => {
  test.each(Object.keys(STATUS_LABEL))("%s", (s) => {
    render(<StatusBadge status={s} />);
    const b = screen.getByText(STATUS_LABEL[s]);
    expect(b).toHaveClass(`text-status-${s}`);
  });

  test("every status has its own label", () => {
    const labels = Object.values(STATUS_LABEL);
    expect(new Set(labels).size).toBe(7);
  });

  test("severity badge shows the level as text, not only colour", () => {
    render(<SeverityBadge level="high" />);
    expect(screen.getByText(/high/i)).toHaveClass("text-severity-high");
  });
});

// ---------- dashboard ----------

test("dashboard shows the numbers from /dashboard/summary", async () => {
  mockFetch(adminDashboard());
  renderAt("/admin");
  const card = async (name) => within(await screen.findByRole("group", { name })).getByText;
  expect((await card("Total potholes"))("6")).toBeInTheDocument();
  expect((await card("Pending inspections"))("3")).toBeInTheDocument();
  expect((await card("Vehicles affected"))("7")).toBeInTheDocument();
  expect((await card("Detections today"))("4")).toBeInTheDocument();
  expect((await card("Filtered near bumps today"))("2")).toBeInTheDocument();
  expect((await card("Avg days to fix"))("4.0")).toBeInTheDocument();
});

test("dashboard error from the server is shown", async () => {
  mockFetch(adminDashboard({ "GET /dashboard/summary": { status: 500, body: { error: "internal error" } } }));
  renderAt("/admin");
  expect(await screen.findByText("internal error")).toBeInTheDocument();
});

test("pothole table on a laptop, cards on a phone (390 px)", async () => {
  mockFetch(adminDashboard());
  renderAt("/admin");
  expect(await screen.findByRole("table")).toBeInTheDocument();
  setScreenWidth(390);
  renderAt("/admin");
  const lists = await screen.findAllByRole("list", { name: "Potholes" });
  expect(within(lists.at(-1)).getAllByRole("listitem")).toHaveLength(2);
});

test("table sorts by vehicles when the header is clicked", async () => {
  mockFetch(adminDashboard());
  renderAt("/admin");
  const table = await screen.findByRole("table");
  await userEvent.click(within(table).getByRole("button", { name: /vehicles/i }));
  await userEvent.click(within(table).getByRole("button", { name: /vehicles/i }));
  const firstRow = within(table).getAllByRole("row")[1];
  expect(firstRow).toHaveTextContent("#13"); // 5 vehicles first when sorted high -> low
});

test("status filter keeps only that status", async () => {
  mockFetch(adminDashboard());
  renderAt("/admin");
  await screen.findByRole("table");
  await userEvent.selectOptions(screen.getByLabelText(/show/i), "confirmed");
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  expect(rows).toHaveLength(2); // header + #13
});

test("notification bell shows the unread count", async () => {
  mockFetch(adminDashboard({
    "GET /notifications": { body: { unread_count: 2, items: [
      { id: 1, pothole_id: 12, type: "threshold_reached", message: "Pothole #12 needs inspection.", read_at: null, created_at: "2026-12-17T08:20:02Z" },
      { id: 2, pothole_id: 13, type: "severity_grew", message: "Pothole #13 grew.", read_at: null, created_at: "2026-12-17T08:21:02Z" },
    ] } },
  }));
  renderAt("/admin");
  expect(await screen.findByRole("button", { name: "Notifications: 2 unread" })).toBeInTheDocument();
});

// ---------- inspector ----------

const inspectorDetail = (over = {}, post) => ({
  ...loginAs("inspector"), ...noNotes,
  "GET /potholes/12": { body: detail({ assigned_inspector_id: users.inspector.id, ...over }) },
  "GET /potholes/12/history": { body: [] },
  ...(post ? { "POST /potholes/12/inspections": post } : {}),
});

test("inspector queue lists assigned potholes", async () => {
  mockFetch({ ...loginAs("inspector"), ...noNotes, "GET /inspections/queue": { body: [pothole(), pothole({ id: 14, status: "reopened" })] } });
  renderAt("/inspect");
  const list = await screen.findByRole("list", { name: "Inspection queue" });
  expect(within(list).getAllByRole("listitem")).toHaveLength(2);
  expect(within(list).getByText("Reopened")).toBeInTheDocument();
});

test("empty queue shows a clear message", async () => {
  mockFetch({ ...loginAs("inspector"), ...noNotes, "GET /inspections/queue": { body: [] } });
  renderAt("/inspect");
  expect(await screen.findByText(/nothing to inspect/i)).toBeInTheDocument();
});

test("real / fake form sends the right body", async () => {
  const f = mockFetch(inspectorDetail({}, { status: 201, body: { inspection: {}, pothole: pothole({ status: "confirmed" }) } }));
  renderAt("/inspect/12");
  const u = userEvent.setup();
  await u.click(await screen.findByRole("radio", { name: "Real" }));
  await u.selectOptions(screen.getByLabelText(/observed level/i), "high");
  await u.type(screen.getByLabelText(/notes/i), "deep, 20 cm");
  await u.click(screen.getByRole("button", { name: /save inspection/i }));
  await waitFor(() => expect(body(f, "POST", "/potholes/12/inspections")).toEqual({ verdict: "real", observed_level: "high", notes: "deep, 20 cm" }));
});

test("fake without level / notes sends only the verdict", async () => {
  const f = mockFetch(inspectorDetail({}, { status: 201, body: { inspection: {}, pothole: pothole({ status: "rejected" }) } }));
  renderAt("/inspect/12");
  await userEvent.click(await screen.findByRole("radio", { name: "Fake" }));
  await userEvent.click(screen.getByRole("button", { name: /save inspection/i }));
  await waitFor(() => expect(body(f, "POST", "/potholes/12/inspections")).toEqual({ verdict: "fake" }));
});

test("server error text from the inspection form is shown", async () => {
  mockFetch(inspectorDetail({}, { status: 409, body: { error: "cannot go from detected to confirmed" } }));
  renderAt("/inspect/12");
  await userEvent.click(await screen.findByRole("radio", { name: "Real" }));
  await userEvent.click(screen.getByRole("button", { name: /save inspection/i }));
  expect(await screen.findByRole("alert")).toHaveTextContent("cannot go from detected to confirmed");
});

test("inspector not assigned sees no inspection form", async () => {
  mockFetch(inspectorDetail({ assigned_inspector_id: 999 }));
  renderAt("/inspect/12");
  await screen.findByText(/pothole #12/i);
  expect(screen.queryByRole("button", { name: /save inspection/i })).toBeNull();
});

test("inspector marks a repair_scheduled pothole fixed", async () => {
  const f = mockFetch({ ...inspectorDetail({ status: "repair_scheduled" }),
    "PATCH /potholes/12/fixed": { body: pothole({ status: "fixed" }) } });
  renderAt("/inspect/12");
  await userEvent.click(await screen.findByRole("button", { name: /mark fixed/i }));
  await waitFor(() => expect(body(f, "PATCH", "/potholes/12/fixed")).toEqual({}));
});

// ---------- admin detail ----------

const adminDetail = (over = {}, more = {}) => ({
  ...loginAs("admin"), ...noNotes,
  "GET /potholes/12": { body: detail(over) },
  "GET /potholes/12/history": { body: [
    { day: "2026-12-10", speed_band: "mid", reports: 3, avg_severity: 1.9, max_severity: 2.1 },
    { day: "2026-12-17", speed_band: "mid", reports: 3, avg_severity: 2.9, max_severity: 3.1 },
  ] },
  "GET /admin/users": { body: [users.admin, users.inspector, users.driver] },
  ...more,
});

test("admin assigns an inspector", async () => {
  const f = mockFetch(adminDetail({}, { "PATCH /potholes/12/assign": { body: pothole({ assigned_inspector_id: 2 }) } }));
  renderAt("/admin/potholes/12");
  const select = await screen.findByLabelText(/inspector/i);
  await waitFor(() => expect(within(select).getAllByRole("option").length).toBe(2)); // placeholder + Meena (no admin / driver)
  await userEvent.selectOptions(select, "2");
  await userEvent.click(screen.getByRole("button", { name: /^assign$/i }));
  await waitFor(() => expect(body(f, "PATCH", "/potholes/12/assign")).toEqual({ inspector_id: 2 }));
});

test("admin schedules a repair with a date", async () => {
  const f = mockFetch(adminDetail({ status: "confirmed" }, { "PATCH /potholes/12/schedule-repair": { body: pothole({ status: "repair_scheduled" }) } }));
  renderAt("/admin/potholes/12");
  const date = await screen.findByLabelText(/repair by/i);
  await userEvent.clear(date);
  await userEvent.type(date, "2026-12-24");
  await userEvent.click(screen.getByRole("button", { name: /schedule repair/i }));
  await waitFor(() => expect(body(f, "PATCH", "/potholes/12/schedule-repair")).toEqual({ repair_due_date: "2026-12-24" }));
});

test("status change is not sent when the admin cancels the confirm box", async () => {
  vi.stubGlobal("confirm", () => false);
  const f = mockFetch(adminDetail({ status: "repair_scheduled" }));
  renderAt("/admin/potholes/12");
  await userEvent.click(await screen.findByRole("button", { name: /mark fixed/i }));
  expect(f.mock.calls.some(([u, i]) => u.endsWith("/fixed") && i?.method === "PATCH")).toBe(false);
});

test("detail shows the status history and the reports", async () => {
  mockFetch(adminDetail());
  renderAt("/admin/potholes/12");
  expect(await screen.findByText("3 different vehicles reported it")).toBeInTheDocument();
  expect(screen.getByRole("list", { name: "Reports" })).toBeInTheDocument();
});

test("detail with simulated reports says so", async () => {
  mockFetch(adminDetail({ extra: { reports: [{ ...detail().reports[0], simulated: true }] } }));
  renderAt("/admin/potholes/12");
  expect(await screen.findByText(/simulated data/i)).toBeInTheDocument();
});

// ---------- users + settings ----------

test("admin creates an inspector", async () => {
  const f = mockFetch({ ...loginAs("admin"), ...noNotes,
    "GET /admin/users": { body: [users.admin] },
    "POST /admin/users": { status: 201, body: { ...users.inspector, id: 9 } } });
  renderAt("/admin/users");
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText(/^name/i), "Meena");
  await u.type(screen.getByLabelText(/email/i), "insp@demo.in");
  await u.type(screen.getByLabelText(/password/i), "secret123");
  await u.selectOptions(screen.getByLabelText(/role/i), "inspector");
  await u.click(screen.getByRole("button", { name: /create user/i }));
  await waitFor(() => expect(body(f, "POST", "/admin/users")).toEqual(
    { name: "Meena", email: "insp@demo.in", password: "secret123", role: "inspector" }));
});

test("admin deactivates a user", async () => {
  const f = mockFetch({ ...loginAs("admin"), ...noNotes,
    "GET /admin/users": { body: [users.admin, users.driver] },
    "PATCH /admin/users/3": { body: { ...users.driver, is_active: false } } });
  renderAt("/admin/users");
  await userEvent.click(await screen.findByRole("button", { name: /deactivate ravi/i }));
  await waitFor(() => expect(body(f, "PATCH", "/admin/users/3")).toEqual({ is_active: false }));
});

test("settings: a bad value shows the server error", async () => {
  mockFetch({ ...loginAs("admin"), ...noNotes,
    "GET /admin/settings": { body: [{ key: "vehicle_threshold", value: "3", updated_at: "2026-12-17T08:00:00Z" }] },
    "PUT /admin/settings/vehicle_threshold": { status: 422, body: { error: "vehicle_threshold must be between 1 and 100" } } });
  renderAt("/admin/settings");
  const input = await screen.findByLabelText(/vehicles before inspection/i);
  await userEvent.clear(input);
  await userEvent.type(input, "0");
  await userEvent.click(screen.getByRole("button", { name: /save vehicle_threshold/i }));
  expect(await screen.findByRole("alert")).toHaveTextContent("vehicle_threshold must be between 1 and 100");
});
