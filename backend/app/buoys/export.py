"""Export one chronological partition of model-ready wave pairs without web services."""

import argparse
import csv
import gzip
import io
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from .archive import DATA, archived, decode
from .forecast import FEATURES, HORIZONS, design

PARTITIONS = ("train", "calibration", "test")


def _pairs(values: np.ndarray, year: int, horizon: int):
    origin, matrix = design(values)
    valid = np.isfinite(matrix[:, : len(FEATURES["wave"])]).all(axis=1)
    eligible = valid[:-horizon] & np.isfinite(values[origin[:-horizon] + horizon, 0])
    start = datetime(year, 1, 1, tzinfo=UTC)
    step = timedelta(hours=horizon)
    for i in np.flatnonzero(eligible):
        t = int(origin[i])
        when = start + timedelta(hours=t)
        yield (
            when.isoformat(),
            (when + step).isoformat(),
            values[t, 0],
            values[t + horizon, 0],
            *(float(x) if np.isfinite(x) else None for x in matrix[i, 1:]),
        )


def export(
    bundle: Path, output: Path, horizon: int, partition: str, stations: list[str] | None
) -> int:
    """A training table contains no calibration or test targets, even at year boundaries."""
    if horizon not in HORIZONS or partition not in PARTITIONS:
        raise ValueError("Unsupported lead or time partition")
    if output.exists():
        raise FileExistsError(output)
    catalog = json.loads((bundle / "index.json").read_text(encoding="utf-8"))
    inventory = {card["id"]: card["years"] for card in catalog["stations"]}
    stations = list(inventory) if stations is None else stations
    if not stations or len(stations) != len(set(stations)) or set(stations) - set(inventory):
        raise ValueError("Specify unique station IDs present in the archive")
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "pairs.csv.gz"
        with (
            stage.open("wb") as fd,
            gzip.GzipFile(filename="", fileobj=fd, mode="wb", mtime=0, compresslevel=5) as stream,
            io.TextIOWrapper(stream, encoding="utf-8", newline="") as text,
        ):
            writer = csv.writer(text)
            writer.writerow(
                [
                    "station",
                    "split",
                    "horizon_h",
                    "origin_utc",
                    "target_utc",
                    "wave_m",
                    "target_wave_m",
                    *FEATURES["wave"][1:],
                    *FEATURES["weather"],
                    "source_sha256",
                ]
            )
            for station in stations:
                for year in inventory[station]:
                    split = (
                        "train"
                        if year <= catalog["train_through"]
                        else "calibration"
                        if year == catalog["calibration_year"]
                        else "test"
                        if year == catalog["test_year"]
                        else None
                    )
                    if split != partition:
                        continue
                    packed, meta = archived(bundle, station, year)
                    for pair in _pairs(decode(packed, year), year, horizon):
                        writer.writerow([station, split, horizon, *pair, meta["source_sha256"]])
                        count += 1
        stage.replace(output)
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, required=True, help="New .csv.gz file")
    parser.add_argument("--stations", nargs="+")
    parser.add_argument("--horizon", type=int, choices=HORIZONS, default=6)
    parser.add_argument("--partition", choices=PARTITIONS, default="train")
    args = parser.parse_args()
    count = export(args.bundle, args.output, args.horizon, args.partition, args.stations)
    print(f"Exported {count:,} {args.partition} pairs at a {args.horizon}-hour lead")


if __name__ == "__main__":
    main()
