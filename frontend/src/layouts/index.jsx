import { ClipboardList, Gauge, LayoutDashboard, Settings, Users } from "lucide-react";
import { useAuth } from "../auth";
import Shell from "./Shell";

export function DriverLayout() {
  return <Shell items={[{ to: "/drive", label: "Drive", icon: Gauge }]} mobileNav="bottom" />;
}

export function InspectorLayout() {
  const { user } = useAuth();
  const items = [{ to: "/inspect", label: "Queue", icon: ClipboardList, end: true }];
  if (user?.role === "admin") items.unshift({ to: "/admin", label: "Dashboard", icon: LayoutDashboard, end: true });
  return <Shell items={items} mobileNav="bottom" />;
}

export const ADMIN_NAV = [
  { to: "/admin", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/inspect", label: "Inspections", icon: ClipboardList, end: true },
  { to: "/admin/users", label: "Users", icon: Users },
  { to: "/admin/settings", label: "Settings", icon: Settings },
];

export function AdminLayout() {
  return <Shell items={ADMIN_NAV} mobileNav="menu" />;
}
