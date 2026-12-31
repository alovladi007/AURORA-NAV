"""Historical atmospheric context. Reanalysis is a gridded model product."""

import calendar
import csv
import hashlib
import io
import json
import math
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated, Literal
from zipfile import BadZipFile

import numpy as np
from fastapi import APIRouter, HTTPException, Path, Query, Response

from app.storms.archive import SOURCE as STORM_SOURCE
from app.storms.archive import archive

from . import DATA, FIELDS, FIRST, LAST, SITES, SOURCE, STATS
from .build import BASELINE, annual_track_ids, validate_arrays, validate_manifest, year_steps

router = APIRouter(prefix="/reanalysis", tags=["Atmospheric reanalysis"])
Field = Literal["slp", "air"]
Format = Literal["json", "csv"]
Month = Annotated[int, Query(ge=1, le=12)]
Year = Annotated[int, Query(ge=FIRST, le=LAST)]
Latitude = Annotated[float, Query(ge=0, le=30)]
Longitude = Annotated[float, Query(ge=-90, le=-45)]
CALENDAR = range(FIRST, LAST + 1)
NOTE = (
    "NCEP/NCAR Reanalysis 1 from NOAA PSL, Boulder, Colorado, USA. "
    "Model analysis at 2.5° resolution. Historical observing systems changed over time. "
    "Air temperature at sigma 0.995 is distinct from sea surface temperature."
)


def unavailable():
    return HTTPException(503, "Atmospheric archive is missing or inconsistent")


@lru_cache(maxsize=1)
def manifest():
    try:
        meta = json.loads((DATA / "index.json").read_text())
        meta["years"] = validate_manifest(meta)
        return meta
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise unavailable() from exc


@lru_cache(maxsize=2)
def load(field: Field):
    if field not in FIELDS:
        raise HTTPException(422, "Unknown climate variable")
    try:
        meta = manifest()["variables"][field]
        with (DATA / f"{field}.npz").open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() != meta["sha256"]:
                raise ValueError("Digest mismatch")
            fp.seek(0)
            with np.load(fp, allow_pickle=False) as z:
                arrays = dict(z)
        n = len(manifest()["years"])
        validate_arrays(arrays, n, meta["snapshots"], meta["track_matches"])
        arrays["monthly"] = arrays["monthly"].reshape(n, 12, len(STATS), 13, 19)
        for values in arrays.values():
            values.flags.writeable = False
        return arrays
    except (OSError, KeyError, ValueError, TypeError, BadZipFile, EOFError) as exc:
        raise unavailable() from exc


def year_index(year):
    try:
        return manifest()["years"].index(year)
    except ValueError as exc:
        raise HTTPException(404, f"No complete atmospheric field pair for {year}") from exc


def reference_slice():
    # The manifest guarantees a contiguous baseline, even with gaps in earlier years.
    return slice(year_index(BASELINE[0]), year_index(BASELINE[1]) + 1)


def source(field, year):
    return next(s for s in manifest()["sources"] if s["year"] == year and s["field"] == field)


def decode(values, field):
    return np.asarray(values, dtype=np.float64) / 100 + (1000 if field == "slp" else 0)


def location(lat, lon):
    # Nearest grid node along each axis, ties to even.
    return round((30 - lat) / 2.5), round((lon + 90) / 2.5)


def gap(lat, lon, y, x):
    a = math.sin(math.radians(lat - y) / 2) ** 2
    a += (
        math.cos(math.radians(lat))
        * math.cos(math.radians(y))
        * math.sin(math.radians(lon - x) / 2) ** 2
    )
    return round(12742.0 * math.asin(math.sqrt(min(1.0, a))), 2)


def csv_response(rows, name, **context):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=[*context, *rows[0]])
    writer.writeheader()
    for row in rows:
        writer.writerow({**context, **row})
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="geoantilles-{name}.csv"'},
    )


@router.get("")
def catalog():
    meta = manifest()
    years = meta["years"]
    return {
        **{k: v for k, v in meta.items() if k != "sources"},
        "baseline": list(BASELINE),
        "year_count": len(years),
        "first_available": years[0],
        "last_available": years[-1],
        "missing_years": [y for y in CALENDAR if y not in years],
        "complete": len(years) == len(CALENDAR),
        "grid_degrees": 2.5,
        "source_url": SOURCE,
        "notice": NOTE,
    }


@router.get("/sources")
def sources():
    """SHA-256 and exact upstream URL for every annual field."""
    return manifest()["sources"]


@router.get("/series")
def series(
    lat: Latitude, lon: Longitude, field: Field = "slp", month: Month = 9, format: Format = "json"
):
    """One calendar month across years, compared with the same-month 1991–2020 mean."""
    arrays = load(field)
    r, c = location(lat, lon)
    node_lat, node_lon = 30 - r * 2.5, -90 + c * 2.5
    values = arrays["monthly"][:, month - 1, :, r, c]
    means = decode(values[:, 0], field)
    reference = reference_slice()
    normal = float(means[reference].mean())
    glob = arrays["global_mean"][month - 1 :: 12].astype(float)
    belt = arrays["belt_mean"][month - 1 :: 12].astype(float)
    glob_anomaly = glob - glob[reference].mean()
    belt_anomaly = belt - belt[reference].mean()
    records = []
    positions = {y: i for i, y in enumerate(manifest()["years"])}
    for year in CALENDAR:
        i = positions.get(year)
        if i is None:
            records.append(
                dict(
                    year=year,
                    available=False,
                    mean=None,
                    min=None,
                    max=None,
                    sd=None,
                    anomaly=None,
                    global_mean=None,
                    global_anomaly=None,
                    belt_mean=None,
                    belt_anomaly=None,
                    times=None,
                )
            )
            continue
        _, low, high, sd = values[i]
        records.append(
            dict(
                year=year,
                available=True,
                mean=round(float(means[i]), 2),
                min=round(float(decode(low, field)), 2),
                max=round(float(decode(high, field)), 2),
                sd=round(float(sd) / 100, 2),
                anomaly=round(float(means[i] - normal), 3),
                global_mean=round(float(glob[i]), 3),
                global_anomaly=round(float(glob_anomaly[i]), 3),
                belt_mean=round(float(belt[i]), 3),
                belt_anomaly=round(float(belt_anomaly[i]), 3),
                times=calendar.monthrange(year, month)[1] * 4,
            )
        )
    context = dict(
        lat=node_lat,
        lon=node_lon,
        field=field,
        unit=FIELDS[field][3],
        month=month,
        normal_1991_2020=round(normal, 3),
    )
    if format == "csv":
        return csv_response(records, f"{field}-{month:02d}", **context)
    return dict(
        **context, series=records, distance_km=gap(lat, lon, node_lat, node_lon), notice=NOTE
    )


@router.get("/grid")
def grid(year: Year = LAST, month: Month = 9, field: Field = "slp", format: Format = "json"):
    """Return the complete 13 by 19 regional grid. No spatial interpolation."""
    index = year_index(year)
    data = load(field)["monthly"][:, month - 1, 0]
    values = decode(data[index], field)
    reference = decode(data[reference_slice()], field).mean(axis=0)
    points = [
        dict(
            lat=30 - i * 2.5,
            lon=-90 + j * 2.5,
            mean=round(float(values[i, j]), 2),
            anomaly=round(float(values[i, j] - reference[i, j]), 3),
        )
        for i, j in np.ndindex(values.shape)
    ]
    context = dict(field=field, unit=FIELDS[field][3], year=year, month=month)
    if format == "csv":
        return csv_response(points, f"grid-{field}-{year}-{month:02d}", **context)
    return dict(**context, source=source(field, year), points=points)


@router.get("/synoptic")
def synoptic(
    site: Annotated[int, Query(ge=0, lt=len(SITES))] = 1,
    year: Year = LAST,
    month: Month = 9,
    format: Format = "json",
):
    """Six-hourly time series at six retained grid nodes, in UTC."""
    title, lat, lon = SITES[site]
    start = datetime(year, month, 1, tzinfo=UTC)
    previous = manifest()["years"][: year_index(year)]
    index = sum(map(year_steps, previous)) + (start - datetime(year, 1, 1, tzinfo=UTC)).days * 4
    count = calendar.monthrange(year, month)[1] * 4
    slp, air = [decode(load(k)["sites"][index : index + count, site], k) for k in ("slp", "air")]
    records = [
        dict(
            time=(start + timedelta(hours=i * 6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            slp_hpa=round(float(slp[i]), 2),
            air_sigma995_c=round(float(air[i]), 2),
        )
        for i in range(count)
    ]
    context = dict(site=title, lat=lat, lon=lon)
    if format == "csv":
        return csv_response(records, f"synoptic-{site}-{year}-{month:02d}", **context)
    return dict(
        **context,
        year=year,
        month=month,
        series=records,
        sources=[source(k, year) for k in FIELDS],
        notice=NOTE,
    )


@lru_cache(maxsize=1)
def matches():
    slp, air = load("slp"), load("air")
    if not np.array_equal(slp["track_ids"], air["track_ids"]):
        raise unavailable()
    meta = manifest()
    expected = annual_track_ids(meta["years"])
    if any(s["track_matches"] != len(expected[s["year"]]) for s in meta["sources"]):
        raise unavailable()
    if not np.array_equal(slp["track_ids"], np.concatenate(list(expected.values()))):
        raise unavailable()
    return {code.decode("ascii"): i for i, code in enumerate(slp["track_ids"])}


@router.get("/storms/{storm_id}")
def storm_context(storm_id: Annotated[str, Path(pattern=r"^AL[0-9]{6}$")], format: Format = "json"):
    """Exact UTC joins. Unsupported times remain empty, including asynchronous landfalls."""
    storm = archive().get(storm_id)
    if storm is None:
        raise HTTPException(404, "Unknown Atlantic storm")
    records = []
    count = 0
    for i, fix in enumerate(storm.track):
        year = int(fix.time[:4])
        match = None
        if year not in CALENDAR:
            status = "outside_period"
        elif year not in manifest()["years"]:
            status = "missing_year"
        else:
            match = matches().get(f"{storm.id}/{i}")
            status = "matched" if match is not None else "non_synoptic"
        cell_lat = cell_lon = slp = air = distance = None
        if match is not None:
            count += 1
            cell_lat = 90 - 2.5 * round((90 - fix.lat) / 2.5)
            cell_lon = ((round(fix.lon / 2.5) * 2.5 + 180) % 360) - 180
            distance = gap(fix.lat, fix.lon, cell_lat, cell_lon)
            slp = round(float(decode(load("slp")["track"][match], "slp")), 2)
            air = round(float(decode(load("air")["track"][match], "air")), 2)
        records.append(
            dict(
                time=fix.time,
                lat=fix.lat,
                lon=fix.lon,
                wind_kt=fix.wind_kt,
                central_pressure_hpa=fix.pressure_hpa,
                available=match is not None,
                match_status=status,
                cell_lat=cell_lat,
                cell_lon=cell_lon,
                distance_km=distance,
                slp_hpa=slp,
                air_sigma995_c=air,
            )
        )
    if format == "csv":
        return csv_response(records, f"storm-{storm.id}", storm_id=storm.id)
    return dict(
        id=storm.id,
        name=storm.name,
        matched=count,
        track=records,
        source_url=STORM_SOURCE,
        reanalysis_url=SOURCE,
        notice=(
            "Pressure at the closest grid node along each axis describes broad regional conditions. "
            "It cannot resolve the cyclone center. Only exact synoptic time matches are shown. "
            "Missing years and off-cycle fixes retain the original track with empty analysis values."
        ),
    )
