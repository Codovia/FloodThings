import time

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.flood_grid import DISCLAIMER, METHOD_VERSION
from app.flood_risk_api import FloodRiskService, HourlyRequestBudget, router as flood_risk_router


def _mock_transport(call_counts: dict, fail_forecast: bool = False, fail_flood: bool = False):
    def handler(request: httpx.Request) -> httpx.Response:
        if "api.open-meteo.com/v1/forecast" in str(request.url):
            call_counts["forecast"] += 1
            if fail_forecast:
                return httpx.Response(503, json={"error": True})
            lats = request.url.params["latitude"].split(",")
            times = [f"2026-12-{17 + i:02d}" for i in range(10)]
            rows = [
                {
                    "latitude": float(la),
                    "daily": {"time": times, "precipitation_sum": [10.0, 12.0, 8.0, 15.0, 20.0, 80.0, 30.0, 25.0, 10.0, 5.0]},
                }
                for la in lats
            ]
            return httpx.Response(200, json=rows if len(rows) > 1 else rows[0])
        if "flood-api.open-meteo.com/v1/flood" in str(request.url):
            call_counts["flood"] += 1
            if fail_flood:
                return httpx.Response(503, json={"error": True})
            lats = request.url.params["latitude"].split(",")
            times = ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]
            rows = [{"latitude": float(la), "daily": {"time": times, "river_discharge": [50.0, 60.0, 70.0, 80.0]}} for la in lats]
            return httpx.Response(200, json=rows if len(rows) > 1 else rows[0])
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _make_app(transport, budget=None, clock=None):
    app = FastAPI()
    client = httpx.AsyncClient(transport=transport)
    app.state.flood_risk = FloodRiskService(
        client,
        budget=budget,
        clock=clock or time.time,
        report_counter=lambda cells: {},
    )
    app.include_router(flood_risk_router)
    return app


def test_statewide_returns_all_256_cells_with_terms_and_zone_cache():
    counts = {"forecast": 0, "flood": 0}
    app = _make_app(_mock_transport(counts))
    with TestClient(app) as client:
        r1 = client.get("/api/flood-risk/v1/statewide?day=1")
        assert r1.status_code == 200
        body = r1.json()
        assert body["status"] == "available"
        assert body["method_version"] == METHOD_VERSION
        assert body["disclaimer"] == DISCLAIMER
        assert body["day"] == 1
        assert body["coverage"] == {
            "total_cells": 256,
            "available_cells": 256,
            "unavailable_cells": 0,
            "unavailable_reasons": {},
        }
        assert len(body["cells"]) == 256
        assert set(body["zone_counts"].keys()) == {"coastal", "malnad", "north_interior", "south_maidan"}
        for cell in body["cells"]:
            assert cell["level"] != "unavailable"
            assert set(cell["terms"].keys()) == {"R24", "R72", "A", "T", "V", "H"}
            assert cell["score"] == sum(cell["terms"].values())
            assert cell["river_confidence"] in {"high", "low"}
            assert cell["method_version"] == METHOD_VERSION
            assert cell["disclaimer"] == DISCLAIMER

        first_calls = dict(counts)
        assert first_calls["forecast"] > 0

        # Warm call uses zone cache — zero new upstream requests and < 300 ms.
        t0 = time.monotonic()
        r2 = client.get("/api/flood-risk/v1/statewide?day=2")
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        assert r2.status_code == 200
        assert counts == first_calls
        assert elapsed_ms < 300.0
        assert r2.json()["day"] == 2


def test_cell_endpoint_enforces_karnataka_bbox_and_returns_full_breakdown():
    counts = {"forecast": 0, "flood": 0}
    app = _make_app(_mock_transport(counts))
    with TestClient(app) as client:
        outside = client.get("/api/flood-risk/v1/cell?lat=37.33&lon=-121.89&day=1")
        assert outside.status_code == 400
        assert outside.json()["error"] == "outside_coverage"
        assert outside.json()["next_action"] == "choose_district"

        inside = client.get("/api/flood-risk/v1/cell?lat=13.34&lon=74.75&day=1")
        assert inside.status_code == 200
        body = inside.json()
        assert body["zone"] == "coastal"
        assert body["method_version"] == METHOD_VERSION
        assert set(body["terms"].keys()) == {"R24", "R72", "A", "T", "V", "H"}
        assert set(body["thresholds_used"].keys()) == {"p90", "p95", "p99"}
        assert body["disclaimer"] == DISCLAIMER


def test_budget_exhaustion_and_upstream_outage_return_unavailable_never_low():
    counts = {"forecast": 0, "flood": 0}
    app_budget = _make_app(_mock_transport(counts), budget=HourlyRequestBudget(limit_per_source=0))
    with TestClient(app_budget) as client:
        r = client.get("/api/flood-risk/v1/statewide?day=1")
        assert r.status_code == 503
        body = r.json()
        assert body["status"] == "unavailable"
        assert body["coverage"]["unavailable_cells"] == 256
        assert body["coverage"]["unavailable_reasons"]["upstream_request_budget_exhausted"] == 256
        assert all(c["level"] == "unavailable" and c["terms"] is None for c in body["cells"])

    counts2 = {"forecast": 0, "flood": 0}
    app_flood_down = _make_app(_mock_transport(counts2, fail_flood=True))
    with TestClient(app_flood_down) as client:
        r = client.get("/api/flood-risk/v1/statewide?day=1")
        assert r.status_code == 200
        # When GloFAS is down, river cells degrade to OSM proximity fallback with river_confidence='low'.
        assert all(c["river_confidence"] == "low" for c in r.json()["cells"])
