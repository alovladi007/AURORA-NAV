"""Compare a trusted local LoRA adapter with its frozen base on paired held-out prompts.

Validation is the default. Request the test partition only after fixing the
model, generation settings and evaluation protocol. No network access is needed.
"""

import argparse
import hashlib
import json
import random
from collections import Counter
from contextlib import closing
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory

from .finetune import (
    check_snapshot,
    connect,
    model_prompt,
    prompt_tokens,
    validated_dataset,
    write_json,
)
from .local import SELECTOR_TOKENS
from .prepare import file_digest
from .serve import LocalModel, selector_answer, verified_run


def sample(path, split, kind, total, limit, seed):
    """Uniform sampling without replacement in one ordered pass and constant space."""
    if split not in ("validation", "test") or kind not in ("qa", "selector"):
        raise ValueError("Choose a held-out partition and one task kind.")
    if total < 1 or (limit is not None and limit < 1):
        raise ValueError("Expected a nonempty evaluation set.")
    remaining, needed = total, min(limit or total, total)
    rng = random.Random(f"{seed}:{split}:{kind}")
    with closing(connect(path)) as db:
        # The prepared (split, kind, implicit rowid) index already has this order.
        cursor = db.execute(
            "SELECT rowid,messages FROM tasks WHERE split=? AND kind=? ORDER BY rowid",
            (split, kind),
        )
        for rowid, raw in cursor:
            if remaining <= 0:
                raise ValueError("Evaluation row count increased.")
            if needed and (remaining == needed or rng.randrange(remaining) < needed):
                yield rowid, raw
                needed -= 1
            remaining -= 1
    if remaining or needed:
        raise ValueError("Evaluation row count decreased.")


def ratio(numerator, denominator):
    return {
        "count": numerator,
        "total": denominator,
        "rate": numerator / denominator if denominator else None,
    }


def observe(counts, prediction, expected, choices):
    """All sampled rows stay in the denominator, including incomplete responses."""
    counts["total"] += 1
    if prediction.finish != "eos":
        counts[prediction.finish] += 1
    if choices:
        answer = selector_answer(prediction, choices)
        if answer is None and prediction.finish == "eos":
            counts["invalid"] += 1
        counts["unsupported"] += expected == "0"
        counts["abstained"] += answer == "0"
        counts["correct_abstention"] += answer == expected == "0"
    else:
        answer = prediction.text if prediction.finish == "eos" else None
        counts["empty"] += answer == ""
    correct = answer == expected
    counts["correct"] += correct
    return correct


def metrics(counts, kind):
    n = counts["total"]
    result = {
        "exact_match": ratio(counts["correct"], n),
        "token_limit": counts["limit"],
        "insufficient_context": counts["context"],
    }
    if kind == "selector":
        supported = n - counts["unsupported"]
        correct = counts["correct_abstention"]
        result.update(
            supported_exact=ratio(counts["correct"] - correct, supported),
            abstention_rate=ratio(counts["abstained"], n),
            abstention_recall=ratio(correct, counts["unsupported"]),
            abstention_precision=ratio(correct, counts["abstained"]),
            false_abstention=ratio(counts["abstained"] - correct, supported),
            invalid_selection=counts["invalid"],
        )
    else:
        result.update(empty_response=counts["empty"])
    return result


def selection_prompt(messages, hide_titles):
    """Measure the exact-title shortcut, optionally removing titles from both prompts."""
    prompt = model_prompt(messages[:2], hide_titles)
    request = json.loads(prompt[1]["content"])
    question, passages = request["question"], request["passages"]
    matches = [choice["number"] for choice in passages if choice["title"] == question]
    lookup = str(matches[0]) if len(matches) == 1 else "0"
    return prompt, len(passages), lookup


def compare(
    path, model, split, kind, total, *, limit=None, seed=1717, qa_tokens=256, hide_titles=False
):
    """Generate in pairs. Neither model sees the reference answer or its token length."""
    if qa_tokens <= 0:
        raise ValueError("Choose a positive QA generation budget.")
    base, adapter = Counter(), Counter()
    paired = {"both_correct": 0, "base_only": 0, "adapter_only": 0, "both_wrong": 0}
    selected = hashlib.sha256()
    title_hits = 0
    for rowid, raw in sample(path, split, kind, total, limit, seed):
        selected.update(f"{rowid} ".encode() + hashlib.sha256(raw.encode()).digest())
        messages = json.loads(raw)
        if kind == "selector":
            prompt, choices, lookup = selection_prompt(messages, hide_titles)
            prefix = prompt_tokens(prompt, model.tokenizer)
            budget = SELECTOR_TOKENS
        else:
            prefix = prompt_tokens(messages[:-1], model.tokenizer)
            choices = 0
            budget = min(qa_tokens, max(0, model.context - len(prefix)))
        before = model.generate(prefix, budget, base=True)
        after = model.generate(prefix, budget, base=False)
        answer = messages[-1]["content"].strip()
        if kind == "selector":
            title_hits += lookup == answer
        first = observe(base, before, answer, choices)
        second = observe(adapter, after, answer, choices)
        key = {
            (True, True): "both_correct",
            (True, False): "base_only",
            (False, True): "adapter_only",
            (False, False): "both_wrong",
        }[first, second]
        paired[key] += 1
    result = {
        "available": total,
        "evaluated": base["total"],
        "sample_sha256": selected.hexdigest(),
        "base": metrics(base, kind),
        "adapter": metrics(adapter, kind),
        "paired": paired,
        "exact_match_delta": (adapter["correct"] - base["correct"]) / base["total"],
    }
    if kind == "selector":
        result["exact_title_baseline"] = ratio(title_hits, base["total"])
    return result


def software_versions():
    return {
        name: metadata.version(name)
        for name in ("torch", "transformers", "peft", "accelerate", "tokenizers", "safetensors")
    }


def evaluate(
    base,
    run,
    data,
    *,
    split="validation",
    task=None,
    limit=None,
    seed=1717,
    qa_tokens=256,
    hide_titles=None,
):
    config, summary = verified_run(base, run)
    if not config.get("training_sha256"):
        raise ValueError("A pinned training database is required.")
    checked = validated_dataset(data, expected=config["training_sha256"])
    trained = config["settings"]["task"]
    task = task or trained
    if hide_titles is None:
        hide_titles = task != "qa" and config["settings"].get("hide_titles", False)
    if split not in ("validation", "test", "both") or task not in ("qa", "selector", "all"):
        raise ValueError("Invalid evaluation split or task.")
    if hide_titles and task == "qa":
        raise ValueError("Title removal applies to selector tasks.")
    if (limit is not None and limit <= 0) or qa_tokens < 1 or not 0 <= seed < 2**32:
        raise ValueError("Invalid sample size, token budget or seed.")
    splits = ("validation", "test") if split == "both" else (split,)
    kinds = ("selector", "qa") if task == "all" else (task,)
    available = {name: checked["partitions"][name] for name in ("validation", "test")}
    for name in splits:
        for kind in kinds:
            if available[name].get(kind, 0) == 0:
                raise ValueError(f"No {kind} examples in {name}.")
    context = config["settings"]["context"]
    model = LocalModel(base, run, context)
    report = {
        "format": 1,
        "run_sha256": file_digest(run / "run.json"),
        "adapter_sha256": summary["adapter_sha256"],
        "adapter_config_sha256": summary["adapter_config_sha256"],
        "database_sha256": checked["database_sha256"],
        "evaluator_sha256": file_digest(Path(__file__)),
        "versions": software_versions(),
        "trained_task": trained,
        "settings": {
            "split": split,
            "task": task,
            "limit_per_task": limit,
            "sampling_seed": seed,
            "hide_titles": hide_titles,
            "context": context,
            "qa_tokens": qa_tokens,
            "selector_tokens": SELECTOR_TOKENS,
            "decoding": "greedy",
            "device": model.device,
            "dtype": str(model.dtype),
        },
        "available": available,
        "results": {},
        "limitations": [
            "Constructed selector tasks may reveal the answer in a title. Distractors can be ambiguous.",
            "Case-sensitive QA exact match after outer whitespace trimming rejects valid paraphrases.",
            "A token-limit stop or insufficient context counts as incorrect, never as abstention.",
            "Template similarity and pretraining overlap can persist across partition boundaries.",
            "No live retrieval, citation faithfulness, task latency or scientific safety is measured.",
        ],
    }
    for name in splits:
        report["results"][name] = {}
        for kind in kinds:
            report["results"][name][kind] = compare(
                data,
                model,
                name,
                kind,
                available[name][kind],
                limit=limit,
                seed=seed,
                qa_tokens=qa_tokens,
                hide_titles=hide_titles,
            )
    check_snapshot(data, report["database_sha256"])
    return report


def report_path(base, run, output):
    """Reject destinations that would change the base or a checkpoint's file manifest."""
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh report path.")
    destination = output.resolve()
    if destination.is_relative_to(base.resolve()):
        raise ValueError("Keep evaluation reports outside the immutable base model directory.")
    run = run.resolve()
    for parent in destination.parents:
        if parent.name.startswith("checkpoint-") and (
            parent.parent == run or (parent / "integrity.json").is_file()
        ):
            raise ValueError("Keep evaluation reports outside training checkpoints.")
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", choices=("validation", "test", "both"), default="validation")
    parser.add_argument(
        "--task", choices=("qa", "selector", "all"), help="Default to the trained task."
    )
    parser.add_argument("--limit-per-task", type=int, help="Uniform sample cap per split and task.")
    parser.add_argument("--qa-tokens", type=int, default=256)
    parser.add_argument("--seed", type=int, default=1717)
    parser.add_argument(
        "--hide-titles",
        action=argparse.BooleanOptionalAction,
        help="Override the run's title handling for both models.",
    )
    args = parser.parse_args(argv)
    try:
        output = report_path(args.base, args.run, args.output)
    except ValueError as exc:
        parser.error(str(exc))
    report = evaluate(
        args.base,
        args.run,
        args.data,
        split=args.split,
        task=args.task,
        limit=args.limit_per_task,
        seed=args.seed,
        qa_tokens=args.qa_tokens,
        hide_titles=args.hide_titles,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    # Do not replace another evaluator's report if it finished while we generated.
    with TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory) / "report.json"
        write_json(stage, report)
        output.hardlink_to(stage)
    print(json.dumps(report["results"], indent=2))


if __name__ == "__main__":
    main()
