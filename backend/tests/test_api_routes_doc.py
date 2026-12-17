"""Every route in the app must have a row in docs/API_ROUTES.md (the frontend contract)."""
import re
from pathlib import Path

from fastapi.routing import APIRoute

DOC = Path(__file__).resolve().parents[2] / "docs/API_ROUTES.md"
# Table row: | 8 | POST | /trips/{id}/batches | ...
ROW = re.compile(r"^\|\s*\d+\s*\|\s*([A-Z]+)\s*\|\s*(/\S*)\s*\|", re.MULTILINE)


def _norm(path: str) -> str:
    """/trips/{trip_id}/batches and /trips/{id}/batches are the same route."""
    return re.sub(r"\{[^}]*\}", "{}", path)


def test_every_app_route_is_in_api_routes_doc():
    from main import app

    documented = {(m, _norm(p)) for m, p in ROW.findall(DOC.read_text())}
    # APIRoute = our own routes only (skips /docs, /openapi.json, /redoc).
    in_app = {(m, r.path) for r in app.routes if isinstance(r, APIRoute)
              for m in r.methods if m not in ("HEAD", "OPTIONS")}
    missing = sorted(f"{m} {p}" for m, p in in_app if (m, _norm(p)) not in documented)
    assert not missing, f"routes missing from docs/API_ROUTES.md: {missing}"
