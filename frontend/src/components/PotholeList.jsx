// Potholes as a sortable table (laptop) or as cards (phone).
import { ArrowDownUp } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { fmtDate, fmtNum } from "../format";
import { usePhone } from "../hooks/useMediaQuery";
import { SeverityBadge, StatusBadge } from "./Badges";

const COLS = [
  { key: "id", label: "ID" },
  { key: "status", label: "Status" },
  { key: "max_severity", label: "Severity" },
  { key: "vehicle_count", label: "Vehicles" },
  { key: "report_count", label: "Reports" },
  { key: "last_seen", label: "Last seen" },
];

export default function PotholeList({ potholes, linkTo, label = "Potholes" }) {
  const phone = usePhone();
  const [sort, setSort] = useState(null); // { key, dir: 1 | -1 }

  const rows = useMemo(() => {
    if (!sort) return potholes;
    return [...potholes].sort((a, b) => (a[sort.key] > b[sort.key] ? 1 : a[sort.key] < b[sort.key] ? -1 : 0) * sort.dir);
  }, [potholes, sort]);

  const toggle = (key) => setSort((s) => (s?.key === key ? { key, dir: -s.dir } : { key, dir: 1 }));

  if (phone) {
    return (
      <ul aria-label={label} className="space-y-2">
        {rows.map((p) => (
          <li key={p.id}>
            <Link to={linkTo(p)} className="block rounded-xl border border-slate-800 bg-slate-950 p-3 hover:border-slate-600">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">#{p.id}</span>
                <StatusBadge status={p.status} />
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-400">
                <SeverityBadge level={p.severity_level} />
                <span>{p.vehicle_count} vehicles</span>
                <span>· {fmtDate(p.last_seen)}</span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-slate-400">
          <tr>
            {COLS.map((c) => (
              <th key={c.key} className="border-b border-slate-800 p-2 font-medium">
                <button className="inline-flex items-center gap-1 whitespace-nowrap hover:text-slate-100" onClick={() => toggle(c.key)}>
                  {c.label} <ArrowDownUp className="size-3" aria-hidden />
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id} className="border-b border-slate-800/60 hover:bg-slate-800/40">
              <td className="p-2"><Link className="font-semibold text-amber-400 underline" to={linkTo(p)}>#{p.id}</Link></td>
              <td className="p-2"><StatusBadge status={p.status} /></td>
              <td className="p-2"><SeverityBadge level={p.severity_level} /> <span className="text-slate-400">{fmtNum(p.max_severity, 2)}</span></td>
              <td className="p-2">{p.vehicle_count}</td>
              <td className="p-2">{p.report_count}</td>
              <td className="p-2 text-slate-400">{fmtDate(p.last_seen)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
