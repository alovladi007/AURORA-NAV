"""Reproduce the held-out language scores and the offline source lookup checks."""

import json
import math
from collections import Counter

import numpy as np

from .catalog import DATA, sha256
from .evidence import index
from .language import PAD, load_model
from .split import datasets
from .train import blocks, evaluate, unigram


def ngrams(train, test, vocab_size, strength=5.0):
    """Fixed-strength interpolated bigram and trigram controls on the same target positions."""
    first = np.bincount(train[:, 1:].ravel(), minlength=vocab_size) + 1.0
    first[PAD] = 0
    first /= first.sum()
    bigram, trigram = Counter(), Counter()
    singles, pairs = Counter(), Counter()
    for row in train:
        a = -1
        for b, c in zip(row, row[1:]):
            if c == PAD:
                break
            singles[b] += 1
            bigram[b, c] += 1
            pairs[a, b] += 1
            trigram[a, b, c] += 1
            a = b
    bi = tri = n = 0
    for row in test:
        a = -1
        for b, c in zip(row, row[1:]):
            if c == PAD:
                break
            p2 = (bigram[b, c] + strength * first[c]) / (singles[b] + strength)
            p3 = (trigram[a, b, c] + strength * p2) / (pairs[a, b] + strength)
            bi -= math.log(p2)
            tri -= math.log(p3)
            n += 1
            a = b
    return {"bigram": math.exp(bi / n), "trigram": math.exp(tri / n)}


def questions(engine, path):
    examples = json.loads(path.read_text(encoding="utf-8"))
    summary, failed = Counter(), []
    for question, target in examples:
        found = [c.document.id for c in engine.search(question)]
        if target is None:
            summary["unsupported"] += 1
            summary["abstentions"] += not found
            correct = not found
        else:
            summary["answerable"] += 1
            summary["top3"] += target in found
            correct = found[:1] == [target]
            summary["top1"] += correct
        if not correct:
            failed.append({"question": question, "target": target, "found": found})
    return {"sha256": sha256(path.read_bytes()), "summary": summary, "misses": failed}


def benchmark(directory=DATA):
    model, tokenizer, report = load_model(directory)
    splits = datasets()
    for key, texts in splits.items():
        if sha256(json.dumps(texts).encode()) != report["split_sha256"][key]:
            raise ValueError("Language partitions differ from the recorded run.")
    train = blocks(splits["train"], tokenizer, model.shape.context)
    test = blocks(splits["test"], tokenizer, model.shape.context)
    perplexity = evaluate(model, test, report["batch_size"])
    if not math.isclose(perplexity, report["test_perplexity"], rel_tol=1e-4):
        raise ValueError("Test perplexity differs from the supplied checkpoint.")
    engine = index()
    lookup = Counter()
    for doc in engine.records:
        hits = engine.search(doc.title)
        lookup["total"] += 1
        lookup["top1"] += bool(hits and hits[0].document.id == doc.id)
    return {
        "weights_sha256": report["weights_sha256"],
        "corpus_sha256": report["corpus_sha256"],
        "test_tokens": int(np.count_nonzero(test[:, 1:])),
        "test_perplexity": {
            "unigram": unigram(train, test, len(tokenizer.vocab)),
            **ngrams(train, test, len(tokenizer.vocab)),
            "transformer": perplexity,
        },
        "known_title_lookup": lookup,
        "developer_questions": questions(engine, DATA / "questions.json"),
        "additional_paraphrases": questions(engine, DATA / "paraphrases.json"),
    }


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2, ensure_ascii=False))
