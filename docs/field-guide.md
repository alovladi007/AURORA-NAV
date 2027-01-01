# Three-language archive field guide

Open **GeoAntilles → Ocean AI**. Select **English**, **Français** or **Kreyòl** in the field guide. The question cards use the current map location, buoy month and most recently selected storm. Change those selections using the links above the questions. The cards are generated from verified local records, with fixed wording in each language. French and Haitian Creole wording still requires independent review. Source metadata, technical notices and the rest of the application may be in English.

## Reproduce the Matthew example

[Open the example locally](http://localhost:3005/geoantilles?view=library&lat=18.5&lon=-74.5&station=42058&year=2016&month=10&storm=AL142016) or request the same facts from the public API.

```bash
curl -fsS 'http://localhost:8000/api/v1/ocean-ai/field-guide' \
  -H 'Content-Type: application/json' \
  -d '{"selection":{"lat":18.5,"lon":-74.5,"station_id":"42058","year":2016,"month":10,"storm_id":"AL142016"},"language":"ht"}'
```

The closest reported storm fix is 23.9 km from the selected point. The buoy is 400.2 km away. The buoy’s mean significant wave height for October 2016 was 1.446 m across 729 of 744 hours, with a maximum hourly value of 10.350 m. These measurements describe the buoy location. The storm could have been closer between reported positions. The monthly average and maximum alone do not establish what caused those waves.

The archive cards expose coordinates, links and source fingerprints. Each response includes the same snapshot digest as a [project note](research-notebooks.md) created with exactly the same inputs. The public endpoint accepts no account or private note fields and never saves a project record. Missing wave and wind observations suppress the corresponding cards. A selected station month also selects the calendar month for the climate normal. Without a station selection the normal is annual.

## Add atmospheric context

Include `"air_year":2016,"air_month":10` inside `selection` to request the `atmosphere` card for October 2016. The paired fields opt into the same version 2 snapshot as the notebook. They are independent of the buoy and storm selections. Omitting both fields or passing both as null keeps version 1.

The card reports monthly mean sea level pressure in hPa and near-surface air temperature in °C at sigma 0.995. These are NCEP/NCAR Reanalysis 1 estimates on a coarse 2.5° model grid. Buoy observations appear separately. The card includes the grid coordinates, distance from the chosen point and a fingerprint of the two annual source file hashes. Points outside 0–30° N, 90–45° W or years missing from the local archive receive a warning and no atmospheric card.

## Optional local model

With the [local selector](ocean-ai.md) configured, add `"question":"Ki wotè vag yo te genyen?", "use_llm":true` to the request. The service supplies up to five short cards to the local model. Only an integer identifying a card or a zero is accepted. This keeps numbers, units, dates and references under the control of the archive. The answer can still be irrelevant if the selector picks the wrong card. The model cannot change the selected station, issue queries against another location, inspect private projects, generate numerical values or trigger simulations.

When all six cards are available, the service first compares the question with the localized cards using accent-insensitive word matches. It favors words specific to a single card, then the total number of shared words. Ties follow the archive order. It passes the five highest-ranked cards in their original order and maps the chosen number back to the card key. This filter can miss a relevant card, especially for synonyms. All six remain visible for manual inspection.

A response mode of `direct` indicates manual browsing. `llm` indicates a selected card. `abstained` means no card was selected and `unavailable` indicates the optional selector could not be used. These last two modes leave the available cards accessible for manual inspection. No language-specific model accuracy has been established.

## Verification

Run `python -m pytest -o addopts= -q tests/test_field_guide.py` in the backend environment. Tests check archived values, missing fields, snapshot identity, strict request validation, fixed source cards and selection behavior. Model selection edge cases use a controlled test double. These tests do not measure translation quality or model accuracy.
