# One-month atmospheric outlook

Can a simple model improve on the usual weather for a calendar month or the most recently observed anomaly? This retrospective experiment estimates next month's mean sea level pressure in hPa and air temperature at sigma 0.995 in °C. It compares all three methods on the same months and locations.

The inputs come from the [GeoAntilles reanalysis release](reanalysis.md), derived from NCEP/NCAR Reanalysis 1 provided by NOAA PSL, Boulder, Colorado, USA. They combine observations with a model. The 247 regional grid nodes cover land and ocean at 2.5° spacing. A grid node represents an area of a coarse model, even when named after a nearby place. The temperature refers to a near-surface atmospheric level of varying height. Use the [buoy archive](buoys.md) for sea surface measurements.

This experiment uses the final historical archive. Each forecast assumes the previous month's complete reanalysis is available. Operational data delays, revisions and changes in observing systems limit interpretation. The estimates cannot establish live performance or support navigation or weather warnings.

## Inspect the backtest

After the experiment has been published, request its report and one year near Hispaniola.

```bash
curl -fsS http://localhost:8000/api/v1/reanalysis/outlook
curl -fsS 'http://localhost:8000/api/v1/reanalysis/outlook/series?site=1&year=2024&field=air'
curl -fsS 'http://localhost:8000/api/v1/reanalysis/outlook/series?lat=17.5&lon=-72.5&exact=true&year=2024&field=slp&format=csv'
```

The series route accepts either a reference `site` from 0 through 5 or a `lat`, `lon` pair. The [site table](reanalysis.md#coverage-and-variables) gives the coordinates. Use signed degrees within 0–30° N and 90–45° W. Each axis selects the nearest grid coordinate and halfway ties go to the even index. Set `exact=true` to reject a point between nodes. There is no interpolation. JSON gives the submitted coordinates, selected coordinates, separation in kilometres and row-major node index. Row zero starts at 30° N, column zero at 90° W. For example, site 1 is row 5, column 7, node 102.

Choose `field=slp` or `field=air` and a target year from 2001 through 2025. Defaults are pressure and 2025. Each response has 12 rows. For January 2001, `origin` is `2000-12`. For February it advances to `2001-01`, so the February estimate can use January's realized conditions. These are rolling one-month estimates. The sequence does not represent a twelve-month forecast made in December.

| Property | Interpretation |
| --- | --- |
| `series[].actual` | Target month's archived mean, in field units |
| `series[].ridge` | Fitted estimate of the target mean |
| `series[].climatology` | Mean at that node for the target calendar month over available training years within 1948–1990 |
| `series[].persistence` | Target climatology plus the previous month's departure from its own training normal |
| `node_year_mae` | Descriptive mean absolute error for just the 12 selected months |
| `scores` | Pooled errors across **all 247 nodes and 300 test months**, identical to the field's report |
| `weights_sha256` | Identifies the model used to produce the series, also present in the CSV |

The report exposes `fields.slp` and `fields.air`. Each contains the selected penalty, validation MAE for each candidate in `penalties` order, annual test MAE for each method, and pooled scores. Inspect the annual values for changes across the record. Invalid selections return HTTP 422. A missing experiment, mismatched release or failed digest check returns HTTP 503. Requests never fit a model or contact an upstream service.

## Fixed evaluation protocol

The table gives counts for a complete archive. A release with gaps can have fewer training and validation targets. The test period and both test counts remain fixed.

| Period | Use | Target months | Node-months per field |
| --- | --- | ---: | ---: |
| 1948–1990 | Climatology, feature scaling and regression. The first year supplies lag history. | 504 | 124,488 |
| 1991–2000 | Select the ridge penalty for each field | 120 | 29,640 |
| 2001–2025 | Final comparison with both baselines | 300 | 74,100 |

1. Compute a separate monthly normal for each node and field over all available training years, up to 43. Compute separate normals for the global and latitude-belt means from the full grid. Each global or belt series uses the importer's spherical area weighting. The belt spans all longitudes and rows centered from 0° to 30° N. The archive explorer's 1991–2020 baseline is excluded from this experiment.
2. For target month *t*, form 30 predictors. At lags 1, 2, 3, 6 and 12 months, use both fields' anomalies at the local node and in the global and belt means. January targets retain December predictors across year and split boundaries. None of the target month's fields enter the predictor vector.
3. Pool training rows across nodes and months. Standardize each predictor using its training mean and population standard deviation. Near-constant columns use a divisor of one. Fit one shared linear mapping per target field from those predictors to the local target anomaly. Minimize mean squared error plus the penalty times the sum of squared coefficients. The intercept is unpenalized.
4. Evaluate the fixed penalties 10, 1, 0.1, 0.01, 0.001 and 0.0001 by validation MAE. Choose the smallest validation error independently for each field. Exact ties favor the larger penalty. Freeze all parameters before the test period. There is no refit on validation labels or adaptation during the test.
5. Add the target month's training normal to each predicted anomaly. Compare the estimates with the archived regional means. Each node and each month has equal weight. This metric describes the grid and gives equal weight to short and long months. It is not area weighted.

### Historical gaps

Version 1 of `index.json` keeps `first=1948` and `last=2025` as calendar bounds. An optional `years` list identifies the complete calendar years actually supplied, in strictly increasing order. Without the list the reader requires all 78 years. Both variables must have the same years, with sources ordered by field (`slp`, then `air`) and year. Each monthly array and both spatial references store 12 consecutive entries per listed year, January through December. The reader requires every year from 1991 through 2025, at least 10 earlier years and at least one consecutive pair of training years. It rejects missing or invalid measurements inside a supplied block.

The reader restores the 1948–2025 calendar and leaves every omitted year empty. It never interpolates or joins observations across a gap. Training normals use every supplied training year, including years that can only supply lag history. Regression and validation use a month only if its target and all five lag months exist. Because the model uses a 12-month lag, the first year following any gap provides history but no target rows. For example, if 1990 is missing, validation uses 1992–2000 and the 1991 observations supply lagged inputs for 1992. The model still scores every month of 2001–2025.

For a partial release, both the report and JSON series include a `coverage` object. A complete release retains the original response shape.

| Coverage field | Meaning |
| --- | --- |
| `years`, `missing_years` | Included and omitted years within the 1948–2025 calendar |
| `training_years` | Years used for all monthly normals |
| `training_target_years` | Years supplying regression labels and predictor normalization rows |
| `validation_target_years` | Years scored during penalty selection |

The report's `train` range spans the first and last years used for normals. Its `validation` range spans the eligible validation targets. For exact membership use the lists above. The per-field counts `training_targets` and `validation_targets` equal 12 × 247 times the corresponding number of eligible target years. Archive hashes include the year list in `index.json` and both compact array files. The API verifies coverage, counts and annual test labels against the calendar before serving a report. Changes to historical coverage can affect both the fitted model and its baselines, even though the test dates stay fixed.

## Read a gain and its interval

For each baseline, `gain` is its MAE minus ridge MAE. Positive values favor ridge. Negative values favor the baseline. The unit is hPa or °C. `gain_pct` divides the gain by the baseline MAE and multiplies by 100. It is null for a zero baseline error. Both MAE and root mean square error are available for every method.

For the paired 95% interval, first average the difference in absolute errors across all nodes at each target time. Average the 12 months in each calendar year. Resample the 25 annual blocks with replacement 4,096 times using NumPy seed 1948 and retain the 2.5th and 97.5th percentiles of the resulting mean gains. Every draw keeps all nodes and months of a sampled year together. This avoids treating 74,100 correlated grid values as independent draws.

An interval spanning zero leaves the direction of improvement uncertain. This interval describes a **pooled MAE difference**. Individual predictions have no uncertainty bands in this experiment. Year blocks preserve within-year dependence but can miss multi-year persistence, secular change and uncertainty in model selection. Avoid selecting a different model based on these test scores and reporting the same period as a fresh holdout.

## Reproduce the experiment

Run from `backend/` with the backend dependencies and a published reanalysis archive that meets the coverage requirements above. The training process reads only local files. Choose a new output directory.

```bash
OPENBLAS_NUM_THREADS=1 python -m app.reanalysis.outlook \
  --archive app/reanalysis/data --output app/reanalysis/data/outlook
```

To reproduce an existing release, write to a fresh scratch directory and compare reports. The script records Python and NumPy versions. Small floating-point differences are possible across linear algebra libraries.

```bash
work=$(mktemp -d)
OPENBLAS_NUM_THREADS=1 python -m app.reanalysis.outlook --output "$work/outlook"
OPENBLAS_NUM_THREADS=1 python -m pytest -o addopts= -q tests/test_outlook.py
```

| File | Contents |
| --- | --- |
| `outlook/report.json` | Protocol, scores, annual results, software versions and SHA-256 for the training module, archive files and weights |
| `outlook/weights.npz` | Training climatology, predictor centers and scales, intercepts, coefficients and selected penalties |
| `outlook/manifest.json` | SHA-256 of the report |

The weight arrays use field order `slp`, `air`. The climatology has shape 12 × 249 × 2. The final two locations are global and belt means. The 30 × 2 coefficient matrix follows the exact feature order in the report. Load with `allow_pickle=False`. Keep all three output files together under `app/reanalysis/data/outlook/` when serving the matching release. The API verifies the code, data and model digests and caches successful reads. Rebuild after changing the training module or source release.

The tests use deterministic generated arrays in temporary directories. They check lag indexing, December rollover, historical gaps, training-only preprocessing, the regression solution, paired resampling, grid lookup, artifact integrity and the JSON and CSV contracts. Fixture errors are software checks and provide no evidence about atmospheric skill.
