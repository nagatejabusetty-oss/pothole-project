"""FastAPI app. Run from backend/:  uvicorn main:app --reload --port 4000"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import close_pool
from app.errors import add_error_handlers
from app.routers import admin, auth, dashboard, inspections, notifications, potholes, predict, trips, vehicles


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    close_pool()


app = FastAPI(title="Pothole Early Warning API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
add_error_handlers(app)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(vehicles.router)
app.include_router(trips.router)
app.include_router(potholes.router)
app.include_router(inspections.router)
app.include_router(dashboard.router)
app.include_router(notifications.router)
app.include_router(predict.router)


@app.get("/health")
def health() -> dict:
    """Server is up. Does not touch the database (load balancer calls it often)."""
    return {"status": "ok"}
