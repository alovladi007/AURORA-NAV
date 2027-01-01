"""Measure a configured local selector separately from lexical fallback on bundled cases."""

import argparse
import json
from pathlib import Path

from . import local
from .api import Question, ask
from .catalog import DATA, sha256
from .evidence import index


def run(cache: Path, output: Path, retry_fallbacks=False):
    config = local.configuration()
    if not config:
        raise ValueError("Set a local model alias and port before running the comparison")
    cases = []
    for name in ["questions", "paraphrases"]:
        cases.extend(json.loads((DATA / (name + ".json")).read_text()))
    fingerprint = sha256(
        json.dumps([config[1], cases, sha256((DATA / "corpus.jsonl").read_bytes())]).encode()
    )
    cache.mkdir(exist_ok=True, parents=True)
    results = []
    for i, (question, expected) in enumerate(cases):
        path = cache / f"{fingerprint}-{i}.json"
        if not path.exists() or (
            retry_fallbacks and json.loads(path.read_text())["method"] == "extractive"
        ):
            hits = index().search(question, 3)
            ids = [h.document.id for h in hits]
            result = ask(Question(question=question, limit=3, use_llm=True))
            top = result.citations[0].id if result.citations else None
            method = result.mode if ids else "no_candidates"
            entry = dict(index=i, expected=expected, ranking=ids, top=top, method=method)
            tmp = path.with_suffix(".part")
            tmp.write_text(json.dumps(entry))
            tmp.replace(path)
            print(i, method, top, flush=True)
        results.append(json.loads(path.read_text()))
    supported = [r for r in results if r["expected"]]
    unsupported = [r for r in results if not r["expected"]]
    summary = {
        "model_alias": config[1],
        "inputs_sha256": fingerprint,
        "questions": len(results),
        "answerable": len(supported),
        "lexical_correct": sum(r["ranking"][:1] == [r["expected"]] for r in supported),
        "assisted_correct": sum(r["top"] == r["expected"] for r in supported),
        "selected": sum(r["method"] == "llm" for r in results),
        "declined": sum(r["method"] == "abstained" for r in results),
        "fallbacks": sum(r["method"] == "extractive" for r in results),
        "unsupported": len(unsupported),
        "unsupported_abstained": sum(r["top"] is None for r in unsupported),
        "without_candidates": sum(r["method"] == "no_candidates" for r in results),
    }
    output.write_text(json.dumps({"summary": summary, "results": results}, indent=2) + "\n")
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--retry-fallbacks", action="store_true")
    args = parser.parse_args()
    run(args.cache, args.output, args.retry_fallbacks)
