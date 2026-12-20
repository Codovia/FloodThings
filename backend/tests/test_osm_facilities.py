from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_osm_fallback_point_scope_returns_nearest_unverified_facilities():
    res = client.get('/api/shelters/osm-fallback?latitude=13.3409&longitude=74.7421')
    assert res.status_code == 200
    body = res.json()
    assert body['status'] == 'available'
    assert body['scope'] == 'point'
    assert body['unverified'] is True
    assert body['source'] == 'OpenStreetMap (ODbL 1.0)'
    assert len(body['facilities']) >= 2
    for fac in body['facilities']:
        assert fac['unverified'] is True
        assert fac['verified_shelter'] is False
        assert isinstance(fac['straight_line_km'], (int, float))
        assert fac['straight_line_km'] >= 0
        assert fac['directions_url'].startswith('https://www.google.com/maps/dir/?')


def test_osm_fallback_district_scope_omits_origin_distance():
    res = client.get('/api/shelters/osm-fallback?district_id=nic:udupi.nic.in')
    assert res.status_code == 200
    body = res.json()
    assert body['status'] == 'available'
    assert body['scope'] == 'district'
    assert body['district_id'] == 'nic:udupi.nic.in'
    assert len(body['facilities']) >= 2
    for fac in body['facilities']:
        assert fac['district_id'] == 'nic:udupi.nic.in'
        assert fac['straight_line_km'] is None
        assert fac['unverified'] is True
        assert fac['verified_shelter'] is False


def test_osm_fallback_outside_karnataka_returns_empty_not_foreign_matches():
    res = client.get('/api/shelters/osm-fallback?latitude=37.33&longitude=-121.89')
    assert res.status_code == 200
    body = res.json()
    assert body['status'] == 'available'
    assert body['scope'] == 'none'
    assert body['facilities'] == []
