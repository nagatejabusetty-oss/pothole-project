// Distance on Earth in metres (haversine).
export function distanceM(a, b) {
  const R = 6_371_000;
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

const WARN_STATUSES = ["confirmed", "repair_scheduled"];

// Nearest confirmed pothole within warnM of me, with distance_m; or null.
export function nearestWarning(me, potholes, warnM = 300) {
  if (!me) return null;
  let best = null;
  for (const p of potholes ?? []) {
    if (!WARN_STATUSES.includes(p.status)) continue;
    const d = distanceM(me, p);
    if (d <= warnM && (!best || d < best.distance_m)) best = { ...p, distance_m: d };
  }
  return best;
}
