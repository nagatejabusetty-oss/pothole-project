import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { distanceM, nearestWarning } from "./geo";
import { gzipJson } from "./gzip";
import { startLoop } from "./loop";
import { Recorder } from "./recorder";
import { DEG2RAD, motionToSample } from "./sensors";
import { Uploader } from "./uploader";

// ---------- sensors ----------

describe("motionToSample", () => {
  const ev = {
    acceleration: { x: 0.5, y: -0.2, z: 1.0 },
    accelerationIncludingGravity: { x: 0.5, y: 9.6, z: 2.0 },
    rotationRate: { alpha: 90, beta: 180, gamma: -45 }, // deg/s
  };

  test("gyro deg/s -> rad/s with beta->gx, gamma->gy, alpha->gz", () => {
    const s = motionToSample(ev);
    expect(s.gx).toBeCloseTo(180 * DEG2RAD);
    expect(s.gy).toBeCloseTo(-45 * DEG2RAD);
    expect(s.gz).toBeCloseTo(90 * DEG2RAD);
    expect(s.gx).toBeCloseTo(Math.PI);
  });

  test("acceleration without gravity is used as is; gravity = includingGravity - acceleration", () => {
    const s = motionToSample(ev);
    expect([s.ax, s.ay, s.az]).toEqual([0.5, -0.2, 1.0]);
    expect(s.grav_x).toBeCloseTo(0);
    expect(s.grav_y).toBeCloseTo(9.8);
    expect(s.grav_z).toBeCloseTo(1.0);
  });

  test("no acceleration (null x) -> null (phone not supported)", () => {
    expect(motionToSample({ ...ev, acceleration: { x: null, y: null, z: null } })).toBeNull();
    expect(motionToSample({ ...ev, acceleration: null })).toBeNull();
  });

  test("missing rotationRate -> gyro 0", () => {
    const s = motionToSample({ ...ev, rotationRate: null });
    expect([s.gx, s.gy, s.gz]).toEqual([0, 0, 0]);
  });
});

// ---------- recorder ----------

const S = { ax: 0.123456, ay: 0, az: 0, gx: 0, gy: 0, gz: 0, grav_x: 0, grav_y: 9.81, grav_z: 0 };

describe("Recorder", () => {
  test("t is ms since the batch start, always increasing (repeated time dropped), values rounded", () => {
    const r = new Recorder(1_000_000);
    r.add(1_000_000, S);
    r.add(1_000_010, S);
    r.add(1_000_010, S); // same time -> dropped
    r.add(1_000_005, S); // back in time -> dropped
    r.add(1_000_020, S);
    r.addGps(1_000_015, { lat: 12.1, lon: 80.2, speed: null });
    const b = r.take(1_000_030);
    expect(b.samples.t).toEqual([0, 10, 20]);
    expect(b.samples.ax).toEqual([0.1235, 0.1235, 0.1235]);
    expect(Object.values(b.samples).every((a) => a.length === 3)).toBe(true);
    expect(b.gps).toEqual([{ t: 15, lat: 12.1, lon: 80.2, speed_mps: null }]);
    expect(b.started_at).toBe(new Date(1_000_000).toISOString());
    expect(b.ended_at).toBe(new Date(1_000_030).toISOString());
  });

  test("take() starts a new batch: next t starts again near 0", () => {
    const r = new Recorder(0);
    r.add(0, S); r.add(10, S);
    r.take(120_000);
    r.add(120_005, S); r.add(120_015, S);
    expect(r.take(240_000).samples.t).toEqual([5, 15]);
  });

  test("fewer than 2 samples -> no batch", () => {
    const r = new Recorder(0);
    r.add(5, S);
    expect(r.take(120_000)).toBeNull();
  });

  test("a batch never covers more than 150 s (old samples are cut)", () => {
    const r = new Recorder(0);
    for (let t = 0; t <= 200_000; t += 1000) r.add(t, S);
    const b = r.take(200_000);
    expect(b.samples.t.at(-1)).toBeLessThanOrEqual(150_000);
    expect(new Date(b.ended_at) - new Date(b.started_at)).toBeLessThanOrEqual(150_000);
  });
});

// ---------- uploader + loop ----------

const batch = (n = 1) => ({ started_at: "x", ended_at: "y", samples: { t: [0, n] }, gps: [] });

describe("Uploader", () => {
  test("seq goes 1, 2, 3 and each batch is sent once", async () => {
    const send = vi.fn(async () => ({ status: "received" }));
    const up = new Uploader(9, send);
    up.enqueue(batch()); up.enqueue(batch()); up.enqueue(batch());
    await up.flush();
    expect(send.mock.calls.map(([b]) => b.seq)).toEqual([1, 2, 3]);
    expect(up.stats()).toMatchObject({ sent: 3, waiting: 0 });
  });

  test("failed upload is kept and retried with the SAME seq", async () => {
    let fail = true;
    const send = vi.fn(async () => {
      if (fail) throw Object.assign(new Error("Cannot reach the server."), { status: 0 });
      return {};
    });
    const up = new Uploader(9, send);
    up.enqueue(batch());
    await up.flush();
    expect(up.stats()).toMatchObject({ sent: 0, waiting: 1, lastError: "Cannot reach the server." });
    up.enqueue(batch());
    fail = false;
    await up.flush();
    expect(send.mock.calls.map(([b]) => b.seq)).toEqual([1, 1, 2]);
    expect(up.stats()).toMatchObject({ sent: 2, waiting: 0, lastError: null });
  });

  test("queue and next seq survive a page reload (localStorage, per trip)", async () => {
    const down = vi.fn(async () => { throw Object.assign(new Error("offline"), { status: 0 }); });
    const a = new Uploader(9, down);
    a.enqueue(batch()); a.enqueue(batch());
    await a.flush();
    const send = vi.fn(async () => ({}));
    const b = new Uploader(9, send); // after reload
    b.enqueue(batch());
    await b.flush();
    expect(send.mock.calls.map(([x]) => x.seq)).toEqual([1, 2, 3]);
    expect(new Uploader(10, send).stats().waiting).toBe(0); // other trip: own queue
  });

  test("a batch the server will never accept (409 trip ended, 422) is dropped, the rest go on", async () => {
    const send = vi.fn(async (b) => {
      if (b.seq === 1) throw Object.assign(new Error("trip already ended"), { status: 409 });
      return {};
    });
    const up = new Uploader(9, send);
    up.enqueue(batch()); up.enqueue(batch());
    await up.flush();
    expect(up.stats()).toMatchObject({ sent: 1, waiting: 0, dropped: 1 });
  });

  test("5xx is kept for retry", async () => {
    const send = vi.fn(async () => { throw Object.assign(new Error("internal error"), { status: 500 }); });
    const up = new Uploader(9, send);
    up.enqueue(batch());
    await up.flush();
    expect(up.stats().waiting).toBe(1);
  });
});

describe("2-minute loop (fake timers)", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  test("after 120 s one batch is sent with seq 1, then seq 2 at 240 s", async () => {
    vi.setSystemTime(0);
    const rec = new Recorder(Date.now());
    const send = vi.fn(async () => ({}));
    const up = new Uploader(9, send);
    const feed = setInterval(() => rec.add(Date.now(), S), 10); // 100 Hz phone
    const stop = startLoop(rec, up, 120_000);

    await vi.advanceTimersByTimeAsync(119_000);
    expect(send).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1_000);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0][0].seq).toBe(1);
    expect(send.mock.calls[0][0].samples.t.length).toBeGreaterThan(11_000);
    await vi.advanceTimersByTimeAsync(120_000);
    expect(send.mock.calls.map(([b]) => b.seq)).toEqual([1, 2]);

    stop();
    clearInterval(feed);
    await vi.advanceTimersByTimeAsync(240_000);
    expect(send).toHaveBeenCalledTimes(2);
  });
});

// ---------- warning distance ----------

describe("warning", () => {
  const me = { lat: 12.95, lon: 79.97 };
  const north = (m) => ({ lat: me.lat + m / 111_195, lon: me.lon });

  test("distance is right to a few metres", () => {
    expect(distanceM(me, north(300))).toBeCloseTo(300, -1);
  });

  test("shows for a confirmed pothole at 250 m, not at 400 m", () => {
    expect(nearestWarning(me, [{ id: 1, status: "confirmed", ...north(250) }], 300)?.id).toBe(1);
    expect(nearestWarning(me, [{ id: 1, status: "confirmed", ...north(400) }], 300)).toBeNull();
  });

  test("picks the nearest; ignores other statuses", () => {
    const list = [
      { id: 1, status: "confirmed", ...north(280) },
      { id: 2, status: "repair_scheduled", ...north(120) },
      { id: 3, status: "fixed", ...north(10) },
    ];
    const w = nearestWarning(me, list, 300);
    expect(w.id).toBe(2);
    expect(w.distance_m).toBeCloseTo(120, -1);
  });

  test("no GPS yet -> no warning", () => {
    expect(nearestWarning(null, [{ id: 1, status: "confirmed", ...me }], 300)).toBeNull();
  });
});

// ---------- gzip ----------

test("gzipJson gives bytes that unzip to the same JSON", async () => {
  const obj = { seq: 1, samples: { t: [0, 10] } };
  const bytes = await gzipJson(obj);
  expect(bytes[0]).toBe(0x1f); // gzip magic
  const text = await new Response(new Response(bytes).body.pipeThrough(new DecompressionStream("gzip"))).text();
  expect(JSON.parse(text)).toEqual(obj);
});
