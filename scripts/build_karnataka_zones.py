"""Build data/reference/karnataka_zones_v1/{zones.json,manifest.json} from IMD 0.25° daily rain (1995–2024).

Reads local IMD Pune 0.25° binary grids (data/tmp/imd_rain_025/rf25_{year}.grd) with zero network calls,
falling back to data/raw/imd_rainfall_25/RF25_ind{year}_rfp25.nc if needed.

Run: backend/.venv/bin/python -B scripts/build_karnataka_zones.py
"""
from __future__ import annotations

import calendar
import hashlib
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.zones import (  # noqa: E402
    ZONE_DISTRICTS,
    ZONE_LABELS,
    ZONE_NOMINAL_ANNUAL_MM,
    ZONE_ORDER,
    _feature_to_canonical,
    _load_adm2_features,
    _point_in_geom,
    DISTRICT_TO_ZONE,
)

GRD_DIR = ROOT / "data" / "tmp" / "imd_rain_025"
NC_DIR = ROOT / "data" / "raw" / "imd_rainfall_25"
OUT_DIR = ROOT / "data" / "reference" / "karnataka_zones_v1"

YEARS = range(1995, 2025)
NLAT, NLON = 129, 135
LAT0, LON0, STEP = 6.5, 66.5, 0.25
MIN_DAY_COVERAGE = 0.95
MIN_VALID_YEARS = 25
WET_THRESHOLD_MM = 1.0


def load_year_grid(year: int) -> tuple[np.ndarray, int]:
    ndays = 366 if calendar.isleap(year) else 365
    grd_path = GRD_DIR / f"rf25_{year}.grd"
    exp_bytes = ndays * NLAT * NLON * 4
    if grd_path.is_file() and grd_path.stat().st_size == exp_bytes:
        return np.fromfile(grd_path, dtype="<f4").reshape(ndays, NLAT, NLON), ndays
    nc_path = NC_DIR / f"RF25_ind{year}_rfp25.nc"
    if nc_path.is_file():
        import netCDF4  # type: ignore

        with netCDF4.Dataset(nc_path, "r") as ds:
            arr = np.asarray(ds.variables["RAINFALL"][:], dtype=np.float32)
            return arr.reshape(ndays, NLAT, NLON), ndays
    raise FileNotFoundError(f"Missing IMD 0.25° rainfall file for {year} ({grd_path} or {nc_path})")


def assign_imd_nodes_to_zones() -> dict[tuple[int, int], str]:
    features = _load_adm2_features()
    node_zone: dict[tuple[int, int], str] = {}
    for i in range(NLAT):
        lat = round(LAT0 + STEP * i, 2)
        if not (11.25 <= lat <= 18.75):
            continue
        for j in range(NLON):
            lon = round(LON0 + STEP * j, 2)
            if not (74.0 <= lon <= 78.75):
                continue
            for feat in features:
                min_x, min_y, max_x, max_y = feat["properties"]["bbox"]
                if min_x <= lon <= max_x and min_y <= lat <= max_y:
                    if _point_in_geom(lon, lat, feat["geometry"]):
                        node_zone[(i, j)] = DISTRICT_TO_ZONE[_feature_to_canonical(feat, lon)]
                        break
    return node_zone


def main() -> int:
    node_zone = assign_imd_nodes_to_zones()
    node_valid_years: dict[tuple[int, int], int] = {k: 0 for k in node_zone}
    daily_by_zone: dict[str, list[np.ndarray]] = {z: [] for z in ZONE_ORDER}
    r3_by_zone: dict[str, list[np.ndarray]] = {z: [] for z in ZONE_ORDER}
    r5_by_zone: dict[str, list[np.ndarray]] = {z: [] for z in ZONE_ORDER}
    annual_by_zone: dict[str, list[float]] = {z: [] for z in ZONE_ORDER}
    jjas_by_zone: dict[str, list[float]] = {z: [] for z in ZONE_ORDER}

    # First pass collects per-node valid yearly records so we only keep nodes with >= 25 valid years.
    per_node_records: dict[tuple[int, int], list[tuple[np.ndarray, float, float]]] = {k: [] for k in node_zone}

    for year in YEARS:
        arr, ndays = load_year_grid(year)
        d0 = date(year, 1, 1)
        jjas_mask = np.array([6 <= (d0 + timedelta(days=d)).month <= 9 for d in range(ndays)])
        min_valid_days = math.ceil(MIN_DAY_COVERAGE * ndays)
        for key in node_zone:
            i, j = key
            col = arr[:, i, j]
            valid = np.isfinite(col) & (col > -900.0) & (col >= 0.0)
            if int(valid.sum()) < min_valid_days:
                continue
            vals = np.where(valid, col.astype(np.float64), 0.0)
            per_node_records[key].append((vals, float(vals.sum()), float(vals[jjas_mask].sum())))
            node_valid_years[key] += 1

    kept_nodes_per_zone = {z: 0 for z in ZONE_ORDER}
    for key, zone in node_zone.items():
        records = per_node_records[key]
        if len(records) < MIN_VALID_YEARS:
            continue
        kept_nodes_per_zone[zone] += 1
        for vals, ann_sum, jjas_sum in records:
            daily_by_zone[zone].append(vals)
            r3_by_zone[zone].append(np.convolve(vals, np.ones(3, dtype=np.float64), mode="valid"))
            r5_by_zone[zone].append(np.convolve(vals, np.ones(5, dtype=np.float64), mode="valid"))
            annual_by_zone[zone].append(ann_sum)
            jjas_by_zone[zone].append(jjas_sum)

    zones_out: dict[str, dict] = {}
    for zone in ZONE_ORDER:
        d_all = np.concatenate(daily_by_zone[zone])
        d_wet = d_all[d_all >= WET_THRESHOLD_MM]
        r3_all = np.concatenate(r3_by_zone[zone])
        r3_wet = r3_all[r3_all >= WET_THRESHOLD_MM]
        r5_all = np.concatenate(r5_by_zone[zone])
        r5_wet = r5_all[r5_all >= WET_THRESHOLD_MM]

        mean_annual = float(np.mean(annual_by_zone[zone]))
        sw_share = float(np.sum(jjas_by_zone[zone]) / np.sum(annual_by_zone[zone]))
        p50, p90, p95, p99 = (round(float(x), 1) for x in np.percentile(d_wet, [50, 90, 95, 99]))
        a50, a90, a95, a99 = (round(float(x), 1) for x in np.percentile(d_all, [50, 90, 95, 99]))
        r3_90, r3_95, r3_99 = (round(float(x), 1) for x in np.percentile(r3_wet, [90, 95, 99]))
        r5_90, r5_95, r5_99 = (round(float(x), 1) for x in np.percentile(r5_wet, [90, 95, 99]))

        zones_out[zone] = {
            "id": zone,
            "label": ZONE_LABELS[zone],
            "districts": list(ZONE_DISTRICTS[zone]),
            "district_count": len(ZONE_DISTRICTS[zone]),
            "nominal_annual_range_mm": list(ZONE_NOMINAL_ANNUAL_MM[zone]),
            "imd_node_count": kept_nodes_per_zone[zone],
            "years": [min(YEARS), max(YEARS)],
            "mean_annual_mm": round(mean_annual, 1),
            "sw_monsoon_share": round(sw_share, 4),
            "percentile_basis": "wet_days_ge_1.0_mm",
            "wet_day_count": int(d_wet.size),
            "total_day_count": int(d_all.size),
            "daily_percentiles_mm": {"p50": p50, "p90": p90, "p95": p95, "p99": p99},
            "daily_all_days_percentiles_mm": {"p50": a50, "p90": a90, "p95": a95, "p99": a99},
            "rain_3d_percentiles_mm": {"p90": r3_90, "p95": r3_95, "p99": r3_99},
            "rain_5d_percentiles_mm": {"p90": r5_90, "p95": r5_95, "p99": r5_99},
        }
        print(
            f"{zone:15s} nodes={kept_nodes_per_zone[zone]:3d} mean_ann={mean_annual:7.1f} "
            f"sw={sw_share:.3f} 1d_wet={p50}/{p90}/{p95}/{p99} 3d_wet={r3_90}/{r3_95}/{r3_99} 5d_wet={r5_90}/{r5_95}/{r5_99}"
        )

    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc = {
        "version": "karnataka_zones_v1",
        "built_at": built_at,
        "years": [min(YEARS), max(YEARS)],
        "grid": {"lat0": LAT0, "lon0": LON0, "step": STEP},
        "percentile_basis": "wet_days_ge_1.0_mm",
        "source": {
            "name": "IMD Pune 0.25° daily gridded rainfall (1995–2024)",
            "url": "https://www.imdpune.gov.in/cmpg/Griddata/Rainfall_25_Bin.html",
            "citation": "Pai D.S. et al. (2014), Mausam 65(1):1–18",
            "license": "Official IMD data; cited (raw grids not redistributed)",
        },
        "zone_order": list(ZONE_ORDER),
        "district_count": sum(len(v) for v in ZONE_DISTRICTS.values()),
        "zones": zones_out,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    zones_path = OUT_DIR / "zones.json"
    raw = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    zones_path.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()

    manifest = {
        "version": "karnataka_zones_v1",
        "built_at": built_at,
        "years": [min(YEARS), max(YEARS)],
        "district_count": doc["district_count"],
        "zone_counts": {z: zones_out[z]["district_count"] for z in ZONE_ORDER},
        "imd_nodes_per_zone": kept_nodes_per_zone,
        "percentile_basis": "wet_days_ge_1.0_mm",
        "source": doc["source"],
        "files": {
            "zones.json": {"bytes": len(raw), "sha256": sha},
        },
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {zones_path} ({len(raw)} bytes, sha256={sha[:12]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
