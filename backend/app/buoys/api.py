"""Read-only, offline NOAA buoy archive. No network calls or fitting on the request path."""

import csv
import io
import json
import math
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated
from zipfile import BadZipFile

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel

from .archive import DATA, VERSION, archived, decode, month_slice
from .forecast import HORIZONS, predict

router = APIRouter(prefix="/buoys", tags=["Historical buoys"])
StationID = Annotated[str, Path(pattern=r"^[0-9]{5}$")]
ARCHIVE_ERRORS = (OSError, KeyError, ValueError, BadZipFile, EOFError)


class Station(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    provider: str
    station_url: str
    first: str
    last: str
    years: list[int]
    wave_months: dict[str, list[int]]
    raw_rows: int
    hourly_rows: int
    wave_hours: int
    source_bytes: int


class Catalog(BaseModel):
    source: str
    source_url: str
    model: str
    train_through: int
    calibration_year: int
    test_year: int
    interval_pct: int
    horizons: list[int]
    station_years: int
    raw_rows: int
    hourly_rows: int
    wave_hours: int
    source_bytes: int
    stations: list[Station]


class Point(BaseModel):
    time: str
    wave_m: float | None
    wind_ms: float | None
    sst_c: float | None
    period_s: float | None
    pressure_hpa: float | None
    predicted_m: float | None
    persistence_m: float | None
    lower_m: float | None
    upper_m: float | None


class Summary(BaseModel):
    year: int
    hours: int
    wave_hours: int
    wind_hours: int
    sst_hours: int
    period_hours: int
    mean_wave_m: float | None
    max_wave_m: float | None
    mean_wind_ms: float | None
    max_wind_ms: float | None
    mean_sst_c: float | None
    mean_period_s: float | None
    mean_energy_j_m2: float | None


class Errors(BaseModel):
    n: int
    mae_m: float | None
    persistence_mae_m: float | None


class Score(Errors):
    rmse_m: float
    persistence_rmse_m: float
    skill_pct: float | None
    coverage_pct: float | None
    gain_interval_m: list[float] | None
    at_least_3m: Errors


class Comparison(BaseModel):
    years: list[int]
    reference_mean: float | None
    anomaly: float | None


class SeasonalContext(BaseModel):
    min_coverage_pct: int
    min_years: int
    wave_m: Comparison
    wind_ms: Comparison
    sst_c: Comparison
    period_s: Comparison


class Month(BaseModel):
    station: Station
    year: int
    month: int
    horizon: int
    source_url: str
    source_sha256: str
    source_lat: float
    source_lon: float
    summary: Summary
    history: list[Summary]
    seasonal_context: SeasonalContext
    series: list[Point]
    metrics: Score | None


def _unavailable() -> HTTPException:
    return HTTPException(503, "Buoy archive is unavailable or inconsistent")


def _revision() -> tuple[int, int]:
    """A new index invalidates the cached metadata and each station's monthly summaries."""
    try:
        info = (DATA / "index.json").stat()
        return info.st_ino, info.st_mtime_ns
    except OSError as exc:
        raise _unavailable() from exc


def catalog() -> dict:
    return _catalog(_revision())


@lru_cache(maxsize=1)
def _catalog(revision: tuple[int, int]) -> dict:
    try:
        data = json.loads((DATA / "index.json").read_text(encoding="utf-8"))
        if data["schema"] != VERSION or data["horizons"] != list(HORIZONS):
            raise _unavailable()
        Catalog.model_validate(data)
        return data
    except ARCHIVE_ERRORS as exc:
        raise _unavailable() from exc


def details(station_id: str) -> dict:
    return _details(station_id, _revision())


@lru_cache(maxsize=32)
def _details(station_id: str, revision: tuple[int, int]) -> dict:
    card = next((s for s in _catalog(revision)["stations"] if s["id"] == station_id), None)
    if card is None:
        raise HTTPException(404, "Unknown buoy station")
    try:
        record = json.loads((DATA / f"{station_id}.json").read_text(encoding="utf-8"))
        if (
            record["station"] != card
            or set(record["years"]) != {str(y) for y in card["years"]}
            or not record["models"]
            or set(record["models"]) != set(record["scores"])
        ):
            raise _unavailable()
        return record
    except ARCHIVE_ERRORS as exc:
        raise _unavailable() from exc


def observations(station_id: str, year: int) -> np.ndarray:
    try:
        packed, _ = archived(DATA, station_id, year)
        return decode(packed, year)
    except ARCHIVE_ERRORS as exc:
        raise _unavailable() from exc


def summarize(year: int, values: np.ndarray) -> dict:
    wave, wind, sst, period = [x[np.isfinite(x)] for x in values[:, :4].T]

    def mean(x: np.ndarray) -> float | None:
        return round(float(x.mean()), 3) if x.size else None

    return {
        "year": year,
        "hours": len(values),
        "wave_hours": len(wave),
        "wind_hours": len(wind),
        "sst_hours": len(sst),
        "period_hours": len(period),
        "mean_wave_m": mean(wave),
        "max_wave_m": float(wave.max()) if wave.size else None,
        "mean_wind_ms": mean(wind),
        "max_wind_ms": float(wind.max()) if wind.size else None,
        "mean_sst_c": mean(sst),
        "mean_period_s": mean(period),
        # Linear random-wave approximation per horizontal area, hourly Hs in metres.
        "mean_energy_j_m2": mean(1025 * 9.80665 * wave**2 / 16),
    }


def history(station_id: str, month: int) -> list[dict]:
    return _history(station_id, month, _revision())


@lru_cache(maxsize=192)
def _history(station_id: str, month: int, revision: tuple[int, int]) -> list[dict]:
    return [
        summarize(year, observations(station_id, year)[month_slice(year, month)])
        for year in _details(station_id, revision)["station"]["years"]
    ]


def seasonal_context(current: dict, same_month: list[dict]) -> dict:
    """Compare with equally weighted prior years, screening each sensor separately."""
    minimum = 5
    coverage = 75
    result = {"min_coverage_pct": coverage, "min_years": minimum}
    for field, hours in (
        ("wave_m", "wave_hours"),
        ("wind_ms", "wind_hours"),
        ("sst_c", "sst_hours"),
        ("period_s", "period_hours"),
    ):
        column = "mean_" + field
        reference = [
            item
            for item in same_month
            if item["year"] < current["year"] and item[hours] * 100 >= coverage * item["hours"]
        ]
        mean = None
        anomaly = None
        if len(reference) >= minimum:
            mean = sum(item[column] for item in reference) / len(reference)
            if current[hours] * 100 >= coverage * current["hours"]:
                anomaly = round(current[column] - mean, 3)
        result[field] = {
            "years": [item["year"] for item in reference],
            "reference_mean": None if mean is None else round(mean, 3),
            "anomaly": anomaly,
        }
    return result


def _number(value: float) -> float | None:
    return round(float(value), 6) if math.isfinite(value) else None


def selection(
    station_id: StationID,
    year: Annotated[int | None, Query(ge=1970, le=2100)] = None,
    month: Annotated[int, Query(ge=1, le=12)] = 8,
    horizon: Annotated[int, Query(description="Wave lead in hours: 3, 6, 12 or 24")] = 6,
) -> dict:
    if horizon not in HORIZONS:
        raise HTTPException(422, "Use a horizon of 3, 6, 12 or 24 hours")
    record = details(station_id)
    test_year = catalog()["test_year"]
    year = test_year if year is None else year
    if year not in record["station"]["years"]:
        raise HTTPException(404, "Year is not present for this buoy")
    values = observations(station_id, year)
    subset = month_slice(year, month)
    forecast = np.full((len(values[subset]), 4), np.nan)
    metrics = None
    if year == test_year and str(horizon) in record["models"]:
        forecast = predict(values, horizon, record["models"][str(horizon)])[subset]
        metrics = record["scores"][str(horizon)]
    start = datetime(year, month, 1, tzinfo=UTC)
    series = []
    columns = list(Point.model_fields)[1:]
    for i, row in enumerate(np.column_stack((values[subset], forecast))):
        series.append(
            {
                "time": (start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00:00Z"),
                **dict(zip(columns, map(_number, row), strict=True)),
            }
        )
    meta = record["years"][str(year)]
    return {
        "station": record["station"],
        "year": year,
        "month": month,
        "horizon": horizon,
        "source_url": meta["source_url"],
        "source_sha256": meta["source_sha256"],
        "source_lat": meta["lat"],
        "source_lon": meta["lon"],
        "summary": summarize(year, values[subset]),
        "series": series,
        "metrics": metrics,
    }


@router.get("", response_model=Catalog)
def inventory() -> dict:
    """Coverage counts and nominal coordinates from the last archived year."""
    return catalog()


@router.get("/benchmark")
def benchmark() -> dict:
    """Pooled test errors and station-level comparisons on identical observed targets."""
    inventory = catalog()
    return {
        "model": inventory["model"],
        "train_through": inventory["train_through"],
        "calibration_year": inventory["calibration_year"],
        "test_year": inventory["test_year"],
        "pooled": inventory["benchmark"],
        "by_station": {
            station["id"]: details(station["id"])["scores"] for station in inventory["stations"]
        },
    }


@router.get("/{station_id}/provenance")
def provenance(station_id: StationID) -> dict:
    """Coordinates, QC counts, data digests, model weights and paired holdout scores."""
    return {
        **details(station_id),
        "experiment": {
            key: catalog()[key]
            for key in (
                "model",
                "features",
                "ridge",
                "train_through",
                "calibration_year",
                "test_year",
                "horizons",
                "interval_pct",
            )
        },
    }


@router.get("/{station_id}", response_model=Month)
def station_month(data: Annotated[dict, Depends(selection)]) -> dict:
    """Hourly means by UTC bin start, with annual scores only for the test year."""
    same_month = history(data["station"]["id"], data["month"])
    return {
        **data,
        "history": same_month,
        "seasonal_context": seasonal_context(data["summary"], same_month),
    }


@router.get("/{station_id}/export.csv", response_class=Response)
def export(data: Annotated[dict, Depends(selection)]) -> Response:
    """Export a month. Empty cells mean unavailable; predictions align with target hours."""
    buffer = io.StringIO(newline="")
    station_id = data["station"]["id"]
    filename = f"ndbc-{station_id}-{data['year']}-{data['month']:02d}-{data['horizon']}h.csv"
    writer = csv.writer(buffer)
    writer.writerow(["station", "horizon_h", *Point.model_fields, "source_sha256"])
    for row in data["series"]:
        writer.writerow([station_id, data["horizon"], *row.values(), data["source_sha256"]])
    return Response(
        buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
