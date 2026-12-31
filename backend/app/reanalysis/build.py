"""Read one annual field at a time. Persist only regional and reference statistics."""

import argparse
import calendar
import hashlib
import io
import json
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import BadZipFile

import numpy as np

from app.storms.archive import SHA256 as TRACK_HASH
from app.storms.archive import archive

from . import BASE, FIELDS, FIRST, LAST, SITES, STATS

MAX_FILE = 38 * 1024**2
LAT = np.arange(90.0, -90.01, -2.5)
LON = np.arange(0.0, 360.0, 2.5)
# Spherical areas account for the half-height polar rows.
BOUNDS = np.r_[90, LAT[1:] + 1.25, -90]
WEIGHTS = -np.diff(np.sin(np.radians(BOUNDS))) / 2
REGION = (slice(24, 37), slice(108, 127))
SITE_ROW = [round((90 - lat) / 2.5) for _, lat, _ in SITES]
SITE_COL = [round((360 + lon) / 2.5) for _, _, lon in SITES]
VERSION = 1
BASELINE = (1991, 2020)
MIN_EARLIER_YEARS = 10


def year_steps(year):
    return (365 + calendar.isleap(year)) * 4


def validate_years(years):
    """The compact time axis must preserve all reference and recent years."""
    if (
        not isinstance(years, list)
        or any(type(y) is not int or not FIRST <= y <= LAST for y in years)
        or years != sorted(set(years))
    ):
        raise ValueError("Expected unique, increasing calendar years in the study period")
    missing = sorted(set(range(BASELINE[0], LAST + 1)) - set(years))
    if missing:
        raise ValueError(f"Missing required paired years: {missing}")
    if sum(y < BASELINE[0] for y in years) < MIN_EARLIER_YEARS:
        raise ValueError(f"Need at least {MIN_EARLIER_YEARS} paired years before {BASELINE[0]}")


def validate_source(meta, field, year):
    steps = year_steps(year)
    if (
        any(
            type(meta[key]) is not int
            for key in ("version", "year", "time_steps", "cells", "bytes", "track_matches")
        )
        or (meta["version"], meta["field"], meta["year"]) != (VERSION, field, year)
        or meta["track_sha256"] != TRACK_HASH
        or meta["source_url"] != f"{BASE}{FIELDS[field][0]}.{year}.nc"
        or not re.fullmatch("[a-f0-9]{64}", meta["source_sha256"])
        or not 0 < meta["bytes"] <= MAX_FILE
        or meta["time_steps"] != steps
        or meta["cells"] != steps * len(LAT) * len(LON)
        or meta["track_matches"] < 0
    ):
        raise ValueError(f"Invalid annual metadata for {field} {year}")


def validate_manifest(meta):
    """Validate provenance, ordering and counts for both v1 publication layouts."""
    if not isinstance(meta, dict):
        raise ValueError("Invalid reanalysis manifest")
    years = meta.get("years", list(range(FIRST, LAST + 1)))
    validate_years(years)
    steps = sum(map(year_steps, years))
    if (
        any(type(meta[key]) is not int for key in ("version", "first", "last", "cells"))
        or (meta["version"], meta["first"], meta["last"]) != (VERSION, FIRST, LAST)
        or meta["track_sha256"] != TRACK_HASH
        or tuple(meta["stats"]) != STATS
        or meta["sites"] != [list(x) for x in SITES]
        or meta["cells"] != steps * len(LAT) * len(LON) * len(FIELDS)
        or set(meta["variables"]) != set(FIELDS)
        or not isinstance(meta["sources"], list)
        or len(meta["sources"]) != len(years) * len(FIELDS)
    ):
        raise ValueError("Invalid reanalysis manifest")
    hashes = set()
    counts = {}
    sources = iter(meta["sources"])
    for field in FIELDS:
        for year in years:
            item = next(sources)
            validate_source(item, field, year)
            if item["source_sha256"] in hashes:
                raise ValueError("Duplicate annual source digest")
            hashes.add(item["source_sha256"])
            if counts.setdefault(year, item["track_matches"]) != item["track_matches"]:
                raise ValueError(f"Different storm fix counts for {year}")
        info = meta["variables"][field]
        if (
            info["unit"] != FIELDS[field][3]
            or info["name"] != FIELDS[field][4]
            or not re.fullmatch("[a-f0-9]{64}", info["sha256"])
            or type(info["snapshots"]) is not int
            or info["snapshots"] != steps
            or type(info["track_matches"]) is not int
            or info["track_matches"] != sum(counts.values())
        ):
            raise ValueError(f"Invalid variable metadata for {field}")
    return years


def validate_arrays(arrays, n_years, snapshots, fixes):
    shapes = {
        "monthly": ((n_years * 12, len(STATS), 13, 19), "<i2"),
        "sites": ((snapshots, len(SITES)), "<i2"),
        "global_mean": ((n_years * 12,), "<f4"),
        "belt_mean": ((n_years * 12,), "<f4"),
        "track_ids": ((fixes,), "S14"),
        "track": ((fixes,), "<i2"),
    }
    if set(arrays) != set(shapes) or any(
        arrays[k].shape != shape or arrays[k].dtype != dtype for k, (shape, dtype) in shapes.items()
    ):
        raise ValueError("Incorrect reanalysis dimensions or encoding")
    if not all(np.isfinite(arrays[k]).all() for k in ("global_mean", "belt_mean")):
        raise ValueError("Missing spatial reference")
    mean, low, high, sd = arrays["monthly"].transpose(1, 0, 2, 3)
    if (low > mean).any() or (mean > high).any() or (sd < 0).any():
        raise ValueError("Invalid monthly statistics")


def request_field(url):
    req = Request(url, headers={"User-Agent": "AURORA-NAV/GeoAntilles annual research import"})
    buffer = io.BytesIO()
    digest = hashlib.sha256()
    with urlopen(req, timeout=120) as response:
        length = response.headers.get("Content-Length")
        if response.status != 200 or (length is not None and int(length) > MAX_FILE):
            raise ValueError("Unexpected annual file status or size")
        while block := response.read(1024**2):
            if buffer.tell() + len(block) > MAX_FILE:
                raise ValueError("Source exceeds annual memory limit")
            digest.update(block)
            buffer.write(block)
    size = buffer.tell()
    if length and size != int(length):
        raise ValueError("Truncated annual grid")
    buffer.seek(0)
    return buffer, digest.hexdigest(), size


def request_ranges(url, size):
    """Reassemble one file sequentially. Reject missing, weak or changed validators."""
    if not 0 < size <= MAX_FILE:
        raise ValueError("Invalid range size")
    output = io.BytesIO()
    digest = hashlib.sha256()
    total = tag = None
    while total is None or output.tell() < total:
        start = output.tell()
        end = min(start + size, total or MAX_FILE) - 1
        headers = {
            "Range": f"bytes={start}-{end}",
            "User-Agent": "AURORA-NAV/GeoAntilles annual research import",
            "Accept-Encoding": "identity",
        }
        if tag:
            headers["If-Range"] = tag
        for attempt in range(3):
            try:
                with urlopen(Request(url, headers=headers), timeout=120) as response:
                    match = re.fullmatch(
                        r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
                    )
                    received = response.headers.get("ETag", "")
                    if (
                        response.status != 206
                        or not match
                        or not re.fullmatch(r'"[^"]+"', received)
                    ):
                        raise ValueError("Strong ETag and partial response required")
                    first, last, length = map(int, match.groups())
                    if (
                        not 0 <= first <= last < length <= MAX_FILE
                        or first != start
                        or last != min(end, length - 1)
                    ):
                        raise ValueError("Unexpected byte range")
                    if tag and (total != length or received != tag):
                        raise ValueError("Source revision changed during transfer")
                    tag, total = received, length
                    block = response.read(last - first + 2)
                    if len(block) != last - first + 1:
                        raise OSError("Incomplete range")
                output.write(block)
                digest.update(block)
                break
            except (OSError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(3 * (attempt + 1))
    output.seek(0)
    return output, digest.hexdigest(), total


def check_structure(grid, field, year):
    if not np.array_equal(grid["lat"][:], LAT) or not np.array_equal(grid["lon"][:], LON):
        raise ValueError("Unexpected 2.5 degree grid")
    n = year_steps(year)
    first = (datetime(year, 1, 1) - datetime(1800, 1, 1)).days * 24
    times = grid["time"]
    if not times.attrs["units"].decode().startswith("hours since 1800-01-01 00:00"):
        raise ValueError("Unexpected time origin")
    if not np.array_equal(times[:], first + np.arange(n) * 6):
        raise ValueError("Incomplete or shifted six-hour timeline")
    data = grid[field]
    if data.shape != (n, 73, 144) or data.dtype.kind != "f":
        raise ValueError("Unexpected shape or encoding")
    if "add_offset" in data.attrs or "scale_factor" in data.attrs:
        raise ValueError("Packed arrays require explicit decoding")
    _, unit, level, _, _ = FIELDS[field]
    if data.attrs["units"].decode() != unit or data.attrs["level_desc"].decode() != level:
        raise ValueError("Unexpected units or vertical level")
    return n


def _track_indices(years):
    """Group by fix date, including storms crossing New Year."""
    starts = {str(y): datetime(y, 1, 1) for y in years}
    for storm in archive().values():
        for index, fix in enumerate(storm.track):
            start = starts.get(fix.time[:4])
            if start is None:
                continue
            seconds = int((datetime.fromisoformat(fix.time[:-1]) - start).total_seconds())
            step, remainder = divmod(seconds, 21600)
            if not remainder:
                yield (
                    start.year,
                    (
                        storm.id,
                        index,
                        step,
                        round((90 - fix.lat) / 2.5),
                        round(fix.lon / 2.5) % 144,
                    ),
                )


def track_indices(year):
    """Match exact 00/06/12/18 UTC fixes only."""
    for _, match in _track_indices([year]):
        yield match


def annual_track_ids(years):
    """Recover the exact ID order from the pinned best-track archive in one pass."""
    ids = {y: [] for y in years}
    for year, (storm, index, *_) in _track_indices(years):
        ids[year].append(f"{storm}/{index}")
    return {y: np.array(values, dtype="S14") for y, values in ids.items()}


def convert(values, field):
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite field")
    lo, hi = (75000, 120000) if field == "slp" else (150, 370)
    if np.min(values) < lo or np.max(values) > hi:
        raise ValueError("Unrecognized fill or out-of-domain value")
    return values / 100 if field == "slp" else values - 273.15


def quantize(values, shift=0):
    packed = np.rint((np.asarray(values, dtype=float) - shift) * 100)
    if not np.isfinite(packed).all() or np.any(np.abs(packed) > 32767):
        raise ValueError("Value cannot be represented in hundredths")
    return packed.astype("<i2")


def reduce_grid(grid, field, year):
    n = check_structure(grid, field, year)
    offset = 1000 if field == "slp" else 0
    tracks = list(track_indices(year))
    samples = np.full(len(tracks), np.nan)
    snapshots, tropical, global_, monthly = [], [], [], []
    start = 0
    for month in range(1, 13):
        end = start + calendar.monthrange(year, month)[1] * 4
        # The largest slab is 124 x 73 x 144 float32. Accumulate in float64.
        data = convert(grid[field][start:end], field)
        zone = data[(slice(None), *REGION)].astype(np.float64)
        summary = [zone.mean(0), zone.min(0), zone.max(0), zone.std(0)]
        monthly.append([quantize(v, offset if j < 3 else 0) for j, v in enumerate(summary)])
        snapshots.append(quantize(data[:, SITE_ROW, SITE_COL], offset))
        for i, (_, _, t, y, x) in enumerate(tracks):
            if start <= t < end:
                samples[i] = data[t - start, y, x]
        zonal = data.mean(axis=(0, 2), dtype=np.float64)
        global_.append(WEIGHTS @ zonal)
        # Longitude belt with grid centers from 0 to 30 N.
        band = REGION[0]
        tropical.append(np.average(zonal[band], weights=WEIGHTS[band]))
        start = end
    assert start == n
    return {
        "monthly": np.asarray(monthly),
        "sites": np.concatenate(snapshots),
        "global_mean": np.asarray(global_, dtype="<f4"),
        "belt_mean": np.asarray(tropical, dtype="<f4"),
        "track": quantize(samples, offset),
        "track_ids": np.array([f"{s}/{i}" for s, i, *_ in tracks], dtype="S14"),
        "snapshots": n,
    }


def import_one(directory, field, year, *, range_mib=0, resume_dir=None):
    import h5py

    dest = directory / f"{field}-{year}.npz"
    if dest.exists():
        with np.load(dest, allow_pickle=False) as prior:
            meta = json.loads(str(prior["meta"]))
            if (meta["version"], meta["field"], meta["year"], meta["track_sha256"]) != (
                VERSION,
                field,
                year,
                TRACK_HASH,
            ):
                raise ValueError("Incompatible annual cache")
            for key in prior.files:
                prior[key]  # read to verify archive CRC
            return meta
    if shutil.disk_usage(directory).free < 32 * 1024**2:
        raise OSError("Annual cache storage reserve reached")
    url = f"{BASE}{FIELDS[field][0]}.{year}.nc"
    if resume_dir is not None:
        from .resume import fetch

        path, digest, size = fetch(resume_dir, field, year, chunk_bytes=(range_mib or 4) * 1024**2)
        raw = path.open("rb")
    elif range_mib:
        raw, digest, size = request_ranges(url, range_mib * 1024**2)
    else:
        raw, digest, size = request_field(url)
    with raw, h5py.File(raw, "r") as grid:
        arrays = reduce_grid(grid, field, year)
    steps = arrays.pop("snapshots")
    meta = dict(
        version=VERSION,
        field=field,
        year=year,
        source_url=url,
        source_sha256=digest,
        track_sha256=TRACK_HASH,
        bytes=size,
        time_steps=steps,
        cells=steps * 73 * 144,
        track_matches=len(arrays["track"]),
    )
    tmp = dest.with_suffix(".part")
    with tmp.open("wb") as fp:
        np.savez_compressed(fp, meta=json.dumps(meta), **arrays)
    tmp.replace(dest)
    if resume_dir is not None:
        path.with_suffix(".receipt").unlink(missing_ok=True)
        path.unlink(missing_ok=True)
    return meta


def _read_year(directory, field, year, track_ids):
    with np.load(directory / f"{field}-{year}.npz", allow_pickle=False) as part:
        meta = json.loads(str(part["meta"]))
        validate_source(meta, field, year)
        arrays = {k: part[k] for k in part.files if k != "meta"}
    validate_arrays(arrays, 1, year_steps(year), meta["track_matches"])
    if not np.array_equal(arrays["track_ids"], track_ids):
        raise ValueError(f"Different storm fix alignment for {field} {year}")
    # Monthly minima/maxima and sampled sites were packed at the same precision.
    # Check their boundaries before compacting leap years or crossing a gap.
    r = np.asarray(SITE_ROW) - REGION[0].start
    c = np.asarray(SITE_COL) - REGION[1].start
    start = 0
    for month, summary in enumerate(arrays["monthly"], 1):
        end = start + calendar.monthrange(year, month)[1] * 4
        sites = arrays["sites"][start:end]
        if not (
            np.array_equal(summary[1, r, c], sites.min(axis=0))
            and np.array_equal(summary[2, r, c], sites.max(axis=0))
        ):
            raise ValueError(f"Site timeline mismatch for {field} {year}-{month:02d}")
        start = end
    return meta, arrays


def publish(directory, output, *, available_only=False):
    """Publish a strict full release or explicitly opt into complete cached pairs."""
    years = list(range(FIRST, LAST + 1))
    if available_only:
        years = [
            y for y in years if all((directory / f"{field}-{y}.npz").is_file() for field in FIELDS)
        ]
        validate_years(years)
    output.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output).free < 32 * 1024**2:
        raise OSError("Publication storage reserve reached")
    manifest = dict(
        version=VERSION,
        first=FIRST,
        last=LAST,
        track_sha256=TRACK_HASH,
        variables={},
        stats=STATS,
        sites=SITES,
        sources=[],
        cells=0,
    )
    if available_only:
        manifest["years"] = years
    ids = annual_track_ids(years)
    # Invalid or incomplete input must leave a previously verified publication intact.
    with TemporaryDirectory(dir=output) as temporary:
        stage = Path(temporary)
        for field in FIELDS:
            groups = {}
            for year in years:
                meta, arrays = _read_year(directory, field, year, ids[year])
                manifest["sources"].append(meta)
                manifest["cells"] += meta["cells"]
                for key, values in arrays.items():
                    groups.setdefault(key, []).append(values)
            full = {k: np.concatenate(v) for k, v in groups.items()}
            if len(set(full["track_ids"])) != len(full["track_ids"]):
                raise ValueError("Duplicate storm fix")
            target = stage / f"{field}.npz"
            with target.open("wb") as fp:
                np.savez_compressed(fp, **full)
            manifest["variables"][field] = dict(
                sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                unit=FIELDS[field][3],
                name=FIELDS[field][4],
                track_matches=len(full["track"]),
                snapshots=len(full["sites"]),
            )
        index = json.dumps(manifest, indent=2) + "\n"
        validate_manifest(json.loads(index))
        (stage / "index.json").write_text(index)
        for field in FIELDS:
            (stage / f"{field}.npz").replace(output / f"{field}.npz")
        (stage / "index.json").replace(output / "index.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--first", type=int, default=FIRST)
    ap.add_argument("--last", type=int, default=LAST)
    ap.add_argument(
        "--range-mib",
        type=int,
        default=0,
        choices=(0, 1, 2, 4, 8, 16),
        help="Use sequential verified ranges if full transfers time out",
    )
    ap.add_argument(
        "--resume-dir", type=Path, help="Retain verified chunks until a field is reduced"
    )
    publication = ap.add_mutually_exclusive_group()
    publication.add_argument("--publish", type=Path, help="Require the complete 1948–2025 archive")
    publication.add_argument(
        "--publish-available",
        type=Path,
        help="Offline only. Use paired cached years, requiring 1991–2025 and 10 earlier years.",
    )
    ap.add_argument("--fields", nargs="+", choices=list(FIELDS), default=list(FIELDS))
    args = ap.parse_args()
    if args.publish_available:
        if (
            (args.first, args.last) != (FIRST, LAST)
            or args.fields != list(FIELDS)
            or args.resume_dir
            or args.range_mib
        ):
            ap.error("--publish-available takes only --cache and an output directory")
        try:
            publish(args.cache, args.publish_available, available_only=True)
        except (OSError, KeyError, TypeError, ValueError, BadZipFile, EOFError) as exc:
            ap.error(f"Cannot publish paired years: {exc}")
        return
    if not FIRST <= args.first <= args.last <= LAST:
        ap.error("Choose complete years in the study period")
    args.cache.mkdir(exist_ok=True, parents=True)
    cells = 0
    failures = []
    for year in range(args.last, args.first - 1, -1):
        for field in args.fields:
            for attempt in range(3):
                try:
                    meta = import_one(
                        args.cache,
                        field,
                        year,
                        range_mib=args.range_mib,
                        resume_dir=args.resume_dir,
                    )
                    cells += meta["cells"]
                    print(year, field, "verified cells this run", cells, flush=True)
                    break
                except Exception as exc:
                    print(year, field, "attempt", attempt + 1, repr(exc), flush=True)
                    if isinstance(exc, ValueError) or attempt == 2:
                        failures.append((field, year))
                        break
                    time.sleep(3 * (attempt + 1))
            if shutil.disk_usage(args.cache).free < 32 * 1024**2:
                raise SystemExit("Storage reserve reached. Retry with the same cache.")
    if failures:
        raise SystemExit(f"Incomplete reanalysis: {failures}")
    if args.publish:
        publish(args.cache, args.publish)


if __name__ == "__main__":
    main()
