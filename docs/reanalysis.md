# GeoAntilles atmospheric reanalysis

The archive places a Caribbean location or a historical Atlantic storm in its regional weather context. It uses [NCEP/NCAR Reanalysis 1](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html) and the National Hurricane Center’s [Atlantic HURDAT2 best tracks](https://www.nhc.noaa.gov/data/#hurdat). The atmospheric fields combine observations with a weather model. They describe historical conditions on a coarse grid and provide no live forecast.

**Start with the [measured coverage and model results](atmosphere-results.md).** The calendar below describes the full source product. Availability in this checkout is recorded in the bundled index. It also appears in the app. Read the [buoy pressure comparison](buoy-reanalysis.md) for a check against a second source.

## Example near Haiti

Hurricane Beryl passed south of Hispaniola in July 2024. Compare the following two requests on a running backend.

```bash
curl -fsS 'http://localhost:8000/api/v1/reanalysis/storms/AL022024'
curl -fsS 'http://localhost:8000/api/v1/reanalysis/synoptic?site=1&year=2024&month=7'
```

At 06:00 UTC on July 3, HURDAT2 places the center at 16.3° N, 73.5° W with a central pressure of **946 hPa**. The corresponding reanalysis node is at 17.5° N, 72.5° W. The [2024 pressure file](https://downloads.psl.noaa.gov/Datasets/ncep.reanalysis/surface/slp.2024.nc) and [2024 air temperature file](https://downloads.psl.noaa.gov/Datasets/ncep.reanalysis/surface/air.sig995.2024.nc) give example reference values of **1,010.70 hPa** and **28.05 °C** at that node. The storm and station time series should return identical gridded values at that instant.

The pressure difference illustrates the importance of spatial scale. The storm center and grid node are in different places, and the 2.5° model grid cannot resolve the eyewall. Subtracting these pressures would give a misleading estimate of model error. At Beryl’s July 1 landfall at 15:20 UTC, the best track remains available and the atmospheric fields are empty because no reanalysis time matches.

## Coverage and variables

The source study window covers complete calendar years from 1948 through 2025. [NOAA PSL reports](https://psl.noaa.gov/data/reanalysis/reanalysis.shtml) that production ended on March 17, 2026. The partial final year is excluded.

| API field | Annual source | Conversion | Interpretation |
| --- | --- | --- | --- |
| `slp` | `slp.YYYY.nc` | Pa ÷ 100 → hPa | Mean sea level pressure at the grid node |
| `air` | `air.sig995.YYYY.nc` | K − 273.15 → °C | Air temperature at sigma 0.995, a near-surface model level whose height varies |

Use [hydrography](hydrography.md) or [buoy observations](buoys.md) for water temperature. The atmospheric air field has no fixed measurement height and should not be labeled as sea surface temperature.

Each of 156 annual field files provides four times per day at 00, 06, 12 and 18 UTC. There are 113,960 times per field after including leap days. Each time contains 73 latitude rows and 144 longitude columns. The complete input therefore spans **2,395,895,040 model values** across both fields. This count describes the source grids. Nearby cells and adjacent times are correlated. The release stores a much smaller set of summaries and samples, and the importer trains no model.

| Retained product | Spatial coverage | Temporal coverage |
| --- | --- | --- |
| Regional grid | 247 nodes from 0° to 30° N and 90° to 45° W | 12 means, minima, maxima and population standard deviations per complete year, node and field |
| Global and latitude-belt references | All longitudes, using spherical cell areas | One mean per month and field |
| Six reference nodes | Coordinates below | All four daily times |
| Storm context | Global grid at each eligible Atlantic best-track fix | Only exact UTC matches during the study period |

The six reference sites are grid locations. A site label does not imply a weather station or buoy at the node.

| Site | Region | Latitude | Longitude |
| ---: | --- | ---: | ---: |
| 0 | Western Hispaniola | 20.0 | −72.5 |
| 1 | South of Hispaniola | 17.5 | −72.5 |
| 2 | Mona Passage region | 17.5 | −67.5 |
| 3 | North of Puerto Rico | 20.0 | −65.0 |
| 4 | Central Caribbean | 15.0 | −75.0 |
| 5 | Western Caribbean | 17.5 | −85.0 |

## Read the API

All routes use GET under `/api/v1/reanalysis`. Requests read local files. The last four routes also accept `format=csv`. JSON retains additional context such as source metadata and explanatory notes. Keep the source manifest alongside exported CSV files.

| Path after the prefix | Result |
| --- | --- |
| Empty path | Catalog, field units, coverage, baseline, site order and release file hashes |
| `/sources` | One record per annual source with URL, byte length, SHA-256, time and grid counts, storm matches and track digest |
| `/series?lat=18.5&lon=-72.3&field=slp&month=7` | July statistics and anomalies across years, selected coordinates and distance from the request |
| `/grid?year=2024&month=7&field=air` | All 247 regional means and anomalies for a single month |
| `/synoptic?site=1&year=2024&month=7` | Six-hourly pressure and temperature at one reference site |
| `/storms/AL022024` | Each best-track fix with its original pressure, wind, matched grid coordinates, separation and atmospheric fields |

Coordinates use signed degrees, with western longitudes negative. Months are numbered 1–12. The regional routes select the nearest coordinate independently along each grid axis. Halfway ties go to the even grid index. Distances use a spherical Earth with radius 6,371 km. No spatial interpolation, land mask or coastline constraint applies. Check the selected node and separation before interpreting coastal data.

The catalog lists `years`, `missing_years` and a `complete` flag. A missing year remains an explicit null-valued row in a monthly series. Grid and site requests for that year return HTTP 404. Storm rows distinguish `matched`, `missing_year`, `non_synoptic` and `outside_period`.

Malformed parameters return HTTP 422. A well-formed storm ID absent from HURDAT2 returns 404. A missing or inconsistent atmospheric release can return 503. A known storm before 1948 still has its original best track, with empty atmospheric fields.

## How the summaries are computed

1. **Screen inputs.** The [importer](../backend/app/reanalysis/build.py) checks coordinates, calendar coverage, six-hour spacing, field dimensions, floating-point encoding, units and vertical level. It rejects unhandled scale or offset metadata, nonfinite values, pressures outside 75,000–120,000 Pa and temperatures outside 150–370 K. These broad limits catch many fill values and encoding errors. They do not establish measurement accuracy.
2. **Reduce each month.** All available model times in a complete month receive equal weight. Monthly extremes are extrema of those snapshots. A peak between snapshots can be missed. Standard deviation uses the population divisor and represents variation within that month.
3. **Compute spatial references.** The importer averages over time and longitude at each latitude, then weights rows by the sine difference of their latitude boundaries. Polar rows extend only halfway to the next parallel. The latitude belt uses whole rows centered from 0° to 30° N, including their edges at 1.25° S and 31.25° N. Its footprint covers about 27.03% of the globe. The belt spans all longitudes and includes land.
4. **Compute anomalies.** For each location and calendar month, the [API](../backend/app/reanalysis/api.py) subtracts the arithmetic mean of that same month over 1991–2020 inclusive. All 30 years have equal weight. The global and belt anomalies each use their own reference mean. A single anomaly cannot establish a long-term trend.
5. **Join storm fixes.** Each fix uses its own UTC year, including storms that cross New Year. The lookup key combines the storm ID and zero-based fix index. Only 00:00, 06:00, 12:00 and 18:00 UTC qualify. Other fixes remain visible without inferred atmospheric values. HURDAT2 wind and central pressure retain their independent missing-value indicators. JSON uses nulls and CSV uses blank fields.

Regional statistics, reference-site values and track samples use signed 16-bit hundredths. For pressure levels, decode as `1000 + stored / 100` hPa. Pressure standard deviation and all temperature statistics use `stored / 100`. Global and belt means use 32-bit floating-point values in the displayed units. Monthly statistics and individual site samples are rounded separately. Recalculating a monthly statistic from exported samples can change the last decimal place.

**Historical limitations.** Observing networks and assimilation inputs changed over the record. During the early years through mid-1957, upper-air analysis times differed by three hours and short forecasts were also saved at standard synoptic times. Satellite coverage changed substantially from 1979. The [project’s observing-system history](https://weather.ou.edu/~ekalnay/Reanalysis%20paper/REANCLOS1.html) describes both transitions. Examine continuity and compare independent records before attributing a trend. Best tracks can also change after post-season review. Fix counts depend on the pinned release and include correlated points on the same storm.

## Rebuild and check a candidate

Use Python 3.11 or later with the backend dependencies, pytest and `h5py` for the NetCDF4 importer. Run from `backend/`. The unit tests can run without the published archive.

```bash
python -m pytest -o addopts='' -q tests/test_reanalysis.py -k 'not TestPublishedArchive'
work=$(mktemp -d)
python -m app.reanalysis.build --cache "$work/annual" --first 2024 --last 2024
python -m app.reanalysis.build --cache "$work/annual" --publish "$work/release"
```

The first import is a one-year trial. The second reuses the two cached files and downloads the remaining years. Expect several gigabytes of network transfer. Only one raw annual file is buffered at a time. The importer reads it in monthly slabs and retains compact annual NPZ files. Retry with the same cache directory after an interruption. A partial import may use `--first`, `--last` or `--fields slp`. Publication always requires all years and both fields, with consistent storm keys.

The builder writes `slp.npz`, `air.npz` and finally `index.json`. Check the staged files without changing the running service.

```bash
python - "$work/release" <<'PY'
import sys
from pathlib import Path
import pytest
from app.reanalysis import api

api.DATA = Path(sys.argv[1]).resolve()
raise SystemExit(pytest.main(["-o", "addopts=", "-q", "tests/test_reanalysis.py"]))
PY
```

The published archive tests require both variables and the complete listed years. It checks source coverage, file loading, calendar alignment, anomaly baselines, grid and series agreement, independent storm-to-site comparisons and CSV output. For the pinned Atlantic track file, the expected totals for an uninterrupted 1948–2025 release are 33,574 eligible fixes and 608 fixes that fall on one of the six retained nodes. These checks assess indexing and consistency within the source products. Physical accuracy requires separate observations.

To build a reduced release when some early downloads cannot be retrieved, run `python -m app.reanalysis.build --cache "$work/annual" --publish-available "$work/paired"`. This command makes no network requests and reads only complete pressure/temperature pairs. All of 1991–2025 and at least ten earlier years must be present. The [outlook study](atmospheric-outlook.md) also requires consecutive training years. Keep paired-year releases separate from the full release. Do not fill gaps by interpolation.

Compare `index.json` with the prior release, including each upstream digest. Resuming checks the annual archive’s integrity, version, field, year and track digest. It cannot detect a newly revised upstream file when the old reduction remains cached. Use a fresh cache for an upstream refresh. Record the code revision, Python and package versions, download dates, annual source URLs and digests. A source revision can require a review of the example values and expected counts.

Rebuild the [outlook](atmospheric-outlook.md) and [exercise audit](atmosphere-exercises.md) for every replacement archive. Deploy the three files and matching outlook directory together under `backend/app/reanalysis/data/` and restart the backend so its in-memory cache reflects the new release. Keep the previous release for rollback. Run `python -m pytest -o addopts='' -q tests/test_reanalysis.py` against the installed files.

## Attribution and references

NCEP/NCAR Reanalysis 1 data provided by the NOAA Physical Sciences Laboratory, Boulder, Colorado, USA, through [PSL](https://psl.noaa.gov/). AURORA-NAV computes the regional reductions, area-weighted references, anomalies and track joins. Credit both NOAA providers when reproducing combined results. Include the years, variables, grid, baseline and source digests. These derived products carry no NOAA endorsement.

- NOAA PSL. [NCEP/NCAR Reanalysis 1](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html), [annual surface fields](https://downloads.psl.noaa.gov/Datasets/ncep.reanalysis/surface/). This subset uses `slp` and `air.sig995` for 1948–2025.
- Kalnay, E., et al. (1996). [The NCEP/NCAR 40-Year Reanalysis Project](https://journals.ametsoc.org/view/journals/bams/77/3/1520-0477_1996_077_0437_tnyrp_2_0_co_2.xml). *Bulletin of the American Meteorological Society*, 77, 437–471.
- Kistler, R., et al. (2001). [The NCEP–NCAR 50-Year Reanalysis](https://weather.ou.edu/~ekalnay/Reanalysis%20paper/REANCLOS1.html). *Bulletin of the American Meteorological Society*, 82, 247–268. See the discussion of changes to observing times and networks.
- NOAA National Hurricane Center. [Atlantic HURDAT2, 1851–2025, September 23, 2026 release](https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt) and [format documentation](https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atlantic.pdf). The [storm importer](../backend/app/storms/archive.py) pins the source digest.

### Resuming long transfers

When annual downloads time out, specify a dedicated temporary directory. This command keeps up to one partial NetCDF file at a time during normal operation.

```bash
python -m app.reanalysis.build --cache /data/annual --resume-dir /data/partial \
  --range-mib 4 --first 1948 --last 1952
```

The server must supply a strong ETag and exact byte ranges. The downloader checks each range and records a SHA-256 digest of the local prefix. Repeating the command verifies that prefix and uses an If-Range request. A change in source version, byte count or local digest stops the download. Examine the cause and move the affected download and receipt to a separate directory before starting that field again. The importer deletes its temporary download and receipt only after successful reduction. Keep one writer per field and year, and use one publisher after all annual products have passed validation. Allow space for interrupted transfers as well as the annual cache. The receipt checks consistency and does not replace independent source verification.
