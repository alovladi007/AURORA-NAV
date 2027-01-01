"""Train and evaluate the shared six-hour wave model on the packaged NOAA archive.

Launch from backend with OPENBLAS_NUM_THREADS=1. Checkpoints record optimizer
moments, epoch, input fingerprint and seed, so interrupted experiments resume.
"""

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np

from app.buoys.archive import DATA, archived, decode
from app.buoys.forecast import evaluate, pooled, predict
from app.ocean_ai.train import step, write_weights

from .core import (
    BATCH,
    BINS,
    HOURS,
    LEAD,
    PREFIX,
    distribution,
    infer,
    initialize,
    train_step,
    windows,
)


def source_digest():
    h = hashlib.sha256()
    for file in sorted(DATA.glob("*.npz")):
        h.update(file.name.encode())
        h.update(file.read_bytes())
    return h.hexdigest()


def series(catalog, subset):
    for card in sorted(catalog["stations"], key=lambda s: s["id"]):
        for year in sorted(card["years"]):
            if subset(year):
                packed, _ = archived(DATA, card["id"], year)
                yield card["id"], year, decode(packed, year)


def batches(catalog, subset, phase):
    xs, ys = [], []
    for _, _, values in series(catalog, subset):
        x, y, _ = windows(values, phase=phase)
        valid = (y >= 0).any(axis=1)
        xs.append(x[valid])
        ys.append(y[valid])
    if not xs:
        raise ValueError("Missing archive split")
    return np.concatenate(xs), np.concatenate(ys)


def score(model, xy):
    x, y = xy
    count = total = 0
    for start in range(0, len(x), BATCH):
        pred = distribution(model, x[start : start + BATCH])
        target = y[start : start + BATCH]
        valid = target >= 0
        total -= float(np.log(pred[(*np.nonzero(valid), target[valid])].clip(min=1e-30)).sum())
        count += int(valid.sum())
    return total / count


def benchmark(model, catalog):
    """All three estimates compared on exactly the same valid target hours."""
    by_station = {}
    records = {}
    for station, year, values in series(catalog, lambda y: y == catalog["test_year"]):
        meta = json.loads((DATA / f"{station}.json").read_text())
        neural = infer(model, values)
        records[station] = neural.round(5).astype("<f4")
        if str(LEAD) not in meta["models"]:
            continue
        linear = predict(values, LEAD, meta["models"][str(LEAD)])
        shared = np.isfinite(neural[:, 0]) & np.isfinite(linear[:, 0]) & np.isfinite(values[:, 0])
        if not shared.any():
            continue
        observed = np.where(shared, values[:, 0], np.nan)
        by_station[station] = {
            "transformer": evaluate(observed, neural),
            "ridge": evaluate(observed, linear),
        }
    pooled_results = {
        kind: pooled([entry[kind] for entry in by_station.values()])
        for kind in ["transformer", "ridge"]
    }
    return by_station, pooled_results, records


def train(output, epochs, seed, resume):
    catalog = json.loads((DATA / "index.json").read_text())
    digest = source_digest()
    meta = dict(
        archive_sha256=digest,
        epochs=epochs,
        seed=seed,
        batch=BATCH,
        context_hours=HOURS,
        lead_hours=LEAD,
        train_through=catalog["train_through"],
        validation_year=catalog["calibration_year"],
        test_year=catalog["test_year"],
        bins_m=BINS.round(3).tolist(),
    )
    if not meta["train_through"] < meta["validation_year"] < meta["test_year"]:
        raise ValueError("Training, validation and test years must be disjoint")
    model = initialize(seed)
    m = {key: np.zeros_like(w) for key, w in model.params.items()}
    v = {key: np.zeros_like(w) for key, w in model.params.items()}
    output.mkdir(parents=True, exist_ok=resume)
    state = output / "resume.npz"
    history = []
    iteration = 0
    if resume:
        with np.load(state, allow_pickle=False) as z:
            if json.loads(str(z["config"])) != meta:
                raise ValueError("Incompatible experiment or archive")
            history = json.loads(str(z["history"]))
            iteration = int(z["iteration"])
            for key in model.params:
                model.params[key] = z[key]
                m[key] = z["m_" + key]
                v[key] = z["v_" + key]
    validation = batches(catalog, lambda y: y == meta["validation_year"], 0)
    best = min([row["validation_nll"] for row in history], default=math.inf)
    for epoch in range(len(history), epochs):
        if history and min(history, key=lambda h: h["validation_nll"])["epoch"] <= epoch - 4:
            break
        tic = time.monotonic()
        rng = np.random.default_rng(seed + epoch)
        x, y = batches(
            catalog, lambda yr: yr <= meta["train_through"], int(rng.integers(HOURS - PREFIX))
        )
        order = rng.permutation(len(x))
        total = count = 0
        print(
            f"epoch {epoch + 1} · {len(order)} windows · {(y >= 0).sum()} observed pairs",
            flush=True,
        )
        for start in range(0, len(order), BATCH):
            selection = order[start : start + BATCH]
            nll, n, gradient = train_step(model, x[selection], y[selection])
            total += nll
            count += n
            iteration += 1
            rate = (
                0.001
                * min(iteration / 300, 1)
                * (0.55 + 0.45 * math.cos(math.pi * (epoch + start / len(x)) / epochs))
            )
            step(model.params, gradient, m, v, iteration, rate)
            if iteration % 1000 == 0:
                print(
                    f"{iteration} steps · {count} pairs · {total / count:.4f} nats · {time.monotonic() - tic:.2f} s",
                    flush=True,
                )
        del x, y
        valid = score(model, validation)
        if valid < best:
            best = valid
            write_weights(output / "weights.npz", model.params)
        history.append(
            dict(epoch=epoch + 1, train_nll=total / count, validation_nll=valid, train_pairs=count)
        )
        print(history[-1], flush=True)
        write_weights(
            state,
            {
                "config": json.dumps(meta),
                "history": json.dumps(history),
                "iteration": iteration,
                **model.params,
                **{"m_" + k: t for k, t in m.items()},
                **{"v_" + k: t for k, t in v.items()},
            },
        )
    if source_digest() != digest:
        raise ValueError("The archive changed during fitting")
    with np.load(output / "weights.npz", allow_pickle=False) as weights:
        model.params = dict(weights)
    by_station, test, records = benchmark(model, catalog)
    np.savez_compressed(output / "predictions.npz", **records)
    report = {
        **meta,
        "parameters": sum(t.size for t in model.params.values()),
        "history": history,
        "best_epoch": min(history, key=lambda h: h["validation_nll"])["epoch"],
        "validation_pairs": int((validation[1] >= 0).sum()),
        "test": test,
        "stations": by_station,
        "hashes": {
            name: hashlib.sha256((output / name).read_bytes()).hexdigest()
            for name in ["predictions.npz", "weights.npz"]
        },
    }
    (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(test), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--epochs", type=int, default=18)
    parser.add_argument("--seed", type=int, default=519)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.epochs < 1 or args.seed < 0:
        parser.error("Use positive epochs and nonnegative seed")
    train(args.output, args.epochs, args.seed, args.resume)
