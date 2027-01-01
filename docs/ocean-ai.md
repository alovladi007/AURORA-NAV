# GeoAntilles Ocean AI

The ocean reference service answers questions using indexed scientific passages. It works without a model download, an API key or an internet connection. The research tools also include a trained causal Transformer for inspecting next-token predictions and a separate workflow for adapting larger instruction models.

This is a research collection. It has no live observations, vessel state, forecast feed, or route-planning authority. Check the cited source before relying on an answer. For measured quantities use the appropriate data or simulation service. Free-text model output does not enter the vehicle, simulator, or hardware APIs.

## Try it locally

Run the commands below in `backend/`. A lightweight standalone launch for the ocean routes only is available with NumPy, FastAPI, Pydantic v2, HTTPX and Uvicorn installed.

```bash
python -c 'from fastapi import FastAPI; from app.ocean_ai.api import router; import uvicorn; api = FastAPI(); api.include_router(router, prefix="/api/v1"); uvicorn.run(api, host="127.0.0.1", port=8000)'
```

The main application uses the same prefix. If it is already running, go straight to the requests.

```bash
URL=http://127.0.0.1:8000/api/v1/ocean-ai
curl -sS "$URL/status"
curl -sS "$URL/ask" -H 'Content-Type: application/json' \
  -d '{"question":"What drives ocean currents?","limit":3}'
curl -sS "$URL/ask" -H 'Content-Type: application/json' \
  -d '{"question":"What are the units of sea_water_pressure?"}'
curl -sS "$URL/predict" -H 'Content-Type: application/json' \
  -d '{"text":"the surface of the","top_k":5}'
```

| Endpoint | Behavior |
| --- | --- |
| `GET /status` | Returns coverage, training counts, held-out scores, checkpoint hashes, example questions and the local selector configuration flag. The flag only checks configuration. |
| `GET /sources` | Lists source IDs, titles, publishers and links to individual articles or CF definitions. |
| `POST /ask` | Accepts a question of 3–400 characters, a limit of 1–5 and an optional `use_llm` flag. A supported result quotes the first selected passage and gives supporting links. An unsupported result has an empty citation list and `abstained=true`. |
| `POST /predict` | Accepts a prompt of 1–400 characters and `top_k` from 1–10. Returns the local decoder's leading token probabilities, context length and truncation flag. The probabilities cover only the returned tokens. |

Search uses a BM25 term-frequency score, title agreement, contextual terms and simple language normalization. An exact CF identifier opens the corresponding variable. The units query returns a separate, explicitly formatted sentence from the CF canonical units field. Ranking scores depend on the query and do not measure confidence. The optional instruction model can select a passage number or abstain. The backend never presents generated prose as a citation.

A small glossary accepts selected French and Haitian Creole phrases, for example `Qu’est-ce que la thermocline ?` and `Kisa yon tèmoklin?`. Evidence remains in English. Ambiguous phrasing, unfamiliar abbreviations and questions requiring inference across sources can produce wrong matches or abstentions.

## Sources and rights

| Source | Released material | Attribution and scope |
| --- | --- | --- |
| [NOAA Ocean Facts](https://oceanservice.noaa.gov/facts/) | 198 articles selected in [facts.txt](../backend/app/ocean_ai/data/facts.txt) | Credit to the National Oceanic and Atmospheric Administration, National Ocean Service. [NOAA usage information](https://oceanservice.noaa.gov/about/faq.html). Text extracts, whitespace normalized. Images, video, captions, sidebars and credit lines are excluded. |
| [CF Standard Name Table v96](https://cfconventions.org/Data/cf-standard-names/96/build/cf-standard-name-table.html) | 1,248 ocean-related variable descriptions and applicable canonical units | CF community and Centre for Environmental Data Analysis. [CC0 1.0](https://github.com/cf-convention/cf-convention.github.io/blob/9382c4adf1049dc2d7b366ab63f28e14419437bd/LICENSE.md). [Pinned XML](https://github.com/cf-convention/cf-convention.github.io/blob/9382c4adf1049dc2d7b366ab63f28e14419437bd/Data/cf-standard-names/96/src/cf-standard-name-table.xml). |

AURORA-NAV performed the selection, extraction, unit formatting and training. The sources do not endorse the project. The [manifest](../backend/app/ocean_ai/data/manifest.json) records the UTC retrieval date and SHA-256 hashes of each original response and of the normalized corpus. Each [JSONL document](../backend/app/ocean_ai/data/corpus.jsonl) retains its own source URL. No raw HTML or third-party media is served.

To audit an updated snapshot, install `lxml` in a research environment and run the following from `backend/`. Only this explicit command contacts content publishers. Use a new output directory for every rebuild. Supply `--offline` to require already cached responses.

```bash
python -m app.ocean_ai.build --cache /tmp/nos-and-cf --output /tmp/ocean-snapshot
diff -u app/ocean_ai/data/manifest.json /tmp/ocean-snapshot/manifest.json
```

Live NOAA articles may change. Inspect content and rights again before replacing the checked-in snapshot. When refreshing, keep the corpus, manifest, retrained weights, updated evaluation and model card together. The service verifies the snapshot and checkpoint hashes at load time.

## Trained research model

The bundled [model card](../backend/app/ocean_ai/data/model.json) and [weights](../backend/app/ocean_ai/data/weights.npz) describe a **249,856-parameter** decoder trained from scratch in NumPy. It uses two causal attention blocks, four attention heads per block, 64 hidden dimensions, a 64-token context and 1,280 tokens. It learns a word vocabulary from training texts and spells rare words as characters between `<spell>` and `</spell>`. This compact experiment measures next-token prediction. The question service relies on source retrieval for factual answers.

The original 1,446 documents contain 506,933 tokenizer units before deduplication. The trainer groups related CF component names, hashes source groups to assign partitions, and removes repeated sentences. It discards held-out sentences sharing an eight-word normalized sequence with a previous partition. The formatted units sentences are excluded. All blocks remain within a document, and every valid target appears once per epoch. Partitions after filtering include end-of-document targets.

| Partition | Documents with retained text | Target tokens |
| --- | ---: | ---: |
| Training | 748 | 164,993 |
| Validation | 42 | 16,902 |
| Test | 52 | 16,169 |

The selected checkpoint was epoch 8 of 12 with validation perplexity **17.55**. Test perplexities calculated on identical target positions were **81.76** for the smoothed unigram, **27.81** for the interpolated bigram, **24.01** for the interpolated trigram and **18.71** for the Transformer. Lower perplexity means better prediction under this tokenizer. The measurement says nothing about factual reliability, route safety or performance on independent field reports.

The [evaluation report](../backend/app/ocean_ai/data/benchmark.json) also lists all missed source IDs. The lookup test found all 1,446 exact titles. On 42 developer-written answerable queries the expected source ranked first 41 times and appeared in the first three all 42 times. All 22 unsupported examples abstained. These are regression checks used during search development. A correct source ID does not ensure the most useful passage was selected. Independent evaluation on other questions and publishers remains open.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m app.ocean_ai.benchmark
python -m pytest -o addopts= -q tests/test_ocean_ai*.py
python -m app.ocean_ai.train --output /tmp/ocean-model
```

Training saves the best validation checkpoint and an optimizer snapshot after each epoch. Repeat the same training command with `--resume` after interruption. The trainer checks the corpus, partition digests and hyperparameters before resuming. Numerical results may vary across BLAS implementations.

## Large-model adaptation

The optional workflow prepares examples, fine-tunes low-rank attention adapters on a local instruction checkpoint and serves an evidence selector. Data preparation and streaming were exercised on the published inputs. **No seven-billion-parameter adapter or live large-model service is included.** Large-model optimization, inference latency and multi-GPU scaling remain unverified. The compact Transformer above uses its own training and weights.

### Prepare examples

```bash
python -m app.ocean_ai.prepare --output /tmp/aurora-references.sqlite
python -m app.hydrography export-qa --output /tmp/aurora-woa23.jsonl
python -m app.ocean_ai.prepare --qa /tmp/aurora-woa23.jsonl --output /tmp/aurora-ocean.sqlite
```

The reference-only run produced 469 definition or short-answer examples and 938 evidence-selection tasks. For each selection question the builder draws passages from its own split. One version includes the source and another withholds it to exercise abstention. These constructed tasks can have easy title cues or semantically related distractors, so a model's validation loss cannot be interpreted as a scientific accuracy score.

The combined run also read 20,235 [World Ocean Atlas 2023](https://doi.org/10.25921/va26-hv25) exercises generated by the hydrography package. Records sharing a geographic block stay in the same partition. The resulting 21,642 tasks streamed successfully from the database in three partitions.

| Partition | Short answers | Evidence selection |
| --- | ---: | ---: |
| Training | 16,934 | 808 |
| Validation | 1,649 | 58 |
| Test | 2,121 | 72 |

Profile-derived exercises reuse templates. Some include calculated sound speeds or missing-coverage checks. These tasks do not represent independent field measurements or expert annotations. A generative answer should never substitute for a direct calculation.

Use repeated `--qa` arguments to add reviewed JSONL or gzip-compressed JSONL shards. Use `--external-only` to exclude the reference tasks. Each record is limited to 32 KiB and needs these fields.

| Field | Meaning |
| --- | --- |
| `id` | Unique stable record identifier |
| `group` | Stable source, track, event, geographic block or campaign identifier used to assign the partition |
| `question`, `answer` | Reviewed text, without chat control tokens |
| `source`, `url` | Dataset attribution and HTTPS evidence URL |
| `license` | Reviewed identifier from `US-PD`, `CC0-1.0` or `CC-BY-4.0` |
| `sha256` | Optional 64-character lowercase source-shard digest |

Every file receives an input digest. The builder checks duplicate IDs and normalized questions in SQLite, refuses conflicting inputs and publishes the completed database only after ingestion succeeds. It does not fetch evidence URLs, verify that the asserted licenses are accurate or detect all near-duplicate external examples. Review source rights, private content, group definitions and template overlap before training. Store restricted data and checkpoints outside the repository.

### Fit an adapter

The example targets [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/tree/a09a35458c702b33eeacc393d103063234e8bc28), an Apache-2.0 checkpoint. Its published BF16 weights alone require about 15.2 GB of storage. Activations, gradients, tokenizer files, optimizer state and retained checkpoints need additional space. Use a trusted local model directory containing all safetensors shards, the configuration and the chat tokenizer. The trainer hashes the inputs and disables hub access, telemetry and remote model code.

```bash
python -m venv /tmp/aurora-llm
source /tmp/aurora-llm/bin/activate
python -m pip install -r requirements-ocean-llm.txt
BASE=/models/Qwen2.5-7B-Instruct
python -m app.ocean_ai.finetune --base "$BASE" --data /tmp/aurora-references.sqlite \
  --task selector --output /models/aurora-selector --epochs 1 --context 1024
```

The trainer optimizes LoRA updates for query and value projections using a bounded shuffle buffer. It masks the prompt and padding in the loss. A chat template without a stable generation prefix or an example longer than the configured context fails explicitly. `--steps 2 --interval 1` gives a short integration check in a separate run directory. For longer runs, `--interval 250` saves and evaluates every 250 optimizer steps. Without an interval the trainer uses epoch boundaries.

To adapt on a mixture of tasks, select `--task all` and the combined SQLite database. For multi-process training, replace `python -m` with `torchrun --standalone --nproc-per-node=2 -m` on a host with two suitable GPUs. Each process needs memory for a base model replica. No distributed storage or billion-row throughput claim has been tested.

The run directory contains `run.json` with model, tokenizer and dataset digests, training configuration and package versions. It also contains recoverable checkpoints, the final `adapter/` directory, and `metrics.json` with loss before and after adaptation, held-out loss and the adapter hash. To resume a trusted local run, pass the same options plus `--resume`. Review held-out examples, abstention, split overlap and citation relevance before enabling an adapter.

### Connect a local selector

```bash
python -m app.ocean_ai.serve --base "$BASE" --run /models/aurora-selector --port 8080
```

Start the API process in the **same network namespace** with these environment variables. Loopback in a container refers to that container.

```bash
export AURORA_OCEAN_LLM_MODEL=geoantilles-selector
export AURORA_OCEAN_LLM_PORT=8080
```

Only `POST /ask` requests with `"use_llm": true` send the question and candidate excerpts to the configured loopback model. A returned zero means abstention. A valid passage number promotes the corresponding source. Disabled, busy or invalid selectors fall back to offline search with a notice. The endpoint cannot accept a user-provided server URL. For shared deployments isolate the local model, limit request volume, and keep untrusted clients away from the selector port.

## Engineering references

- [Transformers training interface](https://huggingface.co/docs/transformers/v4.57.1/en/main_classes/trainer)
- [Chat template format](https://huggingface.co/docs/transformers/v4.57.1/en/chat_templating)
- [PEFT low-rank adapter reference](https://huggingface.co/docs/peft/en/developer_guides/lora)

## Comparing the native decoders

The model lab loads the compact checkpoint by default. Send `"checkpoint":"wide"` in the JSON body for `POST /api/v1/ocean-ai/predict` to inspect the five-layer experiment. Both checkpoints use the same 1,280-token vocabulary and document partitions. Sequence lengths and padding boundaries differ. The validation minimum selects the epoch within each run.

| Configuration | Weights | Context | Best epoch | Validation perplexity | Test perplexity |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 layers, width 64, 4 heads | 249,856 | 64 | 8 | 17.55 | 18.71 |
| 5 layers, width 192, 6 heads | 2,359,296 | 128 | 6 | 20.27 | 21.63 |

Each run used 164,993 training targets, 16,902 validation targets and 16,169 test targets. The larger decoder's training perplexity continued to fall through epoch 12, while its validation perplexity climbed to 29.41. The compact decoder performed better on validation. These scores concern next-token prediction on a small reference collection. They provide no evidence of reasoning accuracy or suitability for operational use.

To reproduce the second run from the backend directory, specify a new output directory.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m app.ocean_ai.train \
  --output /tmp/ocean-wide --width 192 --heads 6 --layers 5 --context 128 \
  --vocab 1280 --epochs 12 --batch-size 4 --rate 0.001 --seed 1717
```

To recompute test metrics from the shipped second checkpoint use `from app.ocean_ai.benchmark import benchmark, DATA` followed by `benchmark(DATA / "wide")`. The model reports include the split hashes, optimizer settings, epoch history and checkpoint digest.

## Local Qwen passage-selection study

The [first pass](../backend/app/ocean_ai/data/selector-initial.json) and [completed comparison](../backend/app/ocean_ai/data/selector.json) retain the candidate rankings and per-question outcomes. On 42 developer-written answerable questions, lexical search chose the expected document 41 times. With Qwen choosing among the top three passages, the result was also 41. All 22 unsupported questions failed the lexical candidate threshold before reaching the model. The study gives no estimate of the model's own rejection rate on plausible but insufficient evidence.

On the first pass the local server supplied 28 valid selections and the service fell back to search on 14 requests. The completed comparison retried those fallback cases. It measures ranking after successful responses and does not measure availability. These questions overlap the domain collection and have no independent adjudication. The optional selector remains off by default.

Use the [same verified Qwen GGUF and llama.cpp release as the unit experiment](ocean-units.md). Start a separate chat server without embedding mode. From a shell with `MODEL` set to the verified file, run the following.

```bash
llama-server --host 127.0.0.1 --port 18371 -t 2 -tb 2 -ngl 0 -c 2048 \
  -b 256 -ub 256 -np 1 -m "$MODEL" -a geoantilles-0.5b --no-warmup
```

In a second shell in `backend/`, use a fresh cache for each model build. Preserve the first result before retrying.

```bash
export AURORA_OCEAN_LLM_MODEL=geoantilles-0.5b AURORA_OCEAN_LLM_PORT=18371
run=$(mktemp -d)
python -m app.ocean_ai.selector_study --cache "$run/cache" --output "$run/first.json"
python -m app.ocean_ai.selector_study --cache "$run/cache" --output "$run/final.json" --retry-fallbacks
```
