"""Prepare and audit the full atmospheric exercise collection one year at a time."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from app.ocean_ai import finetune, prepare

from . import DATA
from . import exercises as ex


def check_rows(path: Path, year: int, sources: dict, stride: int) -> str:
    """Pin every prepared question to one year, field, month, node and source.

    Each SQLite database enforces unique IDs and normalized questions. The
    disjoint year prefixes checked here extend both guarantees across files.
    """
    expected = {
        f"ncep-r1-{field}-{year}-{month:02d}-node-{node:03d}": (field, month, node)
        for month in range(1, 13)
        for node in range(0, ex.NODES, stride)
        for field in ex.ORDER
    }
    seen = hashlib.sha256()
    with closing(finetune.connect(path)) as db:
        for identifier, group, sha, url, raw in db.execute(
            """SELECT r.id,r.group_id,r.source_sha256,r.url,t.messages
               FROM records r JOIN tasks t ON r.id=t.record_id ORDER BY r.id"""
        ):
            if identifier not in expected:
                raise ValueError("Unexpected or repeated node, month or field")
            field, month, node = expected.pop(identifier)
            item = sources[field, year]
            question = json.loads(raw)[1]["content"]
            if (
                group != ex.year_group(year)
                or (sha, url) != (item["source_sha256"], item["source_url"])
                or not question.startswith(
                    f"NCEP/NCAR Reanalysis 1, {year}-{month:02d} UTC, grid node {node} "
                )
            ):
                raise ValueError("Exercise date, source or identifier mismatch")
            seen.update((identifier + "\n" + raw + "\n").encode())
    if expected:
        raise ValueError("Missing node, month or field")
    return seen.hexdigest()


def verify(archive: Path, *, stride=1, scratch=None, index_sha256=None, progress=False):
    """Return a receipt only after every export and database has passed validation."""
    if not 1 <= stride <= ex.NODES:
        raise ValueError("Invalid node stride")
    sources, hashes, years = ex._manifest(archive, index_sha256)
    total = Counter()
    kinds = Counter()
    receipts = {}
    n = len(ex.ORDER) * 12 * len(range(0, ex.NODES, stride))
    for year in years:
        with TemporaryDirectory(dir=scratch) as folder:
            source = Path(folder) / f"ncep-{year}.jsonl.gz"
            database = Path(folder) / "exercises.sqlite"
            qa = ex.export(
                archive,
                source,
                first=year,
                last=year,
                stride=stride,
                index_sha256=hashes["index.json"],
            )
            if qa["inputs"] != hashes or qa["splits"] != {ex.period(year): n}:
                raise ValueError("Year export disagrees with original release or time split")
            built = prepare.build(database, [source], include_references=False)
            report = finetune.validated_dataset(database, expected=built["sha256"])
            if (
                report["groups"] != 1
                or report["partitions"] != {ex.period(year): {"qa": n}}
                or report["inputs"] != [{"name": source.name, "sha256": qa["sha256"]}]
                or report["tasks"] != n
                or report["records"] != n
            ):
                raise ValueError("Incorrect partition or input for annual exercise database")
            receipt = check_rows(database, year, sources, stride)
            total.update(qa["splits"])
            kinds.update(qa["tasks"])
            receipts[year] = {
                "split": ex.period(year),
                "rows": n,
                "jsonl_gz_sha256": qa["sha256"],
                "ordered_chat_sha256": receipt,
            }
            if progress:
                print(year, total.total(), file=sys.stderr, flush=True)
    if any(prepare.file_digest(archive / name) != sha for name, sha in hashes.items()):
        raise ValueError("Archive changed during verification")
    return {
        "inputs": hashes,
        "stride": stride,
        "records": total.total(),
        "years": receipts,
        "omitted_years": sorted(set(range(ex.FIRST, ex.LAST + 1)) - set(years)),
        "splits": total,
        "tasks": kinds,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DATA)
    parser.add_argument(
        "--scratch", type=Path, help="Existing parent of temporary annual databases"
    )
    parser.add_argument("--index-sha256", help="Optional trusted SHA-256 of the release index")
    parser.add_argument("--stride", type=int, default=1)
    args = parser.parse_args()
    print(json.dumps(verify(progress=True, **vars(args)), indent=2, sort_keys=True))
