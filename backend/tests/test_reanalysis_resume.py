"""Local protocol checks. No NOAA access is required to exercise an interruption."""

import hashlib
import io

import pytest

from app.reanalysis import resume


class Response(io.BytesIO):
    def __init__(self, packet, start, last, size=10, tag='"first"', status=206):
        super().__init__(packet)
        self.status = status
        self.headers = {"Content-Range": f"bytes {start}-{last}/{size}", "ETag": tag}


def partial(path, monkeypatch):
    def interrupt(request, timeout):
        if request.get_header("Range") == "bytes=0-3":
            return Response(b"abcd", 0, 3)
        raise TimeoutError("connection lost")

    monkeypatch.setattr(resume, "urlopen", interrupt)
    with pytest.raises(TimeoutError):
        resume.fetch(path, "slp", 2007, chunk_bytes=4, attempts=1)
    sample = path / "slp-2007.download"
    assert sample.read_bytes() == b"abcd"
    return sample


def test_recovered_prefix_and_last_short_chunk(tmp_path, monkeypatch):
    sample = partial(tmp_path, monkeypatch)
    # Simulate a crash after the last append and before receipt replacement.
    sample.write_bytes(b"abcd00")
    calls = []

    def complete(request, timeout):
        calls.append((request.get_header("Range"), request.get_header("If-range")))
        if len(calls) == 1:
            return Response(b"efgh", 4, 7)
        return Response(b"ij", 8, 9)

    monkeypatch.setattr(resume, "urlopen", complete)
    path, digest, size = resume.fetch(tmp_path, "slp", 2007, chunk_bytes=4)
    assert calls == [("bytes=4-7", '"first"'), ("bytes=8-9", '"first"')]
    assert path.read_bytes() == b"abcdefghij"
    assert size == 10 and digest == hashlib.sha256(path.read_bytes()).hexdigest()
    # A completed download can be reduced offline after a separate interruption.
    assert resume.fetch(tmp_path, "slp", 2007) == (path, digest, size)
    assert len(calls) == 2


@pytest.mark.parametrize("damage", [b"abc", b"abce"])
def test_damaged_local_receipt_prefix(tmp_path, monkeypatch, damage):
    sample = partial(tmp_path, monkeypatch)
    sample.write_bytes(damage)
    with pytest.raises(ValueError):
        resume.fetch(tmp_path, "slp", 2007)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": 200},
        {"tag": 'W/"weak"'},
        {"tag": '"other"'},
        {"size": 11},
        {"start": 5},
        {"last": 10},
        {"size": resume.MAX_FILE + 1},
    ],
)
def test_remote_disagreement_does_not_append(tmp_path, monkeypatch, kwargs):
    sample = partial(tmp_path, monkeypatch)
    receipt = sample.with_suffix(".receipt")
    before = receipt.read_bytes()

    def invalid(request, timeout):
        return Response(b"efgh", **({"start": 4, "last": 7} | kwargs))

    monkeypatch.setattr(resume, "urlopen", invalid)
    with pytest.raises(ValueError):
        resume.fetch(tmp_path, "slp", 2007, chunk_bytes=4)
    assert sample.read_bytes() == b"abcd" and receipt.read_bytes() == before


def test_short_response_stays_uncommitted(tmp_path, monkeypatch):
    sample = partial(tmp_path, monkeypatch)
    monkeypatch.setattr(resume, "urlopen", lambda *a, **k: Response(b"efg", 4, 7))
    with pytest.raises(OSError):
        resume.fetch(tmp_path, "slp", 2007, chunk_bytes=4, attempts=1)
    assert sample.read_bytes() == b"abcd"
