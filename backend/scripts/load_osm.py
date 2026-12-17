"""Load speed bumps / toll gates from a GeoJSON file into osm_features (used by the OSM filter).

    python -m scripts.load_osm data/osm_demo.geojson

Each feature: Point geometry, properties {"osm_id": int, "type": "speed_bump" | "toll_gate"}.
Safe to run again (osm_id is unique). Real data: export from Overpass (highway=speed_bump,
barrier=toll_booth) and convert to this shape.
"""
import json
import sys
from pathlib import Path

import psycopg


def load(conn, path: Path) -> int:
    """Returns how many NEW features were added."""
    added = 0
    for f in json.loads(Path(path).read_text())["features"]:
        lon, lat = f["geometry"]["coordinates"][:2]
        p = f["properties"]
        if p["type"] not in ("speed_bump", "toll_gate"):
            raise ValueError(f"unknown type {p['type']!r} (osm_id {p['osm_id']})")
        cur = conn.execute(
            "INSERT INTO osm_features (osm_id, type, geom) VALUES "
            "(%s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) ON CONFLICT (osm_id) DO NOTHING",
            (p["osm_id"], p["type"], lon, lat))
        added += cur.rowcount
    return added


if __name__ == "__main__":
    from app.config import settings

    with psycopg.connect(settings.database_url) as c:
        print(f"added {load(c, Path(sys.argv[1]))} features")
