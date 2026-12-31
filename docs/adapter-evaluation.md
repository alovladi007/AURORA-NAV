# Evaluate a local Ocean AI adapter

The offline workflow compares the same local instruction model twice on each prompt, first with the LoRA adapter disabled and then with it enabled. It records aggregate counts and digests without storing question text or generated answers. No trained large adapter or large-model score is supplied here.

**The bundled selector exercise has an exact-title shortcut.** A rule that chooses the one title identical to the question and otherwise answers zero resolves every original reference selector label. The regression test checks this directly against the prepared data. New training runs replace selector titles with neutral numbered labels by default. Serving and evaluation inherit that setting. Use the visible-title comparison to measure how sensitive the system is to this cue. Both conditions still use constructed passages and distractors.

| Reference-only partition | QA rows | Selector rows | Selector rows with evidence | Selector rows without evidence |
| --- | ---: | ---: | ---: | ---: |
| Training | 404 | 808 | 404 | 404 |
| Validation | 29 | 58 | 29 | 29 |
| Test | 36 | 72 | 36 | 36 |

Each selector question occurs twice within a partition. The two rows are dependent. The external QA exporters increase QA counts only.

## Check the inputs before fitting

Run from `backend/` with the optional environment from [Ocean AI](ocean-ai.md) and a trusted local instruction checkpoint. Keep the base, database and output directories separate. Use a fresh path for each prepared database and retain the exact file used in training.

```bash
BASE=/models/Qwen2.5-7B-Instruct
DATA=/datasets/ocean-references.sqlite
RUN=/models/ocean-mixed-run
python -m app.ocean_ai.prepare --output "$DATA"
python -m app.ocean_ai.finetune --base "$BASE" --data "$DATA" \
  --task all --context 1024 --check-only
```

The preflight reads the model configuration and tokenizer locally. It checks the partition graph, question fingerprints, chat roles, instructions, candidate IDs and source text. It tokenizes all requested rows and reports maximum length, supervised token counts and selector prompts that lack space for the five-token serving budget. A failure identifies the split and row for template or length errors. Fix the data or increase the context within the model's limit before starting an expensive run.

The generation prefix must exactly match the beginning of the full tokenization. The loss excludes the system, user, assistant prefix and padding. It includes the answer and end-of-turn token. The Qwen template's trailing formatting newline is removed. Missing terminators, extra content after a terminator, control tokens, empty completions and oversized sequences fail explicitly. Test other chat templates with `--check-only` first.

## Training and recovery

For an authorized run on suitable hardware, retain the same task and context used in preflight.

```bash
python -m app.ocean_ai.finetune --base "$BASE" --data "$DATA" \
  --task all --context 1024 --output "$RUN" \
  --epochs 1 --interval 50 --seed 1717 --shuffle-window 2048
```

Training uses a bounded shuffle buffer seeded per epoch. A window of one preserves insertion order. Larger windows improve mixing across adjacent source rows at a memory cost. A bounded window can still leave long source blocks poorly mixed. Validation and test streams stay in database order. Distributed ranks read the same ordered input and Accelerate selects records before tokenization in the collator. Each rank needs a full model replica and read access to the dataset. Distributed batching can repeat examples in an incomplete final batch. Use the single-process evaluation below for per-example denominators. The audit and hash checks require full file scans and SQLite can use temporary disk space for grouping.

Use `--deterministic` to request deterministic Torch algorithms. Unsupported operations can fail. Package versions, hardware and numerical precision still matter. The trainer uses validation loss during training and evaluates aggregate test loss at completion. Keep the test loss and generation report out of hyperparameter selection.

For an interrupted run, repeat the identical command with `--resume`. Current checkpoints include an `integrity.json` written after the trainer saves model, optimizer, scheduler, per-rank RNG and applicable precision state. The newest checkpoint must be complete and match the run metadata and recorded file digests. Recover a known-good snapshot if the latest save was interrupted. Legacy checkpoints without these records cannot resume under this protocol. Completed runs require a new output directory for additional training.

The checks detect inconsistencies and accidental changes. A party able to replace both a file and its digest can defeat them. Use only trusted model, dataset and checkpoint directories. Optimizer state deserialization is particularly sensitive. Keep independent copies of trusted manifests and avoid concurrent writes to any input.

## Compare base and adapter

Start with validation. Both commands below cover all validation rows. Set `--limit-per-task 10` for a smoke test. A cap selects a uniform sample without replacement per partition and task, in one ordered pass with a deterministic seed. It does not stratify by answerability. Matching `sample_sha256` values identify identical source rows across conditions.

```bash
python -m app.ocean_ai.evaluate_adapter --base "$BASE" --run "$RUN" --data "$DATA" \
  --split validation --task all --output "$RUN/validation.json"
python -m app.ocean_ai.evaluate_adapter --base "$BASE" --run "$RUN" --data "$DATA" \
  --split validation --task selector --no-hide-titles --output "$RUN/validation-titles.json"
```

Choose a protocol before looking at held-out results. For example, to evaluate the hidden-title condition and QA together once the model and settings are frozen, run the following command.

```bash
python -m app.ocean_ai.evaluate_adapter --base "$BASE" --run "$RUN" --data "$DATA" \
  --split test --task all --hide-titles --output "$RUN/test-hidden.json"
```

The default partition is validation and the default task is the trained task. `--split both` evaluates validation and test explicitly. The evaluator verifies the recorded base, tokenizer, adapter, configuration and database fingerprints. It streams one row at a time with a single model in evaluation mode. Both passes use identical prompt tokens and greedy decoding. The reference answer and its token length are excluded from the generation request.

Selectors have five new tokens including the stop token. With `--hide-titles`, each title becomes a neutral numbered label. Use `--no-hide-titles` to reproduce the original prompts. Older runs without a saved preference continue to use the original titles. QA uses up to `--qa-tokens` new tokens, default 256, bounded by the space remaining in the configured context. A valid response must reach a generation stop token. Insufficient context, unfinished generations and invalid selections remain in the denominator as errors. A runtime error aborts the report.

## Reading the report

`available` gives validation and test population counts even for unrequested partitions. `results` contains only evaluated partitions and tasks. Rates include both numerator and denominator. A zero denominator yields JSON `null` for the rate.

| Field | Interpretation |
| --- | --- |
| `exact_match` | Exact selection or case-sensitive QA answer after trimming outer whitespace, divided by all evaluated rows |
| `supported_exact` | Correct passage selections among rows with the source present |
| `abstention_recall` | Explicit zero responses among rows with the source withheld |
| `abstention_precision` | Correct zero responses among all explicit zero responses |
| `false_abstention` | Explicit zero responses among rows with the source present |
| `exact_title_baseline` | Correct labels obtained by exact title lookup with zero as the fallback |
| `paired` | Counts where both, only base, only adapter or neither matched |
| `exact_match_delta` | Adapter exact-match fraction minus the base fraction |

An answer of zero has abstention semantics only for selection. QA references may be long or admit valid alternative wording and unit conversions. Increasing the QA token cap changes the experiment. Related questions, repeated templates, geographic neighbors and possible base-model pretraining overlap can inflate results. These measures do not evaluate retrieval quality, citation faithfulness or independent scientific accuracy. Review source-linked examples with domain experts before relying on an adapter.

## Verification status

The lightweight tests exercise prepared reference partitions, leakage checks, chat masks, checkpoint integrity, sampling, denominator accounting and the serving contract with test doubles. Confirmation with a real local tokenizer, GPU training, interrupted distributed recovery, paired generation, latency and memory measurements remains outstanding.
