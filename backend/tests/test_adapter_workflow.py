"""Offline contract checks only. No model weights, GPU libraries or generation required."""

import json
import sqlite3
from collections import Counter
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.ocean_ai import evaluate_adapter as evaluator
from app.ocean_ai import finetune, prepare, serve
from app.ocean_ai.local import selector_messages
from app.ocean_ai.split import SPLITS, split_name


def test_reference_partitions_and_title_shortcut(tmp_path):
    path = tmp_path / "references.sqlite"
    prepare.build(path, [])
    audit = finetune.validated_dataset(path)
    assert audit["partitions"]["validation"] == {"selector": 58, "qa": 29}
    assert audit["partitions"]["test"] == {"selector": 72, "qa": 36}
    for split in ("validation", "test"):
        for messages in finetune.rows(path, split, "selector", window=1):
            prompt, _, lookup = evaluator.selection_prompt(messages, False)
            assert prompt == messages[:-1]
            assert lookup == messages[-1]["content"]
            hidden, _, no_match = evaluator.selection_prompt(messages, True)
            assert hidden != prompt
            assert no_match == "0"


@pytest.fixture
def data(tmp_path, monkeypatch):
    # Four artificial records per partition suffice for both selector conditions.
    examples = []
    for split in SPLITS:
        group = next(f"g{i}" for i in range(1000) if split_name(f"g{i}") == split)
        for _ in range(4):
            number = len(examples)
            examples.append(
                dict(
                    id=f"r{number}",
                    group=group,
                    question=f"Q{number}?",
                    answer=f"A{number}",
                    source="test",
                    url="https://example.invalid/",
                    license="CC0-1.0",
                )
            )
    monkeypatch.setattr(prepare, "reference_examples", lambda: iter(examples))
    path = tmp_path / "fixture.sqlite"
    prepare.build(path, [])
    return path


def test_same_examples_different_epoch_and_bounded_order(data):
    report = finetune.validated_dataset(data, prepare.file_digest(data))
    assert report["records"] == 12
    assert all(parts == {"qa": 4, "selector": 8} for parts in report["partitions"].values())
    sequential = list(finetune.rows(data, "train", window=1))
    shuffled = list(finetune.rows(data, "train", window=3, seed=71))
    assert shuffled == list(finetune.rows(data, "train", window=3, seed=71))
    assert shuffled != list(finetune.rows(data, "train", window=3, seed=72))
    assert sorted(map(str, shuffled)) == sorted(map(str, sequential))
    with pytest.raises(ValueError):
        list(finetune.rows(data, "train", window=0))


@pytest.mark.parametrize("kind", ["qa", "selector"])
def test_relabeling_prompt_or_evidence_with_unchanged_ids_rejected(data, kind):
    with closing(sqlite3.connect(data)) as db:
        rowid, raw = db.execute(
            "SELECT rowid,messages FROM tasks WHERE kind=? LIMIT 1", (kind,)
        ).fetchone()
        messages = json.loads(raw)
        if kind == "qa":
            messages[1]["content"] = "Q9?"
        else:
            request = json.loads(messages[1]["content"])
            request["passages"][0]["passage"] = "Substituted text"
            messages[1]["content"] = json.dumps(request)
        db.execute("UPDATE tasks SET messages=? WHERE rowid=?", (json.dumps(messages), rowid))
        db.commit()
    with pytest.raises(ValueError, match="question|evidence"):
        finetune.validated_dataset(data)


def test_digest_and_journal_rejected(data):
    with pytest.raises(ValueError, match="digest"):
        finetune.validated_dataset(data, "0" * 64)
    data.with_suffix(".sqlite-wal").write_bytes(b"pending transaction")
    with pytest.raises(ValueError, match="snapshot"):
        finetune.validated_dataset(data)


@pytest.mark.parametrize("extra", [None, "[]", "[ ]"])
def test_exactly_one_qa_task_per_record_regardless_of_candidate_spacing(data, extra):
    with closing(sqlite3.connect(data)) as db:
        if extra is None:
            db.execute("DELETE FROM tasks WHERE kind='qa' AND record_id='r0'")
        else:
            db.execute(
                """INSERT INTO tasks (record_id,kind,split,messages,candidate_ids)
                   SELECT record_id,kind,split,messages,? FROM tasks
                   WHERE kind='qa' AND record_id='r0'""",
                (extra,),
            )
        db.commit()
    with pytest.raises(ValueError, match="Missing or duplicate QA"):
        finetune.validated_dataset(data)


class Template:
    """Mimic the relevant Qwen chat boundaries without any real tokenizer."""

    eos_token_id = 9
    all_special_tokens = ["<eos>"]
    full = [1, 9, 2, 3, 9, 10]

    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
        assert tokenize
        if add_generation_prompt:
            assert [m["role"] for m in messages] == ["system", "user"]
            return [1, 9, 2]
        assert messages[-1]["role"] == "assistant"
        return self.full

    def decode(self, tokens, *, skip_special_tokens, **kwargs):
        assert not skip_special_tokens
        return "".join({3: "1", 4: "0", 9: "<eos>", 10: "\n"}[token] for token in tokens)


def test_chat_boundary_labels_and_shape_preflight(data):
    messages = next(finetune.rows(data, "train", "qa"))
    result = finetune.encode(messages, Template(), 5)
    assert result == {"input_ids": [1, 9, 2, 3, 9], "labels": [-100, -100, -100, 3, 9]}
    counts = finetune.token_counts(data, "all", Template(), 5)
    assert counts["train"] == dict(
        rows=12, max_tokens=5, supervised_tokens=24, selector_context_failures=8
    )
    with pytest.raises(ValueError, match="train row 1.*context"):
        finetune.token_counts(data, "all", Template(), 4)


@pytest.mark.parametrize("hide_titles", [False, True])
def test_direct_training_reserves_the_selector_serving_budget(data, hide_titles):
    messages = next(finetune.rows(data, "train", "selector"))
    # The actual label and EOS fit five total tokens. Serving still needs
    # room for the three-token prompt plus five generated tokens.
    for context in (5, 7):
        with pytest.raises(ValueError, match="context.*reserve"):
            finetune.encode(messages, Template(), context, hide_titles=hide_titles)
    item = finetune.encode(messages, Template(), 8, hide_titles=hide_titles)
    assert item["labels"] == [-100, -100, -100, 3, 9]
    assert (
        finetune.token_counts(data, "selector", Template(), 8)["train"]["selector_context_failures"]
        == 0
    )


def test_selector_length_includes_eos_but_excludes_trailing_separator(data):
    tokenizer = Template()
    messages = next(finetune.rows(data, "train", "selector"))
    tokenizer.full = [1, 9, 2, 10, 10, 10, 3, 9, 10]
    assert len(finetune.encode(messages, tokenizer, 8)["input_ids"]) == 8
    tokenizer.full.insert(3, 10)  # six completion tokens including EOS
    with pytest.raises(ValueError, match="completion exceeds"):
        finetune.encode(messages, tokenizer, 100)
    with pytest.raises(ValueError, match="train row 1.*completion exceeds"):
        finetune.token_counts(data, "selector", tokenizer, 100)
    qa = next(finetune.rows(data, "train", "qa"))
    assert len(finetune.encode(qa, tokenizer, 9)["input_ids"]) == 9


@pytest.mark.parametrize(
    ("tokens", "error"),
    [
        ([2, 9, 2, 3, 9], "stable prefix"),
        ([1, 9, 2, 3], "end-of-turn"),
        ([1, 9, 2, 9], "end-of-turn"),
        ([1, 9, 2, 3, 9, 4], "Additional content"),
    ],
)
def test_reject_bad_template_outputs(data, tokens, error):
    tokenizer = Template()
    tokenizer.full = tokens
    with pytest.raises(ValueError, match=error):
        finetune.encode(next(finetune.rows(data, "train")), tokenizer, 100)


def test_invalid_control_markers_and_choice_numbers(data):
    messages = next(finetune.rows(data, "train"))
    messages[-1]["content"] = "extra <eos> token"
    with pytest.raises(ValueError, match="control"):
        finetune.encode(messages, Template(), 50)
    request = selector_messages(
        "Question?", [{"number": True, "title": "Title", "passage": "Text"}]
    )
    with pytest.raises(ValueError, match="Malformed"):
        serve.assert_request({"messages": request, "model": "mock"}, "mock")


def test_checkpoint_requires_full_trusted_state_before_resume(tmp_path):
    record = tmp_path / "run.json"
    provenance = {"precision": "fp16", "world_size": 2}
    finetune.write_json(record, provenance)
    folder = tmp_path / "checkpoint-9"
    folder.mkdir()
    finetune.write_json(folder / "trainer_state.json", {"global_step": 9})
    for name in (
        "adapter_config.json",
        "adapter_model.safetensors",
        "optimizer.pt",
        "scheduler.pt",
        "rng_state_0.pth",
        "scaler.pt",
    ):
        (folder / name).write_bytes(b"synthetic")
    with pytest.raises(ValueError, match="Incomplete"):
        finetune.checkpoint_manifest(folder, prepare.file_digest(record), 2, "fp16")
    (folder / "rng_state_1.pth").write_bytes(b"second rank")
    with pytest.raises(ValueError, match="integrity"):
        finetune.verify_checkpoint(folder, record, provenance)
    manifest = finetune.checkpoint_manifest(folder, prepare.file_digest(record), 2, "fp16")
    finetune.write_json(folder / "integrity.json", manifest)
    finetune.verify_checkpoint(folder, record, provenance)
    with pytest.raises(ValueError, match="configuration"):
        finetune.verify_checkpoint(folder, record, {**provenance, "world_size": 1})
    (folder / "optimizer.pt").write_bytes(b"corruption")
    with pytest.raises(ValueError, match="integrity"):
        finetune.verify_checkpoint(folder, record, provenance)
    finetune.write_json(folder / "trainer_state.json", {"global_step": 10})
    with pytest.raises(ValueError, match="step"):
        finetune.verify_checkpoint(folder, record, provenance)


def test_shard_index_and_nested_template_pins(tmp_path):
    (tmp_path / "model.safetensors").write_bytes(b"fixture")
    templates = tmp_path / "chat_templates"
    templates.mkdir()
    (templates / "chat.jinja").write_text("template")
    assert "chat_templates/chat.jinja" in finetune.weight_manifest(tmp_path)
    finetune.write_json(
        tmp_path / "model.safetensors.index.json",
        {"weight_map": {"embedding": "missing.safetensors"}},
    )
    with pytest.raises(ValueError, match="missing weight shard"):
        finetune.weight_manifest(tmp_path)


def test_prediction_has_to_finish_before_being_accepted():
    def answer(tokens):
        return serve.selector_answer(serve.decode_prediction(tokens, Template(), [9]), 1)

    assert answer([4, 9]) == "0"
    assert answer([3, 9]) == "1"
    assert answer([3]) is None
    assert answer([3, 9, 9]) is None
    assert answer([3, 4, 9]) is None
    assert answer([9]) is None


def test_sampling_is_paired_repeatable_and_never_trains(data):
    def sampled():
        return list(evaluator.sample(data, "test", "selector", 8, 3, 55))

    items = sampled()
    assert items == sampled()
    assert len({rowid for rowid, _ in items}) == 3
    with pytest.raises(ValueError, match="held-out"):
        list(evaluator.sample(data, "train", "selector", 8, 3, 55))
    with pytest.raises(ValueError, match="increased"):
        list(evaluator.sample(data, "test", "selector", 7, 3, 55))
    with pytest.raises(ValueError, match="decreased"):
        list(evaluator.sample(data, "test", "selector", 9, 3, 55))


def test_incomplete_and_invalid_answers_never_count_as_abstentions():
    counters = Counter()
    for text, status in [("0", "limit"), ("", "context"), ("0.", "eos"), ("4", "eos")]:
        assert not evaluator.observe(counters, serve.Prediction(text, status), "0", 3)
    results = evaluator.metrics(counters, "selector")
    assert results["exact_match"] == dict(count=0, total=4, rate=0)
    assert results["abstention_precision"]["rate"] is None
    assert results["supported_exact"]["rate"] is None
    assert results["invalid_selection"] == 2
    assert results["token_limit"] == results["insufficient_context"] == 1
    qa = Counter()
    assert evaluator.observe(qa, serve.Prediction("0", "eos"), "0", 0)
    assert not evaluator.observe(qa, serve.Prediction("Ocean", "eos"), "ocean", 0)
    assert "abstention_rate" not in evaluator.metrics(qa, "qa")


@pytest.fixture
def run_files(data, tmp_path):
    base, run = tmp_path / "base", tmp_path / "run"
    base.mkdir()
    (base / "model.safetensors").write_bytes(b"fixture")
    adapter = run / "adapter"
    adapter.mkdir(parents=True)
    (adapter / "adapter_model.safetensors").write_bytes(b"test")
    (adapter / "adapter_config.json").write_text("{}")
    config = {
        "format": 2,
        "weights": finetune.weight_manifest(base),
        "training_sha256": prepare.file_digest(data),
        "settings": {"task": "all", "context": 64},
    }
    finetune.write_json(run / "run.json", config)
    finetune.write_json(
        run / "metrics.json",
        {
            "adapter_sha256": prepare.file_digest(adapter / "adapter_model.safetensors"),
            "adapter_config_sha256": prepare.file_digest(adapter / "adapter_config.json"),
            "run_sha256": prepare.file_digest(run / "run.json"),
        },
    )
    return base, run


class FakeLocal:
    tokenizer = Template()
    dtype = "fake"
    device = "fixture"

    def __init__(self, base, run, context):
        self.context = context
        self.before = None

    def generate(self, prefix, budget, *, base=False):
        assert prefix == [1, 9, 2]
        if base:
            self.before = (list(prefix), budget)
            return serve.Prediction("0", "eos")
        assert self.before == (prefix, budget)
        return serve.Prediction("", "limit")


def test_paired_evaluation_and_denominators(run_files, data, monkeypatch):
    base, run = run_files
    monkeypatch.setattr(evaluator, "LocalModel", FakeLocal)
    monkeypatch.setattr(evaluator, "software_versions", lambda: {})
    validation = evaluator.evaluate(base, run, data)
    assert set(validation["available"]) == {"validation", "test"}
    assert set(validation["results"]) == {"validation"}
    selector = validation["results"]["validation"]["selector"]
    assert selector["base"]["abstention_recall"] == dict(count=4, total=4, rate=1.0)
    assert selector["base"]["false_abstention"] == dict(count=4, total=4, rate=1.0)
    assert selector["base"]["abstention_precision"] == dict(count=4, total=8, rate=0.5)
    assert selector["adapter"]["token_limit"] == 8
    assert selector["paired"] == dict(both_correct=0, base_only=4, adapter_only=0, both_wrong=4)
    assert selector["exact_match_delta"] == -0.5
    assert selector["exact_title_baseline"] == dict(count=8, total=8, rate=1)
    hidden = evaluator.evaluate(base, run, data, task="selector", hide_titles=True)
    held = hidden["results"]["validation"]["selector"]
    assert held["exact_title_baseline"] == dict(count=4, total=8, rate=0.5)
    assert held["sample_sha256"] == selector["sample_sha256"]
    limited = evaluator.evaluate(base, run, data, split="both", task="qa", limit=2)
    for split in ("validation", "test"):
        result = limited["results"][split]["qa"]
        assert result["available"] == 4 and result["evaluated"] == 2
        assert result["adapter"]["exact_match"]["total"] == 2
        assert result["adapter"]["token_limit"] == 2
    assert "Q1?" not in json.dumps(limited)


def test_evaluation_fails_before_loading_model_on_mismatch(run_files, data):
    base, run = run_files
    with pytest.raises(ValueError, match="Invalid evaluation"):
        evaluator.evaluate(base, run, data, split="train")
    with closing(sqlite3.connect(data)) as db:
        db.execute("DELETE FROM tasks")
        db.commit()
    with pytest.raises(ValueError, match="digest"):
        evaluator.evaluate(base, run, data)
    (run / "run.json").write_text("{}")
    with pytest.raises(ValueError, match="metadata"):
        serve.verify(base, run)


def test_report_destinations_checked_before_evaluation(run_files, data, tmp_path, monkeypatch):
    base, run = run_files
    checkpoint = run / "checkpoint-9"
    checkpoint.mkdir()
    (checkpoint / "integrity.json").write_text("{}")
    alias = tmp_path / "alias"
    alias.symlink_to(base, target_is_directory=True)
    other = tmp_path / "other" / "checkpoint-5"
    other.mkdir(parents=True)
    (other / "integrity.json").write_text("{}")
    argv = ["--base", str(base), "--run", str(run), "--data", str(data), "--output"]
    monkeypatch.setattr(evaluator, "evaluate", lambda *a, **kw: pytest.fail("loaded model"))
    for destination in (
        base / "report.json",
        alias / "sub" / "report.json",
        checkpoint / "sub" / "report.json",
        other / "report.json",
        run / "metrics.json",
    ):
        with pytest.raises(SystemExit) as error:
            evaluator.main([*argv, str(destination)])
        assert error.value.code == 2
    assert not (base / "sub").exists() and not (checkpoint / "sub").exists()
    monkeypatch.setattr(evaluator, "evaluate", lambda *a, **kw: {"results": {"ok": True}})
    report = run / "validation.json"
    evaluator.main([*argv, str(report)])
    assert json.loads(report.read_text()) == {"results": {"ok": True}}
    serve.verify(base, run)


def test_training_evaluation_and_serving_use_the_same_neutral_titles(run_files, data, monkeypatch):
    base, run = run_files
    config = json.loads((run / "run.json").read_text())
    config["settings"]["hide_titles"] = True
    finetune.write_json(run / "run.json", config)
    summary = json.loads((run / "metrics.json").read_text())
    summary["run_sha256"] = prepare.file_digest(run / "run.json")
    finetune.write_json(run / "metrics.json", summary)

    class Neutral(Template):
        def apply_chat_template(self, messages, **kwargs):
            for i, choice in enumerate(json.loads(messages[1]["content"])["passages"], 1):
                assert choice["title"] == f"Passage {i}"
            return super().apply_chat_template(messages, **kwargs)

    class Selector(FakeLocal):
        tokenizer = Neutral()

        def generate(self, prefix, budget, *, base=False):
            return serve.Prediction("0", "eos")

    messages = next(finetune.rows(data, "train", "selector"))
    finetune.encode(messages, Neutral(), 64, hide_titles=True)
    qa = next(finetune.rows(data, "train", "qa"))
    assert finetune.model_prompt(qa[:-1], True) == qa[:-1]
    monkeypatch.setattr(evaluator, "LocalModel", Selector)
    monkeypatch.setattr(evaluator, "software_versions", lambda: {})
    assert evaluator.evaluate(base, run, data, task="selector")["settings"]["hide_titles"]
    monkeypatch.setattr(serve, "LocalModel", Selector)
    with TestClient(serve.service(base, run, "mock")) as client:
        response = client.post(
            "/v1/chat/completions", json={"model": "mock", "messages": messages[:-1]}
        )
        assert response.status_code == 200


def test_local_service_rejects_partial_output(run_files, monkeypatch):
    class Selector(FakeLocal):
        replies = iter([serve.Prediction("0", "limit"), serve.Prediction("1", "eos")])

        def generate(self, prefix, budget, *, base=False):
            assert budget == 5 and not base
            return next(self.replies)

    base, run = run_files
    monkeypatch.setattr(serve, "LocalModel", Selector)
    payload = dict(
        model="mock",
        messages=selector_messages("Ocean?", [dict(number=1, title="Title", passage="Text")]),
    )
    with TestClient(serve.service(base, run, "mock")) as client:
        assert client.post("/v1/chat/completions", json=payload).status_code == 503
        response = client.post("/v1/chat/completions", json=payload)
        assert response.json()["choices"][0]["message"]["content"] == "1"
