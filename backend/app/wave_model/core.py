"""Causal, probabilistic wave change model built on the ocean Transformer.

No station ID, date, future weather, or future wave measurements enter the
features at a prediction origin. A sequence never crosses calendar years.
"""

import numpy as np

from app.ocean_ai.language import Decoder, Shape, softmax

HOURS = 32
PREFIX = 8
LEAD = 6
WIDTH = 96
LAYERS = 3
RESOLUTION = 0.05
LIMIT = 40
BINS = np.arange(-LIMIT, LIMIT + 1) * RESOLUTION
VOCAB = 32 * 24 + 204
BATCH = 16


def initialize(seed):
    rng = np.random.default_rng(seed)
    decoder = Decoder.initialize(Shape(WIDTH, LAYERS, 4, HOURS * 2), VOCAB, rng)
    decoder.params["out"] = decoder.params["out"][:, : len(BINS)].copy()
    return decoder


def quantize(field, scale, maximum):
    """The final symbol in a partition represents an unavailable input."""
    return np.where(
        np.isfinite(field), np.clip(np.rint(field * scale), 0, maximum), maximum + 1
    ).astype(np.int16)


def encode(values):
    """Emit environment then significant wave height. This order defines the causal boundary."""
    wave, wind, _, period, _ = values.T
    weather = quantize(wind, 1, 30) * 24 + quantize(period, 1, 22) + 1
    surface = 32 * 24 + 1 + quantize(wave, 20, 200)
    return np.column_stack((weather, surface))


def windows(values, *, phase=0):
    """Overlapping prefixes supply context, never duplicate a scored target.

    A window comprises 32 archive hours. Training loss is measured only over
    the last 24 hours, and missing origin/target pairs carry zero weight.
    """
    if not 0 <= phase < HOURS - PREFIX:
        raise ValueError("Invalid phase")
    origins = np.arange(phase, len(values) - LEAD - HOURS + 1, HOURS - PREFIX)
    if not phase:
        # Include the final partial block, with invalid target hours masked below.
        origins = np.arange(0, len(values) - LEAD - PREFIX, HOURS - PREFIX)
    hours = origins[:, None] + np.arange(HOURS)
    source = encode(values)[np.minimum(hours, len(values) - 1)].reshape(len(origins), HOURS * 2)
    target = hours[:, PREFIX:] + LEAD
    valid = target < len(values)
    before = values[np.minimum(target - LEAD, len(values) - 1), 0]
    after = values[np.minimum(target, len(values) - 1), 0]
    valid &= np.isfinite(before) & np.isfinite(after)
    y = np.where(
        valid, np.clip(np.rint((after - before) / RESOLUTION), -LIMIT, LIMIT) + LIMIT, -1
    ).astype(np.int16)
    return source, y, target


def train_step(model, x, y):
    hidden, tape = model.forward(x)
    # Only wave positions (after their weather token) predict future changes.
    probs = softmax(hidden[:, 2 * PREFIX + 1 :: 2] @ model.params["out"])
    valid = y >= 0
    n = int(valid.sum())
    if not n:
        raise ValueError("No valid targets")
    target = (*np.nonzero(valid), y[valid])
    loss = float(-np.log(probs[target].clip(min=1e-30)).sum())
    probs[target] -= 1
    probs *= valid[..., None] / n
    delta = np.zeros((*x.shape, len(BINS)), dtype=probs.dtype)
    delta[:, 2 * PREFIX + 1 :: 2] = probs
    return loss, n, model.backward(tape, delta)


def distribution(model, x):
    hidden, _ = model.forward(x)
    return softmax(hidden[:, 2 * PREFIX + 1 :: 2] @ model.params["out"])


def quantile(cdf, q):
    """Interpolate within 5 cm bins. Underflow and overflow are censored."""
    pos = (cdf < q).sum(axis=-1).clip(0, len(BINS) - 1)
    high = cdf[np.arange(len(pos)), pos]
    low = np.where(pos == 0, 0, cdf[np.arange(len(pos)), pos - 1])
    fraction = np.clip((q - low) / np.maximum(high - low, 1e-12), 0, 1)
    return (BINS[pos] + RESOLUTION * (fraction - 0.5)).clip(BINS[0], BINS[-1])


def infer(model, values):
    """Input from the origin only. Results are aligned with target hour.

    Column order: median, unchanged height, 5th percentile, 95th percentile.
    A missing future observation never suppresses a prospective estimate.
    """
    output = np.full((len(values), 4), np.nan)
    x, _, targets = windows(values)
    for start in range(0, len(x), BATCH):
        block = x[start : start + BATCH]
        t = targets[start : start + BATCH].flatten()
        good = t < len(values)
        t = t[good]
        base = values[t - LEAD, 0]
        cdf = distribution(model, block).reshape(-1, len(BINS))[good].cumsum(axis=-1)
        output[t] = np.maximum(
            0,
            np.column_stack(
                [
                    base + quantile(cdf, 0.5),
                    base,
                    base + quantile(cdf, 0.05),
                    base + quantile(cdf, 0.95),
                ]
            ),
        )
    return output
