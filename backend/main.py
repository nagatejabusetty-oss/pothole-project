"""FastAPI app. Run from backend/:  uvicorn main:app --reload --port 4000"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(title="Pothole Early Warning API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    """Server is up. Does not touch the database (load balancer calls it often)."""
    return {"status": "ok"}
