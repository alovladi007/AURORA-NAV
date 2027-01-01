"""Read-only, local-only hydrographic profiles. No network or database on the query path."""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from math import radians
from pathlib import Path
from threading import Lock
from zipfile import BadZipFile

import numpy as np

from .dataset import (
    DEFAULT_DATA,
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
from .physics import estimated_speed

MAX_DISTANCE_KM = 120
SITES = [
    ("Western Haiti", 18.5, -74.5),
    ("Gulf of Gonâve", 19.5, -73.5),
    ("North of Haiti", 20.5, -72.5),
    ("South of Jamaica", 16.5, -77.5),
    ("Mona Passage", 18.5, -67.5),
    ("West of Martinique", 14.5, -61.5),
    ("East of Barbados", 13.5, -58.5),
    ("Yucatán Channel", 22.5, -85.5),
    ("Gulf of Mexico", 25.5, -87.5),
    ("Sargasso Sea", 30.5, -64.5),
]
_CACHE_LOCK = Lock()


class Unavailable(Exception):
    """An expected release file is missing or has failed integrity validation."""


class NoCoverage(Exception):
    """The selected location, depth or climatological time is unavailable."""


@dataclass(frozen=True)
class Shard:
    period: str
    month: int
    path: Path
    digest: str
    profiles: int
    paired_levels: int


@dataclass(frozen=True)
class Release:
    bounds: Bounds
    shards: dict[tuple[str, int], Shard]
    manifest: dict

    def load(self, period: str = DEFAULT_PERIOD, month: int = 0) -> "Grid":
        key = (period, month)
        if key not in self.shards:
            raise NoCoverage("This climate normal and month are unavailable in the local release.")
        # Keep concurrent first-use requests from decompressing the same file repeatedly.
        with _CACHE_LOCK:
            return _load_grid(self.shards[key], self.bounds)

    def catalog(self) -> dict:
        periods = {
            period: [month for month in range(13) if (period, month) in self.shards]
            for period in NORMALS
            if (period, 0) in self.shards
        }
        return {
            "title": TITLE,
            "source_url": SOURCE,
            "period": DEFAULT_PERIOD,
            "periods": periods,
            "months": periods[DEFAULT_PERIOD],
            "profiles": sum(s.profiles for s in self.shards.values()),
            "paired_levels": sum(s.paired_levels for s in self.shards.values()),
            "grid_degrees": 1,
            "bounds": self.bounds.as_dict(),
            "max_distance_km": MAX_DISTANCE_KM,
            "sites": [
                {"name": name, "lat": lat, "lon": lon}
                for name, lat, lon in SITES
                if self.bounds.contains(lat, lon)
            ],
            "units": {
                "depth_m": "m positive down",
                "temperature_c": "°C",
                "salinity": "practical salinity, dimensionless",
                "sound_speed_m_s": "m/s, estimated with Mackenzie (1981)",
            },
            "description": (
                "Objectively analyzed climate normals. Each profile is one grid cell in one "
                "time field. The normals overlap and the counts are local observation support."
            ),
        }


def read_release(directory: Path) -> Release:
    """Treat the manifest as the authoritative index. Never construct paths from API input."""
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest["schema"] != 1 or manifest["grid_degrees"] != 1:
            raise ValueError("Unsupported WOA23 schema")
        bounds = Bounds(**manifest["bounds"])
        shards = {}
        for item in manifest["shards"]:
            period = item["period"]
            month = item["month"]
            checksum = item["sha256"]
            if period not in NORMALS or month not in range(13) or (period, month) in shards:
                raise ValueError("Invalid or duplicate period in release")
            filename = f"{period}-{month:02d}-{checksum[:16]}.npz"
            if len(checksum) != 64 or not all(c in "0123456789abcdef" for c in checksum):
                raise ValueError("Invalid SHA-256")
            if item["file"] != filename or not (directory / filename).is_file():
                raise ValueError(f"Missing expected file {filename}")
            for name in VARIABLES:
                if item["sources"][name]["url"] != url_for(period, month, name):
                    raise ValueError("Unexpected source provenance")
            if not 0 < item["profiles"] <= bounds.size:
                raise ValueError("Invalid cell count")
            shards[(period, month)] = Shard(
                period,
                month,
                directory / filename,
                checksum,
                item["profiles"],
                item["paired_levels"],
            )
        if (DEFAULT_PERIOD, 0) not in shards:
            raise ValueError("Missing annual climate normal")
        return Release(bounds, shards, manifest)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise Unavailable(
            "WOA23 release is incomplete. Run the hydrography verify command."
        ) from exc


@lru_cache(maxsize=2)
def _release(directory: Path, mtime: int, inode: int) -> Release:
    return read_release(directory)


def current_release() -> Release:
    directory = Path(os.environ.get("AURORA_HYDROGRAPHY_DIR", DEFAULT_DATA))
    try:
        stat = (directory / "manifest.json").stat()
    except OSError as exc:
        raise Unavailable("No WOA23 release found. Run the hydrography build command.") from exc
    return _release(directory, stat.st_mtime_ns, stat.st_ino)


@dataclass(frozen=True)
class Grid:
    source: Shard
    bounds: Bounds
    lat: np.ndarray
    lon: np.ndarray
    depth: np.ndarray
    fields: dict[str, np.ndarray]
    paired: np.ndarray

    def nearest(self, lat: float, lon: float) -> tuple[int, float]:
        """Haversine distance to the nearest wet cell, never silently crossing the release edge."""
        if not self.bounds.contains(lat, lon):
            raise NoCoverage("Location outside this climate release. Check the catalog bounds.")
        h = (
            np.sin(np.radians(self.lat - lat) / 2) ** 2
            + np.cos(np.radians(self.lat))
            * np.cos(radians(lat))
            * np.sin(np.radians(self.lon - lon) / 2) ** 2
        )
        row = int(np.argmin(h))
        distance = 2 * 6371.0088 * np.arcsin(np.sqrt(np.clip(h[row], 0, 1)))
        if distance > MAX_DISTANCE_KM:
            raise NoCoverage(f"No wet grid center within {MAX_DISTANCE_KM} km.")
        return row, round(float(distance), 3)

    def column(self, depth_m: int) -> int:
        matches = np.flatnonzero(self.depth == depth_m)
        if not len(matches):
            raise NoCoverage("Select a standard depth in this time field. See /depths.")
        return int(matches[0])

    def values(self, row: int, col: int) -> dict:
        """Read one paired value in physical units. Missing support is never converted to zero."""
        temperature = (int(self.fields["temperature"][row, col]) - TEMP_OFFSET) / 1000
        salinity = int(self.fields["salinity"][row, col]) / 1000
        result = {
            "temperature_c": temperature,
            "salinity": salinity,
            "sound_speed_m_s": estimated_speed(temperature, salinity, int(self.depth[col])),
        }
        for name in ("temperature_count", "salinity_count"):
            count = int(self.fields[name][row, col])
            result[name] = count if count != MISSING_COUNT else None
        return result

    def profile(self, lat: float, lon: float) -> dict:
        row, distance = self.nearest(lat, lon)
        indices = np.flatnonzero(self.paired[row])
        levels = [{"depth_m": int(self.depth[i]), **self.values(row, i)} for i in indices]
        warnings = []
        if distance > 0:
            warnings.append(
                "Nearest wet cell, without a coastline constraint. Grid centers can be across land."
            )
        if any(x["temperature_count"] is None or x["salinity_count"] is None for x in levels):
            warnings.append(
                "Some levels have no reported local observation count for temperature or salinity."
            )
        if any(x["sound_speed_m_s"] is None for x in levels):
            warnings.append("Sound speed is omitted outside the Mackenzie equation's valid range.")
        if any(np.diff(indices) > 1):
            warnings.append("The column contains gaps. Missing standard levels were omitted.")
        return {
            "period": self.source.period,
            "month": self.source.month,
            "lat": float(self.lat[row]),
            "lon": float(self.lon[row]),
            "requested_lat": lat,
            "requested_lon": lon,
            "distance_km": distance,
            "source_url": SOURCE,
            "sha256": self.source.digest,
            "levels": levels,
            "summary": summarize(levels, indices),
            "warnings": warnings,
        }


def summarize(levels: list[dict], indices: np.ndarray) -> dict:
    """Find the speed minimum and strongest resolved cooling interval within 10–500 m."""
    minimum = min(
        (x for x in levels if x["sound_speed_m_s"] is not None),
        key=lambda x: x["sound_speed_m_s"],
        default=None,
    )
    strength = 0
    midpoint = None
    for i, (upper, lower) in enumerate(zip(levels, levels[1:])):
        top = upper["depth_m"]
        bottom = lower["depth_m"]
        if indices[i + 1] != indices[i] + 1 or top < 10 or bottom > 500:
            continue
        cooling = (upper["temperature_c"] - lower["temperature_c"]) / (bottom - top)
        if cooling > strength:
            strength = cooling
            midpoint = (top + bottom) / 2
    return {
        "max_depth_m": levels[-1]["depth_m"],
        "min_sound_speed_m_s": minimum["sound_speed_m_s"] if minimum else None,
        "min_sound_speed_depth_m": minimum["depth_m"] if minimum else None,
        "thermocline_depth_m": midpoint,
        "peak_cooling_c_per_m": round(strength, 6) if midpoint is not None else None,
    }


@lru_cache(maxsize=3)
def _load_grid(shard: Shard, bounds: Bounds) -> Grid:
    """Cache only a few verified fields, never a whole multi-decade stack."""
    try:
        if sha256(shard.path) != shard.digest:
            raise ValueError("Mismatched SHA-256")
        with np.load(shard.path, allow_pickle=False) as data:
            lat = data["lat"].astype(float) + 0.5
            lon = data["lon"].astype(float) + 0.5
            depth = data["depth"]
            fields = {name: data[name] for name in VARIABLES}
        expected_depths = 57 if shard.month else 102
        if (
            lat.shape != (shard.profiles,)
            or lon.shape != lat.shape
            or depth.shape != (expected_depths,)
            or depth[0] != 0
            or np.any(np.diff(depth) <= 0)
            or depth[-1] != (1500 if shard.month else 5500)
            or len(np.unique(lat * 360 + lon)) != len(lat)
            or not (bounds.south < lat.min() <= lat.max() < bounds.north)
            or not (bounds.west < lon.min() <= lon.max() < bounds.east)
        ):
            raise ValueError("Inconsistent coordinate axes")
        for name, field in fields.items():
            dtype = "<u4" if name.endswith("_count") else "<u2"
            if field.shape != (shard.profiles, expected_depths) or field.dtype != dtype:
                raise ValueError(f"Invalid field {name}")
            field.flags.writeable = False
        paired = (fields["temperature"] != MISSING_VALUE) & (fields["salinity"] != MISSING_VALUE)
        if int(paired.sum()) != shard.paired_levels or not np.all(paired.any(axis=1)):
            raise ValueError("Inconsistent number of paired levels")
        for arr in (paired, lat, lon, depth):
            arr.flags.writeable = False
        return Grid(shard, bounds, lat, lon, depth, fields, paired)
    except (OSError, KeyError, ValueError, IndexError, BadZipFile, EOFError) as exc:
        raise Unavailable("The WOA23 field failed integrity checks. Verify this release.") from exc
