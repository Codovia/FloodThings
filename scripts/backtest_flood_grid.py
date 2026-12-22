"""Retrospective backtest of flood_grid_v2 against three documented Karnataka floods.

Events (pre-declared, zero threshold tuning):
  1. Aug 2018 (2018-08-16): Kodagu, Hassan
  2. Aug 2019 (2019-08-08): Belagavi, Bagalkot, Yadgir, Raichur, Kalaburagi
  3. Sep 2022 (2022-09-05): Bengaluru Urban

Compares:
  - Full index (flood_grid_v2: R24 + R72 + A + T + V[0..5] + H, bands 0–15)
  - Rainfall-only baseline (T = V = H = 0, same band cutoffs)
  - Pre-patch flood_grid_v1 reference (embedded from the v1 backtest run)

Flagged cells outside each event's affected-district mask are recorded as
"not_verified_as_true_negatives" — never assumed to be dry or flood-free without evidence.

Outputs:
  data/reference/karnataka_flood_grid_backtest_v1/backtest_results.json
  data/reference/karnataka_flood_grid_backtest_v1/manifest.json
"""
from __future__ import annotations

import calendar
import hashlib
import json
import math
import sys
import time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.flood_grid import METHOD_VERSION, load_static_cells, score_flood_cell  # noqa: E402
from app.regional_thresholds import load_zone_thresholds  # noqa: E402

GRD_DIR = ROOT / "data" / "tmp" / "imd_rain_025"
OUT_DIR = ROOT / "data" / "reference" / "karnataka_flood_grid_backtest_v1"
CACHE_DIR = ROOT / "data" / "tmp" / "flood_grid_backtest_v1"
FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"
HEADERS = {"User-Agent": "FloodPulse-Karnataka/1.0 (student flood-risk prototype)"}

NLAT, NLON = 129, 135
LAT0, LON0, STEP = 6.5, 66.5, 0.25

# Exact pre-patch flood_grid_v1 results (commit df49301) kept for side-by-side comparison.
PRE_PATCH_V1 = {
    "kodagu_2018": {
        "affected_cells": 15,
        "unaffected_cells": 241,
        "hits_high_or_severe": 4,
        "hit_rate": 0.2667,
        "false_positives_high_or_severe": 15,
        "false_positive_rate": 0.0622,
        "baseline_hits_high_or_severe": 1,
        "baseline_hit_rate": 0.0667,
        "baseline_fp_high_or_severe": 1,
        "baseline_fp_rate": 0.0041,
    },
    "north_karnataka_2019": {
        "affected_cells": 58,
        "unaffected_cells": 198,
        "hits_high_or_severe": 10,
        "hit_rate": 0.1724,
        "false_positives_high_or_severe": 61,
        "false_positive_rate": 0.3081,
        "baseline_hits_high_or_severe": 6,
        "baseline_hit_rate": 0.1034,
        "baseline_fp_high_or_severe": 28,
        "baseline_fp_rate": 0.1414,
        "downstream_four_districts_hits": 0,
        "downstream_four_districts_cells": 40,
    },
    "bengaluru_2022": {
        "affected_cells": 3,
        "unaffected_cells": 253,
        "hits_high_or_severe": 2,
        "hit_rate": 0.6667,
        "false_positives_high_or_severe": 3,
        "false_positive_rate": 0.0119,
        "baseline_hits_high_or_severe": 0,
        "baseline_hit_rate": 0.0,
        "baseline_fp_high_or_severe": 0,
        "baseline_fp_rate": 0.0,
    },
}

EVENTS = [
    {
        "id": "kodagu_2018",
        "name": "Aug 2018 Kodagu & Hassan",
        "event_date": "2018-08-16",
        "affected_districts": ["Kodagu", "Hassan"],
        "source": "SANDRP / KSNDMC documented August 2018 floods",
    },
    {
        "id": "north_karnataka_2019",
        "name": "Aug 2019 North Karnataka",
        "event_date": "2019-08-08",
        "affected_districts": ["Belagavi", "Bagalkot", "Yadgir", "Raichur", "Kalaburagi"],
        "source": "SANDRP / CWC documented August 2019 Krishna basin floods",
    },
    {
        "id": "bengaluru_2022",
        "name": "Sep 2022 Bengaluru Urban",
        "event_date": "2022-09-05",
        "affected_districts": ["Bengaluru Urban"],
        "source": "KSNDMC / media documented September 2022 Bengaluru floods",
    },
]


def load_imd_year(year: int) -> np.ndarray:
    ndays = 366 if calendar.isleap(year) else 365
    path = GRD_DIR / f"rf25_{year}.grd"
    return np.fromfile(path, dtype="<f4").reshape(ndays, NLAT, NLON)


def interp_rain_window(arr: np.ndarray, lat: float, lon: float, idx: int, window_mode: str = "forward") -> tuple[float | None, float | None, float | None]:
    fi = (lat - LAT0) / STEP
    fj = (lon - LON0) / STEP
    i0, j0 = int(math.floor(fi)), int(math.floor(fj))
    ty, tx = fi - i0, fj - j0
    if window_mode == "forward":
        s72, e72 = idx, idx + 3
    else:
        s72, e72 = idx - 1, idx + 2

    r24_acc, r72_acc, r5_acc, w_acc = 0.0, 0.0, 0.0, 0.0
    for di, wy in ((0, 1.0 - ty), (1, ty)):
        for dj, wx in ((0, 1.0 - tx), (1, tx)):
            w = wx * wy
            if w <= 0:
                continue
            seg = arr[idx - 5 : max(idx + 1, e72), i0 + di, j0 + dj]
            if seg.size == 0 or not np.all(np.isfinite(seg) & (seg > -900.0) & (seg >= 0.0)):
                continue
            r24_acc += float(arr[idx, i0 + di, j0 + dj]) * w
            r72_acc += float(arr[s72:e72, i0 + di, j0 + dj].sum()) * w
            r5_acc += float(arr[idx - 5 : idx, i0 + di, j0 + dj].sum()) * w
            w_acc += w
    if w_acc <= 0.0:
        return None, None, None
    return r24_acc / w_acc, r72_acc / w_acc, r5_acc / w_acc


def fetch_historical_glofas(cells: tuple[dict, ...], event_date: str) -> dict[str, float | None]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / f"glofas_{event_date}.json"
    if cache_path.is_file():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    glofas_cells = [c for c in cells if c.get("has_glofas_cell") and c.get("glofas_cell")]
    unique_coords = sorted({(c["glofas_cell"]["query_lat"], c["glofas_cell"]["query_lon"]) for c in glofas_cells})
    results: dict[str, float | None] = {}
    with httpx.Client(follow_redirects=False) as client:
        for i in range(0, len(unique_coords), 20):
            chunk = unique_coords[i : i + 20]
            for attempt in range(4):
                try:
                    resp = client.get(
                        FLOOD_URL,
                        params={
                            "latitude": ",".join(f"{lat:.3f}" for lat, _ in chunk),
                            "longitude": ",".join(f"{lon:.3f}" for _, lon in chunk),
                            "daily": "river_discharge",
                            "start_date": event_date,
                            "end_date": event_date,
                            "timezone": "GMT",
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
                        time.sleep(max(retry_after, 15.0 * (attempt + 1)))
                        continue
                    resp.raise_for_status()
                    payload = resp.json()
                    rows = payload if isinstance(payload, list) else [payload]
                    if len(rows) != len(chunk):
                        raise ValueError(f"GloFAS count mismatch: {len(rows)} != {len(chunk)}")
                    for coord, row in zip(chunk, rows):
                        key = f"{coord[0]:.3f}_{coord[1]:.3f}"
                        vals = (row.get("daily") or {}).get("river_discharge") or [None]
                        results[key] = None if vals[0] is None else float(vals[0])
                    break
                except Exception:
                    if attempt == 3:
                        raise
                    time.sleep(2.0 * (attempt + 1))
            if i + 20 < len(unique_coords):
                time.sleep(0.5)
    cache_path.write_text(json.dumps(results), encoding="utf-8")
    return results


def evaluate_event(event: dict, cells: tuple[dict, ...], thresholds, glofas_q: dict[str, float | None], window_mode: str = "forward") -> dict:
    dt = date.fromisoformat(event["event_date"])
    arr = load_imd_year(dt.year)
    idx = (dt - date(dt.year, 1, 1)).days
    affected_set = set(event["affected_districts"])

    def run_variant(rainfall_only: bool) -> dict:
        aff_bands: Counter[str] = Counter()
        unaff_bands: Counter[str] = Counter()
        outside_flagged_by_dist: Counter[str] = Counter()
        per_dist: dict[str, dict] = {}
        aff_hits = 0
        unaff_fp = 0
        aff_total = 0
        unaff_total = 0
        cell_details = []

        for c in cells:
            r24, r72, r5 = interp_rain_window(arr, c["lat"], c["lon"], idx, window_mode=window_mode)
            q = None
            glofas_avail = False
            if c.get("has_glofas_cell") and c.get("glofas_cell"):
                g = c["glofas_cell"]
                q = glofas_q.get(f"{g['query_lat']:.3f}_{g['query_lon']:.3f}")
                if q is not None:
                    glofas_avail = True

            res = score_flood_cell(
                c,
                day=1,
                rain_24h_mm=r24,
                rain_72h_mm=r72,
                rain_5d_mm=r5,
                glofas_discharge_m3s=q,
                glofas_available=glofas_avail,
                approved_reports_in_cell=0,
                thresholds=thresholds,
                rainfall_only=rainfall_only,
            )
            is_affected = c["district"] in affected_set
            lvl = res["level"]
            is_flagged = lvl in ("High", "Severe")
            if is_affected:
                aff_total += 1
                aff_bands[lvl] += 1
                entry = per_dist.setdefault(c["district"], {"cells": 0, "hits_high_or_severe": 0, "bands": Counter()})
                entry["cells"] += 1
                entry["bands"][lvl] += 1
                if is_flagged:
                    aff_hits += 1
                    entry["hits_high_or_severe"] += 1
            else:
                unaff_total += 1
                unaff_bands[lvl] += 1
                if is_flagged:
                    unaff_fp += 1
                    outside_flagged_by_dist[c["district"]] += 1
            if is_affected and window_mode == "forward" and not rainfall_only:
                cell_details.append({
                    "cell_id": c["cell_id"],
                    "district": c["district"],
                    "zone": c["zone"],
                    "score": res["score"],
                    "level": lvl,
                    "terms": res["terms"],
                    "river_confidence": res["river_confidence"],
                    "rain_24h_mm": None if r24 is None else round(r24, 1),
                    "rain_72h_mm": None if r72 is None else round(r72, 1),
                    "rain_5d_mm": None if r5 is None else round(r5, 1),
                })

        per_dist_clean = {
            d: {
                "cells": info["cells"],
                "hits_high_or_severe": info["hits_high_or_severe"],
                "bands": dict(sorted(info["bands"].items())),
            }
            for d, info in sorted(per_dist.items())
        }

        return {
            "affected_cells": aff_total,
            "unaffected_cells": unaff_total,
            "hits_high_or_severe": aff_hits,
            "hit_rate": round(aff_hits / aff_total, 4) if aff_total else 0.0,
            "false_positives_high_or_severe": unaff_fp,
            "false_positive_rate": round(unaff_fp / unaff_total, 4) if unaff_total else 0.0,
            "outside_mask_label": "not_verified_as_true_negatives",
            "outside_mask_flagged_by_district": dict(outside_flagged_by_dist.most_common()),
            "per_district_affected": per_dist_clean,
            "band_counts_affected": dict(sorted(aff_bands.items())),
            "band_counts_unaffected": dict(sorted(unaff_bands.items())),
            **({"affected_cell_details": cell_details} if cell_details else {}),
        }

    full_res = run_variant(rainfall_only=False)
    base_res = run_variant(rainfall_only=True)
    v1_ref = PRE_PATCH_V1[event["id"]]
    return {
        **event,
        "window_mode": window_mode,
        "pre_patch_v1": v1_ref,
        "full_index": full_res,
        "rainfall_only_baseline": base_res,
        "delta_hit_rate": round(full_res["hit_rate"] - base_res["hit_rate"], 4),
        "delta_false_positive_rate": round(full_res["false_positive_rate"] - base_res["false_positive_rate"], 4),
        "v2_vs_v1_delta": {
            "delta_hits": full_res["hits_high_or_severe"] - v1_ref["hits_high_or_severe"],
            "delta_hit_rate": round(full_res["hit_rate"] - v1_ref["hit_rate"], 4),
            "delta_false_positives": full_res["false_positives_high_or_severe"] - v1_ref["false_positives_high_or_severe"],
            "delta_false_positive_rate": round(full_res["false_positive_rate"] - v1_ref["false_positive_rate"], 4),
        },
    }


def main() -> int:
    cells = load_static_cells()
    thresholds = load_zone_thresholds()
    primary_results = []
    centered_results = []

    for event in EVENTS:
        glofas_q = fetch_historical_glofas(cells, event["event_date"])
        res_fwd = evaluate_event(event, cells, thresholds, glofas_q, window_mode="forward")
        res_ctr = evaluate_event(event, cells, thresholds, glofas_q, window_mode="centered_t_minus_1_to_plus_1")
        primary_results.append(res_fwd)
        centered_results.append({
            "id": event["id"],
            "event_date": event["event_date"],
            "full_index": {k: v for k, v in res_ctr["full_index"].items() if k != "affected_cell_details"},
            "rainfall_only_baseline": {k: v for k, v in res_ctr["rainfall_only_baseline"].items() if k != "affected_cell_details"},
            "delta_hit_rate": res_ctr["delta_hit_rate"],
        })
        f, b, v1 = res_fwd["full_index"], res_fwd["rainfall_only_baseline"], res_fwd["pre_patch_v1"]
        dv = res_fwd["v2_vs_v1_delta"]
        print(
            f"[{event['id']}] {event['event_date']} | aff={f['affected_cells']} unaff={f['unaffected_cells']} | "
            f"v1={v1['hits_high_or_severe']}/{v1['affected_cells']} ({v1['hit_rate']:.1%}, fp {v1['false_positives_high_or_severe']}/{v1['unaffected_cells']}) -> "
            f"v2={f['hits_high_or_severe']}/{f['affected_cells']} ({f['hit_rate']:.1%}, fp {f['false_positives_high_or_severe']}/{f['unaffected_cells']}) "
            f"[d_hit={dv['delta_hit_rate']:+.1%}, d_fp={dv['delta_false_positive_rate']:+.1%}] | "
            f"RAIN-ONLY={b['hits_high_or_severe']}/{b['affected_cells']} ({b['hit_rate']:.1%})"
        )
        print("  per-district:", {d: f"{v['hits_high_or_severe']}/{v['cells']}" for d, v in f["per_district_affected"].items()})

    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc = {
        "version": "karnataka_flood_grid_backtest_v1",
        "built_at": built_at,
        "method_version": METHOD_VERSION,
        "cell_count": len(cells),
        "primary_window": "day_t_rain_24h, t..t+2_rain_72h (perfect-prognosis forward), t-5..t-1_rain_5d",
        "outside_mask_note": (
            "Flagged cells outside each event's affected-district list are not verified as true negatives "
            "(other districts may also have experienced unrecorded or separate flooding on the same date)."
        ),
        "glofas_note": (
            "Open-Meteo returns null for ensemble member columns on historical reanalysis dates. "
            "Consolidated deterministic river_discharge Q is compared directly against rl5, rl2, and 0.9*rl2 "
            "(V=5 if Q>rl5, V=4 if Q>rl2, V=3 if Q>=0.9*rl2, V=2 otherwise on GloFAS cells). "
            "This makes V coarser than a 50-member ensemble spread."
        ),
        "events": primary_results,
        "supplementary_centered_window": centered_results,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "backtest_results.json"
    raw = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    out_path.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()

    manifest = {
        "version": "karnataka_flood_grid_backtest_v1",
        "method_version": METHOD_VERSION,
        "built_at": built_at,
        "event_count": len(primary_results),
        "cell_count": len(cells),
        "sources": {
            "rainfall": "IMD Pune 0.25° daily gridded rainfall (local data/tmp/imd_rain_025/rf25_{year}.grd)",
            "river": "Open-Meteo Flood API (Copernicus GloFAS v4 deterministic reanalysis)",
            "static_grid": "data/reference/karnataka_flood_grid_static_v1/cells.json",
        },
        "files": {
            "backtest_results.json": {"bytes": len(raw), "sha256": sha},
        },
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(raw)} bytes, sha256={sha[:12]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
