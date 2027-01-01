"""Train a compact decoder from scratch on the public corpus using only NumPy."""

import argparse
import json
import math
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .catalog import DATA, documents, sha256
from .language import BOS, EOS, PAD, Decoder, Shape, Tokenizer
from .split import datasets


def blocks(texts, tokenizer, context):
    """Each target, including EOS, appears once. No block crosses a document boundary."""
    rows = []
    for text in texts:
        tokens = [BOS, *tokenizer.encode(text), EOS]
        for start in range(0, len(tokens) - 1, context):
            row = tokens[start : start + context + 1]
            rows.append(row + [PAD] * (context + 1 - len(row)))
    return np.asarray(rows, dtype=np.int32)


def evaluate(model, rows, batch_size):
    total = count = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        loss, n = model.loss(batch[:, :-1], batch[:, 1:])
        total += loss
        count += n
    return math.exp(total / count)


def unigram(train, evaluation, vocab):
    counts = np.bincount(train[:, 1:].ravel(), minlength=vocab) + 1.0
    counts[PAD] = 0.0
    targets = evaluation[:, 1:]
    return math.exp(-np.log(counts[targets[targets != PAD]] / counts.sum()).mean())


def step(params, gradients, momentum, velocity, iteration, rate):
    """Global gradient norm clipping and Adam with decoupled weight decay."""
    norm = math.sqrt(sum(float(np.sum(g**2)) for g in gradients.values()))
    if not math.isfinite(norm):
        raise ValueError("Non-finite gradients. Previous checkpoint preserved.")
    for key, weight in params.items():
        g = gradients[key] / max(1.0, norm)
        m, v = momentum[key], velocity[key]
        m *= 0.9
        m += 0.1 * g
        v *= 0.99
        v += 0.01 * g**2
        weight *= 1 - rate * 0.01
        weight -= rate * (m / (1 - 0.9**iteration)) / (np.sqrt(v / (1 - 0.99**iteration)) + 1e-8)


def write_weights(path, weights):
    tmp = path.with_suffix(".tmp.npz")
    np.savez(tmp, **weights)
    tmp.replace(path)


def train(args):
    output = args.output
    if output.exists() and not args.resume:
        raise ValueError("Choose a new directory, or pass --resume for a matching run.")
    output.mkdir(parents=True, exist_ok=True)
    shape = Shape(args.width, args.layers, args.heads, args.context)
    splits = datasets()
    tokenizer = Tokenizer.fit(splits["train"], args.vocab)
    matrices = {key: blocks(texts, tokenizer, shape.context) for key, texts in splits.items()}
    train_rows = matrices["train"]
    config = {
        "corpus_sha256": sha256((DATA / "corpus.jsonl").read_bytes()),
        "shape": asdict(shape),
        "seed": args.seed,
        "vocabulary": tokenizer.vocab,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.rate,
        "split_sha256": {key: sha256(json.dumps(texts).encode()) for key, texts in splits.items()},
    }
    model = Decoder.initialize(shape, len(tokenizer.vocab), np.random.default_rng(args.seed))
    momentum = {key: np.zeros_like(w) for key, w in model.params.items()}
    velocity = {key: np.zeros_like(w) for key, w in model.params.items()}
    progress = []
    checkpoint = output / "resume.npz"
    if args.resume:
        with np.load(checkpoint, allow_pickle=False) as state:
            if json.loads(str(state["config"])) != config:
                raise ValueError("Training inputs differ from checkpoint.")
            progress = json.loads(str(state["progress"]))
            for key in model.params:
                model.params[key] = state[key]
                momentum[key] = state["m_" + key]
                velocity[key] = state["v_" + key]
    steps = math.ceil(len(train_rows) / args.batch_size)
    iteration = len(progress) * steps
    best = min((p["validation"] for p in progress), default=math.inf)
    for epoch in range(len(progress), args.epochs):
        shuffle = np.random.default_rng(args.seed + epoch).permutation(len(train_rows))
        total = count = 0
        for start in range(0, len(train_rows), args.batch_size):
            batch = train_rows[shuffle[start : start + args.batch_size]]
            loss, n, grads = model.loss(batch[:, :-1], batch[:, 1:], training=True)
            total += loss
            count += n
            iteration += 1
            warmup = min(1.0, iteration / 100)
            factor = 0.55 + 0.45 * math.cos(math.pi * iteration / (steps * args.epochs))
            step(model.params, grads, momentum, velocity, iteration, args.rate * warmup * factor)
        validation = evaluate(model, matrices["validation"], args.batch_size)
        if validation < best:
            best = validation
            write_weights(output / "weights.npz", model.params)
        progress.append(
            {"epoch": epoch + 1, "train": math.exp(total / count), "validation": validation}
        )
        write_weights(
            checkpoint,
            {
                "config": json.dumps(config),
                "progress": json.dumps(progress),
                **model.params,
                **{"m_" + k: v for k, v in momentum.items()},
                **{"v_" + k: v for k, v in velocity.items()},
            },
        )
        print(progress[-1], flush=True)

    with np.load(output / "weights.npz", allow_pickle=False) as weights:
        model = Decoder(shape, dict(weights))
    report = {
        **config,
        "name": "GeoAntilles Ocean Transformer",
        "parameters": sum(w.size for w in model.params.values()),
        "corpus_tokens": sum(
            len(tokenizer.encode(" ".join(doc.paragraphs))) for doc in documents()
        ),
        **{k + "_tokens": int(np.count_nonzero(m[:, 1:])) for k, m in matrices.items()},
        "perplexity": best,
        "baseline_perplexity": unigram(train_rows, matrices["validation"], len(tokenizer.vocab)),
        "test_perplexity": evaluate(model, matrices["test"], args.batch_size),
        "test_baseline_perplexity": unigram(train_rows, matrices["test"], len(tokenizer.vocab)),
        "best_epoch": min(progress, key=lambda r: r["validation"])["epoch"],
        "history": progress,
        "weights_sha256": sha256((output / "weights.npz").read_bytes()),
    }
    (output / "model.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print({k: v for k, v in report.items() if k not in {"history", "vocabulary"}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--layers", type=int, default=2)
    parser.add_argument("--context", type=int, default=64)
    parser.add_argument("--heads", type=int, default=4)
    parser.add_argument("--vocab", type=int, default=1280)
    parser.add_argument("--seed", type=int, default=1717)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--rate", type=float, default=0.003)
    options = parser.parse_args()
    if (
        min(
            options.width,
            options.layers,
            options.heads,
            options.context,
            options.batch_size,
            options.epochs,
            options.rate,
        )
        <= 0
        or not math.isfinite(options.rate)
        or options.width % options.heads
        or options.seed < 0
        or options.vocab <= 99
    ):
        parser.error("Check dimensions, vocabulary size, seed, and optimization parameters.")
    train(options)
