# Six-hour probabilistic wave experiment

The model estimates changes in significant wave height at a fixed six-hour lead. This research exercise uses only the [local NOAA National Data Buoy Center archive](buoys.md). No new observations are fetched during training. A single network shares parameters across the archived stations. The ridge and persistence comparators allow a direct test of whether the extra complexity helps.

## Inputs and targets

Each UTC hour contributes two tokens in time order. The first represents wind speed and dominant period. The second represents significant wave height. Weather measurements are rounded to whole m/s or seconds and clipped at 30 m/s and 22 s. Wave height is quantized to 5 cm and clipped at 10 m for the input embedding. Each field has a separate missing symbol. The normalization is fixed before seeing the test period. Dates, station ID, future weather, pressure and temperature are absent from the model inputs.

The decoder has three causal attention layers, four heads, hidden width 96, 64 token positions and **383,712 fitted parameters**. It predicts an 81-bin distribution for the change from the observed origin height. The bins are 5 cm wide. Changes beyond ±2 m are folded into the edge bins. The output uses the actual origin height plus the estimated change and clips negative heights at zero. The median and 5th and 95th percentile changes interpolate within bins. The middle 90% band is **uncalibrated**. The change ceiling can be especially consequential as sea states change rapidly.

A window contains up to 32 hours. The first eight hours supply context. Loss is evaluated at wave tokens in the remaining 24 positions. Earlier tokens in the window cannot attend to later ones. The available context therefore ranges from nine to 32 hours. At inference its length depends on the UTC hour. Training rotates window alignment using an epoch-specific random phase. Missing origin or target heights do not enter the loss. Missing future heights do not suppress prospective estimates. Windows do not cross a year boundary and each eligible UTC target occurs at most once per epoch.

## Experimental design

Use the 2005–2023 files for fitting. Choose the minimum negative log likelihood on 2024 data, with at most 18 epochs and early stopping after four consecutive epochs without improvement. Compare estimates with the 2025 targets. The ridge baseline is fitted per station on earlier years. It has a different input set and can lose more hours when needed lags are absent. Persistence repeats the height measured six hours earlier. All three methods are scored only where the target and all estimates exist.

The [paired analysis](../backend/app/wave_model/compare.py) pools observations across stations before resampling. A block is a seven-day period starting January 1 at 00 UTC, including a shorter final block. Each of 4,096 draws resamples whole blocks, keeping the same dates together across sites. Within a draw, each available observation has equal weight. The reported percentile interval is suppressed for fewer than eight populated blocks. Positive gain denotes lower neural mean absolute error. The observed ≥3 m subset describes behavior conditional on the outcome. Its membership is unknowable at the forecast origin. One held-out calendar year does not establish performance in other climates, at new stations, or for extreme storms.

## Train and resume

Use the backend environment in `backend/` with sufficient CPU time and a fresh output path. The default implementation needs NumPy. It does not require TensorFlow, PyTorch or a GPU.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
run=$(mktemp -d)
echo "$run"
python -m app.wave_model.train --output "$run/fit" --epochs 18 --seed 519
```

If interrupted after a completed epoch, run the same command with `--resume`. The checkpoint records the optimizer state, epoch, seed and digest of the training archive. Use a single writer. Keep the code, runtime and archives fixed. The training pair count varies slightly with window alignment. Repeated epochs reuse observations.

To check gradient calculations, short sequences, missing observations, temporal isolation and the paired evaluation, run `python -m pytest -o addopts= -q tests/test_wave_model.py`. Comparisons with the packaged checkpoint and scientific validity are separate questions. The model is unsuitable for operational navigation or marine safety decisions.

## Held-out results from the packaged checkpoint

The run used seed 519 and stopped after epoch 14. Epoch 10 had the lowest 2024 validation loss. There were 23,286,819 training pairs across the 14 passes, with repeated observations. The [run report](../backend/app/wave_model/data/report.json) contains the full validation history. The [manifest](../backend/app/wave_model/data/manifest.json) records artifact, archive and source digests together with paired comparisons.

| 2025 sample | Shared station-hours | Transformer MAE | Ridge MAE | Persistence MAE | Neural band coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| All 15 stations | 111,273 | 0.1247 m | 0.1258 m | 0.1334 m | 91.95% |
| Observed height ≥3 m | 2,914 | 0.4731 m | 0.4533 m | 0.4669 m | 78.90% |

The network reduced mean absolute error by 6.52% relative to persistence overall. Its advantage over ridge was about **1.13 mm** on average, with a week-block 95% interval from 0.06 to 2.17 mm. Ridge had lower root mean squared error (0.1927 vs 0.1962 m). The network beat ridge by mean absolute error at nine of 15 stations.

**During the larger waves, ridge gave the lowest absolute error.** The network's mean error exceeded ridge by 1.98 cm (95% block interval 0.65 to 3.18 cm). Of 53 observed changes beyond the model’s ±2 m range, 52 had target heights of at least 3 m. Undercoverage and the change limit both warrant further work. Do not infer a switching rule based on the future observed height.

The paired table uses the released five-decimal predictions. Full precision training metrics can differ in the last reported digit. To inspect the comparison, open [the buoy lab](http://localhost:3005/geoantilles?view=buoys&station=41043&year=2025&month=8), select significant wave height, a six-hour lead and test year 2025. Toggle the pooled and higher-wave samples, then expand the hourly chart. Its time range always follows the selected station and month.

| Route under `/api/v1` | Contents |
| --- | --- |
| `GET /wave-model/status` | Training history, metrics, digest and scope warnings |
| `GET /wave-model/41043?month=8` | Hourly estimates and observations, source identity, four comparison groups |
| `GET /wave-model/41043/export.csv?month=8` | UTC timestamps, blanks for gaps, paired indicator, source and checkpoint hashes |

### Reproduce the release

Use the same NumPy environment as the training run. The release command recalculates test predictions from the selected weights, checks every saved station matrix, recalculates the paired results and publishes into an unused directory. It requires exact agreement. CPU or library changes can affect numerical reproducibility. The bundled regression test also reruns a full station with a small absolute tolerance.

```bash
python -m app.wave_model.release --run "$run/fit" --output "$run/verified"
python -m pytest -o addopts= -q tests/test_wave_model.py tests/test_wave_release.py
```
