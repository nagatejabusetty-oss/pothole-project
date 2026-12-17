from fastapi import APIRouter, Depends, HTTPException

from app.auth import require_role
from app.model import predict_window
from app.schemas import PredictIn, PredictOut

router = APIRouter(tags=["model"])


@router.post("/predict", response_model=PredictOut, dependencies=[Depends(require_role("admin"))])
def predict(body: PredictIn):
    """Admin test tool: run the model on ONE 2 s window (200 samples per channel)."""
    try:
        return predict_window(body.samples, body.lat, body.lon)
    except (ValueError, KeyError) as e:
        raise HTTPException(422, f"bad window: {e}")
