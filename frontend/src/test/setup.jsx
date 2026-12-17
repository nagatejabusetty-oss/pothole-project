// Runs before every test file.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { installScreen, setScreenWidth } from "./screen";

installScreen();

beforeEach(() => setScreenWidth(1280)); // laptop unless a test says otherwise

afterEach(() => {
  cleanup();
  localStorage.clear();
});

// Leaflet needs a real browser; in tests the map is a simple list of markers.
vi.mock("../components/PotholeMap", () => ({
  default: ({ potholes = [] }) => (
    <ul aria-label="Map markers">{potholes.map((p) => <li key={p.id}>marker #{p.id}</li>)}</ul>
  ),
}));
