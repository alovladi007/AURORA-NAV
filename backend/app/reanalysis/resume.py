"""Resumable, revision-checked transfers for a single NOAA surface field."""

import hashlib
import json
import re
import shutil
import time
from pathlib import Path
from urllib.request import Request, urlopen

from . import BASE, FIELDS, FIRST, LAST

MAX_FILE = 38 * 1024**2


def fetch(
    folder: Path, field: str, year: int, *, chunk_bytes: int = 4 * 1024**2, attempts: int = 3
) -> tuple[Path, str, int]:
    """Use one writer per (field, year). Re-check the prefix before each restart."""
    if field not in FIELDS or not FIRST <= year <= LAST:
        raise ValueError("Unknown archive selection")
    if not 1 <= chunk_bytes <= MAX_FILE or not 1 <= attempts <= 5:
        raise ValueError("Invalid transfer budget")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{field}-{year}.download"
    marker = path.with_suffix(".receipt")
    url = f"{BASE}{FIELDS[field][0]}.{year}.nc"
    sha = hashlib.sha256()
    total = tag = None
    offset = 0
    if marker.exists():
        state = json.loads(marker.read_text())
        tag, total, offset = state["etag"], state["length"], state["written"]
        if (
            state["url"] != url
            or not re.fullmatch(r'"[^"\\\r\n]+"', tag)
            or not 0 < offset <= total <= MAX_FILE
            or not offset <= path.stat().st_size <= MAX_FILE
        ):
            raise ValueError("Bad resume receipt or incomplete local file")
        with path.open("rb") as stream:
            left = offset
            while left:
                block = stream.read(min(1024**2, left))
                if not block:
                    raise ValueError("Short local file")
                sha.update(block)
                left -= len(block)
        if sha.hexdigest() != state["sha256"]:
            raise ValueError("Local prefix digest mismatch")
    if offset != total and shutil.disk_usage(folder).free < MAX_FILE - offset + 32 * 1024**2:
        raise OSError("Insufficient transfer scratch space")
    # A crash between append and receipt replacement leaves an uncommitted
    # suffix. Only the prefix authenticated by the receipt can be reused.
    with path.open("a+b") as stream:
        stream.truncate(offset)
        while offset != total:
            stop = min(offset + chunk_bytes, total or MAX_FILE) - 1
            headers = {
                "User-Agent": "AURORA-NAV/GeoAntilles annual research import",
                "Range": f"bytes={offset}-{stop}",
                "Accept-Encoding": "identity",
            }
            if tag:
                headers["If-Range"] = tag
            for attempt in range(attempts):
                try:
                    with urlopen(Request(url, headers=headers), timeout=120) as response:
                        info = re.fullmatch(
                            r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
                        )
                        revision = response.headers.get("ETag", "")
                        if (
                            response.status != 206
                            or not info
                            or not re.fullmatch(r'"[^"\\\r\n]+"', revision)
                            or response.headers.get("Content-Encoding", "identity") != "identity"
                        ):
                            raise ValueError("Expected a partial response with a strong ETag")
                        start, last, size = map(int, info.groups())
                        if (
                            not 0 <= start <= last < size <= MAX_FILE
                            or start != offset
                            or last != min(stop, size - 1)
                        ):
                            raise ValueError("Unexpected range")
                        if tag and (tag != revision or total != size):
                            raise ValueError("Source changed during transfer")
                        chunk = response.read(last - start + 2)
                        if len(chunk) != last - start + 1:
                            raise OSError("Incomplete chunk")
                    break
                except OSError:
                    if attempt + 1 == attempts:
                        raise
                    time.sleep(3 * (attempt + 1))
            stream.write(chunk)
            stream.flush()
            sha.update(chunk)
            offset += len(chunk)
            del chunk
            total, tag = size, revision
            tmp = marker.with_suffix(".writing")
            tmp.write_text(
                json.dumps(
                    {
                        "url": url,
                        "etag": tag,
                        "length": total,
                        "written": offset,
                        "sha256": sha.hexdigest(),
                    }
                )
            )
            tmp.replace(marker)
    return path, sha.hexdigest(), offset
