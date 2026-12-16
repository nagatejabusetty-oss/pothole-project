---
name: bike-data-merge
description: Merge one bike ride recorded with the Sensor Logger app (separate Accelerometer, Gravity, Gyroscope, Location files from the handlebar phone plus the pillion phone's Annotation file) into one labelled 100 Hz table. Use when new bike ride exports arrive in data/raw/bike/.
---

# Bike ride merge workflow

Expected input per ride: `data/raw/bike/<ride_name>/`
- Phone 1 (handlebar, zipped CSV export): `Accelerometer.csv`, `Gravity.csv`,
  `Gyroscope.csv`, `Location.csv` (has speed), maybe `Orientation.csv`.
- Phone 2 (pillion): `Annotation.csv` (taps "Pothole" / "Bump") and its own `Location.csv`.
- Alternative (solo ride): Google Maps pins file instead of Annotation.

## Steps
1. Inspect: list files, `head -3` each, check the time column (`time` in epoch ns
   and `seconds_elapsed`). Both phones had auto time ON, so join on EPOCH time.
2. Convert epoch to seconds. Build a 100 Hz time grid over the handlebar phone's range.
3. Interpolate accel, gravity, gyro to the grid. Location: forward-fill lat/lon;
   speed from Location.csv (m/s → km/h); if missing, compute from GPS.
4. Trim the first and last 10 s (phone still on stand).
5. Labels from Annotation taps: a tap happens AFTER the hit, so search the 3 s BEFORE
   each tap for the biggest vertical jolt; label that peak ± 1 s with the tapped class.
   If no clear peak, drop the tap and log it.
6. Solo-ride pins: label the biggest jolt within 20 m of each pin.
7. Everything else = `normal`, except 2 s around any label (left unlabelled).
8. Save `data/raw/bike/<ride_name>/merged.csv`, then run the `dataset-adapter` skill (bike).
9. Print: duration, speed range, label counts, dropped taps. Flag rides with < 5 labels.

## Sanity checks
- Gravity magnitude ≈ 9.8 m/s² when still. If not, the units are wrong.
- Pothole jolts should be visible spikes. Plot 3 examples to `ai/reports/bike_examples.png`.
