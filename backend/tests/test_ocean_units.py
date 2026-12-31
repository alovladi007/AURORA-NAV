"""Verify the shipped classifiers and the distinction between estimates and source data."""

import json
from collections import Counter

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.ocean_ai import unit_api, units


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(unit_api.router)
    return TestClient(app)


def test_macro_recall_keeps_distinct_unseen_units_separate():
    truth = ["K", "K", "m", "s-2", "s-2", "mol2 kg-2"]
    ranked = np.array([[0, 1], [1, 0], [1, 0], [0, 1], [1, 0], [0, 1]])
    metrics = units.counts(truth, ranked, ["K", "m"])
    assert metrics["macro_recall"] == pytest.approx((0.5 + 1 + 0 + 0) / 4)
    assert metrics["unseen_labels"] == 3
    assert metrics["top1"] == 2 and metrics["top3"] == 3


def test_unit_model_inputs_and_held_out_counts():
    report, arrays = unit_api.artifact()
    examples = units.examples()
    assert len(examples) == 1245
    assert Counter(row[2] for row in examples) == report["splits"]
    train = [row for row in examples if row[2] == "train"]
    assert units.lexical_names([n for n, *_ in train]) == report["vocabulary"]
    assert sorted({u for _, u, *_ in train}) == report["labels"]
    test = [row for row in examples if row[2] == "test"]
    assert [r["name"] for r in report["held_out"]] == [row[0] for row in test]
    assert [r["unit"] for r in report["held_out"]] == [row[1] for row in test]
    totals = Counter(r["unit"] for r in report["held_out"])
    assert len(totals) == 37
    assert len(set(totals) - set(report["labels"])) == 3
    for key in ("qwen", "lexical"):
        model = report["models"][key]
        weights = arrays[key + "_weights"]
        assert model["parameters"] == weights.size + len(report["labels"])
        assert weights.shape[1] == len(report["labels"])
        assert np.isfinite(weights).all()
        assert model["reg"] == max(model["validation"], key=lambda s: s["top1"])["reg"]
        assert model["test"]["top1"] == sum(r[key][0] == r["unit"] for r in report["held_out"])
        assert model["test"]["top3"] == sum(r["unit"] in r[key] for r in report["held_out"])
        correct = Counter(r["unit"] for r in report["held_out"] if r[key][0] == r["unit"])
        macro = sum(correct[unit] / n for unit, n in totals.items()) / len(totals)
        assert model["test"]["macro_recall"] == pytest.approx(macro)
    assert arrays["qwen_weights"].shape[0] == report["encoder"]["width"]
    for record in report["held_out"]:
        x = units.features([record["name"]], report["vocabulary"])
        assert unit_api.predicted("lexical", x, report, arrays) == record["lexical"]


def test_public_dictionary_and_unknown_unit(client, monkeypatch):
    monkeypatch.delenv("AURORA_OCEAN_ENCODER_PORT", raising=False)
    info = client.get("/ocean-ai/units").json()
    assert info["records"] == 1245 and not info["encoder_configured"]
    assert "vocabulary" not in info
    known = client.post(
        "/ocean-ai/units", json={"name": "sea_water_pressure", "use_encoder": True}
    ).json()
    assert known["reference"]["unit"] == "dbar"
    assert known["reference"]["url"].endswith("#sea_water_pressure")
    assert known["encoder"] == "unavailable" and known["qwen"] == []
    assert len(known["lexical"]) == 3
    unseen = client.post("/ocean-ai/units", json={"name": "zqzxyzzabc"}).json()
    assert unseen["reference"] is None and unseen["lexical"] == []
    assert client.post("/ocean-ai/units", json={"name": "   "}).status_code == 422
    assert (
        client.post(
            "/ocean-ai/units", json={"name": "test", "url": "http://example.org"}
        ).status_code
        == 422
    )


def test_invalid_embedding_service_falls_back(monkeypatch, client):
    monkeypatch.setenv("AURORA_OCEAN_ENCODER_PORT", "1234")

    def bad(*args, **kwargs):
        raise ValueError("Incorrect width")

    monkeypatch.setattr(unit_api, "embed", bad)
    result = client.post(
        "/ocean-ai/units", json={"name": "sea_surface_temperature", "use_encoder": True}
    ).json()
    assert result["encoder"] == "unavailable"
    assert result["reference"]["unit"] == "K" and result["lexical"]
    monkeypatch.setenv("AURORA_OCEAN_ENCODER_PORT", "localhost:8765")
    assert unit_api.local_port() is None


def test_local_encoder_preserves_input_order(monkeypatch):
    import httpx

    client = httpx.Client

    def handler(request):
        assert request.url.host == "127.0.0.1"
        body = json.loads(request.content)
        assert body["input"] == ["sea water", "ocean"]
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "data": [
                    {"index": 1, "embedding": [0, 1] + [0] * 894},
                    {"index": 0, "embedding": [1, 0] + [0] * 894},
                ],
            },
        )

    monkeypatch.setattr(
        units.httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )
    x = units.embed(["sea_water", "Ocean"], "0.5", 8081)
    assert np.array_equal(x[:, :2], np.eye(2))
