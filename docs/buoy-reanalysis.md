# Comparing buoy and reanalysis pressure, 2005–2025

**Across 2,006 well-covered station-months, the grid averaged 0.100 hPa higher than the buoys.** The mean absolute difference was 0.379 hPa. The small signed average hides differences of both signs. For example, the mean grid-minus-buoy difference was −0.735 hPa at station 41043 and +0.275 hPa at 42057. Those stations cover different months, positions and distances from the grid.

The comparison uses the pressure field common to both releases. The [NDBC archive](buoys.md) retains `air_pressure` in hPa, documented as sea-level pressure, and the [atmospheric archive](reanalysis.md) retains NCEP/NCAR Reanalysis 1 mean sea-level pressure in hPa. The buoy temperature field measures surface water. The atmospheric temperature field represents air at sigma 0.995. Both temperature fields are excluded.

## Reproduce the study

Run from `backend/` with the project dependencies. The command reads the packaged archives and prints JSON to standard output. No database, server, training run or download is needed.

```bash
OPENBLAS_NUM_THREADS=1 python -m app.reanalysis.buoy_study
OPENBLAS_NUM_THREADS=1 python -m app.reanalysis.buoy_study --stations 41043 --first 2025 --last 2025 --details > pressure-41043.json
python -m pytest -o addopts='' -q tests/test_buoy_study.py
```

- `--first` and `--last` select inclusive years within 2005–2025. `--stations` accepts one or more unique station IDs. Omitting it selects every station.
- `--buoys` and `--reanalysis` select alternate local bundle directories. Both complete and compact atmospheric releases use their published year labels. The requested reanalysis years must all be present.
- `--details` adds `records` ordered by station and year, with separate station and grid coordinates, separation, annual URLs and SHA-256 digests, and twelve monthly rows. Station summaries list missing years separately. A requested station with no usable pairs has null statistics.
- The report includes the source index digests, the pressure archive digest and each selected station’s metadata digest. The reader verifies the packed hourly arrays, pressure quality counts and the published grid file against their manifests. The original annual NetCDF digests are provenance from ingestion. No source files are fetched to recheck those digests.

## Pairing rule

1. Read the station’s nominal coordinates for the individual source year. Select the nearest coordinate on each axis of the 2.5° regional grid, breaking halfway ties toward the even grid index. Report spherical separation using a 6,371 km radius. Coordinates outside the region fail the comparison. There is no interpolation or coastline adjustment. For example, station 41046 maps to 70° W in 2007 and 67.5° W in 2025.
2. Use each calendar month in UTC with leap days included. Count valid hourly pressure bins independently of waves and other sensors. Require at least 95% of the month’s hourly bins and **all** bins starting at 00, 06, 12 and 18 UTC every day. These are study choices. They keep the same four daily time slots as the monthly grid mean and allow a comparison with all available hourly observations. There is no gap filling.
3. Average those four buoy bins per day across the complete month. Each archived bin averages distinct valid timestamps within the following hour. A bin starting at 06 UTC can include a report at 06:50 UTC. Reanalysis samples represent individual analysis times, so this is a monthly comparison with approximate time alignment. The 244,076 selected buoy bins contribute to 2,006 monthly pairs.
4. Subtract the buoy mean from the grid mean. `bias_hpa` is the arithmetic mean of the signed differences. `mae_hpa` averages their absolute values. `rmse_hpa` is the square root of their mean square. `median_difference_hpa` retains the sign. Inputs are stored at 0.1 hPa for buoy bins and 0.01 hPa for grid means. Extra calculation digits do not indicate sensor precision.

**Worked example.** In August 2025, [station 41043](https://www.ndbc.noaa.gov/station_page.php?station=41043) at 21.09° N, 64.864° W was 122.03 km from the selected node at 20° N, 65° W. All 744 hourly pressure bins were present. The 124 selected [buoy bins](https://dods.ndbc.noaa.gov/thredds/fileServer/data/stdmet/41043/41043h2025.nc) averaged 1,016.0403 hPa. The [grid mean](https://downloads.psl.noaa.gov/Datasets/ncep.reanalysis/surface/slp.2025.nc) was 1,015.50 hPa. The signed difference was −0.5403 hPa. The distance matters when interpreting that difference.

## Coverage and weighting

The packaged station inventory contains 15 stations, 268 archived station-years and 1,976,892 valid pressure bins. The following counts use all twelve months of each archived station-year. Each row enters the first applicable category.

| Monthly status | Count | Interpretation |
| --- | ---: | --- |
| `no_pressure` | 380 | No valid hourly pressure |
| `low_hourly_coverage` | 278 | Some pressure, fewer than 95% of all hours |
| `missing_synoptic_bins` | 552 | At least 95% of all hours, with gaps in the four selected daily slots |
| `paired` | 2,006 | Both coverage requirements met |

The study retains 62.4% of the 3,216 archived station-months. Whole station-years absent from the inventory are listed in `unarchived_years` outside this denominator. Missing months keep their coverage counts and grid value, with null buoy means and differences.

| Weighting | Pairs | Bias, hPa | Median, hPa | MAE, hPa | RMSE, hPa |
| --- | ---: | ---: | ---: | ---: | ---: |
| One vote per eligible station-month | 2,006 | +0.100 | +0.138 | 0.379 | 0.495 |
| One vote per grid node, year and month | 1,786 | +0.085 | +0.128 | 0.377 | 0.480 |

The first row is `pooled`. Stations with longer or more complete records contribute more. In `equal_grid_month`, the study first averages signed differences across stations sharing a node in a given year and month, then computes metrics on those group means. Fourteen nodes contributed, with 143 grid-months shared by multiple buoys. Opposite signs can cancel within groups. The second row measures sensitivity to shared grid values.

The mean sampling shift was −0.045 hPa. This is the mean of the selected four-bin buoy pressure minus the mean across all valid hourly buoy bins on the **same** eligible months. It quantifies sensitivity to time sampling and includes any effects of missing hours.

## Interpretation and attribution

These statistics describe consistency across sources. The reanalysis combines a model and observations that may include reports from the same network. The two sources cannot establish independent accuracy here. A node may represent different terrain or weather from the buoy. The packaged hourly data cannot independently verify instrument height corrections, within-year relocations or exact report times. Changes in station equipment and coverage can affect comparisons. Outages during severe weather can selectively remove unusual months. Shared nodes, nearby stations and adjacent months imply dependence, so the counts do not measure independent sample size.

For a large discrepancy, inspect the annual coordinates, separation, UTC coverage, sampling shift and source metadata before attributing a cause. The comparison supplies no calibration correction, forecast or live warning.

Observations come from the [NOAA National Data Buoy Center](https://dods.ndbc.noaa.gov/thredds/catalog/data/stdmet/catalog.html), including contributing [CARICOOS stations](buoys.md#credits-and-permitted-use). See the [NDBC measurement definitions](https://www.ndbc.noaa.gov/faq/measdes.shtml). [NCEP/NCAR Reanalysis 1](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html) data were provided by NOAA Physical Sciences Laboratory, Boulder, Colorado, USA. AURORA-NAV prepared the comparison. No endorsement by the data providers is implied.
