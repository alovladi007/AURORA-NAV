"""Offline desk payload contract checked against the public atmospheric calculations."""

import hashlib
import json

import numpy as np
import pytest

from app.reanalysis import DATA, SITES, api, desk_data, outlook


@pytest.fixture(scope="module")
def atlas():
    return desk_data.payload()


def test_calendar_provenance_and_coordinate_order(atlas):
    assert json.dumps(atlas, allow_nan=False, separators=(",", ":"))
    info = api.catalog()
    assert atlas["years"] == info["years"] == sorted(set(info["years"]))
    assert (atlas["first"], atlas["last"]) == (1948, 2025)
    assert atlas["cells"] == sum(s["cells"] for s in api.sources())
    assert atlas["fixes"] == len(api.load("air")["track"]) == len(api.load("slp")["track"])
    assert atlas["index_sha256"] == hashlib.sha256((DATA / "index.json").read_bytes()).hexdigest()
    assert atlas["index_sha256"] == outlook.status()["data_sha256"]["index.json"]
    assert atlas["sources"] == [
        {
            "year": row["year"],
            "field": row["field"],
            "url": row["source_url"],
            "sha256": row["source_sha256"],
        }
        for row in api.sources()
    ]
    assert [(s["name"], s["lat"], s["lon"]) for s in atlas["sites"]] == list(SITES)
    assert atlas["nodes"] == [
        {"lat": 30 - i * 2.5, "lon": -90 + j * 2.5} for i in range(13) for j in range(19)
    ]


@pytest.mark.parametrize(
    "field,unit,july,normal", [("slp", "hPa", 101428, 101509), ("air", "°C", 2788, 2691)]
)
def test_compact_months_and_normal_in_true_units(atlas, field, unit, july, normal):
    years = atlas["years"]
    packed = atlas["fields"][field]
    assert packed["unit"] == unit and packed["scale"] == 100
    assert packed["name"] == api.catalog()["variables"][field]["name"]
    assert len(packed["means"]) == len(years) * 12
    assert len(packed["normal"]) == 12
    assert all(
        len(row) == 247 and all(type(x) is int for x in row)
        for name in ("means", "normal")
        for row in packed[name]
    )
    # South of Hispaniola is row 5, column 7. Check compact indexing beyond early gaps.
    assert packed["means"][12 * years.index(2024) + 6][102] == july
    assert packed["normal"][6][102] == normal
    baseline = years.index(1991)
    for month, row in enumerate(packed["normal"]):
        reference = packed["means"][baseline * 12 + month : (baseline + 30) * 12 : 12]
        assert row == [round(sum(node) / 30) for node in zip(*reference)]
    for year, month in ((years[0], 1), (1991, 1), (2025, 12)):
        grid = api.grid(year=year, month=month, field=field)
        expected = [round(p["mean"] * 100) for p in grid["points"]]
        assert packed["means"][12 * years.index(year) + month - 1] == expected


@pytest.mark.parametrize("field", ["slp", "air"])
def test_spatial_references_are_calendar_month_anomalies(atlas, field):
    for key in ("global_anomaly", "belt_anomaly"):
        values = atlas["fields"][field][key]
        assert len(values) == len(atlas["years"]) * 12 and all(type(v) is int for v in values)
        for month in (1, 7, 12):
            records = api.series(17.5, -72.5, field=field, month=month)["series"]
            available = [row[key] for row in records if row["available"]]
            # The API rounds to thousandths and the standalone file to hundredths.
            np.testing.assert_allclose(
                np.array(values[month - 1 :: 12]) / 100, available, rtol=0, atol=0.00551
            )


@pytest.mark.parametrize("field", ["slp", "air"])
def test_site_outlooks_follow_held_out_calendar_and_preserve_pooled_scores(atlas, field):
    result = atlas["outlook"][field]
    assert result["scores"] == outlook.status()["fields"][field]["scores"]
    assert result["scores"]["n"] == 300 * 247
    for method in ("ridge", "climatology", "persistence"):
        assert len(result[method]) == 300
        assert all(len(row) == 6 and all(type(v) is int for v in row) for row in result[method])
    for site in range(6):
        for year in (2001, 2025):
            series = outlook.series(site=site, year=year, field=field)["series"]
            for month, row in enumerate(series):
                i = (year - 2001) * 12 + month
                for method in ("ridge", "climatology", "persistence"):
                    assert result[method][i][site] / 100 == pytest.approx(row[method], abs=0.005001)


def test_rejects_different_experiment_release(monkeypatch):
    report, model, values = outlook.bundle()
    wrong = {**report, "data_sha256": {**report["data_sha256"], "index.json": "0" * 64}}
    monkeypatch.setattr(outlook, "bundle", lambda: (wrong, model, values))
    with pytest.raises(ValueError, match="do not match"):
        desk_data.payload()


def test_rejects_nonfinite_packed_values():
    with pytest.raises(ValueError, match="Unrepresentable"):
        desk_data._hundredths([1, np.nan, 2])
