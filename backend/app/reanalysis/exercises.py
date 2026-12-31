"""Stream year-partitioned Ocean AI exercises from a local NOAA PSL reanalysis release."""

import argparse
import calendar
import hashlib
import json
import re
import struct
from collections import Counter
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np
from numpy.lib.format import read_array_header_1_0, read_magic

from app.ocean_ai.atlas_exercises import export as write_jsonl
from app.ocean_ai.prepare import file_digest
from app.ocean_ai.split import split_name
from app.storms.archive import SHA256 as TRACK_HASH

from . import BASE, DATA, FIELDS, FIRST, LAST, STATS
from .outlook import COLS, NODES, ORDER, ROWS, TEST_YEAR, VALIDATION_YEAR

MONTH = struct.Struct(f"<{len(STATS) * NODES}h")
SOURCE = "NCEP/NCAR Reanalysis 1 provided by NOAA PSL, Boulder, Colorado, USA"
TASKS = ("range", "distances", "midrange_offset", "one_sd", "si_units", "four_sd")


def period(year: int) -> str:
    if not FIRST <= year <= LAST:
        raise ValueError("Year outside the reanalysis release")
    if year < VALIDATION_YEAR:
        return "train"
    return "validation" if year < TEST_YEAR else "test"


@lru_cache(maxsize=128)
def year_group(year: int) -> str:
    """Encode the fixed time boundary in a group that prepare will assign correctly.

    Only the calendar year enters this mapping. The first matching suffix is
    canonical, independent of source values, records selected or model scores.
    """
    expected = period(year)
    for suffix in range(1000):
        group = f"ncep-r1-year-{year}-{suffix:03d}"
        if split_name(group) == expected:
            return group
    raise ValueError(f"Cannot encode the chronological partition for {year}")


def _release_years(meta):
    """Both fields must use the same chronological sequence of complete years."""
    full = list(range(FIRST, LAST + 1))
    years = meta.get("years", full)
    if (
        not isinstance(years, list)
        or any(type(year) is not int or not FIRST <= year <= LAST for year in years)
        or years != sorted(set(years))
    ):
        raise ValueError("Expected sorted, unique calendar years within the release period")
    if years != full and (
        sum(year < VALIDATION_YEAR for year in years) < 10
        or not set(range(VALIDATION_YEAR, LAST + 1)).issubset(years)
    ):
        raise ValueError(
            "Partial releases require 10 training years and all validation and test years"
        )
    return years


def _manifest(directory, index_sha256):
    index = (directory / "index.json").read_bytes()
    digest = hashlib.sha256(index).hexdigest()
    if index_sha256 is not None and digest != index_sha256:
        raise ValueError("Unexpected reanalysis index digest")
    meta = json.loads(index)
    years = _release_years(meta)
    expected = [(field, year) for field in ORDER for year in years]
    if (
        (meta["version"], meta["first"], meta["last"]) != (1, FIRST, LAST)
        or meta["track_sha256"] != TRACK_HASH
        or tuple(meta["stats"]) != STATS
        or STATS != ("mean", "min", "max", "sd")
        or set(meta["variables"]) != set(ORDER)
        or [(item["field"], item["year"]) for item in meta["sources"]] != expected
    ):
        raise ValueError(
            "Expected ordered NCEP/NCAR sources matching both fields and all listed years"
        )

    sources = {}
    counts = Counter()
    digests = set()
    for item in meta["sources"]:
        field, year = item["field"], item["year"]
        steps = (365 + calendar.isleap(year)) * 4
        if (
            item["version"] != 1
            or item["track_sha256"] != TRACK_HASH
            or item["source_url"] != f"{BASE}{FIELDS[field][0]}.{year}.nc"
            or not re.fullmatch("[a-f0-9]{64}", item["source_sha256"])
            or item["source_sha256"] in digests
            or item["time_steps"] != steps
            or item["cells"] != steps * 73 * 144
            or item["bytes"] <= 0
        ):
            raise ValueError(f"Invalid annual source for {field} {year}")
        digests.add(item["source_sha256"])
        counts[field] += steps
        sources[field, year] = item

    hashes = {"index.json": digest}
    if meta["cells"] != counts.total() * 73 * 144:
        raise ValueError("Unexpected number of source cells")
    for field in ORDER:
        info = meta["variables"][field]
        if (
            info["unit"] != FIELDS[field][3]
            or info["name"] != FIELDS[field][4]
            or info["snapshots"] != counts[field]
        ):
            raise ValueError(f"Unexpected variable metadata for {field}")
        hashes[f"{field}.npz"] = info["sha256"]
    return sources, hashes, years


def _monthly(stack, directory, field, hashes, months):
    """Verify the container before reading only its monthly NPY member."""
    filename = f"{field}.npz"
    raw = stack.enter_context((directory / filename).open("rb"))
    if hashlib.file_digest(raw, "sha256").hexdigest() != hashes[filename]:
        raise ValueError(f"Failed checksum for {filename}")
    raw.seek(0)
    archive = stack.enter_context(ZipFile(raw))
    if archive.namelist().count("monthly.npy") != 1:
        raise ValueError("Expected exactly one monthly array")
    member = archive.getinfo("monthly.npy")
    stream = stack.enter_context(archive.open(member))
    if read_magic(stream) != (1, 0):
        raise ValueError("Unexpected NPY format")
    shape, fortran, dtype = read_array_header_1_0(stream)
    if (
        shape != (months, len(STATS), ROWS, COLS)
        or fortran
        or dtype != np.dtype("<i2")
        or member.file_size != stream.tell() + months * MONTH.size
    ):
        raise ValueError(f"Unexpected monthly array for {field}")
    return stream


def _task(task, field, mean, low, high, sd):
    """Use integer hundredths until the final display step, including unit offsets."""
    unit = FIELDS[field][3]
    if task == "range":
        return (
            "What is the range of the six-hourly estimates?",
            f"The displayed maximum minus the minimum is {(high - low) / 100:.2f} {unit}.",
        )
    if task == "distances":
        return (
            "How far is the mean from each extreme?",
            f"It is {(mean - low) / 100:.2f} {unit} above the minimum "
            f"and {(high - mean) / 100:.2f} {unit} below the maximum.",
        )
    if task == "midrange_offset":
        return (
            "Subtract the midpoint of the extremes from the mean. Give a signed result to three decimals.",
            f"Mean minus midrange is {(2 * mean - low - high) / 200:+.3f} {unit}.",
        )
    if task == "one_sd":
        return (
            "Give the endpoints one population standard deviation either side of the mean.",
            f"The endpoints are {(mean - sd) / 100:.2f} and {(mean + sd) / 100:.2f} {unit}.",
        )
    if task == "si_units":
        if field == "slp":
            return (
                "Convert the mean and standard deviation to pascals using 100 Pa per hPa.",
                f"The mean is {mean} Pa and the standard deviation is {sd} Pa.",
            )
        return (
            "Convert the mean and standard deviation to kelvins. The temperature offset is 273.15.",
            f"The mean is {(mean + 27315) / 100:.2f} K and the standard deviation is {sd / 100:.2f} K.",
        )
    if task == "four_sd":
        delta = high - low - 4 * sd
        comparison = "equal to" if not delta else "greater than" if delta > 0 else "less than"
        return (
            "Compare the range with four population standard deviations. Give the absolute difference.",
            f"The range is {comparison} four standard deviations. The difference is {abs(delta) / 100:.2f} {unit}.",
        )
    raise ValueError("Unknown exercise type")


def _example(field, year, month, node, packed, source):
    mean, low, high, sd = packed
    if field == "slp":
        # Only the three levels have a 1000 hPa offset. Differences do not.
        mean, low, high = mean + 100000, low + 100000, high + 100000
        lower, upper = 75000, 120000
    else:
        lower, upper = -12315, 9685
    # Twice the population SD cannot exceed the range. Allow two hundredths
    # for independently rounded SD, minimum and maximum.
    if not (lower <= low <= mean <= high <= upper and 0 <= 2 * sd <= high - low + 2):
        raise ValueError(f"Invalid monthly statistics for {field} {year}-{month:02d} node {node}")
    row, column = divmod(node, COLS)
    lat, lon = 30 - row * 2.5, -90 + column * 2.5
    samples = calendar.monthrange(year, month)[1] * 4
    identifier = f"ncep-r1-{field}-{year}-{month:02d}-node-{node:03d}"
    task = TASKS[int(hashlib.sha256(identifier.encode()).hexdigest()[:8], 16) % len(TASKS)]
    question, answer = _task(task, field, mean, low, high, sd)
    unit, name = FIELDS[field][3:]
    prompt = (
        f"NCEP/NCAR Reanalysis 1, {year}-{month:02d} UTC, grid node {node} "
        f"at latitude {lat:.1f}, longitude {lon:.1f}. {name} ({unit}), "
        f"{samples} six-hourly model estimates. Use these rounded monthly values. "
        f"Mean {mean / 100:.2f}, minimum {low / 100:.2f}, maximum {high / 100:.2f}, "
        f"population standard deviation {sd / 100:.2f}."
    )
    return {
        "id": identifier,
        "group": year_group(year),
        "question": f"{prompt} {question}",
        "answer": answer,
        "task": task,
        "observation": {
            "year": year,
            "month": month,
            "node": node,
            "lat": lat,
            "lon": lon,
            "field": field,
            "unit": unit,
            "samples": samples,
            "mean": mean / 100,
            "min": low / 100,
            "max": high / 100,
            "sd": sd / 100,
        },
        "source": SOURCE,
        "url": source["source_url"],
        "sha256": source["source_sha256"],
        "license": "US-PD",
    }


def export(
    archive: Path,
    output: Path,
    *,
    first: int = FIRST,
    last: int = LAST,
    field: str | None = None,
    stride: int = 1,
    limit: int | None = None,
    index_sha256: str | None = None,
) -> dict:
    """Verify the release, then stream selected node-month-field exercises."""
    if not FIRST <= first <= last <= LAST or not 1 <= stride <= NODES:
        raise ValueError(f"Choose years {FIRST}–{LAST} and a node stride from 1 to {NODES}")
    if field is not None and field not in ORDER:
        raise ValueError("Unknown atmospheric field")
    if limit is not None and limit < 1:
        raise ValueError("Limit must be positive")
    sources, hashes, included = _manifest(archive, index_sha256)
    selected = [year for year in included if first <= year <= last]
    if not selected:
        raise ValueError("No available years in the requested range")
    omitted = sorted(set(range(FIRST, LAST + 1)).difference(included))
    fields = (field,) if field else ORDER
    nodes = range(0, NODES, stride)
    available = len(selected) * 12 * len(nodes) * len(fields)
    requested = available if limit is None else min(available, limit)
    counts = Counter()
    years = {}

    def records():
        with ExitStack() as stack:
            streams = {
                key: _monthly(stack, archive, key, hashes, len(included) * 12) for key in ORDER
            }
            # NPZ positions are compact, calendar labels and splits are not.
            offset = included.index(selected[0]) * 12 * MONTH.size
            for key in fields:
                streams[key].seek(offset, 1)
            remaining = requested
            for year in selected:
                group = year_group(year)
                split = split_name(group)
                if split != period(year):
                    raise ValueError("Atmospheric group assigned to the wrong period")
                years[year] = {"group": group, "split": split, "rows": 0}
                for month in range(1, 13):
                    data = {key: MONTH.unpack(streams[key].read(MONTH.size)) for key in fields}
                    for node in nodes:
                        for key in fields:
                            packed = data[key][node::NODES]
                            yield _example(key, year, month, node, packed, sources[key, year])
                            counts[key] += 1
                            years[year]["rows"] += 1
                            remaining -= 1
                            if remaining == 0:
                                return
            raise ValueError("Incomplete exercise coverage")

    def verified():
        yield from records()
        # Keep this check inside the generator so the writer cannot publish
        # after a concurrent replacement, including during a bounded export.
        if any(file_digest(archive / name) != digest for name, digest in hashes.items()):
            raise ValueError("Reanalysis release changed during export")

    result = write_jsonl(verified(), output)
    return {
        **result,
        "inputs": hashes,
        "selection": {
            "first": first,
            "last": last,
            "field": field,
            "stride": stride,
            "limit": limit,
        },
        "fields": counts,
        "years": years,
        **({"available_years": included, "omitted_years": omitted} if omitted else {}),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, required=True, help="New .jsonl or .jsonl.gz")
    parser.add_argument("--index-sha256", help="Optional trusted SHA-256 of the release index")
    parser.add_argument("--first", type=int, default=FIRST)
    parser.add_argument("--last", type=int, default=LAST)
    parser.add_argument("--field", choices=ORDER, help="Default: both variables")
    parser.add_argument("--stride", type=int, default=1, help="Take every Nth row-major node")
    parser.add_argument("--limit", type=int, help="Stop after the first N records")
    args = parser.parse_args(argv)
    try:
        report = export(**vars(args))
    except (OSError, KeyError, TypeError, ValueError, BadZipFile, struct.error) as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
