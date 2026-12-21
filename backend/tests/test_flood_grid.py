import hashlib
import json
from pathlib import Path

from app.flood_grid import DISCLAIMER, MAX_SCORE, METHOD_VERSION, band_for_score, load_static_cells, score_flood_cell

STATIC_DIR = Path(__file__).resolve().parents[2] / "data" / "reference" / "karnataka_flood_grid_static_v1"


def test_static_cells_match_manifest_and_every_cell_returns_full_breakdown_or_unavailable():
    manifest = json.loads((STATIC_DIR / "manifest.json").read_text(encoding="utf-8"))
    raw = (STATIC_DIR / "cells.json").read_bytes()
    assert manifest["files"]["cells.json"] == {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    assert METHOD_VERSION == "flood_grid_v2"
    assert MAX_SCORE == 15
    cells = load_static_cells()
    assert len(cells) == 256
    for cell in cells:
        res = score_flood_cell(cell, day=1, rain_24h_mm=40.0, rain_72h_mm=60.0, rain_5d_mm=30.0)
        assert res["method_version"] == METHOD_VERSION
        assert res["disclaimer"] == DISCLAIMER
        assert res["cell_id"] == cell["cell_id"]
        assert res["max_score"] == 15
        if res["status"] == "available":
            assert set(res["terms"].keys()) == {"R24", "R72", "A", "T", "V", "H"}
            assert res["score"] == sum(res["terms"].values())
            assert res["level"] in {"Low", "Moderate", "High", "Severe"}
            assert res["river_confidence"] in {"high", "low"}
            assert set(res["thresholds_used"].keys()) == {"p90", "p95", "p99"}
        else:
            assert res["level"] == "unavailable"
            assert res["reason"]


def test_same_80mm_day_scores_different_levels_in_coastal_vs_north_interior():
    coastal_cell = {
        "cell_id": "test_coastal",
        "lat": 13.375,
        "lon": 74.875,
        "district": "Udupi",
        "zone": "coastal",
        "slope_deg": 3.0,
        "tpi_m": 2.0,
        "elevation_m": 20.0,
        "nearest_osm_river_km": 8.0,
        "osm_river_within_5km": False,
        "has_glofas_cell": False,
        "gfd_flood_in_cell": False,
    }
    north_cell = {
        **coastal_cell,
        "cell_id": "test_north",
        "lat": 16.375,
        "lon": 75.875,
        "district": "Bagalkot",
        "zone": "north_interior",
    }
    coastal = score_flood_cell(coastal_cell, day=1, rain_24h_mm=80.0, rain_72h_mm=80.0, rain_5d_mm=0.0)
    north = score_flood_cell(north_cell, day=1, rain_24h_mm=80.0, rain_72h_mm=80.0, rain_5d_mm=0.0)

    assert coastal["level"] == "Low"
    assert coastal["score"] == 1
    assert north["level"] == "Moderate"
    assert north["score"] == 4
    assert north["terms"]["R24"] > coastal["terms"]["R24"]
    assert north["river_confidence"] == "low"


def test_v_term_replacement_tiers_zero_rain_high_and_band_boundaries():
    assert band_for_score(0) == "Low"
    assert band_for_score(3) == "Low"
    assert band_for_score(4) == "Moderate"
    assert band_for_score(6) == "Moderate"
    assert band_for_score(7) == "High"
    assert band_for_score(9) == "High"
    assert band_for_score(10) == "Severe"
    assert band_for_score(15) == "Severe"

    base = {
        "cell_id": "test_glofas",
        "lat": 16.625,
        "lon": 74.875,
        "district": "Belagavi",
        "zone": "north_interior",
        "slope_deg": 1.0,
        "tpi_m": -2.0,
        "elevation_m": 540.0,
        "nearest_osm_river_km": 1.2,
        "osm_river_within_5km": True,
        "has_glofas_cell": True,
        "glofas_cell": {"rl2_m3s": 100.0, "rl5_m3s": 200.0},
        "gfd_flood_in_cell": True,
    }
    # All 4 GloFAS discharge tiers
    for discharge, expected_v in ((50.0, 2), (89.9, 2), (90.0, 3), (100.0, 3), (100.1, 4), (200.0, 4), (200.1, 5)):
        r = score_flood_cell(
            base, day=1, rain_24h_mm=0.0, rain_72h_mm=0.0, rain_5d_mm=0.0, glofas_discharge_m3s=discharge
        )
        assert r["terms"]["V"] == expected_v
        assert r["river_confidence"] == "high"
        assert r["terms"]["T"] == 2
        assert r["terms"]["H"] == 1

    # Structural patch assertion: T(2) + V(5) + H(1) = 8 clears High with zero rainfall.
    zero_rain_rl5 = score_flood_cell(
        base, day=1, rain_24h_mm=0.0, rain_72h_mm=0.0, rain_5d_mm=0.0, glofas_discharge_m3s=250.0
    )
    assert zero_rain_rl5["score"] == 8
    assert zero_rain_rl5["level"] == "High"

    # Non-GloFAS OSM proximity fallback (V=1, river_confidence='low') and no river influence (V=0).
    osm_only = score_flood_cell(
        {**base, "has_glofas_cell": False, "glofas_cell": None, "osm_river_within_5km": True},
        day=1, rain_24h_mm=0.0, rain_72h_mm=0.0, rain_5d_mm=0.0,
    )
    assert osm_only["terms"]["V"] == 1
    assert osm_only["river_confidence"] == "low"

    no_river = score_flood_cell(
        {**base, "has_glofas_cell": False, "glofas_cell": None, "osm_river_within_5km": False},
        day=1, rain_24h_mm=0.0, rain_72h_mm=0.0, rain_5d_mm=0.0,
    )
    assert no_river["terms"]["V"] == 0
    assert no_river["river_confidence"] == "low"

    # GloFAS outage falls back to OSM proximity with river_confidence='low'
    fallback = score_flood_cell(
        base, day=1, rain_24h_mm=0.0, rain_72h_mm=0.0, rain_5d_mm=0.0, glofas_available=False
    )
    assert fallback["terms"]["V"] == 1
    assert fallback["river_confidence"] == "low"

    # Full Severe score (3 + 2 + 2 + 2 + 5 + 1 = 15)
    severe = score_flood_cell(
        base, day=1, rain_24h_mm=100.0, rain_72h_mm=150.0, rain_5d_mm=120.0, glofas_discharge_m3s=300.0
    )
    assert severe["score"] == 15
    assert severe["level"] == "Severe"


def test_missing_rain_or_terrain_returns_unavailable_never_low():
    cell = {
        "cell_id": "test_missing",
        "lat": 13.0,
        "lon": 75.0,
        "district": "Kodagu",
        "zone": "malnad",
        "slope_deg": 2.5,
        "tpi_m": -1.0,
        "osm_river_within_5km": False,
        "has_glofas_cell": False,
        "gfd_flood_in_cell": False,
    }
    no_rain = score_flood_cell(cell, day=1, rain_24h_mm=None, rain_72h_mm=10.0, rain_5d_mm=5.0)
    assert no_rain["status"] == "unavailable"
    assert no_rain["level"] == "unavailable"
    assert no_rain["reason"] == "missing_rainfall"

    no_terrain = score_flood_cell(
        {**cell, "slope_deg": None, "tpi_m": None},
        day=1, rain_24h_mm=10.0, rain_72h_mm=10.0, rain_5d_mm=5.0,
    )
    assert no_terrain["status"] == "unavailable"
    assert no_terrain["level"] == "unavailable"
    assert no_terrain["reason"] == "missing_terrain"
