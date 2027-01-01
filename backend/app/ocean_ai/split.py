"""Document-level partitions with repeated sentences and cross-split shingles removed."""

import re
from collections import defaultdict

from .catalog import CF, Document, documents, sha256

SPLITS = ("train", "validation", "test")


def group_key(document: Document) -> str:
    if document.source != CF:
        return document.id
    # Put obvious sibling component fields into a single partition.
    return re.sub(
        r"\b(eastward|northward|x|y|upward|downward|downwelling|upwelling)\b",
        "component",
        document.id.replace("_", " "),
    )


def split_name(group: str) -> str:
    bucket = int(sha256(group.encode())[:8], 16) % 100
    return "train" if bucket < 80 else ("validation" if bucket < 90 else "test")


def sentences(paragraph):
    return re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"])', paragraph)


def normalized(text):
    return re.findall("[a-z0-9]+", text.casefold())


def shingles(words, size=8):
    for index in range(len(words) - size + 1):
        yield " ".join(words[index : index + size])


def partition(records):
    grouped = defaultdict(list)
    for document in records:
        grouped[split_name(group_key(document))].append(document)

    # Exact duplicates do not count repeatedly. Drop entire held-out sentences when
    # any normalized 8-word sequence already occurs in a prior partition.
    seen_sentences, previous = set(), set()
    for name in SPLITS:
        current = set()
        for doc in grouped[name]:
            kept, tail = [], []
            for paragraph in doc.paragraphs:
                if paragraph.startswith("Canonical units for "):
                    continue
                for sentence in sentences(paragraph):
                    words = normalized(sentence)
                    key = " ".join(words)
                    if len(words) < 4 or key in seen_sentences:
                        continue
                    if any(shingle in previous for shingle in shingles(tail + words)):
                        continue
                    kept.append(sentence)
                    seen_sentences.add(key)
                    current.update(shingles(tail + words))
                    tail = (tail + words)[-7:]
            if kept:
                yield name, doc, " ".join(kept)
        previous.update(current)


def datasets():
    result = {split: [] for split in SPLITS}
    for name, _, text in partition(documents()):
        result[name].append(text)
    return result
