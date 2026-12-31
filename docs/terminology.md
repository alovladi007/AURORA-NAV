# Explore ocean terms in English, français and Kreyòl ayisyen

The [terminology router](../backend/app/ocean_ai/terminology.py) connects 52 concepts to 46 NOAA National Ocean Service articles and six CF Standard Name Table v96 records in the [Ocean AI catalog](ocean-ai.md). Each result contains labels in all three languages, the English source title, a verbatim English passage and the original link. The lookup runs locally without model weights, a translation service or network access.

Use these entries to discover relevant reading. A match identifies a topic. The displayed passage may cover only part of a question. For example, a question about protecting coral reefs can find an explanation of their physical structure. The labels are editorial search aids, including descriptive phrases for some technical concepts. Regional usage varies. A full review by Haitian Creole and French marine educators remains open.

## API

`GET /api/v1/ocean-ai/terms` returns a JSON array. Omit `q` to browse the entire collection. An optional `q` accepts a phrase or question up to 400 characters. Unmatched or blank queries return an empty array. Optional `lang=en`, `lang=fr` or `lang=ht` restricts the search vocabulary. By default all three vocabularies participate. Results always include all labels. Unsupported language codes and longer questions return HTTP 422.

```sh
base=http://localhost:8000/api/v1/ocean-ai/terms
curl -fsS "$base"
curl -fsSG "$base" --data-urlencode "q=Qu’est-ce qu’une marée haute ?" --data-urlencode lang=fr
curl -fsSG "$base" --data-urlencode "q=Ki sa yon temoklin ye?" --data-urlencode lang=ht
```

The JSON type is the same for browsing and matching.

```typescript
type OceanTerm = {
  id: string
  en: string
  fr: string
  ht: string
  title: string
  source: string
  url: string
  excerpt: string
}
type OceanTermResponse = OceanTerm[]
```

`id` matches the document identifier in `/ocean-ai/sources`. Render the chosen label alongside the original title. Keep `excerpt` intact, mark its language as English, and link the publisher name in `source` to `url`. The citation concerns the scientific content. AURORA-NAV supplies the search labels.

| Example query | Catalog result |
| --- | --- |
| Qu’est-ce que la salinité pratique ? | `cf-sea_water_practical_salinity` |
| Pourquoi l’eau de mer est-elle salée ? | `nos-whysalty` |
| Ki sa yon kouran oseyanik ye? | `nos-current` |
| Poukisa koray yo vin blan? | `nos-coral_bleach` |
| Kisa tanperati sifas dlo lanmè a ye? | `cf-sea_surface_temperature` |
| What is sea_surface_wave_significant_height? | `cf-sea_surface_wave_significant_height` |

From Python in the `backend/` directory, use `from app.ocean_ai.terminology import match, terms`. The call `terms()` returns all entries. The call `match("Ki sa lamare ye?", "ht")` returns a list of matching `Term` objects.

## Matching behavior

- The matcher folds case and accents and recognizes spaces, hyphens and apostrophes as word boundaries. A CF name with underscores stays intact, so an unknown suffixed variable cannot inherit the base variable’s definition.
- Phrases are scanned in reading order. The longest form at each position wins, so `marée haute` finds high tide once. Repeated mentions of the same document collapse into one result. An exact catalog ID also resolves directly.
- Common ambiguous words such as `courant`, `kouran`, `mare` and `vague` need more context. Try `courant marin`, `kouran lanmè`, `lamare` or `vagues en mer`. Explicit exceptions include `marée noire` and `soil salinity`. The lookup also skips recognized requests for current observations or warnings. This small vocabulary cannot distinguish every possible sense or detect every time-sensitive request.
- Regional wording and spelling variants must be listed explicitly. Matching uses no fuzzy search, automatic translation or language detection. There is no live data feed.

## Maintenance

The source of each row is a catalog ID and paragraph index. The first form in each language is the displayed label. Additional pipe-separated forms are search aliases. During the first lookup the catalog verifies its checksum. The terminology index checks for alias collisions and verifies that the extracted passage occurs verbatim in the selected paragraph. Restart the backend after changing the corpus or vocabulary.

The [NYU multilingual science glossary](https://docs.steinhardt.nyu.edu/pdfs/metrocenter/atn293/msscience/ms_science_haitian.pdf), [New York State’s Haitian Creole Earth and Space Sciences materials](https://www.nysedregents.org/earth_space_sciences/haitiancreole/ess-12026-exam-haitian-creole.pdf) and [Shom’s French oceanography resources](https://diffusion.shom.fr/previsions-oceanographiques.html) provide additional usage examples for reviewers.

Run the isolated checks from `backend/`. They exercise the labels and aliases, verify every English excerpt and source link against the bundled documents, and cover accented and unaccented questions, competing meanings and HTTP validation.

```bash
python -m pytest -o addopts= -q tests/test_ocean_terminology.py
```
