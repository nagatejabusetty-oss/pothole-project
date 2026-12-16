# Backend handoff: how to use the model (for tonight)

Idea in one line: the backend calls ONE function, `predict_window`, and gets a pothole answer.
Restaurant picture: the model is the kitchen. The backend is the waiter. The waiter only passes
the order (200 sensor readings) and brings back the dish (`label`). The waiter never cooks.

```
phone/simulator --window--> backend POST /predict --> predict_window() --> {label, confidence, severity, lat, lon}
```

## 1. Setup (same versions as the model, or you get a warning)
Python 3.11. In `backend/requirements.txt` pin exactly: `joblib==1.6.0 numpy==2.4.6 pandas==3.1.2 scikit-learn==1.9.1`. No torch.
Never retrain on Windows. The model is the file `ai/models/rf_nospeed.joblib` (set once in `ai/predict.py`).

## 2. Call it
```python
import sys
sys.path.insert(0, "<repo>/ai")            # ai/ is a plain folder, not a package
from predict import predict_window, severity_level
out = predict_window(samples, lat, lon)    # {"label","confidence","severity","lat","lon"}
level = severity_level(out["severity"])    # "low" | "medium" | "high" (marker colour)
```

## 3. Input (`samples`): a dict of lists, 200 numbers each = 2 seconds at 100 Hz
`ax ay az` (accel without gravity, m/s²), `gx gy gz` (gyro, rad/s), `grav_x grav_y grav_z` (gravity, m/s²).
`speed` is optional and NOT used. A wrong length or a NaN raises `ValueError` -> return HTTP 422.

## 4. Output
| key | meaning |
|---|---|
| label | `pothole`, `bump` or `normal` |
| confidence | probability of that label, 0 to 1 |
| severity | peak up-down jolt in the window, m/s² (raw number) |
| lat, lon | passed through as you gave them |

## 5. Things to know
1. Test without data: `python ai/test_predict.py`. Real example windows: `ai/fixtures/windows.json`.
2. The old "fake /predict until the model arrives" is over. The real model is here.
3. Severity is the RAW jolt. A faster vehicle feels a bigger jolt. To say "this pothole is growing",
   compare reports in the same speed band, or scale by speed. Growth over weeks is SIMULATED: label it.
4. The model also calls about 1 in 3 speed bumps a pothole. The OpenStreetMap speed-breaker filter is required.
5. Honest numbers: about 1 in 3 pothole events found at 10% false alarms on quiet road, on city data
   (`ai/reports/label_rule_results.md`). Do not claim more in the UI or the video.
6. The phone (or simulator) must send all 9 sensor keys from section 3. For a quick demo, send the windows from `ai/fixtures/windows.json`.
7. `.claude/rules/backend.md` now says FastAPI (it said Node before). Follow it.
