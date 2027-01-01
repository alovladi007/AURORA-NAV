# Offline training from the repository

Start with one buoy. The `ndbc` command fits new wave models from bundled NOAA observations, calibrates prediction intervals on a later year, and compares the result with persistence on a separate holdout year. The script requires Python 3.11 or newer. NumPy from the backend dependencies is sufficient for the three real-data training commands.

Run from the repository root in the backend Python environment. The script resolves relative output paths from the calling directory. The first two commands use only the standard library.

```sh
python scripts/train-ml-models.py --help
python scripts/train-ml-models.py stations
OPENBLAS_NUM_THREADS=1 python scripts/train-ml-models.py ndbc \
  --station 41043 --output runs/ridge-41043
```

Running the script without arguments displays help. Every training command requires a **new output directory**. Existing paths, including empty directories, are refused. Choose a different directory for the next run. The launcher leaves the packaged datasets and serving checkpoints unchanged. Add `--dry-run` to preview a plan without fitting or writing any artifacts. A preview checks arguments and the station inventory. The real run verifies hourly digests and loads any required training runtime.

## Inspect the result

The default run for station 41043 northeast of Puerto Rico uses 2007–2023 for training, 2024 for interval calibration and 2025 for testing. This fit produced the following paired results from the bundled archive.

| Lead | Observed targets | Model MAE (m) | Persistence MAE (m) | MAE reduction |
| ---: | ---: | ---: | ---: | ---: |
| 3 hours | 8,609 | 0.091046 | 0.095465 | 4.629% |
| 6 hours | 8,600 | 0.133832 | 0.142423 | 6.032% |
| 12 hours | 8,589 | 0.206309 | 0.221617 | 6.907% |
| 24 hours | 8,577 | 0.296282 | 0.335680 | 11.737% |

Persistence carries forward the last observed significant wave height. Each comparison uses target hours shared by the model, baseline and observations. A negative reduction means persistence had lower mean absolute error. Missing observations reduce the sample count. Retrospective results do not establish future performance or suitability for navigation.

| Output in `runs/ridge-41043/` | Contents |
| --- | --- |
| `index.json` | Train, calibration and test boundaries, station list, feature order, ridge penalty and pooled results under `benchmark`. |
| `41043.json` | Annual source URLs, SHA-256 digests, quality counts, fitted coefficients, interval radii and station scores. |
| `41043.npz` | Compressed hourly fields for the included years, keyed by year. Use `app.buoys.archive.archived` and `decode` to verify and unpack the data. |

Choose several IDs or explicitly request all bundled stations. An earlier holdout year uses its immediately preceding year for calibration. Each site needs both years plus at least one eligible training year. Gaps stay missing. Using the same holdout to choose training settings can bias the reported score.

```sh
python scripts/train-ml-models.py ndbc --stations 41043 41053 \
  --start-year 2015 --test-year 2024 --output runs/ridge-pair --dry-run
python scripts/train-ml-models.py ndbc --all-stations --output runs/ridge-all --dry-run
```

The [buoy archive guide](buoys.md) covers screening, interval calibration, rolling evaluation and the separate source importer. This launcher uses only the packaged archive.

## Optional neural experiments

Both commands below are previews. Remove `--dry-run` to start a full training pass with an explicit epoch budget. Even a single epoch processes the trainer's entire training partition. Use `--seed` to override the native trainer's default. The launcher prints the native command, runs it in `backend/` using the current Python interpreter and returns its exit status.

```sh
python scripts/train-ml-models.py ocean --epochs 1 --output runs/ocean --dry-run
python scripts/train-ml-models.py wave --epochs 1 --output runs/wave --dry-run
```

* `ocean` launches `app.ocean_ai.train` on the bundled ocean text corpus. Inspect `model.json` for split hashes, vocabulary, validation history and held-out perplexity. See the [language model guide](ocean-ai.md).
* `wave` launches `app.wave_model.train` on the cross-station NOAA archive. Inspect `report.json` for the six-hour comparison with ridge and persistence and `predictions.npz` for the held-out predictions.

Each trainer writes `weights.npz` and an optimizer checkpoint named `resume.npz`. If a run stops after a completed epoch, use the printed native command from `backend/` with `--resume` and the same settings to continue. The launcher always starts a fresh experiment.

## Legacy synthetic exercises

Only `synthetic` requires the optional TensorFlow runtime. Select one of `channel_predictor`, `ins_correction` or `anomaly_detector` per invocation.

```sh
python scripts/train-ml-models.py synthetic --model channel_predictor \
  --epochs 1 --samples 100 --batch-size 8 --output runs/channel --dry-run
```

The [worker training adapter](worker-artifacts.md) generates the examples and reserves 20% for synthetic validation. The standalone launcher uses temporary local storage and writes `synthetic-channel_predictor.zip` for this example. It needs no API server, broker, database connection or object store. The ZIP includes the Keras model and a manifest identifying the synthetic data. These losses describe the generator and cannot be compared with physical buoy errors.

## Verification

```sh
cd backend
OPENBLAS_NUM_THREADS=1 python -m pytest -o addopts= -q tests/test_training_cli.py
```

The tests refit station 41043 on its full history and on one training year, check the held-out scores, and verify that a damaged archive or duplicate destination cannot publish a replacement. They check the optional launchers without running neural training.
