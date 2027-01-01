"""Small deterministic mathematical and leakage checks. No long training run required."""

import numpy as np
import pytest

from app.wave_model.compare import compare, interval, paired, shared_mask
from app.wave_model.core import (
    BINS,
    HOURS,
    LEAD,
    PREFIX,
    VOCAB,
    distribution,
    encode,
    infer,
    initialize,
    quantile,
    train_step,
    windows,
)


def sequence(n=96):
    t = np.arange(n)
    return np.column_stack([1.4 + np.sin(t / 9), 5 + t % 4, 22 + t / 1000, 5 + t % 5, 1000 + t % 3])


@pytest.mark.parametrize("length", [0, 1, 8, 14, 15, 24, 32, 37, 38, 39, 60, 8760, 8784])
def test_utc_coverage_and_no_duplicate_scoring(length):
    x, y, t = windows(sequence(length))
    assert x.shape == (len(y), HOURS * 2)
    np.testing.assert_array_equal(t[y >= 0], np.arange(PREFIX + LEAD, length))
    assert np.all(y[t >= length] == -1)


@pytest.mark.parametrize("phase", range(HOURS - PREFIX))
def test_phase_alignment_and_missing_masks(phase):
    values = sequence(361)
    values[57, 0] = np.nan
    values[96, 1:] = np.nan
    x, y, targets = windows(values, phase=phase)
    assert x.min() >= 0 and x.max() < VOCAB
    hours = targets[y >= 0]
    assert not {57, 57 + LEAD}.intersection(hours)
    assert 96 in hours and 96 + LEAD in hours
    assert len(np.unique(hours)) == len(hours)
    delta = values[hours, 0] - values[hours - LEAD, 0]
    np.testing.assert_allclose(BINS[y[y >= 0]], delta, atol=0.02501)


def test_bins_cap_large_changes_and_keep_missing_values_distinct():
    values = sequence(50)
    values[8:10, 0] = [0, 12]
    values[14:16, 0] = [12, 0]
    values[19] = np.nan
    _, y, t = windows(values)
    assert y[t == 14].item() == len(BINS) - 1
    assert y[t == 15].item() == 0
    tokens = encode(values)
    assert tokens[19, 1] != tokens[8, 1] and tokens[19, 1] != tokens[9, 1]
    with pytest.raises(ValueError):
        windows(values, phase=24)


def test_causality_even_if_future_fields_disappear():
    model = initialize(72)
    values = sequence(100)
    expected = infer(model, values)
    assert np.isnan(expected[:14]).all()
    assert np.isfinite(expected[14:]).all()
    for origin in [8, 9, 15, 31, 32, 71, 87]:
        truncated = values.copy()
        truncated[origin + 1 :] = np.nan
        estimates = infer(model, truncated)
        np.testing.assert_allclose(
            estimates[: origin + LEAD + 1], expected[: origin + LEAD + 1], atol=1e-6
        )
        assert np.isnan(estimates[origin + LEAD + 1 :]).all()
        np.testing.assert_allclose(
            infer(model, values[: origin + LEAD + 1])[-1], expected[origin + LEAD], atol=1e-6
        )


def test_manual_gradient_and_mask():
    model = initialize(71)
    values = sequence(30)
    values[17] = np.nan
    x, y, _ = windows(values)
    _, n, grad = train_step(model, x, y)
    assert n == (y >= 0).sum()
    np.testing.assert_allclose(distribution(model, x).sum(-1), 1, atol=1e-6)
    for key in ["out", "qkv0", "position", "token"]:
        index = np.unravel_index(np.argmax(np.abs(grad[key])), grad[key].shape)
        initial = model.params[key][index]

        def loss(epsilon):
            model.params[key][index] = initial + epsilon
            return train_step(model, x, y)[0] / n

        numeric = (loss(0.001) - loss(-0.001)) / 0.002
        model.params[key][index] = initial
        np.testing.assert_allclose(grad[key][index], numeric, rtol=0.03, atol=0.001)
    with pytest.raises(ValueError):
        train_step(model, x, y * 0 - 1)


def test_interval_edges_and_monotonicity():
    cdf = np.eye(len(BINS))[[0, 30, -1]].cumsum(1)
    q = np.stack([quantile(cdf, level) for level in [0.05, 0.5, 0.95]])
    assert np.all(np.diff(q, axis=0) >= 0)
    np.testing.assert_allclose(q[1], [-2, -0.5, 2])
    assert q[0, 0] == -2 and q[-1, -1] == 2


def test_shared_comparison_matches_observed_and_origin_hour():
    data = sequence(2000)
    target = data[:, 0]
    base = np.roll(target, LEAD)
    neural = np.column_stack([target, base, target - 0.1, target + 0.1])
    neural[:14] = np.nan
    ridge = neural.copy()
    ridge[:, 0] += 0.2
    ridge[100:200] = np.nan
    data[1900, 0] = np.nan
    neural[1900 + LEAD] = np.nan
    rows = paired(data, neural, ridge)
    report = compare({"a": rows, "b": rows})
    result = report["pooled"]
    assert result["n"] == 2 * (2000 - 14 - 100 - 2)
    assert result["ridge"]["gain_ci95_m"] == [0.2, 0.2]
    assert result["weeks"] == 12 and report["at_least_3m"] is None
    assert interval(np.arange(100), np.zeros(100)) is None
    ridge[72, 1] += 1
    with pytest.raises(ValueError, match="origins"):
        shared_mask(data, neural, ridge)
    with pytest.raises(ValueError, match="lead"):
        paired(data, ridge, ridge)
