"""Small synthetic release fixtures. No NOAA archives, network, or model weights required."""

import calendar
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest

from app.ocean_ai import prepare
from app.ocean_ai.split import split_name
from app.reanalysis import exercises as ex


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _release(path: Path, *, final_delta=0, invalid=None, years=None):
    """Mock the published manifest and only the monthly NPZ members."""
    path.mkdir(exist_ok=True)
    meta = dict(
        version=1,
        first=ex.FIRST,
        last=ex.LAST,
        track_sha256=ex.TRACK_HASH,
        sources=[],
        variables={},
        stats=ex.STATS,
        cells=0,
    )
    if years is None:
        years = list(range(ex.FIRST, ex.LAST + 1))
    else:
        meta["years"] = years
    # Keep the signal a function of calendar time even after compacting.
    calendar_month = np.array([(year - ex.FIRST) * 12 + m for year in years for m in range(12)])
    months = len(calendar_month)
    for field, value in (("slp", 1225), ("air", -125)):
        snapshots = 0
        for year in years:
            steps = (365 + calendar.isleap(year)) * 4
            snapshots += steps
            url = f"{ex.BASE}{ex.FIELDS[field][0]}.{year}.nc"
            source = url + (str(final_delta) if year == ex.LAST and final_delta else "")
            meta["sources"].append(
                dict(
                    version=1,
                    field=field,
                    year=year,
                    source_url=url,
                    source_sha256=_digest(source.encode()),
                    bytes=42,
                    time_steps=steps,
                    cells=steps * 73 * 144,
                    track_sha256=ex.TRACK_HASH,
                )
            )
            meta["cells"] += steps * 73 * 144
        packed = np.empty((months, 4, ex.ROWS, ex.COLS), dtype="<i2")
        mean = packed[:, 0]
        mean[:] = (
            value + calendar_month[:, None, None] + np.arange(ex.NODES).reshape(ex.ROWS, ex.COLS)
        )
        mean[-12:] += final_delta
        packed[:, 1] = mean - 230
        packed[:, 2] = mean + 161
        packed[:, 3] = 80
        if field == "air" and invalid:
            if invalid == "shape":
                packed = packed[:, :, :, :-1]
            elif invalid == "year":
                packed = packed[:-12]
            elif invalid == "dtype":
                packed = packed.astype("<f4")
            elif invalid == "order":
                packed = np.asfortranarray(packed)
            elif invalid == "negative_sd":
                packed[0, 3, 0, 0] = -1
            elif invalid == "extremes":
                packed[0, 2, 0, 0] = -9000
            elif invalid == "spread":
                packed[0, 3, 0, 0] = 7000
            elif invalid == "domain":
                packed[0, 1, 0, 0] = -30000
            else:
                raise AssertionError("Unrecognized fixture")
        file = path / f"{field}.npz"
        np.savez_compressed(file, monthly=packed)
        meta["variables"][field] = dict(
            name=ex.FIELDS[field][4],
            unit=ex.FIELDS[field][3],
            snapshots=snapshots,
            sha256=prepare.file_digest(file),
        )
    (path / "index.json").write_text(json.dumps(meta))
    return path


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "FIRST", 1990)
    monkeypatch.setattr(ex, "LAST", 2001)
    return _release(tmp_path / "release")


def test_all_year_keys_follow_outlook_boundaries_under_actual_prepare_rules():
    groups = [ex.year_group(year) for year in range(ex.FIRST, ex.LAST + 1)]
    assert len(set(groups)) == 78
    assert [split_name(key) for key in groups] == (
        ["train"] * 43 + ["validation"] * 10 + ["test"] * 25
    )
    assert len(groups) * 12 * ex.NODES * 2 == 462384


PARTIAL = [1949, 1950, 1952, 1957, 1968, 1972, 1979, 1982, 1986, 1989, *range(1991, 2026)]


@pytest.mark.parametrize(
    "years",
    [
        None,
        [],
        "1948",
        [1948.0, *PARTIAL],
        [True, *PARTIAL],
        [1947, *PARTIAL],
        [*PARTIAL, 2026],
        [*PARTIAL, 2025],
        list(reversed(PARTIAL)),
        PARTIAL[1:],
        [year for year in PARTIAL if year != 1991],
        [year for year in PARTIAL if year != 2000],
        [year for year in PARTIAL if year != 2001],
        PARTIAL[:-1],
    ],
)
def test_bad_year_lists_rejected(years):
    with pytest.raises(ValueError, match="years"):
        ex._release_years({"years": years})


def test_partial_selection_uses_calendar_dates_and_compact_offsets(tmp_path):
    archive = _release(tmp_path / "release", years=PARTIAL)
    output = tmp_path / "sample.jsonl.gz"
    audit = ex.export(archive, output, first=1987, last=1992, stride=247)
    assert audit["available_years"] == PARTIAL
    assert audit["omitted_years"] == sorted(set(range(1948, 2026)) - set(PARTIAL))
    assert list(audit["years"]) == [1989, 1991, 1992]
    assert audit["splits"] == {"train": 24, "validation": 48}
    rows = list(prepare.external(output))
    assert len(rows) == 72
    for i, row in enumerate(rows):
        year = (1989, 1991, 1992)[i // 24]
        month = (i // 2) % 12 + 1
        field, base = ("slp", 101225) if i % 2 == 0 else ("air", -125)
        summary = row["observation"]
        assert (summary["year"], summary["month"], summary["field"]) == (year, month, field)
        assert summary["mean"] == (base + (year - 1948) * 12 + month - 1) / 100
        assert summary["samples"] == 4 * calendar.monthrange(year, month)[1]
        assert row["url"] == f"{ex.BASE}{ex.FIELDS[field][0]}.{year}.nc"
        assert split_name(row["group"]) == ("train" if year == 1989 else "validation")
    with pytest.raises(ValueError, match="No available years"):
        ex.export(archive, tmp_path / "empty.jsonl", first=1990, last=1990, limit=1)
    assert not (tmp_path / "empty.jsonl").exists()


def test_partial_training_omits_later_years_and_preserves_end_of_test_period(tmp_path):
    archive = _release(tmp_path / "release", years=PARTIAL)
    train = ex.export(archive, tmp_path / "train.jsonl.gz", last=1990, stride=247)
    assert train["splits"] == {"train": 240}
    assert list(train["years"]) == PARTIAL[:10]
    test = ex.export(archive, tmp_path / "test.jsonl.gz", first=2025, stride=247)
    assert test["splits"] == {"test": 24}
    _release(archive, years=PARTIAL, final_delta=100)
    assert (
        ex.export(archive, tmp_path / "train2.jsonl.gz", last=1990, stride=247)["sha256"]
        == train["sha256"]
    )
    assert (
        ex.export(archive, tmp_path / "test2.jsonl.gz", first=2025, stride=247)["sha256"]
        != test["sha256"]
    )


def test_partial_requires_common_source_and_array_years_even_for_one_field(tmp_path):
    archive = _release(tmp_path / "release", years=PARTIAL, invalid="year")
    output = tmp_path / "bad.jsonl"
    with pytest.raises(ValueError, match="monthly array for air"):
        ex.export(archive, output, field="slp", limit=1)
    index = archive / "index.json"
    meta = json.loads(index.read_text())
    meta["sources"][len(PARTIAL)]["year"] = 1948
    index.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="ordered"):
        ex.export(archive, output, field="slp", limit=1)
    assert not output.exists()


def test_explicit_complete_list_preserves_legacy_output_and_coverage(archive, tmp_path):
    args = dict(first=1990, last=2001, limit=12)
    original = ex.export(archive, tmp_path / "old.jsonl.gz", **args)
    index = archive / "index.json"
    meta = json.loads(index.read_text())
    meta["years"] = list(range(1990, 2002))
    index.write_text(json.dumps(meta))
    updated = ex.export(archive, tmp_path / "new.jsonl.gz", **args)
    assert updated["sha256"] == original["sha256"]
    assert updated.keys() == original.keys()
    assert "omitted_years" not in updated


def test_small_release_round_trip_into_prepare(archive, tmp_path):
    output = tmp_path / "rows.jsonl.gz"
    report = ex.export(archive, output, first=1990, last=2001, stride=247)
    assert report["rows"] == 288
    assert report["fields"] == {"slp": 144, "air": 144}
    assert report["splits"] == {"train": 24, "validation": 240, "test": 24}
    assert set(report["tasks"]) == set(ex.TASKS)
    assert report["sha256"] == prepare.file_digest(output)
    assert set(report["inputs"]) == {"slp.npz", "air.npz", "index.json"}
    rows = list(prepare.external(output))
    assert len(set(row["id"] for row in rows)) == len(rows)
    assert len(set(row["question"] for row in rows)) == len(rows)
    db = tmp_path / "tasks.sqlite"
    built = prepare.build(db, [output], include_references=False)
    assert set(built["tasks"]) == {
        ("train", "qa", 24),
        ("validation", "qa", 240),
        ("test", "qa", 24),
    }
    with closing(sqlite3.connect(db)) as conn:
        actual = conn.execute("SELECT id, group_id, split, source_sha256 FROM records")
        for identifier, group, split, digest in actual:
            _, _, field, year, *_ = identifier.split("-")
            assert group == ex.year_group(int(year))
            assert split == ex.period(int(year))
            assert digest == _digest(f"{ex.BASE}{ex.FIELDS[field][0]}.{year}.nc".encode())
        assert conn.execute("SELECT count(DISTINCT group_id) FROM records").fetchone() == (12,)
    duplicate = tmp_path / "duplicate.sqlite"
    with pytest.raises(ValueError, match="Duplicate"):
        prepare.build(duplicate, [output, output], include_references=False)
    assert not duplicate.exists()


def test_leap_month_grid_indices_pressure_offset_and_missing_future_dependencies(archive, tmp_path):
    result = tmp_path / "leap.jsonl"
    report = ex.export(archive, result, first=2000, last=2000, stride=102, limit=10)
    assert report["years"] == {
        2000: {"group": ex.year_group(2000), "split": "validation", "rows": 10}
    }
    rows = list(prepare.external(result))
    p, t = rows[-2:]
    assert p["observation"] == {
        "year": 2000,
        "month": 2,
        "node": 102,
        "lat": 17.5,
        "lon": -72.5,
        "field": "slp",
        "unit": "hPa",
        "samples": 116,
        "mean": 1014.48,
        "min": 1012.18,
        "max": 1016.09,
        "sd": 0.80,
    }
    assert "2000-02 UTC" in p["question"]
    assert "116 six-hourly model estimates" in p["question"]
    assert "Mean 1014.48, minimum 1012.18, maximum 1016.09" in p["question"]
    assert "population standard deviation 0.80" in p["question"]
    assert t["url"] == ex.BASE + "air.sig995.2000.nc"
    assert "sigma 0.995" in t["question"]
    assert t["observation"]["mean"] == 0.98
    assert t["observation"]["sd"] == 0.8
    assert "2001" not in t["question"]
    assert t["group"] == p["group"]


def test_holdout_mutation_cannot_change_earlier_messages_or_annual_attribution(archive, tmp_path):
    def shard(tag, first, last):
        path = tmp_path / f"{tag}.jsonl.gz"
        return ex.export(archive, path, first=first, last=last, stride=247)

    initial = shard("before", 1990, 2000)
    held = shard("held", 2001, 2001)
    _release(archive, final_delta=100)
    changed = shard("after", 1990, 2000)
    assert initial["inputs"] != changed["inputs"]
    assert initial["sha256"] == changed["sha256"]
    assert held["sha256"] != shard("test", 2001, 2001)["sha256"]


def test_invariant_to_sampling_and_cli_audit(archive, tmp_path, capsys):
    output = tmp_path / "sample.jsonl.gz"
    ex.main(
        [
            "--archive",
            str(archive),
            "--output",
            str(output),
            "--first",
            "1990",
            "--last",
            "2001",
            "--field",
            "air",
            "--limit",
            "2",
            "--stride",
            "2",
            "--index-sha256",
            prepare.file_digest(archive / "index.json"),
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert report["fields"] == {"air": 2}
    assert report["splits"] == {"train": 2}
    rows = list(prepare.external(output))
    full = tmp_path / "both.jsonl"
    ex.export(archive, full, first=1990, last=2001, limit=6)
    assert rows == list(prepare.external(full))[1::4]
    with pytest.raises(FileExistsError):
        ex.export(archive, output, first=1990, last=2001, limit=1)
    assert report["sha256"] == prepare.file_digest(output)


@pytest.mark.parametrize(
    "case", ["negative_sd", "extremes", "spread", "domain", "shape", "order", "dtype"]
)
def test_bad_array_never_publishes_partial_rows(archive, tmp_path, case):
    _release(archive, invalid=case)
    output = tmp_path / "bad.jsonl"
    with pytest.raises(ValueError, match="monthly"):
        ex.export(archive, output, first=1990, last=2001, limit=2)
    assert not output.exists()


@pytest.mark.parametrize("case", ["unit", "url", "digest", "reused", "timeline", "missing", "hash"])
def test_even_bounded_runs_verify_sources_and_both_archives(archive, tmp_path, case):
    index = archive / "index.json"
    meta = json.loads(index.read_text())
    last = meta["sources"][-1]
    if case == "unit":
        meta["variables"]["air"]["unit"] = "K"
    elif case == "url":
        last["source_url"] = ex.BASE + "slp.2001.nc"
    elif case == "digest":
        last["source_sha256"] = "invalid"
    elif case == "reused":
        last["source_sha256"] = meta["sources"][0]["source_sha256"]
    elif case == "timeline":
        last["time_steps"] += 1
    elif case == "missing":
        meta["sources"].pop()
    else:
        (archive / "air.npz").write_bytes(b"changed")
    index.write_text(json.dumps(meta))
    output = tmp_path / "bad.jsonl"
    with pytest.raises(ValueError):
        ex.export(archive, output, first=1990, last=1990, field="slp", limit=1)
    assert not output.exists()


def test_wrong_pin_or_mid_stream_change_never_publishes(archive, tmp_path, monkeypatch):
    output = tmp_path / "bad.jsonl"
    with pytest.raises(ValueError, match="index digest"):
        ex.export(archive, output, first=1990, last=2001, limit=1, index_sha256="0" * 64)
    original = ex._example

    def replace_index(*args):
        (archive / "index.json").write_bytes(b"changed")
        return original(*args)

    monkeypatch.setattr(ex, "_example", replace_index)
    with pytest.raises(ValueError, match="changed during export"):
        ex.export(archive, output, first=1990, last=2001, limit=1)
    assert not output.exists()


def test_calculations_from_rounded_values():
    def answer(task):
        return ex._task(task, "air", -125, -355, 36, 80)[1]

    assert "3.91 °C" in answer("range")
    assert "2.30 °C above" in answer("distances")
    assert "1.61 °C below" in answer("distances")
    assert "+0.345 °C" in answer("midrange_offset")
    assert "-2.05 and -0.45 °C" in answer("one_sd")
    assert "271.90 K" in answer("si_units")
    assert "0.80 K" in answer("si_units")
    assert "0.71 °C" in answer("four_sd")
    assert ex._task("si_units", "slp", 101225, 100995, 101386, 80)[1] == (
        "The mean is 101225 Pa and the standard deviation is 80 Pa."
    )


@pytest.mark.parametrize(
    "options",
    [
        dict(first=1947),
        dict(last=2026),
        dict(first=1992, last=1991),
        dict(stride=0),
        dict(stride=248),
        dict(limit=0),
        dict(field="sst"),
    ],
)
def test_selection_guards(tmp_path, options):
    with pytest.raises(ValueError):
        ex.export(tmp_path, tmp_path / "out.jsonl", **{"first": 1990, "last": 2001, **options})


def test_verify_yearly_preparation_and_release_bounds(archive, tmp_path):
    from app.reanalysis.verify_exercises import verify

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    audit = verify(archive, stride=247, scratch=scratch)
    assert audit["records"] == 288
    assert audit["splits"] == {"train": 24, "validation": 240, "test": 24}
    assert sum(audit["tasks"].values()) == 288
    assert set(audit["years"]) == set(range(1990, 2002))
    assert len({r["ordered_chat_sha256"] for r in audit["years"].values()}) == 12
    assert not list(scratch.iterdir())
    with pytest.raises(ValueError):
        verify(archive, index_sha256="f" * 64, scratch=scratch)


def test_yearly_preparation_rejects_wrong_year(archive, tmp_path):
    from app.reanalysis.verify_exercises import check_rows

    output = tmp_path / "year.jsonl.gz"
    ex.export(archive, output, first=1990, last=1990, stride=247)
    db = tmp_path / "tasks.sqlite"
    prepare.build(db, [output], include_references=False)
    with pytest.raises(ValueError, match="Unexpected"):
        check_rows(db, 1991, {}, 247)
