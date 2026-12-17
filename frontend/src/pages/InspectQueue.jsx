import { Link } from "react-router-dom";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import PotholeMap from "../components/PotholeMap";
import { Card, Empty, ErrorBox, Loading } from "../components/ui";
import { fmtDate } from "../format";
import { useApi } from "../hooks/useApi";
import { DEFAULT_CENTRE } from "./AdminDashboard";

export default function InspectQueue() {
  const { data, error, loading } = useApi("/inspections/queue", { pollMs: 30_000 });
  const items = data ?? [];
  const centre = items.length ? [items[0].lat, items[0].lon] : DEFAULT_CENTRE;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Inspection queue</h1>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="To inspect">
          {loading && !data ? <Loading /> : error && !data ? <ErrorBox error={error} /> :
            items.length === 0 ? <Empty text="Nothing to inspect right now." /> : (
            <ul aria-label="Inspection queue" className="space-y-2">
              {items.map((p) => (
                <li key={p.id}>
                  <Link to={`/inspect/${p.id}`} className="block min-h-12 rounded-xl border border-slate-800 bg-slate-950 p-3 hover:border-slate-600">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">Pothole #{p.id}</span>
                      <StatusBadge status={p.status} />
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-400">
                      <SeverityBadge level={p.severity_level} /> {p.vehicle_count} vehicles · since {fmtDate(p.status_changed_at)}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <div className="hidden lg:block">
          <Card title="Map">
            <PotholeMap potholes={items} center={centre} linkTo={(p) => `/inspect/${p.id}`} className="h-[28rem]" />
          </Card>
        </div>
      </div>
    </div>
  );
}
