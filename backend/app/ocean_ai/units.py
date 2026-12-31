"""Fit unit classifiers on variable names alone, without definition or unit text.

Supports optional frozen Qwen embeddings from a local llama.cpp process. Only
the new output layer is trained. The base weights are never redistributed.
"""

import argparse
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np

from .catalog import CF, DATA, documents, sha256
from .split import SPLITS, group_key, split_name

QWEN = {
    "0.5": {
        "id": "Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        "revision": "9217f5db79a29953eb74d5343926648285ec7e67",
        "sha256": "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
        "width": 896,
    },
    "1.5": {
        "id": "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        "revision": "91cad51170dc346986eccefdc2dd33a9da36ead9",
        "sha256": "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
        "width": 1536,
    },
}
LAMBDAS = (0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0)
OUT = DATA / "units"


def clean(text):
    return " ".join(re.findall("[a-z0-9]+", text.casefold()))


@lru_cache(maxsize=1)
def examples():
    result = []
    for d in documents():
        if d.source != CF:
            continue
        prefix = f"Canonical units for {d.title} are "
        fields = [s[len(prefix) :].removesuffix(".") for s in d.paragraphs if s.startswith(prefix)]
        if len(fields) == 1 and fields[0]:
            result.append((d.title, fields[0], split_name(group_key(d)), d.url))
    return result


def words(text):
    tokens = clean(text).split()
    return set(tokens + [" ".join(pair) for pair in zip(tokens, tokens[1:])])


def lexical_names(names):
    counts = Counter(w for title in names for w in words(title))
    return sorted(k for k, n in counts.items() if n >= 2)


def features(names, vocabulary):
    mapping = {w: i for i, w in enumerate(vocabulary)}
    rows = np.zeros((len(names), len(mapping)), np.float32)
    for i, name in enumerate(names):
        for term in words(name):
            if term in mapping:
                rows[i, mapping[term]] = 1
    return rows


def normalized(values):
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    return values / np.maximum(norms, 1e-8)


def embed(names, variant, port, timeout=90.0):
    """Loopback only. Order by the returned request index and check every dimension."""
    if not 1 <= int(port) <= 65535 or not 1 <= len(names) <= 16:
        raise ValueError("Invalid local encoder settings")
    alias = f"geoantilles-{variant}b-mean"
    with httpx.Client(
        trust_env=False, follow_redirects=False, timeout=httpx.Timeout(timeout, connect=2)
    ) as client:
        with client.stream(
            "POST",
            f"http://127.0.0.1:{int(port)}/v1/embeddings",
            json={
                "input": [clean(name) for name in names],
                "model": alias,
                "encoding_format": "float",
            },
        ) as response:
            response.raise_for_status()
            raw = bytearray()
            for chunk in response.iter_bytes():
                if len(raw) + len(chunk) > 2_000_000:
                    raise ValueError("Unexpected response size")
                raw.extend(chunk)
    obj = json.loads(raw)
    if obj.get("model") != alias:
        raise ValueError("The running model alias differs from the configured encoder")
    rows = sorted(obj["data"], key=lambda r: r["index"])
    if [r["index"] for r in rows] != list(range(len(names))):
        raise ValueError("Invalid index order")
    z = np.asarray([r["embedding"] for r in rows], dtype=np.float32)
    if (
        z.shape != (len(names), QWEN[variant]["width"])
        or not np.all(np.isfinite(z))
        or np.any(np.linalg.norm(z, axis=1) < 1e-6)
    ):
        raise ValueError("Invalid embedding vectors")
    return normalized(z)


def collect(port, variant, directory):
    directory.mkdir(parents=True, exist_ok=True)
    names = [n for n, *_ in examples()]
    for j in range(0, len(names), 8):
        batch = names[j : j + 8]
        digest = sha256(json.dumps([QWEN[variant], batch]).encode())
        path = directory / f"{digest}.npz"
        if not path.exists():
            values = embed(batch, variant, port)
            temporary = path.with_suffix(".part")
            with temporary.open("wb") as stream:
                np.savez(stream, values=values, digest=digest)
            temporary.replace(path)
        with np.load(path, allow_pickle=False) as z:
            values = z["values"]
            if (
                str(z["digest"]) != digest
                or values.shape != (len(batch), QWEN[variant]["width"])
                or not np.isfinite(values).all()
            ):
                raise ValueError("Corrupt embedding cache")
            yield values
        if j % 80 == 0 or j + 8 >= len(names):
            print(f"Encoded {min(j + 8, len(names))} of {len(names)} CF names", flush=True)


def counts(labels, predictions, classes):
    """Give every distinct reference unit equal weight, including unseen units."""
    truth = np.asarray(labels)
    guesses = np.asarray(classes)[predictions]
    hits = truth == guesses[:, 0]
    covered = np.any(truth[:, None] == guesses, axis=1)
    recalls = [hits[truth == name].mean() for name in sorted(set(truth))]
    return dict(
        examples=len(truth),
        top1=int(hits.sum()),
        top3=int(covered.sum()),
        accuracy=float(hits.mean()),
        top3_accuracy=float(covered.mean()),
        macro_recall=float(np.mean(recalls)),
        unseen_labels=int((~np.isin(truth, classes)).sum()),
    )


def rank(scores):
    return np.argsort(-scores, axis=1, kind="stable")[:, :3]


def train(values, labels, partitions, classes):
    """Least-squares output layer with L2 regularization chosen on validation only."""
    tr, va, te = [partitions == s for s in SPLITS]
    center = values[tr].mean(axis=0)
    x = normalized(values - center).astype(np.float64)
    index = {label: i for i, label in enumerate(classes)}
    y = np.eye(len(classes))[[index[unit] for unit in labels[tr]]]
    bias = y.mean(axis=0)
    gram = x[tr] @ x[tr].T
    best = -1
    sweep = []
    for reg in LAMBDAS:
        alpha = np.linalg.solve(gram + np.eye(len(gram)) * reg, y - bias)
        candidate = (x[tr].T @ alpha).astype(np.float32)
        preds = rank(x[va] @ candidate + bias)
        score = counts(labels[va], preds, classes)
        sweep.append(dict(reg=reg, **score))
        if score["top1"] > best:
            best = score["top1"]
            selected = reg
            weights = candidate
    test = rank(x[te] @ weights + bias)
    result = dict(
        parameters=int(weights.size + len(bias)),
        reg=selected,
        validation=sweep,
        test=counts(labels[te], test, classes),
    )
    return result, dict(center=center, weights=weights, bias=bias), test


def fit(directory, variant=None, port=None, cache=None):
    rows = examples()
    names, labels, splits, _ = map(np.asarray, zip(*rows))
    train_mask = splits == "train"
    classes = sorted(set(labels[train_mask].tolist()))
    vocab = lexical_names(names[train_mask])
    baseline = features(names, vocab)
    test_mask = splits == "test"
    test_rows = [
        dict(name=n, unit=label, url=url) for n, label, split, url in rows if split == "test"
    ]
    majority = Counter(labels[train_mask]).most_common(1)[0][0]
    meta = {
        "source": CF,
        "corpus_sha256": sha256((DATA / "corpus.jsonl").read_bytes()),
        "labels": classes,
        "vocabulary": vocab,
        "records": len(rows),
        "distinct_units": len(set(labels)),
        "splits": dict(Counter(splits.tolist())),
        "majority": {"unit": str(majority), "correct": int((labels[test_mask] == majority).sum())},
        "models": {},
        "held_out": test_rows,
    }
    arrays = {}
    representations = {"lexical": baseline}
    if variant is not None:
        if cache is None or port is None:
            raise ValueError("Supply a verified encoder and embedding cache")
        dense = np.concatenate(list(collect(port, variant, cache)))
        representations["qwen"] = dense
        meta["encoder"] = dict(
            **QWEN[variant],
            variant=variant,
            pooling="mean",
            training_features_sha256=sha256(dense[train_mask].tobytes()),
        )
    for label, vectors in representations.items():
        metrics, params, top = train(vectors, labels, splits, classes)
        meta["models"][label] = metrics
        print(label, metrics["test"], flush=True)
        for key, value in params.items():
            arrays[label + "_" + key] = value
        for example, pred in zip(test_rows, top, strict=True):
            example[label] = [classes[k] for k in pred]
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "head.npz"
    np.savez_compressed(path, **arrays)
    meta["weights_sha256"] = sha256(path.read_bytes())
    (directory / "report.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=QWEN)
    ap.add_argument("--port", type=int)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    fit(args.output, args.variant, args.port, args.cache)
