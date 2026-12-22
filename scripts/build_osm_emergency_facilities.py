"""Fetch OSM emergency fallback facilities across Karnataka into a versioned reference dataset.

Outputs:
  data/reference/karnataka_osm_emergency_facilities_v1/facilities.json
  data/reference/karnataka_osm_emergency_facilities_v1/manifest.json

All records are OSM-derived and UNVERIFIED — never presented as verified flood shelters.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
ADM2_PATH = ROOT / "data" / "reference" / "karnataka_districts_adm2_v1" / "districts.geojson"
OUT_DIR = ROOT / "data" / "reference" / "karnataka_osm_emergency_facilities_v1"

OVERPASS_MIRRORS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]
HEADERS = {"User-Agent": "FloodPulse-Karnataka/1.0 (student flood-risk prototype)"}
BBOX = "11.31,74.05,18.45,78.59"

DISTRICT_NAMES = {
    "nic:bagalkot.nic.in": "Bagalkote",
    "nic:ballari.nic.in": "Ballari",
    "nic:belagavi.nic.in": "Belagavi",
    "nic:bangalorerural.nic.in": "Bengaluru Rural",
    "nic:bengaluruurban.nic.in": "Bengaluru Urban",
    "nic:bidar.nic.in": "Bidar",
    "nic:chamrajnagar.nic.in": "Chamarajanagar",
    "nic:chikkaballapur.nic.in": "Chikkaballapura",
    "nic:chikkamagaluru.nic.in": "Chikkamagaluru",
    "nic:chitradurga.nic.in": "Chitradurga",
    "nic:dk.nic.in": "Dakshina Kannada",
    "nic:davanagere.nic.in": "Davanagere",
    "nic:dharwad.nic.in": "Dharwad",
    "nic:gadag.nic.in": "Gadag",
    "nic:hassan.nic.in": "Hassan",
    "nic:haveri.nic.in": "Haveri",
    "nic:kalaburagi.nic.in": "Kalaburagi",
    "nic:kodagu.nic.in": "Kodagu",
    "nic:kolar.nic.in": "Kolar",
    "nic:koppal.nic.in": "Koppal",
    "nic:mandya.nic.in": "Mandya",
    "nic:mysore.nic.in": "Mysuru",
    "nic:raichur.nic.in": "Raichur",
    "nic:ramanagara.nic.in": "Ramanagara",
    "nic:shimoga.nic.in": "Shivamogga",
    "nic:tumkur.nic.in": "Tumakuru",
    "nic:udupi.nic.in": "Udupi",
    "nic:uttarakannada.nic.in": "Uttara Kannada",
    "nic:vijayanagara.nic.in": "Vijayanagara",
    "nic:vijayapura.nic.in": "Vijayapura",
    "nic:yadgir.nic.in": "Yadgir",
}

QUERIES = {
    "police": f'[out:json][timeout:60];nwr["amenity"="police"]({BBOX});out center tags;',
    "fire_station": f'[out:json][timeout:60];nwr["amenity"="fire_station"]({BBOX});out center tags;',
    "health_centre": (
        f'[out:json][timeout:90];'
        f'(nwr["amenity"="clinic"]({BBOX});nwr["healthcare"="centre"]({BBOX});'
        f'nwr["amenity"="hospital"]["operator:type"~"^(government|public)$",i]({BBOX}););'
        f'out center tags;'
    ),
    "district_control_room": (
        f'[out:json][timeout:90];'
        f'(nwr["emergency"="disaster_response"]({BBOX});'
        f'nwr["office"="government"]({BBOX}););'
        f'out center tags;'
    ),
}

CATEGORY_LABELS = {
    "police": "Police station",
    "fire_station": "Fire station",
    "health_centre": "PHC / CHC / government health centre",
    "district_control_room": "District control room / DC office",
}

VIJAYANAGARA_HINT = re.compile(
    r"vijayanagar|hosapete|hospet|kudligi|hagaribommanahalli|harapanahalli|hadagali|hoovina|kottur",
    re.I,
)
BALLARI_HINT = re.compile(r"ballari|bellary|siruguppa|sandur|kurugodu|kampli", re.I)


def point_in_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def point_in_geom(lon: float, lat: float, geom: dict) -> bool:
    gtype = geom.get("type")
    coords = geom.get("coordinates", [])
    if gtype == "Polygon":
        if not coords or not point_in_ring(lon, lat, coords[0]):
            return False
        return not any(point_in_ring(lon, lat, hole) for hole in coords[1:])
    if gtype == "MultiPolygon":
        for poly in coords:
            if poly and point_in_ring(lon, lat, poly[0]) and not any(point_in_ring(lon, lat, hole) for hole in poly[1:]):
                return True
    return False


def assign_district(lon: float, lat: float, tags: dict, features: list[dict]) -> tuple[str | None, str]:
    for feat in features:
        props = feat["properties"]
        min_x, min_y, max_x, max_y = props["bbox"]
        if not (min_x <= lon <= max_x and min_y <= lat <= max_y):
            continue
        if not point_in_geom(lon, lat, feat["geometry"]):
            continue
        dids = props.get("district_ids") or [props["district_id"]]
        if len(dids) == 1:
            return dids[0], "adm2_polygon"
        text = " ".join(str(tags.get(k, "")) for k in ("name", "addr:district", "addr:city", "is_in"))
        if VIJAYANAGARA_HINT.search(text):
            return "nic:vijayanagara.nic.in", "bellary_split_tag"
        if BALLARI_HINT.search(text):
            return "nic:ballari.nic.in", "bellary_split_tag"
        return ("nic:vijayanagara.nic.in" if lon < 76.62 else "nic:ballari.nic.in"), "bellary_split_lon_76_62"
    return None, "outside"


def fetch_overpass(client: httpx.Client, category: str, query: str) -> tuple[str, dict]:
    last_err = None
    for attempt in range(2):
        for url in OVERPASS_MIRRORS:
            try:
                resp = client.post(url, data={"data": query}, headers=HEADERS, timeout=100.0)
                ctype = resp.headers.get("content-type", "")
                if resp.status_code == 200 and "json" in ctype:
                    body = resp.json()
                    if isinstance(body, dict) and "elements" in body:
                        return url, body
                last_err = f"{url} -> HTTP {resp.status_code} ({ctype})"
            except Exception as exc:
                last_err = f"{url} -> {exc}"
        time.sleep(3.0 * (attempt + 1))
    raise RuntimeError(f"All Overpass mirrors failed for {category}: {last_err}")


def format_address(tags: dict) -> str | None:
    parts = [tags.get(k) for k in ("addr:street", "addr:suburb", "addr:city", "addr:postcode") if tags.get(k)]
    return ", ".join(parts) if parts else None


def main() -> int:
    adm2 = json.loads(ADM2_PATH.read_text())
    features = adm2["features"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    retrieved_at = datetime.now(timezone.utc).isoformat()
    seen: set[tuple[str, int]] = set()
    records: list[dict] = []
    endpoints_used: dict[str, str] = {}
    osm_base_timestamps: dict[str, str | None] = {}
    raw_counts: dict[str, int] = {}

    with httpx.Client(follow_redirects=False) as client:
        for idx, (category, query) in enumerate(QUERIES.items()):
            if idx > 0:
                time.sleep(2.0)
            url, body = fetch_overpass(client, category, query)
            endpoints_used[category] = url
            osm_base_timestamps[category] = (body.get("osm3s") or {}).get("timestamp_osm_base")
            elements = body.get("elements", [])
            raw_counts[category] = len(elements)
            print(f"[{category}] {len(elements)} raw elements from {url}")

            for el in elements:
                el_type = el.get("type")
                el_id = el.get("id")
                if not el_type or el_id is None:
                    continue
                key = (category, f"{el_type}/{el_id}")
                if key in seen:
                    continue
                seen.add(key)

                lat = el.get("lat")
                lon = el.get("lon")
                if lat is None or lon is None:
                    center = el.get("center") or {}
                    lat, lon = center.get("lat"), center.get("lon")
                if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
                    continue

                tags = el.get("tags") or {}
                if category == "health_centre":
                    name_val = str(tags.get("name:en") or tags.get("name") or "")
                    op_type = str(tags.get("operator:type") or "").lower()
                    is_public_health = (
                        op_type in {"government", "public"}
                        or re.search(
                            r"\b(phc|chc|primary health|community health|taluk hospital|district hospital|general hospital|government hospital|govt hospital|urban health|health centre|health center|sub centre|sub center|ayushman|taluka hospital)\b",
                            name_val,
                            re.I,
                        )
                    )
                    if not is_public_health:
                        continue
                # Drop clearly unrelated control rooms (e.g., electricity/railway/private security)
                if category == "district_control_room":
                    name_val = str(tags.get("name:en") or tags.get("name") or "")
                    if re.search(r"(railway|metro|kptcl|bescom|hescom|gescom|mescom|cesc|traffic|parking|atm|bank|apartment|villa|security|bus|toll|cinema|mall|school|college|temple|church|mosque|hostel|pg\b|residence|bungalow|quarters)", name_val, re.I):
                        continue
                    if not (
                        tags.get("emergency") == "disaster_response"
                        or re.search(r"(deputy commissioner|collectorate|dc office|emergency operation|disaster management|district disaster|district office|district administration|control room)", name_val, re.I)
                    ):
                        continue

                district_id, method = assign_district(float(lon), float(lat), tags, features)
                if not district_id:
                    continue

                name = (tags.get("name:en") or tags.get("name") or "").strip()
                if not name:
                    name = f"Unnamed {CATEGORY_LABELS[category].lower()} (OSM)"
                phone = (tags.get("contact:phone") or tags.get("phone") or "").strip() or None

                records.append({
                    "id": f"osm:{el_type}/{el_id}",
                    "category": category,
                    "category_label": CATEGORY_LABELS[category],
                    "name": name,
                    "district_id": district_id,
                    "district_name": DISTRICT_NAMES[district_id],
                    "latitude": round(float(lat), 5),
                    "longitude": round(float(lon), 5),
                    "address": format_address(tags),
                    "phone": phone,
                    "source": "OpenStreetMap (ODbL 1.0)",
                    "unverified": True,
                    "verified_shelter": False,
                    "district_assignment": method,
                })

    # Prefer named facilities first when sorting
    records.sort(key=lambda r: (r["district_id"], r["category"], r["name"].startswith("Unnamed "), r["name"].lower(), r["id"]))

    payload = {
        "dataset_id": "karnataka_osm_emergency_facilities_v1",
        "retrieved_at": retrieved_at,
        "source": "OpenStreetMap contributors via Overpass API",
        "licence": "ODbL 1.0",
        "unverified": True,
        "notice": "OSM-derived emergency facilities for fallback reference only. Not verified flood shelters; confirm access and status with local authorities or 112 / 080-1070 / 1077.",
        "facilities": records,
    }
    fac_path = OUT_DIR / "facilities.json"
    fac_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    fac_path.write_bytes(fac_bytes)
    fac_sha = hashlib.sha256(fac_bytes).hexdigest()

    by_category = dict(sorted(Counter(r["category"] for r in records).items()))
    by_district = dict(sorted(Counter(r["district_id"] for r in records).items()))
    missing_districts = sorted(set(DISTRICT_NAMES) - set(by_district))

    manifest = {
        "dataset_id": "karnataka_osm_emergency_facilities_v1",
        "retrieved_at": retrieved_at,
        "source": "OpenStreetMap contributors via Overpass API",
        "licence": "ODbL 1.0",
        "attribution": "© OpenStreetMap contributors (ODbL 1.0)",
        "unverified": True,
        "endpoints_used": endpoints_used,
        "osm_base_timestamps": osm_base_timestamps,
        "queries": QUERIES,
        "raw_element_counts": raw_counts,
        "kept_total": len(records),
        "by_category": by_category,
        "district_count": len(by_district),
        "missing_districts": missing_districts,
        "by_district": by_district,
        "district_boundary_source": "data/reference/karnataka_districts_adm2_v1/districts.geojson",
        "limitations": [
            "OpenStreetMap completeness varies heavily by district; absence of a facility does not mean none exists.",
            "All entries are unverified civic facilities, NOT designated or open flood shelters.",
            "Pre-2020 ADM2 Ballary polygon is split between Ballari and Vijayanagara by name/addr tags or longitude 76.62 E.",
        ],
        "files": [
            {
                "path": "facilities.json",
                "bytes": len(fac_bytes),
                "sha256": fac_sha,
            }
        ],
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(records)} facilities ({len(fac_bytes)} bytes) across {len(by_district)}/31 districts.")
    print("By category:", by_category)
    if missing_districts:
        print("Missing districts:", missing_districts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
