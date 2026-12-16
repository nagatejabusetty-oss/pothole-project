---
name: train-evaluate
description: Full model pipeline - make 2-sec windows, compute features, split by session, train Random Forest and 1D-CNN, evaluate each dataset separately, save reports. Use for any training, retraining or evaluation task.
---

# Train + evaluate workflow

Input: `data/processed/*.parquet` (common format). Output: models in `ai/models/`,
reports in `ai/reports/`.

## 1. Windows (`ai/features.py`)
- 2.0 s windows (200 samples at 100 Hz), 1.0 s step (50% overlap).
- Window label: `pothole` if any pothole sample in the centre 1 s; else `bump` if any
  bump sample in centre 1 s; else `normal`. Drop windows with mixed/unknown edge labels.
- Keep `session_id`, `source`, centre lat/lon per window (not used as features).

## 2. Features (same function used by /predict)
- `vert` = dot(accel, gravity / |gravity|) per sample.
- peak |vert|, std vert, range vert (max − min)
- jerk = max |diff(vert)| × 100 Hz
- gyro peak = max of |gyro| magnitude
- speed = mean speed in window
- speed drop = speed at first 0.5 s − speed at last 0.5 s
- jolt ÷ speed = peak |vert| / max(speed, 5)
Return a DataFrame; keep feature column order in one constant `FEATURES`.

## 3. Split (never by row)
- RoadSens: GroupShuffleSplit by session, 80/20, seed 42.
- PVS: sessions 1-6 train, 7-9 test (bump + normal only).
- Assert no session_id is in both train and test.
- Merge all TRAIN parts into one training set.

## 4. Random Forest (`ai/train_rf.py`)
- `RandomForestClassifier(n_estimators=300, class_weight="balanced", random_state=42, n_jobs=-1)`
- Save `ai/models/rf.joblib` + `FEATURES` list.
- Save feature importances plot to `ai/reports/rf_feature_importance.png`.

## 5. 1D-CNN (`ai/train_cnn.py`)
- Input: mounting-independent channels [vert, hacc, gyro_mag] (3 × 200) + speed as extra input.
- Not shipped (see docs/DECISIONS_LOG.md): it flags ~46% of non-potholes. Keep for comparison only.
- Small net: 3 × (Conv1d → BatchNorm → ReLU → MaxPool), global avg pool, concat speed,
  Linear → 3 classes. Weighted cross-entropy (inverse class frequency).
- Early stop on a validation split taken from TRAIN sessions. Seed 42. CPU is fine.
- Save `ai/models/cnn.pt`.

## 6. Evaluate (`ai/evaluate.py`)
- For EACH model and EACH test source separately (roadsens, pvs):
  pothole recall, pothole precision, F1 per class, confusion matrix.
- PVS has no potholes: report its FALSE POTHOLE RATE (bump/normal predicted as pothole).
- Save `ai/reports/<model>_<source>.json` and `<model>_<source>_cm.png`.
- Print one small table: model × source × pothole recall / precision / false-pothole rate.

## 7. Shipped model and extra checks
- Shipped = `ai/models/rf_nospeed.joblib` (set in `ai/predict.py`, see docs/DECISIONS_LOG.md).
- Event-level test and speed sweep: `ai/research_label_rule.py`, `ai/research_speed_sweep.py`.
- Always add 5-fold GroupKFold (by session) numbers next to any single split (`ai/research_checks.py`).

## Done check
- No leakage assertion passed. Reports saved. Numbers in README copied from reports only.
- Call the advisor once to review results before saying done.
