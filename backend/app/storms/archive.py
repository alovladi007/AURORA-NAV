"""Rebuild the offline NHC HURDAT2 archive with a pinned release and digest."""

import argparse
import csv
import gzip
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from urllib.request import urlopen

import numpy as np

SOURCE = "https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt"
SHA256 = "75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4"
DATA = Path(__file__).parent / "data" / "atlantic.txt.gz"
KINDS = {"HU", "TD", "TS", "EX", "LO", "SS", "SD", "DB", "WV"}


class Fix(NamedTuple):
    time: str
    event: str
    status: str
    lat: float
    lon: float
    wind_kt: int | None
    pressure_hpa: int | None


@dataclass(frozen=True)
class Storm:
    id: str
    name: str
    track: tuple[Fix, ...]

    def summary(self):
        return dict(
            id=self.id,
            name=self.name,
            year=int(self.id[-4:]),
            first=self.track[0].time,
            last=self.track[-1].time,
            fixes=len(self.track),
            max_wind_kt=max((f.wind_kt for f in self.track if f.wind_kt is not None), default=None),
            min_pressure_hpa=min(
                (f.pressure_hpa for f in self.track if f.pressure_hpa is not None), default=None
            ),
            landfalls=sum(f.event == "L" for f in self.track),
        )


def coordinate(value, hemispheres, limit):
    if not value or value[-1] not in hemispheres or not 0 <= float(value[:-1]) <= limit:
        raise ValueError("Out-of-range coordinate")
    return float(value[:-1]) * (1 if value[-1] in "NE" else -1)


def parse(raw):
    rows = iter(csv.reader(raw.decode("ascii").splitlines(), skipinitialspace=True))
    storms = {}
    for header in rows:
        if len(header) != 4 or not re.fullmatch(r"AL[0-9]{6}", header[0]) or header[0] in storms:
            raise ValueError("Invalid or repeated storm ID")
        code, label, count, _ = header
        fixes = []
        for _ in range(int(count)):
            row = next(rows, None)
            if row is None or len(row) < 8 or row[3] not in KINDS:
                raise ValueError(f"Invalid or truncated best track {code}")
            when = (
                datetime.strptime(row[0] + row[1], "%Y%m%d%H%M").isoformat(timespec="minutes") + "Z"
            )
            if fixes and when <= fixes[-1].time:
                raise ValueError("Non-increasing observation times")
            wind, pressure = int(row[6]), int(row[7])
            fixes.append(
                Fix(
                    when,
                    row[2].strip(),
                    row[3],
                    coordinate(row[4], "NS", 90),
                    coordinate(row[5], "EW", 180),
                    None if wind == -99 else wind,
                    None if pressure == -999 else pressure,
                )
            )
        if not fixes:
            raise ValueError("Empty storm")
        storms[code] = Storm(code, label.strip().title(), tuple(fixes))
    if not storms:
        raise ValueError("Missing headers")
    return storms


def validated(raw):
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Unexpected HURDAT2 release, check the source and digest")
    return parse(raw)


@lru_cache(maxsize=1)
def archive():
    return validated(gzip.decompress(DATA.read_bytes()))


@lru_cache(maxsize=1)
def index():
    storms = list(archive().values())
    fixes = [p for storm in storms for p in storm.track]
    starts = np.cumsum([0] + [len(s.track) for s in storms[:-1]])
    return (
        [s.summary() for s in storms],
        starts,
        np.deg2rad([p.lat for p in fixes]),
        np.deg2rad([p.lon for p in fixes]),
    )


def distances(lat, lon, lat_radians, lon_radians):
    phi, lam = np.deg2rad([lat, lon])
    a = (
        np.sin((phi - lat_radians) / 2) ** 2
        + np.cos(phi) * np.cos(lat_radians) * np.sin((lam - lon_radians) / 2) ** 2
    )
    return 2 * 6371.0088 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def build(local=None):
    if local is None:
        with urlopen(SOURCE, timeout=60) as response:
            raw = response.read(9_000_000)
    else:
        raw = local.read_bytes()
    released = validated(raw)
    DATA.parent.mkdir(exist_ok=True)
    tmp = DATA.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(raw, mtime=0))
    tmp.replace(DATA)
    print(
        f"{len(released)} storms, {sum(len(s.track) for s in released.values())} best-track positions"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path)
    build(parser.parse_args().local)
