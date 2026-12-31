# GeoAntilles atmospheric results

[Open the July 2024 pressure study near Hispaniola](http://localhost:3005/geoantilles?view=air&lat=17.5&lon=-72.5&air_year=2024&air_month=7&air_field=slp&air_site=1) after starting the app. Switch to temperature to see how the same node compares with the Caribbean latitude belt and global means. Choose a date in 2001–2025 to inspect estimates and download the matching test year. The map uses a 1991–2020 reference period. The prediction experiment has its own earlier reference period.

## Included data

The [local manifest](../backend/app/reanalysis/data/index.json) binds 156 annual source files to SHA-256 digests. The importer processed **2,395,895,040 values** from the global grids. These are six-hourly estimates from [NCEP/NCAR Reanalysis 1](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html), provided by NOAA PSL, Boulder, Colorado, USA. They are correlated in time and space. A grid value is neither an independent observation nor a language-model token.

| Measure | Included in this release |
| --- | ---: |
| Complete years within 1948–2025 | 78 |
| Calendar years omitted | None |
| UTC instants per variable | 113,960 |
| Months per regional node | 936 |
| Regional nodes | 247 |
| Reference nodes retaining six-hourly series | 6 |
| Exact-time matches to Atlantic storm fixes | 33,574 |

The release includes every month from January 1948 through December 2025. Use [source checks and rebuild instructions](reanalysis.md) for a new release. Comparisons are limited to the documented coverage.

## One-month prediction errors

The [frozen ridge models](../backend/app/reanalysis/data/outlook/report.json) use 124,488 training and 29,640 validation node-months per variable. A year needs a preceding year for the twelve-month lag. Scores cover 74,100 held-out node-months per variable from January 2001 through December 2025. The table gives mean absolute error, so smaller values are better.

| Variable | Ridge | Training climatology | Persistence of anomaly | Lower error vs persistence |
| --- | ---: | ---: | ---: | ---: |
| Pressure (hPa) | 0.7197 | 0.7788 | 0.8741 | 17.65% |
| Air at sigma 0.995 (°C) | 0.3489 | 0.7702 | 0.3766 | 7.37% |

See the [evaluation protocol](atmospheric-outlook.md) for annual results and paired uncertainty intervals. This is a retrospective backtest using final reanalysis data. Reporting delays, field performance and operational forecast skill remain untested.

The [separate buoy study](buoy-reanalysis.md) matched 2,006 sufficiently observed months to monthly grid pressure. Its [machine-readable summary](measurements/buoy-pressure.json) includes exclusions and results by station. Input observations may overlap with the atmospheric analysis.

## Training data verification

The [annual audit](measurements/atmospheric-exercises.json) covers **462,384 atmospheric QA records**. It prepared a separate temporary SQLite database for each year, checked the serialized messages and discarded the temporary files after verification. The deterministic exercises ask for arithmetic using monthly summaries supplied in each question.

| Split | Years | Questions |
| --- | --- | ---: |
| Training | Available years through 1990 | 254,904 |
| Validation | 1991–2000 | 59,280 |
| Held out | 2001–2025 | 148,200 |

[Generate the exercises locally](atmosphere-exercises.md). The atmospheric set is separate from the existing atlas and reference training corpus. Neither the count of questions nor the grid size establishes model quality. No language model has been trained on the held-out questions as part of this study.
