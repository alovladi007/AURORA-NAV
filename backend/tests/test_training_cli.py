"""Offline training launcher checks with one real NDBC site and no neural training."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "train-ml-models.py"
DATA = ROOT / "backend" / "app" / "buoys" / "data"
pytestmark = pytest.mark.skipif(not (ROOT / "scripts").is_dir(), reason="requires repository tree")


@pytest.fixture
def cli():
    spec = importlib.util.spec_from_file_location("training_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def invoke(workdir, *args, stdlib_only=False):
    # The script must work from an arbitrary directory without API settings.
    env = os.environ.copy()
    for key in ("SECRET_KEY", "DATABASE_URL", "PYTHONPATH"):
        env.pop(key, None)
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    python = [sys.executable, "-B"]
    if stdlib_only:
        python.append("-S")
    return subprocess.run(
        [*python, str(SCRIPT), *args],
        cwd=workdir,
        env=env,
        capture_output=True,
        text=True,
        timeout=45,
    )


def test_help_inventory_and_preview_need_only_the_standard_library(tmp_path):
    for args in ((), ("--help",)):
        result = invoke(tmp_path, *args, stdlib_only=True)
        assert result.returncode == 0 and "ndbc" in result.stdout and "synthetic" in result.stdout
    sites = invoke(tmp_path, "stations", stdlib_only=True)
    assert sites.returncode == 0 and "41043" in sites.stdout
    result = invoke(
        tmp_path, "ndbc", "--all-stations", "--output", "preview", "--dry-run", stdlib_only=True
    )
    assert result.returncode == 0 and "41043" in result.stdout and "42085" in result.stdout
    assert not any(tmp_path.iterdir())


def test_real_archive_defaults_reproduce_the_station_and_preserve_existing_run(tmp_path):
    destination = tmp_path / "new runs" / "site 41043"
    args = ("ndbc", "--station", "41043", "--output", str(destination.relative_to(tmp_path)))
    result = invoke(tmp_path, *args)
    assert result.returncode == 0, result.stderr
    catalog = json.loads((destination / "index.json").read_bytes())
    assert len(catalog["stations"]) == 1 and catalog["stations"][0]["id"] == "41043"
    assert catalog["train_through"] < catalog["calibration_year"] < catalog["test_year"]
    assert catalog["horizons"] == [3, 6, 12, 24]
    assert f"Held-out {catalog['test_year']}" in result.stdout
    record = json.loads((destination / "41043.json").read_bytes())
    reference = json.loads((DATA / "41043.json").read_bytes())
    assert record["years"] == reference["years"]
    assert (destination / "41043.npz").stat().st_size > 0
    for horizon, expected in reference["scores"].items():
        score = catalog["benchmark"][horizon]
        assert score["n"] == expected["n"] > 0
        for key in ("mae_m", "persistence_mae_m", "rmse_m", "persistence_rmse_m"):
            assert score[key] == pytest.approx(expected[key], abs=1e-6)
        model = record["models"][horizon]
        assert model["wave"]["coefficients"] == pytest.approx(
            reference["models"][horizon]["wave"]["coefficients"]
        )
        assert model["calibration_n"] > 0 and model["radius_m"] > 0
        assert f"persistence {score['persistence_mae_m']:.6f} m" in result.stdout

    preserved = (destination / "index.json").read_bytes()
    repeat = invoke(tmp_path, *args, stdlib_only=True)
    assert repeat.returncode == 2 and "already exists" in repeat.stderr
    assert (destination / "index.json").read_bytes() == preserved


def test_shorter_training_window_really_refits_and_does_not_download(cli, tmp_path, monkeypatch):
    from app.buoys import archive
    from app.buoys.forecast import evaluate, predict

    def offline(*args, **kwargs):
        pytest.fail("The packaged experiment cannot fetch missing observations")

    monkeypatch.setattr(archive, "urlopen", offline)
    out = tmp_path / "short"
    assert (
        cli.main(
            [
                "ndbc",
                "--stations",
                "41043",
                "--start-year",
                "2023",
                "--test-year",
                "2025",
                "--output",
                str(out),
            ]
        )
        == 0
    )
    record = json.loads((out / "41043.json").read_bytes())
    assert set(record["years"]) == {"2023", "2024", "2025"}
    model = record["models"]["6"]
    assert 0 < model["wave"]["train_n"] <= archive.hours(2023)
    reference = json.loads((DATA / "41043.json").read_bytes())
    assert model["wave"]["coefficients"] != reference["models"]["6"]["wave"]["coefficients"]
    test = archive.decode(archive.archived(out, "41043", 2025)[0], 2025)
    assert evaluate(test[:, 0], predict(test, 6, model)) == record["scores"]["6"]


def test_bad_hourly_digest_leaves_no_partial_bundle(cli, tmp_path, monkeypatch, capsys):
    copy = tmp_path / "archive"
    copy.mkdir()
    for name in ("index.json", "41043.npz"):
        (copy / name).write_bytes((DATA / name).read_bytes())
    details = json.loads((DATA / "41043.json").read_bytes())
    details["years"]["2024"]["hourly_sha256"] = "0" * 64
    (copy / "41043.json").write_text(json.dumps(details))
    monkeypatch.setattr(cli, "ARCHIVE", copy)
    out = tmp_path / "failed"
    with pytest.raises(SystemExit) as exc:
        cli.main(["ndbc", "--station", "41043", "--start-year", "2023", "--output", str(out)])
    assert exc.value.code == 2 and "Inconsistent packed archive" in capsys.readouterr().err
    assert set(tmp_path.iterdir()) == {copy}


@pytest.mark.parametrize(
    "args",
    [
        ["ndbc"],
        ["ndbc", "--station", "00000"],
        ["ndbc", "--station", "41043", "41043"],
        ["ndbc", "--station", "41043", "--start-year", "2024"],
        ["ndbc", "--station", "41043", "--test-year", "2099"],
        ["ndbc", "--station", "42058", "--test-year", "2023"],  # missing 2022 calibration year
        ["ocean"],
        ["wave", "--epochs", "0"],
        ["ocean", "--epochs", "1", "--seed", "-1"],
        ["synthetic", "--model", "ins_correction", "--epochs", "1", "--samples", "0"],
    ],
)
def test_bad_or_underspecified_plan_does_no_work(cli, tmp_path, args):
    with pytest.raises(SystemExit) as exc:
        cli.main([*args, "--output", str(tmp_path / "run")])
    assert exc.value.code == 2
    assert not any(tmp_path.iterdir())


def test_output_is_mandatory_and_rejects_existing_paths_and_packaged_data(cli, tmp_path):
    dangling = tmp_path / "link"
    dangling.symlink_to(tmp_path / "absent")
    for args in (
        [],
        ["--output", str(dangling)],
        ["--output", str(tmp_path)],
        ["--output", str(DATA / "new-run")],
    ):
        with pytest.raises(SystemExit) as exc:
            cli.main(["ndbc", "--station", "41043", "--dry-run", *args])
        assert exc.value.code == 2
    assert dangling.is_symlink() and not dangling.exists()


@pytest.mark.parametrize(
    "command,module", [("ocean", "app.ocean_ai.train"), ("wave", "app.wave_model.train")]
)
def test_neural_launch_preserves_arguments_and_exit_code(
    cli, monkeypatch, tmp_path, command, module
):
    launches = []

    def launch(argv, cwd, check):
        launches.append((argv, cwd, check))
        return SimpleNamespace(returncode=7)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.subprocess, "run", launch)
    args = [command, "--epochs", "2", "--output", "new run", "--seed", "0"]
    assert cli.main([*args, "--dry-run"]) == 0 and not launches
    assert cli.main(args) == 7
    expected = [
        sys.executable,
        "-m",
        module,
        "--output",
        str(tmp_path / "new run"),
        "--epochs",
        "2",
        "--seed",
        "0",
    ]
    assert launches == [(expected, ROOT / "backend", False)]
    assert not any(tmp_path.iterdir())


def test_explicit_synthetic_preview_and_missing_runtime_create_nothing(tmp_path):
    args = ("synthetic", "--model", "channel_predictor", "--epochs", "1", "--output", "exercise")
    preview = invoke(tmp_path, *args, "--dry-run", stdlib_only=True)
    assert preview.returncode == 0 and "Synthetic exercise" in preview.stdout
    missing = invoke(tmp_path, *args, stdlib_only=True)
    assert missing.returncode == 2 and "require TensorFlow" in missing.stderr
    assert not any(tmp_path.iterdir())


def test_synthetic_uses_isolated_local_storage_without_importing_tensorflow(
    cli, tmp_path, monkeypatch
):
    from app.core import storage

    # Exercise the CLI's local publication path with the graph training call stubbed.
    key = "models/0/0/test.zip"

    def train(model, config, user, org, job):
        assert (model, user, org, job) == ("anomaly_detector", 0, 0, "test")
        assert config == {"num_samples": 100, "epochs": 1, "batch_size": 8}
        backend = storage.get_storage_service().backend
        assert isinstance(backend, storage.LocalStorageBackend)
        assert backend.base_path.parent == tmp_path
        backend.upload(key, b"test result")
        return {"training_history": {}}

    monkeypatch.setattr(storage, "_storage_service", None)
    monkeypatch.setattr(storage.settings, "STORAGE_BACKEND", "s3")
    monkeypatch.setattr(cli, "find_spec", lambda _: object())
    monkeypatch.setitem(
        sys.modules,
        "app.ml.training",
        SimpleNamespace(
            train_and_store=train, bundle_key=lambda *_: key, new_training_id=lambda *_: "test"
        ),
    )
    out = tmp_path / "exercise"
    args = ["synthetic", "--model", "anomaly_detector", "--epochs", "1", "--output", str(out)]
    assert cli.main(args) == 0
    assert set(tmp_path.iterdir()) == {out}
    assert (out / "synthetic-anomaly_detector.zip").read_bytes() == b"test result"
