---
paths:
  - "backend/**"
---

# Backend rules (Node + Express + PostGIS)

- Node 20, Express, `pg` driver. Plain JavaScript (ES modules) unless the team picks TS.
- Config from `backend/.env` (DATABASE_URL, AI_URL, PORT=4000). Commit `.env.example` only.
- Use parameterised SQL (`$1, $2`). Never build SQL with string concat.
- Store points as `geography(Point, 4326)`. Index with GIST.
- Clustering: a new report joins an existing pothole if `ST_DWithin(geom, new_point, 15)`.
  Otherwise create a new pothole.
- Tables (minimum): `reports` (each detection), `potholes` (clusters: first_seen,
  last_seen, report_count, avg_severity, max_severity, status), `notifications`.
- Endpoints: `POST /reports`, `GET /potholes` (bbox filter), `GET /potholes/:id/history`,
  `PATCH /potholes/:id/fixed`, `GET /notifications`.
- Notify when a pothole reaches N reports (start N = 3) or its severity grows.
- Ignore reports near OSM toll gates / speed bumps (pre-loaded table).
- Validate request bodies. Return JSON errors `{error: "..."}` with proper status codes.
- No auth (out of scope for PoC). Keep SQL in `backend/db/` migration files.
