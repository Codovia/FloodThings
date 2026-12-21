import hashlib
import json
from pathlib import Path

BACKTEST_DIR = Path(__file__).resolve().parents[2] / "data" / "reference" / "karnataka_flood_grid_backtest_v1"


def test_backtest_results_match_manifest_and_verify_v2_patch_improvement():
    manifest = json.loads((BACKTEST_DIR / "manifest.json").read_text(encoding="utf-8"))
    raw = (BACKTEST_DIR / "backtest_results.json").read_bytes()
    assert manifest["files"]["backtest_results.json"] == {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }

    doc = json.loads(raw)
    assert doc["version"] == "karnataka_flood_grid_backtest_v1"
    assert doc["method_version"] == "flood_grid_v2"
    assert doc["cell_count"] == 256
    assert len(doc["events"]) == 3

    event_ids = [e["id"] for e in doc["events"]]
    assert event_ids == ["kodagu_2018", "north_karnataka_2019", "bengaluru_2022"]

    for ev in doc["events"]:
        full = ev["full_index"]
        base = ev["rainfall_only_baseline"]
        v1 = ev["pre_patch_v1"]
        assert full["affected_cells"] + full["unaffected_cells"] == 256
        assert base["affected_cells"] == full["affected_cells"]
        assert base["unaffected_cells"] == full["unaffected_cells"]
        assert full["outside_mask_label"] == "not_verified_as_true_negatives"
        assert full["hit_rate"] >= v1["hit_rate"]
        assert round(full["hit_rate"] - base["hit_rate"], 4) == ev["delta_hit_rate"]
        assert round(full["hit_rate"] - v1["hit_rate"], 4) == ev["v2_vs_v1_delta"]["delta_hit_rate"]
        assert len(full["affected_cell_details"]) == full["affected_cells"]

    nk = next(e for e in doc["events"] if e["id"] == "north_karnataka_2019")
    downstream = ("Bagalkot", "Yadgir", "Raichur", "Kalaburagi")
    downstream_hits = sum(nk["full_index"]["per_district_affected"][d]["hits_high_or_severe"] for d in downstream)
    assert downstream_hits > 0
