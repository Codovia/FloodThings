"""Build the Karnataka 0.25-degree daily rainfall climatology from IMD Pune gridded data (1995-2024).

Downloads annual IMD 0.25-degree binary daily rainfall grids (135 lon x 129 lat x ndays float32 LE,
missing value -999) to data/tmp/imd_rain_025/, validates each file's exact byte size, and keeps
grid nodes in lat [11.0, 19.0], lon [73.5, 79.0] that have at least 25 valid years (>= 95% non-missing
days per year). For each kept node, computes mean annual rainfall and method-of-moments Gumbel return
levels for 1-day (2-, 5-, 10-year) and rolling 5-day (2-, 5-year) annual maxima, writing the derived
reference JSON to data/reference/karnataka_rain_climatology_v1/climatology.json.

Run: backend/.venv/bin/python -B scripts/build_karnataka_rain_climatology.py
"""
import calendar
import hashlib
import json
import math
import socket
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / 'data/tmp/imd_rain_025'
OUT = ROOT / 'data/reference/karnataka_rain_climatology_v1/climatology.json'
IMD_URL = 'https://www.imdpune.gov.in/cmpg/Griddata/rainfall.php'
YEARS = range(1995, 2025)
NLAT, NLON = 129, 135
LAT0, LON0, STEP = 6.5, 66.5, 0.25
LAT_RANGE = (11.0, 19.0)
LON_RANGE = (73.5, 79.0)
MIN_DAY_COVERAGE = 0.95
MIN_VALID_YEARS = 25
UA = {'User-Agent': 'FloodPulse-rain-climatology/1.0'}


def expected_bytes(year: int) -> tuple[int, int]:
    ndays = 366 if calendar.isleap(year) else 365
    return ndays, NLON * NLAT * ndays * 4


def download_year(year: int) -> tuple[Path, str, int]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f'rf25_{year}.grd'
    ndays, exp_size = expected_bytes(year)
    if path.exists() and path.stat().st_size == exp_size:
        raw = path.read_bytes()
        return path, hashlib.sha256(raw).hexdigest(), exp_size

    data = urllib.parse.urlencode({'rain': str(year)}).encode()
    last_exc = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(IMD_URL, data=data, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as resp:
                raw = resp.read()
            if len(raw) != exp_size:
                raise ValueError(f'{year}: unexpected file size {len(raw)} bytes (expected {exp_size} for {ndays} days)')
            path.write_bytes(raw)
            return path, hashlib.sha256(raw).hexdigest(), exp_size
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(5)
    raise RuntimeError(f'Failed to fetch IMD rainfall for {year}: {last_exc}') from last_exc


def gumbel(annual_maxima: list[float], years: int) -> float:
    mean = statistics.mean(annual_maxima)
    sd = statistics.stdev(annual_maxima)
    alpha = sd * math.sqrt(6) / math.pi
    mu = mean - 0.5772156649 * alpha
    return round(mu - alpha * math.log(-math.log(1 - 1 / years)), 1)


def _ipv4_getaddrinfo(orig):
    def wrapped(host, port, family=0, type=0, proto=0, flags=0):
        res = orig(host, port, family, type, proto, flags)
        v4 = [r for r in res if r[0] == socket.AF_INET]
        return v4 or res
    return wrapped


def main():
    socket.getaddrinfo = _ipv4_getaddrinfo(socket.getaddrinfo)
    lat_idx = [i for i in range(NLAT) if LAT_RANGE[0] <= LAT0 + STEP * i <= LAT_RANGE[1]]
    lon_idx = [j for j in range(NLON) if LON_RANGE[0] <= LON0 + STEP * j <= LON_RANGE[1]]

    # Per (i, j): list of (annual_total, max_1d, max_5d)
    series: dict[tuple[int, int], list[tuple[float, float, float]]] = {(i, j): [] for i in lat_idx for j in lon_idx}
    raw_files: dict[str, dict[str, object]] = {}

    for idx, year in enumerate(YEARS):
        path, sha, size = download_year(year)
        ndays, _ = expected_bytes(year)
        raw_files[str(year)] = {'sha256': sha, 'bytes': size}
        arr = np.fromfile(path, dtype='<f4').reshape(ndays, NLAT, NLON)

        for i in lat_idx:
            for j in lon_idx:
                col = arr[:, i, j]
                valid = np.isfinite(col) & (col > -900.0) & (col >= 0.0)
                if int(valid.sum()) < math.ceil(MIN_DAY_COVERAGE * ndays):
                    continue
                vals = np.where(valid, col.astype(np.float64), 0.0)
                total = float(vals.sum())
                max1d = float(vals.max())
                max5d = float(np.convolve(vals, np.ones(5, dtype=np.float64), mode='valid').max())
                series[(i, j)].append((total, max1d, max5d))

        print(f'[{idx + 1}/{len(list(YEARS))}] {year}: {size} bytes sha256={sha[:12]}...', flush=True)
        if idx < len(list(YEARS)) - 1:
            time.sleep(2)

    nodes = []
    for i in lat_idx:
        lat = round(LAT0 + STEP * i, 2)
        for j in lon_idx:
            lon = round(LON0 + STEP * j, 2)
            rows = series[(i, j)]
            if len(rows) < MIN_VALID_YEARS:
                continue
            totals = [r[0] for r in rows]
            max1ds = [r[1] for r in rows]
            max5ds = [r[2] for r in rows]
            node = {
                'latitude': lat,
                'longitude': lon,
                'valid_years': len(rows),
                'mean_annual_mm': round(statistics.mean(totals), 1),
                'rl2_1d': gumbel(max1ds, 2),
                'rl5_1d': gumbel(max1ds, 5),
                'rl10_1d': gumbel(max1ds, 10),
                'rl2_5d': gumbel(max5ds, 2),
                'rl5_5d': gumbel(max5ds, 5),
            }
            assert 0 < node['rl2_1d'] < node['rl5_1d'] < node['rl10_1d'], f'Out-of-order 1d levels at {lat},{lon}: {node}'
            assert 0 < node['rl2_5d'] < node['rl5_5d'], f'Out-of-order 5d levels at {lat},{lon}: {node}'
            nodes.append(node)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        'version': 'karnataka_rain_climatology_v1',
        'built_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'source': {
            'name': 'IMD Pune 0.25° daily gridded rainfall',
            'url': 'https://www.imdpune.gov.in/cmpg/Griddata/Rainfall_25_Bin.html',
            'citation': 'Pai D.S. et al. (2014), Mausam 65(1):1–18',
            'note': 'Gauge-based gridded rainfall; raw files not redistributed',
        },
        'years': [min(YEARS), max(YEARS)],
        'grid': {'lat0': LAT0, 'lon0': LON0, 'step': STEP},
        'method': (__doc__ or '').strip(),
        'raw_files': raw_files,
        'nodes': nodes,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n')
    print(f'wrote {OUT} with {len(nodes)} nodes', flush=True)


if __name__ == '__main__':
    main()
