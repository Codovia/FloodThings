"""Four rainfall zones for Karnataka and district/cell resolvers.

Maps all 31 Karnataka districts to four rainfall regimes:
  - coastal (3 districts, 3,000–4,000 mm nominal)
  - malnad (4 districts, 1,500–3,000 mm nominal)
  - north_interior (13 districts, 500–700 mm nominal)
  - south_maidan (11 districts, 700–900 mm nominal)

District lookup tolerates NIC IDs, former names, known IMD/SACHET spellings,
and small typographical errors without guessing across zones.
"""
from __future__ import annotations

import json
import math
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from .location_weather import in_karnataka_bbox

ROOT = Path(__file__).resolve().parents[2]
ADM2_PATH = ROOT / "data" / "reference" / "karnataka_districts_adm2_v1" / "districts.geojson"

ZONE_ORDER = ("coastal", "malnad", "north_interior", "south_maidan")

ZONE_LABELS = {
    "coastal": "Coastal",
    "malnad": "Malnad / Western Ghats",
    "north_interior": "North Interior",
    "south_maidan": "South Maidan",
}

ZONE_NOMINAL_ANNUAL_MM = {
    "coastal": (3000, 4000),
    "malnad": (1500, 3000),
    "north_interior": (500, 700),
    "south_maidan": (700, 900),
}

ZONE_DISTRICTS = {
    "coastal": (
        "Uttara Kannada",
        "Udupi",
        "Dakshina Kannada",
    ),
    "malnad": (
        "Kodagu",
        "Chikkamagaluru",
        "Shivamogga",
        "Hassan",
    ),
    "north_interior": (
        "Belagavi",
        "Bagalkot",
        "Vijayapura",
        "Kalaburagi",
        "Bidar",
        "Yadgir",
        "Raichur",
        "Koppal",
        "Gadag",
        "Dharwad",
        "Haveri",
        "Ballari",
        "Vijayanagara",
    ),
    "south_maidan": (
        "Bengaluru Urban",
        "Bengaluru Rural",
        "Ramanagara",
        "Tumakuru",
        "Kolar",
        "Chikkaballapura",
        "Mysuru",
        "Mandya",
        "Chamarajanagar",
        "Davanagere",
        "Chitradurga",
    ),
}

DISTRICT_TO_ZONE: dict[str, str] = {}
for _zone, _districts in ZONE_DISTRICTS.items():
    for _dist in _districts:
        if _dist in DISTRICT_TO_ZONE:
            raise ValueError(f"Duplicate district {_dist!r} in ZONE_DISTRICTS")
        DISTRICT_TO_ZONE[_dist] = _zone

NIC_TO_CANONICAL_DISTRICT: dict[str, str] = {
    "nic:uttarakannada.nic.in": "Uttara Kannada",
    "nic:udupi.nic.in": "Udupi",
    "nic:dk.nic.in": "Dakshina Kannada",
    "nic:kodagu.nic.in": "Kodagu",
    "nic:chikkamagaluru.nic.in": "Chikkamagaluru",
    "nic:shimoga.nic.in": "Shivamogga",
    "nic:hassan.nic.in": "Hassan",
    "nic:belagavi.nic.in": "Belagavi",
    "nic:bagalkot.nic.in": "Bagalkot",
    "nic:vijayapura.nic.in": "Vijayapura",
    "nic:kalaburagi.nic.in": "Kalaburagi",
    "nic:bidar.nic.in": "Bidar",
    "nic:yadgir.nic.in": "Yadgir",
    "nic:raichur.nic.in": "Raichur",
    "nic:koppal.nic.in": "Koppal",
    "nic:gadag.nic.in": "Gadag",
    "nic:dharwad.nic.in": "Dharwad",
    "nic:haveri.nic.in": "Haveri",
    "nic:ballari.nic.in": "Ballari",
    "nic:vijayanagara.nic.in": "Vijayanagara",
    "nic:bengaluruurban.nic.in": "Bengaluru Urban",
    "nic:bangalorerural.nic.in": "Bengaluru Rural",
    "nic:ramanagara.nic.in": "Ramanagara",
    "nic:tumkur.nic.in": "Tumakuru",
    "nic:kolar.nic.in": "Kolar",
    "nic:chikkaballapur.nic.in": "Chikkaballapura",
    "nic:mysore.nic.in": "Mysuru",
    "nic:mandya.nic.in": "Mandya",
    "nic:chamrajnagar.nic.in": "Chamarajanagar",
    "nic:davanagere.nic.in": "Davanagere",
    "nic:chitradurga.nic.in": "Chitradurga",
}

# Former names, directory names, IMD/SACHET spelling variants, and main district HQ names.
_ALIASES_BY_CANONICAL: dict[str, tuple[str, ...]] = {
    "Uttara Kannada": ("Uttar Kannada", "Karwar", "North Canara", "North Kanara", "UK"),
    "Udupi": ("Udipi",),
    "Dakshina Kannada": ("Dakshin Kannada", "Mangaluru", "Mangalore", "South Canara", "South Kanara", "DK"),
    "Kodagu": ("Coorg", "Madikeri"),
    "Chikkamagaluru": ("Chikmagalur", "Chikkamagalur", "Chikmagaluru"),
    "Shivamogga": ("Shimoga",),
    "Hassan": ("Hasan",),
    "Belagavi": ("Belgaum",),
    "Bagalkot": ("Bagalkote",),
    "Vijayapura": ("Bijapur", "Bijaapur"),
    "Kalaburagi": ("Gulbarga", "Kalburgi"),
    "Bidar": (),
    "Yadgir": ("Yadagiri", "Yadgiri"),
    "Raichur": (),
    "Koppal": ("Koppala",),
    "Gadag": (),
    "Dharwad": ("Dharwar", "Hubballi", "Hubli"),
    "Haveri": (),
    "Ballari": ("Bellary",),
    "Vijayanagara": ("Vijayanagar", "Hospet", "Hosapete"),
    "Bengaluru Urban": ("Bengaluru", "Bangalore", "Bangalore Urban", "Banglore Urban"),
    "Bengaluru Rural": ("Bangalore Rural", "Banglore Rural"),
    "Ramanagara": ("Ramanagaram", "Ramnagar", "Bengaluru South", "Bangalore South"),
    "Tumakuru": ("Tumkur",),
    "Kolar": ("Kolara",),
    "Chikkaballapura": ("Chikballapur", "Chikkaballapur", "Chikballapura"),
    "Mysuru": ("Mysore",),
    "Mandya": ("Mandhya",),
    "Chamarajanagar": ("Chamrajnagar", "Chamarajnagar", "Chamrajanagar"),
    "Davanagere": ("Davangere",),
    "Chitradurga": ("Chitradurg",),
}


def _compact(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
    cleaned = re.sub(r"\s+district$", "", cleaned)
    return cleaned.replace(" ", "")


_NORMALIZED_LOOKUP: dict[str, str] = {}
for _canonical in DISTRICT_TO_ZONE:
    _NORMALIZED_LOOKUP[_compact(_canonical)] = _canonical
    for _alias in _ALIASES_BY_CANONICAL.get(_canonical, ()):
        _NORMALIZED_LOOKUP[_compact(_alias)] = _canonical


def resolve_district(name: str | None) -> tuple[str, str] | None:
    """Resolve a district name, NIC ID, former name, or small typo to (canonical_district, zone)."""
    if not isinstance(name, str):
        return None
    raw = name.strip()
    if not raw:
        return None
    nic = NIC_TO_CANONICAL_DISTRICT.get(raw.casefold())
    if nic is not None:
        return nic, DISTRICT_TO_ZONE[nic]
    key = _compact(raw)
    if not key:
        return None
    exact = _NORMALIZED_LOOKUP.get(key)
    if exact is not None:
        return exact, DISTRICT_TO_ZONE[exact]
    # Fuzzy match only for inputs >= 3 chars and unambiguous winner within a single zone.
    if len(key) < 3:
        return None
    scored = sorted(
        ((SequenceMatcher(None, key, candidate).ratio(), candidate) for candidate in _NORMALIZED_LOOKUP if len(candidate) >= 3),
        reverse=True,
    )
    if not scored:
        return None
    best_ratio, best_key = scored[0]
    if best_ratio < 0.78:
        return None
    best_canonical = _NORMALIZED_LOOKUP[best_key]
    best_zone = DISTRICT_TO_ZONE[best_canonical]
    for ratio, candidate in scored[1:]:
        if best_ratio - ratio > 0.06:
            break
        if DISTRICT_TO_ZONE[_NORMALIZED_LOOKUP[candidate]] != best_zone:
            return None
    return best_canonical, best_zone


def zone_for_district(name: str | None) -> str | None:
    """Return the rainfall zone ID for a Karnataka district name, alias, or NIC ID."""
    resolved = resolve_district(name)
    return resolved[1] if resolved is not None else None


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def _point_in_geom(lon: float, lat: float, geom: dict) -> bool:
    polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return any(
        _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, hole) for hole in poly[1:])
        for poly in polygons
    )


def _min_vertex_distance_deg(lat: float, lon: float, geom: dict) -> float:
    cos_lat = max(1e-6, math.cos(math.radians(lat)))
    polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    best = float("inf")
    for poly in polygons:
        for x, y in poly[0]:
            d = math.hypot(y - lat, (x - lon) * cos_lat)
            if d < best:
                best = d
    return best


@lru_cache(maxsize=1)
def _load_adm2_features() -> tuple[dict, ...]:
    data = json.loads(ADM2_PATH.read_text(encoding="utf-8"))
    return tuple(data["features"])


def _feature_to_canonical(feat: dict, lon: float) -> str:
    props = feat["properties"]
    did = props["district_id"]
    if did == "nic:ballari.nic.in" and "nic:vijayanagara.nic.in" in (props.get("district_ids") or []):
        return "Vijayanagara" if lon < 76.62 else "Ballari"
    return NIC_TO_CANONICAL_DISTRICT[did]


def cell_district_and_zone(lat: float, lon: float) -> tuple[str, str] | None:
    """Map a lat/lon point (or grid cell centroid) to (canonical_district, zone)."""
    if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and math.isfinite(lat) and math.isfinite(lon)):
        return None
    if not in_karnataka_bbox(lat, lon):
        return None
    features = _load_adm2_features()
    for feat in features:
        min_x, min_y, max_x, max_y = feat["properties"]["bbox"]
        if min_x <= lon <= max_x and min_y <= lat <= max_y:
            if _point_in_geom(lon, lat, feat["geometry"]):
                district = _feature_to_canonical(feat, lon)
                return district, DISTRICT_TO_ZONE[district]
    # Border/simplification gap fallback within 0.25 deg of nearest Karnataka ADM2 polygon vertex.
    best_feat = None
    best_dist = float("inf")
    for feat in features:
        dist = _min_vertex_distance_deg(lat, lon, feat["geometry"])
        if dist < best_dist:
            best_dist = dist
            best_feat = feat
    if best_feat is None or best_dist > 0.25:
        return None
    district = _feature_to_canonical(best_feat, lon)
    return district, DISTRICT_TO_ZONE[district]


def zone_for_cell(lat: float, lon: float) -> str | None:
    """Return the rainfall zone ID for a grid cell centroid inside Karnataka."""
    resolved = cell_district_and_zone(lat, lon)
    return resolved[1] if resolved is not None else None
