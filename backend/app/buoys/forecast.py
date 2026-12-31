"""Direct, station-specific wave hindcasts, independent of live services or ML runtimes."""

from collections.abc import Iterable

import numpy as np

HORIZONS = (3, 6, 12, 24)
LAGS = (1, 3, 6, 12, 24)
RIDGE = 24.0
NOMINAL = 0.9
MIN_TRAIN = 512
MIN_CALIBRATION = 100
MODEL = "Wave-change ridge v1"
FEATURES = {
    "wave": ["intercept", "wave_minus_2_m"]
    + [f"wave_change_{lag}h_m" for lag in LAGS]
    + ["season_sin", "season_cos"],
    "weather": [
        "wind_centered",
        "wind_centered_squared",
        "wind_change_3h",
        "wind_change_12h",
        "period_centered",
        "pressure_change_3h",
    ],
}


def design(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Origins and design matrix. All columns use information through the origin hour."""
    wave, wind, _, period, pressure = values.T
    origin = np.arange(max(LAGS), len(values))
    phase = origin * (2 * np.pi / len(values))
    centered_wind = (wind[origin] - 7) / 5
    columns = [
        np.ones(len(origin)),
        wave[origin] - 2,
        *(wave[origin] - wave[origin - lag] for lag in LAGS),
        np.sin(phase),
        np.cos(phase),
        centered_wind,
        centered_wind**2,
        (wind[origin] - wind[origin - 3]) / 5,
        (wind[origin] - wind[origin - 12]) / 5,
        (period[origin] - 8) / 5,
        (pressure[origin] - pressure[origin - 3]) / 4,
    ]
    return origin, np.column_stack(columns)


def _features(matrix: np.ndarray, mode: str) -> np.ndarray:
    return matrix[:, : len(FEATURES["wave"])] if mode == "wave" else matrix


def fit(training: Iterable[np.ndarray]) -> dict:
    """Accumulate normal equations for each horizon, one training year at a time."""
    equations = {}
    for values in training:
        origin, matrix = design(values)
        for horizon in HORIZONS:
            # No targets cross the train/calibration/test boundaries or archive gaps.
            t = origin[:-horizon]
            target = values[t + horizon, 0] - values[t, 0]
            for mode in FEATURES:
                x = _features(matrix[:-horizon], mode)
                keep = np.isfinite(x).all(axis=1) & np.isfinite(target)
                x = x[keep]
                key = (str(horizon), mode)
                if key not in equations:
                    n = x.shape[1]
                    equations[key] = [np.zeros((n, n)), np.zeros(n), 0]
                state = equations[key]
                state[0] += x.T @ x
                state[1] += x.T @ target[keep]
                state[2] += len(x)
    models = {}
    for (horizon, mode), (gram, rhs, count) in equations.items():
        if count < MIN_TRAIN:
            continue
        penalty = np.eye(len(rhs)) * RIDGE
        penalty[0, 0] = 0
        weight = np.linalg.solve(gram + penalty, rhs)
        models.setdefault(horizon, {})[mode] = {
            "coefficients": weight.round(12).tolist(),
            "train_n": count,
        }
    return models


def predict(values: np.ndarray, horizon: int, model: dict) -> np.ndarray:
    """Columns: forecast, persistence, lower and upper interval aligned to target hour."""
    if horizon not in HORIZONS:
        raise ValueError("Unsupported wave forecast horizon")
    output = np.full((len(values), 4), np.nan)
    origin, matrix = design(values)
    t = origin[:-horizon]
    # Fall back to wave-only features where wind, period or pressure are absent.
    for mode in ("wave", "weather"):
        if mode not in model:
            continue
        x = _features(matrix[:-horizon], mode)
        keep = np.isfinite(x).all(axis=1)
        base = values[t[keep], 0]
        change = x[keep] @ np.array(model[mode]["coefficients"])
        target = t[keep] + horizon
        output[target, 0] = np.maximum(base + change, 0)
        output[target, 1] = base
    radius = model.get("radius_m")
    if radius is not None:
        output[:, 2] = np.maximum(output[:, 0] - radius, 0)
        output[:, 3] = output[:, 0] + radius
    return output


def calibrate(values: np.ndarray, models: dict) -> None:
    """Set a fixed empirical interval from a separate, prior calibration year."""
    for horizon, model in models.items():
        residuals = np.abs(values[:, 0] - predict(values, int(horizon), model)[:, 0])
        finite = np.sort(residuals[np.isfinite(residuals)])
        model["calibration_n"] = len(finite)
        model["radius_m"] = None
        if len(finite) >= MIN_CALIBRATION:
            rank = int(np.ceil((len(finite) + 1) * NOMINAL))
            model["radius_m"] = round(float(finite[rank - 1]), 8)


def _weekly_interval(indices: np.ndarray, gain: np.ndarray) -> list[float] | None:
    """Paired weekly-block bootstrap for mean absolute error reduction in metres."""
    block = indices // (24 * 7)
    weights = np.bincount(block)
    valid = weights > 0
    totals = np.bincount(block, gain)[valid]
    weights = weights[valid]
    if len(weights) < 8:
        return None
    rng = np.random.default_rng(seed=202512)
    draws = rng.integers(len(weights), size=(1000, len(weights)))
    means = totals[draws].sum(axis=1) / weights[draws].sum(axis=1)
    return np.quantile(means, [0.025, 0.975]).round(5).tolist()


def evaluate(observed: np.ndarray, forecast: np.ndarray) -> dict | None:
    """Use the same observed targets for both estimators. Missing targets stay missing."""
    valid = np.isfinite(observed) & np.isfinite(forecast[:, :2]).all(axis=1)
    if not valid.any():
        return None
    y = observed[valid]
    predicted, persistence, low, high = forecast[valid].T
    err = np.abs(predicted - y)
    baseline = np.abs(persistence - y)
    skill = 100 * (1 - err.mean() / baseline.mean()) if baseline.mean() else None
    coverage = None
    if np.isfinite(low).all() and np.isfinite(high).all():
        coverage = round(float(np.mean((y >= low) & (y <= high))) * 100, 2)
    high_sea = y >= 3
    return {
        "n": len(y),
        "mae_m": round(float(err.mean()), 6),
        "persistence_mae_m": round(float(baseline.mean()), 6),
        "rmse_m": round(float(np.sqrt((err**2).mean())), 6),
        "persistence_rmse_m": round(float(np.sqrt((baseline**2).mean())), 6),
        "skill_pct": None if skill is None else round(float(skill), 3),
        "coverage_pct": coverage,
        "gain_interval_m": _weekly_interval(np.flatnonzero(valid), baseline - err),
        "at_least_3m": {
            "n": int(high_sea.sum()),
            "mae_m": round(float(err[high_sea].mean()), 6) if high_sea.any() else None,
            "persistence_mae_m": (
                round(float(baseline[high_sea].mean()), 6) if high_sea.any() else None
            ),
        },
    }


def pooled(scores: list[dict | None]) -> dict:
    """Pool per-observation errors, giving a paired observation equal weight at every site."""
    valid = [score for score in scores if score and score["n"]]
    total = sum(score["n"] for score in valid)
    intervals = [score for score in valid if score["coverage_pct"] is not None]
    covered = sum(score["n"] for score in intervals)
    storms = [score["at_least_3m"] for score in valid if score["at_least_3m"]["n"]]

    def average(rows: list[dict], key: str, *, rms: bool = False) -> float | None:
        if not rows:
            return None
        summed = sum(row["n"] * (row[key] ** 2 if rms else row[key]) for row in rows)
        result = summed / sum(row["n"] for row in rows)
        return round(result**0.5 if rms else result, 6)

    mae = average(valid, "mae_m")
    baseline = average(valid, "persistence_mae_m")
    return {
        "n": total,
        "stations": len(valid),
        "stations_beating_persistence": sum(
            score["mae_m"] < score["persistence_mae_m"] for score in valid
        ),
        "mae_m": mae,
        "persistence_mae_m": baseline,
        "skill_pct": round(100 * (1 - mae / baseline), 3) if baseline else None,
        "rmse_m": average(valid, "rmse_m", rms=True),
        "persistence_rmse_m": average(valid, "persistence_rmse_m", rms=True),
        "interval_n": covered,
        "coverage_pct": average(intervals, "coverage_pct"),
        "at_least_3m": {
            "n": sum(row["n"] for row in storms),
            "mae_m": average(storms, "mae_m"),
            "persistence_mae_m": average(storms, "persistence_mae_m"),
        },
    }
