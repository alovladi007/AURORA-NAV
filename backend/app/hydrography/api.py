"""Public, read-only access to locally packaged WOA23 ocean climatologies."""

import csv
import io
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel

from .atlas import NoCoverage, Release, Unavailable, current_release
from .dataset import DEFAULT_PERIOD

router = APIRouter(prefix="/hydrography", tags=["Ocean climatology"])
Period = Literal["1991-2020", "1981-2010", "1971-2000"]
Month = Annotated[int, Query(ge=0, le=12, description="0 for annual, 1 to 12 for calendar months")]
Latitude = Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)]
Depth = Annotated[int, Query(ge=0, le=5500, description="An exact WOA23 standard depth, in m")]


class Values(BaseModel):
    temperature_c: float
    salinity: float
    sound_speed_m_s: float | None
    temperature_count: int | None
    salinity_count: int | None


class Level(Values):
    depth_m: int


class Point(Values):
    lat: float
    lon: float


class MonthValues(Values):
    month: int


class Summary(BaseModel):
    max_depth_m: int
    min_sound_speed_m_s: float | None
    min_sound_speed_depth_m: int | None
    thermocline_depth_m: float | None
    peak_cooling_c_per_m: float | None


class Profile(BaseModel):
    period: str
    month: int
    lat: float
    lon: float
    requested_lat: float
    requested_lon: float
    distance_km: float
    source_url: str
    sha256: str
    levels: list[Level]
    summary: Summary
    warnings: list[str]


class Layer(BaseModel):
    period: str
    month: int
    depth_m: int
    points: list[Point]


class Cycle(BaseModel):
    period: str
    lat: float
    lon: float
    distance_km: float
    depth_m: int
    months: list[MonthValues]
    missing_months: list[int]


def release_dependency():
    """Translate known dataset errors without exposing infrastructure details."""
    try:
        yield current_release()
    except NoCoverage as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Unavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


Data = Annotated[Release, Depends(release_dependency)]


@router.get("/catalog")
def catalog(release: Data) -> dict:
    """List coverage, periods, units and suggested grid centers."""
    return release.catalog()


@router.get("/provenance")
def provenance(release: Data) -> dict:
    """List source URLs, SHA-256 hashes, byte sizes and ingestion quality controls."""
    return release.manifest


@router.get("/depths")
def depths(release: Data, month: Month = 0, period: Period = DEFAULT_PERIOD) -> dict:
    """Return the complete standard axis, including levels not present at shallow cells."""
    return {
        "period": period,
        "month": month,
        "depths_m": release.load(period, month).depth.tolist(),
    }


@router.get("/profile", response_model=Profile)
def profile(
    release: Data, lat: Latitude, lon: Longitude, month: Month = 0, period: Period = DEFAULT_PERIOD
) -> dict:
    """Find the nearest wet grid center and report its actual paired standard levels."""
    return release.load(period, month).profile(lat, lon)


@router.get("/profile.csv", responses={200: {"content": {"text/csv": {}}}}, response_class=Response)
def profile_csv(
    release: Data, lat: Latitude, lon: Longitude, month: Month = 0, period: Period = DEFAULT_PERIOD
) -> Response:
    """Export the same column with model metadata and blank cells for missing values."""
    column = profile(release, lat, lon, month, period)
    fields = (
        "period",
        "month",
        "requested_lat",
        "requested_lon",
        "lat",
        "lon",
        "distance_km",
        "source_url",
        "sha256",
    )
    metadata = {key: column[key] for key in fields}
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=[*fields, *Level.model_fields, "sound_speed_model"])
    writer.writeheader()
    for level in column["levels"]:
        writer.writerow({**metadata, **level, "sound_speed_model": "Mackenzie 1981"})
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="woa23-{period}-{month:02d}.csv"'},
    )


@router.get("/grid", response_model=Layer)
def grid(
    release: Data,
    depth_m: Depth = 0,
    month: Month = 0,
    period: Period = DEFAULT_PERIOD,
    south: Latitude = -90,
    north: Latitude = 90,
    west: Longitude = -180,
    east: Longitude = 180,
) -> dict:
    """Map paired cells at an exact depth within a box. Narrow large queries to ≤5000 points."""
    if south >= north or west >= east:
        raise HTTPException(status_code=422, detail="Bounds must be ordered, without wrapping.")
    data = release.load(period, month)
    col = data.column(depth_m)
    rows = np.flatnonzero(
        data.paired[:, col]
        & (data.lat >= south)
        & (data.lat <= north)
        & (data.lon >= west)
        & (data.lon <= east)
    )
    if len(rows) > 5000:
        raise HTTPException(status_code=422, detail="Please narrow the map bounds to ≤5000 cells.")
    points = [
        {"lat": float(data.lat[row]), "lon": float(data.lon[row]), **data.values(row, col)}
        for row in rows
    ]
    return {"period": period, "month": month, "depth_m": depth_m, "points": points}


@router.get("/cycle", response_model=Cycle)
def cycle(release: Data, lat: Latitude, lon: Longitude, depth_m: Depth = 0) -> dict:
    """Sample the monthly cycle at one fixed annual grid center, never a moving neighbor."""
    annual = release.load()
    row, distance = annual.nearest(lat, lon)
    center_lat, center_lon = float(annual.lat[row]), float(annual.lon[row])
    values = []
    missing = []
    for month in range(1, 13):
        if (DEFAULT_PERIOD, month) not in release.shards:
            missing.append(month)
            continue
        data = release.load(DEFAULT_PERIOD, month)
        col = data.column(depth_m)
        found = np.flatnonzero((data.lat == center_lat) & (data.lon == center_lon))
        if not len(found) or not data.paired[found[0], col]:
            missing.append(month)
            continue
        values.append({"month": month, **data.values(int(found[0]), col)})
    if not values:
        raise NoCoverage("No monthly values at this wet cell and exact depth.")
    return {
        "period": DEFAULT_PERIOD,
        "lat": center_lat,
        "lon": center_lon,
        "distance_km": distance,
        "depth_m": depth_m,
        "months": values,
        "missing_months": missing,
    }


@router.get("/compare")
def compare(
    release: Data,
    lat: Latitude,
    lon: Longitude,
    month: Month = 0,
    period: Period = DEFAULT_PERIOD,
    reference_period: Period = "1971-2000",
    reference_month: Month = 0,
) -> dict:
    """Signed differences, selected minus reference, at shared levels of the same wet cell."""
    target = release.load(period, month).profile(lat, lon)
    baseline = release.load(reference_period, reference_month).profile(target["lat"], target["lon"])
    if baseline["distance_km"] != 0:
        raise NoCoverage("The reference field does not contain this exact wet cell.")
    reference = {level["depth_m"]: level for level in baseline["levels"]}
    differences = []
    for selected in target["levels"]:
        other = reference.get(selected["depth_m"])
        if other is None:
            continue
        level = {"depth_m": selected["depth_m"]}
        for key in ("temperature_c", "salinity", "sound_speed_m_s"):
            left, right = selected[key], other[key]
            level[f"delta_{key}"] = (
                round(left - right, 3) if left is not None and right is not None else None
            )
        differences.append(level)
    if not differences:
        raise NoCoverage("No shared levels for these fields.")
    return {
        "lat": target["lat"],
        "lon": target["lon"],
        "distance_km": target["distance_km"],
        "period": period,
        "month": month,
        "reference_period": reference_period,
        "reference_month": reference_month,
        "definition": "Selected minus reference. Overlapping climate normals cannot establish a trend.",
        "levels": differences,
    }
