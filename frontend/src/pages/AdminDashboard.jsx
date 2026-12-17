import { LocateFixed } from "lucide-react";
import { useState } from "react";
import { STATUS_LABEL, STATUSES } from "../components/Badges";
import PotholeList from "../components/PotholeList";
import PotholeMap from "../components/PotholeMap";
import { Button, Card, Empty, ErrorBox, Loading } from "../components/ui";
import { fmtNum } from "../format";
import { useApi } from "../hooks/useApi";

// Demo road (NH48 near Sriperumbudur, seed data). The admin can switch to their own location.
export const DEFAULT_CENTRE = [12.948, 79.975];
const RADIUS_KM = 10;

function readCentre() {
  try {
    const c = JSON.parse(localStorage.getItem("centre"));
    if (Array.isArray(c) && c.length === 2) return c;
  } catch { /* ignore */ }
  return DEFAULT_CENTRE;
}

function Stat({ label, value, hint }) {
  return (
    <div role="group" aria-label={label} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
      <p className="text-sm text-slate-400">{label}</p>
      <p className="mt-1 text-2xl font-bold">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export default function AdminDashboard() {
  const [centre, setCentre] = useState(readCentre);
  const [filter, setFilter] = useState("");
  const [geoError, setGeoError] = useState(null);
  const q = `lat=${centre[0]}&lon=${centre[1]}&radius_km=${RADIUS_KM}`;
  const sum = useApi(`/dashboard/summary?${q}`, { pollMs: 30_000 });
  const list = useApi(`/potholes/nearby?${q}`, { pollMs: 30_000 });

  function useMyLocation() {
    if (!navigator.geolocation) return setGeoError("This browser has no location.");
    navigator.geolocation.getCurrentPosition(
      (p) => {
        const c = [Number(p.coords.latitude.toFixed(5)), Number(p.coords.longitude.toFixed(5))];
        localStorage.setItem("centre", JSON.stringify(c));
        setCentre(c);
        setGeoError(null);
      },
      () => setGeoError("Location blocked. Allow location for this site."),
    );
  }

  const s = sum.data;
  const potholes = (list.data ?? []).filter((p) => !filter || p.status === filter);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold">Dashboard</h1>
          <p className="text-sm text-slate-400">Within {RADIUS_KM} km of {centre[0]}, {centre[1]}</p>
        </div>
        <Button variant="secondary" onClick={useMyLocation}><LocateFixed className="size-4" /> Use my location</Button>
      </div>
      <ErrorBox error={geoError} />

      {sum.loading && !s ? <Loading /> : sum.error && !s ? <ErrorBox error={sum.error} /> : s && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <Stat label="Total potholes" value={s.total} />
          <Stat label="Pending inspections" value={s.pending_inspections} />
          <Stat label="Vehicles affected" value={s.vehicles_affected} />
          <Stat label="Detections today" value={s.detections_today} />
          <Stat label="Filtered near bumps today" value={s.filtered_today} hint="speed bumps / toll gates (OSM)" />
          <Stat label="Avg days to fix" value={fmtNum(s.avg_days_to_fix)} />
        </div>
      )}
      {s && (
        <p className="text-sm text-slate-400">
          Open potholes by severity: <span className="text-severity-low">low {s.by_level.low}</span> ·{" "}
          <span className="text-severity-medium">medium {s.by_level.medium}</span> ·{" "}
          <span className="text-severity-high">high {s.by_level.high}</span>
        </p>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Map">
          <PotholeMap potholes={potholes} center={centre} linkTo={(p) => `/admin/potholes/${p.id}`} className="h-80 lg:h-[28rem]" />
          <p className="mt-2 text-xs text-slate-500">Grey = detected (not enough vehicles yet), fixed or rejected.</p>
        </Card>
        <Card title="Potholes">
          <label className="mb-3 flex items-center gap-2 text-sm text-slate-300">
            Show
            <select value={filter} onChange={(e) => setFilter(e.target.value)} className="min-h-10 rounded-lg border border-slate-700 bg-slate-950 px-2">
              <option value="">All statuses</option>
              {STATUSES.map((k) => <option key={k} value={k}>{STATUS_LABEL[k]}</option>)}
            </select>
          </label>
          {list.loading && !list.data ? <Loading /> : list.error && !list.data ? <ErrorBox error={list.error} /> :
            potholes.length === 0 ? <Empty text="No potholes here yet." /> :
            <PotholeList potholes={potholes} linkTo={(p) => `/admin/potholes/${p.id}`} />}
        </Card>
      </div>
    </div>
  );
}
