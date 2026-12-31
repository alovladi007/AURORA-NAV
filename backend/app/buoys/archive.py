"""Bounded station-year conversion from NOAA NDBC standard meteorological NetCDF."""

import calendar
import hashlib
import json
import re
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import numpy as np

DATA = Path(__file__).with_name("data")
CATALOG = "https://dods.ndbc.noaa.gov/thredds/catalog/data/stdmet"
FILES = "https://dods.ndbc.noaa.gov/thredds/fileServer/data/stdmet"
STATION = "https://www.ndbc.noaa.gov/station_page.php?station="
SOURCE = "NOAA National Data Buoy Center · historical standard meteorological observations"
LIMIT = 32 * 1024**2
# NDBC variable name, expected unit, physical screening bounds, integer scale.
# These broad screens exclude impossible/unusable values, not statistical outliers.
FIELDS = (
    ("wave_height", b"meters", 0, 40, 100),
    ("wind_spd", b"meters/second", 0, 95, 100),
    ("sea_surface_temperature", b"degree_Celsius", -3, 45, 100),
    ("dominant_wpd", b"seconds", 0.1, 60, 100),
    ("air_pressure", b"hPa", 800, 1100, 10),
)
SCALE = np.array([field[-1] for field in FIELDS])
MISSING = -32768
VERSION = 1


def check_key(station: str, year: int) -> None:
    if not re.fullmatch(r"[0-9]{5}", station) or not 1970 <= year <= 2100:
        raise ValueError("Expected a five-digit NDBC station and a year from 1970 to 2100")


def source_url(station: str, year: int) -> str:
    check_key(station, year)
    return f"{FILES}/{station}/{station}h{year}.nc"


def hours(year: int) -> int:
    return 24 * (365 + calendar.isleap(year))


def month_slice(year: int, month: int) -> slice:
    start = (datetime(year, month, 1) - datetime(year, 1, 1)).days * 24
    return slice(start, start + calendar.monthrange(year, month)[1] * 24)


def decode(packed: np.ndarray, year: int) -> np.ndarray:
    if packed.shape != (hours(year), len(FIELDS)) or packed.dtype != np.dtype("<i2"):
        raise ValueError("Unexpected hourly archive schema")
    return np.where(packed == MISSING, np.nan, packed / SCALE)


def hourly(timestamp: np.ndarray, year: int, variables: dict) -> tuple[np.ndarray, dict]:
    """Aggregate in UTC. Repeated timestamps receive a single vote per variable."""
    epoch = int(datetime(year, 1, 1, tzinfo=UTC).timestamp())
    timestamp = np.asarray(timestamp).flatten()
    # Several annual NDBC files include 23:50 UTC on the preceding December 31.
    # Quarantine a narrow edge overlap instead of folding it into either January or December.
    end = epoch + 3600 * hours(year)
    if (
        not np.issubdtype(timestamp.dtype, np.integer)
        or timestamp.size == 0
        or timestamp.min() < epoch - 3600
        or timestamp.max() >= end + 3600
    ):
        raise ValueError("Expected nonempty integer epoch seconds within the station year")
    inside = (timestamp >= epoch) & (timestamp < end)
    if not inside.any():
        raise ValueError("No observations inside the station year")
    unique, inverse = np.unique(timestamp.astype(np.int64), return_inverse=True)
    bins = (unique - epoch) // 3600
    packed = np.full((hours(year), len(FIELDS)), MISSING, dtype="<i2")
    qc = {}
    for index, (name, unit, lower, upper, scale) in enumerate(FIELDS):
        if name not in variables:
            qc[name] = {"absent": True}
            continue
        var = variables[name]
        raw = var[:].astype(np.float64).ravel()
        if getattr(var, "units", None) != unit or raw.shape != timestamp.shape:
            raise ValueError(f"Unexpected unit or dimension for {name}")
        missing = ~np.isfinite(raw)
        for attr in ("_FillValue", "missing_value"):
            if hasattr(var, attr):
                missing |= np.isin(raw, getattr(var, attr))
        good = inside & ~missing & (raw >= lower) & (raw <= upper)
        counts = np.bincount(inverse[good], minlength=len(unique))
        totals = np.bincount(inverse[good], raw[good], minlength=len(unique))
        present = counts > 0
        unique_values = totals[present] / counts[present]
        per_hour = np.bincount(bins[present], minlength=hours(year))
        sums = np.bincount(bins[present], unique_values, minlength=hours(year))
        valid = per_hour > 0
        packed[valid, index] = np.rint(scale * sums[valid] / per_hour[valid]).astype("<i2")
        qc[name] = {
            "valid": int(good.sum()),
            "missing": int(missing.sum()),
            "excluded": int((~missing & ~good).sum()),
            "hours": int(valid.sum()),
        }
    covered = np.flatnonzero(np.any(packed != MISSING, axis=1))
    if not covered.size:
        raise ValueError("No usable observations")

    def iso(i: int) -> str:
        return datetime.fromtimestamp(epoch + int(i) * 3600, UTC).strftime("%Y-%m-%dT%H:00:00Z")

    return packed, {
        "raw_rows": len(timestamp),
        "duplicate_rows": len(timestamp) - len(unique),
        "outside_year_rows": int((~inside).sum()),
        "hourly_rows": len(covered),
        "wave_hours": int((packed[:, 0] != MISSING).sum()),
        "first": iso(covered[0]),
        "last": iso(covered[-1]),
        "qc": qc,
    }


def convert(path: Path, station: str, year: int) -> tuple[np.ndarray, dict]:
    from scipy.io import netcdf_file

    check_key(station, year)
    if path.stat().st_size > LIMIT:
        raise ValueError("File exceeds the station-year limit")
    with path.open("rb") as fd:
        digest = hashlib.file_digest(fd, "sha256").hexdigest()
    with netcdf_file(path, mmap=False) as nc:
        variables = nc.variables
        if nc.station.decode().strip() != station:
            raise ValueError("NetCDF station does not match the requested station")
        if variables["time"].units != b"seconds since 1970-01-01 00:00:00 UTC":
            raise ValueError("Unsupported time convention")
        lat = round(float(variables["latitude"][:].item()), 4)
        lon = round(float(variables["longitude"][:].item()), 4)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Invalid station coordinates")
        packed, meta = hourly(variables["time"][:], year, variables)
        meta.update(
            id=station,
            year=year,
            name=nc.comment.decode(errors="replace").strip(),
            lat=lat,
            lon=lon,
            schema=VERSION,
            source_url=source_url(station, year),
            source_sha256=digest,
            source_bytes=path.stat().st_size,
            hourly_sha256=hashlib.sha256(packed.tobytes()).hexdigest(),
        )
    return packed, meta


def download(url: str, path: Path) -> None:
    """Stream a bounded public NDBC file to disk, retrying transient failures."""
    for attempt in range(3):
        try:
            with urlopen(url, timeout=60) as response, path.open("wb") as output:
                while chunk := response.read(65536):
                    if output.tell() + len(chunk) > LIMIT:
                        raise ValueError("File exceeds the station-year limit")
                    output.write(chunk)
            return
        except HTTPError as err:
            if attempt == 2 or err.code not in {408, 429, 500, 502, 503, 504}:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(2**attempt)


def read_shard(path: Path, station: str, year: int) -> tuple[np.ndarray, dict]:
    with np.load(path, allow_pickle=False) as archive:
        packed = archive["values"]
        meta = json.loads(str(archive["meta"].item()))
    if (
        meta["schema"] != VERSION
        or meta["id"] != station
        or meta["year"] != year
        or meta["hourly_sha256"] != hashlib.sha256(packed.tobytes()).hexdigest()
    ):
        raise ValueError(f"Invalid station-year cache: {path}")
    decode(packed, year)
    meta.setdefault("outside_year_rows", 0)
    return packed, meta


def acquire(
    cache: Path, station: str, year: int, *, offline: bool = False, refresh: bool = False
) -> tuple[np.ndarray, dict]:
    """Resume verified shards, or convert a local file or one remote station-year."""
    check_key(station, year)
    cache.mkdir(exist_ok=True, parents=True)
    shard = cache / f"{station}h{year}.npz"
    if shard.is_file() and not refresh:
        return read_shard(shard, station, year)
    with tempfile.TemporaryDirectory(dir=cache) as scratch:
        source = cache / f"{station}h{year}.nc"
        if not source.is_file():
            if offline:
                raise FileNotFoundError(source)
            source = Path(scratch) / source.name
            download(source_url(station, year), source)
        packed, meta = convert(source, station, year)
        out = Path(scratch) / shard.name
        np.savez_compressed(out, values=packed, meta=json.dumps(meta, sort_keys=True))
        out.replace(shard)
    return packed, meta


def archived(path: Path, station: str, year: int) -> tuple[np.ndarray, dict]:
    """Load a bundled station-year and match its source metadata before refitting."""
    check_key(station, year)
    meta = json.loads((path / f"{station}.json").read_text(encoding="utf-8"))["years"][str(year)]
    with np.load(path / f"{station}.npz", allow_pickle=False) as arrays:
        packed = arrays[str(year)]
    if (
        meta["id"] != station
        or meta["year"] != year
        or meta["schema"] != VERSION
        or meta["hourly_sha256"] != hashlib.sha256(packed.tobytes()).hexdigest()
    ):
        raise ValueError(f"Inconsistent packed archive for {station}, year {year}")
    return packed, meta


def listed_years(station: str, xml: bytes) -> list[int]:
    """Extract only station-specific annual NetCDF paths, ignoring rolling 9999 data."""
    from xml.etree import ElementTree

    check_key(station, 1970)
    publication = re.compile(rf"data/stdmet/{station}/{station}h([0-9]{{4}})\.nc")
    years = set()
    for element in ElementTree.fromstring(xml).iter():
        match = publication.fullmatch(element.get("urlPath", ""))
        if match and 1970 <= int(match[1]) <= 2100:
            years.add(int(match[1]))
    if not years:
        raise ValueError(f"No catalog years found for station {station}")
    return sorted(years)


def discover(station: str) -> list[int]:
    check_key(station, 1970)
    with tempfile.TemporaryDirectory() as scratch:
        catalog = Path(scratch) / "catalog.xml"
        download(f"{CATALOG}/{station}/catalog.xml", catalog)
        return listed_years(station, catalog.read_bytes())
