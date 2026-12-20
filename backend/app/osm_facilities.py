"""Unverified OpenStreetMap emergency facility fallback when verified shelters are empty.

Reads the tracked reference dataset at data/reference/karnataka_osm_emergency_facilities_v1/.
Never presents OSM entries as verified flood shelters.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Query

from .location_weather import in_karnataka_bbox

router = APIRouter()

DATA_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "reference"
    / "karnataka_osm_emergency_facilities_v1"
    / "facilities.json"
)
CATEGORY_ORDER = ("police", "fire_station", "health_centre", "district_control_room")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def directions_url(dest_lat: float, dest_lon: float, origin_lat: float | None = None, origin_lon: float | None = None) -> str:
    params = {"api": "1", "destination": f"{dest_lat},{dest_lon}"}
    if origin_lat is not None and origin_lon is not None:
        params["origin"] = f"{origin_lat},{origin_lon}"
    return "https://www.google.com/maps/dir/?" + urlencode(params)


@lru_cache(maxsize=1)
def _load_dataset() -> dict | None:
    if not DATA_PATH.is_file():
        return None
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def _decorate(record: dict, origin_lat: float | None = None, origin_lon: float | None = None) -> dict:
    dist = None
    if origin_lat is not None and origin_lon is not None:
        dist = round(haversine_km(origin_lat, origin_lon, record["latitude"], record["longitude"]), 1)
    return {
        "id": record["id"],
        "category": record["category"],
        "category_label": record["category_label"],
        "name": record["name"],
        "district_id": record["district_id"],
        "district_name": record["district_name"],
        "latitude": record["latitude"],
        "longitude": record["longitude"],
        "address": record.get("address"),
        "phone": record.get("phone"),
        "straight_line_km": dist,
        "directions_url": directions_url(record["latitude"], record["longitude"], origin_lat, origin_lon),
        "source": "OpenStreetMap (ODbL 1.0)",
        "unverified": True,
        "verified_shelter": False,
    }


@router.get("/api/shelters/osm-fallback")
def osm_fallback(
    latitude: float | None = Query(None, ge=-90, le=90, allow_inf_nan=False),
    longitude: float | None = Query(None, ge=-180, le=180, allow_inf_nan=False),
    district_id: str | None = Query(None, min_length=1, max_length=100),
    per_category: int = Query(1, ge=1, le=3),
):
    dataset = _load_dataset()
    if not dataset or not isinstance(dataset.get("facilities"), list):
        return {
            "status": "unavailable",
            "scope": "none",
            "source": "OpenStreetMap (ODbL 1.0)",
            "unverified": True,
            "facilities": [],
            "message": "OSM emergency facility dataset is unavailable.",
        }

    facilities = dataset["facilities"]
    has_point = latitude is not None and longitude is not None
    if has_point and in_karnataka_bbox(latitude, longitude):
        picked: list[dict] = []
        for cat in CATEGORY_ORDER:
            candidates = [r for r in facilities if r.get("category") == cat]
            candidates.sort(key=lambda r: haversine_km(latitude, longitude, r["latitude"], r["longitude"]))
            picked.extend(_decorate(r, latitude, longitude) for r in candidates[:per_category])
        picked.sort(key=lambda r: r["straight_line_km"] if r["straight_line_km"] is not None else 1e9)
        return {
            "status": "available",
            "scope": "point",
            "source": "OpenStreetMap (ODbL 1.0)",
            "licence": "ODbL 1.0",
            "retrieved_at": dataset.get("retrieved_at"),
            "unverified": True,
            "notice": dataset.get("notice"),
            "facilities": picked,
        }

    if district_id:
        in_district = [r for r in facilities if r.get("district_id") == district_id]
        picked = []
        for cat in CATEGORY_ORDER:
            candidates = [r for r in in_district if r.get("category") == cat]
            candidates.sort(key=lambda r: (r["name"].startswith("Unnamed "), r["name"].lower()))
            picked.extend(_decorate(r) for r in candidates[:per_category])
        return {
            "status": "available",
            "scope": "district",
            "district_id": district_id,
            "source": "OpenStreetMap (ODbL 1.0)",
            "licence": "ODbL 1.0",
            "retrieved_at": dataset.get("retrieved_at"),
            "unverified": True,
            "notice": dataset.get("notice"),
            "facilities": picked,
        }

    return {
        "status": "available",
        "scope": "none",
        "source": "OpenStreetMap (ODbL 1.0)",
        "licence": "ODbL 1.0",
        "retrieved_at": dataset.get("retrieved_at"),
        "unverified": True,
        "notice": dataset.get("notice"),
        "facilities": [],
    }
