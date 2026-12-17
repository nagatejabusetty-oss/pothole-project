// One app frame for every role.
//   phone: top bar + (bottom nav for driver / inspector, or a menu button for admin)
//   laptop (lg): left sidebar
import { LogOut, Menu, X } from "lucide-react";
import { Suspense, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";
import NotificationBell from "../components/NotificationBell";
import { Loading } from "../components/ui";

function NavItem({ item, onClick, compact = false }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onClick}
      className={({ isActive }) =>
        `flex min-h-12 items-center gap-3 rounded-xl px-3 font-medium ${compact ? "flex-col justify-center gap-0.5 text-xs" : ""} ${
          isActive ? "bg-slate-800 text-amber-400" : "text-slate-300 hover:bg-slate-800"
        }`
      }
    >
      <Icon className="size-5" aria-hidden />
      <span>{item.label}</span>
    </NavLink>
  );
}

export default function Shell({ items, mobileNav = "bottom", extra = null }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);

  return (
    <div className="flex min-h-full">
      {/* sidebar (laptop) */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-800 bg-slate-900 p-4 lg:flex">
        <p className="mb-6 text-lg font-bold text-amber-400">Pothole Early Warning</p>
        <nav className="flex flex-1 flex-col gap-1" aria-label="Main">
          {items.map((i) => <NavItem key={i.to} item={i} />)}
        </nav>
        <p className="mb-2 truncate text-sm text-slate-400">{user?.name} · {user?.role}</p>
        <button onClick={logout} className="flex min-h-11 items-center gap-2 rounded-xl px-3 text-slate-300 hover:bg-slate-800">
          <LogOut className="size-4" aria-hidden /> Log out
        </button>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* top bar */}
        <header className="safe-top sticky top-0 z-[1000] flex items-center justify-between gap-2 border-b border-slate-800 bg-slate-950/95 px-4 py-2 backdrop-blur">
          <div className="flex items-center gap-2">
            {mobileNav === "menu" && (
              <button className="rounded-lg p-2 lg:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>
                <Menu className="size-6" />
              </button>
            )}
            <span className="font-bold text-amber-400 lg:hidden">Pothole Early Warning</span>
          </div>
          <div className="flex items-center gap-2">
            {extra}
            <NotificationBell />
            <button onClick={logout} className="rounded-lg p-2 text-slate-300 hover:bg-slate-800 lg:hidden" aria-label="Log out">
              <LogOut className="size-5" />
            </button>
          </div>
        </header>

        <main className={`min-w-0 flex-1 p-4 lg:p-6 ${mobileNav === "bottom" ? "pb-24 lg:pb-6" : ""}`}>
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </main>

        {/* bottom nav (phone) */}
        {mobileNav === "bottom" && items.length > 1 && (
          <nav className="safe-bottom fixed inset-x-0 bottom-0 z-[1000] grid border-t border-slate-800 bg-slate-950 lg:hidden"
               style={{ gridTemplateColumns: `repeat(${items.length}, 1fr)` }} aria-label="Bottom">
            {items.map((i) => <NavItem key={i.to} item={i} compact />)}
          </nav>
        )}
      </div>

      {/* slide-in menu (admin on a phone) */}
      {open && (
        <div className="fixed inset-0 z-[2000] lg:hidden" role="dialog" aria-label="Menu">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <nav className="safe-top absolute inset-y-0 left-0 flex w-64 flex-col gap-1 bg-slate-900 p-4">
            <button className="mb-4 self-end rounded-lg p-2" aria-label="Close menu" onClick={() => setOpen(false)}>
              <X className="size-6" />
            </button>
            {items.map((i) => <NavItem key={i.to} item={i} onClick={() => setOpen(false)} />)}
          </nav>
        </div>
      )}
    </div>
  );
}
