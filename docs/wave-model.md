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
