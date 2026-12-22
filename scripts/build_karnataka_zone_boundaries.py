"""Build dissolved 4-zone GeoJSON boundaries for the Flood Map overlay.

Reads data/reference/karnataka_districts_adm2_v1/districts.geojson (ODbL 1.0) and
dissolves district polygons into the 4 rainfall zones from backend/app/zones.py.
Outputs frontend/src/data/karnatakaZoneBoundaries.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from shapely.geometry import mapping, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.zones import DISTRICT_TO_ZONE, NIC_TO_CANONICAL_DISTRICT, ZONE_LABELS, ZONE_NOMINAL_ANNUAL_MM, ZONE_ORDER  # noqa: E402

IN_PATH = ROOT / "data" / "reference" / "karnataka_districts_adm2_v1" / "districts.geojson"
OUT_PATH = ROOT / "frontend" / "src" / "data" / "karnatakaZoneBoundaries.json"

RANGE_LABELS = {
    "coastal": "3,000–4,000 mm",
    "malnad": "1,500–3,000 mm",
    "north_interior": "500–700 mm",
    "south_maidan": "700–900 mm",
}
ZONE_COLOURS = {
    "coastal": "#0d47a1",
    "malnad": "#1b5e20",
    "north_interior": "#e65100",
    "south_maidan": "#6a1b9a",
}


def round_coords(obj, digits=3):
    if isinstance(obj, (list, tuple)):
        if len(obj) == 2 and isinstance(obj[0], (int, float)) and isinstance(obj[1], (int, float)):
            return [round(obj[0], digits), round(obj[1], digits)]
        return [round_coords(item, digits) for item in obj]
    return obj


def main() -> int:
    adm2 = json.loads(IN_PATH.read_text(encoding="utf-8"))
    grouped: dict[str, list] = {z: [] for z in ZONE_ORDER}
    for feat in adm2["features"]:
        did = feat["properties"]["district_id"]
        canonical = NIC_TO_CANONICAL_DISTRICT[did]
        zone = DISTRICT_TO_ZONE[canonical]
        grouped[zone].append(shape(feat["geometry"]))

    features = []
    for zone in ZONE_ORDER:
        merged = unary_union(grouped[zone]).simplify(0.008, preserve_topology=True)
        rep = merged.representative_point()
        geom = mapping(merged)
        geom["coordinates"] = round_coords(geom["coordinates"], 3)
        features.append({
            "type": "Feature",
            "id": f"zone:{zone}",
            "properties": {
                "id": zone,
                "label": ZONE_LABELS[zone],
                "range_mm": RANGE_LABELS[zone],
                "nominal_annual_mm": list(ZONE_NOMINAL_ANNUAL_MM[zone]),
                "color": ZONE_COLOURS[zone],
                "label_point": [round(rep.y, 3), round(rep.x, 3)],
            },
            "geometry": geom,
        })

    fc = {
        "type": "FeatureCollection",
        "source": "Dissolved from data/reference/karnataka_districts_adm2_v1 (geoBoundaries gbOpen ODbL 1.0)",
        "features": features,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(fc, ensure_ascii=False, separators=(",", ":"))
    OUT_PATH.write_text(raw + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(raw)} bytes, {len(features)} zones)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
