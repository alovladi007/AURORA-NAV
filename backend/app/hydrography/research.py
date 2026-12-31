"""Offline evidence export, numerical integrity checks and repeatable lookup measurements."""

import csv
import gzip
import io
import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from .atlas import Release, Unavailable
from .build import MONTHS
from .dataset import MISSING_COUNT, TEMP_OFFSET, TITLE
from .physics import mackenzie

DOI = "https://doi.org/10.25921/va26-hv25"


def verify(release: Release) -> dict:
    """Scan every paired value, distinguishing supported cells from analyzed means."""
    paired = both = modeled = 0
    for key in release.shards:
        grid = release.load(*key)
        for row_batch in range(0, len(grid.lat), 512):
            rows = slice(row_batch, row_batch + 512)
            valid = grid.paired[rows]
            temperature = (grid.fields["temperature"][rows].astype(float) - TEMP_OFFSET) / 1000
            salinity = grid.fields["salinity"][rows] / 1000
            support = valid.copy()
            for name in ("temperature_count", "salinity_count"):
                counts = grid.fields[name][rows]
                support &= (counts != MISSING_COUNT) & (counts > 0)
            if np.any(valid & ((temperature < -4) | (temperature > 50) | (salinity > 55))):
                raise Unavailable("Out-of-range analyzed value")
            domain = (
                valid
                & (temperature >= 2)
                & (temperature <= 30)
                & (salinity >= 25)
                & (salinity <= 40)
            )
            speed = mackenzie(temperature, salinity, grid.depth.astype(float))[domain]
            if not np.all((speed > 1400) & (speed < 1700)):
                raise Unavailable("Out-of-range estimated sound speed")
            paired += int(valid.sum())
            both += int(support.sum())
            modeled += int(domain.sum())
    return {
        "fields": len(release.shards),
        "source_archives": sum(len(item["sources"]) for item in release.manifest["shards"]),
        "profiles": release.catalog()["profiles"],
        "paired_levels": paired,
        "levels_with_both_local_counts": both,
        "within_sound_speed_domain": modeled,
    }


def benchmark(release: Release, iterations: int) -> dict:
    """Benchmark warm-cache Python profile lookups, excluding HTTP and JSON transport."""
    if not 1 <= iterations <= 100000:
        raise ValueError("Iteration count must be within 1–100000")
    grid = release.load()
    rows = np.random.default_rng(23).integers(len(grid.lat), size=iterations)
    durations = []
    levels = 0
    for row in rows:
        lat, lon = float(grid.lat[row]), float(grid.lon[row])
        start = time.perf_counter_ns()
        result = grid.profile(lat, lon)
        durations.append((time.perf_counter_ns() - start) / 1e6)
        if result["distance_km"] != 0 or result["lat"] != lat or result["lon"] != lon:
            raise ValueError("Grid round-trip failed")
        levels += len(result["levels"])
    return {
        "scope": "warm annual Python profile lookups, no HTTP",
        "lookups": iterations,
        "levels_read": levels,
        "median_ms": round(float(np.median(durations)), 4),
        "p95_ms": round(float(np.percentile(durations, 95)), 4),
    }


def qa_rows(release: Release) -> Iterator[dict]:
    """One source-grounded exercise per profile, with 5° groups fixed across periods."""
    for period, month in release.shards:
        grid = release.load(period, month)
        for row in range(len(grid.lat)):
            lat, lon = float(grid.lat[row]), float(grid.lon[row])
            block = f"woa23-cellblock-{int((lat + 90) // 5)}-{int((lon + 180) // 5)}"
            indices = np.flatnonzero(grid.paired[row])
            # Pick a real level and task without relying on process-randomized Python hashes.
            seed = int((lat + 90) * 2) * 37 + int((lon + 180) * 2) + month * 13 + int(period[:4])
            col = int(indices[seed % len(indices)])
            depth = int(grid.depth[col])
            value = grid.values(row, col)
            context = f"WOA23 {period}, {MONTHS[month].lower()}, lat {lat}, lon {lon}, {depth} m."
            if seed % 3 == 0 and col != indices[0]:
                upper = grid.values(row, int(indices[0]))
                top = int(grid.depth[indices[0]])
                delta = value["temperature_c"] - upper["temperature_c"]
                question = (
                    f"{context} Temperature is {value['temperature_c']:.3f} °C here and "
                    f"{upper['temperature_c']:.3f} °C at {top} m. What is the deeper minus "
                    "shallower temperature difference, and is it a time trend?"
                )
                answer = (
                    f"The difference is {delta:+.3f} °C. Both levels share a climatological "
                    "period. Their vertical contrast cannot establish a time trend."
                )
            elif seed % 3 == 1:
                question = (
                    f"{context} This analyzed field has local temperature and salinity counts "
                    f"of {value['temperature_count'] if value['temperature_count'] is not None else 'unreported'} "
                    f"and {value['salinity_count'] if value['salinity_count'] is not None else 'unreported'}. "
                    "Is there reported local support for both variables? Is this a live reading?"
                )
                known = bool(value["temperature_count"] and value["salinity_count"])
                answer = (
                    (
                        "Both counts are positive. "
                        if known
                        else "Positive counts are not reported for both variables. "
                    )
                    + "The gridded values are climate normals. They cannot establish current conditions."
                )
            else:
                question = (
                    f"{context} Given {value['temperature_c']:.3f} °C and practical salinity "
                    f"{value['salinity']:.3f}, what does the Mackenzie equation estimate for "
                    "sound speed within its published domain?"
                )
                speed = value["sound_speed_m_s"]
                answer = (
                    f"The model estimate is {speed:.3f} m/s for this climatological level."
                    if speed is not None
                    else "The input lies outside the supported domain of 2–30 °C, salinity 25–40 "
                    "and depth 0–8000 m. I would omit the estimate."
                )
            yield {
                "id": f"woa23-{period}-{month:02d}-{lat}-{lon}-{depth}",
                "group": block,
                "question": question,
                "answer": answer,
                "source": f"{TITLE}, NCEI Accession 0270533",
                "url": DOI,
                "license": "US-PD",
                "sha256": grid.source.digest,
            }


@contextmanager
def _output(target: Path):
    """Use a fresh path. Suppress gzip timestamps and filenames for repeatable exports."""
    with target.open("xb") as raw:
        if target.suffix == ".gz":
            with gzip.GzipFile(
                fileobj=raw, filename="", mode="wb", compresslevel=3, mtime=0
            ) as zipped:
                with io.TextIOWrapper(zipped, encoding="utf-8", newline="") as stream:
                    yield stream
        else:
            with io.TextIOWrapper(raw, encoding="utf-8", newline="") as stream:
                yield stream


def export(release: Release, target: Path, qa: bool) -> int:
    """Stream a new file, refusing to overwrite prior experiments or concatenate duplicate rows."""
    count = 0
    with _output(target) as stream:
        if qa:
            for record in qa_rows(release):
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1
        else:
            writer = csv.writer(stream)
            writer.writerow(
                [
                    "period",
                    "month",
                    "lat",
                    "lon",
                    "depth_m",
                    "temperature_c",
                    "salinity",
                    "temperature_count",
                    "salinity_count",
                    "sound_speed_m_s",
                    "doi",
                    "sha256",
                ]
            )
            for period, month in release.shards:
                grid = release.load(period, month)
                for row in range(len(grid.lat)):
                    for col in np.flatnonzero(grid.paired[row]):
                        value = grid.values(row, col)
                        writer.writerow(
                            [
                                period,
                                month,
                                grid.lat[row],
                                grid.lon[row],
                                grid.depth[col],
                                value["temperature_c"],
                                value["salinity"],
                                value["temperature_count"],
                                value["salinity_count"],
                                value["sound_speed_m_s"],
                                DOI,
                                grid.source.digest,
                            ]
                        )
                        count += 1
    return count
