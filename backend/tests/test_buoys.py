"""Offline regression checks for the released wave archive and hindcast experiment."""

import csv
import io
import json
from datetime import UTC, datetime

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from scipy.io import netcdf_file

from app.buoys import api, archive, build, forecast


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(api.router, prefix="/api/v1")
    with TestClient(app) as session:
        yield session


def test_station_inventory_and_paired_scores():
    catalog = api.catalog()
    assert catalog["train_through"] < catalog["calibration_year"] < catalog["test_year"]
    assert len(catalog["stations"]) == len({s["id"] for s in catalog["stations"]})
    assert catalog["raw_rows"] == sum(s["raw_rows"] for s in catalog["stations"])
    assert catalog["station_years"] == sum(len(s["years"]) for s in catalog["stations"])
    for station in catalog["stations"]:
        station_id = station["id"]
        record = api.details(station_id)
        entries = list(record["years"].values())
        assert station["raw_rows"] == sum(m["raw_rows"] for m in entries)
        assert station["wave_hours"] == sum(m["wave_hours"] for m in entries)
        for item in entries:
            assert item["source_url"] == archive.source_url(station_id, item["year"])
            assert len(item["source_sha256"]) == 64
            for qc in item["qc"].values():
                if not qc.get("absent"):
                    assert qc["valid"] + qc["missing"] + qc["excluded"] == item["raw_rows"]
        values = api.observations(station_id, catalog["test_year"])
        for lead in forecast.HORIZONS:
            model = record["models"][str(lead)]
            estimates = forecast.predict(values, lead, model)
            # Recompute all paired scores directly from the bundled holdout.
            assert forecast.evaluate(values[:, 0], estimates) == record["scores"][str(lead)]
            eligible = np.flatnonzero(np.isfinite(estimates[:, 0]))
            assert eligible.size and eligible.min() >= max(forecast.LAGS) + lead
            np.testing.assert_array_equal(estimates[eligible, 1], values[eligible - lead, 0])
            assert np.all(estimates[eligible, 0] >= 0)
            if model["radius_m"] is not None:
                assert np.all(estimates[eligible, 2] <= estimates[eligible, 0])
                assert np.all(estimates[eligible, 3] >= estimates[eligible, 0])


def test_actual_observations_and_export(client):
    response = client.get("/api/v1/buoys")
    assert response.status_code == 200
    assert response.json()["test_year"] == 2025
    assert "41043" in {s["id"] for s in response.json()["stations"]}
    report = client.get("/api/v1/buoys/41043?year=2025&month=1&horizon=6").json()
    point = report["series"][0]
    # Independent 00 UTC check from 41043h2025.nc, raw Hs 1.56 and 1.62 m.
    assert point["time"] == "2025-01-01T00:00:00Z"
    assert (point["wave_m"], point["wind_ms"], point["sst_c"]) == (1.59, 2.78, 27.3)
    assert point["predicted_m"] is None
    assert report["summary"]["hours"] == 744
    assert report["source_url"].endswith("/41043/41043h2025.nc")
    assert report["history"][-1] == report["summary"]
    assert report["metrics"]["n"] > 744
    response = client.get("/api/v1/buoys/41043/export.csv?month=1&horizon=6")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "41043-2025-01-6h.csv" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 744
    assert rows[0]["predicted_m"] == ""
    assert rows[0]["wave_m"] == "1.59"
    assert rows[-1]["time"] == report["series"][-1]["time"]
    assert rows[-1]["source_sha256"] == report["source_sha256"]
    assert rows[-1]["predicted_m"] == str(report["series"][-1]["predicted_m"])


def test_calendar_gaps_and_non_test_windows(client):
    february = client.get("/api/v1/buoys/41043?year=2024&month=2").json()
    assert len(february["series"]) == 696
    assert february["series"][-1]["time"] == "2024-02-29T23:00:00Z"
    assert february["metrics"] is None
    assert all(p["predicted_m"] is None for p in february["series"])
    missing = client.get("/api/v1/buoys/42059?year=2025&month=8").json()
    assert missing["station"]["wave_months"]["2025"] == [4, 5]
    assert missing["summary"]["wave_hours"] == 0
    assert missing["summary"]["mean_wave_m"] is None
    assert missing["summary"]["mean_energy_j_m2"] is None
    assert all(p["wave_m"] is None for p in missing["series"])
    assert client.get("/api/v1/buoys/42058?year=2022").status_code == 404


@pytest.mark.parametrize(
    "suffix,status",
    [
        ("00000", 404),
        ("4104A", 422),
        ("41043?month=13", 422),
        ("41043?year=2026", 404),
        ("41043?year=1900", 422),
        ("41043/export.csv?horizon=5", 422),
    ],
)
def test_reject_invalid_query(client, suffix, status):
    assert client.get(f"/api/v1/buoys/{suffix}").status_code == status


def test_hindcasts_cannot_read_future_or_compress_gaps():
    values = api.observations("41043", 2025)
    model = api.details("41043")["models"]["6"]
    original = forecast.predict(values, 6, model)
    t = int(np.flatnonzero(np.isfinite(original[:500, 0]))[-1])
    changed = values.copy()
    changed[t - 6 + 1 :] = np.nan
    np.testing.assert_array_equal(forecast.predict(changed, 6, model)[: t + 1], original[: t + 1])
    changed[t - 6 - 3, 0] = np.nan
    assert np.isnan(forecast.predict(changed, 6, model)[t]).all()
    fallback = values.copy()
    fallback[:, 1] = np.nan
    expected = forecast.predict(values, 6, {"wave": model["wave"]})[:, 0]
    np.testing.assert_array_equal(forecast.predict(fallback, 6, model)[:, 0], expected)


def test_held_out_year_does_not_affect_fit_or_calibration():
    data = {year: api.observations("41043", year) for year in (2023, 2024, 2025)}
    fitted, scores = build.experiment(data.__getitem__, sorted(data), 2025)
    data[2025].fill(np.nan)
    repeated, empty = build.experiment(data.__getitem__, sorted(data), 2025)
    assert scores["6"] is not None and empty["6"] is None
    assert fitted == repeated
    assert fitted["6"]["wave"]["train_n"] <= len(data[2023]) - 30


def test_energy_averages_squares_and_preserves_calm_water():
    # Analytical test fixture, not part of the archive.
    values = np.full((4, 5), np.nan)
    values[:3, 0] = [0, 1, 2]
    result = api.summarize(2024, values)
    assert result["wave_hours"] == 3 and result["wind_hours"] == 0
    assert result["mean_wave_m"] == 1 and result["mean_wind_ms"] is None
    assert result["mean_energy_j_m2"] == round(1025 * 9.80665 * (5 / 3) / 16, 3)


def _make_netcdf(path, station="41043", year=2024, unit=b"meters"):
    """Small analytic fixture testing duplicate, missing and physically invalid samples."""
    with netcdf_file(path, "w") as file:
        file.station = station
        file.comment = "QC unit test"
        file.createDimension("time", 7)
        file.createDimension("location", 1)
        for name, value in (("latitude", 21), ("longitude", -65)):
            file.createVariable(name, "f", ("location",))[:] = [value]
        time = file.createVariable("time", "i", ("time",))
        time.units = b"seconds since 1970-01-01 00:00:00 UTC"
        epoch = int(datetime(year, 1, 1, tzinfo=UTC).timestamp())
        time[:] = epoch + np.array([0, 0, 600, 3600, 7200, 10800, 14400])
        wave = file.createVariable("wave_height", "f", ("time",))
        wave.units = unit
        wave._FillValue = np.float32(99)
        wave[:] = [1, 3, 6, 99, -2, np.nan, 0]


def test_convert_local_file_and_verify_shard(tmp_path):
    path = tmp_path / "41043h2024.nc"
    _make_netcdf(path)
    packed, meta = archive.acquire(tmp_path, "41043", 2024, offline=True)
    values = archive.decode(packed, 2024)
    assert len(values) == 8784
    np.testing.assert_array_equal(values[:5, 0], [4, np.nan, np.nan, np.nan, 0])
    assert np.isnan(values[:, 1:]).all()
    assert meta["duplicate_rows"] == 1 and meta["raw_rows"] == 7
    assert meta["qc"]["wave_height"] == {"valid": 4, "excluded": 1, "missing": 2, "hours": 2}
    path.unlink()
    assert archive.acquire(tmp_path, "41043", 2024, offline=True)[1] == meta
    packed[0, 0] += 1
    np.savez_compressed(tmp_path / "41043h2024.npz", values=packed, meta=json.dumps(meta))
    with pytest.raises(ValueError, match="Invalid station-year cache"):
        archive.acquire(tmp_path, "41043", 2024, offline=True)
    with pytest.raises(FileNotFoundError):
        archive.acquire(tmp_path, "41043", 2020, offline=True)


@pytest.mark.parametrize("args", [{"year": 2023}, {"station": "41044"}, {"unit": b"feet"}])
def test_reject_inconsistent_netcdf(tmp_path, args):
    path = tmp_path / "input.nc"
    _make_netcdf(path, **args)
    with pytest.raises(ValueError):
        archive.convert(path, "41043", 2024)


def test_offline_refit_is_reproducible_and_preserves_published_results(tmp_path):
    target = tmp_path / "refit"

    def fetch(station, year):
        return archive.archived(archive.DATA, station, year)

    first = min(api.details("41043")["station"]["years"])
    result = build.build(target, ["41043"], first, 2025, fetch)
    assert result["stations"] == [api.details("41043")["station"]]
    reloaded = json.loads((target / "41043.json").read_text())
    original = api.details("41043")
    assert reloaded["scores"] == original["scores"]
    for h in original["models"]:
        for mode in forecast.FEATURES:
            np.testing.assert_allclose(
                reloaded["models"][h][mode]["coefficients"],
                original["models"][h][mode]["coefficients"],
                atol=1e-9,
            )
    with pytest.raises(FileExistsError):
        build.build(target, ["41043"], first, 2025, fetch)


def test_utc_overlap_is_counted_and_not_folded_into_december(tmp_path):
    path = tmp_path / "edge.nc"
    _make_netcdf(path)
    with netcdf_file(path, "a") as nc:
        nc.variables["time"][0] -= 600
    packed, meta = archive.convert(path, "41043", 2024)
    data = archive.decode(packed, 2024)
    assert meta["outside_year_rows"] == 1
    assert meta["qc"]["wave_height"]["excluded"] == 2
    assert data[0, 0] == 4.5
    assert np.isnan(data[-1]).all()


def test_benchmark_uses_paired_weights_and_exposes_station_provenance(client):
    response = client.get("/api/v1/buoys/benchmark")
    assert response.status_code == 200
    result = response.json()
    station_scores = [s["6"] for s in result["by_station"].values()]
    pooled = result["pooled"]["6"]
    assert pooled["n"] == sum(s["n"] for s in station_scores)
    assert pooled["mae_m"] == pytest.approx(
        sum(s["n"] * s["mae_m"] for s in station_scores) / pooled["n"], abs=1e-6
    )
    assert pooled["rmse_m"] == pytest.approx(
        np.sqrt(sum(s["n"] * s["rmse_m"] ** 2 for s in station_scores) / pooled["n"]), abs=1e-6
    )
    source = client.get("/api/v1/buoys/41043/provenance").json()
    assert source["scores"] == result["by_station"]["41043"]
    for mode in forecast.FEATURES:
        assert len(source["experiment"]["features"][mode]) == len(
            source["models"]["6"][mode]["coefficients"]
        )


def test_feature_export_matches_scored_prediction_origins(tmp_path):
    import gzip

    from app.buoys.export import export

    target = tmp_path / "table.csv.gz"
    count = export(archive.DATA, target, 6, "test", ["42059"])
    assert count == api.details("42059")["scores"]["6"]["n"]
    with gzip.open(target, "rt") as data:
        rows = list(csv.DictReader(data))
    assert len(rows) == count
    assert {r["split"] for r in rows} == {"test"}
    for row in rows:
        t = datetime.fromisoformat(row["origin_utc"])
        future = datetime.fromisoformat(row["target_utc"])
        assert t.year == future.year == 2025 and (future - t).total_seconds() == 6 * 3600
    with pytest.raises(FileExistsError):
        export(archive.DATA, target, 6, "train", ["42059"])
    with pytest.raises(ValueError):
        export(archive.DATA, tmp_path / "other.csv.gz", 6, "test", ["00000"])


def test_catalog_excludes_rolling_aggregate_and_other_stations():
    xml = b"""<catalog xmlns="https://www.unidata.ucar.edu/">
      <dataset urlPath="data/stdmet/41043/41043h2012.nc" />
      <dataset urlPath="data/stdmet/41043/41043h2010.nc" />
      <dataset urlPath="data/stdmet/41043/41043h9999.nc" />
      <dataset urlPath="data/stdmet/41043/41043.ncml" />
      <dataset urlPath="data/stdmet/42060/42060h2020.nc" />
    </catalog>"""
    assert archive.listed_years("41043", xml) == [2010, 2012]
    with pytest.raises(ValueError):
        archive.listed_years("41040", xml)
    with pytest.raises(ValueError):
        archive.source_url("../41", 2012)


def test_seasonal_reference_is_sensor_specific_and_past_only():
    summaries = api.history("41043", 8)
    now = summaries[-1]
    reference = api.seasonal_context(now, summaries)
    chosen = [
        row
        for row in summaries
        if row["year"] < now["year"] and row["wave_hours"] >= 0.75 * row["hours"]
    ]
    assert reference["wave_m"]["years"] == [r["year"] for r in chosen]
    assert reference["wave_m"]["anomaly"] == round(
        now["mean_wave_m"] - np.mean([row["mean_wave_m"] for row in chosen]), 3
    )
    sparse = api.seasonal_context({**now, "wave_hours": 2}, summaries)
    assert sparse["wave_m"]["anomaly"] is None
    assert sparse["sst_c"] == reference["sst_c"]
    first = api.seasonal_context(summaries[0], summaries)
    assert first["wave_m"] == {"reference_mean": None, "anomaly": None, "years": []}


def test_missing_or_inconsistent_release_does_not_reuse_cached_readings(
    client, tmp_path, monkeypatch
):
    assert client.get("/api/v1/buoys/41043").status_code == 200
    monkeypatch.setattr(api, "DATA", tmp_path)
    assert client.get("/api/v1/buoys").status_code == 503
    (tmp_path / "index.json").write_text("{}")
    assert client.get("/api/v1/buoys").status_code == 503
    (tmp_path / "index.json").write_bytes((archive.DATA / "index.json").read_bytes())
    assert client.get("/api/v1/buoys").status_code == 200
    (tmp_path / "41043.json").write_text("{}")
    assert client.get("/api/v1/buoys/41043").status_code == 503


def test_bounded_download_retries_transient_error_and_rejects_oversized_input(
    monkeypatch, tmp_path
):
    from urllib.error import HTTPError

    url = archive.source_url("41043", 2025)
    target = tmp_path / "download.nc"
    responses = [HTTPError(url, 503, "maintenance", {}, None), io.BytesIO(b"small")]

    def respond(request_url, timeout):
        assert request_url == url and timeout > 0
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(archive.time, "sleep", lambda delay: None)
    monkeypatch.setattr(archive, "urlopen", respond)
    archive.download(url, target)
    assert target.read_bytes() == b"small" and not responses
    monkeypatch.setattr(archive, "LIMIT", 5)
    responses.append(io.BytesIO(b"larger"))
    with pytest.raises(ValueError, match="exceeds"):
        archive.download(url, target)


def test_interrupted_build_preserves_prior_outputs(tmp_path):
    def fetch(station, year):
        if year == 2024:
            raise OSError("upstream failure")
        return archive.archived(archive.DATA, station, year)

    target = tmp_path / "incomplete"
    with pytest.raises(OSError, match="upstream failure"):
        build.build(target, ["41043"], 2023, 2025, fetch)
    assert not target.exists()
    assert not list(tmp_path.iterdir())


def test_annual_and_geographic_validation_report():
    import hashlib

    report = json.loads((archive.DATA / "validation.json").read_text())
    latest = report["rolling"]["2025"]
    assert latest["pooled"] == api.catalog()["benchmark"]
    for year, fold in report["rolling"].items():
        assert fold["train_through"] + 1 == fold["calibration_year"] == int(year) - 1
        assert not (set(fold["stations"]) & set(fold["excluded_stations"]))
    external = report["coastal_transfer"]
    assert not set(external["test_stations"]) & set(external["train_stations"])
    assert set(external["test_stations"]) == build.PARTNERS
    assert external["train_through"] < external["test_year"]
    for station in external["test_stations"]:
        test = api.observations(station, external["test_year"])
        results = forecast.predict(test, 6, external["models"]["6"])
        assert np.isnan(results[:, 2:]).all()
        assert forecast.evaluate(test[:, 0], results) == external["by_station"][station]["6"]
    digest = hashlib.sha256()
    for card in sorted(api.catalog()["stations"], key=lambda item: item["id"]):
        station = card["id"]
        for year in card["years"]:
            _, meta = archive.archived(archive.DATA, station, year)
            digest.update(f"{station}/{year}/{meta['hourly_sha256']}\n".encode("ascii"))
    assert digest.hexdigest() == report["observations_sha256"]
