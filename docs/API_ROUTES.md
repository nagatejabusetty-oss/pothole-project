# API routes (for the frontend)

Every backend route is listed here. The frontend is built from THIS file.
Rule: when you add or change a route, update this file in the SAME commit. A test
(`backend/tests/test_api_routes_doc.py`) fails if a route in the app is missing here.
Live docs while the backend runs: `http://localhost:4000/docs` (FastAPI Swagger).

Base URL: local `http://localhost:4000`, production `/api`.
Auth: `Authorization: Bearer <token>` on every route except the ones marked `public`.
Errors are always `{"error": "message"}` with the status code below.
Status column: `planned` -> `done` (built + tested).

## All routes

| # | method | path | role | what it does | frontend page | status |
|---|---|---|---|---|---|---|
| 1 | GET | /health | public | server is up | - | done |
| 2 | POST | /auth/register | public | sign up as driver | /register | done |
| 3 | POST | /auth/login | public | get token | /login | done |
| 4 | GET | /auth/me | any | current user | all (on load) | done |
| 5 | POST | /vehicles | driver | add my vehicle | /drive | done |
| 6 | GET | /vehicles/me | driver | my vehicles | /drive | done |
| 7 | POST | /trips | driver | start trip | /drive | done |
| 8 | POST | /trips/{id}/batches | driver | upload 2-min sensor batch | /drive | done |
| 9 | POST | /trips/{id}/end | driver | stop trip | /drive | done |
| 10 | GET | /trips/{id}/batches | driver, admin | upload + processing status | /drive | done |
| 11 | GET | /potholes/nearby | any | potholes within radius (drivers: confirmed only) | /drive, /admin | done |
| 12 | GET | /potholes | inspector, admin | list with status / bbox filter | /admin, /inspect | done |
| 13 | GET | /potholes/{id} | inspector, admin | pothole + reports + inspections + history | /admin/potholes/:id, /inspect/:id | done |
| 14 | GET | /potholes/{id}/history | inspector, admin | severity over time by speed band | /admin/potholes/:id | done |
| 15 | GET | /inspections/queue | inspector, admin | potholes to inspect | /inspect | done |
| 16 | POST | /potholes/{id}/inspections | inspector, admin | mark real / fake | /inspect/:id | done |
| 17 | PATCH | /potholes/{id}/assign | admin | assign inspector | /admin/potholes/:id | done |
| 18 | PATCH | /potholes/{id}/schedule-repair | admin | set repair date | /admin/potholes/:id | done |
| 19 | PATCH | /potholes/{id}/fixed | inspector, admin | mark fixed | /inspect/:id, /admin/potholes/:id | done |
| 20 | GET | /dashboard/summary | inspector, admin | counts within radius | /admin | done |
| 21 | GET | /notifications | any | my notifications | bell (all) | done |
| 22 | PATCH | /notifications/{id}/read | any | mark read | bell (all) | done |
| 23 | GET | /admin/users | admin | list users | /admin/users | done |
| 24 | POST | /admin/users | admin | create inspector / admin | /admin/users | done |
| 25 | PATCH | /admin/users/{id} | admin | activate / deactivate | /admin/users | done |
| 26 | GET | /admin/settings | admin | all settings | /admin/settings | done |
| 27 | PUT | /admin/settings/{key} | admin | change a setting | /admin/settings | done |
| 28 | POST | /predict | admin | test the model on one window | - | done |

## Route details

Write one block per route WHEN you build it, in this exact format. Keep examples real
(copy them from a passing test).

### Template
```
### <METHOD> <path>  (#<number>)
Role: <public | driver | inspector | admin>
Query / path params: <name: type - meaning> or none
Request body:
  { ...example JSON... }
Response <code>:
  { ...example JSON... }
Errors: <code> <when>, ...
Notes for frontend: <polling, pagination, what to show on error>
```

### Example: POST /auth/login  (#3)
```
Role: public
Request body:
  { "email": "driver1@demo.in", "password": "secret123" }
Response 200:
  { "access_token": "eyJ...", "token_type": "bearer",
    "user": { "id": 3, "email": "driver1@demo.in", "name": "Ravi", "role": "driver" } }
Errors: 401 wrong email or password, 401 user is inactive, 422 bad body
Notes for frontend: save access_token in localStorage, then go to the page for user.role
```

### GET /health  (#1)
```
Role: public
Query / path params: none
Request body: none
Response 200:
  { "status": "ok" }
Errors: none (no answer = server is down)
Notes for frontend: not needed by pages. The load balancer calls it. It does not check the database.
```

### POST /auth/register  (#2)
```
Role: public
Request body:
  { "email": "ravi@demo.in", "password": "secret123", "name": "Ravi" }
Response 201:
  { "id": 3, "email": "ravi@demo.in", "name": "Ravi", "role": "driver", "is_active": true,
    "created_at": "2026-12-17T10:20:00Z" }
Errors: 409 email already registered (case ignored), 422 bad email / password < 8 chars / empty name
Notes for frontend: always makes a driver ("role" in the body is ignored). Then call /auth/login.
```

### POST /auth/login  (#3)
```
Role: public
Request body:
  { "email": "driver1@demo.in", "password": "secret123" }
Response 200:
  { "access_token": "eyJ...", "token_type": "bearer",
    "user": { "id": 3, "email": "driver1@demo.in", "name": "Ravi", "role": "driver",
              "is_active": true, "created_at": "2026-12-17T10:20:00Z" } }
Errors: 401 wrong email or password, 401 user is inactive, 422 bad body
Notes for frontend: save access_token in localStorage, then go to the page for user.role.
  Token lasts JWT_EXPIRE_MIN (24 h). Any 401 later -> remove token, go to /login.
```

### GET /auth/me  (#4)
```
Role: any logged-in user
Response 200: same "user" object as in login
Errors: 401 no token / bad or expired token / user deactivated
Notes for frontend: call on app load to check the saved token.
```

### GET /admin/users  (#23)
```
Role: admin
Response 200: [ { "id": 1, "email": "admin@demo.in", "name": "Admin", "role": "admin",
                  "is_active": true, "created_at": "..." }, ... ]   (ordered by id)
Errors: 401, 403 not admin
```

### POST /admin/users  (#24)
```
Role: admin
Request body:
  { "email": "insp@demo.in", "password": "secret123", "name": "Meena", "role": "inspector" }
Response 201: the new user object
Errors: 409 email exists, 422 bad body or role not driver/inspector/admin, 403 not admin
```

### PATCH /admin/users/{id}  (#25)
```
Role: admin
Request body:
  { "is_active": false }
Response 200: the user object with the new is_active
Errors: 404 user not found, 422 bad body, 403 not admin
Notes for frontend: a deactivated user's token stops working at once (401).
```

### POST /vehicles  (#5)
```
Role: driver
Request body:
  { "type": "car", "label": "KA01", "simulated": false }     (type: car | bike | auto | bus | truck; label optional)
Response 201:
  { "id": 4, "type": "car", "label": "KA01", "simulated": false, "created_at": "2026-12-17T08:00:00Z" }
Errors: 401, 403 not a driver, 422 unknown type / label > 50 chars
Notes for frontend: "simulated" is only for the simulator; the driver page never sends it.
```

### GET /vehicles/me  (#6)
```
Role: driver
Response 200: [ { "id": 4, "type": "car", "label": "KA01", "simulated": false, "created_at": "..." } ]
Errors: 401, 403 not a driver
Notes for frontend: empty list -> ask the driver to add a vehicle before Start.
```

### POST /trips  (#7)
```
Role: driver (own vehicle only)
Request body:
  { "vehicle_id": 4 }
Response 201:
  { "id": 9, "vehicle_id": 4, "status": "active", "started_at": "2026-12-17T08:00:00Z",
    "ended_at": null, "simulated": false }
Errors: 404 vehicle not found / not mine, 403 not a driver, 422 bad body
```

### POST /trips/{id}/batches  (#8)
```
Role: driver (own trip only)
Request body (JSON, may be gzip with header Content-Encoding: gzip):
  { "seq": 7, "started_at": "2026-12-17T08:00:00+00:00", "ended_at": "2026-12-17T08:02:00+00:00",
    "samples": { "t": [0, 10, 20, ...],                       // ms since started_at, always increasing
                 "ax": [...], "ay": [...], "az": [...],        // m/s2 WITHOUT gravity
                 "gx": [...], "gy": [...], "gz": [...],        // rad/s (convert deg/s on the phone!)
                 "grav_x": [...], "grav_y": [...], "grav_z": [...] },
    "gps": [ { "t": 0, "lat": 12.0, "lon": 80.0, "speed_mps": 5.0 }, ... ] }   // gps may be []
Response 202:
  { "batch_id": 41, "seq": 7, "status": "received" }
Errors: 404 trip not found / not mine, 409 trip already ended, 413 body over 5 MB (or over 25 MB unzipped),
        422 arrays of different length / t not increasing / > 150 s / timezone missing in times
Notes for frontend: same seq again is safe: returns the FIRST batch_id and status, never counted twice.
  Keep failed uploads in a queue and retry with the SAME seq. Times need a timezone (use toISOString()).
  Processing runs after the reply; poll GET /trips/{id}/batches to see "processed".
```

### POST /trips/{id}/end  (#9)
```
Role: driver (own trip only)
Response 200: the trip with "status": "ended" and "ended_at" set
Errors: 404 trip not found / not mine, 409 trip already ended
Notes for frontend: send any queued batches BEFORE ending (uploads to an ended trip get 409).
```

### GET /trips/{id}/batches  (#10)
```
Role: driver (own trip) or admin (any trip)
Response 200:
  [ { "id": 41, "seq": 1, "started_at": "...", "ended_at": "...", "raw_rate_hz": 100.0,
      "sample_count": 200, "window_count": 1, "pothole_windows": 1, "reports": 1,
      "status": "processed", "error": null, "created_at": "..." } ]           (ordered by seq)
Errors: 404 trip not found / not mine
Notes for frontend: status received -> processed | failed. "reports" = pothole reports from this batch.
```

### POST /predict  (#28)
```
Role: admin
Request body:
  { "samples": { "ax": [200 numbers], "ay": [...], "az": [...], "gx": [...], "gy": [...], "gz": [...],
                 "grav_x": [...], "grav_y": [...], "grav_z": [...] }, "lat": 1.5, "lon": 2.5 }
Response 200:
  { "label": "pothole", "confidence": 1.0, "severity": 2.046, "lat": 1.5, "lon": 2.5 }
Errors: 422 wrong length / missing channel / NaN, 403 not admin
Notes for frontend: test tool only. Do not show accuracy numbers in the UI.
```

### Pothole object (used by #11-19)
```
{ "id": 12, "lat": 24.366217, "lon": 88.637748, "status": "pending_inspection",
  "report_count": 3, "vehicle_count": 3, "avg_severity": 2.5, "max_severity": 3.0,
  "severity_level": "medium", "assigned_inspector_id": null, "repair_due_date": null,
  "first_seen": "2026-12-17T08:00:01Z", "last_seen": "2026-12-17T08:20:01Z",
  "status_changed_at": "2026-12-17T08:20:02Z" }
status: detected | pending_inspection | confirmed | rejected | repair_scheduled | fixed | reopened
severity_level: low | medium | high (colour of the marker). avg/max_severity = raw jolt m/s2.
```

### GET /potholes/nearby  (#11)
```
Role: any logged-in user
Query: lat (required), lon (required), radius_km (optional, default setting nearby_radius_km = 10, max 50)
Response 200: [ { ...pothole object..., "distance_m": 1002.4 }, ... ]   nearest first, max 500
Errors: 422 lat/lon missing or out of range
Notes for frontend: drivers get ONLY confirmed + repair_scheduled. Admin / inspector get every status
  (grey out "detected"). Driver warning: use distance_m < warn_radius_m (300).
```

### GET /potholes  (#12)
```
Role: inspector, admin
Query: status (optional, comma list: "confirmed,detected"), bbox (optional "west,south,east,north" =
  Leaflet map.getBounds().toBBoxString()), limit (default 200, max 1000), offset (default 0)
Response 200: [ pothole object, ... ]   newest last_seen first
Errors: 422 unknown status / bad bbox, 403 driver
```

### GET /potholes/{id}  (#13)
```
Role: inspector, admin
Response 200: pothole object plus
  "reports": [ { "id": 1, "vehicle_id": 4, "lat": .., "lon": .., "detected_at": "...", "severity": 2.046,
                 "severity_level": "low", "confidence": 1.0, "speed_kmh": 14.4, "speed_band": "slow",
                 "simulated": false } ]                                  (last 100, newest first)
  "inspections": [ { "id": 1, "pothole_id": 12, "inspector_id": 2, "inspector_name": "Meena",
                     "verdict": "real", "observed_level": "high", "notes": "deep", "inspected_at": "..." } ]
  "events": [ { "id": 1, "from_status": "pending_inspection", "to_status": "confirmed", "actor_id": 2,
                "actor_name": "Meena", "note": "inspection: real", "created_at": "..." } ]   (oldest first;
                actor_id null = system, e.g. threshold reached)
Errors: 404 not found, 403 driver
```

### GET /potholes/{id}/history  (#14)
```
Role: inspector, admin
Response 200: [ { "day": "2026-12-17", "speed_band": "slow", "reports": 1, "avg_severity": 2.046,
                  "max_severity": 2.046 } ]       one row per day (UTC) and speed band, oldest first
Errors: 404 not found
Notes for frontend: draw one line PER speed band (slow < 30, mid 30-60, fast > 60 km/h). Never mix bands:
  a faster vehicle feels a bigger jolt. Label the chart "growth over weeks is simulated" in the demo.
```

### GET /inspections/queue  (#15)
```
Role: inspector (only potholes assigned to me), admin (all)
Response 200: [ pothole object, ... ]   status pending_inspection or reopened, oldest first
```

### POST /potholes/{id}/inspections  (#16)
```
Role: the assigned inspector, or admin
Request body:
  { "verdict": "real", "observed_level": "high", "notes": "deep, 20 cm" }   (observed_level, notes optional)
Response 201:
  { "inspection": { ...see #13... }, "pothole": { ...pothole object, "status": "confirmed"... } }
Errors: 403 not the assigned inspector, 404 not found, 409 {"error": "cannot go from detected to confirmed"}
        (only pending_inspection / reopened can be inspected), 422 verdict not real | fake
Notes for frontend: real -> confirmed, fake -> rejected. Show the 409 error text as is.
```

### PATCH /potholes/{id}/assign  (#17)
```
Role: admin
Request body:  { "inspector_id": 2 }
Response 200: pothole object with assigned_inspector_id
Errors: 422 not an active inspector, 409 status is detected / rejected / fixed, 404 not found
Notes for frontend: the inspector gets an "inspection_assigned" notification.
```

### PATCH /potholes/{id}/schedule-repair  (#18)
```
Role: admin
Request body:  { "repair_due_date": "2026-12-24" }
Response 200: pothole object, "status": "repair_scheduled", "repair_due_date": "2026-12-24"
Errors: 409 not confirmed yet, 422 date in the past, 404 not found
```

### PATCH /potholes/{id}/fixed  (#19)
```
Role: the assigned inspector, or admin
Request body:  { "note": "patched" }     (note optional; send {} for none)
Response 200: pothole object, "status": "fixed"
Errors: 409 not repair_scheduled, 403 other inspector, 404 not found
Notes for frontend: a fixed pothole reopens itself if enough NEW vehicles report it again.
```

### GET /dashboard/summary  (#20)
```
Role: inspector, admin
Query: lat, lon (required), radius_km (default 10, max 100)
Response 200:
  { "lat": 12.0, "lon": 80.0, "radius_km": 10.0, "total": 6,
    "by_status": { "detected": 1, "pending_inspection": 2, "confirmed": 1, "rejected": 0,
                   "repair_scheduled": 0, "fixed": 1, "reopened": 1 },
    "by_level": { "low": 1, "medium": 0, "high": 0 },        (open potholes only: not fixed / rejected)
    "vehicles_affected": 1, "detections_today": 1, "filtered_today": 0,
    "pending_inspections": 3, "avg_days_to_fix": 4.0 }      (avg_days_to_fix null if nothing fixed yet)
Errors: 422 lat/lon missing, 403 driver
Notes for frontend: "today" = Indian calendar day. filtered_today = detections dropped near speed bumps / tolls.
```

### GET /notifications  (#21)
```
Role: any logged-in user (own notifications)
Query: unread_only (default false), limit (default 50, max 200)
Response 200:
  { "unread_count": 2,
    "items": [ { "id": 5, "pothole_id": 12, "type": "inspection_assigned",
                 "message": "You were assigned to inspect pothole #12.", "read_at": null, "created_at": "..." } ] }
Notes for frontend: type = threshold_reached | inspection_assigned | confirmed | rejected | repair_scheduled |
  fixed | reopened | severity_grew. Poll every 30-60 s for the bell badge (unread_count).
```

### PATCH /notifications/{id}/read  (#22)
```
Role: owner of the notification
Response 200: the notification with read_at set (calling again keeps the first read_at)
Errors: 404 not found or not mine
```

### GET /admin/settings  (#26)
```
Role: admin
Response 200: [ { "key": "vehicle_threshold", "value": "3", "updated_at": "..." }, ... ]  (sorted by key)
```

### PUT /admin/settings/{key}  (#27)
```
Role: admin
Request body:  { "value": "5" }     (always a string)
Response 200:  { "key": "vehicle_threshold", "value": "5", "updated_at": "..." }
Errors: 404 unknown key, 422 not a number / out of range:
  vehicle_threshold 1-100 (integer), cluster_radius_m 1-50, filter_radius_m 0-200, merge_gap_s 0-10,
  nearby_radius_km 0.1-100, warn_radius_m 10-5000, min_confidence 0-1
```
