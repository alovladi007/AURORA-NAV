"""Prepare a JSON-ready atmospheric atlas from the verified local release and outlook."""

import hashlib
from copy import deepcopy

import numpy as np

from . import STATS, api, outlook

SCALE = 100
METHODS = ("ridge", "climatology", "persistence")


def _hundredths(values):
    """Keep signed anomalies and actual hPa values, which exceed int16 in hundredths."""
    scaled = np.rint(np.asarray(values, dtype=np.float64) * SCALE)
    if not np.isfinite(scaled).all() or np.any(np.abs(scaled) > np.iinfo(np.int32).max):
        raise ValueError("Unrepresentable atmospheric value")
    return scaled.astype(np.int32)


def _field(field, info, data, reference):
    raw = data["monthly"][:, :, STATS.index("mean")]
    means = _hundredths(api.decode(raw, field)).reshape(-1, 12, outlook.NODES)
    # Average the integers to keep exact half-hundredth ties stable.
    normal = np.rint(means[reference].mean(axis=0)).astype(np.int32)

    def anomaly(name):
        monthly = data[name].astype(np.float64).reshape(-1, 12)
        return _hundredths(monthly - monthly[reference].mean(axis=0)).ravel().tolist()

    return {
        "name": info["name"],
        "unit": info["unit"],
        "scale": SCALE,
        "means": means.reshape(-1, outlook.NODES).tolist(),
        "normal": normal.tolist(),
        "global_anomaly": anomaly("global_mean"),
        "belt_anomaly": anomaly("belt_mean"),
    }


def _site_outlook(sites, report, model, values):
    # Build only the six small feature matrices. The pooled scores still use all 247 nodes.
    estimates = []
    for site in sites:
        row, col = api.location(site["lat"], site["lon"])
        estimates.append(
            outlook.forecast(
                values, model, outlook.TEST, outlook.MONTHS, node=row * outlook.COLS + col
            )
        )
    result = {}
    for i, field in enumerate(outlook.ORDER):
        result[field] = {"scores": deepcopy(report["fields"][field]["scores"])}
        for method in METHODS:
            columns = np.column_stack([s[method][:, 0, i] for s in estimates])
            result[field][method] = _hundredths(columns).tolist()
    return result


def payload() -> dict:
    """Compact observations by published year. Outlook rows start in January 2001.

    All observation, normal, anomaly and estimate arrays use integer hundredths.
    Scores retain the experiment's original precision and units.
    """
    meta = api.manifest()
    report, model, values = outlook.bundle()
    with (api.DATA / "index.json").open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    hashes = {f"{f}.npz": meta["variables"][f]["sha256"] for f in outlook.ORDER}
    if report["data_sha256"] != {"index.json": digest, **hashes}:
        raise ValueError("Atmospheric release and outlook do not match")

    data = {f: api.load(f) for f in outlook.ORDER}
    ids = data["slp"]["track_ids"]
    if not np.array_equal(ids, data["air"]["track_ids"]):
        raise ValueError("Atmospheric fields have different storm fix alignment")

    sites = [{"name": name, "lat": lat, "lon": lon} for name, lat, lon in meta["sites"]]
    reference = api.reference_slice()
    return {
        "years": list(meta["years"]),
        "first": meta["first"],
        "last": meta["last"],
        "cells": meta["cells"],
        "fixes": len(ids),
        "index_sha256": digest,
        "sources": [
            {
                "year": s["year"],
                "field": s["field"],
                "url": s["source_url"],
                "sha256": s["source_sha256"],
            }
            for s in meta["sources"]
        ],
        "sites": sites,
        "nodes": [
            {"lat": 30 - 2.5 * r, "lon": -90 + 2.5 * c}
            for r in range(outlook.ROWS)
            for c in range(outlook.COLS)
        ],
        "fields": {f: _field(f, meta["variables"][f], data[f], reference) for f in outlook.ORDER},
        "outlook": _site_outlook(sites, report, model, values),
    }
