# Monthly atmospheric exercises for Ocean AI

The [exporter](../backend/app/reanalysis/exercises.py) turns the [regional reanalysis release](reanalysis.md) into numerical questions with answers. Each question supplies its own rounded monthly data for one field and one grid node. It asks for a calculation using those data. There is no forecast target. These exercises can test arithmetic, units and interpretation of a model summary. They cannot measure atmospheric prediction skill.

NCEP/NCAR Reanalysis 1 is provided by the [NOAA Physical Sciences Laboratory](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html), Boulder, Colorado, USA. It combines observations with a model. Nodes cover land and water on a 2.5° grid. The two variables are mean sea level pressure in hPa and atmospheric temperature at sigma 0.995 in °C. The air level varies in height. For ocean temperature, see the [buoy](buoys.md) or [hydrography](hydrography.md) archives.

## Run offline

Start in `backend/` with the backend dependencies and a version 1 release. The exporter reads `index.json`, `slp.npz` and `air.npz` locally. It never downloads the original NetCDF files or contacts a model. A small first run can check the interface and sample both variables.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m pytest -o addopts= -q tests/test_atmosphere_exercises.py
release=app/reanalysis/data
work=$(mktemp -d)
echo "$work"
python -m app.reanalysis.exercises --archive "$release" \
  --first 1990 --last 2001 --stride 247 \
  --output "$work/sample.jsonl.gz" > "$work/sample-audit.json"
python -m app.ocean_ai.prepare --external-only --qa "$work/sample.jsonl.gz" \
  --output "$work/sample.sqlite"
```

This selection takes one node per field per available month. It produces 240 validation and 24 test exercises, plus 24 training exercises when 1990 is included. It intentionally overrepresents validation years. For a short format check, use `--limit 8`. For a single field, specify `--field slp` or `--field air`. The default uses both. `--first` and `--last` are inclusive. `--stride N` selects node numbers 0, N, 2N and so on below 247 each month. Numbering starts at 30° N, 90° W and proceeds east along each row, then south. The complete iteration order is year, month, node, field. A limit truncates this sequence, so a short prefix can contain training years alone.

For the full set of available years, choose a volume with space for compressed JSONL, SQLite and its indexes. Use a new destination for each build.

```bash
python -m app.reanalysis.exercises --archive "$release" \
  --output "$work/atmosphere.jsonl.gz" > "$work/atmosphere-audit.json"
python -m app.ocean_ai.prepare --external-only --qa "$work/atmosphere.jsonl.gz" \
  --output "$work/atmosphere.sqlite" > "$work/prepare-audit.json"
```

To omit all post-training examples at source, add `--last 1990` to the export command. Keep samples and complete exports in separate databases. Their identifiers intentionally overlap. The [preparer](../backend/app/ocean_ai/prepare.py) rejects duplicate IDs and normalized questions.

## Audit with limited scratch storage

The archive can be verified without storing the entire training database. This command prepares one year at a time and runs the same data-integrity and message checks used before adapter training. It deletes each temporary database and its compressed JSONL after checking them. The receipt contains counts and hashes. It cannot be used as training data.

```bash
python -m app.reanalysis.verify_exercises --archive app/reanalysis/data \
  --scratch "$work" > "$work/verification.json"
```

The scratch directory must already exist. Add `--stride 247` for a smoke test or `--index-sha256` with a trusted release digest. The verifier requires the correct ordered pair of source files for every year, distinct identifiers and normalized prompts, one task per source record, one group per year and the expected split. It verifies the date and grid identifier on each serialized question. Year-specific prefixes ensure that identifiers and questions cannot silently overlap between years. The receipt records the SHA-256 of the compressed JSONL and a separate SHA-256 of each year's prepared messages sorted by record ID. The latter hashes UTF-8 bytes of each record ID, a newline, the stored chat JSON and a newline. Compression library changes can affect gzip bytes independently of prepared text.

## Releases with missing years

The version 1 manifest retains the study bounds `first=1948` and `last=2025`. When the optional `years` list is absent, the exporter expects all 78 years. When present, it must name the complete calendar years in ascending order without duplicates. Pressure and temperature must share the same list. A partial release requires at least ten years from 1948–1990 and every year from 1991 through 2025. The exporter checks the ordered sources, total model cell counts, leap-year timing, field hashes and monthly array dimensions against this list, even when selecting a single field.

The monthly arrays contain exactly twelve rows per included year. The exporter locates the first selected year by its position in the list. If 1990 is absent, December 1989 can be followed immediately in storage by January 1991. That January remains in validation, with its own date and annual source link. The exporter skips missing years without interpolation. A selection containing no available years fails before any JSONL file is published.

The audit for a partial archive includes `available_years` and `omitted_years` across the entire study period. The separate `years` map always describes only emitted records, after applying the range, stride and row limit. Complete archives retain the original audit format. Keep one archive release per experiment. Missing earlier years can change how representative the training set is.

## What the numbers mean

Each region contains 13 × 19 nodes. A calendar month contributes 112, 116, 120 or 124 six-hourly values at a node, depending on the number of days. The [reducer](../backend/app/reanalysis/build.py) retains the mean, minimum, maximum and population standard deviation at hundredth precision. The exporter reverses the pressure offset for levels only. It does the arithmetic in integer hundredths before displaying results. A mean minus the midrange can involve a half-hundredth, so that answer uses three decimals.

The exercise ID contains field, year, month and node. A deterministic hash of that ID chooses one of six tasks. The task is stable across samples and independent of the values.

| Task | Calculation |
| --- | --- |
| `range` | Maximum minus minimum of the six-hourly estimates |
| `distances` | Distances from the mean to each extreme |
| `midrange_offset` | Signed displacement of the mean from the midpoint of the extremes |
| `one_sd` | Mean plus and minus one population standard deviation |
| `si_units` | Convert mean and spread to Pa or K. Only the temperature level receives the 273.15 offset. |
| `four_sd` | Compare range against four standard deviations and give the absolute difference |

These calculations use the displayed rounded statistics. Extremes between model times are unknown. A one-standard-deviation interval makes no claim about the fraction of samples inside it. Similar templates, neighboring nodes and consecutive months are correlated. The number of exercises describes rows generated from monthly summaries, with no implication that they are independent observations, tokens or model parameters.

## Chronological partitions

The [atmospheric outlook](atmospheric-outlook.md) defines the year boundaries. All nodes, months and both fields from a calendar year share one group. The [existing split function](../backend/app/ocean_ai/split.py) determines a partition by hashing that group. An arbitrary `split` field on a JSONL row would have no effect. To encode the required chronology, the exporter chooses the first suffix from 000 through 999 for which `split_name("ncep-r1-year-YYYY-NNN")` equals the required partition. This mapping depends solely on the year and the fixed partition rule. It is independent of questions, answers and measured performance. Export fails if a year cannot be encoded. The audit includes every emitted group, split and row count.

Expected counts below follow from the dimensions of a complete release. They describe the planned export. No training results are implied.

| Ocean AI partition | Calendar years | Years | Exercises at stride 1 |
| --- | --- | ---: | ---: |
| Train | 1948–1990 | 43 | 254,904 |
| Validation | 1991–2000 | 10 | 59,280 |
| Test | 2001–2025 | 25 | 148,200 |
| Total | 1948–2025 | 78 | 462,384 |

For an unrestricted export, subtract 5,928 training exercises for each omitted year. Validation and test totals stay fixed. In this arithmetic dataset every included year through 1990 supplies ordinary training exercises, including 1948 when available. Each row depends on one monthly aggregate alone. No row uses the API’s 1991–2020 normals, global or belt means, storm matches, nearby months, lagged targets or values from other nodes. Subsequent changes to a test year can change the release hashes in the audit without changing earlier JSONL examples. Regression tests check that distinction for complete and partial archives.

For an isolated chronological experiment, prepare this source alone with `--external-only`, fit only on the training partition, choose settings with validation and reserve test for the final comparison. Other [atlas exercises](atlas-exercises.md) use different grouping rules and can include later years in training. Combining them with this source preserves these atmospheric group assignments but removes any guarantee of a common time cutoff across the full corpus. The historical reanalysis itself can include later revisions, and a pretrained language model may have seen related data.

## Audit and attribution

The exporter checks the complete ordered annual source list, NOAA URLs, digest format and uniqueness, calendar lengths, expected cell counts, fields and units. It verifies both NPZ hashes against the index before sampling, validates each monthly array header and streams one month per selected field. Selected rows must have physically bounded and ordered levels, nonnegative spread and a spread consistent with the rounded range. It rechecks all three input digests before publishing. To pin a reviewed release, pass `--index-sha256` with its independently retained index digest. Without a trusted pin, the checks establish consistency with the local index. The annual source digests are ingestion records.

The audit on standard output contains the selection, input and output SHA-256 values, row counts by field, task and partition, and the year groups. Keep it with the release index, compressed files, code revision and preparation audit. The following checks apply to an unrestricted atmospheric export from either archive format.

```bash
python - "$work/atmosphere.sqlite" "$work/atmosphere-audit.json" <<'PY'
import json, sqlite3, sys
from pathlib import Path
from app.ocean_ai.split import split_name

audit = json.loads(Path(sys.argv[2]).read_text())
db = sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True)
assert db.execute("SELECT sha256 FROM provenance").fetchall() == [(audit["sha256"],)]
actual = dict(db.execute("SELECT split, count(*) FROM tasks GROUP BY split"))
omitted = set(audit.get("omitted_years", []))
assert omitted <= set(range(1948, 1991)) and len(omitted) <= 33
available = set(range(1948, 2026)) - omitted
assert set(map(int, audit["years"])) == available
assert actual == audit["splits"] == {
    "train": (43 - len(omitted)) * 5928, "validation": 59280, "test": 148200
}
for year, entry in audit["years"].items():
    expected = "train" if int(year) <= 1990 else "validation" if int(year) <= 2000 else "test"
    assert split_name(entry["group"]) == entry["split"] == expected
    assert entry["rows"] == 5928
assert not db.execute("""
    SELECT group_id FROM records GROUP BY group_id
    HAVING count(DISTINCT split) > 1 OR count(*) <> 5928
""").fetchone()
print(actual)
db.close()
PY
```

The JSONL `observation` object contains the decoded model summary and its location. The name follows the shared exercise format. Each record retains the exact NOAA annual URL and SHA-256, provider credit, and the repository’s `US-PD` label for U.S. government data. The prepared SQLite corpus stores source metadata separately and maps all six task types to `qa`. Keep the original JSONL for subtype and numerical audits. The exercises and calculations were generated by AURORA-NAV independently of NOAA.
