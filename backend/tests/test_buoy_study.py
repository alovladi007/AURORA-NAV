"""Offline monthly pressure comparison, including compact and complete grid publications."""

import hashlib
import json
import math
import sys

import numpy as np
import pytest

from app.buoys import archive as ndbc
from app.reanalysis import DATA
from app.reanalysis import buoy_study as study


def test_february_uses_only_four_synoptic_start_hours_per_leap_day():
    pressure = np.full(ndbc.hours(2024), 1025.0)
    feb = pressure[ndbc.month_slice(2024, 2)]
    feb[:] = 1000
    feb[::6] = 1012
    pair = study.month_pair(2024, 2, pressure, 1010.0)
    assert pair["status"] == "paired"
    assert pair["valid_synoptic_bins"] == pair["synoptic_bins"] == 116
    assert pair["hours"] == pair["pressure_hours"] == 696
    assert pair["buoy_synoptic_hpa"] == 1012
    assert pair["buoy_all_hours_hpa"] == 1002
    assert pair["difference_hpa"] == -2
    assert study.summary([pair])["mean_sampling_shift_hpa"] == 10
    with pytest.raises(ValueError, match="calendar"):
        study.month_pair(2024, 2, pressure[:100], 1000.0)


def test_coverage_threshold_and_exclusions_are_pressure_specific():
    pressure = np.full(ndbc.hours(2025), 1010.0)
    april = pressure[ndbc.month_slice(2025, 4)]
    april[1:217:6] = np.nan  # 36 missing non-synoptic bins leaves exactly 95 percent.
    threshold = study.month_pair(2025, 4, pressure, 1011.0)
    assert threshold["status"] == "paired" and threshold["pressure_hours"] == 684
    april[217] = np.nan
    sparse = study.month_pair(2025, 4, pressure, 1011.0)
    assert sparse["status"] == "low_hourly_coverage" and sparse["valid_synoptic_bins"] == 120
    april[:] = 1010
    april[-6] = np.nan
    incomplete = study.month_pair(2025, 4, pressure, 1011.0)
    assert incomplete["status"] == "missing_synoptic_bins" and incomplete["pressure_hours"] == 719
    april[:] = np.nan
    missing = study.month_pair(2025, 4, pressure, 1011.0)
    assert missing["status"] == "no_pressure"
    rejected = [sparse, incomplete, missing]
    assert all(row["difference_hpa"] is None for row in rejected)
    assert study.summary(rejected)["bias_hpa"] is None
    assert study.summary([threshold, *rejected])["bias_hpa"] == 1


def test_metric_sign_and_empty_cases():
    result = study.metrics([-3, 1, 8])
    assert result == {
        "pairs": 3,
        "bias_hpa": 2,
        "median_difference_hpa": 1,
        "mae_hpa": 4,
        "rmse_hpa": pytest.approx(math.sqrt(74 / 3)),
    }
    empty = study.metrics([])
    assert empty.pop("pairs") == 0 and all(v is None for v in empty.values())


def test_nearest_grid_uses_axis_ties_to_even_without_clipping():
    assert study.nearest_node(28.75, -86.25)[:2] == (0, 2)
    assert study.nearest_node(0, -45) == (
        12,
        18,
        {"node_lat": 0, "node_lon": -45, "distance_km": 0},
    )
    _, _, node = study.nearest_node(18.5, -72.3)
    assert (node["node_lat"], node["node_lon"]) == (17.5, -72.5)
    assert 110 < node["distance_km"] < 120
    for coords in ((31, -70), (20, -91), (float("nan"), -65)):
        with pytest.raises(ValueError, match="outside"):
            study.nearest_node(*coords)


def test_station_digest_and_pressure_qc_are_required(tmp_path):
    station, year = "41043", 2025
    n = ndbc.hours(year)
    values = np.full((n, 5), ndbc.MISSING, dtype="<i2")
    values[:, 2] = 3000  # Water temperature is deliberately present.
    values[:, 4] = 10023
    np.savez_compressed(tmp_path / "41043.npz", **{"2025": values})
    meta = {
        "id": station,
        "year": year,
        "schema": ndbc.VERSION,
        "source_url": ndbc.source_url(station, year),
        "source_sha256": "1" * 64,
        "hourly_sha256": hashlib.sha256(values.tobytes()).hexdigest(),
        "qc": {"air_pressure": {"hours": n}},
    }

    def read():
        (tmp_path / "41043.json").write_text(json.dumps({"years": {"2025": meta}}))
        return study.pressure_year(tmp_path, station, year)[0]

    assert np.all(read() == 1002.3)
    meta["qc"]["air_pressure"]["hours"] -= 1
    with pytest.raises(ValueError, match="QC"):
        read()
    meta["hourly_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Inconsistent packed archive"):
        read()


def test_rejects_invalid_selection_and_changed_grid(tmp_path):
    for invalid in (
        {"first": 2004},
        {"last": 2026},
        {"first": 2010, "last": 2009},
        {"stations": []},
        {"stations": ["41043", "41043"]},
        {"stations": ["00000"]},
    ):
        with pytest.raises(ValueError):
            study.study(**invalid)
    (tmp_path / "index.json").write_bytes((DATA / "index.json").read_bytes())
    (tmp_path / "slp.npz").write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        study.study(reanalysis=tmp_path, stations=["41043"])


@pytest.fixture(scope="module")
def report():
    return study.study(details=True)


def test_packaged_archive_denominators_bias_and_shared_nodes(report):
    assert len(report["stations"]) == 15
    assert len(report["records"]) == report["station_years"] == 268
    assert (
        report["buoys"]["index_sha256"]
        == "944827757f4c498a8f243c9033ea43d7e005e2e98fa60616a2f1974e31244fcb"
    )
    with (DATA / "slp.npz").open("rb") as fp:
        assert report["reanalysis"]["slp_sha256"] == hashlib.file_digest(fp, "sha256").hexdigest()
    pooled = report["pooled"]
    assert pooled["station_months"] == 3216
    assert pooled["month_counts"] == {
        "paired": 2006,
        "missing_synoptic_bins": 552,
        "low_hourly_coverage": 278,
        "no_pressure": 380,
    }
    assert pooled["pressure_hours"] == 1_976_892
    assert pooled["paired_synoptic_bins"] == 244_076
    assert pooled["bias_hpa"] == pytest.approx(0.1002652251)
    assert pooled["mae_hpa"] == pytest.approx(0.3789330540)
    assert pooled["rmse_hpa"] == pytest.approx(0.4949583865)
    assert pooled["mean_sampling_shift_hpa"] == pytest.approx(-0.0454203107)
    spatial = report["equal_grid_month"]
    assert spatial["nodes"] == 14 and spatial["pairs"] == 1786
    assert spatial["shared_grid_months"] == 143
    assert spatial["bias_hpa"] == pytest.approx(0.0853677702)
    assert spatial["mae_hpa"] == pytest.approx(0.3772509362)
    assert spatial["rmse_hpa"] == pytest.approx(0.4800113451)


def test_annual_location_changes_and_real_six_hour_sampling(report):
    records = {(r["station"], r["year"]): r for r in report["records"]}
    old, recent = records["41046", 2007], records["41046", 2025]
    assert (old["station_lon"], old["node_lon"]) == (-70.87, -70)
    assert (recent["station_lon"], recent["node_lon"]) == (-68.34, -67.5)
    assert ("42058", 2010) not in records and ("42058", 2022) not in records
    example = records["41043", 2025]
    assert (
        example["buoy_sha256"] == "24f9cf75e3a84dc8e70d4e3b3bc063fbe66e61852456a090ec447e6e9985825c"
    )
    assert (
        example["grid_sha256"] == "3539d31afd518ad619ef8684249a1a3051f95b4d8819d3627392f8bb2246d91a"
    )
    assert (example["node_lat"], example["node_lon"]) == (20, -65)
    assert 120 < example["distance_km"] < 125
    august = example["months"][7]
    assert august["month"] == 8 and august["pressure_hours"] == 744
    assert august["buoy_synoptic_hpa"] == pytest.approx(1016.04032258)
    assert august["grid_hpa"] == 1015.50
    assert august["difference_hpa"] == pytest.approx(-0.54032258)


def test_json_cli_distinguishes_unarchived_years_from_failed_months(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["study", "--stations", "41043", "--last", "2006"])
    study.main()
    data = json.loads(capsys.readouterr().out)
    assert "records" not in data
    assert data["stations"][0]["unarchived_years"] == [2005, 2006]
    assert data["pooled"]["station_months"] == 0 and data["pooled"]["bias_hpa"] is None
