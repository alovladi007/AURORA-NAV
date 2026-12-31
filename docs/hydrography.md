# GeoAntilles hydrography

At 18.5° N, 74.5° W off western Haiti, the 1991–2020 annual surface field gives 28.079 °C and practical salinity 35.675. The local temperature and salinity counts are 100 and 17 respectively. By 1,050 m the estimated sound speed reaches its minimum in this sampled column. The last paired level is 1,900 m. The 1° climate cell covers many depths. At that coordinate the much finer [ETOPO bin](atlas.md) has mean elevation −17 m, so the profile cannot establish local water depth.

Use these historical climate normals for research and simulator comparisons. The grid cannot resolve a coastal channel or current conditions. It provides no navigational clearance, forecast or vessel command.

## Coverage and provenance

The packaged subset spans 0–35° N and 100–45° W, covering the Caribbean, the Gulf, the western tropical Atlantic and part of the eastern Pacific. Grid centers lie on half-degrees. Four NOAA fields for each period supply objectively analyzed temperature, practical salinity and their respective local observation counts.

| Included field | Wet cells | Available standard levels | Paired cell-depth values |
| --- | ---: | ---: | ---: |
| Annual 1971–2000 | 1,349 | 102 to 5,500 m | 108,930 |
| Annual 1981–2010 | 1,349 | 102 to 5,500 m | 108,930 |
| Annual 1991–2020 | 1,349 | 102 to 5,500 m | 108,930 |
| January through December 1991–2020, combined | 1,349 per month | 57 to 1,500 m | 857,472 |
| **All 15 fields** | **20,235 cell-period profiles** | | **1,184,262 pairs** |

The same geographic cells recur in several fields. Climate normals overlap. These are gridded estimates, and counting them as independent sensor readings would overstate the evidence. Of the paired levels, 920,112 have positive local counts for both variables. The two counts can refer to different observations. A missing count stays null, even when the objective analysis supplies a value.

**Citation.** Reagan, J. R., et al. (2023). [World Ocean Atlas 2023](https://doi.org/10.25921/va26-hv25), [NCEI Accession 0270533](https://www.ncei.noaa.gov/archive/accession/0270533). NOAA National Centers for Environmental Information. Subset above, 1° annual and monthly CSV analyzed means and data distributions, accessed December 30, 2026. Consult [NOAA's data access page](https://www.ncei.noaa.gov/access/world-ocean-atlas-2023/), [temperature documentation](https://doi.org/10.25923/54bh-1613), [salinity documentation](https://doi.org/10.25923/70qt-9574) and [access and use terms](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.nodc:0270533). The numerical fields are a U.S. federal data product. Credit NOAA and cite the actual spatial and temporal subset. NOAA offers no warranty. AURORA-NAV's derived metrics, generated exercises and packaging carry no NOAA endorsement.

The [release manifest](../backend/app/hydrography/data/manifest.json) records the 60 source URLs, compressed lengths, SHA-256 hashes, regional row counts, value rejection counts and checksums of each derived file. The compressed source archives total 159,635,178 bytes. The application reads the regional extracts locally and performs no network fetch on requests.

## Explore the API

With the backend running, open the [catalog](http://localhost:8000/api/v1/hydrography/catalog) or [western Haiti profile](http://localhost:8000/api/v1/hydrography/profile?lat=18.5&lon=-74.5). All routes are read-only under `/api/v1/hydrography`.

| GET path and example query | Interpretation |
| --- | --- |
| `/catalog` | Bounds, time fields, units, counts, and suggested grid centers |
| `/provenance` | Release manifest with individual NOAA archive links |
| `/depths?month=4` | Exact standard depths for a time field |
| `/profile?lat=18.5&lon=-74.5&month=1` | January column, selected grid center, distance, QC warnings and summary |
| `/profile.csv?lat=18.5&lon=-74.5` | Annual profile download with source, checksum, requested and selected coordinates |
| `/grid?depth_m=100&south=16&north=21&west=-77&east=-68` | All paired grid cells inside that bounding box at 100 m, capped at 5,000 points |
| `/cycle?lat=18.5&lon=-74.5&depth_m=50` | 1991–2020 monthly cycle at the same grid center, with missing months listed |
| `/compare?lat=18.5&lon=-74.5&period=1991-2020&reference_period=1971-2000` | Selected minus reference on identical grid cells and shared levels |

Month 0 selects the annual field. Omit the period for 1991–2020. The earlier normals contain annual fields only. Compare two months by passing `month`, `reference_month` and `reference_period=1991-2020`. At the example site the two annual surface temperatures differ by +0.277 °C. Overlapping normals alone do not establish a trend.

Coordinates outside the installed region and selections more than 120 km from a wet grid center return HTTP 404. The lookup uses a spherical great-circle distance and does not enforce a coastline barrier. Always check returned coordinates. A missing depth also returns 404. Improper ranges or parameters return 422. An unavailable or inconsistent data release returns 503. No generated profile replaces missing data.

## Scientific interpretation

- Depth is positive downward in metres. Temperature is in situ °C and practical salinity is dimensionless. Each level requires both analyzed variables. Missing standard levels stay absent.
- The [nine-term Mackenzie equation](https://resource.npl.co.uk/acoustics/techguides/soundseawater/underlying-phys.html) estimates sound speed in m/s using practical salinity as a numerical approximation to the equation's salinity input. Its supported ranges are 2–30 °C, 25–40 salinity and 0–8,000 m depth. The API omits estimates outside this range, leaving 1,175,210 valid estimates in this release. The reported decimal places reflect file precision and carry no accuracy guarantee.
- The speed minimum uses only paired levels with a valid estimate. The thermocline proxy reports the midpoint of the adjacent interval with greatest temperature decrease per metre between 10 and 500 m. It skips missing levels, and returns null without an eligible cooling interval. It is sensitive to grid spacing.
- The two legacy sound profile simulators share the same equation, with the 0.01630 linear depth coefficient and both cross terms. Their scenario inputs remain synthetic. The environment simulator translates negative vertical coordinates into positive depth. Legacy callers can still evaluate the polynomial beyond its calibrated range.

## Rebuild and validate

Run these commands from `backend/` with the project dependencies installed.

```bash
python -m app.hydrography verify
python -m app.hydrography benchmark --iterations 1000
python -m pytest -q tests/test_hydrography.py
python -m app.hydrography build --output /tmp/woa23-release --pin app/hydrography/data/manifest.json
python -m app.hydrography verify --data /tmp/woa23-release
```

The benchmark measures warm in-process Python lookups at reproducibly selected annual grid centers and checks every round trip. It excludes HTTP, concurrent requests and JSON encoding. The source comparison for this build independently re-read all four 1991–2020 annual archives. All 108,930 paired levels matched the original analyzed temperature and salinity, and the count values matched each corresponding NOAA row.

To target another whole-degree bounding box, use `--bounds SOUTH WEST NORTH EAST`. For a global annual-only release, use `--bounds -90 -180 90 180 --annual-only --no-history`. Processing works one time field at a time. Size storage and RAM for each larger region. The cache retains up to three fields per process. To use an existing directory of original NOAA archives without a network connection, add `--raw-dir PATH` with the original filenames. Omit `--pin` only when preparing a fresh release and review upstream changes before use.

The importer checks column headers and depth axes, rejects duplicate cells, keeps internal and trailing gaps, and filters nonfinite values, temperatures outside −4 to 50 °C, salinities outside 0–55 and invalid observation counts. It encodes T and S in thousandths using 16-bit unsigned integers with a +5 °C storage offset for temperature. Counts use 32 bits. Each unsigned maximum marks a missing value. Read-only loading checks SHA-256, shapes, coordinate axes and paired totals with NumPy pickle loading disabled.

Build into a fresh directory and verify before switching `AURORA_HYDROGRAPHY_DIR` and restarting the backend. The manifest publishes last. Retain the prior release for rollback, and keep any incomplete release outside the served path.

## Research exports

```bash
python -m app.hydrography export-csv --output /tmp/woa23-levels.csv.gz
python -m app.hydrography export-qa --output /tmp/woa23-exercises.jsonl
```

Each command creates a new file and refuses to overwrite an existing one. Use a `.gz` suffix for streaming compression. The CSV contains 1,184,262 paired rows plus its header. The JSONL contains 20,235 deterministic, templated exercises derived from actual profiles. Tasks ask about vertical contrasts, reported observation support and the validity of model estimates. Every example carries the source citation, a stable identifier and its release file checksum.

For supervised experiments, split by `group` before sampling or shuffling. The shipped subset spans 67 five-degree geographic blocks. Every month, level and climate normal from a cell stays together. This reduces location leakage, but the templates repeat and objective analyses borrow information across nearby cells. These exercises are suitable for pipeline experiments and consistency checks. Use independent questions and observations for a performance claim. Exporting the file does not train a language model.
