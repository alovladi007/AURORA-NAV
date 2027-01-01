"""Causal alignment and release checks using only deterministic, local fixtures."""

import csv
import hashlib
import json
import shutil
from io import StringIO

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.reanalysis import FIELDS, FIRST, LAST, STATS
from app.reanalysis import outlook as lab

ROOT = "/api/v1/reanalysis/outlook"


@pytest.fixture
def panel():
    rng = np.random.default_rng(42)
    # Three grid nodes and the global and belt reference channels.
    values = rng.normal(size=(lab.MONTHS, 5, 2))
    for t in range(1, len(values)):
        values[t, :3] += 0.5 * values[t - 1, :3] + 0.8 * values[t - 1, 3]
    values += np.arange(lab.MONTHS)[:, None, None] % 12 + np.array([1000, 20])
    return values


def test_feature_order_and_all_lags_are_strictly_prior_to_each_target():
    signals = np.arange(15 * 4 * 2).reshape(15, 4, 2)
    x = lab.design(signals, 12, 16)
    assert x.shape == (8, 30)
    assert lab.FEATURES[:6] == [
        "local_slp_lag_1",
        "local_air_lag_1",
        "global_slp_lag_1",
        "global_air_lag_1",
        "belt_slp_lag_1",
        "belt_air_lag_1",
    ]
    for t in range(12, 16):
        for node in range(2):
            expected = [signals[t - lag, [node, 2, 3]] for lag in (1, 2, 3, 6, 12)]
            np.testing.assert_array_equal(x[(t - 12) * 2 + node], np.ravel(expected))
    with pytest.raises(ValueError):
        lab.design(signals, 11, 15)
    with pytest.raises(ValueError):
        lab.design(signals, 12, 17)


def test_training_only_climate_scaling_and_ridge_selection(panel):
    history = panel[: lab.TEST]
    model, errors = lab.fit(history)
    with pytest.raises(ValueError):
        lab.fit(panel)  # refuse input containing test targets
    perturbed = history.copy()
    perturbed[lab.TRAIN :] += 1_000
    other, _ = lab.fit(perturbed)
    for key in ("center", "scale", "climatology", "intercept"):
        np.testing.assert_array_equal(other[key], model[key])

    normal = np.stack([panel[m:516:12].mean(axis=0) for m in range(12)])
    np.testing.assert_allclose(model["climatology"], normal)
    deviations = history - normal[np.arange(len(history)) % 12]
    x = lab.design(deviations, 12, 516)
    np.testing.assert_allclose(model["center"], x.mean(axis=0), atol=1e-12)
    np.testing.assert_allclose(model["scale"], x.std(axis=0))
    x = (x - model["center"]) / model["scale"]
    y = deviations[12:516, :3].reshape(-1, 2)
    for field, penalty in enumerate(model["penalty"]):
        assert penalty == lab.PENALTIES[np.argmin(errors[:, field])]
        # Independent least squares on the original training rows with an
        # augmented identity penalty. No validation samples in this solve.
        system = np.vstack([x, np.eye(x.shape[1]) * np.sqrt(len(x) * penalty)])
        rhs = np.r_[y[:, field] - y[:, field].mean(), np.zeros(x.shape[1])]
        solution, *_ = np.linalg.lstsq(system, rhs, rcond=None)
        np.testing.assert_allclose(model["coefficients"][:, field], solution, atol=1e-11)
    predictions = lab.forecast(history[:-1], model, 516, 636)
    validation_mae = np.abs(predictions["ridge"] - history[516:, :-2]).mean(axis=(0, 1))
    np.testing.assert_allclose(validation_mae, errors.min(axis=0))


def test_rolling_estimates_never_use_current_or_future_fields(panel):
    model, _ = lab.fit(panel[: lab.TEST])
    start = lab.TEST
    batch = lab.forecast(panel, model, start, start + 24)
    for t in range(start, start + 24):
        step = lab.forecast(panel[:t], model, t, t + 1, node=1)
        for name, value in step.items():
            np.testing.assert_allclose(value[0, 0], batch[name][t - start, 1], atol=1e-12)
    panel[start:] += 500
    altered = lab.forecast(panel, model, start, start + 24)
    for name in batch:
        np.testing.assert_array_equal(altered[name][0], batch[name][0])
    np.testing.assert_allclose(altered["persistence"][1] - batch["persistence"][1], 500)
    assert not np.allclose(altered["ridge"][1], batch["ridge"][1])
    with pytest.raises(ValueError):
        lab.forecast(panel, model, start, start + 1, node=3)  # global mean is not a grid node


def test_constant_inputs_tie_break_and_zero_baseline():
    values = np.full((lab.TEST + 12, 3, 2), [1010, 25], dtype=float)
    model, errors = lab.fit(values[: lab.TEST])
    assert not errors.any()
    assert np.all(model["penalty"] == max(lab.PENALTIES))
    assert np.all(model["scale"] == 1)
    projected = lab.forecast(values, model, lab.TEST, lab.TEST + 12)
    scores, _ = lab.score(values[-12:, :1, 0], {k: v[:, :, 0] for k, v in projected.items()})
    assert scores["climatology"]["gain_pct"] is None
    assert scores["persistence"]["interval"] == [0, 0]


def test_bootstrap_resamples_whole_years_and_paired_node_averages():
    actual = np.zeros((24, 2))
    predictions = {
        "ridge": np.ones_like(actual),
        "climatology": np.zeros_like(actual),
        "persistence": np.zeros_like(actual),
    }
    predictions["climatology"][:12, 1] = 1
    predictions["climatology"][12:, 1] = 8
    scores, annual = lab.score(actual, predictions)
    assert scores["n"] == 48
    assert [row["climatology"] for row in annual] == [0.5, 4]
    assert scores["climatology"]["gain"] == 1.25
    assert scores["climatology"]["interval"] == [-0.5, 3]
    assert scores["persistence"]["interval"] == [-1, -1]
    assert scores["persistence"]["gain_pct"] is None
    duplicated, _ = lab.score(
        np.tile(actual, (1, 8)), {k: np.tile(v, (1, 8)) for k, v in predictions.items()}
    )
    assert duplicated["climatology"] == scores["climatology"]
    with pytest.raises(ValueError):
        lab.score(actual[:-1], predictions)
    predictions["ridge"][3, 1] = np.nan
    with pytest.raises(ValueError):
        lab.score(actual, predictions)


def write_fixture(directory, years=None):
    """Generated arrays follow the release shape, axes and units. No NOAA data used."""
    meta = {
        "version": 1,
        "first": FIRST,
        "last": LAST,
        "stats": STATS,
        "sources": [],
        "variables": {},
    }
    if years is None:
        years = list(range(FIRST, LAST + 1))
    else:
        meta["years"] = years
    time = np.array([12 * (year - FIRST) + m for year in years for m in range(12)])
    cells = np.arange(lab.NODES).reshape(1, lab.ROWS, lab.COLS)
    for i, field in enumerate(lab.ORDER):
        monthly = np.zeros((len(time), 4, lab.ROWS, lab.COLS), dtype="<i2")
        base = [1000, 2230][i]
        signal = 13 * (time % 12) + ((time * (5 + i)) % 97) - 48
        monthly[:, 0] = base + cells + signal[:, None, None]
        reference = [1010, 22][i] + np.sin(time / (5 + i))
        path = directory / f"{field}.npz"
        np.savez_compressed(
            path,
            monthly=monthly,
            global_mean=reference.astype("<f4"),
            belt_mean=(reference + 3).astype("<f4"),
        )
        meta["sources"].extend({"field": field, "year": year} for year in years)
        meta["variables"][field] = {
            "unit": FIELDS[field][3],
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    (directory / "index.json").write_text(json.dumps(meta))


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    directory = tmp_path_factory.mktemp("outlook")
    write_fixture(directory)
    lab.train(directory, directory / "outlook")
    return directory


@pytest.fixture
def client(release, monkeypatch):
    monkeypatch.setattr(lab, "DATA", release)
    app = FastAPI()
    app.include_router(lab.router, prefix="/api/v1")
    with TestClient(app) as http:
        yield http
    lab._verified.cache_clear()


def test_verified_report_and_disjoint_counts(client, release):
    response = client.get(ROOT)
    assert response.status_code == 200, response.text[:150]
    report = response.json()
    assert (report["train"], report["validation"], report["test"]) == (
        [1948, 1990],
        [1991, 2000],
        [2001, 2025],
    )
    assert report["training_targets"] == 504 * 247
    assert report["validation_targets"] == 120 * 247
    assert report["bootstrap"]["unit"] == "calendar year"
    assert set(report["data_sha256"]) == {"slp.npz", "air.npz", "index.json"}
    assert len(report["code_sha256"]) == len(report["weights_sha256"]) == 64
    for field in ("slp", "air"):
        result = report["fields"][field]
        assert result["scores"]["n"] == 300 * 247
        assert result["penalty"] == report["penalties"][np.argmin(result["validation_mae"])]
        assert len(result["annual_mae"]) == 25
        mean_mae = np.mean([entry["ridge"] for entry in result["annual_mae"]])
        assert mean_mae == pytest.approx(result["scores"]["ridge"]["mae"])
    with pytest.raises(ValueError, match="new experiment"):
        lab.train(release, release / "outlook")


@pytest.mark.parametrize("field,year", [("slp", 2001), ("air", 2025)])
def test_site_matches_exact_node_and_prior_december(client, release, field, year):
    params = {"field": field, "year": year}
    site = client.get(ROOT + "/series", params={**params, "site": 1}).json()
    grid = client.get(
        ROOT + "/series", params={**params, "lat": 17.5, "lon": -72.5, "exact": True}
    ).json()
    assert site["series"] == grid["series"]
    assert (grid["row"], grid["column"], grid["node"]) == (5, 7, 102)
    assert grid["distance_km"] == 0
    assert grid["unit"] == FIELDS[field][3]
    assert [row["month"] for row in grid["series"]] == list(range(1, 13))
    january = grid["series"][0]
    assert january["origin"] == f"{year - 1}-12"
    assert grid["series"][-1]["origin"] == f"{year}-11"
    with np.load(release / f"{field}.npz", allow_pickle=False) as archive:
        raw = archive["monthly"][:, 0, 5, 7] / 100 + (1000 if field == "slp" else 0)
    t = (year - 1948) * 12
    january_mean = raw[:516:12].mean()
    december_mean = raw[11:516:12].mean()
    assert january["actual"] == pytest.approx(raw[t])
    assert january["climatology"] == pytest.approx(january_mean, abs=1e-6)
    assert january["persistence"] == pytest.approx(
        january_mean + raw[t - 1] - december_mean, abs=1e-6
    )
    response = client.get(ROOT + "/series", params={**params, "site": 1, "format": "csv"})
    rows = list(csv.DictReader(StringIO(response.text)))
    assert len(rows) == 12
    assert float(rows[0]["ridge"]) == january["ridge"]
    assert rows[0]["weights_sha256"] == grid["weights_sha256"]


def test_grid_selection_and_query_validation(client):
    near = {"lat": 28.75, "lon": -86.25}
    chosen = client.get(ROOT + "/series", params=near).json()
    assert (chosen["lat"], chosen["lon"], chosen["node"]) == (30, -85, 2)
    assert chosen["distance_km"] > 0
    for params in (
        {},
        {"lat": 21},
        {"site": 6},
        {"site": 0, "lon": -85},
        {"lat": -2, "lon": -85},
        {"site": 1, "year": 2000},
        {"site": 0, "year": 2026},
        {"site": 1, "field": "sst"},
        {**near, "exact": True},
    ):
        assert client.get(ROOT + "/series", params=params).status_code == 422


@pytest.mark.parametrize(
    "file", ["air.npz", "index.json", "outlook/weights.npz", "outlook/report.json"]
)
def test_stale_artifacts_fail_closed_after_a_successful_read(
    client, release, tmp_path, monkeypatch, file
):
    copy = tmp_path / "candidate"
    shutil.copytree(release, copy)
    monkeypatch.setattr(lab, "DATA", copy)
    assert client.get(ROOT).status_code == 200
    with (copy / file).open("ab") as target:
        target.write(b" ")
    assert client.get(ROOT).status_code == 503
    assert client.get(ROOT + "/series", params={"site": 2}).status_code == 503


def test_gaps_exclude_targets_and_lags_without_shifting_the_calendar(panel):
    missing = {1948, 1962, 1975, 1990}
    years = FIRST + np.arange(lab.TEST) // 12
    history = panel[: lab.TEST].copy()
    history[np.isin(years, list(missing))] = np.nan
    model, errors = lab.fit(history)
    normals = np.nanmean(history[: lab.TRAIN].reshape(-1, 12, 5, 2), axis=0)
    np.testing.assert_allclose(model["climatology"], normals)

    # With a 12-month lag each target requires its own year and the preceding year.
    eligible = [
        t for t in range(12, lab.TRAIN) if years[t] not in missing and years[t] - 1 not in missing
    ]
    anomalies = history - normals[np.arange(lab.TEST) % 12]
    features = np.array(
        [
            np.ravel([anomalies[t - lag, [node, 3, 4]] for lag in lab.LAGS])
            for t in eligible
            for node in range(3)
        ]
    )
    target = anomalies[eligible, :3].reshape(-1, 2)
    np.testing.assert_allclose(model["center"], features.mean(axis=0), atol=1e-12)
    np.testing.assert_allclose(model["scale"], features.std(axis=0))
    np.testing.assert_allclose(model["intercept"], target.mean(axis=0))
    # The entire 1991 validation year lacks its 1990 lag. 1991 still supplies 1992 lags.
    start = lab.TRAIN + 12
    forecasts = lab.forecast(history[:-1], model, start, lab.TEST)
    mae = np.abs(forecasts["ridge"] - history[start:, :3]).mean(axis=(0, 1))
    np.testing.assert_allclose(mae, errors.min(axis=0))


def test_reject_isolated_training_years_and_incomplete_blocks(panel):
    history = panel[: lab.TEST].copy()
    history[3, 0, 1] = np.nan
    with pytest.raises(ValueError, match="whole training years"):
        lab.fit(history)
    history[: lab.TRAIN].reshape(-1, 12, 5, 2)[::2] = np.nan
    with pytest.raises(ValueError, match="consecutive years"):
        lab.fit(history)


def test_compact_release_report_calendar_and_verification(tmp_path, monkeypatch):
    earlier = [1950, 1951, 1955, 1965, 1966, 1967, 1980, 1981, 1986, 1988]
    years = earlier + list(range(1991, LAST + 1))
    write_fixture(tmp_path, years)
    monkeypatch.setattr(lab, "DATA", tmp_path)
    output = tmp_path / "outlook"
    report = lab.train(tmp_path, output)
    loaded, _, values = lab.bundle()
    assert report == loaded
    assert report["train"] == [1950, 1988]
    assert report["validation"] == [1992, 2000]
    assert report["test"] == [2001, 2025]
    assert report["coverage"] == {
        "years": years,
        "missing_years": sorted(set(range(FIRST, LAST + 1)) - set(years)),
        "training_years": earlier,
        "training_target_years": [1951, 1966, 1967, 1981],
        "validation_target_years": list(range(1992, 2001)),
    }
    assert report["training_targets"] == 4 * 12 * 247
    assert report["validation_targets"] == 9 * 12 * 247
    assert "10 available training years" in report["baselines"]["climatology"]
    assert (
        report["data_sha256"]["index.json"]
        == hashlib.sha256((tmp_path / "index.json").read_bytes()).hexdigest()
    )
    assert values.shape == (lab.MONTHS, 249, 2)
    assert np.isnan(values[:24]).all()
    assert np.isnan(values[lab.TRAIN - 12 : lab.TRAIN]).all()
    assert np.isfinite(values[lab.TRAIN :]).all()
    for i, field in enumerate(lab.ORDER):
        info = report["fields"][field]
        assert info["scores"]["n"] == 300 * 247
        assert [row["year"] for row in info["annual_mae"]] == list(range(2001, 2026))
        series = lab.series(site=1, field=field, year=2001)
        assert series["coverage"] == report["coverage"]
        assert series["series"][0]["origin"] == "2000-12"
        time = np.arange(lab.TEST, lab.MONTHS)
        signal = 13 * (time % 12) + ((time * (5 + i)) % 97) - 48
        actual = [1010, 22.3][i] + (signal + 102) / 100
        np.testing.assert_allclose(values[lab.TEST :, 102, i], actual)
        assert series["series"][0]["actual"] == pytest.approx(actual[0])
        reference = [1010, 22][i] + np.sin(time / (5 + i))
        np.testing.assert_allclose(values[lab.TEST :, -2, i], reference)
        np.testing.assert_allclose(values[lab.TEST :, -1, i], reference + 3)

    # Even a freshly checksummed report must agree with the underlying year mask.
    report["coverage"]["training_target_years"][1] = 1965
    lab._json(output / "report.json", report)
    lab._json(output / "manifest.json", {"report_sha256": lab._digest(output / "report.json")})
    lab._verified.cache_clear()
    with pytest.raises(ValueError, match="chronology"):
        lab._verified(tmp_path, ())


@pytest.mark.parametrize(
    "years",
    [
        None,
        [1951, 1950, *range(1960, 2026)],
        [1950, 1950, *range(1960, 2026)],
        [1947, *range(1960, 2026)],
        [1950.0, *range(1960, 2026)],
        list(range(1982, 2026)),
        [*range(1950, 1991), *range(1992, 2026)],
        list(range(1950, 2025)),
    ],
)
def test_reject_bad_year_lists_before_opening_fields(tmp_path, years):
    lab._json(tmp_path / "index.json", {"years": years})
    with pytest.raises(ValueError, match="ordered, unique years"):
        lab.read_archive(tmp_path)


def test_compact_arrays_and_sources_must_use_the_same_years(tmp_path):
    years = list(range(1980, 2026))
    write_fixture(tmp_path, years)
    index = tmp_path / "index.json"
    meta = json.loads(index.read_bytes())
    meta["years"] = years[1:]
    meta["sources"].pop(0)
    lab._json(index, meta)
    with pytest.raises(ValueError, match="same ordered annual sources"):
        lab.read_archive(tmp_path)
    meta["sources"].pop(len(years) - 1)
    lab._json(index, meta)
    with pytest.raises(ValueError, match="Invalid regional field"):
        lab.read_archive(tmp_path)
