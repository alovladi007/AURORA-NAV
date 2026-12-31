"""Shared time masks and pooled uncertainty for historical six-hour comparisons."""

import numpy as np

from .core import BINS, LEAD


def shared_mask(values, neural, ridge):
    """Compare every method on exactly the same timestamps."""
    if values.ndim != 2 or neural.shape != ridge.shape or neural.shape != (len(values), 4):
        raise ValueError("Expected one prediction row per hour")
    ok = np.isfinite(values[:, 0])
    ok &= np.isfinite(neural[:, :2]).all(axis=1) & np.isfinite(ridge[:, :2]).all(axis=1)
    if not np.allclose(neural[ok, 1], ridge[ok, 1], atol=1e-5, rtol=0):
        raise ValueError("Mismatched forecast origins")
    return ok


def paired(values, neural, ridge):
    mask = shared_mask(values, neural, ridge)
    t = np.flatnonzero(mask)
    y = values[t, 0]
    if (t < LEAD).any() or not np.allclose(neural[t, 1], values[t - LEAD, 0], atol=1e-5, rtol=0):
        raise ValueError("Persistence is not aligned with the lead")
    median, base, lo, hi = neural[t].T
    if not np.isfinite([lo, hi]).all() or (lo > median).any() or (median > hi).any():
        raise ValueError("Invalid prediction interval")
    # All stations use the same UTC index. Bootstrap calendar weeks jointly,
    # retaining the spatial coincidence of weather across different buoys.
    return np.column_stack(
        (
            t,
            y,
            base,
            np.abs(y - median),
            np.abs(y - ridge[t, 0]),
            np.abs(y - base),
            (lo <= y) & (y <= hi),
            hi - lo,
        )
    )


def interval(utc_hours, gains, *, seed=4427, repeats=4096):
    """Resample aligned seven-day time blocks and reweight by their observation counts."""
    labels, ids, sizes = np.unique(
        utc_hours.astype(int) // 168, return_inverse=True, return_counts=True
    )
    if len(labels) < 8:
        return None
    sums = np.bincount(ids, weights=gains)
    draws = np.random.default_rng(seed).integers(len(labels), size=(repeats, len(labels)))
    estimates = sums[draws].sum(axis=1) / sizes[draws].sum(axis=1)
    return np.quantile(estimates, [0.025, 0.975]).round(6).tolist()


def summarize(rows):
    if not len(rows):
        return None
    t, y, base, model, ridge, persistence, coverage, width = rows.T
    result = {
        "n": len(t),
        "weeks": int(len(np.unique(t.astype(int) // 168))),
        "beyond_change_limit": int((np.abs(y - base) > BINS[-1] + 1e-5).sum()),
        "transformer_mae_m": round(float(model.mean()), 6),
        "coverage_pct": round(float(coverage.mean() * 100), 3),
        "interval_width_m": round(float(width.mean()), 6),
    }
    for name, errors in (("ridge", ridge), ("persistence", persistence)):
        gains = errors - model
        result[name] = {
            "mae_m": round(float(errors.mean()), 6),
            "mean_gain_m": round(float(gains.mean()), 6),
            "gain_ci95_m": interval(t, gains),
        }
    return result


def compare(stations):
    samples = np.concatenate(list(stations.values()))
    return {
        "pooled": summarize(samples),
        "at_least_3m": summarize(samples[samples[:, 1] >= 3]),
        "by_station": {key: summarize(row) for key, row in stations.items()},
    }
