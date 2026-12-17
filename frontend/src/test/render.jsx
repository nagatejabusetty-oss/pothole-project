// Render the real app routes at a given URL, with a probe that shows the current path.
import { render } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { AuthProvider } from "../auth";
import { AppRoutes } from "../routes";

function Where() {
  return <div data-testid="where">{useLocation().pathname}</div>;
}

export function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <AppRoutes />
        <Where />
      </AuthProvider>
    </MemoryRouter>,
  );
}
