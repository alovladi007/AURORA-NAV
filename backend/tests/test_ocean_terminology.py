"""Check the standalone discovery router without importing the main application or a model."""

import unicodedata
from collections import Counter

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.ocean_ai.catalog import CF, NOAA, documents
from app.ocean_ai.terminology import _VOCABULARY, match, router, terms


def test_every_label_resolves_to_a_verbatim_catalog_passage():
    records = {doc.id: doc for doc in documents()}
    entries = terms()
    assert len(entries) == len({row.id for row in entries}) == 52
    assert Counter(row.source for row in entries) == {NOAA: 46, CF: 6}
    for term in entries:
        doc = records[term.id]
        assert (term.title, term.url, term.source) == (doc.title, doc.url, doc.source)
        assert term.excerpt and any(term.excerpt in p for p in doc.paragraphs)
        assert match(term.id) == match(term.title) == [term]
        for lang in ("en", "fr", "ht"):
            label = getattr(term, lang)
            assert match(label, lang) == [term]
            assert match(unicodedata.normalize("NFD", label.upper())) == [term]


def test_no_alias_collisions_or_hidden_entries():
    for key, _, *labels in _VOCABULARY:
        for lang, forms in zip(("en", "fr", "ht"), labels, strict=True):
            for phrase in forms.split("|"):
                assert [t.id for t in match(phrase, lang)] == [key]
                assert [t.id for t in match(phrase)] == [key]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Qu’est-ce qu’une marée haute ?", ["nos-high-tide"]),
        ("Comment se forment les vagues ?", ["nos-wavesinocean"]),
        ("POURQUOI L'EAU DE MER EST-ELLE SALÉE ?", ["nos-whysalty"]),
        ("Que signifie la salinite pratique ?", ["cf-sea_water_practical_salinity"]),
        ("Qu’est-ce que l’élévation du niveau de la mer ?", ["nos-sealevel"]),
        ("Comment protéger les récifs coralliens ?", ["nos-coralmadeof"]),
        ("Les marées rouges affectent-elles les coraux ?", ["nos-redtide", "nos-coral"]),
        ("Kisa ki lakòz lamare ?", ["nos-tides"]),
        ("Ki sa yon kouran oseyanik ye?", ["nos-current"]),
        ("Poukisa dlo lanme a sale?", ["nos-whysalty"]),
        ("Poukisa koray yo vin blan?", ["nos-coral_bleach"]),
        ("Kisa tanperati sifas dlo lanmè a ye?", ["cf-sea_surface_temperature"]),
        ("Kijan mikwo-plastik afekte resif koray yo?", ["nos-microplastics", "nos-coralmadeof"]),
        ("Ki diferans ki genyen ant lamare ak kouran lanmè?", ["nos-tidescurrents"]),
        ("Kisa mezi pwofondè dlo ye?", ["nos-bathymetry"]),
        ("Why do corals turn white?", ["nos-coral_bleach"]),
        ("How does a tide gauge work?", ["nos-tide-gauge"]),
        ("Where do mangroves live?", ["nos-mangroves"]),
        (
            "What is sea_surface_wave_significant_height?",
            ["cf-sea_surface_wave_significant_height"],
        ),
        ("SST, thermocline, tèmoklin, SST", ["cf-sea_surface_temperature", "nos-thermocline"]),
    ],
)
def test_question_matching_and_longest_phrase(question, expected):
    assert [t.id for t in match(question)] == expected


@pytest.mark.parametrize(
    "question",
    [
        "Quel est le courant électrique ?",
        "Kouran elektrik la koupe",
        "Why is the text vague?",
        "Les vagues de chaleur",
        "Une mare aux grenouilles",
        "marée noire",
        "couleur corail",
        "soil salinity",
        "vagues de froid",
        "The current time",
        "A current account",
        "coralline",
        "maréegraphe",
        "sea_surface_temperature_anomaly",
        "sea_water_practical_salinity_error",
        "Quel est le prix de son billet ?",
        "Ki nivo lanmè a kounye a?",
        "Les prévisions de marée pour aujourd’hui",
        "Live hurricane map",
        "   ",
    ],
)
def test_ambiguous_unrelated_or_live_request(question):
    assert match(question) == []


def test_route_schema_language_and_input_limits():
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    url = "/api/v1/ocean-ai/terms"
    with TestClient(app) as client:
        response = client.get(url)
        assert response.status_code == 200
        all_entries = response.json()
        assert all_entries == [row.model_dump() for row in terms()]
        assert set(all_entries[0]) == {"id", "en", "fr", "ht", "title", "source", "url", "excerpt"}
        query = {"q": "Ki sa yon temoklin ye?", "lang": "ht"}
        selected = client.get(url, params=query).json()
        assert selected == [row for row in all_entries if row["id"] == "nos-thermocline"]
        assert client.get(url, params={**query, "lang": "fr"}).json() == []
        assert client.get(url, params={"q": "mare"}).json() == []
        assert client.get(url, params={"lang": "es"}).status_code == 422
        assert client.get(url, params={"q": "x" * 401}).status_code == 422
