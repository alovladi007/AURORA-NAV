"""Offline integration, source format, physical-domain and reproducibility tests."""

import csv
import gzip
import io
import json
from itertools import islice

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.hydrography.api import router
from app.hydrography.atlas import NoCoverage, Unavailable, read_release, summarize
from app.hydrography.build import build, read_field
from app.hydrography.dataset import (
    DEFAULT_DATA,
    DEFAULT_PERIOD,
    MISSING_COUNT,
    MISSING_VALUE,
    Bounds,
    url_for,
)
from app.hydrography.physics import estimated_speed, mackenzie
from app.hydrography.research import benchmark, export, qa_rows, verify
from app.sim.ocean_environment import OceanEnvironment
from app.sim.svp import compute_sound_speed, generate_svp_profile

WEST_HAITI = {"lat": 18.5, "lon": -74.5}


@pytest.fixture(scope="module")
def release():
    return read_release(DEFAULT_DATA)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AURORA_HYDROGRAPHY_DIR", str(DEFAULT_DATA))
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        yield client


def test_release_integrity_and_support(release):
    assert verify(release) == {
        "fields": 15,
        "source_archives": 60,
        "profiles": 20235,
        "paired_levels": 1184262,
        "levels_with_both_local_counts": 920112,
        "within_sound_speed_domain": 1175210,
    }
    for item in release.manifest["shards"]:
        for source in item["sources"].values():
            assert source["url"].startswith("https://www.ncei.noaa.gov/")
            assert source["rejected_values"] == 0
            assert source["bytes"] > 0
            assert len(source["sha256"]) == 64


def test_api_contract_and_depth_axes(client):
    api = client.get("/openapi.json").json()["paths"]
    assert len([p for p in api if p.startswith("/hydrography/")]) == 8
    catalog = client.get("/hydrography/catalog").json()
    assert catalog["months"] == list(range(13))
    assert catalog["periods"]["1971-2000"] == [0]
    assert catalog["max_distance_km"] == 120
    for site in catalog["sites"]:
        column = client.get("/hydrography/profile", params=site).json()
        assert column["distance_km"] == 0
    for month, size, deepest in ((0, 102, 5500), (2, 57, 1500)):
        axis = client.get("/hydrography/depths", params={"month": month}).json()["depths_m"]
        assert len(axis) == size
        assert axis == sorted(set(axis))
        assert axis[0] == 0 and axis[-1] == deepest


def test_annual_western_haiti_matches_noaa_and_csv(client):
    profile = client.get("/hydrography/profile", params=WEST_HAITI).json()
    assert profile["distance_km"] == 0
    assert len(profile["levels"]) == 65
    assert profile["levels"][0] == {
        "temperature_c": 28.079,
        "salinity": 35.675,
        "sound_speed_m_s": 1542.018,
        "temperature_count": 100,
        "salinity_count": 17,
        "depth_m": 0,
    }
    assert profile["summary"]["max_depth_m"] == 1900
    assert profile["summary"]["min_sound_speed_depth_m"] == 1050
    assert profile["summary"]["thermocline_depth_m"] == 162.5
    provenance = client.get("/hydrography/provenance").json()["shards"]
    assert profile["sha256"] == provenance[0]["sha256"]
    response = client.get("/hydrography/profile.csv", params=WEST_HAITI)
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == len(profile["levels"])
    for row, level in zip(rows, profile["levels"]):
        assert row["sha256"] == profile["sha256"]
        for key, value in level.items():
            assert row[key] == ("" if value is None else str(value))


def test_missing_count_remains_null_and_nearest_is_explicit(client):
    response = client.get("/hydrography/profile?lat=19.49&lon=-73.51").json()
    assert response["lat"] == 19.5 and response["lon"] == -73.5
    assert response["requested_lat"] == 19.49
    assert 1 < response["distance_km"] < 2
    assert response["levels"][0]["salinity_count"] is None
    assert response["levels"][0]["salinity"] == 35.748
    assert len(response["warnings"]) >= 2


@pytest.mark.parametrize(
    "path,status",
    [
        ("profile?lat=0&lon=0", 404),
        ("profile?lat=2.5&lon=-60.5", 404),
        ("profile?lat=-91&lon=0", 422),
        ("profile?lat=nan&lon=-74.5", 422),
        ("profile?lat=18.5&lon=-74.5&month=13", 422),
        ("profile?lat=18.5&lon=-74.5&period=1971-2000&month=12", 404),
        ("grid?depth_m=15&south=20&north=10", 422),
        ("grid?month=7&depth_m=1600", 404),
        ("cycle?lat=18.5&lon=-74.5&depth_m=11", 404),
    ],
)
def test_invalid_inputs_and_missing_climatologies(client, path, status):
    assert client.get(f"/hydrography/{path}").status_code == status


def test_grid_cycle_and_comparison_agree_with_profiles(client):
    point = client.get("/hydrography/grid?south=18&north=19&west=-75&east=-74").json()
    assert len(point["points"]) == 1
    assert point["points"][0]["temperature_c"] == 28.079
    cycle = client.get("/hydrography/cycle", params=WEST_HAITI).json()
    assert not cycle["missing_months"]
    assert [row["month"] for row in cycle["months"]] == list(range(1, 13))
    assert cycle["months"][0]["temperature_c"] == 26.973
    for item in cycle["months"]:
        monthly = client.get(
            "/hydrography/profile", params={**WEST_HAITI, "month": item["month"]}
        ).json()
        assert monthly["levels"][0]["salinity"] == item["salinity"]
    difference = client.get("/hydrography/compare", params=WEST_HAITI).json()
    assert difference["levels"][0] == {
        "depth_m": 0,
        "delta_temperature_c": 0.277,
        "delta_salinity": -0.198,
        "delta_sound_speed_m_s": 0.394,
    }
    zero = client.get(
        "/hydrography/compare", params={**WEST_HAITI, "reference_period": DEFAULT_PERIOD}
    ).json()
    assert all(item["delta_temperature_c"] == 0 for item in zero["levels"])


def test_svp_mackenzie_nine_terms_scalar_vector_and_model_limits():
    # Independent substitution at T=10, S=35, D=1000, including the cubic depth term.
    assert compute_sound_speed(10.0, 35.0, 1000.0) == pytest.approx(1506.263761)
    assert mackenzie(10.0, 35.0, np.array([1000], dtype=np.int16))[0] == pytest.approx(1506.263761)
    assert estimated_speed(10, 35, 1000) == 1506.264
    assert estimated_speed(30.01, 35, 12) is None
    assert estimated_speed(27, 24, 10) is None
    assert estimated_speed(10, 35, -1) is None
    assert estimated_speed(10, 35, 8001) is None
    assert estimated_speed(2, 25, 8000) is not None
    assert generate_svp_profile(np.array([0, 1])).dtype == np.float64
    for limit in (-50.0, -200.0):
        profile = OceanEnvironment().get_sound_velocity_profile(np.zeros(3), 0.0, limit)
        assert np.isfinite(profile.velocities_ms).all()
        assert profile.velocities_ms[-1] == pytest.approx(
            compute_sound_speed(profile.temperature_c[-1], 35.0, -limit)
        )


def test_summary_does_not_bridge_gaps_or_invent_speeds():
    levels = [
        {"depth_m": 10, "temperature_c": 31, "sound_speed_m_s": None},
        {"depth_m": 20, "temperature_c": 30.5, "sound_speed_m_s": None},
    ]
    summary = summarize(levels, np.array([2, 4]))
    assert summary["thermocline_depth_m"] is None
    assert summary["min_sound_speed_depth_m"] is None
    assert summary["min_sound_speed_m_s"] is None


def test_missing_data_fails_closed(client, monkeypatch, tmp_path):
    monkeypatch.setenv("AURORA_HYDROGRAPHY_DIR", str(tmp_path))
    assert client.get("/hydrography/catalog").status_code == 503
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    assert client.get("/hydrography/profile", params=WEST_HAITI).status_code == 503


def _source(raw, name, label, depths, row):
    filename = url_for(DEFAULT_PERIOD, 0, name).split("/")[-1]
    path = raw / filename
    with gzip.open(path, "wt", encoding="ascii") as stream:
        stream.write(f"#WOA23 one-degree ANNUAL {name.split('_')[0]} {label}\n")
        stream.write("#COMMA SEPARATED LATITUDE, LONGITUDE, AND VALUES AT DEPTHS (M):")
        stream.write(",".join(map(str, depths)) + "\n")
        stream.write(f"18.500,-74.500,{row}\n")
    return path


def test_offline_release_build_pinning_and_corruption_handling(tmp_path, release):
    # The three shallowest cells from the real western Haiti annual WOA23 profile.
    depths = release.load().depth
    for name, row in [
        ("temperature", "28.079,28.112,28.111"),
        ("salinity", "35.675,35.825,35.970"),
        ("temperature_count", "100.000,100.000,102.000"),
        ("salinity_count", "17.000,1.000,3.000"),
    ]:
        label = "Data distribution" if name.endswith("_count") else "Climatological mean"
        _source(tmp_path, name, label, depths, row)
    destination = tmp_path / "release"
    bounds = Bounds(18, -75, 19, -74)
    build(destination, bounds, True, False, tmp_path)
    local = read_release(destination)
    assert (
        local.load().profile(**WEST_HAITI)["levels"]
        == release.load().profile(**WEST_HAITI)["levels"][:3]
    )
    with pytest.raises(NoCoverage):
        local.load(month=1)
    assert benchmark(local, 3)["levels_read"] == 9
    qa = tmp_path / "qa.jsonl"
    assert export(local, qa, qa=True) == 1
    assert json.loads(qa.read_text())["url"].startswith("https://doi.org/")
    with pytest.raises(FileExistsError):
        export(local, qa, qa=True)
    assert export(local, tmp_path / "observations.csv", qa=False) == 3
    assert export(local, tmp_path / "observations.csv.gz", qa=False) == 3
    with gzip.open(tmp_path / "observations.csv.gz", "rb") as stream:
        assert stream.read() == (tmp_path / "observations.csv").read_bytes()
    manifest = destination / "manifest.json"
    before = manifest.read_bytes()
    _source(tmp_path, "temperature", "Climatological mean", depths, "28.079,28.112")
    with pytest.raises(ValueError, match="changed archive"):
        build(destination, bounds, True, False, tmp_path, manifest)
    assert before == manifest.read_bytes()
    corrupted = tmp_path / "corrupt"
    corrupted.mkdir()
    (corrupted / "manifest.json").write_bytes(before)
    (corrupted / local.load().source.path.name).write_bytes(b"corrupt")
    with pytest.raises(Unavailable, match="integrity"):
        read_release(corrupted).load()


@pytest.mark.parametrize(
    "name,label,tokens,expected",
    [
        ("temperature", "Climatological mean", "28.079,,nan,999", MISSING_VALUE),
        ("salinity_count", "Data distribution", "17.000,,-1,3.2", MISSING_COUNT),
    ],
)
def test_ingestion_rejects_invalid_values_and_preserves_gaps(
    tmp_path, release, name, label, tokens, expected
):
    depths = release.load().depth
    path = _source(tmp_path, name, label, depths, tokens)
    _, data, stats = read_field(path, name, 0, Bounds(18, -75, 19, -74))
    assert np.all(data[0, 1:] == expected)
    assert stats["rejected_values"] == 2
    with pytest.raises(ValueError, match="Expected"):
        read_field(path, name, 1, Bounds())


def test_qa_uses_geographic_groups_with_stable_provenance(release):
    first = list(islice(qa_rows(release), 12))
    assert len({row["id"] for row in first}) == len(first)
    for row in first:
        assert row["group"].startswith("woa23-cellblock-")
        assert row["sha256"] == release.load().source.digest
        assert row["question"] and row["answer"]
