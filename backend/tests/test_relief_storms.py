"""Regression checks use the archived NOAA products, not mock endpoints."""

import csv
from io import BytesIO, StringIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.relief.api import load
from app.relief.build import MISSING, aggregate
from app.storms.archive import archive, parse, validated

client = TestClient(app, base_url="http://testserver/api/v1/")


def test_aggregate_preserves_local_extrema():
    grid = np.array([[2.5, -0.5, 7, 1], [-1, 3, 2, 2]])
    bins = aggregate(grid, 2)
    assert bins["mean"].tolist() == [[1, 3]]
    assert bins["negative"].tolist() == [[2, 0]]
    assert bins["low"].tolist() == [[-1, 1]]
    assert bins["high"].tolist() == [[3, 7]]
    with pytest.raises(ValueError):
        aggregate(grid, 3)


def test_tiles_agree_at_both_resolutions():
    manifest = client.get("relief").json()
    assert manifest["cells"] == 77_760_000
    assert len(set(x["sha256"] for x in manifest["tiles"])) == 6
    for key in ["antilles", "global"]:
        meta, layers = load(key)
        valid = layers["mean"] != MISSING
        assert valid.sum() * meta["samples_per_bin"] == manifest["cells"]
        assert layers["negative"][valid].sum() == manifest["negative_cells"]
        assert (layers["low"] <= layers["mean"]).all()
        assert (layers["mean"] <= layers["high"]).all()


def test_relief_limits_and_section():
    assert client.get("relief/point?lat=72&lon=-72").status_code == 404
    assert client.get("relief/point?lat=nan&lon=-72").status_code == 422
    assert client.get("relief/point?lat=0&lon=-45").json()["samples"] == 64
    assert client.get("relief/point?lat=30&lon=-90").json()["samples"] == 64
    query = "relief/section?lat1=18&lat2=19&lon1=-74&lon2=-74&count=3"
    response = client.get(query).json()
    assert response["length_km"] == pytest.approx(111.195, abs=0.01)
    assert (
        response["points"][1]["mean_m"]
        == client.get("relief/point?lat=18.5&lon=-74").json()["mean_m"]
    )
    assert len(list(csv.DictReader(StringIO(client.get(query + "&format=csv").text)))) == 3
    assert client.get(query.replace("lat2=19", "lat2=18")).status_code == 422


def test_maps_are_real_images_with_missing_coverage_transparent():
    response = client.get("relief/map.png?grid=global&layer=sd")
    with Image.open(BytesIO(response.content)) as image:
        assert image.size == (1440, 720)
        assert image.getpixel((0, 0))[-1] == 0
        assert image.getpixel((420, 290))[-1] == 255
    assert client.get("relief/map.png?layer=bad").status_code == 422


def test_pinned_tracks_and_missing_values():
    data = archive()
    assert len(data) == 1988 and sum(len(x.track) for x in data.values()) == 55524
    assert data["AL011851"].track[0].pressure_hpa is None
    assert any(f.wind_kt is None for s in data.values() for f in s.track)
    with pytest.raises(ValueError):
        validated(b"other release")
    with pytest.raises(ValueError):
        parse(b"AL012025, EXAMPLE, 2,\n")


def test_haiti_search_nearest_and_download():
    args = "?lat=18.5&lon=-74.5"
    r = client.get("storms" + args + "&q=matthew&radius_km=30&order=nearest").json()
    assert r["total"] == 1 and r["results"][0]["id"] == "AL142016"
    d = client.get("storms/AL142016" + args).json()
    p = d["track"][d["nearest_index"]]
    assert p["distance_km"] == r["results"][0]["distance_km"] == 23.85
    assert p["time"] == "2016-10-04T12:00Z"
    csv_text = client.get("storms/AL142016/export.csv").text
    assert len(list(csv.DictReader(StringIO(csv_text)))) == d["fixes"]
    assert client.get("storms/unknown").status_code == 404
    for q in ["start=2020&end=2019", "lat=18", "order=nearest", "limit=90000", "lon=-72&lat=nan"]:
        assert client.get("storms?" + q).status_code == 422
