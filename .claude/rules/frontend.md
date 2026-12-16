---
paths:
  - "frontend/**"
---

# Frontend rules (React + Leaflet + Recharts)

- Vite + React, function components and hooks. Plain CSS or one small CSS file per page.
- API base URL from `VITE_API_URL` (default `http://localhost:4000`).
- Map: react-leaflet with OpenStreetMap tiles. Credit OSM in the map corner.
- Marker colour by severity (low / medium / high). Popup: report count, first/last seen,
  severity, "Mark fixed" button.
- Side panel: notifications list (newest first) and a Recharts line chart of severity
  over time for the selected pothole. Label simulated growth as "simulated".
- Poll `/potholes` every 5 s (no websockets needed for PoC).
- Handle empty, loading and error states with one short message each.
- Keep it demo-ready: one page, clear title, works on a laptop screen for the video.
