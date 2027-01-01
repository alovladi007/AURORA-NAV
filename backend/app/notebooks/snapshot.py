"""Compact, versioned evidence from verified local data. No retrieval over the network."""

import calendar
import hashlib
import json
from math import floor
from typing import Annotated, Literal, Self
from zipfile import BadZipFile

import numpy as np
from fastapi import HTTPException
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)

from app.buoys import api as buoys
from app.buoys.archive import DATA, archived, decode, month_slice, source_url
from app.hydrography import atlas
from app.hydrography.dataset import DEFAULT_PERIOD, VARIABLES
from app.hydrography.dataset import SOURCE as WOA_SOURCE
from app.reanalysis import FIRST, LAST
from app.reanalysis import SOURCE as NCEP_SOURCE
from app.reanalysis import api as reanalysis
from app.relief import api as relief
from app.relief.build import URL as ETOPO_SOURCE
from app.relief.build import name as tile_name
from app.storms import archive as hurricanes

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    station_id: str | None = Field(default=None, pattern=r"^[0-9]{5}$")
    year: int | None = Field(default=None, ge=1970, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)
    storm_id: str | None = Field(default=None, pattern=r"^AL[0-9]{6}$")
    air_year: int | None = Field(default=None, ge=FIRST, le=LAST)
    air_month: int | None = Field(default=None, ge=1, le=12)

    @field_validator("storm_id", mode="before")
    @classmethod
    def uppercase_storm(cls, value):
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def complete_selectors(self) -> Self:
        supplied = [self.station_id is not None, self.year is not None, self.month is not None]
        if any(supplied) and not all(supplied):
            raise ValueError("Supply station_id, year and month together")
        if (self.air_year is None) != (self.air_month is None):
            raise ValueError("Supply air_year and air_month together")
        return self

    @model_serializer(mode="wrap")
    def serialize_selection(self, handler):
        # V1 includes explicit nulls for buoy and storm fields. Keep those bytes intact.
        values = handler(self)
        if self.air_year is None:
            values.pop("air_year", None)
            values.pop("air_month", None)
        return values


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    source_url: str
    sha256: Digest
    digest_scope: str
    lat: float
    lon: float


class Elevation(Evidence):
    source_files: dict[str, Digest]
    grid: Literal["antilles", "global"]
    mean_m: int
    low_m: int
    high_m: int
    sd_m: int
    negative_pct: float
    samples: int


class Normal(Evidence):
    source_files: dict[str, Digest]
    period: str
    month: int
    distance_km: float
    depth_m: int
    temperature_c: float
    salinity: float
    temperature_count: int | None
    salinity_count: int | None
    sound_speed_m_s: float | None


class Buoy(Evidence, buoys.Summary):
    station_id: str
    name: str
    month: int
    distance_km: float
    hourly_sha256: Digest


class Storm(Evidence):
    storm_id: str
    name: str
    first: str
    last: str
    fixes: int
    max_wind_kt: int | None
    min_pressure_hpa: int | None
    distance_km: float
    time: str
    status: str
    wind_kt: int | None
    pressure_hpa: int | None


class Atmosphere(Evidence):
    source_files: dict[str, Digest] = Field(min_length=2, max_length=2)
    year: int
    month: int
    distance_km: float
    slp_hpa: float
    air_sigma995_c: float
    samples: int


class Snapshot(BaseModel):
    version: Literal[1, 2] = 1
    selection: Selection
    etopo: Elevation | None
    woa23: Normal | None
    ndbc: Buoy | None
    hurdat2: Storm | None
    ncep: Atmosphere | None = None
    warnings: list[str]

    @model_validator(mode="after")
    def check_version(self) -> Self:
        point = self.selection
        if (self.version == 2) != (point.air_year is not None):
            raise ValueError("Snapshot version and atmospheric selection disagree")
        if self.ncep and (self.ncep.year, self.ncep.month) != (point.air_year, point.air_month):
            raise ValueError("Atmospheric evidence and selected date disagree")
        return self

    @model_serializer(mode="wrap")
    def serialize_snapshot(self, handler):
        values = handler(self)
        if self.version == 1:
            values.pop("ncep", None)
        return values


def digest(snapshot: dict) -> str:
    """Hash the selection and its evidence independently of user text or creation time."""
    encoded = json.dumps(
        snapshot, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _elevation(point: Selection) -> Elevation | None:
    for grid in ("antilles", "global"):
        meta = relief.manifest()["grids"].get(grid)
        if not meta or not (
            meta["south"] <= point.lat <= meta["north"]
            and meta["west"] <= point.lon <= meta["east"]
        ):
            continue
        values = relief.sample(*relief.load(grid), point.lat, point.lon)
        if values is not None:
            # Select the source tile using the bin center, including at a boundary.
            north = 15 * (floor(values["lat"] / 15) + 1)
            west = 15 * floor(values["lon"] / 15)
            tile = tile_name(north, west)
            files = {item["tile"]: item for item in relief.manifest()["tiles"]}
            filename = f"ETOPO_2022_v1_15s_{tile}_surface.tif"
            if files[tile]["file"] != filename:
                raise ValueError("Inconsistent ETOPO source tile")
            return Elevation(
                source_files={filename: files[tile]["sha256"]},
                grid=grid,
                source_url=ETOPO_SOURCE,
                sha256=meta["sha256"],
                digest_scope="ETOPO 2022 aggregated grid NPZ",
                **values,
            )
    return None


def _normal(point: Selection) -> Normal | None:
    release = atlas.current_release()
    if not release.bounds.contains(point.lat, point.lon):
        return None
    try:
        grid = release.load(DEFAULT_PERIOD, point.month or 0)
        row, km = grid.nearest(point.lat, point.lon)
    except atlas.NoCoverage:
        return None
    # Retain the shallowest supported pair. A gapped column need not start at zero.
    col = int(np.flatnonzero(grid.paired[row])[0])
    shards = {(s["period"], s["month"]): s for s in release.manifest["shards"]}
    sources = shards[(grid.source.period, grid.source.month)]["sources"]
    return Normal(
        source_files={
            sources[key]["url"].rsplit("/", 1)[-1]: sources[key]["sha256"] for key in VARIABLES
        },
        source_url=WOA_SOURCE,
        sha256=grid.source.digest,
        digest_scope="WOA23 climate normal field NPZ",
        period=grid.source.period,
        month=grid.source.month,
        lat=float(grid.lat[row]),
        lon=float(grid.lon[row]),
        distance_km=km,
        depth_m=int(grid.depth[col]),
        **grid.values(row, col),
    )


def _buoy(point: Selection) -> Buoy | None:
    station_id, year, month = point.station_id, point.year, point.month
    if station_id is None or year is None or month is None:
        return None
    record = buoys.details(station_id)
    if str(year) not in record["years"]:
        raise HTTPException(404, "Year is not present for this buoy")
    packed, meta = archived(DATA, station_id, year)
    if meta != record["years"][str(year)]:
        raise ValueError("NDBC release changed during capture")
    values = decode(packed, year)[month_slice(year, month)]
    km = hurricanes.distances(
        point.lat, point.lon, np.radians(meta["lat"]), np.radians(meta["lon"])
    )
    return Buoy(
        station_id=station_id,
        name=meta["name"],
        month=month,
        lat=meta["lat"],
        lon=meta["lon"],
        distance_km=round(float(km), 2),
        source_url=source_url(station_id, year),
        sha256=meta["source_sha256"],
        digest_scope="NDBC station-year netCDF source",
        hourly_sha256=meta["hourly_sha256"],
        **buoys.summarize(year, values),
    )


def _storm(point: Selection) -> Storm | None:
    if point.storm_id is None:
        return None
    storm = hurricanes.archive().get(point.storm_id)
    if storm is None:
        raise HTTPException(404, "Unknown Atlantic storm")
    distances = hurricanes.distances(
        point.lat,
        point.lon,
        np.radians([fix.lat for fix in storm.track]),
        np.radians([fix.lon for fix in storm.track]),
    )
    index = int(np.argmin(distances))
    nearest = storm.track[index]
    summary = storm.summary()
    return Storm(
        storm_id=storm.id,
        name=storm.name,
        first=summary["first"],
        last=summary["last"],
        fixes=summary["fixes"],
        max_wind_kt=summary["max_wind_kt"],
        min_pressure_hpa=summary["min_pressure_hpa"],
        distance_km=round(float(distances[index]), 2),
        time=nearest.time,
        status=nearest.status,
        lat=nearest.lat,
        lon=nearest.lon,
        wind_kt=nearest.wind_kt,
        pressure_hpa=nearest.pressure_hpa,
        source_url=hurricanes.SOURCE,
        sha256=hurricanes.SHA256,
        digest_scope="Atlantic HURDAT2 uncompressed release",
    )


def _atmosphere(point: Selection) -> tuple[Atmosphere | None, str | None]:
    year, month = point.air_year, point.air_month
    if year is None or month is None:
        return None, None
    if not (0 <= point.lat <= 30 and -90 <= point.lon <= -45):
        return None, "The point is outside the regional NCEP grid (0–30° N, 90–45° W)."
    try:
        i = reanalysis.year_index(year)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        return None, f"No complete NCEP pressure and air temperature pair is available for {year}."

    row, col = reanalysis.location(point.lat, point.lon)
    lat, lon = 30 - 2.5 * row, -90 + 2.5 * col
    files = {}
    means = {}
    for field in ("slp", "air"):
        source = reanalysis.source(field, year)
        files[source["source_url"].rsplit("/", 1)[1]] = source["source_sha256"]
        raw = reanalysis.load(field)["monthly"][i, month - 1, 0, row, col]
        means[field] = round(float(reanalysis.decode(raw, field)), 2)
    evidence = Atmosphere(
        year=year,
        month=month,
        lat=lat,
        lon=lon,
        distance_km=reanalysis.gap(point.lat, point.lon, lat, lon),
        slp_hpa=means["slp"],
        air_sigma995_c=means["air"],
        samples=calendar.monthrange(year, month)[1] * 4,
        source_url=NCEP_SOURCE,
        source_files=files,
        sha256=digest(files),
        digest_scope="NCEP/NCAR Reanalysis 1 annual source_files map (canonical JSON)",
    )
    return evidence, "NCEP monthly means are model estimates on a coarse 2.5° grid."


def capture(point: Selection) -> Snapshot:
    """Validate optional identifiers, then read the requested geographical layers."""
    try:
        buoy = _buoy(point)
        storm = _storm(point)
        elevation = _elevation(point)
        normal = _normal(point)
        air, air_notice = _atmosphere(point)
    except (
        atlas.Unavailable,
        OSError,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        BadZipFile,
        EOFError,
    ) as exc:
        raise HTTPException(503, "A local evidence source failed validation") from exc
    warnings = []
    if elevation is None:
        warnings.append("No ETOPO bin is available here in the local archive.")
    if normal is None:
        warnings.append("No WOA23 wet cell is available here in the selected field.")
    elif normal.distance_km:
        warnings.append("The nearest WOA23 wet cell can lie across land.")
    if buoy and buoy.distance_km:
        warnings.append(
            "The buoy observations apply at the station, which differs from the selected point."
        )
    if buoy and storm:
        calendar_month = f"{buoy.year:04}-{buoy.month:02}"
        if not storm.first[:7] <= calendar_month <= storm.last[:7]:
            warnings.append("The selected buoy month falls outside the recorded storm dates.")
    if buoy and not any((buoy.wave_hours, buoy.wind_hours, buoy.sst_hours, buoy.period_hours)):
        warnings.append("This station month has no usable wave, wind, temperature or period data.")
    if storm:
        warnings.append(
            "Storm distance is measured to a recorded fix. No track interpolation was used."
        )
    if air_notice:
        warnings.append(air_notice)
    if air and buoy and (air.year, air.month) != (buoy.year, buoy.month):
        warnings.append("The NCEP and buoy months differ.")
    if air and storm and not storm.first[:7] <= f"{air.year:04}-{air.month:02}" <= storm.last[:7]:
        warnings.append("The NCEP month falls outside the recorded storm dates.")
    return Snapshot(
        version=2 if point.air_year is not None else 1,
        selection=point,
        etopo=elevation,
        woa23=normal,
        ndbc=buoy,
        hurdat2=storm,
        ncep=air,
        warnings=warnings,
    )
