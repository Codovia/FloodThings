"""Tests for self-hosted z6-z12 Karnataka raster basemap tiles."""
from io import BytesIO
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def test_karnataka_tile_renders_valid_256px_png_and_validates_bounds(monkeypatch, tmp_path_factory):
    cache_dir = tmp_path_factory.mktemp('tile_cache')
    monkeypatch.setenv('FLOODPULSE_RISK_CACHE_DIR', str(cache_dir))
    with TestClient(app) as client:
        # Zoom 7 tile covering central Karnataka (~14-16 N, 75-77 E): x=91, y=58
        res = client.get('/api/tiles/karnataka/7/91/58.png')
        assert res.status_code == 200
        assert res.headers['content-type'] == 'image/png'
        assert res.content.startswith(b'\x89PNG\r\n\x1a\n')
        img = Image.open(BytesIO(res.content))
        assert img.size == (256, 256)
        assert (cache_dir / 'tiles_v1/7/91/58.png').exists()

        assert client.get('/api/tiles/karnataka/5/22/14.png').status_code == 404
        assert client.get('/api/tiles/karnataka/13/5800/3700.png').status_code == 404
        assert client.get('/api/tiles/karnataka/7/999/58.png').status_code == 404
