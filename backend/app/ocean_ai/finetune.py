"""Adapt a local, trusted Qwen or Llama instruction checkpoint using low-rank adapters.

Data preparation and validation do not require ML extras. Model weights and
training records stay local throughout training.
"""

import argparse
import json
import os
import random
import sqlite3
from contextlib import closing
from importlib import metadata
from pathlib import Path

from .prepare import file_digest
from .split import SPLITS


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


def rows(path, split, task="all", seed=0, window=2048):
    """Bounded shuffling. Each task appears once per epoch per unsharded stream."""
    clause, parameters = selection(split, task)
    rng = random.Random(seed)
    if window < 1:
        raise ValueError("Shuffle window must be positive.")
    with closing(connect(path)) as db:
        cursor = db.execute("SELECT messages FROM tasks " + clause + " ORDER BY rowid", parameters)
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


def encode(messages, tokenizer, context):
    prefix = tokenizer.apply_chat_template(messages[:-1], tokenize=True, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
    if full[: len(prefix)] != prefix or len(full) <= len(prefix):
        raise ValueError("Chat template must have a stable prefix and a nonempty completion.")
    if len(full) > context:
        raise ValueError(f"Found {len(full)} tokens. Increase --context or review the source.")
    return {"input_ids": full, "labels": [-100] * len(prefix) + full[len(prefix) :]}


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


def weight_manifest(base):
    """Content pins include the tokenizer and model configuration, not just filenames."""
    files = [
        p
        for p in sorted(base.iterdir())
        if p.is_file() and p.suffix in {".json", ".safetensors", ".txt", ".model", ".jinja"}
    ]
    if not any(p.suffix == ".safetensors" for p in files):
        raise ValueError("A local safetensors model is required.")
    return {p.name: file_digest(p) for p in files}


def run(args):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        Trainer,
        TrainingArguments,
        set_seed,
    )
    from transformers.trainer_utils import get_last_checkpoint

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
        report_to=[],
        push_to_hub=False,
        save_safetensors=True,
    )
    provenance = {
        "weights": weight_manifest(args.base),
        "training_sha256": file_digest(args.data),
        "partitions": sizes,
        "settings": {
            k: v for k, v in vars(args).items() if k not in {"base", "output", "data", "resume"}
        },
        "versions": {
            p: metadata.version(p) for p in ("torch", "transformers", "accelerate", "peft")
        },
        "world_size": config.world_size,
        "precision": "bf16" if bf16 else ("fp16" if fp16 else "float32"),
    }
    record = args.output / "run.json"
    checkpoint = None
    with config.main_process_first(local=False, desc="Record immutable inputs"):
        if args.resume:
            checkpoint = get_last_checkpoint(str(args.output))
            if not checkpoint or json.loads(record.read_text(encoding="utf-8")) != provenance:
                raise ValueError(
                    "No matching checkpoint for this model, dataset and configuration."
                )
        elif config.process_index == 0:
            args.output.mkdir(parents=True, exist_ok=True)
            if any(args.output.iterdir()):
                raise ValueError("Choose a new run folder or supply --resume.")
            record.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")

    tokenizer = AutoTokenizer.from_pretrained(
        args.base, trust_remote_code=False, local_files_only=True
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    if tokenizer.pad_token_id is None:
        raise ValueError("Tokenizer needs a padding token or EOS.")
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
            for item in rows(args.data, self.split, args.task, args.seed + epoch):
                yield encode(item, tokenizer, args.context)

    def collate(examples):
        return {
            k: torch.tensor(v, dtype=torch.long)
            for k, v in pad(examples, tokenizer.pad_token_id).items()
        }

    trainer = Trainer(
        model=model,
        args=config,
        train_dataset=Stream("train"),
        eval_dataset=Stream("validation"),
        data_collator=collate,
        processing_class=tokenizer,
    )
    baseline = trainer.evaluate(metric_key_prefix="before")
    result = trainer.train(resume_from_checkpoint=checkpoint)
    validation = trainer.evaluate(metric_key_prefix="validation")
    testing = trainer.evaluate(Stream("test"), metric_key_prefix="test")
    adapter = args.output / "adapter"
    trainer.save_model(str(adapter))
    if trainer.is_world_process_zero():
        trainable, total = model.get_nb_trainable_parameters()
        summary = {
            "trainable_parameters": trainable,
            "total_parameters": total,
            "adapter_sha256": file_digest(adapter / "adapter_model.safetensors"),
            "adapter_config_sha256": file_digest(adapter / "adapter_config.json"),
            "before": baseline,
            "train": result.metrics,
            "validation": validation,
            "test": testing,
        }
        (args.output / "metrics.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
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
    options = parser.parse_args()
    if (
        min(options.batch, options.accumulate, options.context, options.epochs, options.rank) <= 0
        or not 0 < options.rate < 1
        or options.steps < -1
        or options.steps == 0
        or options.interval < 0
        or options.seed < 0
    ):
        parser.error("Invalid training parameters.")
    run(options)
