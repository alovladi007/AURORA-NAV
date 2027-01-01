"""Stream attributed historical science exercises into Ocean AI JSONL."""

import argparse
import csv
import gzip
import hashlib
import json
import tempfile
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from itertools import islice
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from numpy.lib.format import read_array_header_1_0, read_magic

from app.buoys import archive as buoys
from app.relief import build as relief
from app.storms import archive as storms

from .prepare import MAX_LINE, file_digest, validate
from .split import split_name

STATUS = {
    "HU": "hurricane",
    "TS": "tropical storm",
    "TD": "tropical depression",
    "SS": "subtropical storm",
    "SD": "subtropical depression",
    "EX": "extratropical cyclone",
    "LO": "other low pressure system",
    "WV": "tropical wave",
    "DB": "disturbance",
}
LAYERS = ("mean", "low", "high", "sd", "negative")
ETOPO = "NOAA NCEI ETOPO 2022 15 Arc-Second Global Relief Model"


def _variant(key: str, size: int) -> int:
    """Assign one task per record independently of export order, sampling or shard size."""
    return hashlib.sha256(key.encode()).digest()[0] % size


def _exercise(
    identifier: str, group: str, observation: dict, prompt: str, fields: dict, qa=None
) -> dict:
    if qa is None:
        task = "observation"
        question = (
            f"{prompt} Extract these fields as JSON. Use keys {', '.join(fields)} "
            "in that order and null for missing values."
        )
        answer = json.dumps(fields, separators=(",", ":"), allow_nan=False)
    else:
        task, question, answer = qa
        question = f"{prompt} {question}"
    return dict(
        id=identifier,
        group=group,
        task=task,
        observation=observation,
        question=question,
        answer=answer,
    )


def _fix(storm: storms.Storm, p: storms.Fix) -> dict:
    key = f"hurdat2-{storm.id}-{p.time}"
    fields = dict(
        status=p.status, event=p.event or None, wind_kt=p.wind_kt, pressure_hpa=p.pressure_hpa
    )
    wind = "unreported" if p.wind_kt is None else f"{p.wind_kt} kt"
    pressure = "unreported" if p.pressure_hpa is None else f"{p.pressure_hpa} hPa"
    prompt = (
        f"Atlantic HURDAT2 best track, {storm.id} ({storm.name}), {p.time}, "
        f"latitude {p.lat:.1f}, longitude {p.lon:.1f}. Status {p.status}, "
        f"event {p.event or 'unmarked'}, maximum sustained wind {wind}, "
        f"central pressure {pressure}."
    )
    qa = None
    match _variant(key, 4):
        case 1:
            qa = (
                "wind_conversion",
                "Give the wind estimate in m/s to two decimals, using 1 kt = 1852 m per hour.",
                f"The best-track estimate is {p.wind_kt * 1852 / 3600:.2f} m/s."
                if p.wind_kt is not None
                else "Wind speed is missing. A numerical conversion is unavailable.",
            )
        case 2:
            qa = (
                "storm_status",
                "Decode the storm class. Does this fix carry a landfall flag?",
                f"The class is {STATUS[p.status]}. "
                + (
                    "The L marker records a landfall at this fix."
                    if p.event == "L"
                    else "This fix has no landfall flag. Other times remain unresolved."
                ),
            )
        case 3:
            qa = (
                "central_pressure",
                "What central pressure in pascals does this historical entry support?",
                f"The estimate is {100 * p.pressure_hpa} Pa. Each hPa is 100 Pa."
                if p.pressure_hpa is not None
                else "Central pressure is unreported. The other fields cannot determine it.",
            )
    return dict(
        **_exercise(
            key,
            f"hurdat2-season-{storm.id[-4:]}",
            dict(storm=storm.id, time=p.time, lat=p.lat, lon=p.lon, **fields),
            prompt,
            fields,
            qa,
        ),
        source="NOAA National Hurricane Center, Atlantic HURDAT2",
        url=storms.SOURCE,
        license="US-PD",
        sha256=storms.SHA256,
    )


def storm_rows(season: int | None = None) -> Iterator[dict]:
    """Verify even a limited export, then reuse the archive parser one storm at a time."""
    with gzip.open(storms.DATA, "rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != storms.SHA256:
            raise ValueError("Unexpected HURDAT2 checksum")
        stream.seek(0)
        for header in stream:
            code, _, count, _ = header.split(b",")
            lines = islice(stream, int(count))
            if season is not None and int(code[-4:]) != season:
                for _ in lines:
                    pass
                continue
            (storm,) = storms.parse(header + b"".join(lines)).values()
            for fix in storm.track:
                yield _fix(storm, fix)


def _stripes(stream, shape: tuple[int, int]) -> Iterator[np.ndarray]:
    """Read only one little-endian Int16 row per layer of the regional NPZ at a time."""
    if read_magic(stream) != (1, 0):
        raise ValueError("Unexpected ETOPO array header")
    dimensions, fortran, dtype = read_array_header_1_0(stream)
    if dimensions != shape or fortran or dtype != np.dtype("<i2"):
        raise ValueError("Unexpected ETOPO layer shape, order or dtype")
    for _ in range(shape[0]):
        yield np.frombuffer(stream.read(2 * shape[1]), dtype=dtype, count=shape[1])
    if stream.read(1):
        raise ValueError("Unexpected trailing ETOPO data")


def _cell(y: int, x: int, lat: float, lon: float, values: tuple, tile: dict) -> dict:
    mean, low, high, sd, negative = values
    if not (-12000 <= low <= mean <= high <= 10000 and sd >= 0 and 0 <= negative <= 64):
        raise ValueError(f"Invalid ETOPO bin {y}, {x}")
    key = f"etopo2022-antilles-r{y}-c{x}"
    # Match app.hydrography.research.qa_rows so WOA23 and ETOPO hold out the same blocks.
    group = f"woa23-cellblock-{int((lat + 90) // 5)}-{int((lon + 180) // 5)}"
    fields = dict(mean_m=mean, low_m=low, high_m=high, sd_m=sd, negative_count=negative)
    prompt = (
        f"ETOPO 2022 model bin centered at latitude {lat:.6f}, longitude {lon:.6f}. "
        f"Of 64 elevations, {negative} are below zero. Rounded mean {mean} m, "
        f"standard deviation {sd} m, outward-rounded bounds {low} to {high} m."
    )
    qa = None
    match _variant(key, 4):
        case 1:
            pct = f"{negative * 100 / 64:.4f}".rstrip("0").rstrip(".")
            qa = (
                "negative_fraction",
                "What percentage is negative and how many samples are nonnegative?",
                f"{pct}% are negative. The remaining {64 - negative} samples are zero or higher.",
            )
        case 2:
            qa = (
                "relief_span",
                "How wide is this elevation interval? Could the unrounded range be narrower?",
                f"The interval spans {high - low} m. Outward rounding can widen the range."
                if high != low
                else "The interval spans 0 m. The range cannot be narrower.",
            )
        case 3:
            qa = (
                "mean_offsets",
                "How far is the displayed mean from each bound?",
                f"It is {mean - low} m above the lower bound and {high - mean} m below the upper bound.",
            )
    return dict(
        **_exercise(key, group, dict(lat=lat, lon=lon, samples=64, **fields), prompt, fields, qa),
        source=f"{ETOPO}, tile {tile['tile']}",
        url=relief.URL + tile["file"],
        license="CC0-1.0",
        sha256=tile["sha256"],
    )


def relief_rows(stride: int = 1) -> Iterator[dict]:
    """Sample disjoint regional bins. The coarser global product reuses pixels and is excluded."""
    if stride < 1:
        raise ValueError("Stride must be positive")
    manifest = json.loads((relief.DATA / "manifest.json").read_text(encoding="utf-8"))
    grid = manifest["grids"]["antilles"]
    shape = (grid["rows"], grid["cols"])
    scale = grid["bins_per_degree"]
    if (
        shape != (900, 1350)
        or scale != 30
        or grid["samples_per_bin"] != 64
        or (grid["north"], grid["west"]) != (30, -90)
        or manifest["url"] != relief.URL
        or manifest["doi"] != "10.25921/fd45-gt74"
    ):
        raise ValueError("Unexpected Antilles grid or source")
    tiles = {t["tile"]: t for t in manifest["tiles"]}
    with (relief.DATA / "antilles.npz").open("rb") as raw, ExitStack() as stack:
        if hashlib.file_digest(raw, "sha256").hexdigest() != grid["sha256"]:
            raise ValueError("ETOPO checksum mismatch")
        raw.seek(0)
        archive = stack.enter_context(ZipFile(raw))
        layers = [
            _stripes(stack.enter_context(archive.open(f"{layer}.npy")), shape) for layer in LAYERS
        ]
        for y, rows in enumerate(zip(*layers, strict=True)):
            if y % stride:
                continue
            lat = round(grid["north"] - (y + 0.5) / scale, 6)
            for x in range(0, shape[1], stride):
                if rows[0][x] == relief.MISSING:
                    continue
                lon = round(grid["west"] + (x + 0.5) / scale, 6)
                north = grid["north"] - y // (15 * scale) * 15
                west = grid["west"] + x // (15 * scale) * 15
                tile = relief.name(north, west)
                source = tiles.get(tile)
                if not source or source["file"] != f"ETOPO_2022_v1_15s_{tile}_surface.tif":
                    raise ValueError(f"Missing or invalid ETOPO attribution for {tile}")
                yield _cell(y, x, lat, lon, tuple(int(row[x]) for row in rows), source)


def buoy_rows(pairs: Path) -> Iterator[dict]:
    """Adapt NOAA-only training pairs from app.buoys.export into disjoint historical intervals."""
    catalog = json.loads((buoys.DATA / "index.json").read_text(encoding="utf-8"))
    inventory = {s["id"]: s["years"] for s in catalog["stations"] if s["provider"] == "NOAA NDBC"}
    previous = {}
    last_end = {}
    loaded = None
    with gzip.open(pairs, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            station = row["station"]
            start = datetime.fromisoformat(row["origin_utc"])
            end = datetime.fromisoformat(row["target_utc"])
            year = start.year
            if (
                row["split"] != "train"
                or year > catalog["train_through"]
                or year not in inventory.get(station, ())
                or row["horizon_h"] != "6"
                or year != end.year
                or start.tzinfo != UTC
                or end.tzinfo != UTC
                or start.minute
                or start.second
                or start.microsecond
                or end - start != timedelta(hours=6)
                or (station in previous and start <= previous[station])
            ):
                raise ValueError("Expected ordered NOAA NDBC training pairs at a six-hour lead")
            previous[station] = start
            if station in last_end and start <= last_end[station]:
                continue
            last_end[station] = end
            if loaded != (station, year):
                packed, meta = buoys.archived(buoys.DATA, station, year)
                waves = buoys.decode(packed, year)[:, 0]
                loaded = (station, year)
            offset = (start.timetuple().tm_yday - 1) * 24 + start.hour
            before, after = float(waves[offset]), float(waves[offset + 6])
            if (
                row["source_sha256"] != meta["source_sha256"]
                or before != float(row["wave_m"])
                or after != float(row["target_wave_m"])
            ):
                raise ValueError("Buoy observations disagree with archived station-year")
            a = start.strftime("%Y-%m-%dT%H:00Z")
            b = end.strftime("%Y-%m-%dT%H:00Z")
            key = f"ndbc-{station}-{a}"
            prompt = (
                f"NOAA NDBC station {station}. Archived hourly significant wave height "
                f"was {before:.2f} m at {a} and {after:.2f} m at {b}."
            )
            fields = dict(start_m=before, end_m=after)
            qa = None
            if _variant(key, 2):
                qa = (
                    "wave_change",
                    "Calculate the observed change, later minus earlier.",
                    f"The six-hour change was {after - before:+.2f} m.",
                )
            yield dict(
                **_exercise(
                    key,
                    f"hurdat2-season-{year}",
                    dict(station=station, start=a, end=b, **fields),
                    prompt,
                    fields,
                    qa,
                ),
                source=f"NOAA National Data Buoy Center, {station} standard meteorology, {year}",
                url=buoys.source_url(station, year),
                license="US-PD",
                sha256=meta["source_sha256"],
            )


def export(records: Iterable[dict], output: Path, *, limit: int | None = None) -> dict:
    """Publish a new, deterministic JSONL file only after the last requested row validates."""
    if limit is not None and limit < 1:
        raise ValueError("Limit must be positive")
    if not output.name.endswith((".jsonl", ".jsonl.gz")):
        raise ValueError("Use .jsonl or .jsonl.gz")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tasks, splits = Counter(), Counter()
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / output.name
        with stage.open("wb") as raw, ExitStack() as stack:
            stream = raw
            if output.suffix == ".gz":
                stream = stack.enter_context(
                    gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=3)
                )
            for record in islice(records, limit):
                text = json.dumps(
                    validate(record), ensure_ascii=False, allow_nan=False, separators=(",", ":")
                )
                line = (text + "\n").encode()
                if len(line) > MAX_LINE:
                    raise ValueError("Exercise exceeds the preparation limit")
                stream.write(line)
                tasks[record["task"]] += 1
                splits[split_name(record["group"])] += 1
        if not tasks:
            raise ValueError("No eligible exercises")
        digest = file_digest(stage)
        output.hardlink_to(stage)
    return {
        "output": str(output),
        "sha256": digest,
        "rows": tasks.total(),
        "tasks": tasks,
        "splits": splits,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("storms", "relief", "buoys"), required=True)
    parser.add_argument("--output", type=Path, required=True, help="New .jsonl or .jsonl.gz")
    parser.add_argument("--season", type=int, help="Storm season from the Atlantic ID")
    parser.add_argument("--stride", type=int, help="Sample every Nth row and column of ETOPO")
    parser.add_argument("--pairs", type=Path, help="NOAA-only training pairs from app.buoys.export")
    parser.add_argument("--limit", type=int, help="Write only the first N exercises")
    args = parser.parse_args(argv)
    if args.season is not None and args.source != "storms":
        parser.error("--season applies only to storms")
    if args.stride is not None and args.source != "relief":
        parser.error("--stride applies only to relief")
    if (args.pairs is not None) != (args.source == "buoys"):
        parser.error("--pairs is required for buoys and applies only to buoys")
    if args.source == "storms":
        records = storm_rows(args.season)
    elif args.source == "relief":
        records = relief_rows(1 if args.stride is None else args.stride)
    else:
        records = buoy_rows(args.pairs)
    try:
        result = export(records, args.output, limit=args.limit)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
