---
paths:
  - "backend/**"
---

# Backend rules (FastAPI + PostGIS)

- Python 3.11, FastAPI, `psycopg` (v3) driver. Run: `uvicorn main:app --reload --port 4000`.
- Config from `backend/.env` (DATABASE_URL, PORT=4000). Commit `.env.example` only.
- `backend/requirements.txt` pins scikit-learn, numpy, pandas, joblib to the SAME versions as
  `ai/requirements.txt`. No torch.
- Model: do NOT copy ai code. Use the one entry point (see docs/BACKEND_HANDOFF.md):
  `sys.path.insert(0, "<repo>/ai"); from predict import predict_window, severity_level`.
- Use parameterised SQL (`%s` / named params). Never build SQL with string concat.
- Store points as `geography(Point, 4326)`. Index with GIST.
- Clustering: a new report joins an existing pothole if `ST_DWithin(geom, new_point, 15)`.
  Otherwise create a new pothole.
- Tables (minimum): `reports` (each detection), `potholes` (clusters: first_seen,
  last_seen, report_count, avg_severity, max_severity, status), `notifications`.
- Endpoints: `POST /predict` (window in, `{label, confidence, severity, lat, lon}` out),
  `POST /reports`, `GET /potholes` (bbox filter), `GET /potholes/{id}/history`,
  `PATCH /potholes/{id}/fixed`, `GET /notifications`.
- Notify when a pothole reaches N reports (start N = 3) or its severity grows.
- Ignore reports near OSM toll gates / speed bumps (pre-loaded table). The model flags about 4 in 10
  speed bumps, so this filter is required, not optional.
- Severity is the raw peak jolt. To see "growth over weeks", compare reports in the same speed band
  (or scale by speed). Growth over weeks is SIMULATED: say so.
- Validate request bodies (pydantic). Return JSON errors `{"error": "..."}` with proper status codes.
- No auth (out of scope for PoC). Keep SQL in `backend/db/` migration files.
