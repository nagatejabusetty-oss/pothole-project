"""The ONE thing the backend calls:  predict_window(samples, lat, lon).

Supported import (works from any folder, e.g. when the backend runs inside backend/):

    import sys
    sys.path.insert(0, "<repo>/ai")          # ai/ is a plain folder, not a package
    from predict import predict_window, severity_level

Needs only numpy, pandas, scikit-learn, joblib (same versions as ai/requirements.txt).
No torch, no data/ folder, no parquet reads.

samples: dict of lists, 200 numbers each (2 seconds at 100 Hz):
    ax ay az      accel WITHOUT gravity (m/s^2)
    gx gy gz      gyro (rad/s)
    grav_x grav_y grav_z   gravity (m/s^2)
    speed         optional, NOT used by the shipped model
Returns: {label, confidence, severity, lat, lon}
    label      "pothole" | "bump" | "normal"
    confidence probability of that label (0-1)
    severity   peak vertical jolt in the window, m/s^2 (raw; compare across speeds in the backend)
"""
import json
import sys
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:  # lets `features` import when this file is loaded by path
    sys.path.insert(0, str(HERE))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402

from features import features_from_window  # noqa: E402

MODEL_FILE = "rf_nospeed.joblib"  # the shipped model. Change ONLY here (see docs/DECISIONS_LOG.md)
_LEVELS = json.loads((HERE / "reports/severity_levels.json").read_text())


@lru_cache(maxsize=1)
def load_model() -> dict:
    """Load the model bundle once. Warns if library versions differ from the ones used to train."""
    bundle = joblib.load(HERE / "models" / MODEL_FILE)
    now = {"sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__,
           "joblib": joblib.__version__}
    diff = {k: (v, now.get(k)) for k, v in bundle["versions"].items() if now.get(k) != v}
    if diff:
        warnings.warn(f"library versions differ from training (trained, installed): {diff}", stacklevel=2)
    return bundle


def severity_level(severity: float) -> str:
    """'low' | 'medium' | 'high' from the peak jolt (cut-offs: ai/reports/severity_levels.json)."""
    if severity <= _LEVELS["low_max"]:
        return "low"
    return "medium" if severity <= _LEVELS["medium_max"] else "high"


def predict_window(samples: Dict[str, list], lat: Optional[float] = None,
                   lon: Optional[float] = None) -> dict:
    bundle = load_model()
    feats = features_from_window(samples)
    x = feats[bundle["features"]]
    if x.isna().to_numpy().any():
        raise ValueError("samples contain NaN, or the model needs a feature that is missing")
    proba = bundle["model"].predict_proba(x)[0]
    k = int(np.argmax(proba))
    label = bundle["classes"][int(bundle["model"].classes_[k])]
    return {"label": label, "confidence": round(float(proba[k]), 4),
            "severity": round(float(feats["vert_peak"].iloc[0]), 3), "lat": lat, "lon": lon}
