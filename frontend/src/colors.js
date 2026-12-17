// Hex colours for the map and charts (JS needs real colours; Tailwind classes live in index.css @theme).
// Keep the two in step: same Tailwind palette names.
export const SEVERITY_HEX = { low: "#facc15", medium: "#f97316", high: "#ef4444" }; // yellow-400, orange-500, red-500
export const STATUS_HEX = {
  detected: "#94a3b8", pending_inspection: "#38bdf8", confirmed: "#ef4444", rejected: "#71717a",
  repair_scheduled: "#a78bfa", fixed: "#34d399", reopened: "#f472b6",
};
export const BAND_HEX = { slow: "#38bdf8", mid: "#f59e0b", fast: "#f472b6" };
