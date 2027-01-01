"""Historical best-track fixes. No path interpolation or forecasts."""

import csv
from io import StringIO

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response

from .archive import SHA256, SOURCE, Fix, archive, distances, index

router = APIRouter(prefix="/storms", tags=["Hurricane archive"])


@router.get("")
def search(
    start: int = Query(1851, ge=1851, le=2025),
    end: int = Query(2025, ge=1851, le=2025),
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
    radius_km: float = Query(600, ge=1, le=20000),
    q: str = Query("", max_length=40),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=10000),
    order: str = Query("recent", pattern="^(recent|nearest|wind)$"),
):
    """Whole-storm summaries. Radius uses the closest discrete fix on a sphere."""
    nearby = lat is not None and lon is not None
    if (lat is None) != (lon is None) or (order == "nearest" and not nearby) or start > end:
        raise HTTPException(
            422, "Use a valid year range and supply both coordinates for a location search."
        )
    summaries, starts, phi, lam = index()
    closest = np.minimum.reduceat(distances(lat, lon, phi, lam), starts) if nearby else None
    result = []
    term = q.strip().lower()
    for i, storm in enumerate(summaries):
        if (
            not start <= storm["year"] <= end
            or term not in (storm["id"] + " " + storm["name"]).lower()
        ):
            continue
        if closest is not None and closest[i] > radius_km:
            continue
        result.append(dict(storm, distance_km=round(float(closest[i]), 2) if nearby else None))
    result.sort(key=lambda s: s["first"], reverse=True)
    if order == "nearest":
        result.sort(key=lambda s: s["distance_km"])
    if order == "wind":
        result.sort(key=lambda s: s["max_wind_kt"] or -1, reverse=True)
    return dict(
        source_url=SOURCE,
        sha256=SHA256,
        storms=len(summaries),
        fixes=len(phi),
        total=len(result),
        results=result[offset : offset + limit],
    )


def lookup(code):
    storm = archive().get(code.upper())
    if storm is None:
        raise HTTPException(404, "Unknown Atlantic storm")
    return storm


@router.get("/{code}/export.csv")
def download(code: str):
    storm = lookup(code)
    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(["id", "name", *Fix._fields])
    writer.writerows([storm.id, storm.name, *p] for p in storm.track)
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{storm.id}.csv"'},
    )


@router.get("/{code}")
def detail(
    code: str,
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
):
    storm = lookup(code)
    if (lat is None) != (lon is None):
        raise HTTPException(422, "Supply both coordinates")
    points = [p._asdict() for p in storm.track]
    nearest = None
    if lat is not None:
        d = distances(
            lat,
            lon,
            np.deg2rad([p.lat for p in storm.track]),
            np.deg2rad([p.lon for p in storm.track]),
        )
        nearest = int(np.argmin(d))
        for p, km in zip(points, d):
            p["distance_km"] = round(float(km), 2)
    return {**storm.summary(), "track": points, "nearest_index": nearest, "source_url": SOURCE}
