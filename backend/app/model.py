"""The ONE place the backend imports the model. Never copy ai/ code into backend/.

ai/ is a plain folder next to backend/ (in the repo, and at /app/ai in the Docker image).
"""
import sys
from pathlib import Path

AI_DIR = Path(__file__).resolve().parents[2] / "ai"
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from predict import predict_window, severity_level  # noqa: E402

__all__ = ["predict_window", "severity_level"]
