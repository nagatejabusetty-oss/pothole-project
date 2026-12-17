// Bell with unread count. Polls /notifications every 10 s. Click a message -> mark read + open the pothole.
import { Bell } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { fmtDate } from "../format";
import { useApi } from "../hooks/useApi";

export default function NotificationBell() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const { data, reload } = useApi("/notifications?limit=30", { pollMs: 10_000 });
  const n = data?.unread_count ?? 0;

  async function openOne(item) {
    setOpen(false);
    if (!item.read_at) await api(`/notifications/${item.id}/read`, { method: "PATCH" }).catch(() => {});
    reload();
    if (item.pothole_id && user?.role !== "driver") {
      nav(user.role === "admin" ? `/admin/potholes/${item.pothole_id}` : `/inspect/${item.pothole_id}`);
    }
  }

  return (
    <div className="relative">
      <button
        className="relative rounded-lg p-2 text-slate-300 hover:bg-slate-800"
        aria-label={`Notifications: ${n} unread`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <Bell className="size-5" />
        {n > 0 && (
          <span className="absolute -right-0.5 -top-0.5 grid min-w-5 place-items-center rounded-full bg-amber-500 px-1 text-xs font-bold text-slate-950">
            {n > 99 ? "99+" : n}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-[1100] mt-2 max-h-96 w-[min(22rem,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-slate-800 bg-slate-900 shadow-xl">
          {!data?.items?.length ? (
            <p className="p-4 text-sm text-slate-400">No notifications yet.</p>
          ) : (
            <ul aria-label="Notifications">
              {data.items.map((it) => (
                <li key={it.id}>
                  <button onClick={() => openOne(it)} className="block w-full border-b border-slate-800 p-3 text-left hover:bg-slate-800">
                    <span className={`block text-sm ${it.read_at ? "text-slate-400" : "font-semibold text-slate-100"}`}>{it.message}</span>
                    <span className="text-xs text-slate-500">{fmtDate(it.created_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
