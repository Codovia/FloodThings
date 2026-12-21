import hashlib
import json
from pathlib import Path

from app.risk import load_boundary, statewide_grid
from app.zones import (
    DISTRICT_TO_ZONE,
    NIC_TO_CANONICAL_DISTRICT,
    ZONE_DISTRICTS,
    ZONE_ORDER,
    cell_district_and_zone,
    resolve_district,
    zone_for_cell,
    zone_for_district,
)

ZONES_DIR = Path(__file__).resolve().parents[2] / "data" / "reference" / "karnataka_zones_v1"


def test_exactly_31_unique_districts_across_four_zones():
    assert ZONE_ORDER == ("coastal", "malnad", "north_interior", "south_maidan")
    assert len(ZONE_DISTRICTS["coastal"]) == 3
    assert len(ZONE_DISTRICTS["malnad"]) == 4
    assert len(ZONE_DISTRICTS["north_interior"]) == 13
    assert len(ZONE_DISTRICTS["south_maidan"]) == 11

    seen = []
    for zone in ZONE_ORDER:
        seen.extend(ZONE_DISTRICTS[zone])
    assert len(seen) == 31
    assert len(set(seen)) == 31
    assert len(DISTRICT_TO_ZONE) == 31
    assert len(NIC_TO_CANONICAL_DISTRICT) == 31
    assert set(NIC_TO_CANONICAL_DISTRICT.values()) == set(DISTRICT_TO_ZONE.keys())


def test_zone_for_district_accepts_old_names_variants_nic_ids_and_small_typos():
    assert zone_for_district("Udupi") == "coastal"
    assert zone_for_district("Mangalore") == "coastal"
    assert zone_for_district("Dakshin Kannada") == "coastal"
    assert zone_for_district("Karwar") == "coastal"
    assert zone_for_district("Coorg") == "malnad"
    assert zone_for_district("Shimoga") == "malnad"
    assert zone_for_district("Chikmagalur") == "malnad"
    assert zone_for_district("Belgaum") == "north_interior"
    assert zone_for_district("Gulbarga") == "north_interior"
    assert zone_for_district("Bijapur") == "north_interior"
    assert zone_for_district("Bellary") == "north_interior"
    assert zone_for_district("Hospet") == "north_interior"
    assert zone_for_district("Bangalore") == "south_maidan"
    assert zone_for_district("Bengaluru South") == "south_maidan"
    assert zone_for_district("Mysore") == "south_maidan"
    assert zone_for_district("Tumkur") == "south_maidan"
    assert zone_for_district("nic:udupi.nic.in") == "coastal"
    assert zone_for_district("Belagavi district") == "north_interior"
    assert resolve_district("Mangalor") == ("Dakshina Kannada", "coastal")
    assert resolve_district("Bellagavi") == ("Belagavi", "north_interior")
    assert zone_for_district("San Jose") is None
    assert zone_for_district("Mumbai") is None
    assert zone_for_district("") is None
    assert zone_for_district(None) is None


def test_all_256_statewide_grid_cells_resolve_to_district_and_zone():
    cells = statewide_grid(load_boundary())
    assert len(cells) == 256
    seen_zones = set()
    for cell in cells:
        resolved = cell_district_and_zone(cell["latitude"], cell["longitude"])
        assert resolved is not None, f"Unresolved cell: {cell}"
        district, zone = resolved
        assert district in DISTRICT_TO_ZONE
        assert zone == zone_for_cell(cell["latitude"], cell["longitude"])
        seen_zones.add(zone)
    assert seen_zones == set(ZONE_ORDER)
    assert zone_for_cell(37.33, -121.89) is None


def test_zones_json_matches_manifest_sha256_and_has_ordered_percentiles():
    manifest = json.loads((ZONES_DIR / "manifest.json").read_text(encoding="utf-8"))
    raw = (ZONES_DIR / "zones.json").read_bytes()
    assert manifest["files"]["zones.json"] == {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    doc = json.loads(raw)
    assert doc["version"] == "karnataka_zones_v1"
    assert doc["district_count"] == 31
    assert doc["years"] == [1995, 2024]
    for zone in ZONE_ORDER:
        z = doc["zones"][zone]
        d = z["daily_percentiles_mm"]
        r3 = z["rain_3d_percentiles_mm"]
        r5 = z["rain_5d_percentiles_mm"]
        assert 0 < d["p50"] < d["p90"] < d["p95"] < d["p99"]
        assert 0 < r3["p90"] < r3["p95"] < r3["p99"]
        assert 0 < r5["p90"] < r5["p95"] < r5["p99"]
        assert 0.0 < z["sw_monsoon_share"] < 1.0
        assert z["mean_annual_mm"] > 0
        assert z["imd_node_count"] > 0
