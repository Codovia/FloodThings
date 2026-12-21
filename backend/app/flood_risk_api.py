"""Statewide and single-cell flood-risk screening API (flood_grid_v2).

Routes:
  GET /api/flood-risk/v1/statewide?day=1|2|3
  GET /api/flood-risk/v1/cell?lat=&lon=&day=
  GET /FLOOD_METHOD.md

Uses a zone-partitioned 1-hour cache (keyed by (day, zone)) and a per-source
sliding-window hourly request budget so a monsoon traffic spike cannot exhaust
the Open-Meteo free quota.
"""
from __future__ import annotations

import asyncio
import math
import os
import time
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from .flood_grid import DISCLAIMER, MAX_SCORE, METHOD_VERSION, load_static_cells, score_flood_cell
from .home_sources import SourceFailure, read_json
from .location_weather import in_karnataka_bbox, outside_coverage_payload
from .regional_thresholds import load_zone_thresholds
from .risk import inside, load_boundary
from .zones import ZONE_ORDER

router = APIRouter()
ROOT = Path(__file__).resolve().parents[2]
METHOD_DOC_PATH = ROOT / "FLOOD_METHOD.md"

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"
CACHE_TTL_SECONDS = 3600
FAILURE_TTL_SECONDS = 60
RAIN_CHUNK_SIZE = 64
RESOLUTION_LABEL = "~28 km areas — not your street."
LEVEL_KEYS = ("Low", "Moderate", "High", "Severe", "unavailable")


def _default_hourly_budget() -> int:
    try:
        return max(1, int(os.environ.get("FLOODPULSE_FLOOD_GRID_HOURLY_BUDGET", "120")))
    except ValueError:
        return 120


class HourlyRequestBudget:
    """Sliding 1-hour per-source outbound HTTP request budget."""

    def __init__(self, limit_per_source: int | None = None, window_seconds: int = 3600, clock=time.monotonic):
        self.limit = _default_hourly_budget() if limit_per_source is None else max(0, int(limit_per_source))
        self.window = window_seconds
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}

    def _prune(self, source: str, now: float) -> deque[float]:
        dq = self._hits.setdefault(source, deque())
        cutoff = now - self.window
        while dq and dq[0] <= cutoff:
            dq.popleft()
        return dq

    def try_consume(self, source: str, count: int = 1) -> bool:
        now = self.clock()
        dq = self._prune(source, now)
        if len(dq) + count > self.limit:
            return False
        for _ in range(count):
            dq.append(now)
        return True

    def snapshot(self) -> dict:
        now = self.clock()
        out = {}
        for source in ("open_meteo_forecast", "open_meteo_flood"):
            dq = self._prune(source, now)
            out[source] = {
                "used": len(dq),
                "limit": self.limit,
                "remaining": max(0, self.limit - len(dq)),
                "window_seconds": self.window,
            }
        return out


def _approved_reports_for_cells(cells: list[dict], hours: int = 72) -> dict[str, int]:
    """Read-only PostGIS count of approved flood/drainage reports inside each 0.25° cell.

    Returns 0 per cell when the shelter/report database is unavailable or unconfigured.
    """
    try:
        from sqlalchemy import text
        from .shelters import mode, shelter_engine

        engine = shelter_engine()
        with engine.connect().execution_options(postgresql_readonly=True) as conn:
            rows = conn.execute(
                text(
                    "SELECT ST_Y(position::geometry) AS lat, ST_X(position::geometry) AS lon "
                    "FROM citizen_reports "
                    "WHERE state = 'APPROVED' AND demonstration = :demo "
                    "AND event_type IN ('flooding', 'waterlogging', 'drainage_blockage') "
                    "AND reviewed_at > now() - make_interval(hours => :hours)"
                ),
                {"demo": mode() == "demonstration", "hours": hours},
            ).all()
    except Exception:
        return {}
    if not rows:
        return {}
    counts: dict[str, int] = {}
    for row in rows:
        rlat, rlon = float(row.lat), float(row.lon)
        for c in cells:
            if abs(rlat - c["lat"]) <= 0.125 and abs(rlon - c["lon"]) <= 0.125:
                counts[c["cell_id"]] = counts.get(c["cell_id"], 0) + 1
                break
    return counts


def _unavailable_cell(cell: dict, day: int, reason: str, thresholds) -> dict:
    thresholds_used = None
    try:
        zmeta = thresholds.for_zone(cell["zone"])
        thresholds_used = {
            "p90": zmeta["daily_percentiles_mm"]["p90"],
            "p95": zmeta["daily_percentiles_mm"]["p95"],
            "p99": zmeta["daily_percentiles_mm"]["p99"],
        }
    except Exception:
        thresholds_used = None
    return {
        "status": "unavailable",
        "reason": reason,
        "cell_id": cell["cell_id"],
        "lat": cell["lat"],
        "lon": cell["lon"],
        "district": cell["district"],
        "zone": cell["zone"],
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


def _find_cell_for_point(cells: tuple[dict, ...], lat: float, lon: float) -> dict | None:
    for c in cells:
        if abs(lat - c["lat"]) <= 0.125 and abs(lon - c["lon"]) <= 0.125:
            return c
    try:
        if not inside(load_boundary(), lat, lon):
            return None
    except Exception:
        return None
    cos_lat = max(1e-6, math.cos(math.radians(lat)))
    nearest = min(cells, key=lambda c: math.hypot(c["lat"] - lat, (c["lon"] - lon) * cos_lat))
    dist_deg = math.hypot(nearest["lat"] - lat, (nearest["lon"] - lon) * cos_lat)
    return nearest if dist_deg <= 0.22 else None


class FloodRiskService:
    """Statewide 256-cell flood-risk screening service with per-(day, zone) 1-hour cache."""

    def __init__(
        self,
        client,
        *,
        cells: tuple[dict, ...] | None = None,
        thresholds=None,
        budget: HourlyRequestBudget | None = None,
        clock=time.time,
        report_counter=_approved_reports_for_cells,
    ):
        self.client = client
        self.cells = cells if cells is not None else load_static_cells()
        self.thresholds = thresholds if thresholds is not None else load_zone_thresholds()
        self.budget = budget if budget is not None else HourlyRequestBudget()
        self.clock = clock
        self.report_counter = report_counter
        self._cells_by_zone: dict[str, list[dict]] = {z: [] for z in ZONE_ORDER}
        for c in self.cells:
            if c.get("zone") in self._cells_by_zone:
                self._cells_by_zone[c["zone"]].append(c)
        # Cache keyed by (day, zone) -> {"expires": float, "generated_at": str, "forecast_date": str|None, "cells": list[dict]}
        self._cache: dict[tuple[int, str], dict] = {}
        self._zone_locks: dict[str, asyncio.Lock] = {z: asyncio.Lock() for z in ZONE_ORDER}

    def _now_iso(self) -> str:
        return datetime.fromtimestamp(self.clock(), timezone.utc).isoformat(timespec="seconds")

    async def _fetch_zone_rain(self, zone_cells: list[dict]) -> tuple[dict[str, dict], dict[str, str]]:
        """Fetch past 5 days + next 5 days daily precipitation for all cells in a zone."""
        rain_by_cell: dict[str, dict] = {}
        err_by_cell: dict[str, str] = {}
        chunks = [zone_cells[i : i + RAIN_CHUNK_SIZE] for i in range(0, len(zone_cells), RAIN_CHUNK_SIZE)]

        for chunk in chunks:
            if not self.budget.try_consume("open_meteo_forecast", 1):
                for c in chunk:
                    err_by_cell[c["cell_id"]] = "upstream_request_budget_exhausted"
                continue
            try:
                payload, _ = await read_json(
                    self.client,
                    FORECAST_URL,
                    {
                        "latitude": ",".join(f"{c['lat']:.3f}" for c in chunk),
                        "longitude": ",".join(f"{c['lon']:.3f}" for c in chunk),
                        "daily": "precipitation_sum",
                        "past_days": 5,
                        "forecast_days": 5,
                        "timezone": "GMT",
                    },
                    limit=4 * 1024 * 1024,
                )
                rows = payload if isinstance(payload, list) else [payload]
                if len(rows) != len(chunk):
                    raise ValueError("Forecast response location count mismatch")
                for c, row in zip(chunk, rows):
                    daily = row.get("daily") or {}
                    times = daily.get("time") or []
                    precip = daily.get("precipitation_sum") or []
                    if len(times) < 10 or len(precip) < 10:
                        err_by_cell[c["cell_id"]] = "incomplete_rainfall_window"
                        continue
                    rain_by_cell[c["cell_id"]] = {"times": times, "precip": precip}
            except (SourceFailure, ValueError, KeyError, TypeError):
                for c in chunk:
                    err_by_cell[c["cell_id"]] = "upstream_forecast_unavailable"

        return rain_by_cell, err_by_cell

    async def _fetch_zone_glofas(self, zone_cells: list[dict]) -> tuple[dict[tuple[float, float], list], bool]:
        """Fetch 4-day daily GloFAS river_discharge for GloFAS-backed cells in a zone."""
        glofas_coords = sorted(
            {
                (c["glofas_cell"]["query_lat"], c["glofas_cell"]["query_lon"])
                for c in zone_cells
                if c.get("has_glofas_cell") and c.get("glofas_cell")
            }
        )
        if not glofas_coords:
            return {}, True
        if not self.budget.try_consume("open_meteo_flood", 1):
            return {}, False
        try:
            payload, _ = await read_json(
                self.client,
                FLOOD_URL,
                {
                    "latitude": ",".join(f"{lat:.3f}" for lat, _ in glofas_coords),
                    "longitude": ",".join(f"{lon:.3f}" for _, lon in glofas_coords),
                    "daily": "river_discharge",
                    "forecast_days": 4,
                    "timezone": "GMT",
                },
                limit=4 * 1024 * 1024,
            )
            rows = payload if isinstance(payload, list) else [payload]
            if len(rows) != len(glofas_coords):
                raise ValueError("Flood response location count mismatch")
            out: dict[tuple[float, float], list] = {}
            for coord, row in zip(glofas_coords, rows):
                vals = (row.get("daily") or {}).get("river_discharge") or []
                out[coord] = vals
            return out, True
        except (SourceFailure, ValueError, KeyError, TypeError):
            return {}, False

    async def _ensure_zone_cached(self, day: int, zone: str) -> dict:
        now = self.clock()
        hit = self._cache.get((day, zone))
        if hit and hit["expires"] > now:
            return hit

        async with self._zone_locks[zone]:
            now = self.clock()
            hit = self._cache.get((day, zone))
            if hit and hit["expires"] > now:
                return hit

            zone_cells = self._cells_by_zone[zone]
            generated_at = self._now_iso()
            (rain_by_cell, err_by_cell), (glofas_by_coord, glofas_ok), reports = await asyncio.gather(
                self._fetch_zone_rain(zone_cells),
                self._fetch_zone_glofas(zone_cells),
                run_in_threadpool(self.report_counter, zone_cells),
            )

            any_available = False
            for d in (1, 2, 3):
                idx = 4 + d  # past_days=5 -> today=5, day1=5, day2=6, day3=7; idx+2 <= 9
                scored_cells: list[dict] = []
                forecast_date = None
                for c in zone_cells:
                    cid = c["cell_id"]
                    rinfo = rain_by_cell.get(cid)
                    if rinfo is None:
                        scored_cells.append(
                            _unavailable_cell(c, d, err_by_cell.get(cid, "missing_rainfall"), self.thresholds)
                        )
                        continue

                    precip = rinfo["precip"]
                    times = rinfo["times"]
                    window_slice = precip[idx - 5 : idx + 3]
                    if len(window_slice) < 8 or any(v is None for v in window_slice):
                        scored_cells.append(_unavailable_cell(c, d, "incomplete_rainfall_window", self.thresholds))
                        continue

                    if forecast_date is None and idx < len(times):
                        forecast_date = times[idx]

                    r24 = float(precip[idx])
                    r72 = float(sum(precip[idx : idx + 3]))
                    r5 = float(sum(precip[idx - 5 : idx]))

                    q_val = None
                    cell_glofas_ok = False
                    if c.get("has_glofas_cell") and c.get("glofas_cell") and glofas_ok:
                        coord = (c["glofas_cell"]["query_lat"], c["glofas_cell"]["query_lon"])
                        series = glofas_by_coord.get(coord) or []
                        if d - 1 < len(series) and series[d - 1] is not None:
                            q_val = float(series[d - 1])
                            cell_glofas_ok = True

                    scored = score_flood_cell(
                        c,
                        day=d,
                        rain_24h_mm=r24,
                        rain_72h_mm=r72,
                        rain_5d_mm=r5,
                        glofas_discharge_m3s=q_val,
                        glofas_available=cell_glofas_ok,
                        approved_reports_in_cell=int(reports.get(cid, 0)),
                        thresholds=self.thresholds,
                    )
                    if scored["status"] == "available":
                        any_available = True
                    scored_cells.append(scored)

                ttl = CACHE_TTL_SECONDS if all(sc["status"] == "available" for sc in scored_cells) else FAILURE_TTL_SECONDS
                self._cache[(d, zone)] = {
                    "expires": self.clock() + ttl,
                    "generated_at": generated_at,
                    "forecast_date": forecast_date,
                    "cells": scored_cells,
                }

            return self._cache[(day, zone)]

    async def statewide(self, day: int = 1) -> dict:
        if day not in (1, 2, 3):
            raise HTTPException(status_code=422, detail="day must be 1, 2, or 3")

        zone_entries = await asyncio.gather(*(self._ensure_zone_cached(day, z) for z in ZONE_ORDER))
        by_id: dict[str, dict] = {}
        zone_counts: dict[str, dict[str, int]] = {}
        generated_times: list[str] = []
        forecast_date = None

        for zone, entry in zip(ZONE_ORDER, zone_entries):
            generated_times.append(entry["generated_at"])
            if forecast_date is None and entry.get("forecast_date"):
                forecast_date = entry["forecast_date"]
            counts = {k: 0 for k in LEVEL_KEYS}
            for cell in entry["cells"]:
                by_id[cell["cell_id"]] = cell
                counts[cell["level"]] = counts.get(cell["level"], 0) + 1
            zone_counts[zone] = counts

        ordered_cells = [by_id[c["cell_id"]] for c in self.cells if c["cell_id"] in by_id]
        avail = sum(1 for c in ordered_cells if c["status"] == "available")
        unavail_reasons = dict(
            sorted(Counter(c.get("reason", "unknown") for c in ordered_cells if c["status"] != "available").items())
        )
        total = len(ordered_cells)
        status = "available" if avail == total and total > 0 else "partial" if avail > 0 else "unavailable"

        return {
            "status": status,
            "generated_at": max(generated_times) if generated_times else self._now_iso(),
            "day": day,
            "forecast_date": forecast_date,
            "method_version": METHOD_VERSION,
            "cell_size_degrees": 0.25,
            "max_score": MAX_SCORE,
            "resolution_label": RESOLUTION_LABEL,
            "disclaimer": DISCLAIMER,
            "zone_counts": zone_counts,
            "coverage": {
                "total_cells": total,
                "available_cells": avail,
                "unavailable_cells": total - avail,
                "unavailable_reasons": unavail_reasons,
            },
            "budget": self.budget.snapshot(),
            "cells": ordered_cells,
        }

    async def cell(self, lat: float, lon: float, day: int = 1) -> tuple[dict, int]:
        if not in_karnataka_bbox(lat, lon):
            return outside_coverage_payload(lat, lon), 400
        static_cell = _find_cell_for_point(self.cells, lat, lon)
        if static_cell is None:
            return outside_coverage_payload(lat, lon), 400
        entry = await self._ensure_zone_cached(day, static_cell["zone"])
        for scored in entry["cells"]:
            if scored["cell_id"] == static_cell["cell_id"]:
                return scored, (200 if scored["status"] == "available" else 503)
        return _unavailable_cell(static_cell, day, "cell_not_found_in_zone_cache", self.thresholds), 503


def _service(request: Request) -> FloodRiskService:
    svc = getattr(request.app.state, "flood_risk", None)
    if svc is None:
        raise HTTPException(status_code=503, detail="Flood risk service unavailable")
    return svc


@router.get("/api/flood-risk/v1/statewide")
async def flood_risk_statewide(
    request: Request,
    day: int = Query(1, ge=1, le=3),
):
    body = await _service(request).statewide(day=day)
    return JSONResponse(body, status_code=503 if body["status"] == "unavailable" else 200, headers={"Cache-Control": "no-store"})


@router.get("/api/flood-risk/v1/cell")
async def flood_risk_cell(
    request: Request,
    lat: float = Query(..., ge=-90, le=90, allow_inf_nan=False),
    lon: float = Query(..., ge=-180, le=180, allow_inf_nan=False),
    day: int = Query(1, ge=1, le=3),
):
    body, status_code = await _service(request).cell(lat=lat, lon=lon, day=day)
    return JSONResponse(body, status_code=status_code, headers={"Cache-Control": "no-store"})


@router.get("/FLOOD_METHOD.md", include_in_schema=False)
def flood_method_doc():
    if not METHOD_DOC_PATH.is_file():
        raise HTTPException(status_code=404, detail="FLOOD_METHOD.md not found")
    return FileResponse(METHOD_DOC_PATH, media_type="text/markdown; charset=utf-8")
