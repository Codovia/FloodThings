"""Reproducible comparison tables for regional rainfall thresholds and terrain shape.

Reads data/reference/karnataka_rain_climatology_v1/climatology.json and (when present)
data/tmp/imd_rain_025/rf25_2019.grd to print:
1. Acceptance check (climate-zone rl2_1d gradient + Agumbe > Udupi > Kalaburagi rl5_1d/rl2_5d; 256/256 grid cells).
2. Local regime and threshold table for 8 representative Karnataka places.
3. Same-rain scenarios (60, 100, 150, 200 mm in 24 h): rain-only grid and point (rainfall + GLO-90 terrain), old vs new.
4. 2019 IMD 1-day max check per place, scored old vs new.

Run: backend/.venv/bin/python -B scripts/compare_regional_thresholds.py
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

from app.regional_thresholds import RainClimatology, rain5d_thresholds, rain24_thresholds, terrain_metrics
from app.risk import assess, load_boundary, statewide_grid

# Representative places and their Copernicus GLO-90 3x3 elevation stencils (±0.01°, rows N->S, cols W->E).
PLACES = [
    ('Agumbe', 13.50, 75.09, [628, 654, 646, 538, 658, 666, 335, 485, 812]),
    ('Udupi', 13.34, 74.74, [10, 5, 8, 20, 27, 22, 5, 17, 36]),
    ('Mangaluru', 12.87, 74.88, [12, 8, 15, 3, 23, 51, 3, 27, 12]),
    ('Madikeri', 12.42, 75.74, [1123, 1141, 1199, 1138, 1153, 1205, 976, 994, 1121]),
    ('Bengaluru', 12.97, 77.59, [916, 924, 930, 919, 914, 917, 894, 898, 901]),
    ('Belagavi', 15.85, 74.50, [797, 768, 762, 768, 782, 753, 776, 753, 752]),
    ('Ballari', 15.14, 76.92, [579, 464, 452, 454, 454, 452, 455, 452, 447]),
    ('Kalaburagi', 17.33, 76.83, [478, 472, 480, 469, 456, 460, 466, 462, 444]),
]
SCENARIOS_24H = (60.0, 100.0, 150.0, 200.0)
GRD_2019 = ROOT / 'data/tmp/imd_rain_025/rf25_2019.grd'


def old_point_score(rain, elev_m):
    """Previous uniform scoring: IMD 24h + 50/150 5d + 1 pt if elevation < 10 m."""
    base = assess(rain, point_detail=False, local=None)['flood']['score']
    score = base + (1 if elev_m < 10.0 else 0)
    lvl = 'severe' if score >= 6 else 'high' if score >= 4 else 'moderate' if score >= 2 else 'low'
    return score, lvl


def main():
    clim = RainClimatology.load()
    cells = statewide_grid(load_boundary())
    missing = [c for c in cells if clim.at(c['latitude'], c['longitude']) is None]
    print(f'Statewide grid coverage: {len(cells) - len(missing)}/{len(cells)} cells non-None')
    assert not missing, f'Missing climatology at {missing[:3]}'

    by_name = {}
    terr_by_name = {}
    print('\n### 1. Local Climatology & Terrain (1995-2024 IMD 0.25° + Copernicus GLO-90 3x3)\n')
    print('| Place | Lat, Lon | Regime | Mean annual (mm) | rl2_1d / rl5_1d | rl2_5d | 24h thresholds (t1/t2/t3/t4 mm) | 5d thresholds (p1/p2 mm) | Terrain (elev, slope, TPI -> pts) |')
    print('|---|---|---|---:|---|---|---|---|:---|')
    for name, lat, lon, z in PLACES:
        loc = clim.at(lat, lon)
        assert loc is not None, f'No climatology for {name}'
        by_name[name] = loc
        tm = terrain_metrics(z, lat)
        terr_by_name[name] = tm
        t = rain24_thresholds(loc)
        p = rain5d_thresholds(loc)
        print(f"| {name} | {lat:.2f}, {lon:.2f} | {loc['regime']} | {loc['mean_annual_mm']:.1f} | "
              f"{loc['rl2_1d']:.1f} / {loc['rl5_1d']:.1f} | {loc['rl2_5d']:.1f} | "
              f"{t[0]:.1f} / {t[1]:.1f} / {t[2]:.1f} / {t[3]:.1f} | {p[0]:.1f} / {p[1]:.1f} | "
              f"{tm['elevation_m']:.0f} m, {tm['slope_deg']:.1f}°, {tm['tpi_m']:+.1f} m -> {tm['points']:+d} |")

    assert (min(by_name['Agumbe']['rl2_1d'], by_name['Udupi']['rl2_1d'])
            > by_name['Madikeri']['rl2_1d']
            > by_name['Bengaluru']['rl2_1d']
            > by_name['Kalaburagi']['rl2_1d']
            > by_name['Ballari']['rl2_1d']), 'Climate-zone rl2_1d ordering failed'
    assert by_name['Agumbe']['rl5_1d'] > by_name['Udupi']['rl5_1d'] > by_name['Kalaburagi']['rl5_1d']
    assert by_name['Agumbe']['rl2_5d'] > by_name['Udupi']['rl2_5d'] > by_name['Kalaburagi']['rl2_5d']
    print('\nOrdering check PASSED: very-wet belt (Agumbe/Udupi) > Madikeri > Bengaluru > Kalaburagi > Ballari')

    print('\n### 2. Same-Rain Scenarios — Rainfall + Terrain Flood Score (past5d_mm = 1.5 x next24_mm, river/history excluded)\n')
    print('| Place | 60 mm / 90 mm 5d (Old -> New) | 100 mm / 150 mm 5d (Old -> New) | 150 mm / 225 mm 5d (Old -> New) | 200 mm / 300 mm 5d (Old -> New) |')
    print('|---|---|---|---|---|')
    for name, lat, lon, z in PLACES:
        loc = by_name[name]
        tm = terr_by_name[name]
        cols = []
        for mm in SCENARIOS_24H:
            rain = {'next24_mm': mm, 'past5d_mm': 1.5 * mm, 'peak_mmh': 0.0}
            old_s, old_l = old_point_score(rain, tm['elevation_m'])
            new = assess(rain, terrain=tm, include_river=False, local=loc)['flood']
            cols.append(f"{old_s} ({old_l}) -> {new['score']} ({new['level']})")
        print(f"| {name} | " + " | ".join(cols) + " |")

    if GRD_2019.exists():
        arr = np.fromfile(GRD_2019, dtype='<f4').reshape(365, 129, 135)
        print('\n### 3. 2019 IMD Annual 1-Day Max Check (at nearest 0.25° node, with past5d=0, rain-only grid)\n')
        print('| Place | Grid node | 2019 1-day max (mm) | Old rain-only score (level) | New rain-only score (level) |')
        print('|---|---|---:|---|---|')
        for name, lat, lon, _ in PLACES:
            i = int(round((lat - 6.5) / 0.25))
            j = int(round((lon - 66.5) / 0.25))
            col = arr[:, i, j]
            vals = np.where((col > -900) & np.isfinite(col) & (col >= 0), col, 0.0)
            max1d = float(vals.max())
            rain = {'next24_mm': max1d, 'past5d_mm': 0.0, 'peak_mmh': 0.0}
            old = assess(rain, point_detail=False, local=None)['flood']
            new = assess(rain, point_detail=False, local=by_name[name])['flood']
            print(f"| {name} | ({6.5 + 0.25 * i:.2f}, {66.5 + 0.25 * j:.2f}) | {max1d:.1f} | "
                  f"{old['score']} ({old['level']}) | {new['score']} ({new['level']}) |")
    else:
        print(f'\n(Skipping 2019 binary check: {GRD_2019} not present)')


if __name__ == '__main__':
    main()
