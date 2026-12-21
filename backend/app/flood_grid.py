"""Rule-based statewide 0.25° flood screening index (flood_grid_v2) for Karnataka.

Flood-only screening index over the ~28 km (0.25°) statewide grid. No drainage terms
(no peak hourly rain, no citizen-report drainage signal). Output is a rule-based
screening index, NOT a flood probability and NOT an official warning.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from .regional_thresholds import ZoneThresholds, load_zone_thresholds, score_zone_rainfall

ROOT = Path(__file__).resolve().parents[2]
STATIC_CELLS_PATH = ROOT / "data" / "reference" / "karnataka_flood_grid_static_v1" / "cells.json"

METHOD_VERSION = "flood_grid_v2"
DISCLAIMER = "Rule-based screening index. Not a flood probability. Not an official warning."
BANDS = (
    (10, "Severe"),   # 10–15
    (7, "High"),      # 7–9
    (4, "Moderate"),  # 4–6
    (0, "Low"),       # 0–3
)
MAX_SCORE = 15


def band_for_score(score: int) -> str:
    for minimum, name in BANDS:
        if score >= minimum:
            return name
    return "Low"


def _is_valid_rain(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0.0


def _is_valid_discharge(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0.0


@lru_cache(maxsize=1)
def load_static_cells(path: Path | str = STATIC_CELLS_PATH) -> tuple[dict, ...]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    cells = doc.get("cells")
    if not isinstance(cells, list) or not cells:
        raise ValueError("Static flood grid cells document is empty or invalid")
    return tuple(cells)


def _unavailable_response(
    static_cell: dict,
    *,
    day: int,
    reason: str,
    thresholds_used: dict | None = None,
) -> dict:
    return {
        "status": "unavailable",
        "reason": reason,
        "cell_id": static_cell.get("cell_id"),
        "lat": static_cell.get("lat"),
        "lon": static_cell.get("lon"),
        "district": static_cell.get("district"),
        "zone": static_cell.get("zone"),
        "day": day,
        "score": None,
        "max_score": MAX_SCORE,
        "level": "unavailable",
        "terms": None,
        "thresholds_used": thresholds_used,
        "river_confidence": None,
        "method_version": METHOD_VERSION,
        "disclaimer": DISCLAIMER,
    }


def score_terrain_term(slope_deg: float | None, tpi_m: float | None) -> int | None:
    """T term (0–2) from GLO-90 3x3 TPI and Horn slope.

    2 when TPI < 0 and slope < 2° (flat hollow);
    1 when TPI < 0 or slope < 2°;
    0 otherwise.
    """
    if slope_deg is None or tpi_m is None:
        return None
    if not (math.isfinite(slope_deg) and math.isfinite(tpi_m)):
        return None
    low_tpi = float(tpi_m) < 0.0
    flat = float(slope_deg) < 2.0
    if low_tpi and flat:
        return 2
    if low_tpi or flat:
        return 1
    return 0


def score_flood_cell(
    static_cell: dict,
    *,
    day: int,
    rain_24h_mm: float | None,
    rain_72h_mm: float | None,
    rain_5d_mm: float | None,
    glofas_discharge_m3s: float | None = None,
    glofas_available: bool = True,
    approved_reports_in_cell: int = 0,
    thresholds: ZoneThresholds | None = None,
    rainfall_only: bool = False,
) -> dict:
    """Score one ~28 km grid area for one day under flood_grid_v2.

    V term replacement table (0–5):
      5: GloFAS discharge Q > rl5 (5-year return level)
      4: GloFAS discharge Q > rl2 (2-year return level)
      3: GloFAS discharge Q >= 0.9 * rl2 (within 10% below rl2)
      2: GloFAS cell present, Q well below rl2
      1: No GloFAS cell (or unavailable); OSM river within 5 km (river_confidence='low')
      0: No river influence

    Bands (max 15): 0–3 Low · 4–6 Moderate · 7–9 High · 10–15 Severe.
    Never defaults missing rain or terrain to Low; returns status="unavailable" with a reason.
    When rainfall_only=True, sets T=V=H=0 (used for the Task 6 no-skill baseline).
    """
    if day not in (1, 2, 3):
        raise ValueError(f"day must be 1, 2, or 3; got {day!r}")

    zone = static_cell.get("zone")
    if not zone:
        return _unavailable_response(static_cell, day=day, reason="missing_zone")

    zt = thresholds if thresholds is not None else load_zone_thresholds()
    try:
        zmeta = zt.for_zone(zone)
    except ValueError:
        return _unavailable_response(static_cell, day=day, reason="unknown_zone")
    thresholds_used = {
        "p90": zmeta["daily_percentiles_mm"]["p90"],
        "p95": zmeta["daily_percentiles_mm"]["p95"],
        "p99": zmeta["daily_percentiles_mm"]["p99"],
    }

    if not (_is_valid_rain(rain_24h_mm) and _is_valid_rain(rain_72h_mm) and _is_valid_rain(rain_5d_mm)):
        return _unavailable_response(
            static_cell,
            day=day,
            reason="missing_rainfall",
            thresholds_used=thresholds_used,
        )

    slope_deg = static_cell.get("slope_deg")
    tpi_m = static_cell.get("tpi_m")
    terrain_score = score_terrain_term(slope_deg, tpi_m)
    if terrain_score is None and not rainfall_only:
        return _unavailable_response(
            static_cell,
            day=day,
            reason="missing_terrain",
            thresholds_used=thresholds_used,
        )

    rain_scored = score_zone_rainfall(
        zone,
        float(rain_24h_mm),
        float(rain_72h_mm),
        float(rain_5d_mm),
        thresholds=zt,
    )

    gcell = static_cell.get("glofas_cell") or {}
    rl2 = gcell.get("rl2_m3s")
    rl5 = gcell.get("rl5_m3s")

    if rainfall_only:
        t_term, v_term, h_term = 0, 0, 0
        river_confidence = "low"
        river_basis = "disabled_rainfall_only_baseline"
    else:
        t_term = int(terrain_score)
        has_glofas = bool(static_cell.get("has_glofas_cell")) and rl2 is not None and rl5 is not None
        if has_glofas and glofas_available and _is_valid_discharge(glofas_discharge_m3s):
            q = float(glofas_discharge_m3s)
            rl2_f = float(rl2)
            rl5_f = float(rl5)
            if q > rl5_f:
                v_term = 5
            elif q > rl2_f:
                v_term = 4
            elif q >= 0.9 * rl2_f:
                v_term = 3
            else:
                v_term = 2
            river_confidence = "high"
            river_basis = "glofas_return_level_tiers"
        else:
            v_term = 1 if static_cell.get("osm_river_within_5km") else 0
            river_confidence = "low"
            river_basis = "osm_river_proximity_fallback" if v_term == 1 else "no_river_influence"

        has_history = bool(static_cell.get("gfd_flood_in_cell")) or (int(approved_reports_in_cell or 0) > 0)
        h_term = 1 if has_history else 0

    terms = {
        "R24": rain_scored["R24"],
        "R72": rain_scored["R72"],
        "A": rain_scored["A"],
        "T": t_term,
        "V": v_term,
        "H": h_term,
    }
    total = sum(terms.values())
    level = band_for_score(total)

    return {
        "status": "available",
        "cell_id": static_cell["cell_id"],
        "lat": static_cell["lat"],
        "lon": static_cell["lon"],
        "district": static_cell["district"],
        "zone": zone,
        "day": day,
        "score": total,
        "max_score": MAX_SCORE,
        "level": level,
        "terms": terms,
        "thresholds_used": rain_scored["thresholds_used"],
        "thresholds_72h_used": rain_scored["thresholds_72h_used"],
        "thresholds_5d_used": rain_scored["thresholds_5d_used"],
        "r24_percentile": rain_scored["r24_percentile"],
        "river_confidence": river_confidence,
        "river_basis": river_basis,
        "imd_category": rain_scored["imd_category"],
        "inputs": {
            "rain_24h_mm": round(float(rain_24h_mm), 1),
            "rain_72h_mm": round(float(rain_72h_mm), 1),
            "rain_5d_mm": round(float(rain_5d_mm), 1),
            "slope_deg": static_cell.get("slope_deg"),
            "tpi_m": static_cell.get("tpi_m"),
            "elevation_m": static_cell.get("elevation_m"),
            "nearest_osm_river_km": static_cell.get("nearest_osm_river_km"),
            "osm_river_within_5km": bool(static_cell.get("osm_river_within_5km")),
            "has_glofas_cell": bool(static_cell.get("has_glofas_cell")),
            "glofas_discharge_m3s": None if not _is_valid_discharge(glofas_discharge_m3s) else round(float(glofas_discharge_m3s), 1),
            "glofas_rl2_m3s": None if rl2 is None else round(float(rl2), 1),
            "glofas_rl5_m3s": None if rl5 is None else round(float(rl5), 1),
            "gfd_flood_in_cell": bool(static_cell.get("gfd_flood_in_cell")),
            "approved_reports_in_cell": int(approved_reports_in_cell or 0),
        },
        "method_version": METHOD_VERSION if not rainfall_only else f"{METHOD_VERSION}_rainfall_only_baseline",
        "disclaimer": DISCLAIMER,
    }
