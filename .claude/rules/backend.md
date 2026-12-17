---
paths:
  - "backend/**"
---

# Backend rules (FastAPI + PostGIS + auth)

Database tables, ER diagram, status flow and settings: `docs/DB_SCHEMA.md` (source of truth).
Model use: `docs/BACKEND_HANDOFF.md`.

## Stack
- Python 3.11, FastAPI, `psycopg` v3 (pool), pydantic v2, PyJWT, `pwdlib[bcrypt]` for passwords.
- Run: `uvicorn main:app --reload --port 4000` from `backend/`.
- Database: ALWAYS Docker locally: `docker compose up -d db` (`docker-compose.yml` in repo root, image
  `postgis/postgis:16-3.4`, user/password/db = pothole). Never install Postgres on the laptop.
- Deploy: AWS load balancer -> EC2 server(s) -> RDS PostgreSQL (see `docs/DEPLOY.md`).
  Servers must be STATELESS (all state in the database, JWT only). Caddy sends `/api/*` to the
  backend WITHOUT the `/api` prefix, so routes have no `/api` prefix. `backend/Dockerfile` (already
  written) builds from the REPO ROOT and runs `python -m db.migrate` on start: migrate takes a
  `pg_advisory_lock` and every migration is safe to run again. Listen on `0.0.0.0:4000`.
- Clustering (step 7) takes `pg_advisory_xact_lock` on a grid-cell key before finding / creating a
  pothole, so two servers never create two potholes for the same spot.
- Config from `backend/.env`: DATABASE_URL, JWT_SECRET, JWT_EXPIRE_MIN=1440, CORS_ORIGINS, PORT=4000.
  Commit `.env.example` only.
- `backend/requirements.txt` pins scikit-learn, numpy, pandas, joblib to the SAME versions as
  `ai/requirements.txt`. No torch.

## Folder layout
```
backend/
  main.py              creates app, CORS, routers, /health
  app/config.py        settings from .env
  app/db.py            connection pool, run SQL
  app/auth.py          hash/verify password, create/read JWT, get_current_user, require_role(...)
  app/schemas.py       pydantic request/response models
  app/routers/         auth.py, trips.py, potholes.py, inspections.py, admin.py, dashboard.py, notifications.py
  app/services/        ingest.py (batch -> windows -> model), cluster.py, status.py, notify.py
  db/migrations/       001_init.sql, 002_seed_settings.sql ... (plain SQL, run in order)
  db/migrate.py        python -m db.migrate  (applies new files, tracks them in schema_migrations)
  scripts/seed.py      demo users, vehicles, OSM features, simulated history
  scripts/load_osm.py  load speed bumps / toll gates from a committed GeoJSON
  tests/               pytest
```

## Auth and roles
- Email + password. Login returns a JWT (`sub` = user id, `role`). Send as `Authorization: Bearer <token>`.
- `POST /auth/register` creates DRIVERS only. Inspectors and admins are created by an admin.
- Every route except `/health`, `/auth/register`, `/auth/login` needs a valid token.
- Check roles with one dependency `require_role("admin")` etc. Never trust a role sent in the body.
- Drivers may only touch their own vehicles and trips (check `owner_id` in SQL, return 404 not 403).

| role | can do |
|---|---|
| driver | own vehicles, start/stop trips, upload batches, see confirmed + repair_scheduled potholes nearby |
| inspector | inspection queue (assigned to them), mark real/fake, mark fixed, see all potholes |
| admin | everything: dashboard, all potholes, assign inspector, schedule repair, settings, users, notifications |

## Endpoints
Full details for the frontend live in `docs/API_ROUTES.md`. Update it in the SAME commit as
any route change (table row + details block with real examples from tests).

```
GET   /health
POST  /auth/register            {email, password, name}            -> driver
POST  /auth/login               {email, password}                  -> {access_token, user}
GET   /auth/me
POST  /vehicles                 driver   {type, label?}
GET   /vehicles/me              driver
POST  /trips                    driver   {vehicle_id}               -> trip
POST  /trips/{id}/batches       driver   batch (see below)          -> 202 {batch_id, status}
POST  /trips/{id}/end           driver
GET   /trips/{id}/batches       driver/admin  (upload + processing status)
GET   /potholes/nearby?lat&lon&radius_km=10    any role (drivers get only confirmed/repair_scheduled)
GET   /potholes?status&bbox     inspector/admin
GET   /potholes/{id}            inspector/admin  (pothole + reports + inspections + events)
GET   /potholes/{id}/history    inspector/admin  (severity over time, by speed band)
GET   /inspections/queue        inspector (assigned to me) / admin (all pending)
POST  /potholes/{id}/inspections inspector/admin {verdict: real|fake, observed_level?, notes}
PATCH /potholes/{id}/assign     admin    {inspector_id}
PATCH /potholes/{id}/schedule-repair  admin {repair_due_date}
PATCH /potholes/{id}/fixed      inspector/admin {note?}
GET   /dashboard/summary?lat&lon&radius_km=10   admin/inspector
GET   /notifications            own;  PATCH /notifications/{id}/read
GET   /admin/users, POST /admin/users {email,password,name,role}, PATCH /admin/users/{id} {is_active}
GET   /admin/settings, PUT /admin/settings/{key} {value}
POST  /predict                  admin only (test one window; same shape as BACKEND_HANDOFF)
```

## Batch upload (phone sends every 2 minutes)
```json
{ "seq": 7, "started_at": "...", "ended_at": "...",
  "samples": { "t": [ms since started_at...],
               "ax": [...], "ay": [...], "az": [...],          // m/s2, WITHOUT gravity
               "gx": [...], "gy": [...], "gz": [...],          // rad/s (phone sends deg/s -> convert in app)
               "grav_x": [...], "grav_y": [...], "grav_z": [...] },
  "gps": [ {"t": ms, "lat": .., "lon": .., "speed_mps": ..}, ... ] }
```
- All sample arrays same length. Max ~150 s per batch, max body 5 MB (gzip allowed). Else 422.
- `(trip_id, seq)` is unique: a retry of the same batch returns the first result, never double counts.
- Save the batch row as `received`, return 202 at once, process in a FastAPI BackgroundTask.

## Processing one batch (`services/ingest.py`), in this order
1. Resample all channels to exactly 100 Hz using `t` (linear interpolation). Phones give 50-200 Hz.
2. Cut 2 s windows (200 samples) with a step of 0.25 s. Skip windows with gaps > 0.2 s in raw data.
3. `predict_window(window)` for each. Keep `label == "pothole"` and `confidence >= min_confidence`.
4. Lat/lon/speed of a window = GPS interpolated at the window centre. No GPS fix -> drop the window.
5. Merge this vehicle's pothole windows closer than `merge_gap_s` into ONE report (max severity,
   max confidence). Also merge with the vehicle's last report if within merge gap + 15 m (batch edge).
6. OSM filter: if within `filter_radius_m` of a speed bump / toll gate, save report with
   `filtered_reason`, `pothole_id = NULL`, stop.
7. Cluster: nearest pothole within `cluster_radius_m` with status not `fixed`/`rejected` -> join it;
   a `fixed`/`rejected` one -> join it but count only reports after `status_changed_at`;
   none -> create pothole with status `detected`.
8. Update pothole stats (report_count, vehicle_count = DISTINCT vehicle_id, avg/max severity,
   level, last_seen, centroid).
9. Status rules (`services/status.py`): vehicle_count reaches `vehicle_threshold` ->
   `detected`/`fixed`/`rejected` becomes `pending_inspection` (or `reopened`) + notify all admins.
10. Severity growth: compare average severity of the last 7 days vs before, SAME speed band only
   (slow < 30, mid 30-60, fast > 60 km/h). Up one level -> `severity_grew` notification.
11. Mark batch `processed` with counts, or `failed` with the error. Steps 5-10 in ONE transaction.
   Lock the pothole row (`SELECT ... FOR UPDATE`) while updating it.

## Status changes
- Only through `services/status.py` `change_status(pothole_id, to, actor_id, note)`. It checks the
  allowed move (see `docs/DB_SCHEMA.md`), writes `pothole_events`, sets `status_changed_at`,
  creates notifications. Wrong move -> 409 `{"error": "cannot go from X to Y"}`.
- Inspection `real` -> `confirmed`; `fake` -> `rejected`. Only the assigned inspector or an admin.

## Dashboard (`GET /dashboard/summary`)
Within `radius_km` of (lat, lon) using `ST_DWithin(geom, point, radius_km*1000)`:
count per status, count per severity level, total distinct vehicles affected, model detections
today, filtered by OSM today, pending inspections, average days from `pending_inspection` to `fixed`.

## General
- Parameterised SQL only (`%s` / named). Never string concat.
- Points: `geography(Point, 4326)`. Input order is (lat, lon); PostGIS `ST_MakePoint(lon, lat)`.
- Validate bodies with pydantic. Errors are JSON `{"error": "..."}` with the right status code.
- Store times as `timestamptz` (UTC). Return ISO strings.
- Simulated data: `simulated = true` on vehicles/trips/reports. Growth over weeks is SIMULATED (seed script).
- Model accuracy is limited (`ai/reports/operating_point.md`). Never show accuracy numbers in API text.
- Tests: follow `docs/BUILD_PLAN.md` (phases, test-first, real test DB). Cover: auth + roles, batch idempotency, merge rule, OSM filter, clustering, threshold,
  every allowed / blocked status move. Use `ai/fixtures/windows.json` for model input.
