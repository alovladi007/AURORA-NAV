"""Numerical, artifact, and leakage checks for the CPU research model."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.ocean_ai import train
from app.ocean_ai.catalog import DATA, sha256
from app.ocean_ai.language import Decoder, Shape, Tokenizer, load_model
from app.ocean_ai.split import datasets, normalized, shingles


def test_causal_mask_and_derivatives():
    model = Decoder.initialize(
        Shape(width=8, layers=2, heads=2, context=4), 16, np.random.default_rng(10)
    )
    model.params = {k: v.astype(np.float64) for k, v in model.params.items()}
    x = np.array([[1, 5, 3, 7], [1, 1, 3, 8]])
    y = np.array([[5, 3, 7, 2], [1, 3, 8, 0]])
    future = x.copy()
    future[:, 2:] = 9
    a, _ = model.forward(x)
    b, _ = model.forward(future)
    np.testing.assert_allclose(a[:, :2], b[:, :2], atol=1e-10)
    loss, n, gradients = model.loss(x, y, training=True)
    assert np.isfinite(loss) and n == 7
    for key, matrix in model.params.items():
        location = np.unravel_index(np.abs(gradients[key]).argmax(), matrix.shape)
        epsilon = 1e-6
        matrix[location] += epsilon
        plus = model.loss(x, y)[0] / n
        matrix[location] -= epsilon * 2
        minus = model.loss(x, y)[0] / n
        matrix[location] += epsilon
        assert gradients[key][location] == pytest.approx(
            (plus - minus) / (2 * epsilon), abs=1e-7, rel=1e-6
        )


def test_split_isolation_and_test_perplexity():
    model, tokenizer, report = load_model()
    assert sum(w.size for w in model.params.values()) == report["parameters"]
    partitions = datasets()
    seen = set()
    for name, texts in partitions.items():
        assert sha256(json.dumps(texts).encode()) == report["split_sha256"][name]
        tokens = {s for t in texts for s in shingles(normalized(t))}
        assert not (seen & tokens), name
        seen.update(tokens)
    assert Tokenizer.fit(partitions["train"]).vocab == tokenizer.vocab
    test = train.blocks(partitions["test"], tokenizer, model.shape.context)
    assert np.count_nonzero(test[:, 1:]) == report["test_tokens"]
    actual = train.evaluate(model, test, report["batch_size"])
    assert actual == pytest.approx(report["test_perplexity"], rel=1e-4)
    assert actual < report["test_baseline_perplexity"]


def test_content_mismatch_rejected(tmp_path):
    for name in ("manifest.json", "model.json"):
        (tmp_path / name).write_bytes((DATA / name).read_bytes())
    (tmp_path / "weights.npz").write_bytes(b"truncated")
    with pytest.raises(ValueError, match="artifact"):
        load_model(tmp_path)


def test_native_resume_is_deterministic(tmp_path, monkeypatch):
    tiny = {k: [v[0][:140]] for k, v in datasets().items()}
    monkeypatch.setattr(train, "datasets", lambda: tiny)
    args = SimpleNamespace(
        output=tmp_path / "run",
        width=8,
        heads=2,
        context=12,
        layers=1,
        epochs=2,
        vocab=128,
        seed=123,
        batch_size=2,
        rate=0.001,
        resume=False,
    )
    train.train(args)
    result = (args.output / "model.json").read_bytes()
    args.output = tmp_path / "resume"
    original = train.write_weights

    def interrupted(path, data):
        original(path, data)
        if path.name == "resume.npz":
            raise InterruptedError

    monkeypatch.setattr(train, "write_weights", interrupted)
    with pytest.raises(InterruptedError):
        train.train(args)
    monkeypatch.setattr(train, "write_weights", original)
    args.resume = True
    train.train(args)
    assert result == (args.output / "model.json").read_bytes()
    args.seed += 1
    with pytest.raises(ValueError, match="differ"):
        train.train(args)


def test_wide_artifact_and_identical_holdout():
    _, small_tokenizer, small = load_model()
    model, tokenizer, report = load_model(DATA / "wide")
    assert report["split_sha256"] == small["split_sha256"]
    assert tokenizer.vocab == small_tokenizer.vocab
    assert report["parameters"] == sum(w.size for w in model.params.values()) == 2_359_296
    assert model.shape.context == 128
    assert report["best_epoch"] == min(report["history"], key=lambda e: e["validation"])["epoch"]
    assert report["perplexity"] > small["perplexity"]
    inputs = train.blocks(datasets()["test"], tokenizer, model.shape.context)
    assert np.count_nonzero(inputs[:, 1:]) == report["test_tokens"] == small["test_tokens"]
    assert train.evaluate(model, inputs, 4) == pytest.approx(report["test_perplexity"], rel=1e-4)
