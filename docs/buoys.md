# Caribbean buoy observations and wave hindcasts

The GeoAntilles buoy archive lets a researcher inspect historical conditions, see where instruments stopped reporting, and ask whether a trained model beat a simple baseline at the same place and time. The data and fitted coefficients ship with the backend. Opening an archive page does not contact NOAA or start training.

This is a retrospective research product. Do not use it for navigation, warnings, legal evidence, emergency response or vessel control. It has no live feed. Forecasts on this page replay past conditions using a quality-controlled archive that may have been revised after initial publication.

## Explore the measurements

The example covers [station 41043 northeast of Puerto Rico](https://www.ndbc.noaa.gov/station_page.php?station=41043). Its August 2025 archive has 743 valid hourly wave bins out of 744, with a maximum hourly mean significant height of 8.57 m. That value describes the sea state. Individual waves can be larger.

```sh
curl -fsS http://localhost:8000/api/v1/buoys
curl -fsS 'http://localhost:8000/api/v1/buoys/41043?year=2025&month=8&horizon=6'
curl -fsS 'http://localhost:8000/api/v1/buoys/41043/export.csv?year=2025&month=8&horizon=6' -o waves.csv
curl -fsS http://localhost:8000/api/v1/buoys/41043/provenance
curl -fsS http://localhost:8000/api/v1/buoys/benchmark
```

| Query | Interpretation |
| --- | --- |
| Inventory | Station IDs, coordinates from the final archived year, available years and months with at least one wave observation. |
| Station month | UTC hourly series, summary, matching calendar month across years, and annual metrics only for the test year. The selected year's nominal coordinates are `source_lat` and `source_lon`. |
| CSV | One row per UTC hour, including empty hours. The raw source digest accompanies each row. |
| Provenance | Original file URLs and digests, annual coordinates, quality counts, fitted coefficients, sample counts, calibration radii and holdout errors. |
| Benchmark | Each station and the pooled results for four leads. Pooled errors weight observations equally, so stations with longer records contribute more. |

### Coverage

The bundled release covers 15 stations and 268 station-years. The importer read 8,015,556 timestamp rows across 449,950,312 source bytes. Those rows contained 25,002,039 retained scalar readings across the five variables. After hourly aggregation, 2,029,251 station-hours contain at least one field and 1,924,215 contain wave height.

The archive follows the years present in the [NDBC standard meteorological catalog](https://dods.ndbc.noaa.gov/thredds/catalog/data/stdmet/catalog.html) from 2005 through 2025 at the selected sites. The stations cover Puerto Rico, the US Virgin Islands, the central and western Caribbean, and the adjacent Atlantic. Observations represent individual instruments. There is no spatial interpolation to Haiti or other unsampled areas.

Records are irregular. For example, 42059 has wave observations only in April and May 2025. Its other months in that year return missing values. Coverage and station positions vary by year and sensor, and changes in sampling interval and equipment limit trend interpretation.

## What the values mean

See the [NDBC field definitions](https://www.ndbc.noaa.gov/faq/measdes.shtml), [archive naming conventions](https://dods.ndbc.noaa.gov/) and a [station-year catalog example](https://dods.ndbc.noaa.gov/thredds/catalog/data/stdmet/41043/catalog.html). Each source is a station-year NetCDF file, such as [41043h2025.nc](https://dods.ndbc.noaa.gov/thredds/fileServer/data/stdmet/41043/41043h2025.nc).

| API column | NetCDF field | Units | Screening range |
| --- | --- | --- | --- |
| `wave_m` | `wave_height` | m, significant wave height | 0–40 |
| `wind_ms` | `wind_spd` | m/s, measured wind speed | 0–95 |
| `sst_c` | `sea_surface_temperature` | °C, near-surface water | −3–45 |
| `period_s` | `dominant_wpd` | s, dominant period | 0.1–60 |
| `pressure_hpa` | `air_pressure` | hPa, sea level | 800–1,100 |

The importer checks station identity, time units, variable units and dimensions, and annual coordinates. It masks nonfinite samples and declared missing or fill values. Additional broad physical screens are project choices, separate from the provider's quality checks. A missing field remains empty. Files with incompatible schemas fail the build.

Eighty annual files begin at 23:50 UTC on the preceding December 31. The importer counts and excludes observations outside the calendar year, allowing at most an hour of boundary overlap. Larger date mismatches fail the import. `raw_rows` counts timestamp records inspected, including any edge overlap. Each field reports valid, missing and excluded counts. Repeated timestamps are averaged first, then distinct valid timestamps in each UTC hour receive equal weight. `hourly_rows` counts bins with at least one retained field. `wave_hours` counts bins with valid wave height. Multiple sensors measured at the same time do not count as independent records.

The timestamp labels the start of the hour. Pressure is rounded to 0.1 hPa, other fields to 0.01 in their native units. These storage increments do not imply instrument accuracy. The packed station archives use little-endian signed 16-bit integers, one matrix per year in the order above, and −32768 for missing cells. Only numeric arrays are loaded. Each matrix is checked against its recorded SHA-256 digest before use.

Monthly summaries use the available hourly means of each field, with no gap filling. For wave energy per unit area the calculation uses the mean of hourly `1025 × 9.80665 × Hs² / 16` in J/m², following the random-wave approximation described in [the Puerto Rico and Virgin Islands wave resource study, equation 2](https://repository.library.noaa.gov/view/noaa/57798/noaa_57798_DS1.pdf). Averaging height within an hour before squaring smooths short fluctuations. This estimate says nothing about extractable power.

The station-month response also reports a same-month reference for each sensor in `seasonal_context`. Only earlier years with at least 75% of that month's hours measured count. The reference is the equally weighted mean of at least five qualifying monthly means. The anomaly is the selected month's mean minus that reference and requires the selected month to pass the same coverage screen. These thresholds are descriptive project settings. Sampling gaps can still bias the comparison, so avoid treating this short record as a standard climate normal.

## Wave model and validation

The released model uses direct ridge regression for change in significant wave height. Each station has its own fit at 3, 6, 12 and 24 hours. A six-hour lead means the target UTC bin starts six hours after the origin bin starts. Features use the completed origin bin and earlier bins. The series aligns forecasts to **target time**. Every historical forecast is compared with persistence, the observed height in its origin bin.

- Training ends on December 31, 2023. No label, lag or feature window crosses a calendar-year boundary. Annual matrices retain gaps so lags remain exact.
- A wave model uses current height centered at 2 m, changes over 1, 3, 6, 12 and 24 hours and annual sine and cosine terms. All those wave bins must be present.
- A second fit adds wind speed centered at 7 m/s and scaled by 5, its square, wind changes over 3 and 12 hours scaled by 5, dominant period centered at 8 s and scaled by 5, and a 3-hour pressure change scaled by 4 hPa. It runs when the additional inputs are present. Otherwise the wave model supplies the forecast. The two training sets overlap.
- Each fit accumulates cross-products one year at a time, uses a fixed penalty of 24 with an unpenalized intercept and requires at least 512 complete training pairs. Predicted heights are clipped at zero.
- The 2024 calibration year supplies a station- and lead-specific 90% nominal absolute-error interval. For n valid calibration errors, use the absolute error at one-based rank `ceil(0.9 × (n + 1))` in ascending order. At least 100 pairs are required. Lower bounds stop at zero. Serial dependence and shifting conditions mean actual coverage can differ.
- Testing uses 2025 only. Predictions can be displayed even where the later measurement is missing. Only observed targets with both predictions enter error metrics. Skill is the percentage reduction in mean absolute error (MAE) versus persistence. A negative value means persistence performed better.
- Per-site `gain_interval_m` is the 2.5th to 97.5th percentile of 1,000 paired bootstrap estimates of persistence MAE minus model MAE. Nonempty consecutive seven-day blocks anchored to January 1 are resampled, preserving the paired hours within each sampled block. Fewer than eight blocks yield no interval. This describes variability within one year, without guaranteeing performance under future weather or independent deployments.

### Results on held-out hours in 2025

| Lead | Matched hours | Model MAE | Persistence MAE | MAE gain | Model RMSE | Interval coverage | Sites with lower MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 h | 111,388 | 0.0876 m | 0.0918 m | 4.61% | 0.1316 m | 89.76% | 13/15 |
| 6 h | 111,273 | 0.1258 m | 0.1334 m | 5.67% | 0.1927 m | 90.21% | 15/15 |
| 12 h | 111,127 | 0.1797 m | 0.1931 m | 6.93% | 0.2780 m | 90.84% | 14/15 |
| 24 h | 110,861 | 0.2473 m | 0.2735 m | 9.57% | 0.3775 m | 91.21% | 14/15 |

Scores across horizons share timestamps and must not be added to count observations. The pooled benchmark uses per-station errors rounded to six decimal places. `at_least_3m` reports the subset where the **observed target** reached at least 3 m. This subset shows the cost of relying on average errors when conditions are unusual.

For the 2,907 paired 24-hour targets with observed height at least 3 m, model MAE was 1.1003 m and persistence MAE was 1.1005 m. The methods performed almost identically for this subset. The short 42059 record illustrates another limitation. At that site persistence beat the model at both 12 and 24 hours.

### Out-of-year and out-of-network checks

The [validation report](../backend/app/buoys/data/validation.json) repeats the six-hour comparison for each test year below. In each run, training ends two years before the test year, and the immediately preceding year sets the interval. Stations with a missing calibration or test year are excluded for that run. The folds share historical data, so their estimates are correlated.

| Test year | Sites | Paired targets | Local model MAE | Persistence MAE | MAE gain |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2021 | 14 | 96,350 | 0.1314 m | 0.1389 m | 5.41% |
| 2022 | 13 | 91,641 | 0.1330 m | 0.1404 m | 5.30% |
| 2023 | 13 | 97,337 | 0.1312 m | 0.1368 m | 4.10% |
| 2024 | 15 | 113,128 | 0.1285 m | 0.1362 m | 5.67% |
| 2025 | 15 | 111,273 | 0.1258 m | 0.1334 m | 5.67% |

A separate transfer test fits one model to 11 offshore stations through 2023. It withholds all four CARICOOS stations from fitting and calibration, then tests their 2025 observations using local history available at each origin. Across 32,772 matched six-hour targets, the offshore model's MAE was 0.1348 m versus 0.1174 m for persistence. **The offshore model made larger errors on the coastal network.** The public station series uses local fits. A new site needs its own evaluation before these results can be generalized.

## Reproduce or extend the release

Run these commands from `backend/` with the backend's Python dependencies. Each build writes to a new directory. The first example needs no network and recomputes the coefficients and scores from the shipped hourly matrices.

```sh
OPENBLAS_NUM_THREADS=1 python -m app.buoys.build --retrain --output /tmp/ndbc-refit
OPENBLAS_NUM_THREADS=1 python -m app.buoys.validate --bundle /tmp/ndbc-refit --output /tmp/ndbc-refit/validation.json
python -m pytest -o addopts='' -q tests/test_buoys.py
```

To rebuild directly from NOAA, run the importer with a persistent cache. Choose an already completed calendar year as the holdout. A later NOAA revision may change a source digest.

```sh
python -m app.buoys.build --cache /tmp/ndbc-cache --output /tmp/ndbc-rebuilt
python -m app.buoys.build --cache /tmp/ndbc-cache --offline --output /tmp/ndbc-cached
python -m app.buoys.build --discover --stations 41043 42058 --start-year 2014 --test-year 2025 --cache /tmp/ndbc-cache --output /tmp/ndbc-subset
```

The loader streams each download to a temporary file under a 32 MiB cap. It stores a verified compressed shard per station-year and reuses completed shards after interruption. A local file named `41043h2025.nc` in the cache is an alternative to the network. `--refresh` rebuilds shards from local NetCDF files where present and downloads the rest. `--discover` looks up available years in NOAA's catalogs for selected five-digit stations. It omits rolling `9999` files. A release requires training data plus consecutive calibration and test years for each selected station. Confirm instrument definitions and data-use terms before distributing extracts from additional providers.

The output directory is published only after all selected stations succeed. For a full release, regenerate the validation report using the new bundle, inspect the catalog, scores and digests, replace the whole `app/buoys/data/` directory with the verified bundle, then rebuild or restart the backend to clear cached station summaries. Keep the prior directory for rollback.

For downstream research, export a separate compressed feature table for each split and horizon. This operation reads one station-year at a time. It defaults to training data.

```sh
python -m app.buoys.export --stations 41043 --horizon 6 --partition train --output /tmp/41043-train.csv.gz
python -m app.buoys.export --stations 41043 --horizon 6 --partition test --output /tmp/41043-test.csv.gz
```

Each row carries its origin, target, measured height at both times, causal features and source digest. Use `target_wave_m` only as the prediction label. Set aside the test file until the analysis is fixed. These are numeric research data. The wave predictor is distinct from the platform's language model.

## Credits and permitted use

Source data were accessed on December 30, 2026 through NOAA's National Data Buoy Center. This archive and the derived models were prepared by AURORA-NAV. NOAA and the National Weather Service do not endorse or certify them. Follow the [NWS reuse notice](https://www.weather.gov/disclaimer) and the conditions of contributing networks.

CARICOOS, the University of Puerto Rico, the University of the Virgin Islands and partners contribute coastal observations. The IOOS records for [San Juan](https://data.ioos.us/dataset/caricoos-buoy-pr2-san-juan-pr-meteorological-data), [Ponce](https://data.ioos.us/dataset/caricoos-buoy-pr1-ponce-pr-meteorological-data1), [Vieques](https://data.ioos.us/dataset/caricoos-buoy-pr3-vieques-pr-wave-data) and [St. John](https://data.ioos.us/dataset/caricoos-buoy-vi1-st-john-usvi-meteorological-data1) describe free redistribution, accuracy limitations and lack of warranties. Keep the measurement extracts freely available with their attribution and restrictions. The CARICOOS collection is also described by [Capella and CARICOOS, NOAA NCEI](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.nodc%3AIOOS-CARICOOS).
