export const STATUS_LABEL = {
  detected: "Detected",
  pending_inspection: "Needs inspection",
  confirmed: "Confirmed",
  rejected: "Rejected (fake)",
  repair_scheduled: "Repair scheduled",
  fixed: "Fixed",
  reopened: "Reopened",
};
export const STATUSES = Object.keys(STATUS_LABEL);

const STATUS_CLASS = {
  detected: "text-status-detected", pending_inspection: "text-status-pending_inspection",
  confirmed: "text-status-confirmed", rejected: "text-status-rejected",
  repair_scheduled: "text-status-repair_scheduled", fixed: "text-status-fixed", reopened: "text-status-reopened",
};
const LEVEL_CLASS = { low: "text-severity-low", medium: "text-severity-medium", high: "text-severity-high" };

const base = "inline-flex items-center gap-1.5 rounded-full border border-current/40 bg-slate-950 px-2 py-0.5 text-xs font-semibold whitespace-nowrap";

export function StatusBadge({ status }) {
  return (
    <span className={`${base} ${STATUS_CLASS[status] ?? "text-slate-300"}`}>
      <span className="size-2 rounded-full bg-current" aria-hidden />
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

export function SeverityBadge({ level }) {
  if (!level) return null;
  return (
    <span className={`${base} ${LEVEL_CLASS[level] ?? "text-slate-300"}`}>
      <span className="size-2 rounded-full bg-current" aria-hidden />
      {level[0].toUpperCase() + level.slice(1)} severity
    </span>
  );
}
