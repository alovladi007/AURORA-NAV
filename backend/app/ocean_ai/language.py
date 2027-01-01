"""Small CPU causal Transformer. No pickle, downloaded model code or external service."""

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from .catalog import DATA, sha256

PAD, BOS, EOS = 0, 1, 2
SPECIAL = ("<pad>", "<start>", "<end>", "<spell>", "</spell>")


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]+|[0-9]+|[^a-z0-9\s_]", text)


class Tokenizer:
    """Train-only word list, with delimited character fallback for rare and unseen words."""

    def __init__(self, vocabulary: list[str]):
        self.vocab = vocabulary
        self.index = {token: idx for idx, token in enumerate(vocabulary)}

    @classmethod
    def fit(cls, texts, size=1280):
        frequent = Counter(term for text in texts for term in words(text) if len(term) > 1)
        base = [*SPECIAL, *(chr(c) for c in range(33, 127))]
        return cls(base + [term for term, _ in frequent.most_common(size - len(base))])

    def encode(self, text: str) -> list[int]:
        tokens = []
        for term in words(text):
            if term in self.index:
                tokens.append(self.index[term])
            else:
                tokens.extend([3, *(self.index[letter] for letter in term), 4])
        return tokens


def softmax(scores: np.ndarray) -> np.ndarray:
    output = np.exp(scores - scores.max(axis=-1, keepdims=True))
    return output / output.sum(axis=-1, keepdims=True)


def norm(x):
    centered = x - x.mean(axis=-1, keepdims=True)
    precision = 1 / np.sqrt((centered**2).mean(axis=-1, keepdims=True) + 1e-5)
    return centered * precision, precision


def norm_backward(dx, x_norm, precision):
    return (
        dx - dx.mean(axis=-1, keepdims=True) - x_norm * (dx * x_norm).mean(axis=-1, keepdims=True)
    ) * precision


def linear_gradient(x, dx):
    return x.reshape(-1, x.shape[-1]).T @ dx.reshape(-1, dx.shape[-1])


@dataclass(frozen=True)
class Shape:
    width: int = 64
    layers: int = 2
    heads: int = 4
    context: int = 64


class Decoder:
    """Pre-normalized causal multi-head attention with a two-layer ReLU MLP."""

    def __init__(self, shape: Shape, params: dict[str, np.ndarray]):
        self.shape = shape
        self.params = params

    @classmethod
    def initialize(cls, shape: Shape, vocab_size: int, rng):
        width = shape.width
        assert width % shape.heads == 0

        def matrix(inputs, outputs, scale=None):
            std = scale if scale is not None else inputs**-0.5
            return rng.normal(0.0, std, (inputs, outputs)).astype(np.float32)

        params = {
            "token": matrix(vocab_size, width, 0.1),
            "position": matrix(shape.context, width, 0.02),
            "out": matrix(width, vocab_size),
        }
        for i in range(shape.layers):
            params[f"qkv{i}"] = matrix(width, 3 * width)
            params[f"attn{i}"] = matrix(width, width, (2 * width * shape.layers) ** -0.5)
            params[f"up{i}"] = matrix(width, width * 3)
            params[f"down{i}"] = matrix(3 * width, width, (6 * width * shape.layers) ** -0.5)
        return cls(shape, params)

    def forward(self, tokens):
        weights = self.params
        batch, length = tokens.shape
        n, d = self.shape.heads, self.shape.width // self.shape.heads
        future = np.triu(np.ones((length, length), dtype=bool), k=1)
        hidden = weights["token"][tokens] + weights["position"][:length]
        states = []
        for i in range(self.shape.layers):
            x, xp = norm(hidden)
            projections = x @ weights[f"qkv{i}"]
            q, k, v = projections.reshape(batch, length, 3, n, d).transpose(2, 0, 3, 1, 4)
            logits = q @ k.swapaxes(-2, -1) * (d**-0.5)
            logits[..., future] = -np.inf
            attention = softmax(logits)
            mixed = (attention @ v).transpose(0, 2, 1, 3).reshape(batch, length, n * d)
            residual = hidden + mixed @ weights[f"attn{i}"]
            h, hp = norm(residual)
            up = np.maximum(h @ weights[f"up{i}"], 0)
            hidden = residual + up @ weights[f"down{i}"]
            states.append((x, xp, q, k, v, attention, mixed, h, hp, up))
        y, yp = norm(hidden)
        return y, (tokens, y, yp, states)

    def backward(self, tape, delta):
        """Reverse-mode derivatives of forward and its output projection."""
        weights = self.params
        tokens, y, yp, states = tape
        batch, length = tokens.shape
        n, d = self.shape.heads, self.shape.width // self.shape.heads
        grad = {"out": linear_gradient(y, delta)}
        dh = norm_backward(delta @ weights["out"].T, y, yp)
        for i in reversed(range(self.shape.layers)):
            x, xp, q, k, v, attention, mixed, h, hp, up = states[i]
            grad[f"down{i}"] = linear_gradient(up, dh)
            dup = (dh @ weights[f"down{i}"].T) * (up > 0)
            grad[f"up{i}"] = linear_gradient(h, dup)
            dr = dh + norm_backward(dup @ weights[f"up{i}"].T, h, hp)
            grad[f"attn{i}"] = linear_gradient(mixed, dr)
            dm = (dr @ weights[f"attn{i}"].T).reshape(batch, length, n, d).transpose(0, 2, 1, 3)
            dv = attention.swapaxes(-2, -1) @ dm
            da = dm @ v.swapaxes(-2, -1)
            ds = attention * (da - (da * attention).sum(axis=-1, keepdims=True)) * (d**-0.5)
            dq = ds @ k
            dk = ds.swapaxes(-2, -1) @ q
            dqkv = np.stack((dq, dk, dv), axis=1).transpose(0, 3, 1, 2, 4)
            dqkv = dqkv.reshape(batch, length, 3 * n * d)
            grad[f"qkv{i}"] = linear_gradient(x, dqkv)
            dh = dr + norm_backward(dqkv @ weights[f"qkv{i}"].T, x, xp)
        grad["token"] = np.zeros_like(weights["token"])
        np.add.at(grad["token"], tokens, dh)
        grad["position"] = np.zeros_like(weights["position"])
        grad["position"][:length] = dh.sum(axis=0)
        return grad

    def loss(self, inputs, targets, training=False):
        # Sequences are right-padded. A causal mask means valid positions never see padding.
        hidden, tape = self.forward(inputs)
        probabilities = softmax(hidden @ self.params["out"])
        valid = targets != PAD
        count = int(valid.sum())
        indices = np.indices(targets.shape)
        selection = (indices[0], indices[1], targets)
        nll = float(-np.log(probabilities[selection][valid].clip(min=1e-30)).sum())
        if not training:
            return nll, count
        probabilities[selection] -= 1
        probabilities *= valid[..., None] / count
        return nll, count, self.backward(tape, probabilities)

    def predict(self, encoded):
        inputs = np.array([[BOS, *encoded]], dtype=np.int32)[:, -self.shape.context :]
        hidden, _ = self.forward(inputs)
        return softmax(hidden[0, -1] @ self.params["out"])


@lru_cache(maxsize=2)
def load_model(directory: Path = DATA):
    report = json.loads((directory / "model.json").read_text(encoding="utf-8"))
    path = directory / "weights.npz"
    if sha256(path.read_bytes()) != report["weights_sha256"]:
        raise ValueError("Unexpected ocean model artifact.")
    corpus = DATA if directory == DATA / "wide" else directory
    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    if manifest["corpus_sha256"] != report["corpus_sha256"]:
        raise ValueError("Ocean model and text snapshot are inconsistent.")
    with np.load(path, allow_pickle=False) as weights:
        model = Decoder(Shape(**report["shape"]), dict(weights))
    return model, Tokenizer(report["vocabulary"]), report
