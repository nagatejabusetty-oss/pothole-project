"""Test the backend entry point WITHOUT data/. Uses ai/fixtures/windows.json.

Run:  python ai/test_predict.py     (from the repo root, or from anywhere)
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

AI = Path(__file__).resolve().parent
REPO = AI.parent
FIXTURES = json.loads((AI / "fixtures/windows.json").read_text())

# The backend runs from backend/ and imports like this. Same code, run in a fresh process.
SNIPPET = f"""
import sys, json
sys.path.insert(0, {str(AI)!r})
from predict import predict_window, severity_level
fx = json.load(open({str(AI / 'fixtures/windows.json')!r}))
out = [predict_window(f["samples"], f["lat"], f["lon"]) for f in fx]
assert "torch" not in sys.modules, "torch must not be imported"
print(json.dumps(out))
"""


def test_same_as_expected_from_other_folders() -> None:
    for cwd in (REPO, REPO / "backend" if (REPO / "backend").exists() else REPO, Path(tempfile.gettempdir())):
        res = subprocess.run([sys.executable, "-c", SNIPPET], cwd=cwd, capture_output=True, text=True)
        assert res.returncode == 0, f"cwd={cwd}\n{res.stderr}"
        got = json.loads(res.stdout.strip().splitlines()[-1])
        for g, f in zip(got, FIXTURES):
            e = f["expected"]
            assert g["label"] == e["label"] and set(g) == {"label", "confidence", "severity", "lat", "lon"}
            assert abs(g["confidence"] - e["confidence"]) < 1e-6 and abs(g["severity"] - e["severity"]) < 1e-6
        print(f"from {cwd}: OK ({[g['label'] for g in got]})")


def test_bad_input_and_levels() -> None:
    sys.path.insert(0, str(AI))
    from predict import predict_window, severity_level

    s = dict(FIXTURES[0]["samples"])
    s.pop("speed")  # speed is optional
    assert predict_window(s)["label"] == FIXTURES[0]["expected"]["label"]
    for bad in ({"ax": [0.0] * 10}, {**s, "ax": [0.0] * 199}, {**s, "ax": [float("nan")] * 200}):
        try:
            predict_window(bad)
        except ValueError:
            continue
        raise AssertionError("bad input was accepted")
    assert [severity_level(x) for x in (0.5, 2.5, 9.0)] == ["low", "medium", "high"]
    print("bad input rejected, severity levels OK")


if __name__ == "__main__":
    test_same_as_expected_from_other_folders()
    test_bad_input_and_levels()
