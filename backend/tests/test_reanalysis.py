"""Offline checks for NOAA PSL / HURDAT2 annual reductions and published releases."""

import calendar
import csv
import hashlib
import json
import re
import sys
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from io import StringIO
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.reanalysis import BASE, FIELDS, FIRST, LAST, SITES, api, build
from app.storms.archive import SHA256, archive

ROOT = "/api/v1/reanalysis"
SIX_HOURS = timedelta(hours=6)
CALENDAR = list(range(1948, 2026))
PAIRED = [1949, 1950, 1952, 1953, 1954, 1958, 1960, 1979, 1987, 1988, *range(1991, 2026)]
# Pinned raw NOAA file digests and packed monthly values from independent annual
# cache files. These detect shifts in both compact indexing and source attribution.
ANNUAL_HASHES = {
    ("slp", 1991): (
        "caef4e625065f5b78857c9d31641887363e5fb118a9eea52fff60b1b5c652273",
        "005d0fc3fc6d997f9407124c7232cca3cbc59b7382639fd64c9b2b13fd390c32",
    ),
    ("air", 1991): (
        "0d28b85bb44e604145422d94dca2430cdff644f0968d4d2e2f4d8f191de0c6db",
        "0d07387c6eff1d10d81f09dbd07b7ac2a5c634c8423dac0b839fae18dd2dfcd8",
    ),
    ("slp", 2000): (
        "8cb9c04364dd8489130921c8b5a620d022a1a62196b66c7d05b5ff3b0df86bd5",
        "921ef64860ae3f8a418733c00fff6041a7dcd050ae1eeaedc0cf6d06186f9d1e",
    ),
    ("air", 2000): (
        "813d78befee417fd4bd9379f4b843569412a8dd8ca34b8810d761536ca915b1b",
        "e72597237935b1ac7ed2ca78a68dfa07b4d1b4ac978cd2c45a6ac2d9eb9ff9ec",
    ),
    ("slp", 2024): (
        "ea0a82840fb6491801ea98369725915fdf05a2b3dce7f02c32e993db2f4be814",
        "acac93d0d12d7bc93cfc85cff2671e1ee970eab055ed7570f7367792adc67b02",
    ),
    ("air", 2024): (
        "e7ebad138b65797a42b9de49294924f9ac1ce31a45b51598420fc7c5834cf0b1",
        "7435b383d74f08512df51a8bca746ed8d30abd79a70307f6a2343f4f20219154",
    ),
    ("slp", 2025): (
        "3539d31afd518ad619ef8684249a1a3051f95b4d8819d3627392f8bb2246d91a",
        "670f9031fabcba7487d95b90567f2b92a532e0c841074ca64d2e4214d96ffe19",
    ),
    ("air", 2025): (
        "f45a0972fe52be5d8eafa4fa40f464f286e0e92a7587d33fb27aebc72f654845",
        "d631b05a0f2cc5d96fdcf41fe8a3bd9cc890cf7cb6a07abd65fcacf254b6b3c9",
    ),
}


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(api.router, prefix="/api/v1")
    with TestClient(app) as http:
        yield http


def get(client, path="", **params):
    response = client.get(ROOT + path, params=params)
    assert response.status_code == 200, response.text[:300]
    return response.json()


class _AnnualPressure:
    """Generate one small slice at a time, with separate time, row and column signals."""

    shape = (1464, 73, 144)
    dtype = np.dtype("float32")

    def __init__(self):
        self.attrs = {"units": b"Pascals", "level_desc": b"Sea Level"}

    def __getitem__(self, key):
        t = np.arange(self.shape[0], dtype=np.float32)[key, None, None]
        y = np.arange(73, dtype=np.float32)[None, :, None]
        x = np.arange(144, dtype=np.float32)[None, None, :]
        # The step after 29 February changes the field by 10 hPa.
        return 100_000.0 + (t % 4) * 100 + (t >= 240) * 1000 + y * 20 + x * 50


class _Clock:
    attrs = {"units": b"hours since 1800-01-01 00:00:00"}

    def __init__(self):
        self.hours = (datetime(2000, 1, 1) - datetime(1800, 1, 1)).days * 24 + 6 * np.arange(1464)

    def __getitem__(self, key):
        return self.hours[key]


@pytest.fixture
def annual():
    return dict(
        lat=np.linspace(90, -90, 73),
        lon=np.arange(144) * 2.5,
        slp=_AnnualPressure(),
        time=_Clock(),
    )


def test_reducer_keeps_leap_day_offsets_sd_and_exact_utc_matches(annual, monkeypatch):
    def fix(time):
        return SimpleNamespace(time=time, lat=17.5, lon=-72.5)

    track = [
        fix("1999-12-31T18:00Z"),
        fix("2000-01-01T00:00Z"),
        fix("2000-02-29T12:30Z"),
        fix("2000-02-29T18:00Z"),
        fix("2000-03-01T00:00Z"),
        fix("2000-12-31T18:00Z"),
    ]
    storm = SimpleNamespace(id="AL011999", track=track)
    monkeypatch.setattr(build, "archive", lambda: {storm.id: storm})
    assert list(build.track_indices(1999)) == [(storm.id, 0, 1459, 29, 115)]
    reduced = build.reduce_grid(annual, "slp", 2000)
    assert reduced["snapshots"] == 1464
    assert reduced["monthly"].shape == (12, 4, 13, 19)
    # Regional [5, 7] is global [29, 115], the second retained site.
    assert reduced["monthly"][1, :, 5, 7].tolist() == [6480, 6330, 6630, 112]
    assert reduced["monthly"][2, :, 5, 7].tolist() == [7480, 7330, 7630, 112]
    assert reduced["sites"][239:241, 1].tolist() == [6630, 7330]
    assert reduced["track_ids"].tolist() == [
        b"AL011999/1",
        b"AL011999/3",
        b"AL011999/4",
        b"AL011999/5",
    ]
    assert reduced["track"].tolist() == [6330, 6630, 7330, 7630]
    # Symmetry puts the global mean at row 36 and column 71.5.
    assert reduced["global_mean"][0] == pytest.approx(1044.45, abs=0.001)


def test_preflight_rejects_shifted_time_grid_and_packed_data(annual):
    assert build.check_structure(annual, "slp", 2000) == 1464
    with pytest.raises(ValueError, match="grid"):
        build.check_structure({**annual, "lat": annual["lat"][::-1]}, "slp", 2000)
    annual["time"].hours[240] += 6
    with pytest.raises(ValueError, match="timeline"):
        build.check_structure(annual, "slp", 2000)
    annual["time"].hours[240] -= 6
    annual["slp"].attrs["level_desc"] = b"Surface"
    with pytest.raises(ValueError, match="vertical level"):
        build.check_structure(annual, "slp", 2000)
    annual["slp"].attrs["scale_factor"] = 0.1
    with pytest.raises(ValueError, match="Packed"):
        build.check_structure(annual, "slp", 2000)


def test_units_packing_grid_boundaries_and_weights():
    for field, raw, expected, offset in (
        ("slp", [95000, 101325], [950, 1013.25], 1000),
        ("air", [268.15, 298.15], [-5, 25], 0),
    ):
        values = build.convert(np.asarray(raw, dtype=float), field)
        np.testing.assert_allclose(values, expected)
        np.testing.assert_allclose(api.decode(build.quantize(values, offset), field), expected)
    for bad in (np.nan, np.inf, -9999, 1e20):
        with pytest.raises(ValueError):
            build.convert(np.array([bad]), "air")
    with pytest.raises(ValueError):
        build.quantize([327.68])
    assert api.location(30, -90) == (0, 0)
    assert api.location(0, -45) == (12, 18)
    assert api.location(28.75, -86.25) == (0, 2)  # Halfway ties go to even indices.
    assert build.WEIGHTS.sum() == pytest.approx(1)
    np.testing.assert_allclose(build.WEIGHTS, build.WEIGHTS[::-1])
    fraction = (np.sin(np.deg2rad(31.25)) - np.sin(np.deg2rad(-1.25))) / 2
    assert build.WEIGHTS[build.REGION[0]].sum() == pytest.approx(fraction)


def _write_year(directory, field, year, ids=()):
    """Tiny test cache with a distinct constant per month and a leap-aware site axis."""
    url = f"{BASE}{FIELDS[field][0]}.{year}.nc"
    counts = [calendar.monthrange(year, m)[1] * 4 for m in range(1, 13)]
    meta = dict(
        version=1,
        field=field,
        year=year,
        source_url=url,
        source_sha256=hashlib.sha256(url.encode()).hexdigest(),
        track_sha256=SHA256,
        bytes=100,
        time_steps=sum(counts),
        cells=sum(counts) * 73 * 144,
        track_matches=len(ids),
    )
    packed = np.arange(1, 13, dtype="<i2") + (year - 1900) * 10
    monthly = np.zeros((12, 4, 13, 19), dtype="<i2")
    monthly[:, :3] = packed[:, None, None, None]
    sites = np.repeat(packed, counts)[:, None].repeat(len(SITES), axis=1)
    means = (packed / 100 + (1000 if field == "slp" else 0)).astype("<f4")
    np.savez_compressed(
        directory / f"{field}-{year}.npz",
        meta=json.dumps(meta),
        monthly=monthly,
        sites=sites,
        global_mean=means,
        belt_mean=means,
        track_ids=np.array(ids, dtype="S14"),
        track=np.full(len(ids), packed[0], dtype="<i2"),
    )


def _crossing_storm():
    fixes = [
        SimpleNamespace(time=t, lat=17.5, lon=-72.5, wind_kt=50, pressure_hpa=990)
        for t in ("1990-12-31T18:00Z", "1991-01-01T00:00Z", "1991-01-01T03:00Z")
    ]
    return {"AL011990": SimpleNamespace(id="AL011990", name="TEST", track=fixes)}


@pytest.fixture(scope="module")
def paired_cache(tmp_path_factory):
    cache = tmp_path_factory.mktemp("paired")
    for year in PAIRED:
        for field in FIELDS:
            _write_year(cache, field, year, ["AL011990/1"] if year == 1991 else [])
    # Unpaired files and partial downloads must never enter a publication.
    (cache / "slp-1948.npz").write_bytes(b"orphan")
    (cache / "air-1948.part").touch()
    (cache / "air-1990.npz").write_bytes(b"orphan")
    return cache


@pytest.fixture(scope="module")
def subset(paired_cache, tmp_path_factory):
    output = tmp_path_factory.mktemp("release")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(build, "archive", _crossing_storm)
        patch.setattr(build, "import_one", lambda *a, **kw: pytest.fail("Unexpected import"))
        patch.setattr(build, "urlopen", lambda *a, **kw: pytest.fail("Unexpected download"))
        patch.setattr(
            sys, "argv", ["build", "--cache", str(paired_cache), "--publish-available", str(output)]
        )
        build.main()
    return output


def use_release(monkeypatch, directory, storm_source=_crossing_storm):
    # Keep process caches for the real release isolated from the miniature fixture.
    monkeypatch.setattr(api, "DATA", directory)
    monkeypatch.setattr(api, "archive", storm_source)
    monkeypatch.setattr(build, "archive", storm_source)
    for name, size in (("manifest", 1), ("matches", 1), ("load", 2)):
        monkeypatch.setattr(api, name, lru_cache(maxsize=size)(getattr(api, name).__wrapped__))


def test_inconsistent_tracks_never_publish_a_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "FIRST", 1991)
    monkeypatch.setattr(build, "archive", _crossing_storm)
    _write_year(tmp_path, "slp", 1991, ["AL011990/0"])
    _write_year(tmp_path, "air", 1991, ["AL011990/1"])
    with pytest.raises(ValueError, match="alignment"):
        build.publish(tmp_path, tmp_path / "out")
    assert not (tmp_path / "out" / "index.json").exists()


def test_strict_publication_requires_every_year(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "archive", _crossing_storm)
    with pytest.raises(FileNotFoundError):
        build.publish(tmp_path, tmp_path / "out")
    assert not (tmp_path / "out" / "index.json").exists()


def test_complete_v1_layout_and_failed_replacement(tmp_path, monkeypatch, client):
    monkeypatch.setattr(build, "archive", lambda: {})
    output = tmp_path / "release"
    for year in CALENDAR:
        for field in FIELDS:
            _write_year(tmp_path, field, year)
    build.publish(tmp_path, output)
    saved = {f.name: f.read_bytes() for f in output.iterdir()}
    assert "years" not in json.loads(saved["index.json"])
    use_release(monkeypatch, output, storm_source=lambda: {})
    info = get(client)
    assert info["complete"] and info["years"] == CALENDAR and info["year_count"] == 78
    assert info["missing_years"] == [] and info["cells"] == 2_395_895_040
    assert get(client, "/synoptic", year=1948, month=1)["series"][0]["slp_hpa"] == 1004.81

    # A complete-looking pair with inconsistent site boundaries must abort replacement.
    damaged = tmp_path / "air-1948.npz"
    with np.load(damaged, allow_pickle=False) as archive_file:
        arrays = dict(archive_file)
    arrays["sites"][0, 0] += 1
    np.savez_compressed(damaged, **arrays)
    with pytest.raises(ValueError, match="Site timeline mismatch"):
        build.publish(tmp_path, output, available_only=True)
    assert {f.name: f.read_bytes() for f in output.iterdir()} == saved


def test_offline_publication_rejects_partial_baseline_and_short_history(tmp_path):
    # A missing field in a required year must stop the build before reading any grid.
    for year in PAIRED:
        for field in FIELDS:
            (tmp_path / f"{field}-{year}.npz").touch()
    output = tmp_path / "out"
    for year in (1991, 2020, 2025, 1949):
        file = tmp_path / f"air-{year}.npz"
        file.unlink()
        with pytest.raises(ValueError, match=str(year) if year >= 1991 else "10 paired"):
            build.publish(tmp_path, output, available_only=True)
        file.touch()
    assert not (output / "index.json").exists()


def test_subset_gaps_reference_leap_year_and_cross_year_fixes(client, subset, monkeypatch):
    use_release(monkeypatch, subset)
    info = get(client)
    assert info["years"] == PAIRED
    assert info["year_count"] == 45 and info["first_available"] == 1949
    assert info["missing_years"] == [y for y in CALENDAR if y not in PAIRED]
    assert info["first"] == 1948 and info["last"] == 2025 and not info["complete"]
    assert len(get(client, "/sources")) == 90
    query = {"lat": 17.5, "lon": -72.5, "month": 3}
    series = get(client, "/series", **query)
    assert series["normal_1991_2020"] == pytest.approx(1010.58)
    assert [r["year"] for r in series["series"]] == CALENDAR
    for row in series["series"]:
        year = row["year"]
        assert row["available"] is (year in PAIRED)
        if year not in PAIRED:
            assert all(v is None for k, v in row.items() if k not in ("available", "year"))
        else:
            assert row["mean"] == pytest.approx(1000 + (year - 1900) / 10 + 0.03)
            for name in ("anomaly", "global_anomaly", "belt_anomaly"):
                assert row[name] == pytest.approx((year - 2005.5) / 10, abs=0.00051)
    rows = list(
        csv.DictReader(
            StringIO(client.get(ROOT + "/series", params={**query, "format": "csv"}).text)
        )
    )
    assert rows[0]["mean"] == "" and rows[0]["available"] == "False"
    assert rows[1]["mean"] == "1004.93" and rows[1]["available"] == "True"
    for path in ("/grid", "/synoptic"):
        for fmt in ("json", "csv"):
            response = client.get(ROOT + path, params={"year": 1990, "format": fmt})
            assert response.status_code == 404 and "1990" in response.text
    for year in (1952, 1988, 1991, 2024):
        grid = get(client, "/grid", year=year, month=3)
        site = get(client, "/synoptic", year=year, month=3)
        expected = series["series"][year - 1948]["mean"]
        assert grid["points"][0]["mean"] == site["series"][0]["slp_hpa"] == expected
        assert grid["source"]["year"] == year
        assert site["series"][0]["time"] == f"{year}-03-01T00:00:00Z"
        assert site["series"][-1]["slp_hpa"] == expected
    storm = get(client, "/storms/AL011990")
    assert storm["matched"] == 1
    assert [row["match_status"] for row in storm["track"]] == [
        "missing_year",
        "matched",
        "non_synoptic",
    ]
    assert [row["slp_hpa"] for row in storm["track"]] == [None, 1009.11, None]
    assert [row["available"] for row in storm["track"]] == [False, True, False]


def test_inconsistent_subset_metadata_returns_503(client, subset, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DATA", tmp_path)
    monkeypatch.setattr(api, "manifest", api.manifest.__wrapped__)
    original = json.loads((subset / "index.json").read_text())
    for edit in (
        lambda m: m.pop("years"),
        lambda m: m["years"].reverse(),
        lambda m: m["years"].insert(0, 1949),
        lambda m: m.update(years=[1949.0, *PAIRED[1:]]),
        lambda m: m.update(years=[1947, *PAIRED[1:]]),
        lambda m: m["sources"].reverse(),
        lambda m: m["sources"][0].update(source_sha256=m["sources"][1]["source_sha256"]),
        lambda m: m["sources"][0].update(source_url="https://invalid.example"),
        lambda m: m["sources"][0].update(time_steps=1464),
        lambda m: m["sources"][0].update(track_matches=1),
        lambda m: m["sources"][0].update(year=1948),
        lambda m: m["variables"]["slp"].update(snapshots=113_960),
        lambda m: m["variables"]["air"].update(unit="K"),
        lambda m: m.update(cells=2_395_895_040),
    ):
        meta = deepcopy(original)
        edit(meta)
        (tmp_path / "index.json").write_text(json.dumps(meta))
        assert client.get(ROOT).status_code == 503


def test_missing_or_corrupt_archive_returns_503(client, tmp_path, monkeypatch):
    # Bypass process caches for this test without changing cached release data.
    monkeypatch.setattr(api, "DATA", tmp_path)
    monkeypatch.setattr(api, "load", api.load.__wrapped__)
    monkeypatch.setattr(api, "manifest", api.manifest.__wrapped__)
    assert client.get(ROOT + "/grid").status_code == 503
    monkeypatch.setattr(
        api, "manifest", lambda: {"years": [LAST], "variables": {"slp": {"sha256": "0" * 64}}}
    )
    (tmp_path / "slp.npz").write_bytes(b"incomplete")
    assert client.get(ROOT + "/grid").status_code == 503


@pytest.mark.parametrize(
    "query",
    [
        "/series?lat=18&lon=-91",
        "/series?lat=31&lon=-75",
        "/series?lat=nan&lon=-70",
        "/grid?year=1947",
        "/grid?year=2026",
        "/grid?month=13",
        "/grid?field=sst",
        "/synoptic?site=6",
        "/synoptic?month=0",
        "/grid?format=pdf",
        "/storms/not-an-id",
    ],
)
def test_invalid_request(client, query):
    assert client.get(ROOT + query).status_code == 422


class TestPublishedArchive:
    """Require a real release and validate every included year. Missing data fails."""

    def test_provenance_and_dimensions(self, client):
        info, sources = get(client), get(client, "/sources")
        assert (info["first"], info["last"], info["baseline"]) == (1948, 2025, [1991, 2020])
        assert info["track_sha256"] == SHA256
        years = info["years"]
        assert years == sorted(set(years)) and set(years) <= set(CALENDAR)
        assert set(range(1991, 2026)) <= set(years)
        assert info["year_count"] == len(years) >= 45
        assert (info["first_available"], info["last_available"]) == (years[0], years[-1])
        assert info["complete"] is (years == CALENDAR)
        assert info["missing_years"] == [y for y in CALENDAR if y not in years]
        index = json.loads((api.DATA / "index.json").read_text())
        assert index.get("years", CALENDAR) == years
        assert index["sources"] == sources
        snapshots = sum(4 * (366 if calendar.isleap(y) else 365) for y in years)
        expected_cells = snapshots * 73 * 144 * 2
        assert info["cells"] == sum(item["cells"] for item in sources) == expected_cells
        assert [(s["field"], s["year"]) for s in sources] == [
            (f, y) for f in ("slp", "air") for y in years
        ]
        assert len({s["source_sha256"] for s in sources}) == len(sources)
        if years == CALENDAR:
            assert len(sources) == 156 and info["cells"] == 2_395_895_040
            assert snapshots == 113_960
        for entry in sources:
            field, year = entry["field"], entry["year"]
            steps = (366 if calendar.isleap(year) else 365) * 4
            assert entry["source_url"] == f"{BASE}{FIELDS[field][0]}.{year}.nc"
            assert re.fullmatch("[0-9a-f]{64}", entry["source_sha256"])
            assert entry["track_sha256"] == SHA256
            assert entry["time_steps"] == steps
            assert entry["cells"] == steps * 73 * 144
            assert 0 < entry["bytes"] <= build.MAX_FILE
            if (field, year) in ANNUAL_HASHES:
                upstream, monthly = ANNUAL_HASHES[field, year]
                assert entry["source_sha256"] == upstream
                packed = api.load(field)["monthly"][years.index(year)]
                assert hashlib.sha256(packed.tobytes()).hexdigest() == monthly
        for field in ("air", "slp"):
            data = api.load(field)
            with (api.DATA / f"{field}.npz").open("rb") as f:
                assert (
                    hashlib.file_digest(f, "sha256").hexdigest()
                    == info["variables"][field]["sha256"]
                )
            assert data["sites"].shape == (snapshots, 6)
            assert data["monthly"].shape == (len(years), 12, 4, 13, 19)
            assert all(not array.flags.writeable for array in data.values())
            assert np.isfinite(data["global_mean"]).all() and np.isfinite(data["belt_mean"]).all()
            assert len(data["track_ids"]) == sum(
                s["track_matches"] for s in sources if s["field"] == field
            )

    @pytest.mark.parametrize(
        "field,unit,expected",
        [
            ("slp", "hPa", (1014.28, 1009.10, 1018.80, 1.70)),
            ("air", "°C", (27.88, 26.45, 29.45, 0.79)),
        ],
    )
    def test_series_baseline_and_grid_agree(self, client, field, unit, expected):
        data = get(client, "/series", lat=18.5, lon=-72.3, month=7, field=field)
        assert (data["lat"], data["lon"], data["unit"]) == (17.5, -72.5, unit)
        assert 110 < data["distance_km"] < 120
        years = data["series"]
        assert [row["year"] for row in years] == list(range(1948, 2026))
        assert [row["year"] for row in years if row["available"]] == get(client)["years"]
        for missing in (r for r in years if not r["available"]):
            assert all(v is None for k, v in missing.items() if k not in ("year", "available"))
        reference = [row for row in years if 1991 <= row["year"] <= 2020]
        assert len(reference) == 30 and all(row["available"] for row in reference)
        normal = np.mean([r["mean"] for r in reference])
        assert data["normal_1991_2020"] == pytest.approx(normal, abs=0.00051)
        for key in ("anomaly", "global_anomaly", "belt_anomaly"):
            assert abs(np.mean([row[key] for row in reference])) <= 0.00051
        row = next(r for r in years if r["year"] == 2024)
        assert tuple(row[k] for k in ("mean", "min", "max", "sd")) == expected
        assert row["anomaly"] == pytest.approx(row["mean"] - normal, abs=0.00051)
        grid = get(client, "/grid", year=2024, month=7, field=field)
        assert grid["source"]["year"] == 2024 and grid["source"]["field"] == field
        points = {(p["lat"], p["lon"]): p for p in grid["points"]}
        assert len(points) == len(grid["points"]) == 247
        assert (30, -90) in points and (0, -45) in points
        node = points[17.5, -72.5]
        assert (node["mean"], node["anomaly"]) == (row["mean"], row["anomaly"])

    def test_gap_requests_do_not_snap_to_a_neighbor(self, client):
        for year in get(client)["missing_years"]:
            for path in ("/grid", "/synoptic"):
                assert client.get(ROOT + path, params={"year": year}).status_code == 404

    def test_all_site_month_boundaries(self, client):
        counts = [
            calendar.monthrange(year, month)[1] * 4
            for year in get(client)["years"]
            for month in range(1, 13)
        ]
        starts = np.cumsum([0, *counts[:-1]])
        for field in ("slp", "air"):
            data = api.load(field)
            for i, (_, lat, lon) in enumerate(SITES):
                r, c = round((30 - lat) / 2.5), round((lon + 90) / 2.5)
                summaries = data["monthly"][:, :, :, r, c].reshape(-1, 4)
                site = data["sites"][:, i]
                np.testing.assert_array_equal(np.minimum.reduceat(site, starts), summaries[:, 1])
                np.testing.assert_array_equal(np.maximum.reduceat(site, starts), summaries[:, 2])
                means = np.add.reduceat(site.astype(float), starts) / counts
                np.testing.assert_allclose(means, summaries[:, 0], rtol=0, atol=1.001)

    @pytest.mark.parametrize(
        "year,month,site", [(None, 1, 0), (1991, 1, 1), (2023, 2, 2), (2024, 2, 1), (2025, 12, 5)]
    )
    def test_utc_calendar_and_statistics(self, client, year, month, site):
        if year is None:
            year = get(client)["years"][0]
        data = get(client, "/synoptic", site=site, year=year, month=month)
        assert (data["site"], data["lat"], data["lon"]) == SITES[site]
        start = datetime(year, month, 1, tzinfo=UTC)
        rows = data["series"]
        count = calendar.monthrange(year, month)[1] * 4
        assert [datetime.fromisoformat(r["time"]) for r in rows] == [
            start + i * SIX_HOURS for i in range(count)
        ]
        for field, column in (("slp", "slp_hpa"), ("air", "air_sigma995_c")):
            series = get(
                client, "/series", lat=data["lat"], lon=data["lon"], month=month, field=field
            )
            row = series["series"][year - FIRST]
            assert row["times"] == count
            values = np.array([r[column] for r in rows])
            # Site samples and monthly statistics are rounded separately to 0.01.
            for name, fn in (("min", np.min), ("max", np.max), ("mean", np.mean), ("sd", np.std)):
                assert row[name] == pytest.approx(fn(values), abs=0.0101)

    def test_every_matching_track_fix_at_a_retained_site(self):
        fields = [api.load(key) for key in ("slp", "air")]
        indices = api.matches()
        assert len(indices) == len(fields[0]["track"]) == len(fields[1]["track"])
        sites = {(lat, lon): i for i, (_, lat, lon) in enumerate(SITES)}
        years = api.manifest()["years"]
        offsets = {}
        steps = 0
        for year in years:
            offsets[year] = steps
            steps += (datetime(year + 1, 1, 1) - datetime(year, 1, 1)) // SIX_HOURS
        expected = intersections = possible = all_sites = 0
        for storm in archive().values():
            for i, fix in enumerate(storm.track):
                when = datetime.fromisoformat(fix.time)
                if not FIRST <= when.year <= LAST or when.minute or when.hour % 6:
                    continue
                # Compute directly in signed degrees, independently of the global array indices.
                node = (round(fix.lat / 2.5) * 2.5, round(fix.lon / 2.5) * 2.5)
                possible += 1
                all_sites += int(node in sites)
                key = f"{storm.id}/{i}"
                if when.year not in offsets:
                    assert key not in indices
                    continue
                expected += 1
                match = indices[key]
                if node in sites:
                    intersections += 1
                    start = datetime(when.year, 1, 1, tzinfo=UTC)
                    step = offsets[when.year] + (when - start) // SIX_HOURS
                    for field in fields:
                        assert field["track"][match] == field["sites"][step, sites[node]]
        assert expected == len(indices)
        assert possible == 33_574 and all_sites == 608
        if years == CALENDAR:
            assert len(indices) == 33_574 and intersections == 608

    def test_beryl_and_out_of_period_storm_context(self, client):
        beryl = get(client, "/storms/AL022024")
        assert beryl["matched"] == 53 and len(beryl["track"]) == 57
        by_time = {datetime.fromisoformat(p["time"]): p for p in beryl["track"]}
        when = datetime(2024, 7, 3, 6, tzinfo=UTC)
        row = by_time[when]
        assert row["available"] and row["match_status"] == "matched"
        assert (row["cell_lat"], row["cell_lon"]) == (17.5, -72.5)
        assert (row["central_pressure_hpa"], row["slp_hpa"], row["air_sigma995_c"]) == (
            946,
            1010.7,
            28.05,
        )
        site = get(client, "/synoptic", site=1, year=2024, month=7)["series"][9]
        assert datetime.fromisoformat(site["time"]) == when
        assert all(site[k] == row[k] for k in ("slp_hpa", "air_sigma995_c"))
        landfall = by_time[datetime(2024, 7, 1, 15, 20, tzinfo=UTC)]
        assert landfall["central_pressure_hpa"] == 950
        assert not landfall["available"] and landfall["match_status"] == "non_synoptic"
        assert all(
            landfall[k] is None for k in ("slp_hpa", "air_sigma995_c", "cell_lat", "distance_km")
        )
        old = get(client, "/storms/AL011851")
        assert old["matched"] == 0 and all(r["slp_hpa"] is None for r in old["track"])
        assert all(r["match_status"] == "outside_period" for r in old["track"])
        assert client.get(ROOT + "/storms/AL992024").status_code == 404

    @pytest.mark.parametrize(
        "path,query,size,key,value",
        [
            ("/series", {"lat": 17.5, "lon": -72.5}, 78, "unit", "hPa"),
            ("/grid", {"field": "air"}, 247, "unit", "°C"),
            ("/synoptic", {"site": 1, "year": 2024, "month": 2}, 116, "lon", "-72.5"),
            ("/storms/AL022024", {}, 57, "storm_id", "AL022024"),
        ],
    )
    def test_csv_exports(self, client, path, query, size, key, value):
        response = client.get(ROOT + path, params={**query, "format": "csv"})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert response.headers["content-disposition"].startswith(
            'attachment; filename="geoantilles-'
        )
        rows = list(csv.DictReader(StringIO(response.text)))
        assert len(rows) == size and all(r[key] == value for r in rows)
        if path.startswith("/storms/"):
            assert sum(r["slp_hpa"] == "" for r in rows) == 4


class _RangeResponse:
    def __init__(self, start, end, *, tag='"release-1"', status=206, total=17):
        self.headers = {"ETag": tag, "Content-Range": f"bytes {start}-{end}/{total}"}
        self.status = status
        self.body = bytes(range(start, end + 1))

    def read(self, count):
        return self.body[:count]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_chunked_download_checks_offsets_and_pins_revision(monkeypatch):
    calls = []

    def get_range(request, timeout):
        calls.append((request.get_header("Range"), request.get_header("If-range")))
        start, end = map(int, request.get_header("Range").removeprefix("bytes=").split("-"))
        return _RangeResponse(start, min(end, 16))

    monkeypatch.setattr(build, "urlopen", get_range)
    data, digest, size = build.request_ranges(BASE + "slp.2003.nc", 8)
    assert size == 17 and digest == hashlib.sha256(bytes(range(17))).hexdigest()
    assert data.read() == bytes(range(17))
    assert calls == [
        ("bytes=0-7", None),
        ("bytes=8-15", '"release-1"'),
        ("bytes=16-16", '"release-1"'),
    ]


@pytest.mark.parametrize(
    "response",
    [
        _RangeResponse(8, 15, tag='"release-2"'),
        _RangeResponse(8, 15, tag='W/"release-1"'),
        _RangeResponse(8, 15, total=18),
        _RangeResponse(8, 15, status=200),
        _RangeResponse(7, 14),
        _RangeResponse(8, 14),
    ],
)
def test_changed_or_malformed_partial_download_rejected(monkeypatch, response):
    ranges = iter((_RangeResponse(0, 7), response))
    monkeypatch.setattr(build, "urlopen", lambda *args, **kwargs: next(ranges))
    with pytest.raises(ValueError):
        build.request_ranges(BASE + "slp.2003.nc", 8)
