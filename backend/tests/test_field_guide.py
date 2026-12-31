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
