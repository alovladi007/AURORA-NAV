"""Validated, versioned text corpus. Online requests never contact the sources."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

DATA = Path(__file__).with_name("data")
NOAA = "NOAA National Ocean Service"
CF = "CF Standard Name Table v96"


@dataclass(frozen=True)
class Document:
    id: str
    source: str
    url: str
    title: str
    paragraphs: tuple[str, ...]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def documents(directory: Path = DATA) -> list[Document]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    raw = (directory / "corpus.jsonl").read_bytes()
    if sha256(raw) != manifest["corpus_sha256"]:
        raise ValueError("Invalid ocean corpus checksum.")
    records = []
    for line in raw.splitlines():
        row = json.loads(line)
        records.append(Document(**{**row, "paragraphs": tuple(row["paragraphs"])}))
    if len(records) != len({d.id for d in records}) or len(records) != manifest["documents"]:
        raise ValueError("Missing or duplicate ocean document.")
    return records
