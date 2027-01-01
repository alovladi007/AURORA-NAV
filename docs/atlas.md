# GeoAntilles relief and historical storms

Open [GeoAntilles on a local installation](http://localhost:3005/geoantilles?view=atlas&lat=18.5&lon=-74.5). The viewer uses local archives. Coordinates use degrees with west negative and storm times use UTC.

## Compare two kinds of ocean evidence

Enter 18.5, −74.5 near western Haiti and compare the relief bin with the annual 1991–2020 climate field. The 2-arc-minute relief bin has a mean elevation of −17 m. The 1° ocean profile contains paired temperature and salinity values to 1,900 m. A single hydrographic grid cell spans many relief bins with different terrain. The last sampled depth in the climate product cannot establish water depth at the selected location.

In the storm archive, search for `AL142016` and step through Matthew’s track. The release contains 50 fixes from September 28 to October 10, 2016. Its peak recorded wind is 145 knots and its minimum central pressure is 934 hPa. The animation steps through reported fixes. Time intervals vary. A storm can approach more closely between fixes. Use the CSV to check UTC times and missing values.

## Relief

The [NOAA NCEI ETOPO 2022 surface model](https://doi.org/10.25921/fd45-gt74) combines many terrain sources. The bundled release covers 0–30° N and 90–45° W. Six 15-arc-second tiles each contribute 3,600 × 3,600 values. The importer aggregates 77,760,000 source cells in disjoint 8 × 8 blocks into 1,215,000 regional bins. The coarse overview reuses these values. Coverage outside the tiles is unavailable. The [manifest](../backend/app/relief/data/manifest.json) provides raw tile hashes, retrieval dates and package checksums.

Each bin records a rounded mean and population standard deviation, outward-rounded extremes and a count below zero. Negative elevations can occur on land. The fraction below zero does not give a verified coastline. These layers are unsuitable for vessel routing, clearance calculations or emergency decisions.

```bash
api=http://localhost:8000/api/v1
curl -fsS "$api/relief"
curl -fsS "$api/relief/point?lat=18.5&lon=-74.5"
curl -fsS "$api/relief/map.png?layer=sd" -o variability.png
curl -fsS "$api/relief/section?lat1=18.5&lon1=-74.5&lat2=16&lon2=-74.5&count=256&format=csv" -o section.csv
```

Sections follow straight lines in latitude and longitude and accumulate spherical distances between samples. Increasing the sample count does not recover sub-bin detail. A section can cross land and several samples may represent the same bin.

## Historical Atlantic best tracks

The [US National Hurricane Center release](https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt) spans 1851–2025. The package contains 1,988 systems and 55,524 best-track positions. Observing practices and data completeness changed over time. A trend in counts alone does not establish a physical trend. Missing wind and pressure stay empty. See the [NHC format guide](https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atlantic.pdf).

```bash
curl -fsS "$api/storms?lat=18.5&lon=-74.5&radius_km=600&order=nearest&limit=10"
curl -fsS "$api/storms/AL142016?lat=18.5&lon=-74.5"
curl -fsS "$api/storms/AL142016/export.csv" -o matthew.csv
```

Search by season, name or identifier, or radius around a location. Sort by distance with coordinates supplied, by peak wind, or by time. Archive IDs disambiguate reused names.

## Rebuild in a clean checkout

Run the following from `backend/` with the core dependencies. Keep the rebuilt relief separate for inspection.

```bash
work=$(mktemp -d)
python -m app.relief.build --scope antilles --cache "$work/cache" --output "$work/relief"
python -m app.storms.archive
```

The relief importer verifies dimensions and georeferencing and uses one temporary raster at a time. Repeat runs can reuse reduced tiles. Compare raw tile SHA-256 values, coverage and statistics in the new manifest to the packaged version before replacement. Incomplete regional coverage stops the default build.

The storm builder writes verified compressed tracks to the package. Use `--local /path/to/the/pinned.txt` for a previously downloaded file. The SHA-256 guard rejects changed data. Changing the release requires a new digest, tests and regeneration of linked products and exercises.

AURORA-NAV is independent of NOAA. See also [hydrography](hydrography.md), [buoys](buoys.md), [notebooks](research-notebooks.md) and [corpus exercises](atlas-exercises.md).
