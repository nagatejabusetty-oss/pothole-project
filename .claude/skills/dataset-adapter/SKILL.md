---
name: dataset-adapter
description: Convert a raw dataset (RoadSens-4M, PVS, or our Sensor Logger bike data) into the project's common format parquet. Use when adding or fixing an adapter in ai/adapters/.
---

# Dataset adapter workflow

Goal: every source ends as `data/processed/<source>.parquet` with these columns:
`time, ax, ay, az, gx, gy, gz, grav_x, grav_y, grav_z, lat, lon, speed, label, session_id, source`
Units: time s (from session start), accel m/s² (gravity REMOVED), gyro rad/s,
gravity m/s², speed km/h. Label in {pothole, bump, normal}.

## Steps

1. Inspect first: list files, `head -5` of one file, row count. Note column names + units.
   Do not read whole files.
2. Write `ai/adapters/<source>.py` with one function `load(raw_dir) -> DataFrame`
   and a `__main__` that saves the parquet and prints a short summary
   (rows, sessions, label counts, speed min/median/max).
3. Apply the source-specific notes below.
4. Shared cleaning (put in `ai/preprocess.py`, reuse for all sources):
   - Speed from GPS when missing: haversine distance between consecutive fixes ÷ time,
     forward-fill to 100 Hz, smooth with ~1 s rolling median, km/h.
   - Gravity angle fix: vertical jolt = dot(accel, gravity_unit_vector). Store it later
     in features, but keep raw axes here.
   - Resample to 100 Hz if needed.
5. Sanity check, then print: label counts per session, any NaN %, speed range.
6. Commit adapter code only (never data).

## Source notes

**RoadSens-4M**
- Unzip `~/Downloads/30341143.zip` to `data/raw/roadsens/`, then extract inner `.rar`
  files (`unrar x` or `7z x`).
- Columns: `accelerometer_x/y/z` (gravity removed), `gravity_x/y/z`,
  `gyroscope_x/y/z`, `location_latitude/longitude`, `seconds_elapsed`, `annotation_text`.
- 96 anomaly CSVs + 5 normal CSVs. Skip `99.csv` (broken). One file = one session.
- Labels are long (~4 s median). Keep label only from label start to start + 2 s;
  rest of that span → drop (not normal, not pothole) to avoid fuzzy labels.
- Rows with no label in anomaly files: treat as `normal` only if > 2 s from any label.
- No speed column → compute from GPS.

**PVS (Kaggle)**
- Use dashboard sensor columns. Accel INCLUDES gravity: estimate gravity with a slow
  moving average (~1-2 s window) per axis, then accel_clean = accel − gravity.
- Check units: if accel ≈ 1 at rest it is in g → × 9.81. If gyro looks like deg/s → convert.
- Labels: speed_bump_asphalt / speed_bump_cobblestone → `bump`; no_speed_bump → `normal`.
  There is NO pothole label: never map bad_road to pothole.
- session_id = PVS run number (1-9). Train 1-6, test 7-9.

**Bike (Sensor Logger)**
- Run the `bike-data-merge` skill first, then adapt its merged output.
- session_id = ride name. Train 70% of rides, test 30%.
