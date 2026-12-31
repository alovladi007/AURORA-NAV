"""Offline monthly sea-level pressure comparison for NOAA NDBC and NCEP/NCAR R1."""

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from app.buoys import archive as ndbc

from . import DATA, SOURCE, STATS
from .build import validate_arrays, validate_manifest

FIRST, LAST = 2005, 2025
MIN_PERCENT = 95
PRESSURE = next(i for i, field in enumerate(ndbc.FIELDS) if field[:2] == ("air_pressure", b"hPa"))
STATUSES = ("paired", "no_pressure", "low_hourly_coverage", "missing_synoptic_bins")
CAUTIONS = [
    "An hourly buoy mean can include reports up to an hour after the analysis instant.",
    "The annual nominal location can change. A coarse grid node can be distant or over land.",
    "The analysis may incorporate observations from the same network. These differences do not establish instrument or model accuracy.",
    "The coverage screen can exclude severe weather. Nearby stations, shared nodes and successive months are dependent.",
]


def _read_grid(directory: Path):
    raw = (directory / "index.json").read_bytes()
    manifest = json.loads(raw)
    years = validate_manifest(manifest)
    info = manifest["variables"]["slp"]
    with (directory / "slp.npz").open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
        if digest != info["sha256"]:
            raise ValueError("Reanalysis pressure digest mismatch")
        fp.seek(0)
        with np.load(fp, allow_pickle=False) as archive:
            arrays = dict(archive)
    validate_arrays(arrays, len(years), info["snapshots"], info["track_matches"])
    monthly = arrays["monthly"].reshape(len(years), 12, len(STATS), 13, 19)
    means = monthly[:, :, STATS.index("mean")]
    if means.min() < -25000 or means.max() > 20000:
        raise ValueError("Out-of-domain grid pressure")
    # A compact release can have missing early years. Index by published calendar labels.
    grids = {y: means[i] for i, y in enumerate(years)}
    sources = {s["year"]: s for s in manifest["sources"] if s["field"] == "slp"}
    provenance = {
        "name": "NCEP/NCAR Reanalysis 1, provided by NOAA PSL, Boulder, Colorado, USA",
        "url": SOURCE,
        "index_sha256": hashlib.sha256(raw).hexdigest(),
        "slp_sha256": digest,
    }
    return grids, sources, provenance


def nearest_node(lat: float, lon: float):
    """Match the regional API's nearest-axis convention and 6371 km sphere."""
    if not (0 <= lat <= 30 and -90 <= lon <= -45):
        raise ValueError("Buoy coordinates outside the regional pressure grid")
    r, c = round((30 - lat) / 2.5), round((lon + 90) / 2.5)
    y, x = 30 - 2.5 * r, -90 + 2.5 * c
    a = math.sin(math.radians(lat - y) / 2) ** 2
    a += (
        math.cos(math.radians(lat))
        * math.cos(math.radians(y))
        * math.sin(math.radians(lon - x) / 2) ** 2
    )
    distance = 12742 * math.asin(math.sqrt(a))
    return r, c, {"node_lat": y, "node_lon": x, "distance_km": round(distance, 2)}


def pressure_year(directory: Path, station: str, year: int):
    """Verify identity, packed hourly digest, pressure range and QC denominator."""
    packed, meta = ndbc.archived(directory, station, year)
    pressure = ndbc.decode(packed, year)[:, PRESSURE]
    valid = pressure[np.isfinite(pressure)]
    _, _, lower, upper, _ = ndbc.FIELDS[PRESSURE]
    qc = meta["qc"]["air_pressure"]
    if (
        meta["source_url"] != ndbc.source_url(station, year)
        or not re.fullmatch("[a-f0-9]{64}", meta["source_sha256"])
        or np.any((valid < lower) | (valid > upper))
        or len(valid) != (0 if qc.get("absent") else qc["hours"])
    ):
        raise ValueError(f"Invalid pressure provenance or QC for {station} {year}")
    return pressure, meta


def month_pair(year: int, month: int, hourly: np.ndarray, grid_hpa: float):
    """The grid stores all four synoptic instants per day. Require every corresponding bin."""
    interval = ndbc.month_slice(year, month)
    values = hourly[interval]
    if values.shape != (interval.stop - interval.start,):
        raise ValueError("Incomplete UTC calendar axis")
    observed = values[np.isfinite(values)]
    synoptic = values[::6]
    count = int(np.isfinite(synoptic).sum())
    if not len(observed):
        status = "no_pressure"
    elif 100 * len(observed) < MIN_PERCENT * len(values):
        status = "low_hourly_coverage"
    elif count != len(synoptic):
        status = "missing_synoptic_bins"
    else:
        status = "paired"

    paired = status == "paired"
    buoy = float(synoptic.mean()) if paired else None
    return {
        "month": month,
        "status": status,
        "hours": len(values),
        "pressure_hours": len(observed),
        "synoptic_bins": len(synoptic),
        "valid_synoptic_bins": count,
        "grid_hpa": grid_hpa,
        "buoy_synoptic_hpa": buoy,
        "buoy_all_hours_hpa": float(observed.mean()) if paired else None,
        "difference_hpa": grid_hpa - buoy if paired else None,
    }


def metrics(differences: list[float]):
    """A positive signed difference means higher pressure in the grid product."""
    count = len(differences)
    return {
        "pairs": count,
        "bias_hpa": statistics.fmean(differences) if count else None,
        "median_difference_hpa": statistics.median(differences) if count else None,
        "mae_hpa": statistics.fmean(map(abs, differences)) if count else None,
        "rmse_hpa": math.sqrt(statistics.fmean(x * x for x in differences)) if count else None,
    }


def summary(months):
    counts = Counter(m["status"] for m in months)
    paired = [m for m in months if m["status"] == "paired"]
    shifts = [m["buoy_synoptic_hpa"] - m["buoy_all_hours_hpa"] for m in paired]
    return {
        "station_months": len(months),
        "month_counts": {status: counts[status] for status in STATUSES},
        "pressure_hours": sum(m["pressure_hours"] for m in months),
        "paired_synoptic_bins": sum(m["synoptic_bins"] for m in paired),
        "mean_sampling_shift_hpa": statistics.fmean(shifts) if paired else None,
        **metrics([m["difference_hpa"] for m in paired]),
    }


def study(
    buoys: Path = ndbc.DATA,
    reanalysis: Path = DATA,
    *,
    first: int = FIRST,
    last: int = LAST,
    stations: list[str] | None = None,
    details: bool = False,
):
    if not FIRST <= first <= last <= LAST:
        raise ValueError(f"Choose a year range within {FIRST}–{LAST}")
    raw = (buoys / "index.json").read_bytes()
    catalog = json.loads(raw)
    inventory = {card["id"]: card for card in catalog["stations"]}
    if catalog["schema"] != ndbc.VERSION or len(inventory) != len(catalog["stations"]):
        raise ValueError("Unexpected station inventory")
    selected = list(inventory) if stations is None else stations
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= inventory.keys():
        raise ValueError("Choose unique station IDs in the buoy archive")

    grids, sources, climate = _read_grid(reanalysis)
    calendar = list(range(first, last + 1))
    if not set(calendar) <= grids.keys():
        raise ValueError("The pressure archive is missing a requested calendar year")
    all_months, by_station, records = [], [], []
    groups = defaultdict(list)
    for station in sorted(selected):
        ndbc.check_key(station, first)
        card = inventory[station]
        years = card["years"]
        if years != sorted(set(years)) or any(type(y) is not int for y in years):
            raise ValueError(f"Invalid year inventory for {station}")
        available = [y for y in calendar if y in years]
        metadata = (buoys / f"{station}.json").read_bytes()
        annual = json.loads(metadata)
        if annual["station"] != card or set(annual["years"]) != set(map(str, years)):
            raise ValueError(f"Inconsistent station inventory for {station}")
        station_months, distances = [], []
        nodes = defaultdict(list)
        for year in available:
            pressure, meta = pressure_year(buoys, station, year)
            if meta != annual["years"][str(year)]:
                raise ValueError(f"Station metadata changed while reading {station} {year}")
            r, c, node = nearest_node(meta["lat"], meta["lon"])
            nodes[node["node_lat"], node["node_lon"]].append(year)
            distances.append(node["distance_km"])
            months = []
            for month in range(1, 13):
                # Packed pressure is in hundredths of hPa above 1000 hPa.
                grid = 1000 + int(grids[year][month - 1, r, c]) / 100
                row = month_pair(year, month, pressure, grid)
                months.append(row)
                if row["status"] == "paired":
                    groups[year, month, r, c].append(row["difference_hpa"])
            station_months.extend(months)
            if details:
                records.append(
                    {
                        "station": station,
                        "year": year,
                        "station_lat": meta["lat"],
                        "station_lon": meta["lon"],
                        **node,
                        "buoy_url": meta["source_url"],
                        "buoy_sha256": meta["source_sha256"],
                        "hourly_sha256": meta["hourly_sha256"],
                        "grid_url": sources[year]["source_url"],
                        "grid_sha256": sources[year]["source_sha256"],
                        "months": months,
                    }
                )
        all_months.extend(station_months)
        by_station.append(
            {
                "station": station,
                "provider": card["provider"],
                "station_url": card["station_url"],
                "metadata_sha256": hashlib.sha256(metadata).hexdigest(),
                "years": available,
                "unarchived_years": [y for y in calendar if y not in years],
                "nodes": [
                    {"lat": lat, "lon": lon, "years": ys} for (lat, lon), ys in nodes.items()
                ],
                "distance_range_km": [min(distances), max(distances)] if distances else None,
                **summary(station_months),
            }
        )
    report = {
        "schema": 1,
        "quantity": "Monthly sea-level pressure, hPa",
        "difference": "NCEP/NCAR R1 grid minus NDBC buoy",
        "first": first,
        "last": last,
        "minimum_hourly_percent": MIN_PERCENT,
        "required_utc_bins_each_day": [0, 6, 12, 18],
        "buoys": {
            "name": ndbc.SOURCE,
            "url": catalog["source_url"],
            "index_sha256": hashlib.sha256(raw).hexdigest(),
        },
        "reanalysis": climate,
        "station_years": sum(len(s["years"]) for s in by_station),
        "pooled": summary(all_months),
        "equal_grid_month": {
            "nodes": len({(r, c) for _, _, r, c in groups}),
            "shared_grid_months": sum(len(g) > 1 for g in groups.values()),
            **metrics([statistics.fmean(g) for g in groups.values()]),
        },
        "stations": by_station,
        "cautions": CAUTIONS,
    }
    if details:
        report["records"] = records
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buoys", type=Path, default=ndbc.DATA, help="Local NDBC bundle")
    parser.add_argument("--reanalysis", type=Path, default=DATA, help="Local reanalysis bundle")
    parser.add_argument("--first", type=int, default=FIRST)
    parser.add_argument("--last", type=int, default=LAST)
    parser.add_argument("--stations", nargs="+", help="One or more five-digit station IDs")
    parser.add_argument(
        "--details", action="store_true", help="Include station-year records and all months"
    )
    args = parser.parse_args()
    try:
        report = study(**vars(args))
    except (KeyError, OSError, ValueError, TypeError, BadZipFile, EOFError) as exc:
        parser.error(str(exc))
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, allow_nan=False)
    print()


if __name__ == "__main__":
    main()
