"""A three-language discovery aid. Every passage comes from an English catalog record."""

import re
import unicodedata
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from .catalog import CF, documents
from .evidence import OUT_OF_SCOPE, excerpts

router = APIRouter(prefix="/ocean-ai/terms", tags=["Ocean science"])
Language = Literal["en", "fr", "ht"]


class Term(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    en: str
    fr: str
    ht: str
    title: str
    source: str
    url: str
    excerpt: str


# Catalog ID, paragraph index, then English, French and Haitian Creole search forms.
# The first form in each language is the display label. The others are search-only.
# Some Kreyòl labels describe the concept in everyday words.
_VOCABULARY = (
    ("nos-archipelago", 0, "archipelago|archipelagos", "archipel|archipels", "achipèl|gwoup zile"),
    (
        "nos-bathymetry",
        0,
        "bathymetry|bathymetric mapping",
        "bathymétrie|carte bathymétrique",
        "batimetri|mezi pwofondè dlo",
    ),
    (
        "nos-biolum",
        0,
        "bioluminescence",
        "bioluminescence",
        "limyè òganis vivan pwodui|limyè bèt lanmè pwodui",
    ),
    ("nos-bluecarbon", 0, "blue carbon", "carbone bleu", "kabòn ble"),
    ("nos-carbon-cycle", 0, "carbon cycle", "cycle du carbone", "sik kabòn"),
    ("nos-coral", 0, "coral|corals", "corail|coraux", "koray"),
    (
        "nos-coral_bleach",
        0,
        "coral bleaching|coral reef bleaching|corals turn white",
        "blanchissement des coraux|blanchissement du corail|coraux blanchissent",
        "koray k ap blanchi|blanchiman koray|dekolorasyon koray|koray yo vin blan|koray yo blanchi|koray blanchi",
    ),
    (
        "nos-coralmadeof",
        1,
        "coral reef|coral reefs",
        "récif corallien|récifs coralliens|récif de corail|récifs de corail|barrière de corail",
        "resif koray|resif ki fèt ak koray",
    ),
    (
        "nos-estuary",
        1,
        "estuary|estuaries",
        "estuaire|estuaires",
        "kote dlo rivyè ak dlo lanmè melanje|kote dlo dous ak dlo sale melanje",
    ),
    (
        "nos-redtide",
        1,
        "harmful algal bloom|harmful algal blooms|red tide|red tides",
        "prolifération d’algues nuisibles|efflorescence d’algues nuisibles|marée rouge|marées rouges",
        "alg danjere k ap miltipliye|lamare wouj",
    ),
    (
        "nos-high-tide",
        1,
        "high tide|high tides",
        "marée haute|marées hautes|pleine mer à marée haute",
        "lamare wo|mare wo",
    ),
    (
        "nos-how-hurricanes-form",
        1,
        "hurricane|hurricanes|hurricane formation",
        "ouragan|ouragans|formation des ouragans",
        "siklòn|fòmasyon siklòn",
    ),
    ("nos-hydrography", 0, "hydrography", "hydrographie", "idwografi"),
    (
        "nos-hydrophone",
        0,
        "hydrophone|hydrophones",
        "hydrophone|hydrophones",
        "idwofòn|mikwofòn anba dlo",
    ),
    ("nos-lagoon", 0, "lagoon|lagoons", "lagune|lagunes|lagon|lagons", "lagon"),
    ("nos-latitude", 0, "latitude", "latitude", "latitid"),
    ("nos-longitude", 0, "longitude", "longitude", "lonjitid"),
    (
        "nos-mangroves",
        0,
        "mangrove forest|mangrove forests|mangrove|mangroves",
        "mangrove|mangroves|forêt de palétuviers|palétuviers",
        "forè mangwòv|mangwòv|forè mang",
    ),
    (
        "nos-marinedebris",
        2,
        "marine debris|ocean litter|marine litter",
        "déchets marins|déchets en mer|débris marins",
        "dechè nan lanmè|fatra nan lanmè|fatra maren",
    ),
    (
        "nos-pollution",
        0,
        "marine pollution|ocean pollution|pollution in the ocean",
        "pollution marine|pollution des océans|pollution de la mer",
        "polisyon nan lanmè|polisyon lanmè|polisyon nan oseyan",
    ),
    (
        "nos-microplastics",
        0,
        "microplastics|microplastic",
        "microplastiques|microplastique",
        "mikwo plastik|mikwoplastik|ti patikil plastik",
    ),
    (
        "nos-midoceanridge",
        0,
        "mid-ocean ridge|mid-ocean ridges",
        "dorsale océanique|dorsales océaniques",
        "dòsal oseyanik|chenn mòn nan mitan oseyan",
    ),
    (
        "nos-acidification",
        0,
        "ocean acidification|acidification of the ocean",
        "acidification des océans|acidification de l’océan|acidification de la mer",
        "asidifikasyon oseyan an|asidifikasyon oseyan yo|asidifikasyon lanmè|lanmè a vin pi asid",
    ),
    (
        "nos-oceanblue",
        1,
        "ocean color|ocean colour|ocean blue|sea blue",
        "couleur de l’océan|couleur de la mer|mer est bleue|mer est-elle bleue|océan est-il bleu",
        "koulè lanmè|lanmè a ble|lanmè ble|dlo lanmè a ble",
    ),
    (
        "nos-current",
        1,
        "ocean current|ocean currents|sea currents|currents in the ocean",
        "courant marin|courants marins|courant océanique|courants océaniques|courant de la mer",
        "kouran lanmè|kouran maren|kouran dlo lanmè|kouran nan lanmè|kouran oseyan|kouran oseyanik",
    ),
    (
        "nos-oceandepth",
        0,
        "ocean depth|depth of the ocean|how deep is the ocean",
        "profondeur de l’océan|profondeur des océans|profondeur de la mer",
        "pwofondè lanmè|pwofondè oseyan|ki jan lanmè a fon|ki pwofondè lanmè a genyen",
    ),
    (
        "nos-eddy",
        0,
        "ocean eddy|ocean eddies|oceanic eddy",
        "tourbillon océanique|tourbillons océaniques|tourbillon marin",
        "toubiyon nan lanmè|toubiyon dlo lanmè",
    ),
    (
        "nos-ocean-noise",
        0,
        "ocean noise|underwater noise|marine noise",
        "bruit sous-marin|bruit dans l’océan|pollution sonore sous-marine",
        "bri nan lanmè|bri anba dlo",
    ),
    (
        "nos-whysalty",
        0,
        "ocean salt|ocean salty|sea salty|seawater salty|salt in the ocean",
        "sel de la mer|sel des océans|sel dans la mer|sel de l’océan|mer est salée|mer est-elle salée|océan est-il salé|océan est salé",
        "sèl nan lanmè|sèl nan dlo lanmè|lanmè a sale|lanmè sale|dlo lanmè a sale",
    ),
    (
        "nos-wavesinocean",
        0,
        "ocean wave|ocean waves|sea waves|waves in the ocean|waves in the sea|how do waves form",
        "vague marine|vagues marines|vagues de la mer|vagues en mer|formation des vagues|les vagues se forment|se forment les vagues|qu’est-ce qu’une vague en mer",
        "vag lanmè|vag nan lanmè|vag yo fòme|vag sou lanmè|ki sa ki lakòz vag yo|kisa ki lakòz vag yo",
    ),
    (
        "nos-phyto",
        0,
        "phytoplankton",
        "phytoplancton|plancton végétal",
        "fitoplankton|alg mikwoskopik nan lanmè",
    ),
    ("nos-plankton", 0, "plankton", "plancton", "plankton"),
    (
        "cf-sea_water_practical_salinity",
        0,
        "practical salinity",
        "salinité pratique",
        "salinite pratik",
    ),
    (
        "nos-globalsl",
        2,
        "sea level|global sea level",
        "niveau de la mer|niveau des océans",
        "nivo lanmè|nivo dlo lanmè",
    ),
    (
        "nos-sealevel",
        0,
        "sea level rise|rising sea levels|rising sea level|rise in sea level",
        "élévation du niveau de la mer|montée du niveau de la mer|montée des eaux de la mer|montée des océans",
        "nivo lanmè k ap monte|nivo lanmè a ap monte|nivo lanmè a monte|ogmantasyon nivo lanmè|monte nivo lanmè",
    ),
    (
        "cf-sea_surface_temperature",
        0,
        "sea surface temperature|sea surface temperatures|sst",
        "température de surface de la mer|température à la surface de la mer|température de surface des océans",
        "tanperati sifas lanmè|tanperati sifas dlo lanmè|tanperati dlo sou sifas lanmè|tanperati sou sifas lanmè",
    ),
    (
        "cf-sea_water_density",
        0,
        "seawater density|sea water density|density of seawater",
        "masse volumique de l’eau de mer|densité de l’eau de mer",
        "dansite dlo lanmè",
    ),
    (
        "nos-pressure",
        0,
        "seawater pressure|sea water pressure|water pressure in the ocean|ocean pressure|pressure at depth",
        "pression de l’eau de mer|pression sous-marine|pression en profondeur|pression hydrostatique",
        "presyon dlo lanmè|presyon anba dlo|presyon nan fon lanmè",
    ),
    (
        "cf-sea_water_salinity",
        0,
        "seawater salinity|salinity|sea water salinity|ocean salinity",
        "salinité de l’eau de mer|salinité|salinité des océans|teneur en sel de l’eau de mer",
        "salinite dlo lanmè|salinite|kantite sèl nan dlo lanmè|kantite sèl ki nan lanmè",
    ),
    (
        "cf-sea_water_temperature",
        0,
        "seawater temperature|sea water temperature|ocean temperature",
        "température de l’eau de mer|température de la mer|température de l’océan|température des océans",
        "tanperati dlo lanmè|tanperati lanmè|tanperati oseyan",
    ),
    (
        "nos-seaweed",
        0,
        "seaweed|seaweeds|marine algae",
        "algues marines|algue marine",
        "alg lanmè|alg nan lanmè",
    ),
    (
        "cf-sea_surface_wave_significant_height",
        0,
        "significant wave height|significant wave heights",
        "hauteur significative des vagues|hauteur significative de la houle",
        "wotè siyifikatif vag yo|wotè siyifikatif vag|wotè mwayèn tyè vag ki pi wo yo",
    ),
    ("nos-sonar", 0, "sonar", "sonar", "sonar"),
    (
        "nos-sound",
        0,
        "sound in the ocean|sound underwater|underwater sound|sound in seawater",
        "son dans l’océan|son dans la mer|son sous l’eau|son dans l’eau",
        "son anba dlo|son nan lanmè|son nan dlo lanmè",
    ),
    (
        "nos-stormsurge-stormtide",
        0,
        "storm surge|storm surges",
        "onde de tempête|ondes de tempête|surcote de tempête",
        "lanmè ki monte akòz tanpèt|onn tanpèt|monte dlo lanmè pandan yon tanpèt",
    ),
    (
        "nos-thermocline",
        0,
        "thermocline|thermoclines",
        "thermocline|thermoclines",
        "tèmoklin|tèrmoklin",
    ),
    (
        "nos-tides",
        0,
        "tide|tides",
        "marée|marées",
        "lamare|mare lanmè|lanmè a monte desann|lanmè monte desann|lanmè a monte epi li desann",
    ),
    (
        "nos-tide-gauge",
        0,
        "tide gauge|tide gauges|tidal gauge",
        "marégraphe|marégraphes",
        "aparèy pou mezire nivo lanmè|maregraf",
    ),
    (
        "nos-tidescurrents",
        0,
        "tides and currents|a tide and a current|tide and current",
        "marées et courants|la marée et le courant|marée et courant",
        "lamare ak kouran lanmè|lamare ak kouran|mare ak kouran lanmè",
    ),
    ("nos-tsunami", 0, "tsunami|tsunamis", "tsunami|tsunamis", "tsounami|tsunami"),
    (
        "nos-upwelling",
        0,
        "upwelling|coastal upwelling",
        "remontée d’eaux profondes|remontée des eaux profondes|remontée d’eau froide|upwelling",
        "dlo frèt k ap monte sot nan fon lanmè|remonte dlo frèt nan fon lanmè",
    ),
    (
        "nos-watershed",
        0,
        "watershed|watersheds|drainage basin",
        "bassin versant|bassins versants",
        "basen vèsan",
    ),
)


def _words(text: str) -> tuple[str, ...]:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("œ", "oe"))
    plain = "".join(c for c in folded if not unicodedata.combining(c))
    # Keep CF variable names atomic. A suffixed variable can denote another quantity.
    return tuple(re.findall(r"\w+", plain))


# Long phrases take priority over embedded labels. These broader senses provide no
# evidence for the shorter ocean terms. In particular a marée noire is an oil spill.
_EXCLUDE = (
    "marée noire",
    "marées noires",
    "marée humaine",
    "marée verte",
    "raz-de-marée",
    "black tide",
    "tide detergent",
    "coral color",
    "couleur corail",
    "Dell Latitude",
    "salinité du sol",
    "soil salinity",
    "salinite tè",
    "salinité du sang",
    "toute latitude",
    "formation sst",
)
_LIVE = re.compile(
    r"\b(?:aujourd hui|maintenant|en direct|en temps reel|actuellement|demain|alertes?|"
    r"previsions?|ce soir|en ce moment|jodi a|jodia|kounye a|kounyea|kounye la|demen|"
    r"aswe a|alet meteyo|previzyon|avetisman|forecasts?|when will|warnings?|"
    r"live (?:tides?|hurricane|map|updates?))\b"
)


@lru_cache(maxsize=1)
def _catalog():
    # Keep only the selected passages after the corpus checksum and IDs have been checked.
    docs = {doc.id: doc for doc in documents()}
    result = []
    by_name = {}
    tables = {lang: dict.fromkeys(map(_words, _EXCLUDE)) for lang in (None, "en", "fr", "ht")}
    for key, paragraph, en, fr, ht in _VOCABULARY:
        doc = docs[key]
        forms = {"en": en.split("|"), "fr": fr.split("|"), "ht": ht.split("|")}
        if doc.source == CF:
            for names in forms.values():
                names.append(doc.title)
        passage = doc.paragraphs[paragraph]
        excerpt = next(excerpts(passage, max_chars=330))
        if excerpt not in passage or key in by_name:
            raise ValueError(f"Check terminology entry for {key}")
        item = Term(
            id=key,
            title=doc.title,
            source=doc.source,
            url=doc.url,
            excerpt=excerpt,
            **{lang: names[0] for lang, names in forms.items()},
        )
        result.append(item)
        by_name[key] = item
        by_name[doc.title.casefold()] = item
        for lang, names in forms.items():
            for alias in names:
                words = _words(alias)
                for table in (tables[None], tables[lang]):
                    if not words or table.setdefault(words, item) != item:
                        raise ValueError(f"Ambiguous ocean search form {alias}")
    return tuple(result), by_name, tables


def match(question: str, lang: Language | None = None) -> list[Term]:
    """Match explicit phrases left-to-right, preferring the longest at each position."""
    _, by_name, tables = _catalog()
    key = question.strip().casefold()
    if key in by_name and (lang in (None, "en") or key == by_name[key].id):
        return [by_name[key]]
    words = _words(question)
    normalized = " ".join(words)
    if OUT_OF_SCOPE.search(normalized) or _LIVE.search(normalized):
        return []
    table = tables[lang]
    longest = max(map(len, table))
    found = {}
    start = 0
    while start < len(words):
        for end in range(min(start + longest, len(words)), start, -1):
            phrase = words[start:end]
            if phrase in table:
                item = table[phrase]
                if item is not None:
                    found[item.id] = item
                start = end
                break
        else:
            start += 1
    return list(found.values())


@router.get("")
def terms(
    q: Annotated[str | None, Query(max_length=400)] = None, lang: Language | None = None
) -> list[Term]:
    """Browse all labels, or find topics in a question. Evidence remains in English."""
    if q is None:
        return list(_catalog()[0])
    return match(q, lang)
