import { useState } from "react";
import { api } from "../api";
import { Button, Card, ErrorBox, Loading } from "../components/ui";
import { fmtDate } from "../format";
import { useApi } from "../hooks/useApi";

// Plain-English name + allowed range (the server checks the range too).
const INFO = {
  vehicle_threshold: ["Vehicles before inspection", "different vehicles needed to send a pothole to inspection (1-100)"],
  cluster_radius_m: ["Same-pothole radius (m)", "reports closer than this join one pothole (1-50)"],
  filter_radius_m: ["Speed bump filter radius (m)", "ignore jolts this close to a known bump / toll gate (0-200)"],
  merge_gap_s: ["Merge gap (s)", "jolts closer in time count as one (0-10)"],
  nearby_radius_km: ["Nearby radius (km)", "default map radius (0.1-100)"],
  warn_radius_m: ["Driver warning distance (m)", "warn drivers this far before a pothole (10-5000)"],
  min_confidence: ["Minimum model confidence", "ignore weaker detections (0-1)"],
};

function Row({ s }) {
  const [value, setValue] = useState(s.value);
  const [saved, setSaved] = useState(s);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [label, help] = INFO[s.key] ?? [s.key, ""];

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setSaved(await api(`/admin/settings/${s.key}`, { method: "PUT", body: { value: value.trim() } }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="grid gap-2 py-3 sm:grid-cols-[1fr_10rem_auto] sm:items-end">
      <label htmlFor={`set-${s.key}`} className="text-sm">
        <span className="block font-medium text-slate-100">{label}</span>
        <span className="block text-slate-400">{help}</span>
        <span className="block text-xs text-slate-500">{s.key} · changed {fmtDate(saved.updated_at)}</span>
      </label>
      <input id={`set-${s.key}`} inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)}
        className="min-h-11 rounded-xl border border-slate-700 bg-slate-950 px-3" />
      <Button type="submit" variant="secondary" disabled={busy || value === saved.value} aria-label={`Save ${s.key}`}>Save</Button>
      {error && <div className="sm:col-span-3"><ErrorBox error={error} /></div>}
    </form>
  );
}

export default function AdminSettings() {
  const { data, error, loading } = useApi("/admin/settings");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Settings</h1>
      <Card>
        {loading && !data ? <Loading /> : error && !data ? <ErrorBox error={error} /> : (
          <div className="divide-y divide-slate-800">{data.map((s) => <Row key={s.key} s={s} />)}</div>
        )}
      </Card>
    </div>
  );
}
