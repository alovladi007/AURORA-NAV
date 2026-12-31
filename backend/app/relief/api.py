"""Read-only ETOPO products. Pixel values represent bins, never chart soundings."""

import csv
import hashlib
import io
import json
from functools import lru_cache
from typing import Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image

from .build import DATA, MISSING

router = APIRouter(prefix="/relief", tags=["Research relief"])
Grid = Literal["antilles", "global"]
Layer = Literal["mean", "sd", "negative"]
PALETTES = {
    "mean": [
        (-8700, "091733"),
        (-6000, "0f2f57"),
        (-4000, "125481"),
        (-2000, "157d99"),
        (-800, "3aabc0"),
        (-50, "8bdbd6"),
        (-1, "c0ece3"),
        (0, "e4dbc3"),
        (400, "b4bf97"),
        (1500, "819a76"),
        (3200, "d1ba90"),
        (5800, "f6f4e9"),
    ],
    "sd": [
        (0, "122943"),
        (15, "226e85"),
        (60, "49aaab"),
        (120, "ecdb88"),
        (300, "ee8f44"),
        (700, "ac3528"),
    ],
    "negative": [(0, "efe4c9"), (25, "86d3c9"), (75, "278ba5"), (100, "0e385d")],
}


@lru_cache(maxsize=1)
def manifest():
    return json.loads((DATA / "manifest.json").read_text())


@router.get("")
def catalog():
    return {
        **manifest(),
        "palettes": PALETTES,
        "notice": "Research only. Unsuitable for navigation.",
    }


@lru_cache(maxsize=2)
def load(grid: Grid):
    meta = manifest()["grids"].get(grid)
    if not meta:
        raise HTTPException(404, "No archive at this scale")
    path = DATA / f"{grid}.npz"
    with path.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != meta["sha256"]:
            raise HTTPException(503, "Relief checksum mismatch")
        fp.seek(0)
        with np.load(fp, allow_pickle=False) as source:
            fields = dict(source)
    if any(x.shape != (meta["rows"], meta["cols"]) for x in fields.values()):
        raise HTTPException(503, "Relief dimensions disagree with manifest")
    return meta, fields


def sample(meta, fields, lat, lon):
    factor = meta["bins_per_degree"]
    if not (meta["south"] <= lat <= meta["north"] and meta["west"] <= lon <= meta["east"]):
        return None
    y = min(int((meta["north"] - lat) * factor), meta["rows"] - 1)
    x = min(int((lon - meta["west"]) * factor), meta["cols"] - 1)
    if fields["mean"][y, x] == MISSING:
        return None
    return dict(
        lat=round(meta["north"] - (y + 0.5) / factor, 6),
        lon=round(meta["west"] + (x + 0.5) / factor, 6),
        mean_m=int(fields["mean"][y, x]),
        low_m=int(fields["low"][y, x]),
        high_m=int(fields["high"][y, x]),
        sd_m=int(fields["sd"][y, x]),
        negative_pct=round(float(fields["negative"][y, x]) * 100 / meta["samples_per_bin"], 2),
        samples=meta["samples_per_bin"],
    )


@router.get("/point")
def point(
    lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), grid: Grid = "antilles"
):
    result = sample(*load(grid), lat, lon)
    if not result:
        raise HTTPException(404, "Point outside imported tiles")
    return result


@lru_cache(maxsize=6)
def render(grid: Grid, layer: Layer):
    meta, fields = load(grid)
    raw = fields[layer]
    palette = PALETTES[layer]
    breaks, colors = zip(*palette)
    table = np.array([list(bytes.fromhex(c)) for c in colors])
    rgba = np.zeros((*raw.shape, 4), dtype=np.uint8)
    # Bound working memory when mapping a large raster and compute hill shading
    # from the same means. Derivatives are for display, not physical slopes.
    for start in range(0, len(raw), 64):
        end = min(start + 64, len(raw))
        plane = raw[start:end].astype(float)
        if layer == "negative":
            plane *= 100 / meta["samples_per_bin"]
        light = 1
        if layer == "mean":
            above = max(0, start - 1)
            patch = raw[above : end + 1].astype(float)
            patch[patch == MISSING] = np.nan
            dy, dx = np.gradient(patch)
            light = 1 + 0.21 * np.nan_to_num(np.tanh((dx + dy)[start - above : end - above] / 440))
        out = rgba[start:end]
        for i in range(3):
            out[:, :, i] = np.clip(np.interp(plane, breaks, table[:, i]) * light, 0, 255)
        out[:, :, 3] = np.where(raw[start:end] == MISSING, 0, 255)
    buffer = io.BytesIO()
    Image.fromarray(rgba).save(buffer, format="PNG")
    return buffer.getvalue()


@router.get("/map.png", response_class=Response)
def image(grid: Grid = "antilles", layer: Layer = "mean"):
    return Response(
        render(grid, layer),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/section")
def section(
    lat1: float = Query(ge=0, le=30),
    lon1: float = Query(ge=-90, le=-45),
    lat2: float = Query(ge=0, le=30),
    lon2: float = Query(ge=-90, le=-45),
    count: int = Query(256, ge=2, le=2048),
    format: Literal["json", "csv"] = "json",
):
    """Sample a straight line in map coordinates with cumulative spherical distances."""
    if (lat1, lon1) == (lat2, lon2):
        raise HTTPException(422, "Choose two different points")
    meta, fields = load("antilles")
    lat, lon = np.linspace(lat1, lat2, count), np.linspace(lon1, lon2, count)
    phi, lam = np.deg2rad(lat), np.deg2rad(lon)
    a = (
        np.sin(np.diff(phi) / 2) ** 2
        + np.cos(phi[:-1]) * np.cos(phi[1:]) * np.sin(np.diff(lam) / 2) ** 2
    )
    km = np.r_[0, np.cumsum(12742.0176 * np.arcsin(np.sqrt(a)))]
    rows = []
    for i, (y, x) in enumerate(zip(lat, lon)):
        cell = sample(meta, fields, y, x)
        rows.append(
            dict(
                km=round(float(km[i]), 3),
                lat=round(float(y), 6),
                lon=round(float(x), 6),
                **{
                    key: cell[key] if cell else None
                    for key in ("mean_m", "low_m", "high_m", "sd_m")
                },
            )
        )
    if format == "csv":
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        return Response(
            out.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="etopo-section.csv"'},
        )
    return dict(
        length_km=rows[-1]["km"], points=rows, source="https://doi.org/" + manifest()["doi"]
    )
