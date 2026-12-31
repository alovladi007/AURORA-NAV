"""Data and interface tests independent of optional large-model hardware."""

import gzip
import json
from contextlib import closing

import pytest

from app.ocean_ai.finetune import connect, counts, encode, pad, rows
from app.ocean_ai.local import selector_messages
from app.ocean_ai.prepare import build, reference_examples
from app.ocean_ai.serve import assert_request


def test_exercises_do_not_leak_splits(tmp_path):
    target = tmp_path / "questions.sqlite"
    build(target, [])
    sizes = counts(target, "all")
    assert sizes == {"train": 1212, "validation": 87, "test": 108}
    with closing(connect(target)) as conn:
        split = dict(conn.execute("SELECT id,split FROM records"))
        leakage = conn.execute(
            "SELECT group_id FROM records GROUP BY group_id HAVING count(DISTINCT split)>1"
        ).fetchall()
        assert not leakage
        for item, kind, field, messages, candidates in conn.execute("SELECT * FROM tasks"):
            assert split[item] == field
            if kind != "selector":
                continue
            ids = json.loads(candidates)
            assert all(split[other] == field for other in ids)
            messages = json.loads(messages)
            assert_request({"model": "geo", "messages": messages[:-1]}, "geo")
            label = int(messages[-1]["content"])
            assert (ids[label - 1] == item) if label else (item not in ids)
    stream_a = list(rows(target, "train", seed=2, window=64))
    stream_b = list(rows(target, "train", seed=2, window=64))
    assert len(stream_a) == sizes["train"]
    assert stream_a == stream_b


@pytest.mark.parametrize(
    ("field", "value"),
    [("url", "file:///tmp"), ("license", "unknown"), ("answer", "<|user|>"), ("sha256", "bad")],
)
def test_invalid_qa_cannot_publish_partial_file(field, value, tmp_path):
    row = next(reference_examples())
    row[field] = value
    source = tmp_path / "rejected.jsonl"
    source.write_text(json.dumps(row) + "\n")
    target = tmp_path / "bad.db"
    with pytest.raises(ValueError):
        build(target, [source], include_references=False)
    assert not target.exists() and not list(tmp_path.glob("*.partial"))


def test_duplicate_question_in_gzip_rejected(tmp_path):
    row = next(reference_examples())
    source = tmp_path / "records.jsonl.gz"
    with gzip.open(source, "wt") as f:
        f.write(json.dumps(row) + "\n")
        f.write(json.dumps({**row, "id": "other", "question": row["question"].upper()}) + "\n")
    with pytest.raises(ValueError, match="Duplicate"):
        build(tmp_path / "out.db", [source], include_references=False)


def test_template_prefix_and_padding_excluded_from_loss():
    class Template:
        def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
            return [1, 2] if add_generation_prompt else [1, 2, 3, 4]

    messages = selector_messages("What is upwelling?", [])
    messages.append({"role": "assistant", "content": "0"})
    a = encode(messages, Template(), 7)
    assert a["input_ids"] == [1, 2, 3, 4]
    assert a["labels"] == [-100, -100, 3, 4]
    with pytest.raises(ValueError, match="context"):
        encode(messages, Template(), 3)
    b = {"input_ids": [1, 2, 3], "labels": [-100, -100, 3]}
    batch = pad([a, b], 0)
    assert batch["labels"][1] == [-100, -100, 3, -100]
    assert batch["attention_mask"][1] == [1, 1, 1, 0]


def test_serving_requires_unchanged_adapter_and_base(tmp_path):
    from app.ocean_ai.finetune import weight_manifest
    from app.ocean_ai.prepare import file_digest
    from app.ocean_ai.serve import verify

    base = tmp_path / "base"
    base.mkdir()
    (base / "model.safetensors").write_bytes(b"test")
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    weights = adapter / "adapter_model.safetensors"
    config = adapter / "adapter_config.json"
    weights.write_bytes(b"test")
    config.write_text("{}")
    run = {"settings": {"task": "selector", "context": 512}, "weights": weight_manifest(base)}
    (tmp_path / "run.json").write_text(json.dumps(run))
    metrics = {"adapter_sha256": file_digest(weights), "adapter_config_sha256": file_digest(config)}
    (tmp_path / "metrics.json").write_text(json.dumps(metrics))
    assert verify(base, tmp_path) == 512
    config.write_text('{"r": 3}')
    with pytest.raises(ValueError, match="configuration"):
        verify(base, tmp_path)
    (base / "model.safetensors").write_bytes(b"modified")
    with pytest.raises(ValueError, match="Base model"):
        verify(base, tmp_path)


def test_audit_checks_candidate_eligibility_and_task_partitions(tmp_path):
    import sqlite3

    from app.ocean_ai.audit import audit

    target = tmp_path / "prepared.sqlite"
    build(target, [])
    result = audit(target)
    assert result["tasks"] == 1407
    assert result["records"] == 469
    assert result["partitions"]["test"] == {"qa": 36, "selector": 72}
    with closing(sqlite3.connect(target)) as conn:
        conn.execute("UPDATE tasks SET split='train' WHERE split='test'")
        conn.commit()
    with pytest.raises(ValueError, match="Mismatched task"):
        audit(target)
    with closing(sqlite3.connect(target)) as conn:
        conn.execute("UPDATE tasks SET split=(SELECT split FROM records WHERE id=record_id)")
        conn.execute(
            "UPDATE tasks SET candidate_ids='[]' WHERE rowid=(SELECT min(rowid) FROM tasks WHERE kind='selector')"
        )
        conn.commit()
    with pytest.raises(ValueError, match="Invalid candidate"):
        audit(target)
