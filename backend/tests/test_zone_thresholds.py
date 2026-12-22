from app.regional_thresholds import (
    RainClimatology,
    imd_official_category,
    load_zone_thresholds,
    score_zone_rainfall,
    terrain_metrics,
)


def test_same_80mm_day_scores_differently_in_coastal_vs_north_interior():
    coastal = score_zone_rainfall("coastal", 80.0, 80.0, 0.0)
    north = score_zone_rainfall("north_interior", 80.0, 80.0, 0.0)

    assert coastal["zone"] == "coastal"
    assert coastal["R24"] == 1
    assert coastal["r24_percentile"] == "p90"
    assert coastal["thresholds_used"]["p90"] < 80.0 < coastal["thresholds_used"]["p95"]

    assert north["zone"] == "north_interior"
    assert north["R24"] == 3
    assert north["r24_percentile"] == "p99"
    assert 80.0 >= north["thresholds_used"]["p99"]

    assert north["R24"] > coastal["R24"]
    assert north["R72"] > coastal["R72"]
    # Official IMD category is display-only and identical for both zones at 80 mm.
    assert coastal["imd_category"] == north["imd_category"]
    assert coastal["imd_category"]["category"] == "heavy"
    assert coastal["imd_category"]["role"] == "display_only"
    assert coastal["imd_category"]["source"] == "India Meteorological Department (IMD)"


def test_gumbel_return_levels_and_terrain_metrics_remain_intact():
    clim = RainClimatology.load()
    sample = clim.at(13.34, 74.75)
    assert sample is not None
    for field in ("rl2_1d", "rl5_1d", "rl10_1d", "rl2_5d", "rl5_5d"):
        assert sample[field] > 0
    assert sample["rl2_1d"] < sample["rl5_1d"] < sample["rl10_1d"]

    zt = load_zone_thresholds()
    assert zt.years == (1995, 2024)
    assert imd_official_category(210.0)["category"] == "extremely heavy"
    assert terrain_metrics([10.0] * 9, 13.34)["slope_deg"] == 0.0
