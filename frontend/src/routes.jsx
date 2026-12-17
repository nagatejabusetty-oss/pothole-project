import { lazy } from "react";
// All pages + who may open them. Wrong role -> sent to their own page. Not logged in -> /login.
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { Loading } from "./components/ui";
import { AdminLayout, DriverLayout, InspectorLayout } from "./layouts";
import Login from "./pages/Login";

// Admin / inspector pages load only when opened (drivers on phones never download the charts).
const DrivePage = lazy(() => import("./pages/DrivePage"));
const AdminDashboard = lazy(() => import("./pages/AdminDashboard"));
const AdminSettings = lazy(() => import("./pages/AdminSettings"));
const AdminUsers = lazy(() => import("./pages/AdminUsers"));
const InspectQueue = lazy(() => import("./pages/InspectQueue"));
const PotholeDetail = lazy(() => import("./pages/PotholeDetail"));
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
        <Route path="/drive" element={<DrivePage />} />
      </Route>

      <Route element={<RequireRole roles={["inspector", "admin"]}><InspectorLayout /></RequireRole>}>
        <Route path="/inspect" element={<InspectQueue />} />
        <Route path="/inspect/:id" element={<PotholeDetail />} />
      </Route>

      <Route element={<RequireRole roles={["admin"]}><AdminLayout /></RequireRole>}>
        <Route path="/admin" element={<AdminDashboard />} />
        <Route path="/admin/potholes/:id" element={<PotholeDetail />} />
        <Route path="/admin/users" element={<AdminUsers />} />
        <Route path="/admin/settings" element={<AdminSettings />} />
      </Route>

      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}
