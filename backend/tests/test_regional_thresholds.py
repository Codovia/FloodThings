import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest

from app.regional_thresholds import RainClimatology, rain5d_thresholds, rain24_thresholds, terrain_metrics
from app.risk import RiskService, assess, load_boundary, statewide_grid

NOW = datetime(2026, 10, 16, 6, 30, tzinfo=timezone.utc)
HOUR = 3600

FIXTURE_NODES = [
    {'latitude': 13.0, 'longitude': 75.0, 'valid_years': 30, 'mean_annual_mm': 4000.0,
     'rl2_1d': 180.0, 'rl5_1d': 260.0, 'rl10_1d': 320.0, 'rl2_5d': 480.0, 'rl5_5d': 650.0},
    {'latitude': 13.0, 'longitude': 75.25, 'valid_years': 30, 'mean_annual_mm': 2000.0,
     'rl2_1d': 100.0, 'rl5_1d': 140.0, 'rl10_1d': 170.0, 'rl2_5d': 260.0, 'rl5_5d': 350.0},
    {'latitude': 13.25, 'longitude': 75.0, 'valid_years': 30, 'mean_annual_mm': 3200.0,
     'rl2_1d': 140.0, 'rl5_1d': 200.0, 'rl10_1d': 240.0, 'rl2_5d': 380.0, 'rl5_5d': 510.0},
    {'latitude': 13.25, 'longitude': 75.25, 'valid_years': 30, 'mean_annual_mm': 1200.0,
     'rl2_1d': 80.0, 'rl5_1d': 120.0, 'rl10_1d': 150.0, 'rl2_5d': 200.0, 'rl5_5d': 270.0},
]


def test_climatology_interpolation_and_missing_corners():
    clim = RainClimatology(FIXTURE_NODES)
    exact = clim.at(13.0, 75.0)
    assert exact['rl2_1d'] == 180.0 and exact['regime'] == 'very wet (Western Ghats / coast)'
    mid = clim.at(13.125, 75.125)
    assert mid['mean_annual_mm'] == pytest.approx(2600.0)
    assert mid['rl2_1d'] == pytest.approx(125.0)
    assert mid['regime'] == 'wet (Malnad / coast)' and mid['source_years'] == [1995, 2024]

    # Drop top-right corner (13.25, 75.25): weights renormalise over remaining 3 corners.
    partial = RainClimatology(FIXTURE_NODES[:3])
    p_mid = partial.at(13.125, 75.125)
    assert p_mid['rl2_1d'] == pytest.approx((180.0 + 100.0 + 140.0) / 3, abs=0.1)
    assert partial.at(15.0, 77.0) is None
    assert RainClimatology.empty().at(13.0, 75.0) is None


def test_climatology_loader_rejects_bad_files(tmp_path_factory):
    work = tmp_path_factory.mktemp('clim')
    base = {
        'version': 'karnataka_rain_climatology_v1',
        'years': [1995, 2024],
        'grid': {'lat0': 6.5, 'lon0': 66.5, 'step': 0.25},
        'nodes': FIXTURE_NODES,
    }
    bad_ver = work / 'bad_ver.json'
    bad_ver.write_text(json.dumps({**base, 'version': 'wrong'}))
    with pytest.raises(ValueError):
        RainClimatology.load(bad_ver)

    bad_order = work / 'bad_order.json'
    bad_node = {**FIXTURE_NODES[0], 'rl5_1d': 150.0}  # rl5 < rl2
    bad_order.write_text(json.dumps({**base, 'nodes': [bad_node]}))
    with pytest.raises(ValueError):
        RainClimatology.load(bad_order)


def test_terrain_metrics_cases():
    flat_coastal = terrain_metrics([4.0] * 9, 13.34)
    assert flat_coastal == {
        'elevation_m': 4.0, 'slope_deg': 0.0, 'tpi_m': 0.0,
        'coastal_lowland': True, 'hollow': False, 'steep': False, 'points': 1,
    }

    coastal_terrace = terrain_metrics([10, 5, 8, 20, 27, 22, 5, 17, 36], 13.34)
    assert coastal_terrace['coastal_lowland'] is True and coastal_terrace['points'] == 1

    flat_plateau = terrain_metrics([900.0] * 9, 13.0)
    assert flat_plateau['coastal_lowland'] is False and flat_plateau['hollow'] is False and flat_plateau['points'] == 0

    steep = terrain_metrics([750, 750, 750, 600, 600, 600, 450, 450, 450], 13.5)
    assert steep['steep'] is True and steep['slope_deg'] >= 5.0 and steep['points'] == -1
    calm = assess({'next24_mm': 0.0, 'past5d_mm': 0.0, 'peak_mmh': 0.0}, terrain=steep)
    assert calm['flood']['score'] == 0 and calm['flood']['level'] == 'low'
    assert calm['drainage']['score'] == 0 and calm['drainage']['level'] == 'low'

    hollow = terrain_metrics([920, 920, 920, 920, 900, 920, 920, 920, 920], 13.0)
    assert hollow['hollow'] is True and hollow['tpi_m'] == -20.0 and hollow['points'] == 1

    coastal_hollow = terrain_metrics([8, 8, 8, 8, 2, 8, 8, 8, 8], 13.34)
    assert coastal_hollow['coastal_lowland'] is True and coastal_hollow['hollow'] is True and coastal_hollow['points'] == 2

    assert terrain_metrics(None, 13.0) is None
    assert terrain_metrics([4.0] * 8, 13.0) is None
    assert terrain_metrics([4.0, None] + [4.0] * 7, 13.0) is None


def test_threshold_floors():
    arid = {'rl2_1d': 40.0, 'rl5_1d': 58.0, 'rl2_5d': 80.0}
    assert rain24_thresholds(arid) == (15.6, 35.0, 50.0, 64.5)
    assert rain5d_thresholds(arid) == (50.0, 100.0)

    wet = {'rl2_1d': 220.0, 'rl5_1d': 310.0, 'rl2_5d': 520.0}
    assert rain24_thresholds(wet) == (55.0, 110.0, 220.0, 310.0)
    assert rain5d_thresholds(wet) == (260.0, 520.0)


def test_udupi_vs_agumbe_vs_kalaburagi_on_committed_climatology():
    clim = RainClimatology.load()
    agumbe = clim.at(13.50, 75.09)
    udupi = clim.at(13.34, 74.74)
    madikeri = clim.at(12.42, 75.74)
    bengaluru = clim.at(12.97, 77.59)
    kalaburagi = clim.at(17.33, 76.83)
    ballari = clim.at(15.14, 76.92)
    assert all((agumbe, udupi, madikeri, bengaluru, kalaburagi, ballari))

    # Climate-zone gradient across Karnataka: very-wet coast/Ghats > Malnad > plateau > dry interior.
    assert min(agumbe['rl2_1d'], udupi['rl2_1d']) > madikeri['rl2_1d'] > bengaluru['rl2_1d'] > kalaburagi['rl2_1d'] > ballari['rl2_1d']
    assert agumbe['rl5_1d'] > udupi['rl5_1d'] > kalaburagi['rl5_1d']
    assert agumbe['rl2_5d'] > udupi['rl2_5d'] > kalaburagi['rl2_5d']

    # Every statewide grid cell inside Karnataka gets a valid climatology.
    for cell in statewide_grid(load_boundary()):
        assert clim.at(cell['latitude'], cell['longitude']) is not None

    # Real Copernicus GLO-90 3x3 elevation stencils at Agumbe, Udupi and Kalaburagi.
    agumbe_terrain = terrain_metrics([628, 654, 646, 538, 658, 666, 335, 485, 812], 13.50)
    udupi_terrain = terrain_metrics([10, 5, 8, 20, 27, 22, 5, 17, 36], 13.34)
    kalaburagi_terrain = terrain_metrics([478, 472, 480, 469, 456, 460, 466, 462, 444], 17.33)
    assert agumbe_terrain['points'] == -1 and udupi_terrain['points'] == 1 and kalaburagi_terrain['points'] == 1

    # Routine heavy monsoon spell (100 mm / 24h, 160 mm / 5d): Agumbe stays Low, Udupi Moderate, Kalaburagi Severe.
    spell = {'next24_mm': 100.0, 'past5d_mm': 160.0, 'peak_mmh': 15.0}
    ag_100 = assess(spell, terrain=agumbe_terrain, local=agumbe)['flood']
    ud_100 = assess(spell, terrain=udupi_terrain, local=udupi)['flood']
    kl_100 = assess(spell, terrain=kalaburagi_terrain, local=kalaburagi)['flood']
    assert ag_100['level'] == 'low' and ud_100['level'] == 'moderate' and kl_100['level'] == 'severe'
    assert ag_100['score'] < ud_100['score'] < kl_100['score']

    # Larger storm (150 mm / 24h, 300 mm / 5d): wet-belt rain points < interior rain points, and Agumbe < Udupi < Kalaburagi.
    rain = {'next24_mm': 150.0, 'past5d_mm': 300.0, 'peak_mmh': 15.0}
    pts = lambda local, terrain=None: assess(rain, terrain=terrain, local=local)['flood']
    agumbe_rain_pts = sum(f['points'] for f in pts(agumbe)['factors'] if f['id'] in ('rain24', 'rain5d'))
    udupi_rain_pts = sum(f['points'] for f in pts(udupi)['factors'] if f['id'] in ('rain24', 'rain5d'))
    kalaburagi_rain_pts = sum(f['points'] for f in pts(kalaburagi)['factors'] if f['id'] in ('rain24', 'rain5d'))
    assert agumbe_rain_pts < kalaburagi_rain_pts and udupi_rain_pts < kalaburagi_rain_pts
    assert pts(agumbe, agumbe_terrain)['score'] < pts(udupi, udupi_terrain)['score'] < pts(kalaburagi, kalaburagi_terrain)['score']


def test_fallback_to_imd_when_local_is_none():
    rain = {'next24_mm': 70.0, 'past5d_mm': 60.0, 'peak_mmh': 12.0}
    res = assess(rain, point_detail=False, local=None)['flood']
    r24 = next(f for f in res['factors'] if f['id'] == 'rain24')
    r5d = next(f for f in res['factors'] if f['id'] == 'rain5d')
    assert r24['points'] == 2 and 'Local climatology unavailable' in r24['detail']
    assert r5d['points'] == 1


def test_service_grid_changes_level_with_fixture_climatology(tmp_path):
    base = (int(NOW.timestamp()) // HOUR) * HOUR
    times = list(range(base - 144 * HOUR, base + 72 * HOUR + 1, HOUR))
    values = [0.5 if t <= base else 4.0 for t in times]  # 96 mm next 24h, 60 mm past 5d

    def handler(request):
        count = len(request.url.params['latitude'].split(','))
        body = [{'latitude': 13.6, 'longitude': 74.7, 'hourly_units': {'precipitation': 'mm'},
                 'hourly': {'time': times, 'precipitation': values}} for _ in range(count)]
        return httpx.Response(200, json=body if count > 1 else body[0])

    # Very wet fixture climatology across Karnataka -> 96 mm / 60 mm scores Low instead of Moderate.
    wet_nodes = [
        {'latitude': round(6.5 + 0.25 * i, 2), 'longitude': round(66.5 + 0.25 * j, 2),
         'valid_years': 30, 'mean_annual_mm': 4500.0,
         'rl2_1d': 250.0, 'rl5_1d': 350.0, 'rl10_1d': 420.0, 'rl2_5d': 700.0, 'rl5_5d': 950.0}
        for i in range(18, 52) for j in range(28, 52)
    ]
    dry_nodes = [
        {'latitude': round(6.5 + 0.25 * i, 2), 'longitude': round(66.5 + 0.25 * j, 2),
         'valid_years': 30, 'mean_annual_mm': 500.0,
         'rl2_1d': 45.0, 'rl5_1d': 65.0, 'rl10_1d': 85.0, 'rl2_5d': 90.0, 'rl5_5d': 130.0}
        for i in range(18, 52) for j in range(28, 52)
    ]

    async def run_with(nodes):
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            svc = RiskService(client, cache_dir=tmp_path, clock=lambda: NOW.timestamp(),
                              climatology=RainClimatology(nodes))
            return await svc.grid()
        finally:
            await client.aclose()

    wet_grid = asyncio.run(run_with(wet_nodes))
    dry_grid = asyncio.run(run_with(dry_nodes))
    assert {c['level'] for c in wet_grid['cells']} == {'low'}
    assert {c['level'] for c in dry_grid['cells']} == {'high'}
