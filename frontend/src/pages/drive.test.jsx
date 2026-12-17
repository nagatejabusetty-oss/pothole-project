import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { noNotes } from "../test/data";
import { API, loginAs, mockFetch } from "../test/fetch";
import { renderAt } from "../test/render";

const car = { id: 4, type: "car", label: "KA01", simulated: false, created_at: "2026-12-17T08:00:00Z" };

beforeEach(() => {
  vi.stubEnv("VITE_API_URL", API);
  window.DeviceMotionEvent = function DeviceMotionEvent() {};
});
afterEach(() => {
  delete window.DeviceMotionEvent;
});

test("no DeviceMotion support -> clear message, Start disabled", async () => {
  delete window.DeviceMotionEvent;
  mockFetch({ ...loginAs("driver"), ...noNotes, "GET /vehicles/me": { body: [car] } });
  renderAt("/drive");
  expect(await screen.findByText(/no motion sensors/i)).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: /start trip/i })).toBeDisabled(); // after vehicles load
});

test("with motion support and a vehicle, Start is enabled", async () => {
  mockFetch({ ...loginAs("driver"), ...noNotes, "GET /vehicles/me": { body: [car] } });
  renderAt("/drive");
  await waitFor(() => expect(screen.getByRole("button", { name: /start trip/i })).toBeEnabled());
  expect(screen.getByText(/phone holder/i)).toBeInTheDocument();
});

test("no vehicle yet -> add one first (Start disabled), then it is chosen", async () => {
  let list = [];
  const f = mockFetch({
    ...loginAs("driver"), ...noNotes,
    "GET /vehicles/me": () => ({ body: list }),
    "POST /vehicles": (_u, init) => {
      list = [{ ...car, ...JSON.parse(init.body) }];
      return { status: 201, body: list[0] };
    },
  });
  renderAt("/drive");
  expect(await screen.findByText(/add your vehicle/i)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /start trip/i })).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText(/vehicle type/i), "bike");
  await userEvent.type(screen.getByLabelText(/number plate/i), "AP21 X 1234");
  await userEvent.click(screen.getByRole("button", { name: /add vehicle/i }));
  const post = f.mock.calls.find(([u, i]) => u.endsWith("/vehicles") && i?.method === "POST");
  expect(JSON.parse(post[1].body)).toEqual({ type: "bike", label: "AP21 X 1234" });
  await waitFor(() => expect(screen.getByRole("button", { name: /start trip/i })).toBeEnabled());
});
