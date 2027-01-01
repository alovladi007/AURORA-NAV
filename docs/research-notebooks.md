# GeoAntilles research notebooks

Each note pairs an observation or question with a compact copy of the local data used to examine it. Opening an old note reads that copy, even if a newer archive has since been installed. This supports historical research. The source records have different locations, dates, resolutions and uncertainty.

## Save a note

Use the project’s authenticated API under `/api/v1/organizations/{org_id}/projects/{project_id}/notes`. Organization members can browse and export their project’s notebook. Engineers and admins can create entries.

For example, send the following JSON with a POST to the collection to compare the September 2017 buoy summary with a recorded storm near Puerto Rico.

```json
{
  "title": "Puerto Rico in September 2017",
  "text": "How far apart were the nearest recorded storm fix, the buoy and this coastal point?",
  "lat": 18.5,
  "lon": -66.5,
  "station_id": "41043",
  "year": 2017,
  "month": 9,
  "storm_id": "AL152017"
}
```

The required fields are a plain-text title of 1–160 characters, plain-text note of 1–4,000 characters in `text`, latitude in degrees from −90 to 90 and longitude from −180 to 180. Use negative longitudes west of Greenwich. Omit `station_id`, `year` and `month` together to skip the buoy. The Atlantic storm ID is independently optional. The API accepts IDs from its local catalog. The server sets the author, UTC timestamp, source links, values and checksums.

To add a month of atmospheric reanalysis, include `"air_year": 2017, "air_month": 9` alongside the coordinates. Supply both integers together, with a year from 1948 to 2025 and a month from 1 to 12. This independent selection opts into snapshot version 2. It works without a station and leaves the climate normal on its existing annual or buoy-month setting. Omitting both fields or setting both to null preserves the version 1 JSON and checksums. A notebook may contain both versions.

## Read and export

| Request under the collection path | Result |
| --- | --- |
| `POST` | HTTP 201 with the saved note and evidence |
| `GET ?skip=0&limit=20` | Newest entries first, with `items`, `total`, `skip`, `limit` and the caller’s `can_create` flag |
| `GET /{note_id}` | One saved note |
| `GET /export.json?skip=0&limit=20` | Download a page of notes as JSON |
| `GET /{note_id}/export.json` | Download a single note as JSON |

List and export pages accept 1–50 entries and default to 20. Each request rechecks membership, project ownership and the relevant note’s project. Notes have no update or deletion endpoint. Add a new note to record a correction. Deleting a project also removes its notes. Deleting an author account clears the account reference and retains the original display name.

Invalid inputs return HTTP 422. An unknown station, station year or storm ID returns 404. A missing or invalid archive needed for the request returns 503. Geographic gaps are represented by null source fields with warnings. A selected station month may have zero valid hours for one or more variables.

## Interpret the evidence

| Field in `snapshot` | Saved values and limits |
| --- | --- |
| `selection` | Exact requested coordinates and normalized optional selectors |
| `etopo` | ETOPO 2022 surface elevation bin center, mean, minimum, maximum and standard deviation in metres, percentage below zero and sample count. The Antilles grid takes priority over the coarser grid where available. |
| `woa23` | Shallowest paired temperature and salinity in the nearest supported wet cell, with its depth, distance, local counts and estimated sound speed where available. The 1991–2020 climate normal is annual for month 0 or monthly for the selected calendar month. The nearest wet cell can lie across land. |
| `ndbc` | Historical station coordinates, distance and monthly means with usable hourly counts for significant wave height, wind speed, sea surface temperature and dominant wave period. The record also reports wave and wind maxima and an estimated mean wave energy per unit area. |
| `hurdat2` | The nearest recorded Atlantic storm fix and great-circle distance in kilometres, plus track dates, fix count, peak wind and minimum pressure. The fix’s wind and pressure can differ from the track extrema. Distances use recorded points only. |
| `ncep` (version 2) | NCEP/NCAR Reanalysis 1 monthly means for sea level pressure (`slp_hpa`) and near-surface air temperature at sigma 0.995 (`air_sigma995_c`). Includes the selected UTC month, grid coordinates, distance and the number of six-hourly model times per field in `samples`. |
| `warnings` | Coverage gaps, spatial differences and date mismatches such as a selected month outside the storm’s recorded dates |

The regional NCEP grid covers 0–30° N, 90–45° W. Each coordinate snaps to the nearest 2.5° grid line, using the same rule as `/api/v1/reanalysis/series`. No interpolation is applied. A point outside this region or a year without a complete pair of annual fields yields `ncep: null` with a warning. The selected date remains in the snapshot. Check `/api/v1/reanalysis` for the installed year list. These historical model estimates describe broad atmospheric conditions. The temperature represents air near the surface. The buoy and ocean profile fields describe separate measurements and locations.

Using the same month for two sources does not establish a causal relationship. In particular, a monthly station average cannot describe conditions at the time of an individual storm fix.

## Verify a downloaded note

The source-specific `sha256` covers the material described by `digest_scope`. ETOPO and WOA23 include the processed grid checksum and the original file checksums under `source_files`. NDBC includes the original station-year netCDF checksum and a second checksum for the packed hourly arrays. HURDAT2 identifies the uncompressed Atlantic release. NCEP stores the two annual netCDF checksums under `source_files`, keyed by filename. Its `sha256` covers this mapping using the same canonical JSON encoding as the snapshot. The source URLs are citations. Creating and reading notes require no network access to NOAA.

For both versions, `snapshot_sha256` covers the complete snapshot including the selection and warnings. Author details, title, prose and creation time are outside that digest. With Python 3.11 or newer, check a single exported note saved as `note.json` using the following code.

```python
import hashlib
import json
from pathlib import Path

note = json.loads(Path("note.json").read_text(encoding="utf-8"))
data = json.dumps(
    note["snapshot"], sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
).encode("utf-8")
assert hashlib.sha256(data).hexdigest() == note["snapshot_sha256"]
if air := note["snapshot"].get("ncep"):
    pair = json.dumps(air["source_files"], sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(pair).hexdigest() == air["sha256"]
```

The checksum detects changes to evidence relative to a saved digest. Keep the original export if you need to compare later copies.

## Local development

The Alembic revision `research_notes_20261231` follows `enum_labels_20261230`. Apply migrations using the project’s normal backend setup. The notebook tests use an in-memory SQLite database, bearer tokens, a migration round trip and the packaged archives. From `backend/`, run `OPENBLAS_NUM_THREADS=1 python -m pytest -o addopts='' -q tests/test_research_notes.py`.

## Verify the connected notebook in Chromium

Use only disposable local test services. This check creates a new user, organization, project and note, which remain in the test database. Start the web app and migrated API with a dedicated test database. Install Playwright for Python and its Chromium browser in the test environment. Run from the repository root.

```bash
python integrations/geoantilles/notebook.py --test-fixtures
```

The check signs in through the browser, selects a 2016 buoy month and storm plus August 2005 atmospheric data, saves the five-source snapshot, reloads the page and validates the JSON download. Both URLs are restricted to HTTP on loopback. Set `AURORA_BROWSER` to an existing Chromium executable if needed.
