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
| 5 | POST | /vehicles | driver | add my vehicle | /drive | planned |
| 6 | GET | /vehicles/me | driver | my vehicles | /drive | planned |
| 7 | POST | /trips | driver | start trip | /drive | planned |
| 8 | POST | /trips/{id}/batches | driver | upload 2-min sensor batch | /drive | planned |
| 9 | POST | /trips/{id}/end | driver | stop trip | /drive | planned |
| 10 | GET | /trips/{id}/batches | driver, admin | upload + processing status | /drive | planned |
| 11 | GET | /potholes/nearby | any | potholes within radius (drivers: confirmed only) | /drive, /admin | planned |
| 12 | GET | /potholes | inspector, admin | list with status / bbox filter | /admin, /inspect | planned |
| 13 | GET | /potholes/{id} | inspector, admin | pothole + reports + inspections + history | /admin/potholes/:id, /inspect/:id | planned |
| 14 | GET | /potholes/{id}/history | inspector, admin | severity over time by speed band | /admin/potholes/:id | planned |
| 15 | GET | /inspections/queue | inspector, admin | potholes to inspect | /inspect | planned |
| 16 | POST | /potholes/{id}/inspections | inspector, admin | mark real / fake | /inspect/:id | planned |
| 17 | PATCH | /potholes/{id}/assign | admin | assign inspector | /admin/potholes/:id | planned |
| 18 | PATCH | /potholes/{id}/schedule-repair | admin | set repair date | /admin/potholes/:id | planned |
| 19 | PATCH | /potholes/{id}/fixed | inspector, admin | mark fixed | /inspect/:id, /admin/potholes/:id | planned |
| 20 | GET | /dashboard/summary | inspector, admin | counts within radius | /admin | planned |
| 21 | GET | /notifications | any | my notifications | bell (all) | planned |
| 22 | PATCH | /notifications/{id}/read | any | mark read | bell (all) | planned |
| 23 | GET | /admin/users | admin | list users | /admin/users | done |
| 24 | POST | /admin/users | admin | create inspector / admin | /admin/users | done |
| 25 | PATCH | /admin/users/{id} | admin | activate / deactivate | /admin/users | done |
| 26 | GET | /admin/settings | admin | all settings | /admin/settings | planned |
| 27 | PUT | /admin/settings/{key} | admin | change a setting | /admin/settings | planned |
| 28 | POST | /predict | admin | test the model on one window | - | planned |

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

### Already decided: POST /trips/{id}/batches  (#8)
```
Role: driver (own trip only)
Request body:  see ".claude/rules/backend.md -> Batch upload"
Response 202:
  { "batch_id": 41, "seq": 7, "status": "received" }
Errors: 404 trip not found / not mine, 409 trip already ended, 413 body too big,
        422 arrays of different length or > 150 s
Notes for frontend: same seq again is safe (returns the first answer). Keep failed
batches in a queue and retry with the same seq.
```
