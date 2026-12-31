"""Adapt a local, trusted Qwen or Llama instruction checkpoint using low-rank adapters.

Data preparation and validation do not require ML extras. Model weights and
training records stay local throughout training.
"""

import argparse
import hashlib
import json
import os
import random
import sqlite3
from contextlib import closing
from importlib import metadata
from pathlib import Path

from .audit import audit
from .local import SELECTOR_TOKENS, selector_messages
from .prepare import SYSTEM, file_digest
from .split import SPLITS


def offline():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"


def check_snapshot(path, expected):
    # The published digest covers a standalone SQLite file, never a live WAL.
    path = path.resolve()
    for suffix in ("-wal", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("Use a closed, checkpointed SQLite snapshot without sidecar data.")
    if expected is not None and file_digest(path) != expected:
        raise ValueError("Training database digest mismatch.")


def connect(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return db


def selection(split, task):
    if split not in SPLITS or task not in ("all", "qa", "selector"):
        raise ValueError("Unknown training partition.")
    if task == "all":
        return "WHERE split = ?", (split,)
    return "WHERE split = ? AND kind = ?", (split, task)


def counts(path, task):
    with closing(connect(path)) as db:
        sizes = {}
        for split in SPLITS:
            clause, parameters = selection(split, task)
            sizes[split] = db.execute(
                "SELECT count(*) FROM tasks " + clause, parameters
            ).fetchone()[0]
        if min(sizes.values()) <= 0:
            raise ValueError("Populate all three partitions before training.")
        return sizes


def validate_chat(messages, roles, tokenizer=None):
    if not isinstance(messages, list) or len(messages) != len(roles):
        raise ValueError("Unexpected chat turn count.")
    markers = ("<|", *getattr(tokenizer, "all_special_tokens", ()))
    for message, role in zip(messages, roles, strict=True):
        if not isinstance(message, dict) or set(message) != {"role", "content"}:
            raise ValueError("Invalid chat message.")
        text = message["content"]
        if message["role"] != role or not isinstance(text, str) or not text.strip():
            raise ValueError("Invalid chat role or empty message.")
        if any(marker and marker in text for marker in markers):
            raise ValueError("Chat control token found in the data.")


def _question_digest(question):
    return hashlib.sha256(" ".join(question.casefold().split()).encode()).digest()


def _evidence_digest(question, answer):
    return hashlib.sha256(json.dumps([question, answer]).encode()).digest()


def validated_dataset(path, expected=None):
    """Check the split graph and bind the serialized chat text to actual records."""
    check_snapshot(path, expected)
    report = audit(path)
    # Only the small, built-in reference set generates selector tasks. Keep its
    # evidence fingerprints in memory, then stream all external QA just once.
    expected_evidence = {}
    with closing(connect(path)) as db:
        for split in SPLITS:
            cursor = db.execute(
                """SELECT t.messages,t.candidate_ids,r.question_digest
                   FROM tasks t JOIN records r ON r.id=t.record_id
                   WHERE t.split=? AND t.kind='selector'""",
                (split,),
            )
            for raw, ids, digest in cursor:
                messages = json.loads(raw)
                validate_chat(messages, ("system", "user", "assistant"))
                request = json.loads(messages[1]["content"])
                question, passages = request["question"], request["passages"]
                if (
                    _question_digest(question) != digest
                    or selector_messages(question, passages) != messages[:-1]
                ):
                    raise ValueError("Selector question or instruction mismatch.")
                for number, (identifier, choice) in enumerate(
                    zip(json.loads(ids), passages, strict=True), 1
                ):
                    if set(choice) != {"number", "title", "passage"} or choice["number"] != number:
                        raise ValueError("Malformed selector evidence.")
                    fingerprint = _evidence_digest(choice["title"], choice["passage"])
                    if expected_evidence.setdefault(identifier, fingerprint) != fingerprint:
                        raise ValueError("Conflicting selector evidence for a candidate.")
        cursor = db.execute(
            """SELECT t.record_id,t.messages,r.question_digest
               FROM tasks t NOT INDEXED JOIN records r ON r.id=t.record_id WHERE t.kind='qa'"""
        )
        for identifier, raw, digest in cursor:
            messages = json.loads(raw)
            validate_chat(messages, ("system", "user", "assistant"))
            question = messages[1]["content"]
            if messages[0]["content"] != SYSTEM or _question_digest(question) != digest:
                raise ValueError("QA question or instruction mismatch.")
            if identifier in expected_evidence:
                if expected_evidence.pop(identifier) != _evidence_digest(
                    question, messages[2]["content"]
                ):
                    raise ValueError("Selector evidence does not match its original QA row.")
    if expected_evidence:
        raise ValueError("Missing source for selector evidence.")
    check_snapshot(path, report["database_sha256"])
    if expected is not None and expected != report["database_sha256"]:
        raise ValueError("Training database changed before the audit.")
    return report


def rows(path, split, task="all", seed=0, window=2048):
    """Bounded shuffling. Each task appears once per epoch per unsharded stream."""
    clause, parameters = selection(split, task)
    rng = random.Random(seed)
    if window < 1:
        raise ValueError("Shuffle window must be positive.")
    with closing(connect(path)) as db:
        # The (split, kind) index groups by kind. Avoid a temporary sort of
        # entire chat messages when a mixed stream requests rowid order.
        table = "tasks NOT INDEXED" if task == "all" else "tasks"
        cursor = db.execute(
            f"SELECT messages FROM {table} " + clause + " ORDER BY rowid", parameters
        )
        if window == 1:
            for (raw,) in cursor:
                yield json.loads(raw)
            return
        buffer = []
        for (raw,) in cursor:
            if len(buffer) < window:
                buffer.append(raw)
                continue
            index = rng.randrange(window)
            yield json.loads(buffer[index])
            buffer[index] = raw
        rng.shuffle(buffer)
        for raw in buffer:
            yield json.loads(raw)


def model_prompt(messages, hide_titles):
    """Remove the constructed question/title identity cue consistently at fit and inference."""
    if not hide_titles or messages[0]["content"] == SYSTEM:
        return messages
    request = json.loads(messages[1]["content"])
    for passage in request["passages"]:
        passage["title"] = "Passage " + str(passage["number"])
    return selector_messages(request["question"], request["passages"])


def prompt_tokens(messages, tokenizer):
    validate_chat(messages, ("system", "user"), tokenizer)
    prefix = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
    if not prefix:
        raise ValueError("Chat template returned an empty prompt.")
    return prefix


def _encode_chat(messages, tokenizer, context, hide_titles):
    """Return the encoded row and any shortfall in the selector serving reserve."""
    validate_chat(messages, ("system", "user", "assistant"), tokenizer)
    messages = [*model_prompt(messages[:-1], hide_titles), messages[-1]]
    prefix = prompt_tokens(messages[:-1], tokenizer)
    full = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
    if full[: len(prefix)] != prefix or len(full) <= len(prefix):
        raise ValueError("Chat template must have a stable prefix and a nonempty completion.")
    eos = getattr(tokenizer, "eos_token_id", None)
    if eos is not None:
        completion = full[len(prefix) :]
        if eos not in completion or completion[0] == eos:
            raise ValueError("Expected a nonempty completion and an explicit end-of-turn token.")
        end = len(prefix) + completion.index(eos) + 1
        # Qwen appends formatting whitespace after <|im_end|>. Keep EOS in
        # the objective, never train the next-turn separator or clip an answer.
        if full[end:] and tokenizer.decode(full[end:], skip_special_tokens=False).strip():
            raise ValueError("Additional content after the assistant end-of-turn token.")
        full = full[:end]
    selector = messages[0]["content"] != SYSTEM
    if selector and len(full) - len(prefix) > SELECTOR_TOKENS:
        raise ValueError(
            f"Selector completion exceeds the {SELECTOR_TOKENS}-token serving budget including EOS."
        )
    if len(full) > context:
        raise ValueError(f"Found {len(full)} tokens. Increase --context or review the source.")
    row = {"input_ids": full, "labels": [-100] * len(prefix) + full[len(prefix) :]}
    return row, selector and len(prefix) + SELECTOR_TOKENS > context


def encode(messages, tokenizer, context, *, hide_titles=False):
    row, too_short = _encode_chat(messages, tokenizer, context, hide_titles)
    if too_short:
        raise ValueError(f"Increase --context to reserve {SELECTOR_TOKENS} selector tokens.")
    return row


def pad(batch, pad_id):
    longest = max(len(b["input_ids"]) for b in batch)
    result = {"input_ids": [], "attention_mask": [], "labels": []}
    for row in batch:
        size = len(row["input_ids"])
        padding = longest - size
        result["input_ids"].append(row["input_ids"] + [pad_id] * padding)
        result["attention_mask"].append([1] * size + [0] * padding)
        result["labels"].append(row["labels"] + [-100] * padding)
    return result


def token_counts(path, task, tokenizer, context, *, hide_titles=False):
    """Optional tokenizer-only pass to detect shape and memory problems before fitting."""
    summary = {}
    for split in SPLITS:
        totals = dict(rows=0, max_tokens=0, supervised_tokens=0, selector_context_failures=0)
        for index, messages in enumerate(rows(path, split, task, window=1), 1):
            try:
                item, too_short = _encode_chat(messages, tokenizer, context, hide_titles)
            except ValueError as exc:
                raise ValueError(f"{split} row {index}: {exc}") from exc
            size = len(item["input_ids"])
            prompt = item["labels"].count(-100)
            totals["rows"] += 1
            totals["max_tokens"] = max(totals["max_tokens"], size)
            totals["supervised_tokens"] += size - prompt
            totals["selector_context_failures"] += int(too_short)
        summary[split] = totals
    return summary


def preflight(args):
    offline()
    from transformers import AutoConfig, AutoTokenizer

    report = validated_dataset(args.data)
    counts(args.data, args.task)
    config = AutoConfig.from_pretrained(args.base, trust_remote_code=False, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(
        args.base, trust_remote_code=False, local_files_only=True
    )
    if tokenizer.eos_token_id is None or args.context > config.max_position_embeddings:
        raise ValueError("Check the tokenizer EOS token and model context limit.")
    totals = token_counts(
        args.data, args.task, tokenizer, args.context, hide_titles=args.hide_titles
    )
    check_snapshot(args.data, report["database_sha256"])
    print(
        json.dumps({"database_sha256": report["database_sha256"], "partitions": totals}, indent=2)
    )
    if any(item["selector_context_failures"] for item in totals.values()):
        raise ValueError(
            "Increase --context to reserve the serving budget for every selector prompt."
        )


def weight_manifest(base):
    """Content pins include the tokenizer and model configuration, not just filenames."""
    files = [
        p
        for p in sorted(base.iterdir())
        if p.is_file() and p.suffix in {".json", ".safetensors", ".txt", ".model", ".jinja"}
    ]
    if not any(p.suffix == ".safetensors" for p in files):
        raise ValueError("A local safetensors model is required.")
    files.extend(sorted((base / "chat_templates").glob("*.jinja")))
    pins = {p.relative_to(base).as_posix(): file_digest(p) for p in files}
    for index in base.glob("*.safetensors.index.json"):
        shards = set(json.loads(index.read_text(encoding="utf-8"))["weight_map"].values())
        if not shards or any(
            name not in pins or not name.endswith(".safetensors") for name in shards
        ):
            raise ValueError("Model index references an unverified or missing weight shard.")
    return pins


def write_json(path, payload):
    temp = path.with_suffix(path.suffix + ".partial")
    temp.write_text(json.dumps(payload, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def checkpoint_manifest(folder, run_hash, world_size, precision):
    """Hash binary state before any resume deserialization. Only use trusted runs."""
    required = {
        "adapter_model.safetensors",
        "adapter_config.json",
        "trainer_state.json",
        "optimizer.pt",
        "scheduler.pt",
    }
    if precision == "fp16":
        required.add("scaler.pt")
    if world_size == 1:
        required.add("rng_state.pth")
    else:
        required.update(f"rng_state_{rank}.pth" for rank in range(world_size))
    manifest = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            raise ValueError("Checkpoint contains an unexpected symlink.")
        if path.is_file() and name != "integrity.json":
            manifest[name] = file_digest(path)
    if not required.issubset(manifest):
        raise ValueError("Incomplete checkpoint. Missing optimizer, adapter, trainer or RNG state.")
    state = json.loads((folder / "trainer_state.json").read_text(encoding="utf-8"))
    if folder.name != f"checkpoint-{state['global_step']}":
        raise ValueError("Checkpoint step does not match trainer state.")
    return {"run_sha256": run_hash, "files": manifest}


def verify_checkpoint(folder, record, provenance):
    if not folder or not record.is_file() or not (folder / "integrity.json").is_file():
        raise ValueError("No complete checkpoint with an integrity record.")
    if json.loads(record.read_text(encoding="utf-8")) != provenance:
        raise ValueError("Model, training inputs or configuration changed since the checkpoint.")
    actual = checkpoint_manifest(
        folder, file_digest(record), provenance["world_size"], provenance["precision"]
    )
    if actual != json.loads((folder / "integrity.json").read_text(encoding="utf-8")):
        raise ValueError("Checkpoint integrity check failed.")


def run(args):
    offline()
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        Trainer,
        TrainerCallback,
        TrainingArguments,
        set_seed,
    )
    from transformers.trainer_utils import get_last_checkpoint

    if (
        args.base.resolve() == args.output.resolve()
        or args.base.resolve() in args.output.resolve().parents
    ):
        raise ValueError("Keep training runs outside the immutable base model directory.")
    sizes = counts(args.data, args.task)
    set_seed(args.seed)
    bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    fp16 = torch.cuda.is_available() and not bf16
    config = TrainingArguments(
        output_dir=str(args.output),
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.accumulate,
        num_train_epochs=args.epochs,
        max_steps=args.steps,
        learning_rate=args.rate,
        warmup_ratio=0.05,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        optim="adamw_torch",
        bf16=bf16,
        fp16=fp16,
        eval_strategy="steps" if args.interval else "epoch",
        save_strategy="steps" if args.interval else "epoch",
        eval_steps=args.interval or None,
        save_steps=args.interval or 500,
        logging_steps=10,
        save_total_limit=3,
        prediction_loss_only=True,
        label_names=["labels"],
        remove_unused_columns=False,
        ddp_find_unused_parameters=False,
        accelerator_config={"dispatch_batches": False},
        seed=args.seed,
        data_seed=args.seed,
        full_determinism=args.deterministic,
        report_to=[],
        push_to_hub=False,
        save_safetensors=True,
    )
    provenance = {
        "format": 2,
        "trainer_sha256": file_digest(Path(__file__)),
        "weights": weight_manifest(args.base),
        "training_sha256": file_digest(args.data),
        "partitions": sizes,
        "settings": {
            k: v for k, v in vars(args).items() if k not in {"base", "output", "data", "resume"}
        },
        "versions": {
            p: metadata.version(p)
            for p in ("torch", "transformers", "accelerate", "peft", "tokenizers", "safetensors")
        },
        "world_size": config.world_size,
        "precision": "bf16" if bf16 else ("fp16" if fp16 else "float32"),
    }
    record = args.output / "run.json"
    checkpoint = None
    with config.main_process_first(local=False, desc="Record immutable inputs"):
        if config.process_index == 0:
            validated_dataset(args.data, provenance["training_sha256"])
        if args.resume:
            checkpoint = get_last_checkpoint(str(args.output))
            if (args.output / "metrics.json").exists():
                raise ValueError("Run already completed. Choose a fresh output directory.")
            verify_checkpoint(Path(checkpoint) if checkpoint else None, record, provenance)
        elif config.process_index == 0:
            args.output.mkdir(parents=True, exist_ok=True)
            if any(args.output.iterdir()):
                raise ValueError("Choose a new run folder or supply --resume.")
            write_json(record, provenance)
        elif json.loads(record.read_text(encoding="utf-8")) != provenance:
            raise ValueError("Distributed ranks disagree about model, inputs or settings.")
    run_hash = file_digest(record)

    class CheckpointIntegrity(TrainerCallback):
        def on_save(self, args, state, control, **kwargs):
            # All rank-specific RNG files must be on the shared filesystem
            # before the manifest is published by rank zero.
            if args.world_size > 1:
                torch.distributed.barrier()
            if state.is_world_process_zero:
                folder = Path(args.output_dir) / f"checkpoint-{state.global_step}"
                manifest = checkpoint_manifest(
                    folder, run_hash, args.world_size, provenance["precision"]
                )
                write_json(folder / "integrity.json", manifest)

    tokenizer = AutoTokenizer.from_pretrained(
        args.base, trust_remote_code=False, local_files_only=True
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    if tokenizer.pad_token_id is None or tokenizer.eos_token_id is None:
        raise ValueError("Tokenizer needs an EOS token for assistant turns.")
    dtype = torch.bfloat16 if bf16 else (torch.float16 if fp16 else torch.float32)
    base = AutoModelForCausalLM.from_pretrained(
        args.base,
        trust_remote_code=False,
        local_files_only=True,
        use_safetensors=True,
        dtype=dtype,
        low_cpu_mem_usage=True,
    )
    if args.context > base.config.max_position_embeddings:
        raise ValueError("Requested context exceeds the base model's position limit.")
    base.config.use_cache = False
    model = get_peft_model(
        base,
        LoraConfig(
            r=args.rank,
            lora_alpha=args.rank * 2,
            lora_dropout=0.05,
            bias="none",
            task_type=TaskType.CAUSAL_LM,
            target_modules=["q_proj", "v_proj"],
        ),
    )

    class Stream(torch.utils.data.IterableDataset):
        def __init__(self, split):
            self.split, self.epoch = split, 0

        def set_epoch(self, epoch):
            self.epoch = epoch

        def __len__(self):
            return sizes[self.split]

        def __iter__(self):
            epoch = self.epoch if self.split == "train" else 0
            window = args.shuffle_window if self.split == "train" else 1
            yield from rows(args.data, self.split, args.task, args.seed + epoch, window)

    def collate(examples):
        # Let Accelerate select this process's records before tokenization.
        encoded = [
            encode(item, tokenizer, args.context, hide_titles=args.hide_titles) for item in examples
        ]
        return {
            k: torch.tensor(v, dtype=torch.long)
            for k, v in pad(encoded, tokenizer.pad_token_id).items()
        }

    trainer = Trainer(
        model=model,
        args=config,
        train_dataset=Stream("train"),
        eval_dataset=Stream("validation"),
        data_collator=collate,
        processing_class=tokenizer,
        callbacks=[CheckpointIntegrity()],
    )
    baseline = trainer.evaluate(metric_key_prefix="before")
    result = trainer.train(resume_from_checkpoint=checkpoint)
    validation = trainer.evaluate(metric_key_prefix="validation")
    testing = trainer.evaluate(Stream("test"), metric_key_prefix="test")
    adapter = args.output / "adapter"
    trainer.save_model(str(adapter))
    if trainer.is_world_process_zero():
        if run_hash != file_digest(record):
            raise ValueError("Training metadata changed during training.")
        check_snapshot(args.data, provenance["training_sha256"])
        trainable, total = model.get_nb_trainable_parameters()
        summary = {
            "run_sha256": run_hash,
            "trainable_parameters": trainable,
            "total_parameters": total,
            "adapter_sha256": file_digest(adapter / "adapter_model.safetensors"),
            "adapter_config_sha256": file_digest(adapter / "adapter_config.json"),
            "before": baseline,
            "train": result.metrics,
            "validation": validation,
            "test": testing,
        }
        write_json(args.output / "metrics.json", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Audit and tokenize without loading model weights.",
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--task", choices=("qa", "selector", "all"), default="all")
    parser.add_argument("--context", type=int, default=1024)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--accumulate", type=int, default=8)
    parser.add_argument("--rank", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--steps", type=int, default=-1)
    parser.add_argument(
        "--interval", type=int, default=0, help="Checkpoint interval. 0 for per epoch."
    )
    parser.add_argument("--rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=1717)
    parser.add_argument("--shuffle-window", type=int, default=2048)
    parser.add_argument(
        "--hide-titles",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Replace selector titles with neutral labels during fitting and serving (default on).",
    )
    parser.add_argument(
        "--deterministic", action="store_true", help="Require deterministic Torch algorithms."
    )
    options = parser.parse_args()
    if (
        min(options.batch, options.accumulate, options.context, options.epochs, options.rank) <= 0
        or not 0 < options.rate < 1
        or options.steps < -1
        or options.steps == 0
        or options.interval < 0
        or not 0 <= options.seed <= 2**32 - 1
        or options.shuffle_window < 1
    ):
        parser.error("Invalid training parameters.")
    if options.check_only:
        if options.resume or options.output is not None:
            parser.error("Use --check-only without --resume or --output.")
        preflight(options)
    elif options.output is None:
        parser.error("Training requires --output.")
    else:
        run(options)
