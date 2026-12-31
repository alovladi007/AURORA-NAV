"""Published model checks on the actual 2025 NOAA comparison, including weights."""

import csv
import io
import json
import shutil

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.wave_model import api, release
from app.wave_model.core import infer, initialize

server = FastAPI()
server.include_router(api.router)
client = TestClient(server)


def test_release_selected_by_validation_and_matches_archive():
    response = client.get("/wave-model/status")
    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["train_through"], data["validation_year"], data["test_year"]) == (2023, 2024, 2025)
    assert data["best_epoch"] == min(data["history"], key=lambda r: r["validation_nll"])["epoch"]
    assert data["weights_sha256"] == release.sha(release.DATA / "weights.npz")
    paired = data["paired"]
    assert paired["pooled"]["n"] == sum(s["n"] for s in paired["by_station"].values())
    for name in ("transformer", "ridge"):
        assert paired["pooled"]["n"] == data["test"][name]["n"]
    assert 0 < paired["at_least_3m"]["n"] < paired["pooled"]["n"]
    assert paired["pooled"]["weeks"] <= 53
    manifest = json.loads((release.DATA / "manifest.json").read_text())
    for name, digest in manifest["implementation"].items():
        assert release.sha(release.APP / name) == digest


def test_weights_reproduce_station_and_target_alignment():
    _, report, saved = api.bundle()
    station = "41043"
    model = initialize(report["seed"])
    with np.load(release.DATA / "weights.npz", allow_pickle=False) as weights:
        assert set(weights.files) == set(model.params)
        model.params.update(dict(weights))
    values = api.observations(station, 2025)
    result = infer(model, values)
    # The archive rounds to five decimals. Allow a small cross-BLAS difference.
    np.testing.assert_allclose(result, saved[station], atol=2e-5, rtol=0, equal_nan=True)
    pairs = np.flatnonzero(np.isfinite(result[:, 0]))
    assert len(pairs) > 0 and pairs.min() >= 6
    np.testing.assert_allclose(result[pairs, 1], values[pairs - 6, 0])


@pytest.mark.parametrize(("month", "days"), [(1, 31), (2, 28), (8, 31), (11, 30)])
def test_export_preserves_gaps_dates_and_shared_errors(month, days):
    path = "/wave-model/41043"
    params = {"month": month}
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    view = response.json()
    download = client.get(path + "/export.csv", params=params)
    assert download.status_code == 200
    assert f"waves-41043-2025-{month:02d}.csv" in download.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(download.text)))
    assert len(rows) == len(view["series"]) == days * 24
    assert rows[0]["time"] == f"2025-{month:02d}-01T00:00:00Z"
    assert rows[-1]["time"] == f"2025-{month:02d}-{days}T23:00:00Z"
    for row, point in zip(rows, view["series"], strict=True):
        assert row["station_id"] == "41043" and row["lead_hours"] == "6"
        assert row["weights_sha256"] == view["weights_sha256"]
        assert row["source_sha256"] == view["source_sha256"]
        assert row["time"] == point["time"] and int(row["paired"]) == point["paired"]
        for col in api.COLUMNS:
            assert (float(row[col]) if row[col] else None) == point[col]
    common = [p for p in view["series"] if p["paired"]]
    if not common:
        assert view["monthly"] is None
        return
    assert len(common) == view["monthly"]["n"]
    for col, score in (
        ("median_m", view["monthly"]["transformer_mae_m"]),
        ("ridge_m", view["monthly"]["ridge"]["mae_m"]),
        ("persistence_m", view["monthly"]["persistence"]["mae_m"]),
    ):
        assert np.mean([abs(p[col] - p["observed_m"]) for p in common]) == pytest.approx(
            score, abs=1.1e-5
        )


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("00000", 404),
        ("alpha", 422),
        ("41043?month=0", 422),
        ("41043/export.csv?month=13", 422),
    ],
)
def test_invalid_selection(path, status):
    assert client.get("/wave-model/" + path).status_code == status


def test_incomplete_and_corrupt_bundle_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DATA", tmp_path)
    assert client.get("/wave-model/status").status_code == 503
    for name in (*release.FILES, "manifest.json"):
        shutil.copyfile(release.DATA / name, tmp_path / name)
    assert client.get("/wave-model/status").status_code == 200
    (tmp_path / "weights.npz").write_bytes(b"truncated")
    assert client.get("/wave-model/41043").status_code == 503
    api._load.cache_clear()
