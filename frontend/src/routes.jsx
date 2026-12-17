// All pages + who may open them. Wrong role -> sent to their own page. Not logged in -> /login.
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { Loading } from "./components/ui";
import { AdminLayout, DriverLayout, InspectorLayout } from "./layouts";
import Login from "./pages/Login";
import * as P from "./pages/Placeholder";
import Register from "./pages/Register";

export const homeFor = (role) => ({ driver: "/drive", inspector: "/inspect", admin: "/admin" })[role] ?? "/login";

function RequireRole({ roles, children }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homeFor(user.role)} replace />;
  return children;
}

function PublicOnly({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  if (user) return <Navigate to={homeFor(user.role)} replace />;
  return children;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><Register /></PublicOnly>} />

      <Route element={<RequireRole roles={["driver"]}><DriverLayout /></RequireRole>}>
        <Route path="/drive" element={<P.DrivePage />} />
      </Route>

      <Route element={<RequireRole roles={["inspector", "admin"]}><InspectorLayout /></RequireRole>}>
        <Route path="/inspect" element={<P.InspectQueue />} />
        <Route path="/inspect/:id" element={<P.InspectDetail />} />
      </Route>

      <Route element={<RequireRole roles={["admin"]}><AdminLayout /></RequireRole>}>
        <Route path="/admin" element={<P.AdminDashboard />} />
        <Route path="/admin/potholes/:id" element={<P.AdminPothole />} />
        <Route path="/admin/users" element={<P.AdminUsers />} />
        <Route path="/admin/settings" element={<P.AdminSettings />} />
      </Route>

      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}
