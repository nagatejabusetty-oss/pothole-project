// Example API answers, copied from docs/API_ROUTES.md.
export const pothole = (over = {}) => ({
  id: 12, lat: 12.95, lon: 79.97, status: "pending_inspection", report_count: 3, vehicle_count: 3,
  avg_severity: 2.5, max_severity: 3.0, severity_level: "medium", assigned_inspector_id: null,
  repair_due_date: null, first_seen: "2026-12-17T08:00:01Z", last_seen: "2026-12-17T08:20:01Z",
  status_changed_at: "2026-12-17T08:20:02Z", ...over,
});

export const detail = (over = {}) => ({
  ...pothole(over),
  reports: [{ id: 1, vehicle_id: 4, lat: 12.95, lon: 79.97, detected_at: "2026-12-17T08:00:01Z", severity: 2.046,
              severity_level: "low", confidence: 1.0, speed_kmh: 14.4, speed_band: "slow", simulated: false }],
  inspections: [],
  events: [{ id: 1, from_status: "detected", to_status: "pending_inspection", actor_id: null, actor_name: null,
             note: "3 different vehicles reported it", created_at: "2026-12-17T08:20:02Z" }],
  ...(over.extra || {}),
});

export const summary = {
  lat: 12.95, lon: 79.97, radius_km: 10, total: 6,
  by_status: { detected: 1, pending_inspection: 2, confirmed: 1, rejected: 0, repair_scheduled: 0, fixed: 1, reopened: 1 },
  by_level: { low: 1, medium: 3, high: 1 },
  vehicles_affected: 7, detections_today: 4, filtered_today: 2, pending_inspections: 3, avg_days_to_fix: 4.0,
};

export const noNotes = { "GET /notifications": { body: { unread_count: 0, items: [] } } };
