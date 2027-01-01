"""One-month retrospective atmospheric outlook. Fit offline, then serve a fixed experiment."""

import argparse
import hashlib
import json
import platform
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
from zipfile import BadZipFile

import numpy as np
from fastapi import APIRouter, HTTPException, Query

from . import DATA, FIELDS, FIRST, LAST, SITES, SOURCE, STATS, api

router = APIRouter(prefix="/reanalysis/outlook", tags=["Atmospheric outlook"])
ORDER = ("slp", "air")
ROWS, COLS = 13, 19
NODES = ROWS * COLS
VALIDATION_YEAR, TEST_YEAR = 1991, 2001
MIN_TRAIN_YEARS = 10
TRAIN = (VALIDATION_YEAR - FIRST) * 12
TEST = (TEST_YEAR - FIRST) * 12
MONTHS = (LAST + 1 - FIRST) * 12
LAGS = (1, 2, 3, 6, 12)  # months before the target
PENALTIES = (10.0, 1.0, 0.1, 0.01, 0.001, 0.0001)
DRAWS, SEED = 4096, 1948
FEATURES = [
    f"{scope}_{field}_lag_{lag}"
    for lag in LAGS
    for scope in ("local", "global", "belt")
    for field in ORDER
]
INPUTS = ("index.json", "slp.npz", "air.npz")
MODEL = "Pooled monthly anomaly ridge v1"
BASELINES = {
    "climatology": "Local mean for the target calendar month in 1948–1990.",
    "persistence": "Target climatology plus the previous month's local anomaly.",
}
COMPARISON = (
    "Scores pool 247 nodes and all months in 2001–2025. Positive gain means lower ridge MAE. "
    "Intervals are paired 95% year-block bootstrap estimates of MAE gain in field units."
)
NOTICE = (
    "Historical one-month backtest using NCEP/NCAR Reanalysis 1 from NOAA PSL. "
    "Grid nodes are modeled fields. Observing systems changed over time. Air at sigma 0.995 "
    "is distinct from sea surface temperature. No live forecasts or navigation guidance."
)


def _digest(file: Path) -> str:
    with file.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read_archive(directory: Path) -> tuple[np.ndarray, dict]:
    """Expand compact annual blocks onto the fixed calendar. Leave omitted years empty."""
    index = (directory / "index.json").read_bytes()
    hashes = {"index.json": hashlib.sha256(index).hexdigest()}
    meta = json.loads(index)
    years = meta.get("years", list(range(FIRST, LAST + 1)))
    if (
        not isinstance(years, list)
        or any(type(y) is not int or not FIRST <= y <= LAST for y in years)
        or years != sorted(set(years))
        or sum(y < VALIDATION_YEAR for y in years) < MIN_TRAIN_YEARS
        or [y for y in years if y >= VALIDATION_YEAR] != list(range(VALIDATION_YEAR, LAST + 1))
    ):
        raise ValueError(
            "Require ordered, unique years, at least 10 training years and all 1991–2025"
        )
    expected = [(field, year) for field in ORDER for year in years]
    if (
        (meta["version"], meta["first"], meta["last"]) != (1, FIRST, LAST)
        or tuple(meta["stats"]) != STATS
        or [(s["field"], s["year"]) for s in meta["sources"]] != expected
    ):
        raise ValueError("Require the same ordered annual sources for both fields")
    months = ((np.asarray(years)[:, None] - FIRST) * 12 + np.arange(12)).ravel()
    values = np.full((MONTHS, NODES + 2, len(ORDER)), np.nan, dtype=np.float64)
    for i, field in enumerate(ORDER):
        file = directory / f"{field}.npz"
        info = meta["variables"][field]
        with file.open("rb") as fp:
            hashes[file.name] = hashlib.file_digest(fp, "sha256").hexdigest()
            if info["sha256"] != hashes[file.name] or info["unit"] != FIELDS[field][3]:
                raise ValueError(f"Unexpected archive digest or unit for {field}")
            fp.seek(0)
            with np.load(fp, allow_pickle=False) as arrays:
                packed = arrays["monthly"]
                if packed.shape != (len(months), len(STATS), ROWS, COLS) or packed.dtype != "<i2":
                    raise ValueError("Invalid regional field")
                values[months, :NODES, i] = api.decode(packed[:, 0], field).reshape(-1, NODES)
                for j, key in enumerate(("global_mean", "belt_mean")):
                    reference = arrays[key]
                    if reference.shape != (len(months),) or reference.dtype != "<f4":
                        raise ValueError("Invalid spatial reference")
                    values[months, NODES + j, i] = reference
    included = values[months]
    if (
        not np.isfinite(included).all()
        or np.any((included[:, :, 0] < 750) | (included[:, :, 0] > 1200))
        or np.any((included[:, :, 1] < -123.15) | (included[:, :, 1] > 96.85))
    ):
        raise ValueError("Missing or out-of-domain monthly input")
    return values, hashes


def design(anomalies: np.ndarray, start: int, stop: int) -> np.ndarray:
    """One row per target month and node. Every feature precedes its target."""
    if start < max(LAGS) or not start < stop <= len(anomalies) + 1:
        raise ValueError("Supply a full year of history through the final forecast origin")
    return _design_at(anomalies, np.arange(start, stop))


def _design_at(anomalies: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Index lags in calendar time before gathering the requested targets."""
    nodes = anomalies.shape[1] - 2
    x = np.empty((len(targets), nodes, len(FEATURES)), dtype=np.float64)
    for i, lag in enumerate(LAGS):
        past = anomalies[targets - lag]
        x[:, :, 6 * i : 6 * i + 2] = past[:, :nodes]
        x[:, :, 6 * i + 2 : 6 * i + 6] = past[:, nodes:].reshape(len(past), 1, 4)
    return x.reshape(-1, len(FEATURES))


def _periods(history: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return observed training years and eligible train/validation target month offsets."""
    if (
        history.ndim != 3
        or history.shape[0] != TEST
        or history.shape[1] < 3
        or history.shape[2] != 2
    ):
        raise ValueError("Expected monthly calendar from January 1948 to December 2000")
    blocks = history.reshape(-1, 12, *history.shape[1:])
    observed = np.isfinite(blocks).all(axis=(1, 2, 3))
    train_years = np.arange(FIRST, VALIDATION_YEAR)[observed[: TRAIN // 12]]
    if (
        len(train_years) < MIN_TRAIN_YEARS
        or not observed[TRAIN // 12 :].all()
        or not np.isnan(blocks[~observed]).all()
    ):
        raise ValueError("Only whole training years may be absent. Validation must be complete")
    present = np.repeat(observed, 12)
    targets = np.arange(max(LAGS), TEST)
    eligible = present[targets]
    for lag in LAGS:
        eligible &= present[targets - lag]
    targets = targets[eligible]
    if not np.any(targets < TRAIN):
        raise ValueError("No training targets with complete lag history. Require consecutive years")
    return train_years, targets[targets < TRAIN], targets[targets >= TRAIN]


def fit(history: np.ndarray) -> tuple[dict, np.ndarray]:
    """Accept only training and validation months. Never refit on validation labels."""
    train_years, training, validation = _periods(history)
    history = np.asarray(history, dtype=np.float64)
    blocks = history[:TRAIN].reshape(-1, 12, *history.shape[1:])
    normal = blocks[train_years - FIRST].mean(axis=0)
    anomaly = history - normal[np.arange(TEST) % 12]
    x = _design_at(anomaly, training)
    center = x.mean(axis=0)
    x -= center
    # In-place scaling and a small Gram matrix avoid a large duplicate design.
    scale = np.sqrt(np.einsum("ij,ij->j", x, x) / len(x))
    scale[scale < 1e-12] = 1.0
    x /= scale
    y = anomaly[training, :-2].reshape(-1, 2)
    intercept = y.mean(axis=0)
    gram = (x.T @ x) / len(x)
    rhs = (x.T @ (y - intercept)) / len(x)
    del x, y

    valid = _design_at(anomaly, validation)
    valid -= center
    valid /= scale
    actual = anomaly[validation, :-2].reshape(-1, 2)
    candidates, errors = [], []
    for penalty in PENALTIES:
        coefficients = np.linalg.solve(gram + penalty * np.eye(len(FEATURES)), rhs)
        errors.append(np.mean(np.abs(valid @ coefficients + intercept - actual), axis=0))
        candidates.append(coefficients)
    errors = np.asarray(errors)
    # Descending penalties give the stronger regularizer priority on exact ties.
    selected = errors.argmin(axis=0)
    return {
        "climatology": normal,
        "center": center,
        "scale": scale,
        "intercept": intercept,
        "penalty": np.asarray(PENALTIES)[selected],
        "coefficients": np.column_stack([candidates[k][:, j] for j, k in enumerate(selected)]),
    }, errors


def forecast(
    values: np.ndarray, model: dict, start: int, stop: int, node: int | None = None
) -> dict[str, np.ndarray]:
    """Rolling one-step estimates for [start, stop), reusing only past actuals."""
    if start < max(LAGS) or not start < stop <= len(values) + 1:
        raise ValueError("Forecast origins are outside the supplied history")
    first = start - max(LAGS)
    history = values[first : stop - 1]  # Never read the last target.
    normal = model["climatology"]
    if node is not None:
        if not 0 <= node < values.shape[1] - 2:
            raise ValueError("Node outside regional grid")
        history = history[:, [node, -2, -1]]
        normal = normal[:, [node, -2, -1]]
    anomaly = history - normal[np.arange(first, stop - 1) % 12]
    baseline = normal[np.arange(start, stop) % 12, :-2]
    x = design(anomaly, max(LAGS), len(anomaly) + 1)
    x -= model["center"]
    x /= model["scale"]
    predicted_anomaly = (x @ model["coefficients"] + model["intercept"]).reshape(baseline.shape)
    return {
        "climatology": baseline,
        "persistence": baseline + anomaly[max(LAGS) - 1 :, :-2],
        "ridge": baseline + predicted_anomaly,
    }


def score(actual: np.ndarray, estimates: dict[str, np.ndarray]) -> tuple[dict, list]:
    """One field at a time. Resample complete years after averaging nodes at each time."""
    if (
        actual.ndim != 2
        or not actual.size
        or len(actual) % 12
        or set(estimates) != {"climatology", "persistence", "ridge"}
        or not np.isfinite(actual).all()
    ):
        raise ValueError("Require complete calendar years and all three methods")
    scores, by_year = {"n": int(actual.size)}, {}
    for name, values in estimates.items():
        if values.shape != actual.shape or not np.isfinite(values).all():
            raise ValueError("Unpaired or missing estimates")
        residual = values - actual
        monthly = np.abs(residual).mean(axis=1)
        by_year[name] = monthly.reshape(-1, 12).mean(axis=1)
        scores[name] = {
            "mae": float(monthly.mean()),
            "rmse": float(np.sqrt(np.mean(residual**2))),
        }
    years = len(actual) // 12
    draws = np.random.default_rng(SEED).integers(years, size=(DRAWS, years))
    for name in ("climatology", "persistence"):
        paired = by_year[name] - by_year["ridge"]
        baseline = scores[name]["mae"]
        gain = float(paired.mean())
        scores[name].update(
            gain=gain,
            gain_pct=100 * gain / baseline if baseline else None,
            interval=np.quantile(paired[draws].mean(axis=1), [0.025, 0.975]).tolist(),
        )
    annual = [
        {"year": TEST_YEAR + i, **{name: float(data[i]) for name, data in by_year.items()}}
        for i in range(years)
    ]
    return scores, annual


def _json(file: Path, content: dict) -> None:
    file.write_text(
        json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def _protocol(history: np.ndarray) -> dict:
    """Build coverage and counts from the same calendar mask used for fitting."""
    observed, training, validation = _periods(history)
    protocol = {
        "train": [int(observed[0]), int(observed[-1])],
        "validation": [FIRST + int(validation[0]) // 12, TEST_YEAR - 1],
        "test": [TEST_YEAR, LAST],
        "training_targets": len(training) * NODES,
        "validation_targets": len(validation) * NODES,
        "baselines": BASELINES,
        "notice": NOTICE,
    }
    if len(observed) < VALIDATION_YEAR - FIRST:
        training_years = observed.tolist()
        training_targets = np.unique(FIRST + training // 12).tolist()
        validation_targets = np.unique(FIRST + validation // 12).tolist()
        protocol["coverage"] = {
            "years": training_years + list(range(VALIDATION_YEAR, LAST + 1)),
            "missing_years": sorted(set(range(FIRST, VALIDATION_YEAR)) - set(training_years)),
            "training_years": training_years,
            "training_target_years": training_targets,
            "validation_target_years": validation_targets,
        }
        protocol["baselines"] = {
            **BASELINES,
            "climatology": (
                f"Local mean for the target calendar month across the {len(observed)} "
                "available training years within 1948–1990."
            ),
        }
        protocol["notice"] = (
            f"Partial archive. Monthly normals use {len(observed)} training years. "
            f"Complete lag histories allow {len(training_targets)} training and "
            f"{len(validation_targets)} validation target years. All 25 test years are present. "
            + NOTICE
        )
    return protocol


def train(directory: Path, output: Path) -> dict:
    """Publish a complete reproducible offline experiment to a fresh directory."""
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new experiment directory")
    values, hashes = read_archive(directory)
    model, errors = fit(values[:TEST])
    estimates = forecast(values[:-1], model, TEST, MONTHS)
    report = {
        "version": 1,
        "model": MODEL,
        **_protocol(values[:TEST]),
        "nodes": NODES,
        "lead_months": 1,
        "features": FEATURES,
        "penalties": list(PENALTIES),
        "comparison": COMPARISON,
        "bootstrap": {"unit": "calendar year", "draws": DRAWS, "seed": SEED, "coverage": 0.95},
        "data_sha256": hashes,
        "code_sha256": _digest(Path(__file__)),
        "numpy": np.__version__,
        "python": platform.python_version(),
        "fields": {},
        "source_url": SOURCE,
    }
    for i, field in enumerate(ORDER):
        scores, annual = score(
            values[TEST:, :NODES, i], {k: v[:, :, i] for k, v in estimates.items()}
        )
        report["fields"][field] = {
            "name": FIELDS[field][4],
            "unit": FIELDS[field][3],
            "penalty": float(model["penalty"][i]),
            "validation_mae": errors[:, i].tolist(),
            "scores": scores,
            "annual_mae": annual,
        }
    if hashes != {name: _digest(directory / name) for name in INPUTS}:
        raise ValueError("Archive changed while fitting")

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        np.savez_compressed(stage / "weights.npz", **model)
        report["weights_sha256"] = _digest(stage / "weights.npz")
        _json(stage / "report.json", report)
        _json(stage / "manifest.json", {"report_sha256": _digest(stage / "report.json")})
        stage.rename(output)
    return report


@lru_cache(maxsize=1)
def _verified(directory: Path, revision: tuple) -> tuple[dict, dict, np.ndarray]:
    """Bind an experiment to the exact input files. Cache only successful loads."""
    output = directory / "outlook"
    digest = json.loads((output / "manifest.json").read_bytes())["report_sha256"]
    report_bytes = (output / "report.json").read_bytes()
    if hashlib.sha256(report_bytes).hexdigest() != digest:
        raise ValueError("Report digest mismatch")
    report = json.loads(report_bytes)
    if (
        report["version"] != 1
        or report["model"] != MODEL
        or report["features"] != FEATURES
        or report["nodes"] != NODES
        or report["lead_months"] != 1
        or report["test"] != [TEST_YEAR, LAST]
        or report["code_sha256"] != _digest(Path(__file__))
        or set(report["fields"]) != set(ORDER)
    ):
        raise ValueError("Unsupported experiment")
    values, hashes = read_archive(directory)
    if report["data_sha256"] != hashes:
        raise ValueError("Different input release")
    protocol = _protocol(values[:TEST])
    if any(report.get(key) != value for key, value in protocol.items()) or report.get(
        "coverage"
    ) != protocol.get("coverage"):
        raise ValueError("Report does not match archive chronology")
    with (output / "weights.npz").open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != report["weights_sha256"]:
            raise ValueError("Weights digest mismatch")
        fp.seek(0)
        with np.load(fp, allow_pickle=False) as data:
            model = dict(data)
    shapes = {
        "climatology": (12, NODES + 2, 2),
        "center": (len(FEATURES),),
        "scale": (len(FEATURES),),
        "intercept": (2,),
        "penalty": (2,),
        "coefficients": (len(FEATURES), 2),
    }
    for name, shape in shapes.items():
        weights = model[name]
        if weights.shape != shape or weights.dtype.kind != "f" or not np.isfinite(weights).all():
            raise ValueError("Invalid weights")
        weights.flags.writeable = False
    if np.any(model["scale"] <= 0):
        raise ValueError("Invalid scale")
    for i, field in enumerate(ORDER):
        info = report["fields"][field]
        if (
            info["unit"] != FIELDS[field][3]
            or info["penalty"] != model["penalty"][i]
            or info["scores"]["n"] != (MONTHS - TEST) * NODES
            or [row["year"] for row in info["annual_mae"]] != list(range(TEST_YEAR, LAST + 1))
        ):
            raise ValueError("Inconsistent field report")
    values.flags.writeable = False
    return report, model, values


def bundle() -> tuple[dict, dict, np.ndarray]:
    try:
        paths = [
            Path(__file__),
            *(DATA / name for name in INPUTS),
            *(DATA / "outlook" / name for name in ("weights.npz", "report.json", "manifest.json")),
        ]
        revision = tuple((s.st_mtime_ns, s.st_size, s.st_ino) for s in (p.stat() for p in paths))
        return _verified(DATA, revision)
    except (OSError, KeyError, TypeError, ValueError, EOFError, BadZipFile) as exc:
        raise HTTPException(503, "Verified atmospheric outlook is unavailable") from exc


@router.get("")
def status() -> dict:
    """Fixed validation search, annual test errors and pooled paired comparisons."""
    return bundle()[0]


@router.get("/series")
def series(
    lat: Annotated[float | None, Query(ge=0, le=30)] = None,
    lon: Annotated[float | None, Query(ge=-90, le=-45)] = None,
    site: Annotated[int | None, Query(ge=0, lt=len(SITES))] = None,
    field: api.Field = "slp",
    year: Annotated[int, Query(ge=TEST_YEAR, le=LAST)] = LAST,
    exact: bool = False,
    format: api.Format = "json",
):
    """One held-out year at a node. Global scores pool all test years and nodes."""
    if site is not None:
        if lat is not None or lon is not None:
            raise HTTPException(422, "Choose a reference site or a coordinate pair")
        _, lat, lon = SITES[site]
    if lat is None or lon is None:
        raise HTTPException(422, "Supply lat and lon or a reference site")
    row, col = api.location(lat, lon)
    y, x = 30 - 2.5 * row, -90 + 2.5 * col
    if exact and (lat != y or lon != x):
        raise HTTPException(422, "Requested point is between 2.5 degree grid nodes")
    node = row * COLS + col
    report, model, values = bundle()
    start = (year - FIRST) * 12
    forecasts = forecast(values, model, start, start + 12, node)
    i = ORDER.index(field)
    actual = values[start : start + 12, node, i]
    estimates = {name: data[:, 0, i] for name, data in forecasts.items()}
    records = []
    for t in range(12):
        origin = f"{year}-{t:02d}" if t else f"{year - 1}-12"
        records.append(
            {
                "month": t + 1,
                "origin": origin,
                "actual": round(float(actual[t]), 2),
                **{name: round(float(v[t]), 6) for name, v in estimates.items()},
            }
        )
    context = {
        "lat": y,
        "lon": x,
        "field": field,
        "unit": FIELDS[field][3],
        "year": year,
        "weights_sha256": report["weights_sha256"],
    }
    if format == "csv":
        return api.csv_response(records, f"outlook-{field}-{year}-{node}", **context)
    return {
        **context,
        "site": SITES[site][0] if site is not None else None,
        "requested_lat": lat,
        "requested_lon": lon,
        "row": row,
        "column": col,
        "node": node,
        "distance_km": api.gap(lat, lon, y, x),
        "lead_months": 1,
        "series": records,
        "node_year_mae": {
            name: float(np.abs(data - actual).mean()) for name, data in estimates.items()
        },
        "scores": report["fields"][field]["scores"],
        "comparison": COMPARISON,
        "test": report["test"],
        **({"coverage": report["coverage"]} if "coverage" in report else {}),
        "notice": report["notice"],
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=DATA, help="Published reanalysis directory")
    cli.add_argument("--output", type=Path, required=True, help="New experiment directory")
    args = cli.parse_args()
    try:
        report = train(args.archive, args.output)
    except (OSError, KeyError, TypeError, ValueError, EOFError, BadZipFile) as exc:
        cli.error(str(exc))
    for field, info in report["fields"].items():
        print(field, info["unit"], "penalty", info["penalty"], json.dumps(info["scores"]))


if __name__ == "__main__":
    main()
