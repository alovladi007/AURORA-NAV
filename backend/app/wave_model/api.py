"""Offline six-hour historical wave comparisons on a fixed test year."""

import csv
import io
import json
import math
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated
from zipfile import BadZipFile

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.buoys.api import StationID, details, observations
from app.buoys.archive import hours, month_slice
from app.buoys.forecast import predict

from .compare import paired, shared_mask, summarize
from .core import LEAD
from .release import DATA, FILES, archive_files, sha

router = APIRouter(prefix="/wave-model", tags=["Historical wave model"])
COLUMNS = ("observed_m", "persistence_m", "ridge_m", "median_m", "p05_m", "p95_m")
WARNINGS = (
    "Retrospective estimates for research only. No operational forecasts.",
    "The 5th to 95th percentile bands are uncalibrated. Changes outside ±2 m are censored.",
    "Only hours with an observation and all three estimates enter the comparison.",
)


@lru_cache(maxsize=1)
def _load(revision):
    manifest = json.loads((DATA / "manifest.json").read_text())
    if (
        manifest["schema"] != 1
        or manifest["artifacts"] != {name: sha(DATA / name) for name in FILES}
        or manifest["archive"] != {p.name: sha(p) for p in archive_files()}
    ):
        raise ValueError("Archive or experiment artifacts changed")
    report = json.loads((DATA / "report.json").read_text())
    if report["lead_hours"] != LEAD:
        raise ValueError("Unexpected forecast lead")
    with np.load(DATA / "predictions.npz", allow_pickle=False) as saved:
        records = dict(saved)
    expected = (hours(report["test_year"]), 4)
    if not set(report["stations"]).issubset(records) or any(
        r.shape != expected or r.dtype != np.dtype("<f4") or np.isinf(r).any()
        for r in records.values()
    ):
        raise ValueError("Invalid prediction matrix")
    return manifest, report, records


def bundle():
    try:
        files = [DATA / "manifest.json", *(DATA / s for s in FILES), *archive_files()]
        revision = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in files)
        return _load(revision)
    except (OSError, KeyError, TypeError, ValueError, EOFError, BadZipFile) as exc:
        raise HTTPException(503, "Verified wave experiment is unavailable") from exc


@router.get("/status")
def status() -> dict:
    """Training history, held-out scores and paired comparisons."""
    manifest, report, _ = bundle()
    return {
        **report,
        "paired": manifest["paired"],
        "weights_sha256": manifest["artifacts"]["weights.npz"],
        "warnings": WARNINGS,
    }


def selection(station_id: StationID, month: Annotated[int, Query(ge=1, le=12)] = 8) -> dict:
    manifest, report, predictions = bundle()
    if station_id not in report["stations"]:
        raise HTTPException(404, "No paired wave experiment for this station")
    year = report["test_year"]
    meta = details(station_id)
    values = observations(station_id, year)
    neural = predictions[station_id].astype(float)
    ridge = predict(values, LEAD, meta["models"][str(LEAD)])
    indices = month_slice(year, month)
    keep = shared_mask(values, neural, ridge)
    sample = paired(values, neural, ridge)
    monthly = sample[(sample[:, 0] >= indices.start) & (sample[:, 0] < indices.stop)]
    matrix = np.column_stack([values[:, 0], neural[:, 1], ridge[:, 0], neural[:, 0], neural[:, 2:]])
    start = datetime(year, 1, 1, tzinfo=UTC)
    series = []
    for hour in range(indices.start, indices.stop):
        row = {
            col: round(float(v), 5) if math.isfinite(v) else None
            for col, v in zip(COLUMNS, matrix[hour], strict=True)
        }
        series.append(
            {
                "time": (start + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:00:00Z"),
                **row,
                "paired": bool(keep[hour]),
            }
        )
    return {
        "station_id": station_id,
        "month": month,
        "year": year,
        "lead_hours": LEAD,
        "source_url": meta["years"][str(year)]["source_url"],
        "source_sha256": meta["years"][str(year)]["source_sha256"],
        "weights_sha256": manifest["artifacts"]["weights.npz"],
        "monthly": summarize(monthly),
        "annual": manifest["paired"]["by_station"][station_id],
        "pooled": manifest["paired"]["pooled"],
        "at_least_3m": manifest["paired"]["at_least_3m"],
        "series": series,
        "warnings": WARNINGS,
    }


@router.get("/{station_id}")
def experiment(data: Annotated[dict, Depends(selection)]) -> dict:
    """Estimates align to target UTC hour. Missing observations are retained as nulls."""
    return data


@router.get("/{station_id}/export.csv", response_class=Response)
def export(data: Annotated[dict, Depends(selection)]) -> Response:
    """Numeric comparison series with provenance and the shared scoring mask."""
    stream = io.StringIO(newline="")
    keys = ["station_id", "lead_hours", "source_sha256", "weights_sha256"]
    writer = csv.DictWriter(stream, fieldnames=[*keys, "time", *COLUMNS, "paired"])
    writer.writeheader()
    meta = {k: data[k] for k in keys}
    for row in data["series"]:
        writer.writerow({**meta, **row, "paired": int(row["paired"])})
    name = f"waves-{data['station_id']}-{data['year']}-{data['month']:02d}.csv"
    return Response(
        stream.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
