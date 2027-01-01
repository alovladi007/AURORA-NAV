"""Small offline CF lookup and experiment with a separately configured local encoder."""

import json
import os
from functools import lru_cache
from threading import BoundedSemaphore

import httpx
import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .catalog import DATA, sha256
from .units import OUT, clean, embed, examples, features, normalized, rank

router = APIRouter(prefix="/ocean-ai/units", tags=["Ocean science"])
_slot = BoundedSemaphore(1)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    name: str = Field(min_length=2, max_length=180)
    use_encoder: bool = False


@lru_cache(maxsize=1)
def artifact():
    try:
        report = json.loads((OUT / "report.json").read_text())
        if report["corpus_sha256"] != sha256((DATA / "corpus.jsonl").read_bytes()):
            raise ValueError("Unit vocabulary mismatch")
        path = OUT / "head.npz"
        if report["weights_sha256"] != sha256(path.read_bytes()):
            raise ValueError("Unit model mismatch")
        with np.load(path, allow_pickle=False) as src:
            weights = dict(src)
        return report, weights
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Unit model unavailable") from exc


def local_port():
    value = os.getenv("AURORA_OCEAN_ENCODER_PORT", "")
    return (
        int(value)
        if value.isascii() and value.isdigit() and len(value) <= 5 and 0 < int(value) < 65536
        else None
    )


@router.get("")
def overview():
    report, _ = artifact()
    return {
        **{key: v for key, v in report.items() if key not in ("labels", "vocabulary")},
        "classes": len(report["labels"]),
        "encoder_configured": bool(local_port()) and "encoder" in report,
        "notice": "The classifiers estimate canonical units from variable names only. Use the published definition when available.",
    }


def predicted(kind, vectors, report, weights):
    x = normalized(vectors - weights[kind + "_center"]).astype(float)
    scores = x @ weights[kind + "_weights"] + weights[kind + "_bias"]
    return [report["labels"][k] for k in rank(scores)[0]]


@router.post("")
def inspect_unit(payload: Input):
    report, weights = artifact()
    text = clean(payload.name)
    if not text:
        raise HTTPException(422, "Supply a variable name containing letters or digits")
    match = next((d for d in examples() if d[0].casefold() == payload.name.casefold()), None)
    query = features([text], report["vocabulary"])
    lexical = predicted("lexical", query, report, weights) if query.any() else []
    neural = []
    mode = "disabled"
    if payload.use_encoder:
        port = local_port()
        mode = "unavailable"
        if port and "encoder" in report and _slot.acquire(blocking=False):
            try:
                dense = embed([text], report["encoder"]["variant"], port, timeout=8)
                neural = predicted("qwen", dense, report, weights)
                mode = "local"
            except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
                pass
            finally:
                _slot.release()
    return {
        "name": payload.name,
        "reference": dict(name=match[0], unit=match[1], split=match[2], url=match[3])
        if match
        else None,
        "lexical": lexical,
        "qwen": neural,
        "encoder": mode,
        "notice": "Ranked guesses can be wrong, especially for rare or unfamiliar terms. No unit conversion is applied.",
    }
