"""The field guide must agree with the archived snapshot regardless of language or picker."""

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.notebooks.snapshot import Selection, capture, digest
from app.ocean_ai import local
from app.ocean_ai.field_guide import facts, router

BASE = "/ocean-ai/field-guide"
HERE = {"lat": 18.5, "lon": -74.5}
DETAIL = {**HERE, "station_id": "42058", "year": 2016, "month": 10, "storm_id": "AL142016"}
WITH_AIR = {**DETAIL, "air_year": 2016, "air_month": 10}


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as test:
        yield test


def test_public_guide_uses_notebook_data_but_accepts_no_private_content(client):
    snapshot = capture(Selection(**DETAIL))
    expected = digest(snapshot.model_dump(mode="json"))
    for lang in ("en", "fr", "ht"):
        response = client.post(BASE, json={"selection": DETAIL, "language": lang})
        assert response.status_code == 200
        report = response.json()
        assert report["snapshot_sha256"] == expected
        assert report["mode"] == "direct" and report["selected"] is None
        cards = {f["key"]: f for f in report["facts"]}
        assert len(cards) == 5
        assert "AL142016" in cards["storm"]["answer"]
        assert "-17" in cards["relief"]["answer"]
        assert "729/744" in cards["waves"]["answer"]
        assert ("10.350" if lang == "en" else "10,350") in cards["waves"]["answer"]
        assert ("29.091" if lang == "en" else "29,091") in cards["profile"]["answer"]
        assert cards["weather"]["sha256"] == snapshot.ndbc.sha256
        assert all(f["source_url"].startswith("https://") for f in cards.values())


def test_missing_station_and_storm_are_never_synthesized(client):
    response = client.post(BASE, json={"selection": HERE}).json()
    assert [r["key"] for r in response["facts"]] == ["relief", "profile"]
    snap = capture(Selection(**DETAIL))
    snap.ndbc.wave_hours = 0
    snap.ndbc.wind_hours = 0
    assert [f.key for f in facts(snap, "en")] == ["relief", "profile", "storm"]
    outside = client.post(BASE, json={"selection": {"lat": 78.0, "lon": -151.0}}).json()
    assert outside["mode"] == "abstained" and not outside["facts"]


def test_null_air_inputs_leave_v1_bytes_and_absent_coverage_suppresses_card(client):
    old = client.post(BASE, json={"selection": DETAIL})
    explicit = client.post(
        BASE, json={"selection": {**DETAIL, "air_year": None, "air_month": None}}
    )
    assert old.content == explicit.content
    outside = client.post(BASE, json={"selection": {**WITH_AIR, "lon": -95}}).json()
    assert "atmosphere" not in {c["key"] for c in outside["facts"]}
    assert any("outside the regional NCEP" in msg for msg in outside["warnings"])
    independent = capture(Selection(**HERE, air_year=2016, air_month=10))
    assert independent.ndbc is None and independent.woa23.month == 0
    assert [c.key for c in facts(independent, "en")] == ["relief", "profile", "atmosphere"]


@pytest.mark.parametrize(
    ("lang", "question", "surface", "grid", "buoy"),
    [
        ("en", "What was the air pressure?", "near-surface", "2.5°", "Buoy"),
        ("fr", "Quelle était la pression ?", "près de la surface", "2,5°", "bouées"),
        ("ht", "Ki presyon an?", "toupre sifas la", "2,5°", "bouwe"),
    ],
)
def test_paired_air_card_is_grounded_and_reachable_with_six_facts(
    client, lang, question, surface, grid, buoy
):
    snapshot = capture(Selection(**WITH_AIR))
    air = snapshot.ncep
    payload = {"selection": WITH_AIR, "language": lang}
    direct = client.post(BASE, json=payload).json()
    assert direct["snapshot_sha256"] == digest(snapshot.model_dump(mode="json"))
    assert len(direct["facts"]) == 6
    card = direct["facts"][-1]
    assert card["key"] == "atmosphere" and card["sha256"] == air.sha256
    assert card["source_url"] == air.source_url and card["digest_scope"] == air.digest_scope
    assert (card["lat"], card["lon"]) == (air.lat, air.lon)
    for text in ("2016-10 UTC", surface, "sigma", grid, buoy):
        assert text in card["answer"]
    for value, unit in ((air.slp_hpa, "hPa"), (air.air_sigma995_c, "°C")):
        number = f"{value:,.2f}" if lang == "en" else f"{value:.2f}".replace(".", ",")
        assert f"{number} {unit}" in card["answer"]

    query = {**payload, "use_llm": True, "question": question}
    with patch.object(local, "select", return_value=5) as selector:
        result = client.post(BASE, json=query).json()
    candidates = selector.call_args.args[1]
    assert len(candidates) == 5 and candidates[-1].excerpt == card["answer"]
    assert result["facts"] == direct["facts"] and result["selected"] == "atmosphere"
    with patch.object(local, "select", return_value=6):
        assert client.post(BASE, json=query).status_code == 503


@pytest.mark.parametrize(
    "fields",
    [
        {"language": "es"},
        {"question": "abc"},
        {"use_llm": True},
        {"question": "  ", "use_llm": True},
        {"project_id": 1},
        {"text": "a private note"},
        {"selection": {**HERE, "station_id": "42058"}},
        {"selection": {**HERE, "air_month": 9}},
        {"selection": {**HERE, "air_year": 2025}},
        {"selection": {**HERE, "lon": -181}},
        {"selection": {**HERE, "storm_id": ".."}},
    ],
)
def test_public_payload_is_strict(client, fields):
    assert client.post(BASE, json={"selection": HERE, **fields}).status_code == 422


def test_local_selection_cannot_rewrite_measurements(client):
    query = {
        "selection": DETAIL,
        "use_llm": True,
        "question": "What was the peak hourly wave height?",
    }
    direct = client.post(BASE, json={"selection": DETAIL}).json()
    for choice, mode, key in [(3, "llm", "waves"), (0, "abstained", None)]:
        with patch.object(local, "select", return_value=choice):
            result = client.post(BASE, json=query).json()
        assert result["facts"] == direct["facts"] and result["selected"] == key
        assert result["mode"] == mode
    with patch.object(local, "select", side_effect=local.SelectorUnavailable):
        result = client.post(BASE, json=query).json()
        assert result["mode"] == "unavailable" and result["selected"] is None
        assert result["facts"] == direct["facts"]
    with patch.object(local, "select", return_value=99):
        assert client.post(BASE, json=query).status_code == 503
