"""Regional rainfall climatology thresholds and local terrain shape metrics for Karnataka.

Pure calculation module (no network calls). Loads the versioned IMD 0.25-degree daily
rainfall climatology (1995-2024) and computes local return-level rainfall thresholds via
bilinear interpolation, plus Horn slope and Topographic Position Index (TPI) from a 3x3
Copernicus GLO-90 elevation stencil.
"""
import json
import math
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / 'data/reference/karnataka_rain_climatology_v1/climatology.json'
VERSION = 'karnataka_rain_climatology_v1'
INTERP_FIELDS = ('mean_annual_mm', 'rl2_1d', 'rl5_1d', 'rl10_1d', 'rl2_5d', 'rl5_5d')


def rain_regime(mean_annual_mm: float) -> str:
    if mean_annual_mm >= 3000:
        return 'very wet (Western Ghats / coast)'
    if mean_annual_mm >= 1500:
        return 'wet (Malnad / coast)'
    if mean_annual_mm >= 800:
        return 'moderate'
    return 'dry interior'


def _on_grid(value: float, origin: float, step: float) -> bool:
    idx = (value - origin) / step
    return abs(idx - round(idx)) < 1e-6


class RainClimatology:
    def __init__(self, nodes, lat0=6.5, lon0=66.5, step=0.25, years=(1995, 2024)):
        self.lat0 = float(lat0)
        self.lon0 = float(lon0)
        self.step = float(step)
        self.years = tuple(years)
        self._nodes = {}
        for node in nodes:
            lat = float(node['latitude'])
            lon = float(node['longitude'])
            if not (_on_grid(lat, self.lat0, self.step) and _on_grid(lon, self.lon0, self.step)):
                raise ValueError(f'Node ({lat}, {lon}) does not lie on grid ({self.lat0}, {self.lon0}, {self.step})')
            if node['valid_years'] <= 0 or node['mean_annual_mm'] <= 0:
                raise ValueError(f'Invalid positive statistics at ({lat}, {lon})')
            if not (0 < node['rl2_1d'] < node['rl5_1d'] < node['rl10_1d']):
                raise ValueError(f'Out-of-order 1-day return levels at ({lat}, {lon})')
            if not (0 < node['rl2_5d'] < node['rl5_5d']):
                raise ValueError(f'Out-of-order 5-day return levels at ({lat}, {lon})')
            key = (round((lat - self.lat0) / self.step), round((lon - self.lon0) / self.step))
            self._nodes[key] = {k: float(node[k]) for k in INTERP_FIELDS}

    @classmethod
    def empty(cls):
        return cls([])

    @classmethod
    def load(cls, path=DEFAULT_PATH):
        data = json.loads(Path(path).read_text())
        if data.get('version') != VERSION:
            raise ValueError(f"Unexpected climatology version: {data.get('version')!r}")
        grid = data.get('grid') or {}
        if grid.get('lat0') != 6.5 or grid.get('lon0') != 66.5 or grid.get('step') != 0.25:
            raise ValueError(f'Unexpected grid specification: {grid!r}')
        years = data.get('years')
        if not isinstance(years, list) or len(years) != 2 or not all(isinstance(y, int) for y in years):
            raise ValueError(f'Invalid years metadata: {years!r}')
        nodes = data.get('nodes')
        if not isinstance(nodes, list) or not nodes:
            raise ValueError('Climatology has no nodes')
        return cls(nodes, lat0=grid['lat0'], lon0=grid['lon0'], step=grid['step'], years=years)

    def at(self, latitude: float, longitude: float):
        if not self._nodes:
            return None
        fi = (latitude - self.lat0) / self.step
        fj = (longitude - self.lon0) / self.step
        i0 = math.floor(fi)
        j0 = math.floor(fj)
        ty = fi - i0
        tx = fj - j0
        corners = (
            ((i0, j0), (1.0 - ty) * (1.0 - tx)),
            ((i0, j0 + 1), (1.0 - ty) * tx),
            ((i0 + 1, j0), ty * (1.0 - tx)),
            ((i0 + 1, j0 + 1), ty * tx),
        )
        weighted = [(self._nodes[key], w) for key, w in corners if key in self._nodes and w > 0.0]
        total_w = sum(w for _, w in weighted)
        if total_w <= 0.0:
            return None
        out = {
            field: round(sum(node[field] * w for node, w in weighted) / total_w, 1)
            for field in INTERP_FIELDS
        }
        out['regime'] = rain_regime(out['mean_annual_mm'])
        out['source_years'] = list(self.years)
        return out


def rain24_thresholds(local: dict) -> tuple[float, float, float, float]:
    rl2 = local['rl2_1d']
    rl5 = local['rl5_1d']
    t1 = max(15.6, 0.25 * rl2)
    t2 = max(35.0, 0.5 * rl2, t1)
    t3 = max(50.0, rl2, t2)
    t4 = max(64.5, rl5, t3)
    return t1, t2, t3, t4


def rain5d_thresholds(local: dict) -> tuple[float, float]:
    rl2_5d = local['rl2_5d']
    p1 = max(50.0, 0.5 * rl2_5d)
    p2 = max(100.0, rl2_5d, p1)
    return p1, p2


def terrain_metrics(z, latitude: float):
    """Compute Horn slope, Topographic Position Index (TPI) and flood/drainage shape flags.

    z must contain 9 elevations in row-major order:
      rows north -> south (lat+0.01, lat, lat-0.01)
      cols west  -> east  (lon-0.01, lon, lon+0.01)
    """
    if z is None or len(z) != 9 or any(v is None or not math.isfinite(v) for v in z):
        return None
    vals = [float(v) for v in z]
    a, b, c, d, e, f, g, h, i = vals
    cos_lat = max(1e-6, math.cos(math.radians(latitude)))
    dx = 0.01 * 111320.0 * cos_lat
    dy = 0.01 * 110574.0
    dzdx = ((c + 2.0 * f + i) - (a + 2.0 * d + g)) / (8.0 * dx)
    dzdy = ((g + 2.0 * h + i) - (a + 2.0 * b + c)) / (8.0 * dy)
    slope_deg = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
    tpi_m = e - (a + b + c + d + f + g + h + i) / 8.0
    coastal_lowland = (e < 10.0 or (e < 30.0 and min(vals) < 10.0)) and slope_deg < 2.0
    hollow = tpi_m <= -5.0 and slope_deg < 3.0
    steep = slope_deg >= 5.0
    points = -1 if (steep and not coastal_lowland and not hollow) else int(coastal_lowland) + int(hollow)
    return {
        'elevation_m': round(e, 1),
        'slope_deg': round(slope_deg, 1),
        'tpi_m': round(tpi_m, 1),
        'coastal_lowland': coastal_lowland,
        'hollow': hollow,
        'steep': steep,
        'points': points,
    }
