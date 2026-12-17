import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import App from "./App";

test("app renders the title", () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: /pothole early warning/i })).toBeInTheDocument();
});
