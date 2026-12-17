// Collects samples + GPS for ONE batch. take(now) returns the batch and starts the next one.
// Rules from the backend: same-length arrays, t (ms since started_at) always increasing, <= 150 s.
export const CHANNELS = ["ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z"];
export const MAX_SPAN_MS = 150_000;

const r4 = (x) => Math.round(x * 1e4) / 1e4; // smaller JSON, still 0.0001 m/s² precision

export class Recorder {
  constructor(startMs) {
    this.reset(startMs);
  }

  reset(startMs) {
    this.start = startMs;
    this.times = [];
    this.data = Object.fromEntries(CHANNELS.map((c) => [c, []]));
    this.gps = [];
  }

  add(tMs, s) {
    if (tMs < this.start || (this.times.length && tMs <= this.times.at(-1))) return; // keep t increasing
    this.times.push(tMs);
    for (const c of CHANNELS) this.data[c].push(r4(s[c]));
  }

  addGps(tMs, { lat, lon, speed }) {
    this.gps.push({ t: tMs, lat, lon, speed_mps: speed == null || Number.isNaN(speed) ? null : r4(speed) });
  }

  get count() {
    return this.times.length;
  }

  take(nowMs) {
    const start = Math.max(this.start, nowMs - MAX_SPAN_MS);
    const keep = this.times.map((t) => t >= start && t <= nowMs);
    const n = keep.filter(Boolean).length;
    let batch = null;
    if (n >= 2) {
      const pick = (arr) => arr.filter((_, i) => keep[i]);
      batch = {
        started_at: new Date(start).toISOString(),
        ended_at: new Date(nowMs).toISOString(),
        samples: { t: pick(this.times).map((t) => t - start), ...Object.fromEntries(CHANNELS.map((c) => [c, pick(this.data[c])])) },
        gps: this.gps.filter((g) => g.t >= start && g.t <= nowMs).map((g) => ({ ...g, t: g.t - start })),
      };
    }
    this.reset(nowMs);
    return batch;
  }
}
