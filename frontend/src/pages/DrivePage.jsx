// Driver page: pick vehicle -> Start -> phone records motion + GPS -> a batch every 2 min -> Stop.
// Also: map of confirmed potholes near me, warning banner + beep within 300 m.
import { AlertTriangle, MapPin, Play, Square, Smartphone } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import PotholeMap from "../components/PotholeMap";
import { Button, Card, ErrorBox, Loading, Select } from "../components/ui";
import { nearestWarning } from "../drive/geo";
import { sendBatch } from "../drive/gzip";
import { startLoop } from "../drive/loop";
import { Recorder } from "../drive/recorder";
import { askMotionPermission, motionSupported, motionToSample } from "../drive/sensors";
import { Uploader } from "../drive/uploader";
import { useApi } from "../hooks/useApi";
import { DEFAULT_CENTRE } from "../config";

const BATCH_MS = 120_000;
const WARN_M = 300; // same as the warn_radius_m setting
const TYPES = ["car", "bike", "auto", "bus", "truck"];
const input = "min-h-12 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 text-base text-slate-100";

const mmss = (ms) => {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600);
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  return `${h ? `${h}:` : ""}${m}:${String(s % 60).padStart(2, "0")}`;
};

function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.value = 0.2;
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.35);
    o.onended = () => ctx.close();
    navigator.vibrate?.([200, 100, 200]);
  } catch { /* no sound: banner is enough */ }
}

function AddVehicle({ onAdded, first }) {
  const [type, setType] = useState("car");
  const [label, setLabel] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function add(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { type };
      if (label.trim()) body.label = label.trim();
      const v = await api("/vehicles", { method: "POST", body });
      onAdded(v);
      setLabel("");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={add} className="space-y-3">
      {first && <p className="text-slate-300">Add your vehicle first.</p>}
      <div className="grid grid-cols-2 items-end gap-2">
        <label className="text-sm text-slate-300">Vehicle type
          <Select tall wrapClassName="mt-1" value={type} onChange={(e) => setType(e.target.value)}>
            {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </Select>
        </label>
        <label className="text-sm text-slate-300">Number plate (optional)
          <input value={label} maxLength={50} onChange={(e) => setLabel(e.target.value)} className={`${input} mt-1`} />
        </label>
      </div>
      <ErrorBox error={error} />
      <Button type="submit" variant="secondary" className="w-full" disabled={busy}>Add vehicle</Button>
    </form>
  );
}

export default function DrivePage() {
  const supported = motionSupported();
  const vehicles = useApi("/vehicles/me");
  const [vehicleId, setVehicleId] = useState(() => localStorage.getItem("vehicleId") ?? "");
  const [adding, setAdding] = useState(false);

  const [phase, setPhase] = useState("idle"); // idle | starting | driving | stopping | unsent
  const [error, setError] = useState(null);
  const [openTrip, setOpenTrip] = useState(() => JSON.parse(localStorage.getItem("activeTrip") || "null"));
  const [stats, setStats] = useState({ sent: 0, waiting: 0, dropped: 0, lastError: null, lastOkAt: null });
  const [hz, setHz] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [pos, setPos] = useState(null); // { lat, lon, accuracy }
  const [gpsError, setGpsError] = useState(null);
  const [found, setFound] = useState(0);
  const s = useRef({}); // live session: trip, rec, up, stopLoop, onMotion, wake, nulls, events

  const list = vehicles.data ?? [];
  const vid = list.some((v) => String(v.id) === vehicleId) ? vehicleId : list[0] ? String(list[0].id) : "";

  // ---- GPS (always on: map + warnings) ----
  useEffect(() => {
    if (!navigator.geolocation) {
      setGpsError("This browser has no GPS.");
      return;
    }
    const id = navigator.geolocation.watchPosition(
      (p) => {
        const fix = { lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy };
        setPos(fix);
        setGpsError(null);
        s.current.rec?.addGps(Date.now(), { ...fix, speed: p.coords.speed });
      },
      (e) => setGpsError(e.code === 1 ? "Location blocked. Allow location for this site." : "Waiting for GPS..."),
      { enableHighAccuracy: true, maximumAge: 1000, timeout: 20_000 },
    );
    return () => navigator.geolocation.clearWatch(id);
  }, []);

  // ---- nearby confirmed potholes, refreshed every minute (path changes only every ~1 km) ----
  const near = pos ? `/potholes/nearby?lat=${pos.lat.toFixed(2)}&lon=${pos.lon.toFixed(2)}&radius_km=10` : null;
  const nearby = useApi(near, { pollMs: 60_000 });
  const warning = nearestWarning(pos, nearby.data, WARN_M);
  const warnedId = useRef(null);
  useEffect(() => {
    if (warning && warning.id !== warnedId.current) beep();
    warnedId.current = warning?.id ?? null;
  }, [warning]);

  // ---- clock for trip time ----
  useEffect(() => {
    if (phase !== "driving") return;
    const t = setInterval(() => {
      setNow(Date.now());
      setHz(s.current.events ?? 0);
      s.current.events = 0;
      if (s.current.up) setStats(s.current.up.stats());
    }, 1000);
    return () => clearInterval(t);
  }, [phase]);

  const stopSensors = useCallback(() => {
    const c = s.current;
    c.stopLoop?.();
    if (c.onMotion) window.removeEventListener("devicemotion", c.onMotion);
    c.wake?.release?.().catch(() => {});
    document.removeEventListener("visibilitychange", c.onVisible ?? (() => {}));
    c.stopLoop = c.onMotion = c.wake = null;
  }, []);

  useEffect(() => stopSensors, [stopSensors]); // leaving the page stops the sensors

  async function keepAwake() {
    try {
      s.current.wake = await navigator.wakeLock?.request("screen");
    } catch { /* not supported: driver keeps the screen on */ }
  }

  async function begin(trip) {
    const rec = new Recorder(Date.now());
    const up = new Uploader(trip.id, (b) => sendBatch(trip.id, b));
    s.current = { trip, rec, up, nulls: 0, events: 0 };
    s.current.onMotion = (e) => {
      const smp = motionToSample(e);
      if (!smp) {
        if (++s.current.nulls === 50 && rec.count === 0) {
          stopSensors();
          setPhase("idle");
          setError("This phone gives no motion data (no gravity-free accelerometer). Try another phone.");
        }
        return;
      }
      s.current.events += 1;
      rec.add(Date.now(), smp);
    };
    window.addEventListener("devicemotion", s.current.onMotion);
    s.current.stopLoop = startLoop(rec, up, BATCH_MS, () => {
      setStats(up.stats());
      api(`/trips/${trip.id}/batches`).then((rows) => setFound(rows.reduce((n, r) => n + (r.reports ?? 0), 0))).catch(() => {});
    });
    s.current.onVisible = () => document.visibilityState === "visible" && keepAwake();
    document.addEventListener("visibilitychange", s.current.onVisible);
    await keepAwake();
    up.flush().then(() => setStats(up.stats())); // anything left from before a reload
    setStats(up.stats());
    setPhase("driving");
  }

  async function start() {
    setError(null);
    setPhase("starting");
    try {
      if (!(await askMotionPermission())) throw new Error('Motion blocked. Tap Start again and choose "Allow".');
      const trip = await api("/trips", { method: "POST", body: { vehicle_id: Number(vid) } });
      localStorage.setItem("activeTrip", JSON.stringify(trip));
      localStorage.setItem("vehicleId", vid);
      setOpenTrip(trip);
      await begin(trip);
    } catch (e) {
      setError(e);
      setPhase("idle");
    }
  }

  async function resume() {
    setError(null);
    if (!(await askMotionPermission().catch(() => false))) return setError('Motion blocked. Choose "Allow".');
    await begin(openTrip);
  }

  async function finish() {
    setPhase("stopping");
    stopSensors();
    const c = s.current;
    const trip = c.trip ?? openTrip;
    const up = c.up ?? new Uploader(trip.id, (b) => sendBatch(trip.id, b));
    const last = c.rec?.take(Date.now());
    if (last) up.enqueue(last);
    await up.flush();
    setStats(up.stats());
    if (up.stats().waiting > 0) {
      setPhase("unsent");
      setError(`${up.stats().waiting} batch(es) not uploaded yet. Check the internet and press "Upload and end" again.`);
      s.current = { trip, up };
      return;
    }
    try {
      await api(`/trips/${trip.id}/end`, { method: "POST" });
    } catch (e) {
      if (e.status !== 409) { // 409 = already ended: fine
        setPhase("unsent");
        setError(e);
        s.current = { trip, up };
        return;
      }
    }
    up.clear();
    localStorage.removeItem("activeTrip");
    setOpenTrip(null);
    s.current = {};
    setError(null);
    setPhase("idle");
  }

  const driving = phase === "driving";
  const center = pos ? [pos.lat, pos.lon] : DEFAULT_CENTRE;

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {warning && (
        <div role="alert" className="sticky top-16 z-[1001] flex items-center gap-3 rounded-xl border-2 border-red-500 bg-red-950 p-4 text-red-100 shadow-xl">
          <AlertTriangle className="size-8 shrink-0 text-red-400" aria-hidden />
          <div>
            <p className="text-lg font-bold">Pothole ahead: {Math.round(warning.distance_m)} m</p>
            <p className="text-sm">Slow down. {warning.severity_level ? `${warning.severity_level} severity.` : ""}</p>
          </div>
        </div>
      )}

      <h1 className="text-xl font-bold">Drive</h1>

      {!supported && (
        <ErrorBox error="This browser has no motion sensors. Open this page on a phone (Chrome on Android, Safari on iPhone) over HTTPS." />
      )}
      {supported && !window.isSecureContext && (
        <ErrorBox error="Sensors need HTTPS. Open the https:// address of this site." />
      )}

      <Card>
        {vehicles.loading && !vehicles.data ? <Loading /> : vehicles.error && !vehicles.data ? <ErrorBox error={vehicles.error} /> : (
          <div className="space-y-4">
            {list.length > 0 && !adding && (
              <div className="flex items-end gap-2">
                <label className="flex-1 text-sm text-slate-300">Vehicle
                  <Select tall wrapClassName="mt-1" value={vid} disabled={!!openTrip} onChange={(e) => setVehicleId(e.target.value)}>
                    {list.map((v) => <option key={v.id} value={v.id}>{v.type}{v.label ? ` · ${v.label}` : ""}</option>)}
                  </Select>
                </label>
                {!openTrip && <Button variant="ghost" className="min-h-12" onClick={() => setAdding(true)}>+ Add</Button>}
              </div>
            )}
            {(list.length === 0 || adding) && (
              <AddVehicle first={list.length === 0} onAdded={async (v) => {
                setVehicleId(String(v.id));
                setAdding(false);
                await vehicles.reload();
              }} />
            )}

            <p className="flex items-start gap-2 rounded-lg bg-slate-950 p-3 text-sm text-slate-300">
              <Smartphone className="mt-0.5 size-4 shrink-0" aria-hidden />
              Fix the phone in a phone holder (not in a pocket or hand). Keep this page open while driving.
            </p>

            {openTrip && phase === "idle" ? (
              <div className="space-y-2">
                <p className="text-sm text-amber-300">Trip #{openTrip.id} is still open (page was closed).</p>
                <div className="grid grid-cols-2 gap-2">
                  <Button className="min-h-14" onClick={resume} disabled={!supported}><Play className="size-5" /> Continue trip</Button>
                  <Button className="min-h-14" variant="secondary" onClick={finish}><Square className="size-5" /> End trip</Button>
                </div>
              </div>
            ) : driving || phase === "stopping" ? (
              <Button className="min-h-14 w-full text-lg" variant="danger" onClick={finish} disabled={phase === "stopping"}>
                <Square className="size-5" /> {phase === "stopping" ? "Uploading..." : "Stop trip"}
              </Button>
            ) : phase === "unsent" ? (
              <Button className="min-h-14 w-full text-lg" onClick={finish}>Upload and end</Button>
            ) : (
              <Button className="min-h-14 w-full text-lg" onClick={start} disabled={!supported || !vid || phase === "starting"}>
                <Play className="size-5" /> {phase === "starting" ? "Starting..." : "Start trip"}
              </Button>
            )}
            <ErrorBox error={error} />
          </div>
        )}
      </Card>

      {(driving || phase === "unsent" || phase === "stopping") && (
        <Card title={`Trip #${s.current.trip?.id ?? openTrip?.id}`}>
          <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
            <div><dt className="text-slate-400">Trip time</dt><dd className="text-lg font-semibold">{mmss(now - new Date(openTrip?.started_at ?? now).getTime())}</dd></div>
            <div><dt className="text-slate-400">Sensor</dt><dd className={`text-lg font-semibold ${hz > 20 ? "text-emerald-400" : "text-amber-400"}`}>{hz} Hz</dd></div>
            <div><dt className="text-slate-400">GPS</dt><dd className={`text-lg font-semibold ${pos ? "text-emerald-400" : "text-amber-400"}`}>{pos ? `ok ±${Math.round(pos.accuracy)} m` : "waiting"}</dd></div>
            <div><dt className="text-slate-400">Batches sent</dt><dd className="text-lg font-semibold">{stats.sent}</dd></div>
            <div><dt className="text-slate-400">Waiting</dt><dd className={`text-lg font-semibold ${stats.waiting ? "text-amber-400" : ""}`}>{stats.waiting}</dd></div>
            <div><dt className="text-slate-400">Pothole reports</dt><dd className="text-lg font-semibold">{found}</dd></div>
          </dl>
          <p className="mt-3 text-sm text-slate-400">
            Last upload: {stats.lastError ? <span className="text-red-400">failed ({stats.lastError}), will retry</span> :
              stats.lastOkAt ? <span className="text-emerald-400">ok at {new Date(stats.lastOkAt).toLocaleTimeString("en-IN")}</span> :
              `first upload after ${BATCH_MS / 60000} min`}
          </p>
        </Card>
      )}

      <Card title="Confirmed potholes near you">
        <ErrorBox error={gpsError} />
        {!pos && !gpsError && <p className="flex items-center gap-2 text-sm text-slate-400"><MapPin className="size-4" /> Waiting for GPS...</p>}
        {nearby.error && <ErrorBox error={nearby.error} />}
        <PotholeMap potholes={nearby.data ?? []} center={center} zoom={15} me={pos ? [pos.lat, pos.lon] : null} className="mt-2 h-72" />
        {pos && nearby.data && <p className="mt-2 text-xs text-slate-500">{nearby.data.length} within 10 km. You get a warning {WARN_M} m before one.</p>}
      </Card>
    </div>
  );
}
