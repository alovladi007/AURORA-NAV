"""Vertical travel-time calculus and endpoint checks against local WOA23 fields."""

from math import fsum

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.hydrography.api import router as hydrography_router
from app.hydrography.dataset import DEFAULT_DATA
from app.hydrography.travel import integrate, router

WEST_HAITI = {"lat": 18.5, "lon": -74.5}
URL = "/api/v1/hydrography/travel"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AURORA_HYDROGRAPHY_DIR", str(DEFAULT_DATA))
    app = FastAPI()
    app.include_router(hydrography_router, prefix="/api/v1")
    app.include_router(router, prefix="/api/v1")
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("reference", [1450.0, 1500.0, 1550.0])
def test_uniform_analytic_column_has_expected_bias_direction(reference):
    depths = [0, 5, 50, 125, 1600]
    rows = integrate(depths, dict.fromkeys(depths, 1500.0), reference)
    assert rows[0].effective_speed_m_s is None
    assert rows[0].one_way_ms == rows[0].bias_m == 0
    for row in rows[1:]:
        assert row.one_way_ms == pytest.approx(1000 * row.depth_m / 1500)
        assert row.uniform_time_ms == pytest.approx(1000 * row.depth_m / reference)
        assert row.effective_speed_m_s == pytest.approx(1500)
        assert row.bias_m == pytest.approx(row.depth_m * (reference / 1500 - 1), abs=1e-10)
        assert row.min_time_ms == row.one_way_ms == row.max_time_ms
        assert row.min_bias_m == row.bias_m == row.max_bias_m


def test_linear_slowness_is_exact_across_unequal_intervals():
    depths = [0, 5, 10, 100, 125, 350, 400, 750, 1800]
    speeds = {depth: 1 / (1 / 1550 + depth * 1e-8) for depth in depths}
    for row in integrate(depths, speeds, 1500):
        time_s = row.depth_m / 1550 + 0.5e-8 * row.depth_m**2
        assert row.one_way_ms == pytest.approx(1000 * time_s, abs=1e-10)
        assert row.inferred_depth_m == pytest.approx(1500 * time_s, abs=1e-10)


def test_missing_pair_blocks_both_adjacent_intervals_and_no_estimate_resumes():
    depths = [0, 5, 10, 15, 20, 25]
    speeds = dict.fromkeys([0, 5, 15, 20, 25], 1500.0)
    rows = integrate(depths, speeds, 1500)
    assert [r.unresolved_m for r in rows] == [0, 0, 5, 10, 10, 10]
    assert rows[2].interval == rows[3].interval == "missing_pair"
    assert not rows[2].paired and rows[3].paired
    assert rows[2].interval_ms is rows[3].interval_ms is None
    assert rows[-1].interval_ms == pytest.approx(1000 * 5 / 1500)
    for row in rows[2:]:
        assert row.one_way_ms is row.bias_m is row.inferred_depth_m is None
        assert row.effective_speed_m_s is None
    assert rows[-1].min_time_ms == pytest.approx(1000 * (15 / 1500 + 10 / 1800))
    assert rows[-1].max_time_ms == pytest.approx(1000 * (15 / 1500 + 10 / 1300))
    assert rows[-1].min_bias_m < 0 < rows[-1].max_bias_m


@pytest.mark.parametrize(
    "axis,speeds",
    [
        ([0], {0: 1500}),
        ([5, 10], {5: 1500, 10: 1500}),
        ([0, 5], {5: 1500}),
        ([0, 5, 5], {0: 1500, 5: 1500}),
        ([0, 10, 5], {0: 1500, 5: 1500, 10: 1500}),
        ([0, 5], {0: 1500, 5: 0}),
        ([0, 5], {0: 1500, 5: float("nan")}),
    ],
)
def test_malformed_axis_and_bad_speeds_fail_explicitly(axis, speeds):
    with pytest.raises(ValueError):
        integrate(axis, speeds, 1500)


def test_west_haiti_annual_matches_independent_weighted_profile_integral(client):
    column = client.get("/api/v1/hydrography/profile", params=WEST_HAITI).json()
    response = client.get(URL, params=WEST_HAITI)
    assert response.status_code == 200
    data = response.json()
    for key in ("source_url", "sha256", "lat", "lon", "period", "month", "distance_km"):
        assert data[key] == column[key]
    levels = column["levels"]
    rows = data["levels"]
    assert len(rows) == len(levels) == 65
    assert rows[-1]["depth_m"] == 1900
    assert rows[-1]["unresolved_m"] == 0
    assert any(level["salinity_count"] is None for level in levels)
    # Independent node weights: half the depth between each node's neighbors.
    depths = [level["depth_m"] for level in levels]
    weights = [(b - a) / 2 for a, b in zip([0, *depths[:-1]], [*depths[1:], depths[-1]])]
    assert sum(weights) == 1900
    expected_s = fsum(w / level["sound_speed_m_s"] for w, level in zip(weights, levels))
    assert rows[-1]["one_way_ms"] == pytest.approx(expected_s * 1000, abs=1e-9)
    assert rows[-1]["one_way_ms"] == pytest.approx(1264.817928, abs=1e-6)
    assert min(rows, key=lambda row: row["bias_m"])["depth_m"] == 650
    shorter = client.get(URL, params={**WEST_HAITI, "depth_m": 1000}).json()["levels"]
    assert shorter == rows[: len(shorter)]
    assert shorter[-1]["depth_m"] == 1000
    assert shorter[-1]["bias_m"] == pytest.approx(-7.283753, abs=1e-6)


def test_reference_changes_the_interpretation_only_and_retains_grid_metadata(client):
    params = {"lat": 19.49, "lon": -73.51, "month": 1, "depth_m": 500}
    first = client.get(URL, params=params).json()
    second = client.get(URL, params={**params, "reference_m_s": 1550.5}).json()
    assert first["requested_lat"] == params["lat"] and first["requested_lon"] == params["lon"]
    assert first["lat"] == 19.5 and first["lon"] == -73.5 and first["distance_km"] > 0
    assert first["sha256"] == second["sha256"]
    a, b = first["levels"][-1], second["levels"][-1]
    assert a["one_way_ms"] == b["one_way_ms"]
    assert b["bias_m"] - a["bias_m"] == pytest.approx(50.5 * a["one_way_ms"] / 1000)


def test_actual_tropical_february_field_exceeds_model_range(client):
    # The 0 and 5 m temperatures here exceed 30 °C. At 10 m the model is valid
    # again but the whole 0–10 m interval remains unresolved.
    params = {"lat": 7.5, "lon": -83.5, "month": 2, "depth_m": 1000}
    data = client.get(URL, params=params).json()
    rows = data["levels"]
    assert all(row["paired"] for row in rows)
    assert rows[0]["sound_speed_m_s"] is rows[1]["sound_speed_m_s"] is None
    assert rows[1]["interval"] == rows[2]["interval"] == "outside_model"
    assert rows[2]["sound_speed_m_s"] == 1542.053
    assert rows[3]["interval"] == "resolved"
    last = rows[-1]
    assert last["unresolved_m"] == 10 and last["one_way_ms"] is None
    assert last["min_time_ms"] == pytest.approx(667.628416, abs=1e-6)
    assert last["max_time_ms"] == pytest.approx(669.765168, abs=1e-6)
    assert last["bias_m"] is None
    assert last["max_bias_m"] - last["min_bias_m"] == pytest.approx(
        1500 * 10 * (1 / data["gap_min_speed_m_s"] - 1 / data["gap_max_speed_m_s"])
    )
    assert any("Bounds assume" in warning for warning in data["warnings"])


@pytest.mark.parametrize(
    "params,status",
    [
        ({"lat": 15.5, "lon": -82.5}, 404),  # surface-only column
        ({"lat": -0.5}, 404),
        ({"depth_m": 11}, 404),  # between standard levels
        ({"depth_m": 1950}, 404),  # deeper than local coverage
        ({"depth_m": 1550, "month": 2}, 404),
        ({"period": "1971-2000", "month": 1}, 404),
        ({"depth_m": 0}, 422),
        ({"depth_m": 5.2}, 422),
        ({"reference_m_s": 1299}, 422),
        ({"reference_m_s": 1801}, 422),
        ({"reference_m_s": "nan"}, 422),
        ({"reference_m_s": "inf"}, 422),
    ],
)
def test_bad_or_unsupported_queries(client, params, status):
    assert client.get(URL, params={**WEST_HAITI, **params}).status_code == status


def test_archive_unavailable(client, monkeypatch):
    monkeypatch.setenv("AURORA_HYDROGRAPHY_DIR", str(DEFAULT_DATA / "absent"))
    assert client.get(URL, params=WEST_HAITI).status_code == 503
