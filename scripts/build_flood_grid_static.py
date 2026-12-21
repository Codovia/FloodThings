"""Build static attributes for the 256-cell 0.25° Karnataka flood screening grid.

Outputs:
  data/reference/karnataka_flood_grid_static_v1/cells.json
  data/reference/karnataka_flood_grid_static_v1/manifest.json

Caches raw API responses in data/tmp/flood_grid_static_v1/.
Run: backend/.venv/bin/python -B scripts/build_flood_grid_static.py
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.historical import HistoricalStore, HistoricalUnavailable  # noqa: E402
from app.regional_thresholds import terrain_metrics  # noqa: E402
from app.risk import annual_maxima, gumbel_levels, load_boundary, statewide_grid  # noqa: E402
from app.zones import ZONE_ORDER, cell_district_and_zone  # noqa: E402

CACHE_DIR = ROOT / "data" / "tmp" / "flood_grid_static_v1"
OUT_DIR = ROOT / "data" / "reference" / "karnataka_flood_grid_static_v1"

ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"
OVERPASS_MIRRORS = (
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
HEADERS = {"User-Agent": "FloodPulse-Karnataka/1.0 (student flood-risk prototype)"}
BBOX = "11.31,74.05,18.45,78.59"
GLOFAS_HISTORY_YEARS = (2005, 2024)
MIN_GLOFAS_RL2_M3S = 20.0
OSM_RIVER_THRESHOLD_KM = 5.0
GLOFAS_SEARCH_KM = 5.6


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def point_to_segment_km(lat: float, lon: float, lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float, float]:
    """Approximate minimum distance in km from (lat, lon) to segment (lat1,lon1)-(lat2,lon2)."""
    cos_lat = max(1e-6, math.cos(math.radians(lat)))
    kx = 111.32 * cos_lat
    ky = 110.574
    ax, ay = (lon1 - lon) * kx, (lat1 - lat) * ky
    bx, by = (lon2 - lon) * kx, (lat2 - lat) * ky
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= 1e-12:
        t = 0.0
    else:
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / denom))
    px, py = ax + t * dx, ay + t * dy
    dist = math.hypot(px, py)
    return dist, lat1 + t * (lat2 - lat1), lon1 + t * (lon2 - lon1)


def fetch_elevation_stencils(client: httpx.Client, cells: list[dict]) -> dict[tuple[float, float], float]:
    cache_path = CACHE_DIR / "elevations.json"
    stencils = [
        [
            (round(round(c["latitude"], 2) + dlat, 2), round(round(c["longitude"], 2) + dlon, 2))
            for dlat in (0.01, 0.0, -0.01)
            for dlon in (-0.01, 0.0, 0.01)
        ]
        for c in cells
    ]
    unique = sorted({coord for s in stencils for coord in s})
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        values = {(round(k[0], 2), round(k[1], 2)): float(k[2]) for k in cached}
        if all(u in values for u in unique):
            print(f"[elevation] loaded {len(values)} cached points")
            return values
    else:
        values = {}

    missing = [u for u in unique if u not in values]
    print(f"[elevation] fetching {len(missing)} points in batches of 100...")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(missing), 100):
        chunk = missing[i : i + 100]
        last_err = None
        for attempt in range(5):
            try:
                resp = client.get(
                    ELEVATION_URL,
                    params={
                        "latitude": ",".join(f"{lat:.2f}" for lat, _ in chunk),
                        "longitude": ",".join(f"{lon:.2f}" for _, lon in chunk),
                    },
                    headers=HEADERS,
                    timeout=30.0,
                )
                if resp.status_code == 429:
                    retry_after = 0.0
                    try:
                        retry_after = float(resp.headers.get("Retry-After", 0) or 0)
                    except ValueError:
                        retry_after = 0.0
                    wait_s = max(retry_after, 20.0 * (attempt + 1))
                    print(f"[elevation] 429 at batch {i}, sleeping {wait_s:.0f}s...", flush=True)
                    time.sleep(wait_s)
                    last_err = "HTTP 429"
                    continue
                resp.raise_for_status()
                elevs = resp.json()["elevation"]
                if len(elevs) != len(chunk):
                    raise ValueError(f"Elevation count mismatch: {len(elevs)} != {len(chunk)}")
                for coord, val in zip(chunk, elevs):
                    values[coord] = float(val)
                cache_path.write_text(json.dumps([[lat, lon, val] for (lat, lon), val in sorted(values.items())]), encoding="utf-8")
                break
            except Exception as exc:
                last_err = exc
                time.sleep(5.0 * (attempt + 1))
        else:
            raise RuntimeError(f"Failed elevation batch {i}: {last_err}")
        if (i // 100 + 1) % 5 == 0 or i + 100 >= len(missing):
            print(f"[elevation] progress {min(i + 100, len(missing))}/{len(missing)}", flush=True)
        if i + 100 < len(missing):
            time.sleep(3.0)

    print(f"[elevation] cached {len(values)} points")
    return values


def fetch_osm_rivers(client: httpx.Client) -> list[dict]:
    cache_path = CACHE_DIR / "osm_rivers.json"
    if cache_path.is_file():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        print(f"[osm_rivers] loaded {len(data)} cached river ways")
        return data

    query = f'[out:json][timeout:120];way["waterway"="river"]({BBOX});out geom;'
    last_err = None
    for attempt in range(2):
        for url in OVERPASS_MIRRORS:
            try:
                print(f"[osm_rivers] querying {url} ...")
                resp = client.post(url, data={"data": query}, headers=HEADERS, timeout=140.0)
                ctype = resp.headers.get("content-type", "")
                if resp.status_code == 200 and "json" in ctype:
                    body = resp.json()
                    elements = body.get("elements")
                    if isinstance(elements, list) and elements:
                        slim = []
                        for el in elements:
                            geom = el.get("geometry") or []
                            if len(geom) < 2:
                                continue
                            tags = el.get("tags") or {}
                            slim.append({
                                "id": el.get("id"),
                                "name": tags.get("name:en") or tags.get("name"),
                                "coords": [[round(pt["lat"], 4), round(pt["lon"], 4)] for pt in geom],
                            })
                        CACHE_DIR.mkdir(parents=True, exist_ok=True)
                        cache_path.write_text(json.dumps(slim), encoding="utf-8")
                        print(f"[osm_rivers] cached {len(slim)} river ways from {url}")
                        return slim
                last_err = f"{url} -> HTTP {resp.status_code} ({ctype})"
            except Exception as exc:
                last_err = f"{url} -> {exc}"
        time.sleep(3.0 * (attempt + 1))
    raise RuntimeError(f"All Overpass mirrors failed for waterway=river: {last_err}")


def compute_nearest_rivers(cells: list[dict], river_ways: list[dict]) -> list[dict]:
    # Build per-way bounding boxes for fast spatial pruning.
    indexed = []
    for way in river_ways:
        coords = way["coords"]
        lats = [p[0] for p in coords]
        lons = [p[1] for p in coords]
        indexed.append((min(lats), max(lats), min(lons), max(lons), way["name"], coords))

    results = []
    for c in cells:
        lat, lon = c["latitude"], c["longitude"]
        best_km = float("inf")
        best_name = None
        best_pt = (lat, lon)
        # Pruning margin ~0.25 deg (~27 km); widen if nothing found nearby.
        for margin in (0.12, 0.35, 2.0):
            for min_lat, max_lat, min_lon, max_lon, name, coords in indexed:
                if max_lat < lat - margin or min_lat > lat + margin or max_lon < lon - margin or min_lon > lon + margin:
                    continue
                for (la1, lo1), (la2, lo2) in zip(coords, coords[1:]):
                    d, plat, plon = point_to_segment_km(lat, lon, la1, lo1, la2, lo2)
                    if d < best_km:
                        best_km = d
                        best_name = name
                        best_pt = (plat, plon)
            if best_km < float("inf"):
                break
        results.append({
            "nearest_osm_river_km": round(best_km, 2),
            "nearest_osm_river_name": best_name,
            "nearest_pt": best_pt,
            "osm_river_within_5km": best_km <= OSM_RIVER_THRESHOLD_KM,
        })
    return results


def fetch_glofas_levels(client: httpx.Client, candidates: list[tuple[str, float, float]]) -> dict[str, dict]:
    """Fetch 2005–2024 daily GloFAS discharge for candidate 0.05° coordinates."""
    cache_path = CACHE_DIR / "glofas_history.json"
    if cache_path.is_file():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        cached = {}

    unique_coords = sorted({(round(lat, 3), round(lon, 3)) for _, lat, lon in candidates})
    missing = [u for u in unique_coords if f"{u[0]:.3f}_{u[1]:.3f}" not in cached]
    print(f"[glofas] {len(unique_coords)} unique candidate river cells ({len(missing)} to fetch)...")

    for i in range(0, len(missing), 8):
        chunk = missing[i : i + 8]
        last_err = None
        for attempt in range(6):
            try:
                resp = client.get(
                    FLOOD_URL,
                    params={
                        "latitude": ",".join(f"{lat:.3f}" for lat, _ in chunk),
                        "longitude": ",".join(f"{lon:.3f}" for _, lon in chunk),
                        "daily": "river_discharge",
                        "start_date": f"{GLOFAS_HISTORY_YEARS[0]}-01-01",
                        "end_date": f"{GLOFAS_HISTORY_YEARS[1]}-12-31",
                        "timezone": "GMT",
                    },
                    headers=HEADERS,
                    timeout=45.0,
                )
                if resp.status_code == 429:
                    retry_after = 0.0
                    try:
                        retry_after = float(resp.headers.get("Retry-After", 0) or 0)
                    except ValueError:
                        retry_after = 0.0
                    wait_s = max(retry_after, 25.0 * (attempt + 1))
                    print(f"[glofas] 429 at batch {i}, sleeping {wait_s:.0f}s...", flush=True)
                    last_err = "HTTP 429"
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()
                payload = resp.json()
                rows = payload if isinstance(payload, list) else [payload]
                if len(rows) != len(chunk):
                    raise ValueError(f"GloFAS count mismatch: {len(rows)} != {len(chunk)}")
                for coord, row in zip(chunk, rows):
                    key = f"{coord[0]:.3f}_{coord[1]:.3f}"
                    try:
                        maxima = annual_maxima(row)
                        if len(maxima) < 15:
                            cached[key] = {"status": "insufficient_years", "years": len(maxima)}
                        else:
                            rl2, rl5 = gumbel_levels(list(maxima.values()))
                            cached[key] = {
                                "status": "ok",
                                "grid_lat": round(float(row["latitude"]), 4),
                                "grid_lon": round(float(row["longitude"]), 4),
                                "years": len(maxima),
                                "rl2_m3s": round(float(rl2), 2),
                                "rl5_m3s": round(float(rl5), 2),
                                "mean_annual_max_m3s": round(float(statistics.mean(maxima.values())), 2),
                            }
                    except Exception as inner_exc:
                        cached[key] = {"status": "invalid", "error": str(inner_exc)}
                break
            except Exception as exc:
                last_err = exc
                time.sleep(3.0 * (attempt + 1))
        else:
            raise RuntimeError(f"Failed GloFAS batch {i}: {last_err}")
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cached), encoding="utf-8")
        if i + 8 < len(missing):
            time.sleep(1.0)
        if (i // 8 + 1) % 5 == 0 or i + 8 >= len(missing):
            print(f"[glofas] progress {min(i + 8, len(missing))}/{len(missing)}", flush=True)

    return cached


def gfd_cell_centroids() -> list[tuple[float, float]]:
    try:
        _, geometries = HistoricalStore().load()
    except HistoricalUnavailable:
        return []
    centres = []
    for collection in geometries.values():
        for feature in collection["features"]:
            geom = feature["geometry"]
            polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
            for polygon in polygons:
                ring = polygon[0]
                if len(ring) > 1:
                    lat = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
                    lon = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
                    centres.append((lat, lon))
    return centres


def main() -> int:
    cells = statewide_grid(load_boundary())
    print(f"Building static flood grid attributes for {len(cells)} cells...")

    with httpx.Client(follow_redirects=False) as client:
        elev_map = fetch_elevation_stencils(client, cells)
        river_ways = fetch_osm_rivers(client)
        river_info = compute_nearest_rivers(cells, river_ways)

        # Pick nearest 0.05° GloFAS coordinate (within ~5.6 km of cell centroid) to the nearest OSM river segment.
        glofas_candidates: list[tuple[str, float, float]] = []
        cell_to_glofas_coord: dict[str, tuple[float, float]] = {}
        for c, rinfo in zip(cells, river_info):
            if rinfo["nearest_osm_river_km"] > GLOFAS_SEARCH_KM:
                continue
            lat, lon = c["latitude"], c["longitude"]
            rlat, rlon = rinfo["nearest_pt"]
            options = [
                (round(lat, 3), round(lon, 3)),
                (round(lat + 0.05, 3), round(lon, 3)),
                (round(lat - 0.05, 3), round(lon, 3)),
                (round(lat, 3), round(lon + 0.05, 3)),
                (round(lat, 3), round(lon - 0.05, 3)),
            ]
            best_opt = min(options, key=lambda o: haversine_km(rlat, rlon, o[0], o[1]))
            cell_to_glofas_coord[c["id"]] = best_opt
            glofas_candidates.append((c["id"], best_opt[0], best_opt[1]))

        glofas_map = fetch_glofas_levels(client, glofas_candidates)

    gfd_centres = gfd_cell_centroids()
    out_cells = []
    for c, rinfo in zip(cells, river_info):
        lat, lon = c["latitude"], c["longitude"]
        resolved = cell_district_and_zone(lat, lon)
        if resolved is None:
            raise RuntimeError(f"Cell {c['id']} ({lat}, {lon}) could not be assigned to a district/zone")
        district, zone = resolved

        stencil = [
            elev_map.get((round(round(lat, 2) + dlat, 2), round(round(lon, 2) + dlon, 2)))
            for dlat in (0.01, 0.0, -0.01)
            for dlon in (-0.01, 0.0, 0.01)
        ]
        tm = terrain_metrics(stencil, lat)

        gfd_hit = any(abs(glat - lat) <= 0.125 and abs(glon - lon) <= 0.125 for glat, glon in gfd_centres)

        glofas_entry = None
        coord = cell_to_glofas_coord.get(c["id"])
        if coord is not None:
            rec = glofas_map.get(f"{coord[0]:.3f}_{coord[1]:.3f}")
            if rec and rec.get("status") == "ok" and rec["rl2_m3s"] >= MIN_GLOFAS_RL2_M3S:
                glofas_entry = {
                    "query_lat": coord[0],
                    "query_lon": coord[1],
                    "grid_lat": rec["grid_lat"],
                    "grid_lon": rec["grid_lon"],
                    "rl2_m3s": rec["rl2_m3s"],
                    "rl5_m3s": rec["rl5_m3s"],
                    "years": rec["years"],
                }

        out_cells.append({
            "cell_id": c["id"],
            "lat": lat,
            "lon": lon,
            "district": district,
            "zone": zone,
            "elevation_m": None if tm is None else tm["elevation_m"],
            "slope_deg": None if tm is None else tm["slope_deg"],
            "tpi_m": None if tm is None else tm["tpi_m"],
            "nearest_osm_river_km": rinfo["nearest_osm_river_km"],
            "nearest_osm_river_name": rinfo["nearest_osm_river_name"],
            "osm_river_within_5km": rinfo["osm_river_within_5km"],
            "has_glofas_cell": glofas_entry is not None,
            "glofas_cell": glofas_entry,
            "gfd_flood_in_cell": gfd_hit,
        })

    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc = {
        "version": "karnataka_flood_grid_static_v1",
        "built_at": built_at,
        "cell_size_degrees": 0.25,
        "cell_count": len(out_cells),
        "glofas_history_years": list(GLOFAS_HISTORY_YEARS),
        "glofas_min_rl2_m3s": MIN_GLOFAS_RL2_M3S,
        "osm_river_threshold_km": OSM_RIVER_THRESHOLD_KM,
        "sources": {
            "terrain": {"name": "Open-Meteo Elevation API (Copernicus GLO-90)", "license": "Copernicus DEM licence; attribution required"},
            "rivers": {"name": "OpenStreetMap waterway=river (Overpass API)", "license": "ODbL 1.0"},
            "glofas": {"name": "Open-Meteo Flood API (Copernicus GloFAS v4)", "license": "CC BY 4.0"},
            "gfd": {"name": "Global Flood Database V1 (Udupi 2005, 2009)", "license": "CC BY-NC 4.0"},
        },
        "cells": out_cells,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cells_path = OUT_DIR / "cells.json"
    raw = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    cells_path.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()

    by_zone = dict(sorted(Counter(r["zone"] for r in out_cells).items()))
    manifest = {
        "version": "karnataka_flood_grid_static_v1",
        "built_at": built_at,
        "cell_count": len(out_cells),
        "by_zone": {z: by_zone.get(z, 0) for z in ZONE_ORDER},
        "terrain_valid_count": sum(r["slope_deg"] is not None and r["tpi_m"] is not None for r in out_cells),
        "osm_river_within_5km_count": sum(r["osm_river_within_5km"] for r in out_cells),
        "has_glofas_cell_count": sum(r["has_glofas_cell"] for r in out_cells),
        "gfd_flood_in_cell_count": sum(r["gfd_flood_in_cell"] for r in out_cells),
        "sources": doc["sources"],
        "files": {
            "cells.json": {"bytes": len(raw), "sha256": sha},
        },
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {cells_path} ({len(raw)} bytes, sha256={sha[:12]}...)")
    print(
        f"Summary: zones={manifest['by_zone']}, terrain={manifest['terrain_valid_count']}/256, "
        f"osm<=5km={manifest['osm_river_within_5km_count']}/256, "
        f"glofas_rl2>=20={manifest['has_glofas_cell_count']}/256, "
        f"gfd={manifest['gfd_flood_in_cell_count']}/256"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
