// Severity over time: one line PER speed band (never mix bands: faster = bigger jolt).
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BAND_HEX } from "../colors";

const BANDS = [
  { key: "slow", label: "slow (< 30 km/h)" },
  { key: "mid", label: "mid (30-60 km/h)" },
  { key: "fast", label: "fast (> 60 km/h)" },
];

export default function HistoryChart({ rows }) {
  const byDay = {};
  for (const r of rows) (byDay[r.day] ??= { day: r.day })[r.speed_band] = r.max_severity;
  const data = Object.values(byDay).sort((a, b) => a.day.localeCompare(b.day));
  const used = BANDS.filter((b) => rows.some((r) => r.speed_band === b.key));

  return (
    <div className="h-64" role="img" aria-label="Severity over time by speed band">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid stroke="#1e293b" />
          <XAxis dataKey="day" stroke="#94a3b8" fontSize={12} />
          <YAxis stroke="#94a3b8" fontSize={12} unit="" />
          <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #1e293b", borderRadius: 12 }} />
          <Legend />
          {used.map((b) => (
            <Line key={b.key} type="monotone" dataKey={b.key} name={b.label} stroke={BAND_HEX[b.key]} strokeWidth={2} dot connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
