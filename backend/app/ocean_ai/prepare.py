"""Create a disk-backed, attributed training corpus without loading a language model."""

import argparse
import gzip
import hashlib
import json
import random
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

from .catalog import CF, DATA, documents, sha256
from .local import selector_messages
from .split import group_key, partition, sentences, split_name

RIGHTS = frozenset({"US-PD", "CC0-1.0", "CC-BY-4.0"})
MAX_LINE = 32_768
SYSTEM = (
    "Interpret the supplied marine science question. Give a concise evidence-based answer. "
    "Distinguish observations, model estimates and long-term climatology."
)


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def reference_examples():
    for split, doc, text in partition(documents()):
        paragraph = doc.paragraphs[0]
        answer = paragraph if doc.source != CF else sentences(paragraph)[0]
        # Only definitions that survived de-duplication and the held-out overlap filter.
        if answer not in text or len(answer.split()) < 4:
            continue
        yield {
            "id": doc.id,
            "group": group_key(doc),
            "question": f"What does {doc.title} mean?" if doc.source == CF else doc.title,
            "answer": answer,
            "source": doc.source,
            "url": doc.url,
            "license": "CC0-1.0" if doc.source == CF else "US-PD",
            "sha256": sha256(paragraph.encode()),
        }


def validate(record):
    for field in ("id", "group", "question", "answer", "source", "url", "license"):
        if (
            not isinstance(record, dict)
            or not isinstance(record.get(field), str)
            or not record[field].strip()
        ):
            raise ValueError(f"Missing or invalid {field}")
        record[field] = record[field].strip()
        if "\0" in record[field] or "<|" in record[field]:
            raise ValueError(f"Unexpected control marker in {field}")
    url = urlparse(record["url"])
    if url.scheme != "https" or not url.hostname or url.username is not None:
        raise ValueError("Expected a public HTTPS evidence URL.")
    if record["license"] not in RIGHTS:
        raise ValueError("Unrecognized license. Supply a reviewed source with known terms.")
    if "sha256" in record and (
        not isinstance(record["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", record["sha256"])
    ):
        raise ValueError("Invalid source SHA-256.")
    if len(record["id"]) > 256 or len(record["group"]) > 256:
        raise ValueError("Identifiers must fit in 256 characters.")
    return record


def external(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        line = 0
        while raw := stream.readline(MAX_LINE + 1):
            line += 1
            if len(raw) > MAX_LINE:
                raise ValueError(f"{path.name} line {line} exceeds {MAX_LINE} bytes.")
            try:
                yield validate(json.loads(raw))
            except ValueError as exc:
                raise ValueError(f"{path.name} line {line}: {exc}") from exc


def qa_messages(row):
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": row["question"]},
        {"role": "assistant", "content": row["answer"]},
    ]


def selector_examples(held):
    """Create selection exercises only from real excerpts within the same split."""
    for rows in held.values():
        for row in rows:
            rng = random.Random(row["id"])
            # Same-source distractors with distinct definitions and different topic names.
            words = set(re.findall("[a-z]{5,}", row["question"].lower()))
            options = [
                other
                for other in rows
                if other["id"] != row["id"]
                and other["source"] == row["source"]
                and other["answer"] != row["answer"]
                and not words.intersection(re.findall("[a-z]{5,}", other["question"].lower()))
            ]
            if len(options) < 3:
                continue
            for supported in (True, False):
                evidence = rng.sample(options, 2 if supported else 3)
                if supported:
                    evidence.append(row)
                rng.shuffle(evidence)
                label = evidence.index(row) + 1 if supported else 0
                choices = [
                    {"number": i, "title": option["question"], "passage": option["answer"]}
                    for i, option in enumerate(evidence, start=1)
                ]
                messages = selector_messages(row["question"], choices)
                messages.append({"role": "assistant", "content": str(label)})
                yield row, messages, [option["id"] for option in evidence]


SCHEMA = """
CREATE TABLE records (
    id TEXT PRIMARY KEY, group_id TEXT NOT NULL, split TEXT NOT NULL,
    question_digest BLOB NOT NULL UNIQUE, source TEXT NOT NULL,
    url TEXT NOT NULL, license TEXT NOT NULL, source_sha256 TEXT
);
CREATE TABLE tasks (
    record_id TEXT NOT NULL REFERENCES records(id), kind TEXT NOT NULL,
    split TEXT NOT NULL, messages TEXT NOT NULL, candidate_ids TEXT NOT NULL
);
CREATE TABLE provenance (input_name TEXT NOT NULL, sha256 TEXT NOT NULL);
"""


def build(output, paths, include_references=True):
    if output.exists():
        raise ValueError("Choose a new output file.")
    output.parent.mkdir(parents=True, exist_ok=True)
    work = output.with_suffix(output.suffix + ".partial")
    work.touch(exist_ok=False)
    try:
        with closing(sqlite3.connect(work)) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(SCHEMA)
            held = defaultdict(list)

            def add(record, kind, messages, ids):
                conn.execute(
                    "INSERT INTO tasks VALUES (?,?,?,?,?)",
                    (
                        record["id"],
                        kind,
                        split_name(record["group"]),
                        json.dumps(messages, ensure_ascii=False),
                        json.dumps(ids),
                    ),
                )

            def ingest(row):
                split = split_name(row["group"])
                canonical = " ".join(row["question"].casefold().split()).encode()
                try:
                    conn.execute(
                        "INSERT INTO records VALUES (?,?,?,?,?,?,?,?)",
                        (
                            row["id"],
                            row["group"],
                            split,
                            hashlib.sha256(canonical).digest(),
                            row["source"],
                            row["url"],
                            row["license"],
                            row.get("sha256"),
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError(f"Duplicate record ID or question at {row['id']}") from exc
                add(row, "qa", qa_messages(row), [])

            if include_references:
                conn.execute(
                    "INSERT INTO provenance VALUES (?,?)",
                    ("corpus.jsonl", file_digest(DATA / "corpus.jsonl")),
                )
                for row in reference_examples():
                    ingest(validate(row))
                    held[split_name(row["group"])].append(row)
                for row, messages, ids in selector_examples(held):
                    add(row, "selector", messages, ids)
            for path in paths:
                digest = file_digest(path)
                conn.execute("INSERT INTO provenance VALUES (?,?)", (path.name, digest))
                for i, row in enumerate(external(path), start=1):
                    ingest(row)
                    if i % 25_000 == 0:
                        conn.commit()
                if file_digest(path) != digest:
                    raise ValueError("Source changed during preparation.")
            conn.execute("CREATE INDEX task_order ON tasks(split,kind)")
            counts = conn.execute(
                "SELECT split,kind,count(*) FROM tasks GROUP BY split,kind"
            ).fetchall()
            if not counts:
                raise ValueError("No eligible training examples.")
            conn.commit()
        work.replace(output)
    except BaseException:
        work.unlink(missing_ok=True)
        raise
    return {"sha256": file_digest(output), "tasks": counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--qa", action="append", type=Path, default=[], help="UTF-8 JSONL or gzip")
    parser.add_argument("--external-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.qa, not args.external_only), indent=2))
