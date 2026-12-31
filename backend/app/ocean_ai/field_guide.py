"""Generate localized, source-linked answers from a public archive selection.

Numerical values are read from the same verified snapshots as project notebooks.
No account, saved note, title, project identifier or private text is an input.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.notebooks.snapshot import Evidence, Selection, Snapshot, capture, digest

from . import local

router = APIRouter(prefix="/ocean-ai", tags=["Ocean science"])
Language = Literal["en", "fr", "ht"]
Key = Literal["relief", "profile", "waves", "weather", "storm", "atmosphere"]


class GuideQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    selection: Selection
    language: Language = "en"
    question: str | None = Field(default=None, min_length=3, max_length=300)
    use_llm: bool = False

    @model_validator(mode="after")
    def explicit_mode(self):
        if bool(self.question) != self.use_llm:
            raise ValueError("Provide a question only when requesting local passage selection")
        return self


class Fact(BaseModel):
    key: Key
    question: str
    answer: str
    source: str
    source_url: str
    sha256: str
    digest_scope: str
    lat: float
    lon: float


class Guide(BaseModel):
    language: Language
    selection: Selection
    snapshot_sha256: str
    mode: Literal["direct", "llm", "abstained", "unavailable"]
    selected: Key | None
    facts: list[Fact]
    warnings: list[str]


@dataclass(frozen=True)
class _Heading:
    title: str


@dataclass(frozen=True)
class _Passage:
    document: _Heading
    excerpt: str


def facts(snapshot: Snapshot, language: Language) -> list[Fact]:
    pos = {"en": 0, "fr": 1, "ht": 2}[language]
    cards = []

    def add(key: Key, source: str, evidence: Evidence, questions, answers):
        cards.append(
            Fact(
                key=key,
                question=questions[pos],
                answer=answers[pos],
                source=source,
                source_url=evidence.source_url,
                sha256=evidence.sha256,
                digest_scope=evidence.digest_scope,
                lat=evidence.lat,
                lon=evidence.lon,
            )
        )

    def fmt(value, digits=2):
        if value is None:
            return ("unavailable", "indisponible", "pa disponib")[pos]
        return (
            f"{value:,.{digits}f}" if language == "en" else f"{value:.{digits}f}".replace(".", ",")
        )

    if tile := snapshot.etopo:
        mean = fmt(tile.mean_m, 0)
        low, high, n = fmt(tile.low_m, 0), fmt(tile.high_m, 0), tile.samples
        add(
            "relief",
            "NOAA ETOPO 2022",
            tile,
            (
                "What is the terrain elevation here?",
                "Quelle est l’altitude du terrain ici ?",
                "Ki wotè tè a nan zòn sa a ?",
            ),
            (
                f"The mean elevation of {n} model cells is {mean} m. Their range is {low} to {high} m. This area average cannot establish water depth at a point.",
                f"L’altitude moyenne de {n} cellules du modèle est de {mean} m. Les valeurs vont de {low} à {high} m. Cette moyenne ne donne pas la profondeur de l’eau en un point précis.",
                f"Wotè mwayèn nan {n} selil modèl la se {mean} m. Valè yo soti nan {low} rive nan {high} m. Mwayèn sa a pa bay pwofondè dlo a nan yon pwen presi.",
            ),
        )

    if water := snapshot.woa23:
        month = f"{water.month:02d}" if water.month else ("annual", "annuelle", "anyèl")[pos]
        context = f"{water.period} · {month}"
        d, km = fmt(water.depth_m, 0), fmt(water.distance_km, 1)
        temp, salt = fmt(water.temperature_c, 3), fmt(water.salinity, 3)
        add(
            "profile",
            "NOAA WOA23",
            water,
            (
                "What are the water temperature and salinity?",
                "Quelle est la température de l’eau et quelle est sa salinité ?",
                "Ki tanperati ak salinite dlo a ?",
            ),
            (
                f"{context} · At {d} m, the climate averages are {temp} °C and practical salinity {salt}. The grid center is {km} km from the selected point.",
                f"{context} · À {d} m, les moyennes climatiques sont de {temp} °C et de {salt} pour la salinité pratique. Le centre de la maille est à {km} km du point choisi.",
                f"{context} · Nan {d} m pwofondè, tanperati mwayèn nan se {temp} °C epi salinite pratik mwayèn nan se {salt}. Sant selil la a {km} km de pwen ou chwazi a.",
            ),
        )

    if station := snapshot.ndbc:
        period = f"{station.station_id} · {station.year}-{station.month:02d} UTC"
        km = fmt(station.distance_km, 1)
        if station.wave_hours:
            avg, peak = fmt(station.mean_wave_m, 3), fmt(station.max_wave_m, 3)
            n, total = station.wave_hours, station.hours
            add(
                "waves",
                "NOAA NDBC",
                station,
                (
                    "How high were the waves at this buoy?",
                    "Quelle était la hauteur des vagues à cette bouée ?",
                    "Ki wotè vag yo te genyen bò bouwe sa a ?",
                ),
                (
                    f"{period} · Mean significant wave height was {avg} m and the highest hourly value was {peak} m. Coverage was {n}/{total} hours. The buoy was {km} km from the selected point.",
                    f"{period} · La hauteur significative moyenne des vagues était de {avg} m et le maximum horaire de {peak} m. Couverture de {n}/{total} heures. La bouée était à {km} km du point choisi.",
                    f"{period} · Wotè siyifikatif mwayèn vag yo te {avg} m. Pi gwo valè pou yon èdtan te {peak} m. Gen done pou {n}/{total} èdtan. Bouwe a te a {km} km de pwen ou chwazi a.",
                ),
            )
        if station.wind_hours:
            speed, peak, n = (
                fmt(station.mean_wind_ms, 3),
                fmt(station.max_wind_ms, 3),
                station.wind_hours,
            )
            add(
                "weather",
                "NOAA NDBC",
                station,
                (
                    "How strong was the wind at the buoy?",
                    "Quelle était la vitesse du vent à la bouée ?",
                    "Ki vitès van an te genyen bò bouwe a ?",
                ),
                (
                    f"{period} · Mean wind speed was {speed} m/s over {n} observed hours. The highest hourly average was {peak} m/s. The buoy was {km} km from the selected point.",
                    f"{period} · La vitesse moyenne du vent était de {speed} m/s sur {n} heures de données. La moyenne horaire maximale était de {peak} m/s. La bouée était à {km} km du point choisi.",
                    f"{period} · Vitès mwayèn van an te {speed} m/s pandan {n} èdtan ki gen done yo. Pi gwo mwayèn pou yon èdtan te {peak} m/s. Bouwe a te a {km} km de pwen ou chwazi a.",
                ),
            )

    if storm := snapshot.hurdat2:
        storm_name = f"{storm.name} · {storm.storm_id}"
        km, instant = fmt(storm.distance_km, 1), storm.time
        add(
            "storm",
            "NOAA NHC HURDAT2",
            storm,
            (
                "How close did the recorded storm track come?",
                "À quelle distance la trajectoire enregistrée est-elle passée ?",
                "Ki distans ki te genyen ant pwen an ak pozisyon tanpèt la ki pi pre a ?",
            ),
            (
                f"{storm_name} · The closest of {storm.fixes} reported fixes was {km} km away at {instant}. The storm could have passed closer between fixes.",
                f"{storm_name} · Sur {storm.fixes} positions enregistrées, la plus proche était à {km} km à {instant}. La tempête a pu passer plus près entre deux positions.",
                f"{storm_name} · Pami {storm.fixes} pozisyon yo te anrejistre, sa ki pi pre a te a {km} km nan {instant}. Tanpèt la te ka pase pi pre ant de mezi.",
            ),
        )
    if air := snapshot.ncep:
        period = f"{air.year}-{air.month:02d} UTC"
        km = fmt(air.distance_km, 1)
        temp, pressure = fmt(air.air_sigma995_c), fmt(air.slp_hpa)
        add(
            "atmosphere",
            "NOAA PSL NCEP/NCAR Reanalysis 1",
            air,
            (
                "What were the monthly mean air temperature and sea level pressure?",
                "Quelles étaient les moyennes mensuelles de température de l’air et de pression au niveau de la mer ?",
                "Ki tanperati lè a ak presyon nan nivo lanmè a an mwayèn pou mwa sa a ?",
            ),
            (
                f"{period} · Mean near-surface air temperature was {temp} °C (sigma 0.995) and mean sea level pressure was {pressure} hPa. The model estimates come from a point {km} km away on a coarse 2.5° grid. Buoy observations are separate.",
                f"{period} · La température moyenne de l’air près de la surface était de {temp} °C (sigma 0,995) et la pression moyenne au niveau de la mer de {pressure} hPa. Ces estimations proviennent d’un point à {km} km sur la grille de 2,5° du modèle. Les mesures des bouées sont distinctes.",
                f"{period} · Tanperati mwayèn lè a toupre sifas la te {temp} °C (sigma 0,995). Presyon mwayèn nan nivo lanmè a te {pressure} hPa. Modèl la bay estimasyon sa yo pou yon pwen ki a {km} km sou yon griy ki gen espas 2,5° ant pwen yo. Mezi bouwe yo apa.",
            ),
        )
    return cards


def _shortlist(cards: list[Fact], question: str) -> list[Fact]:
    """Keep the selector's five-passage limit while retaining every card in the response."""
    if len(cards) <= 5:
        return cards

    def words(text: str) -> set[str]:
        letters = unicodedata.normalize("NFKD", text.casefold())
        folded = "".join(c for c in letters if not unicodedata.combining(c))
        return set(re.findall(r"[a-z0-9]{3,}", folded))

    query = words(question)
    matches = [query & words(f"{c.key} {c.source} {c.question} {c.answer}") for c in cards]
    counts = Counter(term for match in matches for term in match)

    # Favor words specific to a single card. Preserve archive order for ties and display.
    def score(index: int):
        terms = matches[index]
        return sum(counts[word] == 1 for word in terms), len(terms)

    positions = sorted(range(len(cards)), key=score, reverse=True)[:5]
    return [cards[i] for i in sorted(positions)]


@router.post("/field-guide", response_model=Guide)
def field_guide(request: GuideQuery) -> Guide:
    """Build only supported facts. The optional local model may pick one card or decline."""
    snapshot = capture(request.selection)
    cards = facts(snapshot, request.language)
    response = Guide(
        language=request.language,
        selection=request.selection,
        snapshot_sha256=digest(snapshot.model_dump(mode="json")),
        mode="direct" if cards else "abstained",
        selected=None,
        facts=cards,
        warnings=snapshot.warnings,
    )
    if request.use_llm and request.question and cards:
        shortlist = _shortlist(cards, request.question)
        candidates = [_Passage(_Heading(c.question), c.answer) for c in shortlist]
        try:
            chosen = local.select(request.question, candidates)
        except local.SelectorUnavailable:
            response.mode = "unavailable"
        else:
            if chosen == 0:
                response.mode = "abstained"
            elif 1 <= chosen <= len(shortlist):
                response.mode = "llm"
                response.selected = shortlist[chosen - 1].key
            else:
                raise HTTPException(503, "Local selector returned an invalid position")
    return response
