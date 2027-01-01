"""Verify a prepared Ocean AI training corpus without writing to the database."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .prepare import file_digest
from .split import split_name


def audit(database: Path) -> dict:
    digest = file_digest(database)
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity check failed")
        checks = [
            ("PRAGMA foreign_key_check", "Dangling task reference"),
            (
                "SELECT group_id FROM records GROUP BY group_id HAVING COUNT(DISTINCT split)>1",
                "Cross-split group",
            ),
            (
                "SELECT 1 FROM records r JOIN tasks t ON t.record_id=r.id WHERE t.split<>r.split",
                "Mismatched task partition",
            ),
            ("SELECT 1 FROM tasks WHERE kind NOT IN ('qa', 'selector')", "Unknown task type"),
            (
                # QA cardinality depends only on the record ID. Equivalent JSON
                # such as [] and [ ] must not permit two copies of one answer.
                """SELECT r.id FROM records r
                   LEFT JOIN tasks t ON t.record_id=r.id AND t.kind='qa'
                   GROUP BY r.id HAVING COUNT(t.record_id) <> 1""",
                "Missing or duplicate QA task",
            ),
            (
                "SELECT question_digest FROM records GROUP BY question_digest HAVING COUNT(*)>1",
                "Duplicate question",
            ),
        ]
        for query, reason in checks:
            if conn.execute(query).fetchone():
                raise ValueError(reason)
        groups = 0
        for group, split in conn.execute("SELECT DISTINCT group_id,split FROM records"):
            if split_name(group) != split:
                raise ValueError("Split assignment does not match the group hash")
            groups += 1
        if not groups:
            raise ValueError("Empty database")
        seen = set()
        for identifier, split, kind, candidates, messages in conn.execute(
            "SELECT record_id,split,kind,candidate_ids,messages FROM tasks"
        ):
            ids = json.loads(candidates)
            if not isinstance(ids, list) or (kind == "selector") != bool(ids):
                raise ValueError("Invalid candidate set")
            if kind == "selector":
                if len(ids) != 3 or len(set(ids)) != 3:
                    raise ValueError("Expected three different candidates")
                key = (identifier, identifier in ids)
                expected = str(ids.index(identifier) + 1 if key[1] else 0)
                if key in seen or json.loads(messages)[-1]["content"] != expected:
                    raise ValueError("Wrong or repeated selector label")
                seen.add(key)
            for candidate in ids:
                if conn.execute(
                    "SELECT split FROM records WHERE id=?", (candidate,)
                ).fetchone() != (split,):
                    raise ValueError("Missing or cross-split candidate")
        counts = {}
        for split, kind, n in conn.execute(
            "SELECT split,kind,COUNT(*) FROM tasks GROUP BY split,kind ORDER BY 1,2"
        ):
            counts.setdefault(split, {})[kind] = n
        inputs = [
            {"name": name, "sha256": sha}
            for name, sha in conn.execute("SELECT input_name,sha256 FROM provenance ORDER BY 1,2")
        ]
        rows = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        if file_digest(database) != digest:
            raise ValueError("Database changed during audit")
    return dict(
        database_sha256=digest,
        records=rows,
        tasks=total,
        groups=groups,
        partitions=counts,
        inputs=inputs,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(audit(arguments.database), indent=2))
