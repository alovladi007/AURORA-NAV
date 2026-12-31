# GeoAntilles offline explorer

The explorer is a self-contained view of the [atmospheric study](atmosphere-results.md). It is useful for reviewing historical data offline or teaching a class without a running web server. The file contains the regional NOAA ETOPO relief image, monthly means for every published grid node, monthly reference departures, comparisons for six fixed sites and the annual source manifest. It includes no account credentials, project records or private notes.

## Build a copy

Run in the backend Python environment, from the `backend` directory.

```bash
python -m app.reanalysis.desk --output GeoAntilles-Explorer.html
```

The output must be a new path on a filesystem with hard-link support. The exporter checks the installed data against its manifest and the prediction study against the input release. Rebuild the study before exporting a new archive. The app requires JavaScript and a modern local browser. It embeds all chart logic, data, styles and the map. Only opening a source link uses the internet. For the complete signed-in application, [start the local stack](../README.md#run-locally).

## Reproduce a result

1. Start at **South of Hispaniola** in July 2024. Mean sea level pressure was 1,014.28 hPa at the 17.5° N, 72.5° W grid node. The July normal was 1,015.09 hPa. The difference was −0.81 hPa.
2. Switch to **Air temperature**. This field is near-surface atmospheric temperature at sigma 0.995. The July 2024 mean was 27.88 °C, compared with a 26.91 °C normal at that node.
3. Click or tap the map to select a grid node. With the map focused, the arrow keys move one grid step. The study-area list offers the same 247 positions. The six marked points have stored prediction comparisons.
4. Drag the year control or choose a bar. Missing calendar years stay blank. The slider visits only years present in the archive. Each map uses a symmetric color range fitted to that month. Compare numerical values and the legend when moving between months.
5. Inspect **One month ahead**. The comparison keeps its selected site when you choose a different, unmarked grid node. Selecting a reference site also moves the map to it. Earlier map years leave the comparison on its most recent test-year selection. The [prediction protocol](atmospheric-outlook.md) explains the two reference periods and held-out scores.

## Interpret the exports

| File | Rows and conventions |
| --- | --- |
| Grid CSV | 247 nodes for the selected field and month. Longitudes west of Greenwich are negative. |
| History CSV | One row per calendar year for the chosen month. Absent years retain the 1991–2020 normal but leave the observation and anomaly blank. |
| Comparison CSV | Twelve months at one reference site in one test year. Actual values come from the retrospective reanalysis. |
| Source manifest CSV | One row per annual field with the original file address, source SHA-256 and local release index SHA-256. |

Values are stored as integer hundredths for portability. Subtracting the rounded normal from the rounded local mean may differ by 0.01 from an anomaly computed before rounding. Site-year error uses the displayed precision. The pooled test column uses the study's original scores across 247 nodes, 25 years and 12 months per year.

Neither the atmospheric grid nor the shaded relief establishes safe operating conditions or navigable depth.

## Verify a generated file

The optional browser check requires Playwright for Python and Chromium. Run from the repository root. Set `AURORA_BROWSER` to a local Chromium binary if the bundled Playwright browser is unavailable.

```bash
python integrations/geoantilles/offline.py backend/GeoAntilles-Explorer.html
```

The check runs with browser networking disabled. It checks historical values against fixed examples, all four CSV downloads, pointer and keyboard selection, and layouts at 320, 390 and 1,365 CSS pixels. The two data tests in `backend/tests/test_desk*.py` check the exporter and its embedded data against the atmospheric API.
