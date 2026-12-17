// One pothole: facts, map, chart, reports, inspections, timeline + the actions this user may do.
// Used by /inspect/:id (inspector) and /admin/potholes/:id (admin).
import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { SeverityBadge, STATUS_LABEL, StatusBadge } from "../components/Badges";
import HistoryChart from "../components/HistoryChart";
import PotholeMap from "../components/PotholeMap";
import { Button, Card, Empty, ErrorBox, Loading, Select } from "../components/ui";
import { fmtDate, fmtNum, mapsLink } from "../format";
import { useApi } from "../hooks/useApi";

const input = "min-h-11 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 text-base text-slate-100";

function useAction(reload) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  async function run(question, path, method, body) {
    if (question && !window.confirm(question)) return false;
    setBusy(true);
    setError(null);
    try {
      await api(path, { method, body });
      await reload();
      return true;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { run, error, busy };
}

function InspectionForm({ id, reload }) {
  const [verdict, setVerdict] = useState("");
  const [level, setLevel] = useState("");
  const [notes, setNotes] = useState("");
  const { run, error, busy } = useAction(reload);

  function submit(e) {
    e.preventDefault();
    const body = { verdict };
    if (level) body.observed_level = level;
    if (notes.trim()) body.notes = notes.trim();
    const to = verdict === "real" ? "confirmed" : "rejected";
    run(`Save: pothole is ${verdict.toUpperCase()}? Status becomes "${STATUS_LABEL[to]}".`, `/potholes/${id}/inspections`, "POST", body);
  }

  return (
    <Card title="Inspection">
      <form onSubmit={submit} className="space-y-3">
        <fieldset className="grid grid-cols-2 gap-2">
          <legend className="mb-2 text-sm text-slate-300">Is the pothole real?</legend>
          {[["real", "Real", "border-red-500"], ["fake", "Fake", "border-slate-400"]].map(([v, label, ring]) => (
            <label key={v} className={`flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border-2 font-semibold ${verdict === v ? `${ring} bg-slate-800` : "border-slate-700"}`}>
              <input type="radio" name="verdict" value={v} checked={verdict === v} onChange={() => setVerdict(v)} className="sr-only" />
              {label}
            </label>
          ))}
        </fieldset>
        <label className="block text-sm text-slate-300">
          Observed level (optional)
          <Select wrapClassName="mt-1" value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="">-</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </Select>
        </label>
        <label className="block text-sm text-slate-300">
          Notes (optional)
          <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} className={`${input} mt-1 py-2`} />
        </label>
        <ErrorBox error={error} />
        <Button type="submit" className="w-full" disabled={!verdict || busy}>Save inspection</Button>
      </form>
    </Card>
  );
}

function AssignForm({ p, reload }) {
  const users = useApi("/admin/users");
  const [who, setWho] = useState(p.assigned_inspector_id ? String(p.assigned_inspector_id) : "");
  const { run, error, busy } = useAction(reload);
  const inspectors = (users.data ?? []).filter((u) => u.role === "inspector" && u.is_active);
  return (
    <div className="space-y-2">
      <label className="block text-sm text-slate-300">
        Inspector
        <Select wrapClassName="mt-1" value={who} onChange={(e) => setWho(e.target.value)}>
          <option value="">Choose...</option>
          {inspectors.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
        </Select>
      </label>
      <ErrorBox error={error || users.error} />
      <Button variant="secondary" className="w-full" disabled={!who || busy}
        onClick={() => run(null, `/potholes/${p.id}/assign`, "PATCH", { inspector_id: Number(who) })}>Assign</Button>
    </div>
  );
}

function ScheduleForm({ p, reload }) {
  const week = new Date(Date.now() + 7 * 864e5).toISOString().slice(0, 10);
  const [date, setDate] = useState(week);
  const { run, error, busy } = useAction(reload);
  return (
    <div className="space-y-2">
      <label className="block text-sm text-slate-300">
        Repair by
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)}
          className={`${input} mt-1 [&::-webkit-date-and-time-value]:text-left`} />
      </label>
      <ErrorBox error={error} />
      <Button className="w-full" disabled={!date || busy}
        onClick={() => run(`Schedule repair by ${date}?`, `/potholes/${p.id}/schedule-repair`, "PATCH", { repair_due_date: date })}>
        Schedule repair
      </Button>
    </div>
  );
}

function FixedButton({ p, reload }) {
  const { run, error, busy } = useAction(reload);
  return (
    <div className="space-y-2">
      <ErrorBox error={error} />
      <Button className="w-full" disabled={busy} onClick={() => run(`Mark pothole #${p.id} as fixed?`, `/potholes/${p.id}/fixed`, "PATCH", {})}>
        Mark fixed
      </Button>
    </div>
  );
}

export default function PotholeDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const det = useApi(`/potholes/${id}`);
  const hist = useApi(`/potholes/${id}/history`);

  if (det.loading && !det.data) return <Loading />;
  if (det.error && !det.data) return <ErrorBox error={det.error} />;
  const p = det.data;
  const admin = user.role === "admin";
  const mine = admin || p.assigned_inspector_id === user.id;
  const canInspect = mine && ["pending_inspection", "reopened"].includes(p.status);
  const canAssign = admin && !["detected", "rejected", "fixed"].includes(p.status);
  const canSchedule = admin && p.status === "confirmed";
  const canFix = mine && p.status === "repair_scheduled";
  const simulated = p.reports.some((r) => r.simulated);
  const reload = async () => { await det.reload(); await hist.reload(); };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-bold">Pothole #{p.id}</h1>
        <StatusBadge status={p.status} />
        <SeverityBadge level={p.severity_level} />
      </div>
      {simulated && (
        <p className="rounded-lg border border-violet-800 bg-violet-950/50 p-2 text-sm text-violet-200">
          Includes simulated data (simulator / seed), not real drives.
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card title="Facts">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3">
              {[
                ["Vehicles", p.vehicle_count], ["Reports", p.report_count],
                ["Max jolt (m/s²)", fmtNum(p.max_severity, 2)], ["Avg jolt (m/s²)", fmtNum(p.avg_severity, 2)],
                ["First seen", fmtDate(p.first_seen)], ["Last seen", fmtDate(p.last_seen)],
                ["Repair by", p.repair_due_date ?? "-"],
              ].map(([k, v]) => (
                <div key={k}><dt className="text-slate-400">{k}</dt><dd className="font-medium">{v}</dd></div>
              ))}
            </dl>
            <a href={mapsLink(p.lat, p.lon)} target="_blank" rel="noreferrer"
               className="mt-3 inline-flex min-h-11 items-center gap-2 text-amber-400 underline">
              <ExternalLink className="size-4" aria-hidden /> Open in Google Maps
            </a>
          </Card>
          <PotholeMap potholes={[p]} center={[p.lat, p.lon]} zoom={16} className="h-64" />
          <Card title="Severity by speed band">
            <p className="mb-2 text-xs text-slate-500">Growth over weeks is simulated in the demo.</p>
            {hist.loading && !hist.data ? <Loading /> : hist.error ? <ErrorBox error={hist.error} /> :
              !hist.data?.length ? <Empty text="No history yet." /> : <HistoryChart rows={hist.data} />}
          </Card>
        </div>

        <div className="space-y-4">
          {canInspect && <InspectionForm id={p.id} reload={reload} />}
          {(canAssign || canSchedule || canFix) && (
            <Card title="Actions">
              <div className="space-y-4">
                {canAssign && <AssignForm p={p} reload={reload} />}
                {canSchedule && <ScheduleForm p={p} reload={reload} />}
                {canFix && <FixedButton p={p} reload={reload} />}
              </div>
            </Card>
          )}
          <Card title="Timeline">
            {p.events.length === 0 ? <Empty text="No status changes yet." /> : (
              <ol className="space-y-3 border-l border-slate-700 pl-4 text-sm">
                {p.events.map((e) => (
                  <li key={e.id}>
                    <p className="font-medium">{STATUS_LABEL[e.to_status] ?? e.to_status}</p>
                    <p className="text-slate-400">{e.note}</p>
                    <p className="text-xs text-slate-500">{fmtDate(e.created_at)} · {e.actor_name ?? "system"}</p>
                  </li>
                ))}
              </ol>
            )}
          </Card>
          <Card title="Inspections">
            {p.inspections.length === 0 ? <Empty text="Not inspected yet." /> : (
              <ul className="space-y-2 text-sm">
                {p.inspections.map((i) => (
                  <li key={i.id} className="rounded-lg bg-slate-950 p-2">
                    <b className={i.verdict === "real" ? "text-red-400" : "text-slate-300"}>{i.verdict.toUpperCase()}</b>
                    {i.observed_level && ` · ${i.observed_level}`} · {i.inspector_name}
                    {i.notes && <p className="text-slate-400">{i.notes}</p>}
                    <p className="text-xs text-slate-500">{fmtDate(i.inspected_at)}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <Card title="Latest reports">
        {p.reports.length === 0 ? <Empty text="No reports." /> : (
          <ul aria-label="Reports" className="grid gap-2 text-sm sm:grid-cols-2 xl:grid-cols-3">
            {p.reports.map((r) => (
              <li key={r.id} className="rounded-lg bg-slate-950 p-2">
                <div className="flex flex-wrap items-center gap-2">
                  <SeverityBadge level={r.severity_level} />
                  <span className="text-slate-400">{fmtNum(r.severity, 2)} m/s²</span>
                  {r.simulated && <span className="text-xs text-violet-300">simulated</span>}
                </div>
                <p className="mt-1 text-slate-400">
                  Vehicle {r.vehicle_id} · {r.speed_kmh != null ? `${fmtNum(r.speed_kmh, 0)} km/h (${r.speed_band})` : "speed unknown"} · {fmtDate(r.detected_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
