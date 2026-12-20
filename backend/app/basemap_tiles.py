"""Self-hosted z6-z12 Karnataka raster basemap tiles rendered from local CC BY 4.0 / ODbL / CC BY 2.5 IN vectors."""
from collections import OrderedDict
import io
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
DISTRICTS_FILE = ROOT / 'data/reference/karnataka_districts_adm2_v1/districts.geojson'
STATE_FILE = ROOT / 'frontend/src/data/karnatakaHomeBoundary.json'
RIVERS_FILE = ROOT / 'data/reference/karnataka_river_points_v1/points.json'

MIN_ZOOM = 6
MAX_ZOOM = 12
TILE_SIZE = 256
MAX_MEM_TILES = 256

BG_COLOR = (220, 232, 239)
LAND_COLOR = (243, 239, 230)
DISTRICT_BORDER = (159, 179, 174)
STATE_BORDER = (53, 96, 90)
RIVER_COLOR = (75, 121, 161)

_MEM_CACHE: OrderedDict[tuple[int, int, int], bytes] = OrderedDict()
_VECTORS: dict | None = None

router = APIRouter(tags=['basemap'])


def _extract_rings(geometry):
    kind = geometry.get('type')
    polys = [geometry['coordinates']] if kind == 'Polygon' else geometry['coordinates']
    rings = []
    for poly in polys:
        outer = poly[0]
        xs = [c[0] for c in outer]
        ys = [c[1] for c in outer]
        rings.append((outer, (min(xs), min(ys), max(xs), max(ys))))
    return rings


def _load_vectors():
    global _VECTORS
    if _VECTORS is not None:
        return _VECTORS
    districts = []
    if DISTRICTS_FILE.exists():
        data = json.loads(DISTRICTS_FILE.read_text(encoding='utf-8'))
        for feat in data.get('features', []):
            districts.extend(_extract_rings(feat['geometry']))
    state = []
    if STATE_FILE.exists():
        data = json.loads(STATE_FILE.read_text(encoding='utf-8'))
        state.extend(_extract_rings(data['geometry']))
    rivers = []
    if RIVERS_FILE.exists():
        data = json.loads(RIVERS_FILE.read_text(encoding='utf-8'))
        for pt in data.get('points', []):
            if pt.get('accepted') and pt.get('latitude') is not None and pt.get('longitude') is not None:
                rivers.append((float(pt['longitude']), float(pt['latitude'])))
    _VECTORS = {'districts': districts, 'state': state, 'rivers': rivers}
    return _VECTORS


def _tile_lon_lat_bounds(z: int, x: int, y: int):
    n = 2 ** z
    min_lon = x / n * 360.0 - 180.0
    max_lon = (x + 1) / n * 360.0 - 180.0
    max_lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    min_lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * (y + 1) / n))))
    return min_lon, min_lat, max_lon, max_lat


def _project(lon: float, lat: float, n: int, x: int, y: int):
    px = ((lon + 180.0) / 360.0 * n - x) * TILE_SIZE
    lat_rad = math.radians(max(-85.0511, min(85.0511, lat)))
    merc_y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    py = (merc_y - y) * TILE_SIZE
    return px, py


def _intersects(b1, b2):
    return not (b1[2] < b2[0] or b1[0] > b2[2] or b1[3] < b2[1] or b1[1] > b2[3])


def render_tile(z: int, x: int, y: int) -> bytes:
    vectors = _load_vectors()
    n = 2 ** z
    tb = _tile_lon_lat_bounds(z, x, y)
    img = Image.new('RGB', (TILE_SIZE, TILE_SIZE), BG_COLOR)
    draw = ImageDraw.Draw(img)

    for ring, bbox in vectors['districts']:
        if not _intersects(bbox, tb):
            continue
        pts = [_project(lon, lat, n, x, y) for lon, lat in ring]
        if len(pts) >= 3:
            draw.polygon(pts, fill=LAND_COLOR, outline=DISTRICT_BORDER)

    for ring, bbox in vectors['state']:
        if not _intersects(bbox, tb):
            continue
        pts = [_project(lon, lat, n, x, y) for lon, lat in ring]
        if len(pts) >= 2:
            draw.line(pts, fill=STATE_BORDER, width=2)

    if z >= 7:
        for lon, lat in vectors['rivers']:
            if tb[0] - 0.5 <= lon <= tb[2] + 0.5 and tb[1] - 0.5 <= lat <= tb[3] + 0.5:
                px, py = _project(lon, lat, n, x, y)
                if -4 <= px <= TILE_SIZE + 4 and -4 <= py <= TILE_SIZE + 4:
                    draw.ellipse((px - 3, py - 3, px + 3, py + 3), fill=RIVER_COLOR, outline=(255, 255, 255))

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def _disk_cache_path(z: int, x: int, y: int) -> Path | None:
    base = os.environ.get('FLOODPULSE_RISK_CACHE_DIR', '').strip()
    if not base:
        return None
    return Path(base) / 'tiles_v1' / str(z) / str(x) / f'{y}.png'


def get_tile_bytes(z: int, x: int, y: int) -> bytes:
    key = (z, x, y)
    if key in _MEM_CACHE:
        _MEM_CACHE.move_to_end(key)
        return _MEM_CACHE[key]

    disk_path = _disk_cache_path(z, x, y)
    if disk_path is not None and disk_path.exists():
        data = disk_path.read_bytes()
    else:
        data = render_tile(z, x, y)
        if disk_path is not None:
            disk_path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile('wb', dir=disk_path.parent, delete=False) as tmp:
                tmp.write(data)
                tmp_name = tmp.name
            os.replace(tmp_name, disk_path)

    _MEM_CACHE[key] = data
    if len(_MEM_CACHE) > MAX_MEM_TILES:
        _MEM_CACHE.popitem(last=False)
    return data


@router.get('/api/tiles/karnataka/{z}/{x}/{y}.png')
def karnataka_tile(z: int, x: int, y: int):
    if z < MIN_ZOOM or z > MAX_ZOOM:
        raise HTTPException(404, 'Tile zoom out of supported range (z6-z12)')
    limit = 2 ** z
    if x < 0 or x >= limit or y < 0 or y >= limit:
        raise HTTPException(404, 'Tile coordinate out of range')
    data = get_tile_bytes(z, x, y)
    return Response(content=data, media_type='image/png', headers={'Cache-Control': 'public, max-age=86400'})
