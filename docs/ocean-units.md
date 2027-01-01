# Ocean variable unit experiment

Use the [CF Standard Name Table v96](https://cfconventions.org/Data/cf-standard-names/96/build/cf-standard-name-table.html) as the reference for a known field. This experiment measures how well a model can guess the canonical unit of a technical variable name when the definition is hidden. The name alone often leaves the measurement ambiguous. This feature never changes units, fills data, or labels a sensor automatically.

## Results

The bundled marine subset includes 1,248 CF definitions. Of those, 1,245 have a canonical unit in the text snapshot. They represent 81 distinct unit strings. The same component grouping and deterministic partition used by Ocean AI assigns 1,002 names to training, 112 to validation and 131 to testing. Only the training labels define the 77 output classes. The evaluation counts three test names with unseen labels as misses.

| Classifier | First choice correct | In first three | Macro recall |
| --- | ---: | ---: | ---: |
| Most common training unit | 17 / 131 | — | — |
| Words and adjacent word pairs | 111 / 131 | 120 / 131 | 65.41% |
| Frozen Qwen2.5-0.5B and a fitted output layer | 112 / 131 | 119 / 131 | 74.86% |

Macro recall averages first-choice recall across all 37 distinct test units. The three units absent from training (`s-2`, `mol2 kg-2` and `m-1 sr-1`) each contribute zero. An earlier calculation pooled them into one class. The corrected scores use the same saved predictions and fitted weights.

The two trained models disagree on which names they classify correctly. The Qwen-based head gets seven cases right that the word model misses and loses six cases in the other direction. The one-name difference in first-choice accuracy does not establish superiority. Repeated words, closely related definitions and possible inclusion of CF materials in Qwen pretraining all limit generalization. This is a developer benchmark on one taxonomy, with no independent field validation.

Review [the report](../backend/app/ocean_ai/data/units/report.json) for each held-out prediction, the validation sweep, input hashes and exact reference links. [The fitted output layers](../backend/app/ocean_ai/data/units/head.npz) are included. The first model uses 1,162 binary lexical features and 89,551 parameters. The second uses 896 features from the pretrained language model and 69,069 trained parameters. The base language model remained frozen throughout.

## How prediction works

The input is only a normalized variable name. Explanations, canonical units and test labels are excluded from input vectors. The lexical vocabulary is fitted on training data and keeps single words and pairs seen at least twice. The neural encoder uses mean pooling over a name, without a chat template. Each representation is centered on its training mean and normalized per example. Each output layer uses ridge regression to centered one-hot targets with a fixed training-prior bias. The validation first-choice count selects regularization, breaking ties by the order in the script. The outputs are rankings, with no probability calibration.

- `GET /api/v1/ocean-ai/units` returns metrics, the held-out comparisons and the local encoder configuration flag.
- `POST /api/v1/ocean-ai/units` accepts `{"name":"sea_water_pressure"}`. The exact catalog result has a source link. Guesses appear separately.
- To request the optional local encoder, set `"use_encoder":true`. If unconfigured or unavailable, the API still returns the lexical result. Known test comparisons are viewable offline without the encoder.

## Reproduce the experiment

The training run used the [Qwen2.5-0.5B-Instruct-GGUF publication](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67), file `qwen2.5-0.5b-instruct-q4_k_m.gguf` under Apache-2.0, and [llama.cpp b13844](https://github.com/ggml-org/llama.cpp/releases/tag/b13844). The base model is an optional external dependency. Obtain those artifacts from the publishers and verify the GGUF before use. Run the following in the backend environment, using a fresh cache per encoder build.

```bash
export MODEL=/path/to/qwen2.5-0.5b-instruct-q4_k_m.gguf
echo "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  $MODEL" | sha256sum -c -
llama-server -m "$MODEL" --host 127.0.0.1 --port 18371 -ngl 0 \
  --embeddings --pooling mean -a geoantilles-0.5b-mean \
  -c 1024 -np 8 -b 192 -ub 192 -t 1 -tb 1
```

From another terminal in `backend/` run the following.

```bash
work=$(mktemp -d)
OPENBLAS_NUM_THREADS=1 python -m app.ocean_ai.units --variant 0.5 \
  --port 18371 --cache "$work/cache" --output "$work/fitted"
export AURORA_OCEAN_ENCODER_PORT=18371
```

The last environment setting belongs on the FastAPI process when using live embeddings. The cache stores checksummed-name batches for restart after interruptions. The recorded experiment resumed across CPU runs using one or two threads, with 1,024 or 2,048 total context slots. Numerical differences are possible across CPU backends. Five individually encoded held-out names reproduced their saved top-three results. A loopback model alias identifies the intended service, while operators must verify the actual file digest at launch. A different model or pooling strategy requires a new cache and new training. The optional chat selector in [Ocean AI](ocean-ai.md) uses a separate endpoint.
