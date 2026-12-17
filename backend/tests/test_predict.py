"""The backend can load the shipped model and label a known pothole window."""
import json
from pathlib import Path

import pytest

FIXTURES = json.loads((Path(__file__).resolve().parents[2] / "ai/fixtures/windows.json").read_text())


# "error": a library-version warning from load_model() fails the test (pins must match ai/).
@pytest.mark.filterwarnings("error")
def test_predict_window_labels_fixture_pothole_as_pothole():
    from app.model import predict_window

    pothole = next(f for f in FIXTURES if f["true_label"] == "pothole")
    out = predict_window(pothole["samples"], pothole["lat"], pothole["lon"])

    assert out["label"] == "pothole", f"fixture {pothole['name']} should be a pothole, got {out}"
    assert set(out) == {"label", "confidence", "severity", "lat", "lon"}, f"unexpected keys: {out}"
