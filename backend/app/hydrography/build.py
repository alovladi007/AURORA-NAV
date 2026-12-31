"""Stream WOA23, pair T and S by coordinate and depth, and publish a checked release."""

import gzip
import json
import math
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import numpy as np

from .dataset import (
    DEFAULT_PERIOD,
    MISSING_COUNT,
    MISSING_VALUE,
    NORMALS,
    SOURCE,
    TEMP_OFFSET,
    TITLE,
    VARIABLES,
    Bounds,
    sha256,
    url_for,
)

MONTHS = (
    "ANNUAL JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER"
).split()
MAX_DOWNLOAD = 20 * 1024**2
MAX_TEXT = 96 * 1024**2


@contextmanager
def archive(url: str, local_dir: Path | None):
    """No implicit network access when a local archive directory is selected."""
    filename = url.rsplit("/", 1)[-1]
    if local_dir is not None:
        yield local_dir / filename
        return
    with tempfile.TemporaryDirectory(prefix="woa23-") as tmp:
        path = Path(tmp) / filename
        for attempt in range(3):
            try:
                with urlopen(url, timeout=60) as response, path.open("wb") as target:
                    while chunk := response.read(128 * 1024):
                        if target.tell() + len(chunk) > MAX_DOWNLOAD:
                            raise ValueError(f"{filename} exceeds the archive size limit")
                        target.write(chunk)
                break
            except (URLError, TimeoutError, ConnectionError):
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
        yield path


def depth_axis(stream, name: str, month: int) -> tuple[int, ...]:
    variable, code = VARIABLES[name]
    label = "Climatological mean" if code == "an" else "Data distribution"
    expected = f"#WOA23 one-degree {MONTHS[month]} {variable} {label}"
    header = stream.readline(2048).strip()
    if header != expected:
        raise ValueError(f"Expected {expected!r}, received {header!r}")
    axis = stream.readline(2048).strip()
    if not axis.startswith("#COMMA SEPARATED LATITUDE, LONGITUDE, AND VALUES AT DEPTHS (M):"):
        raise ValueError("Unrecognized NOAA depth axis")
    depths = tuple(map(int, axis.split(":", 1)[1].split(",")))
    if (
        len(depths) != (57 if month else 102)
        or depths[0] != 0
        or depths[-1] != (1500 if month else 5500)
        or any(b <= a for a, b in zip(depths, depths[1:]))
    ):
        raise ValueError("Invalid standard depth sequence")
    return depths


def read_field(path: Path, name: str, month: int, bounds: Bounds):
    """Parse a ragged row at a time. Omitted trailing and interior values stay missing."""
    is_count = name.endswith("_count")
    missing = MISSING_COUNT if is_count else MISSING_VALUE
    dtype = "<u4" if is_count else "<u2"
    with gzip.open(path, "rt", encoding="ascii") as source:
        depths = depth_axis(source, name, month)
        field = np.full((bounds.size, len(depths)), missing, dtype=dtype)
        seen = set()
        rejected = total = 0
        while line := source.readline(4096):
            total += len(line)
            if len(line) == 4096 or total > MAX_TEXT:
                raise ValueError(f"Oversized data in {path.name}")
            latitude, longitude, row = line.strip().split(",", 2)
            lat, lon = float(latitude), float(longitude)
            if not (-90 < lat < 90 and -180 < lon < 180 and lat % 1 == 0.5 and lon % 1 == 0.5):
                raise ValueError(f"Off-grid coordinate {lat}, {lon}")
            if not bounds.contains(lat, lon):
                continue
            cell = int(lat - bounds.south) * (bounds.east - bounds.west) + int(lon - bounds.west)
            if cell in seen:
                raise ValueError(f"Duplicate grid cell {lat}, {lon}")
            seen.add(cell)
            values = row.split(",")
            if len(values) > len(depths):
                raise ValueError("More values than standard depths")
            for index, token in enumerate(values):
                if not token.strip():
                    continue
                value = float(token)
                if is_count:
                    if value.is_integer() and 0 <= value < MISSING_COUNT:
                        field[cell, index] = int(value)
                    else:
                        rejected += 1
                    continue
                lower, upper = (-4.0, 50.0) if name == "temperature" else (0.0, 55.0)
                if not (math.isfinite(value) and lower <= value <= upper):
                    rejected += 1
                    continue
                offset = TEMP_OFFSET if name == "temperature" else 0
                field[cell, index] = round(value * 1000) + offset
    return depths, field, {"regional_rows": len(seen), "rejected_values": rejected}


def build_shard(
    directory: Path,
    bounds: Bounds,
    period: str,
    month: int,
    local_dir: Path | None,
    required_hashes: dict[str, str] | None,
) -> dict:
    fields = {}
    sources = {}
    axis = None
    for name in VARIABLES:
        url = url_for(period, month, name)
        print(f"Reading {url.rsplit('/', 1)[1]}", file=sys.stderr, flush=True)
        with archive(url, local_dir) as path:
            digest = sha256(path)
            if required_hashes is not None and required_hashes.get(url) != digest:
                raise ValueError(f"Unpinned or changed archive: {url}")
            depths, fields[name], stats = read_field(path, name, month, bounds)
            if axis is not None and depths != axis:
                raise ValueError(f"Unequal depth axes in {period} month {month}")
            axis = depths
            sources[name] = {"url": url, "bytes": path.stat().st_size, "sha256": digest, **stats}
    valid = (fields["temperature"] != MISSING_VALUE) & (fields["salinity"] != MISSING_VALUE)
    rows = np.flatnonzero(valid.any(axis=1))
    if not len(rows):
        raise ValueError("No paired ocean data in selected area")
    width = bounds.east - bounds.west
    # Keep integer coordinates, storing -74.5 as the cell beginning at -75.
    arrays = {
        "lat": (rows // width + bounds.south).astype("<i2"),
        "lon": (rows % width + bounds.west).astype("<i2"),
        "depth": np.array(axis, dtype="<i2"),
    }
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".npz", delete=False) as temp:
        path = Path(temp.name)
        try:
            for name in VARIABLES:
                arrays[name] = fields.pop(name)[rows]
            np.savez_compressed(temp, **arrays)
            temp.flush()
            digest = sha256(path)
            filename = f"{period}-{month:02d}-{digest[:16]}.npz"
            path.chmod(0o644)
            os.replace(path, directory / filename)
        finally:
            path.unlink(missing_ok=True)
    return {
        "period": period,
        "month": month,
        "file": filename,
        "sha256": digest,
        "profiles": int(len(rows)),
        "paired_levels": int(valid.sum()),
        "sources": sources,
    }


def build(
    directory: Path,
    bounds: Bounds,
    annual_only: bool = False,
    history: bool = True,
    local_dir: Path | None = None,
    pinned_manifest: Path | None = None,
) -> dict:
    """Publish the manifest last. Readers never observe a partially written release."""
    directory.mkdir(parents=True, exist_ok=True)
    required_hashes = None
    if pinned_manifest is not None:
        pinned = json.loads(pinned_manifest.read_text(encoding="utf-8"))
        required_hashes = {
            source["url"]: source["sha256"]
            for item in pinned["shards"]
            for source in item["sources"].values()
        }
    shards = [
        build_shard(directory, bounds, period, month, local_dir, required_hashes)
        for period in (NORMALS if history else [DEFAULT_PERIOD])
        for month in range(13 if period == DEFAULT_PERIOD and not annual_only else 1)
    ]
    manifest = {
        "schema": 1,
        "title": TITLE,
        "source_url": SOURCE,
        "bounds": bounds.as_dict(),
        "grid_degrees": 1,
        "shards": shards,
    }
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=directory, delete=False
    ) as temp:
        json.dump(manifest, temp, indent=2, sort_keys=True)
        temp.write("\n")
    path = Path(temp.name)
    path.chmod(0o644)
    os.replace(path, directory / "manifest.json")
    return manifest
