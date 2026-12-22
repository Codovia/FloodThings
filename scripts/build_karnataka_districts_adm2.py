"""Build simplified Karnataka ADM2 district outlines from retained geoBoundaries gbOpen ADM2.

Source: data/raw/reference/mvp_sprint5_live_v1/gbopen-adm2-actual.geojson (IND-ADM2-76128533, ODbL 1.0).
Note: gbOpen IND-ADM2-76128533 predates Vijayanagara's separation from Ballari (2020), so the
'Bellary' polygon covers both nic:ballari.nic.in and nic:vijayanagara.nic.in.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / 'data/raw/reference/mvp_sprint5_live_v1'
OUT_DIR = ROOT / 'data/reference/karnataka_districts_adm2_v1'
FRONTEND_OUT = ROOT / 'frontend/src/data/karnatakaDistrictOutlines.json'

SHAPE_TO_DISTRICT = {
    'Bagalkot': ['nic:bagalkot.nic.in'],
    'Bangalore': ['nic:bengaluruurban.nic.in'],
    'Bangalore Rural': ['nic:bangalorerural.nic.in'],
    'Belgaum': ['nic:belagavi.nic.in'],
    'Bellary': ['nic:ballari.nic.in', 'nic:vijayanagara.nic.in'],
    'Bidar': ['nic:bidar.nic.in'],
    'Bijapur': ['nic:vijayapura.nic.in'],
    'Chamarajanagar': ['nic:chamrajnagar.nic.in'],
    'Chikkaballapura': ['nic:chikkaballapur.nic.in'],
    'Chikmagalur': ['nic:chikkamagaluru.nic.in'],
    'Chitradurga': ['nic:chitradurga.nic.in'],
    'Dakshina Kannada': ['nic:dk.nic.in'],
    'Davanagere': ['nic:davanagere.nic.in'],
    'Dharwad': ['nic:dharwad.nic.in'],
    'Gadag': ['nic:gadag.nic.in'],
    'Gulbarga': ['nic:kalaburagi.nic.in'],
    'Hassan': ['nic:hassan.nic.in'],
    'Haveri': ['nic:haveri.nic.in'],
    'Kodagu': ['nic:kodagu.nic.in'],
    'Kolar': ['nic:kolar.nic.in'],
    'Koppal': ['nic:koppal.nic.in'],
    'Mandya': ['nic:mandya.nic.in'],
    'Mysore': ['nic:mysore.nic.in'],
    'Raichur': ['nic:raichur.nic.in'],
    'Ramanagara': ['nic:ramanagara.nic.in'],
    'Shimoga': ['nic:shimoga.nic.in'],
    'Tumkur': ['nic:tumkur.nic.in'],
    'Udupi': ['nic:udupi.nic.in'],
    'Uttara Kannada': ['nic:uttarakannada.nic.in'],
    'Yadgir': ['nic:yadgir.nic.in'],
}


def round_coords(coords):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 4), round(coords[1], 4)]
    return [round_coords(c) for c in coords]


def main():
    adm2_path = RAW_DIR / 'gbopen-adm2-actual.geojson'
    prov_path = RAW_DIR / 'gbopen-actual.provenance.json'
    prov = json.loads(prov_path.read_text())
    raw_bytes = adm2_path.read_bytes()
    assert hashlib.sha256(raw_bytes).hexdigest() == prov['sha256'], 'Source SHA-256 mismatch'
    assert len(raw_bytes) == prov['bytes'], 'Source byte-size mismatch'

    ka = shape(json.loads((ROOT / 'frontend/src/data/karnatakaHomeBoundary.json').read_text())['geometry'])
    adm2 = json.loads(raw_bytes)

    features = []
    for feat in adm2['features']:
        geom = shape(feat['geometry'])
        if not geom.intersects(ka):
            continue
        if (geom.intersection(ka).area / geom.area) <= 0.5:
            continue
        sname = feat['properties']['shapeName']
        d_ids = SHAPE_TO_DISTRICT[sname]
        simp = geom.simplify(0.004, preserve_topology=True)
        minx, miny, maxx, maxy = simp.bounds
        gdict = mapping(simp)
        gdict['coordinates'] = round_coords(gdict['coordinates'])
        props = {
            'shape_name': sname,
            'shape_id': feat['properties']['shapeID'],
            'district_id': d_ids[0],
            'district_ids': d_ids,
            'bbox': [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        }
        if len(d_ids) > 1:
            props['boundary_note'] = 'Pre-2020 ADM2 polygon covers both Ballari and Vijayanagara.'
        features.append({'type': 'Feature', 'properties': props, 'geometry': gdict})

    features.sort(key=lambda f: f['properties']['shape_name'])
    assert len(features) == 30, f'Expected 30 ADM2 features, got {len(features)}'

    collection = {
        'type': 'FeatureCollection',
        'version': 'karnataka_districts_adm2_v1',
        'source': {
            'name': 'geoBoundaries gbOpen IND ADM2 (simplified)',
            'id': 'geoBoundaries:gbOpen:IND:ADM2:76128533',
            'license': 'ODbL 1.0',
            'url': 'https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/',
        },
        'features': features,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_bytes = json.dumps(collection, separators=(',', ':')).encode('utf-8')
    (OUT_DIR / 'districts.geojson').write_bytes(out_bytes)
    FRONTEND_OUT.write_bytes(out_bytes)

    manifest = {
        'version': 'karnataka_districts_adm2_v1',
        'created_at': datetime.now(timezone.utc).isoformat(),
        'source_sha256': prov['sha256'],
        'source_bytes': prov['bytes'],
        'license': 'ODbL 1.0',
        'feature_count': len(features),
        'simplification_tolerance_deg': 0.004,
        'files': {
            'districts.geojson': {
                'sha256': hashlib.sha256(out_bytes).hexdigest(),
                'bytes': len(out_bytes),
            }
        },
    }
    (OUT_DIR / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'Wrote {len(features)} features ({len(out_bytes)} bytes) to {OUT_DIR} and {FRONTEND_OUT}')


if __name__ == '__main__':
    main()
