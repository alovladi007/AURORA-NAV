# Ocean AI exercises from the regional archives

Build a local question-answering corpus from historical storm tracks, regional relief, climate profiles and buoy measurements. Each exercise supplies its own evidence in the question. Tasks include numerical comparisons, unit conversion, reading missing values and extracting selected fields into JSON. The [exporter](../backend/app/ocean_ai/atlas_exercises.py) does no inference or network I/O.

The examples are programmatically derived teaching material. A HURDAT2 fix is a retrospective analysis. ETOPO describes modeled terrain. Neither source establishes current conditions. Use the source archives for numerical work.

## Check a small export first

Run from `backend/` with the backend dependencies. These commands use new paths, so keep the printed directory when recording a run.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
run=$(mktemp -d)
echo "$run"
python -m app.ocean_ai.atlas_exercises --source storms --season 2016 \
  --limit 32 --output "$run/season-sample.jsonl"
python -m app.ocean_ai.atlas_exercises --source relief --stride 150 \
  --output "$run/block-sample.jsonl.gz"
python -m app.ocean_ai.prepare --external-only \
  --qa "$run/season-sample.jsonl" --qa "$run/block-sample.jsonl.gz" \
  --output "$run/small.sqlite"
python -m pytest -o addopts= -q tests/test_atlas_exercises.py
```

`--limit` stops after the first N emitted records. Archive order makes that useful for testing but biased for research. `--stride 150` takes one regional bin per 5° block, starting in the northwest. Changing the stride preserves the task and split assigned to a retained bin.

## Build a combined corpus

Choose a volume with space for the intermediate CSV, compressed training shards, SQLite tables and indexes. Use one consistent checkout of the code and data. Save the commit, arguments, Python and dependency versions and the JSON summaries alongside the files.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
run=$(mktemp -d)
echo "$run"

python -m app.hydrography export-qa --output "$run/woa23.jsonl.gz"
python -m app.ocean_ai.atlas_exercises --source storms \
  --output "$run/hurdat2.jsonl.gz"
python -m app.ocean_ai.atlas_exercises --source relief --stride 5 \
  --output "$run/etopo.jsonl.gz"

python -m app.buoys.export --stations 41043 42058 --horizon 6 --partition train \
  --output "$run/pairs.csv.gz"
python -m app.ocean_ai.atlas_exercises --source buoys --pairs "$run/pairs.csv.gz" \
  --output "$run/ndbc.jsonl.gz"

python -m app.ocean_ai.prepare \
  --qa "$run/woa23.jsonl.gz" --qa "$run/hurdat2.jsonl.gz" \
  --qa "$run/etopo.jsonl.gz" --qa "$run/ndbc.jsonl.gz" \
  --output "$run/combined.sqlite"
```

The final command adds the [Ocean AI reference and evidence-selection tasks](ocean-ai.md). Pass `--external-only` to prepare just the four exercise sources. Supply exactly one selection of each source. Adding an overlapping subset again will trigger the preparer's duplicate-ID or duplicate-question check.

The [buoy exporter](buoys.md) produces numerical forecast pairs. Its CSV needs the conversion step above. The adapter accepts sorted, six-hour training pairs only from stations listed as NOAA NDBC in the bundled catalog. The two example stations can be extended with 41040, 41044, 41046, 41047, 41049, 42056, 42057, 42059 and 42060. Other networks have separate attribution terms. The adapter reads historical heights at both endpoints, verifies them and the original file digest against the local station-year, and discards overlapping intervals at that station, including shared endpoints. Forecast features are excluded. Calibration and test years of the wave benchmark stay outside this exercise set.

## What one row represents

| Data | Unit of evidence | Examples and coverage |
| --- | --- | --- |
| Atlantic HURDAT2 | One storm ID and recorded UTC time | One task per fix. The pinned 1851–2025 release contains 55,524 fixes across 1,988 storms. No reconstructed positions. |
| Caribbean ETOPO 2022 | One 2-arc-minute bin, from 8 × 8 source cells | 900 × 1,350 bins over 0–30° N, 90–45° W. Stride 5 selects 48,600 bins. Omitting the stride selects up to 1,215,000. |
| [World Ocean Atlas 2023](hydrography.md) | One actual paired level from a climate profile | 20,235 profile exercises in the bundled release. Periods and months overlap. |
| NOAA NDBC | Two hourly significant wave heights from the same station, six hours apart | At most one retained interval per seven consecutive eligible origin hours at a station. Gaps reduce the count. |

The full ETOPO export could supply over 16 times as many examples as HURDAT2 and WOA23 combined. Use `--stride` to manage that imbalance. The 77,760,000 underlying model cells are aggregated once into disjoint bins. The global grid reuses the same cells and is excluded. Missing bins are skipped. Mean and population standard deviation are rounded to whole metres. Lower and upper bounds round outward. Negative counts use the source values before rounding. A bin cannot supply a point sounding.

The new exporter preserves the eight [preparation fields](ocean-ai.md#prepare-examples) and adds `task` and `observation` for auditing. The observation object contains the parsed or aggregated source values. Missing HURDAT2 wind, pressure or event markers become JSON nulls. The `observation` task asks for structured extraction of a specified subset. Other tasks request textual answers. A stable hash of the record ID chooses one task per source item. The SQLite preparer treats every external exercise as `qa` and stores source metadata separately from the training messages. Keep the input JSONL to audit task subtypes and raw fields.

The exporter verifies the uncompressed HURDAT2 digest and the regional NPZ digest before emitting any samples. It reads one storm, one row per relief layer or one buoy station-year at a time. The relief reader expects the bundled NumPy v1.0, row-major Int16 layers. Each row identifies the original track archive, GeoTIFF tile or NetCDF file through its URL and SHA-256. The raster and buoy source digests come from ingestion metadata. The original rasters and NetCDF files are not re-downloaded during export. WOA23 uses its own shard digest. Gzip outputs suppress timestamps and filenames. Existing files are never overwritten.

## Split and audit

HURDAT2 groups use the season encoded in the storm ID. For example, AL312005 remained in the 2005 group in January 2006. Buoy intervals use the corresponding UTC year group. ETOPO shares 5° block keys with WOA23, so profiles and terrain in the same block stay together. The [partition function](../backend/app/ocean_ai/split.py) assigns whole groups to approximate 80/10/10 training, validation and test buckets by hash. The 54 relief blocks divide into 43, 5 and 6 respectively. Nearby blocks can be correlated, as can storms crossing the calendar boundary. Templates recur across partitions. These splits test held-out groups and do not measure future forecasting performance.

Inspect the actual distributions and verify that no group straddles two splits.

```bash
python - "$run/combined.sqlite" <<'PY'
import sqlite3, sys
from pathlib import Path

db = sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True)
for row in db.execute("SELECT split,kind,count(*) FROM tasks GROUP BY split,kind ORDER BY 1,2"):
    print(*row)
assert not db.execute("""
    SELECT group_id FROM records GROUP BY group_id HAVING count(DISTINCT split) > 1
""").fetchone()
for row in db.execute("SELECT * FROM provenance ORDER BY input_name"):
    print(*row)
db.close()
PY
```

A small integration check prepared 130 external tasks from 32 archived fixes, 54 relief bins, 40 climate profiles and 4 retained intervals from the first 24 eligible pairs at station 42058 in 2016. It yielded 111 training, 9 validation and 10 test tasks. These counts describe the fixture only. They provide no estimate of model accuracy.

## Attribution

- [NOAA National Hurricane Center, Atlantic HURDAT2](https://www.nhc.noaa.gov/data/) and [format definitions](https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atlantic.pdf). The exact release URL travels with each fix.
- [NOAA National Centers for Environmental Information, ETOPO 2022 15 Arc-Second Global Relief Model](https://doi.org/10.25921/fd45-gt74), accessed December 30, 2026. The [NCEI catalog](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ngdc.mgg.dem:etopo_2022/html) identifies the CC0-1.0 dedication.
- [NOAA World Ocean Atlas 2023](https://doi.org/10.25921/va26-hv25) and [NOAA National Data Buoy Center](https://www.ndbc.noaa.gov/). The NHC and NOAA NDBC exercise rows use the `US-PD` designation under the [National Weather Service reuse notice](https://www.weather.gov/disclaimer). AURORA-NAV generated these exercises independently of NOAA.

## Audit of the complete example build

The [audit record](../backend/app/ocean_ai/data/exercises.json) lists the SHA-256 digests of the four compressed inputs, reference collection and generated SQLite database. SQLite and compression versions can affect binary digests. This run included 20,235 profile, 55,524 storm, 48,600 terrain, and 33,148 buoy tasks. Adding 469 reference questions and their 938 passage-selection tasks yielded 158,914 tasks in total.

| Split | Question answering | Passage selection |
| --- | ---: | ---: |
| Train | 124,338 | 808 |
| Validation | 18,779 | 58 |
| Test | 14,859 | 72 |

Run `python -m app.ocean_ai.audit "$run/combined.sqlite"` after preparation. The audit opens the database read-only, checks database integrity, split hashes, matching task and candidate partitions, duplicate questions, missing references and selection labels. All 711 groups stayed within a single partition. This result describes data preparation. The large-model adapter still requires a separate training run and independent evaluation. The two native decoders use the reference collection.

Rebuild the database locally with the commands above. It is excluded from source control to avoid distributing a duplicate of the archives. Keep the audit record alongside any downstream training run.
