---
paths:
  - "ai/**"
  - "simulator/**"
---

# AI rules (Python)

- Python 3.11. Libraries: pandas, numpy, scipy, scikit-learn, torch, fastapi, uvicorn,
  pyarrow, matplotlib, joblib. Pin versions in `ai/requirements.txt`.
- Plain, readable code. Small functions. Type hints on public functions.
- Fixed random seed (42) everywhere so results repeat.
- Never load a full raw CSV into the chat. Inspect with `head`, `.info()`, `.describe()`.
- Every adapter outputs EXACTLY the common format columns (see CLAUDE.md), in SI units:
  accel m/s², gyro rad/s, speed km/h, time in seconds from session start.
- Keep `session_id` and `source` (roadsens / pvs / bike) on every row.
- Split by `session_id`, never by row. Assert no session appears in both train and test.
- Fit scalers / thresholds on TRAIN only.
- Evaluate each source separately and save to `ai/reports/<model>_<source>.json`
  plus a confusion matrix PNG. Print pothole recall first.
- `/predict` input: one 2-sec window of raw samples + lat/lon/speed.
  Output: `{label, confidence, severity, lat, lon}`. Same feature code as training
  (import from `features.py`, never copy it).
- Model files: save with joblib (RF) / `torch.save` (CNN) into `ai/models/`. Keep < 50 MB.
- For the full train flow, use the `train-evaluate` skill. For new data, `dataset-adapter`.
