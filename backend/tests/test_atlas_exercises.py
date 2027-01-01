"""Small real slices exercise the archive readers, grouping and downstream preparation."""

import csv
import gzip
import json
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import islice

import pytest

from app.buoys import archive as buoys
from app.buoys.export import _pairs
from app.hydrography.atlas import read_release
from app.hydrography.dataset import DEFAULT_DATA
from app.hydrography.research import qa_rows
from app.ocean_ai.atlas_exercises import buoy_rows, export, main, relief_rows, storm_rows
from app.ocean_ai.prepare import build, external, validate
from app.ocean_ai.split import split_name
from app.relief import build as relief
from app.storms import archive as storms


@pytest.fixture(scope="module")
def fixes():
    return list(islice(storm_rows(), 32))


@pytest.fixture(scope="module")
def bins():
    # One 2-minute bin per 5-degree block.
    return list(relief_rows(stride=150))


def test_missing_observations_and_units(fixes):
    first = fixes[0]
    assert first["id"] == "hurdat2-AL011851-1851-06-25T00:00Z"
    assert first["observation"]["wind_kt"] == 80
    assert first["observation"]["pressure_hpa"] is None
    assert first["observation"]["event"] is None
    assert {r["task"] for r in fixes} == {
        "observation",
        "wind_conversion",
        "storm_status",
        "central_pressure",
    }
    assert len({r["id"] for r in fixes}) == len(fixes)
    for row in fixes:
        validate(row)
        assert row["url"] == storms.SOURCE and row["sha256"] == storms.SHA256
        p = row["observation"]
        if p["pressure_hpa"] is None:
            assert "pressure unreported" in row["question"]
            if row["task"] == "central_pressure":
                assert "unreported" in row["answer"]
        if row["task"] == "observation":
            assert json.loads(row["answer"]) == {
                k: p[k] for k in ("wind_kt", "pressure_hpa", "status", "event")
            }
        if row["task"] == "wind_conversion":
            assert f"{p['wind_kt'] * 1.852 / 3.6:.2f} m/s" in row["answer"]


def test_new_year_does_not_split_a_storm():
    zeta = next(row for row in storm_rows(2005) if row["observation"]["time"].startswith("2006"))
    assert zeta["observation"]["storm"] == "AL312005"
    assert zeta["group"] == "hurdat2-season-2005"
    assert zeta["observation"]["pressure_hpa"] == 997
    assert "99700 Pa" in zeta["answer"]


def test_disjoint_relief_tiles_and_blocks(bins):
    tiles = {t["file"]: t for t in json.loads((relief.DATA / "manifest.json").read_text())["tiles"]}
    assert (
        len({row["id"] for row in bins}) == len({row["group"] for row in bins}) == len(bins) == 54
    )
    assert Counter(split_name(row["group"]) for row in bins) == {
        "train": 43,
        "validation": 5,
        "test": 6,
    }
    assert len({row["sha256"] for row in bins}) == 6
    assert bins[0]["group"] == "woa23-cellblock-23-18"
    assert bins[0]["observation"] == dict(
        lat=29.983333,
        lon=-89.983333,
        samples=64,
        mean_m=0,
        low_m=-2,
        high_m=7,
        sd_m=1,
        negative_count=32,
    )
    assert "50%" in bins[0]["answer"]
    for row in bins:
        validate(row)
        point = row["observation"]
        tile = tiles[row["url"].split("/")[-1]]
        assert row["license"] == "CC0-1.0" and row["sha256"] == tile["sha256"]
        assert tile["tile"] == relief.name(
            int(point["lat"] // 15 + 1) * 15, int(point["lon"] // 15) * 15
        )
        if row["task"] == "observation":
            assert json.loads(row["answer"]) == {
                k: v for k, v in point.items() if k not in {"lat", "lon", "samples"}
            }
        elif row["task"] == "relief_span":
            assert f"spans {point['high_m'] - point['low_m']} m" in row["answer"]
        elif row["task"] == "negative_fraction":
            assert float(row["answer"].split("%")[0]) == 100 * point["negative_count"] / 64
        else:
            assert f"{point['mean_m'] - point['low_m']} m above" in row["answer"]
            assert f"{point['high_m'] - point['mean_m']} m below" in row["answer"]


def test_refuse_corrupt_inputs_before_first_row(monkeypatch):
    monkeypatch.setattr(storms, "SHA256", "0" * 64)
    with pytest.raises(ValueError, match="checksum"):
        next(storm_rows())
    monkeypatch.setattr(relief, "URL", "https://example.org/")
    with pytest.raises(ValueError, match="source"):
        next(relief_rows())
    with pytest.raises(ValueError, match="Stride"):
        next(relief_rows(0))


def _sample_pairs(path, **changes):
    # Consume only 24 actual hourly pairs from the numeric exporter.
    packed, meta = buoys.archived(buoys.DATA, "42058", 2016)
    source = _pairs(buoys.decode(packed, 2016), 2016, 6)
    fields = (
        "station",
        "split",
        "horizon_h",
        "origin_utc",
        "target_utc",
        "wave_m",
        "target_wave_m",
        "source_sha256",
    )
    with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for start, end, before, after, *_ in islice(source, 24):
            row = dict(
                station="42058",
                split="train",
                horizon_h=6,
                origin_utc=start,
                target_utc=end,
                wave_m=before,
                target_wave_m=after,
                source_sha256=meta["source_sha256"],
            )
            writer.writerow({**row, **changes})
    return path


def test_buoy_intervals_have_no_shared_endpoints(tmp_path):
    rows = list(buoy_rows(_sample_pairs(tmp_path / "pairs.csv.gz")))
    assert len(rows) == 4
    assert rows[0]["observation"]["start_m"] == 2.98
    assert rows[0]["observation"]["end_m"] == 2.96
    assert all(row["group"] == "hurdat2-season-2016" for row in rows)
    assert all(row["url"] == buoys.source_url("42058", 2016) for row in rows)
    for left, right in zip(rows, rows[1:]):
        assert left["observation"]["end"] < right["observation"]["start"]


@pytest.mark.parametrize(
    "changes",
    [
        {"station": "41053"},
        {"split": "test"},
        {"split": "calibration"},
        {"horizon_h": 3},
        {"target_wave_m": 0},
        {"source_sha256": "0" * 64},
    ],
)
def test_reject_unapproved_or_inconsistent_pairs(tmp_path, changes):
    with pytest.raises(ValueError):
        next(buoy_rows(_sample_pairs(tmp_path / "pairs.csv.gz", **changes)))


def test_small_combined_preparation(tmp_path, fixes, bins):
    three = tmp_path / "atlas.jsonl.gz"
    pairs = _sample_pairs(tmp_path / "pairs.csv.gz")
    inputs = [*fixes, *bins, *buoy_rows(pairs)]
    summary = export(inputs, three)
    assert summary["rows"] == sum(summary["splits"].values()) == len(inputs)
    assert list(external(three)) == inputs
    again = export(inputs, tmp_path / "copy.jsonl.gz")
    assert summary["sha256"] == again["sha256"]
    woa = tmp_path / "profiles.jsonl"
    profiles = list(islice(qa_rows(read_release(DEFAULT_DATA)), 40))
    assert {r["group"] for r in profiles}.intersection(r["group"] for r in bins)
    woa.write_text("".join(json.dumps(r) + "\n" for r in profiles), encoding="utf-8")
    db = tmp_path / "exercises.sqlite"
    build(db, [three, woa], include_references=False)
    with closing(sqlite3.connect(db)) as conn:
        records = conn.execute("SELECT id,split,source_sha256 FROM records").fetchall()
        assert len(records) == len(inputs) + len(profiles)
        assert {k: (s, h) for k, s, h in records} == {
            r["id"]: (split_name(r["group"]), r["sha256"]) for r in inputs + profiles
        }
        assert conn.execute("SELECT count(*) FROM tasks").fetchone() == (len(records),)
    with pytest.raises(ValueError, match="Duplicate"):
        build(tmp_path / "duplicates.sqlite", [three, three], include_references=False)


def test_limit_and_failure_do_not_consume_or_publish_extra_rows(tmp_path, fixes):
    target = tmp_path / "sample.jsonl"

    def broken():
        yield fixes[0]
        raise ValueError("late error")

    with pytest.raises(ValueError, match="late error"):
        export(broken(), target)
    assert not target.exists()
    with pytest.raises(ValueError, match="eligible"):
        export([], target)
    with pytest.raises(ValueError, match="positive"):
        export(fixes, target, limit=0)
    assert not list(tmp_path.iterdir())
    assert export(broken(), target, limit=1)["rows"] == 1
    with pytest.raises(FileExistsError):
        export(fixes, target)
    assert list(external(target)) == fixes[:1]


def test_cli_reproduces_sample(tmp_path, capsys, bins):
    file = tmp_path / "sample.jsonl.gz"
    main(["--source", "relief", "--stride", "150", "--limit", "2", "--output", str(file)])
    assert json.loads(capsys.readouterr().out)["rows"] == 2
    assert list(external(file)) == bins[:2]
    with pytest.raises(SystemExit):
        main(["--source", "buoys", "--output", str(tmp_path / "no.jsonl")])
