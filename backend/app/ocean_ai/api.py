"""Public ocean-science reference API, deliberately independent from vehicle controls."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import local
from .catalog import DATA
from .evidence import index
from .language import load_model

router = APIRouter(prefix="/ocean-ai", tags=["Ocean science"])
EXAMPLES = [
    "What is a thermocline?",
    "Why is the ocean salty?",
    "How does temperature affect sound in the ocean?",
    "What drives ocean currents?",
    "What does sea_surface_temperature mean?",
    "What are the units of sea_water_pressure?",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Question(Input):
    question: str = Field(min_length=3, max_length=400)
    limit: int = Field(default=3, ge=1, le=5)
    use_llm: bool = False


class Source(BaseModel):
    id: str
    title: str
    url: str
    source: str


class Citation(Source):
    excerpt: str
    score: float = Field(description="Lexical ranking score, not a probability. Exact IDs score 1.")


class Result(BaseModel):
    answer: str
    abstained: bool
    mode: Literal["extractive", "llm", "abstained"]
    citations: list[Citation]
    notice: str | None


class Prompt(Input):
    checkpoint: Literal["compact", "wide"] = "compact"
    text: str = Field(min_length=1, max_length=400)
    top_k: int = Field(default=5, ge=1, le=10)


class ModelStatus(BaseModel):
    name: str
    parameters: int
    train_tokens: int
    validation_tokens: int
    test_tokens: int
    perplexity: float
    baseline_perplexity: float
    test_perplexity: float
    test_baseline_perplexity: float
    best_epoch: int
    weights_sha256: str
    corpus_sha256: str


class Status(BaseModel):
    name: str
    documents: int
    passages: int
    tokens: int
    sources: list[str]
    example_questions: list[str]
    model: ModelStatus
    comparison: ModelStatus
    llm_enabled: bool


@router.get("/status")
def status() -> Status:
    """Metrics from the selected checkpoint. Availability of the optional server is not probed."""
    _, _, report = load_model()
    evidence = index()
    return Status(
        name="GeoAntilles Ocean AI",
        documents=len(evidence.records),
        passages=len(evidence.rows),
        tokens=report["corpus_tokens"],
        sources=sorted({doc.source for doc in evidence.records}),
        example_questions=EXAMPLES,
        model=ModelStatus.model_validate(report),
        comparison=ModelStatus.model_validate(load_model(DATA / "wide")[2]),
        llm_enabled=bool(local.configuration()),
    )


@router.get("/sources")
def sources() -> list[Source]:
    """Identifiers and original source links, with no copied media."""
    return [Source.model_validate(doc, from_attributes=True) for doc in index().records]


@router.post("/ask")
def ask(payload: Question) -> Result:
    """Answer from a local, cited passage. Model-generated prose is never returned."""
    candidates = index().search(payload.question, payload.limit)
    notice = None
    mode = "extractive"
    if candidates and payload.use_llm:
        try:
            choice = local.select(payload.question, candidates)
            if choice == 0:
                candidates = []
            else:
                candidates.insert(0, candidates.pop(choice - 1))
                mode = "llm"
                notice = (
                    "A local language model selected the passage. The text comes from the source."
                )
        except local.SelectorUnavailable:
            notice = "The local language model is unavailable. Showing the offline search result."
    if not candidates:
        return Result(
            answer="I could not find enough evidence in this collection to answer that question.",
            abstained=True,
            mode="abstained",
            citations=[],
            notice="Try an ocean science topic or a CF variable name. The archive has no live readings.",
        )
    citations = [
        Citation(
            **Source.model_validate(c.document, from_attributes=True).model_dump(),
            excerpt=c.excerpt,
            score=c.score,
        )
        for c in candidates
    ]
    return Result(
        answer=citations[0].excerpt,
        abstained=False,
        mode=mode,
        citations=citations,
        notice=notice,
    )


@router.post("/predict")
def predict(payload: Prompt) -> dict:
    """Inspect the locally trained decoder's next-token probabilities for a short phrase."""
    model, tokenizer, report = (
        load_model() if payload.checkpoint == "compact" else load_model(DATA / "wide")
    )
    tokens = tokenizer.encode(payload.text)
    if not tokens:
        raise HTTPException(422, "The prompt contains no supported tokens.")
    distribution = model.predict(tokens)
    return {
        "name": report["name"],
        "checkpoint": payload.checkpoint,
        "context_tokens": min(len(tokens) + 1, model.shape.context),
        "truncated": len(tokens) + 1 > model.shape.context,
        "predictions": [
            {"token": tokenizer.vocab[k], "probability": float(distribution[k])}
            for k in distribution.argsort()[::-1][: payload.top_k]
        ],
        "notice": "Next-token probabilities from a small experimental model. Use /ask for sourced evidence.",
    }
