"""Run the authenticated worker workflows with SQLite and in-memory Celery results."""

import csv
import io
import json
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pytest
from celery.backends.cache import CacheBackend
from fastapi import FastAPI
from fastapi.testclient import TestClient
from scipy.io import loadmat
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.api import ml_models, simulation_runs
from app.core import storage
from app.core.security import create_access_token
from app.core.storage import LocalStorageBackend, S3StorageBackend, StorageService
from app.db.session import Base, get_db
from app.ml import training
from app.models import MemberRole, Membership, Mission, Organization, Project, SimulationRun, User
from app.models.simulation_run import SimulationStatus, SimulationType
from app.sim.export import export_trajectory_comparison, render_export
from app.workers import tasks
from app.workers.celery_app import celery_app

RUNS = "/organizations/10/projects/20/missions/30/runs"


def token(user_id=1):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/test.sqlite")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions.begin() as db:
        db.add_all(
            [
                User(id=i, email=f"{i}@example.org", full_name=f"User {i}", password_hash="unused")
                for i in (1, 2, 3)
            ]
        )
        db.add_all(
            [
                Organization(id=10, name="Lab", slug="lab"),
                Organization(id=11, name="Other", slug="other"),
                Membership(user_id=1, organization_id=10, role=MemberRole.ENGINEER),
                Membership(user_id=2, organization_id=10, role=MemberRole.VIEWER),
                Membership(user_id=3, organization_id=11, role=MemberRole.ENGINEER),
                Project(id=20, organization_id=10, name="Offline tests"),
                Project(id=21, organization_id=11, name="Other project"),
                Mission(id=30, project_id=20, name="Test mission"),
                Mission(id=31, project_id=21, name="Other mission"),
                SimulationRun(id=40, mission_id=30),
                SimulationRun(id=41, mission_id=30),
                SimulationRun(id=42, mission_id=31),
            ]
        )

    def local_db():
        with sessions() as session:
            yield session

    app = FastAPI()
    app.include_router(simulation_runs.router)
    app.include_router(ml_models.router)
    app.dependency_overrides[get_db] = local_db
    monkeypatch.setattr(tasks, "get_db", sessions)
    service = StorageService(LocalStorageBackend(tmp_path / "uploads"))
    monkeypatch.setattr(storage, "_storage_service", service)

    # Exercise the actual task wrappers and JSON result backend without a Redis process.
    monkeypatch.setitem(celery_app.conf, "task_always_eager", True)
    monkeypatch.setitem(celery_app.conf, "broker_url", "memory://")
    backend = CacheBackend(app=celery_app, backend="memory")
    monkeypatch.setattr(celery_app, "_backend_cache", backend)
    for task in (
        tasks.run_simulation_task,
        tasks.run_monte_carlo_task,
        tasks.export_results_task,
        tasks.train_ml_model_task,
    ):
        monkeypatch.setattr(task._get_current_object(), "store_eager_result", True)
    with TestClient(app) as client:
        yield client, sessions, service
    engine.dispose()


def complete_run(sessions, service, run_id=40, payload=None):
    key = service.store_simulation_results(run_id, payload or {"type": "test", "n_runs": 10})
    with sessions.begin() as db:
        run = db.get(SimulationRun, run_id)
        run.status = SimulationStatus.COMPLETED
        run.results_location = key
    return key


def test_real_simulation_to_authenticated_exports(workflow):
    client, _, _ = workflow
    response = client.post(
        RUNS,
        headers=token(),
        json={
            "parameters": {
                "simulation_type": "ins_drift",
                "seed": 7,
                "dt": 0.5,
                "trajectory": {"end": [10.0, 0.0]},
                "task_id": "ignore",
            }
        },
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "completed", run
    assert run["parameters"]["task_id"] != "ignore"
    assert run["results_location"].startswith(f"results/simulations/{run['id']}/")
    url = f"{RUNS}/{run['id']}"
    data = client.get(f"{url}/results", headers=token(2)).json()
    assert {"csv", "json", "matlab"} <= set(data["export_formats"])
    results = data["results"]
    assert results["type"] == "ins_drift"
    assert len(results["true_trajectory"]) > 2
    assert data["summary_metrics"]["drift_percent"] == results["errors"]["drift_percent"]
    for fmt in data["export_formats"]:
        queued = client.post(f"{url}/export", json={"export_format": fmt}, headers=token(2))
        assert queued.status_code == 200, queued.text
        assert queued.json()["export_format"] == fmt
        job = f"{url}/exports/{queued.json()['task_id']}"
        state = client.get(job, headers=token(2)).json()
        assert state["status"] == "completed", state
        assert "export_path" not in state
        download = client.get(f"{job}/download", headers=token(2))
        assert download.status_code == 200, download.text[:250]
        assert state["size_bytes"] == len(download.content)
        assert download.headers["content-disposition"].startswith("attachment;")
        assert "no-store" in download.headers["cache-control"]
        if fmt == "json":
            assert download.json() == results
        elif fmt == "csv":
            rows = list(csv.DictReader(io.StringIO(download.text)))
            assert len(rows) == len(results["true_trajectory"])
            assert float(rows[-1]["north"]) == results["true_trajectory"][-1]["position"][0]
            assert float(rows[-1]["ins_east"]) == results["ins_trajectory"][-1]["position"][1]
            assert (
                float(rows[-1]["error_horizontal_errors"])
                == results["errors"]["horizontal_errors"][-1]
            )
        elif fmt == "matlab":
            mat = loadmat(io.BytesIO(download.content))
            assert mat["position"].shape == (len(results["true_trajectory"]), 3)
            assert json.loads(mat["results_json"][0]) == results
        elif fmt == "hdf5":
            import h5py

            with h5py.File(io.BytesIO(download.content)) as file:
                assert file["position"].shape == (len(results["true_trajectory"]), 3)
                assert json.loads(file["results_json"][()]) == results


def test_export_boundaries_and_revocation(workflow):
    client, sessions, service = workflow
    complete_run(sessions, service)
    url = f"{RUNS}/40"
    assert client.post(f"{url}/export").status_code in (401, 403)
    assert client.post(f"{url}/export", headers=token(3)).status_code == 403
    assert client.get(f"{RUNS}/42/results", headers=token()).status_code == 404
    assert client.post(f"{RUNS}/41/export", headers=token()).status_code == 409
    queued = client.post(f"{url}/export?export_format=csv", headers=token()).json()
    assert queued["export_format"] == "csv"
    job = f"{url}/exports/{queued['task_id']}"
    assert client.get(f"{job}/download", headers=token()).status_code == 200
    assert client.get(f"{job}/download").status_code in (401, 403)
    assert client.get(f"{job}/download", headers=token(3)).status_code == 403
    assert client.get(job.replace("/40/", "/41/"), headers=token()).status_code == 404
    assert client.get(job.replace("/20/", "/21/"), headers=token()).status_code == 404
    assert client.get(f"{url}/exports/not-an-export", headers=token()).status_code == 404
    with sessions.begin() as db:
        db.execute(delete(Membership).where(Membership.user_id == 1))
    for path in (job, f"{job}/download"):
        assert client.get(path, headers=token()).status_code == 403


def test_formats_conflicts_and_not_ready(workflow):
    client, sessions, service = workflow
    complete_run(sessions, service)
    url = f"{RUNS}/40"
    assert client.post(f"{url}/export", headers=token()).json()["export_format"] == "json"
    response = client.post(f"{url}/export", json={"format": "matlab"}, headers=token())
    assert response.json()["export_format"] == "matlab"
    assert (
        client.post(f"{url}/export", json={"export_format": "pdf"}, headers=token()).status_code
        == 400
    )
    assert (
        client.post(
            f"{url}/export?export_format=csv", json={"format": "json"}, headers=token()
        ).status_code
        == 400
    )
    if find_spec("h5py") is None:
        assert client.post(f"{url}/export?export_format=hdf5", headers=token()).status_code == 503
    pending = f"{url}/exports/export-10-40-{'a' * 32}"
    assert client.get(pending, headers=token()).json()["status"] == "pending"
    assert client.get(f"{pending}/download", headers=token()).status_code == 409


def test_invalid_result_pointer_cannot_bypass_tenant(workflow):
    client, sessions, service = workflow
    location = complete_run(sessions, service, run_id=42, payload={"private": "other"})
    url = f"{RUNS}/40"
    response = client.patch(url, json={"results_location": location}, headers=token())
    assert response.status_code == 422
    with sessions.begin() as db:
        run = db.get(SimulationRun, 40)
        run.results_location = location  # Simulate an older, misconfigured DB record.
        run.status = SimulationStatus.COMPLETED
        run.summary_metrics = {"public": 2}
    data = client.get(f"{url}/results", headers=token()).json()
    assert "results" not in data and data["results_error"] == "Stored results are unavailable"
    assert data["summary_metrics"] == {"public": 2}
    assert data["export_formats"] == []
    queued = client.post(f"{url}/export", headers=token()).json()
    job = f"{url}/exports/{queued['task_id']}"
    state = client.get(job, headers=token())
    assert state.json()["status"] == "failed"
    assert location not in state.text
    assert client.get(f"{job}/download", headers=token()).status_code == 409


def test_storage_locations_and_symlinks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    service = StorageService(LocalStorageBackend("./uploads"))
    first = service.store_simulation_results(7, {"x": np.array([np.nan, 0.1]), "y": np.int32(8)})
    second = service.store_simulation_results(7, {"x": 42})
    assert second != first
    for path in (first, f"./uploads/{first}", str(Path("uploads", first).resolve())):
        assert service.get_simulation_results(path, simulation_run_id=7) == {
            "x": [None, 0.1],
            "y": 8,
        }
    assert set(service.list_simulation_results(7)) == {first, second}

    legacy = "results/mc_run_7_20220102_190005.json"
    filename = service.backend.upload(legacy, '{"n_runs":2, "undefined":Infinity}')
    assert service.get_simulation_results(filename, simulation_run_id=7) == {
        "n_runs": 2,
        "undefined": None,
    }
    with pytest.raises(ValueError):
        service.get_simulation_results(filename, simulation_run_id=8)

    foreign = service.store_simulation_results(8, {"secret": 1})
    link = Path("uploads/results/simulations/7/link.json")
    link.symlink_to(Path("uploads", foreign).resolve())
    for path in (
        foreign,
        "results/simulations/7/link.json",
        "results/simulations/7/../8/a.json",
        str(tmp_path / "outside.json"),
        "s3://other/results/simulations/7/a.json",
    ):
        with pytest.raises(ValueError):
            service.get_simulation_results(path, simulation_run_id=7)
    with pytest.raises(ValueError):
        service.backend.upload("../outside.json", "blocked")
    assert not (tmp_path / "outside.json").exists()


def _memory_s3():
    objects = {}

    class LocalObjects:
        def upload_fileobj(self, file, bucket, key, ExtraArgs):
            objects[bucket, key] = file.read()

        def download_fileobj(self, bucket, key, file):
            file.write(objects[bucket, key])

        def delete_object(self, Bucket, Key):
            objects.pop((Bucket, Key))

    backend = object.__new__(S3StorageBackend)
    backend.bucket = "lab"
    backend.client = LocalObjects()
    return StorageService(backend), objects


def test_s3_receipts_preserve_bucket_and_key_without_network():
    service, objects = _memory_s3()
    key = service.store_simulation_results(7, {"valid": True})
    assert ("lab", key) in objects
    for path in (key, f"s3://lab/{key}"):
        assert service.get_simulation_results(path, simulation_run_id=7) == {"valid": True}
    with pytest.raises(ValueError):
        service.get_simulation_results(f"s3://other/{key}", simulation_run_id=7)
    artifact = service.store_export("simulation", 7, b"csv", "csv")
    assert service.get_simulation_export(artifact, 7, "csv") == b"csv"
    with pytest.raises(ValueError):
        service.get_simulation_export(artifact, 8, "csv")
    with pytest.raises(ValueError):
        service.get_simulation_export(artifact, 7, "json")


def test_export_summary_and_trajectory_comparison():
    data = {"n_runs": 3, "summary_statistics": {"r95_m": 0.25}, "label": "=example"}
    rows = dict(csv.reader(io.StringIO(render_export(data, "csv").decode())))
    assert rows["summary_statistics.r95_m"] == "0.25"
    assert rows["label"] == "'=example"
    mat = loadmat(io.BytesIO(render_export(data, "matlab")))
    assert mat["summary_r95_m"].item() == 0.25
    assert json.loads(mat["results_json"][0]) == data
    true = [{"time": 0, "position": [0, 0, 0]}]
    estimated = [{"time": 0, "position": [3, 4, 0]}]
    comparison = export_trajectory_comparison(true, estimated)
    row = next(csv.DictReader(io.StringIO(comparison)))
    assert float(row["error_horizontal_error"]) == 5.0
    assert float(row["estimated_north"]) == 3.0
    with pytest.raises(ValueError):
        render_export(data, "unknown")


@pytest.fixture
def keras_contract(monkeypatch):
    """Exercise real data generators, constructors, preprocessing, training and save wrappers.

    Replace only the Keras graph and callbacks on installations without TensorFlow.
    No artificial checkpoint is distributed and the fixture values are not model scores.
    """
    import app.ml as channel
    from app.ml import anomaly_detection as anomaly
    from app.ml import ins_error_correction as ins

    class Graph:
        optimizer = "adam"
        output_names = ["position_error", "velocity_error", "attitude_error"]
        loss = dict.fromkeys(output_names, "mse")

        def compile(self, *, optimizer, loss, loss_weights, metrics):
            assert set(metrics) == set(loss) == set(loss_weights) == set(self.output_names)

        def fit(self, x, y, *, epochs, batch_size, validation_split, callbacks, verbose):
            assert (epochs, batch_size, validation_split) == (10, 8, 0.2)
            # Simulate early stopping after two epochs.
            history = {"loss": [0.9, 0.8], "val_loss": [0.7, 0.6]}
            if isinstance(x, dict):
                assert x["gyro_input"].shape == (100, 100, 3)
                assert x["context_input"].shape == (100, 5)
                assert set(y) == set(self.output_names)
                history["val_position_error_loss"] = [0.6, 0.5]
            elif x.ndim == 3:
                assert x.shape == (100, 10, 5) and y.shape == (100, 5, 5)
                history.update(mae=[0.2, 0.1], val_mae=[0.3, 0.2])
            else:
                assert x.shape == (100, 17)
                np.testing.assert_array_equal(x, y)
            return SimpleNamespace(history=history)

        def predict(self, x, verbose):
            return np.zeros_like(x)

        def save(self, filename):
            assert filename.endswith(".keras")
            Path(filename).write_bytes(b"test-checkpoint")

    def build(instance):
        instance.model = Graph()

    callbacks = SimpleNamespace(
        EarlyStopping=lambda **kwargs: None,
        ReduceLROnPlateau=lambda **kwargs: None,
    )
    for module in (channel, ins, anomaly):
        monkeypatch.setattr(module, "TF_AVAILABLE", True)
        monkeypatch.setattr(module, "keras", SimpleNamespace(callbacks=callbacks), raising=False)
    for cls in (
        channel.UnderwaterChannelPredictor,
        ins.INSErrorCorrectionModel,
        training.SensorAutoencoder,
    ):
        monkeypatch.setattr(cls, "_build_model", build)
    monkeypatch.setattr(ml_models, "ML_AVAILABLE", True)


@pytest.mark.parametrize(
    ("route", "family", "metric"),
    [
        ("channel", "channel_predictor", "final_val_mae"),
        ("ins", "ins_correction", "final_val_position_loss"),
        ("anomaly", "anomaly_detector", "threshold"),
    ],
)
@pytest.mark.parametrize("queued", [True, False])
def test_training_api_artifact_ownership(workflow, keras_contract, route, family, metric, queued):
    client, sessions, service = workflow
    shared_models = (
        ml_models._ins_corrector,
        ml_models._channel_predictor,
        ml_models._anomaly_detector,
    )
    config = {
        "organization_id": 10,
        "num_samples": 100,
        "epochs": 10,
        "batch_size": 8,
        "async_training": queued,
    }
    response = client.post(f"/ml/{route}/train", json=config, headers=token())
    assert response.status_code == 200, response.text
    output = response.json()
    assert output["dataset"] == "synthetic"
    if queued:
        task_id = output["task_id"]
        state = client.get(f"/ml/training/{task_id}/status", headers=token()).json()
        assert state["status"] == "SUCCESS", state
        result = state["result"]
        assert result["model_type"] == family and "model_path" not in result
        summary = result["training_history"]
    else:
        assert output["status"] == "success"
        task_id = output["training_id"]
        summary = output
    assert summary["epochs_trained"] == 2
    assert summary["final_val_loss"] == 0.6
    assert metric in summary
    assert shared_models == (
        ml_models._ins_corrector,
        ml_models._channel_predictor,
        ml_models._anomaly_detector,
    )
    resource = f"/ml/training/{task_id}"
    assert client.get(f"{resource}/status", headers=token(2)).status_code == 404
    assert client.get(f"{resource}/download", headers=token(3)).status_code == 404
    assert client.get(f"{resource}/download").status_code in (401, 403)
    bundle = client.get(f"{resource}/download", headers=token())
    assert bundle.status_code == 200 and "no-store" in bundle.headers["cache-control"]
    assert bundle.content == service.get_ml_model(training.bundle_key(task_id, 1))
    with ZipFile(io.BytesIO(bundle.content)) as archive:
        assert archive.read(f"{family}.keras") == b"test-checkpoint"
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["dataset"] == "synthetic"
        assert manifest["training_history"][metric] == summary[metric]
        if family == "anomaly_detector":
            assert (
                json.loads(archive.read(f"{family}_config.json"))["threshold"]
                == summary["threshold"]
            )
    with sessions.begin() as db:
        db.execute(delete(Membership).where(Membership.user_id == 1))
    assert client.get(f"{resource}/download", headers=token()).status_code == 403
    assert client.get(f"{resource}/status", headers=token()).status_code == 403


def test_training_permissions_and_tensorflow_requirement(workflow, monkeypatch):
    client, _, _ = workflow
    url = "/ml/channel/train"
    assert client.post(url, json={}).status_code in (401, 403)
    assert client.post(url, json={"organization_id": 10}, headers=token(2)).status_code == 403
    assert client.post(url, json={"organization_id": 10}, headers=token(3)).status_code == 403
    assert client.post(url, json={"organization_id": 0}, headers=token()).status_code == 422
    assert client.get("/ml/training/export-10-40-any/status", headers=token()).status_code == 404
    monkeypatch.setattr(ml_models, "ML_AVAILABLE", False)
    assert client.post(url, json={}, headers=token()).status_code == 503


def test_personal_training_failure_is_not_a_success(workflow, keras_contract, monkeypatch):
    client, _, service = workflow

    def fail(**kwargs):
        raise RuntimeError("sensitive backend details")

    monkeypatch.setattr(training, "generate_synthetic_channel_data", fail)
    job = client.post("/ml/channel/train", json={}, headers=token(2)).json()
    assert training.training_org(job["task_id"], 2) == 0
    resource = f"/ml/training/{job['task_id']}"
    state = client.get(f"{resource}/status", headers=token(2))
    assert state.json()["status"] == "FAILURE"
    assert "sensitive" not in state.text
    assert service.backend.list_files("models") == []
    assert client.get(f"{resource}/download", headers=token(2)).status_code == 404


@pytest.mark.skipif(not ml_models.ML_AVAILABLE, reason="TensorFlow is optional in CPU-only tests")
@pytest.mark.parametrize("family", sorted(training.MODEL_TYPES))
def test_tensorflow_checkpoint_roundtrip(workflow, family, tmp_path):
    """Also run the real Keras graphs when the optional framework is installed."""
    from tensorflow import keras

    _, _, service = workflow
    training_id = training.new_training_id(1, 0)
    result = training.train_and_store(
        family,
        {"num_samples": 16, "epochs": 1, "batch_size": 8},
        1,
        0,
        training_id,
    )
    assert result["training_history"]["epochs_trained"] == 1
    data = service.get_ml_model(training.bundle_key(training_id, 1))
    with ZipFile(io.BytesIO(data)) as archive:
        checkpoint = tmp_path / f"{family}.keras"
        checkpoint.write_bytes(archive.read(checkpoint.name))
    model = keras.models.load_model(checkpoint, compile=False)
    assert model.weights


def test_dispatch_failure_leaves_no_stranded_pending_run(workflow, monkeypatch):
    from kombu.exceptions import OperationalError

    client, sessions, _ = workflow

    def offline(*args, **kwargs):
        raise OperationalError("internal queue details")

    monkeypatch.setattr(tasks.run_simulation_task._get_current_object(), "apply_async", offline)
    response = client.post(RUNS, json={"parameters": {"task_id": "untrusted"}}, headers=token())
    assert response.status_code == 503 and "internal" not in response.text
    with sessions() as db:
        run = db.query(SimulationRun).order_by(SimulationRun.id.desc()).first()
        assert run.status == SimulationStatus.FAILED
        assert run.completed_at and "task_id" not in run.parameters


def test_cancellation_and_engine_failure_are_terminal(workflow, monkeypatch):
    client, sessions, service = workflow
    with sessions.begin() as db:
        db.get(SimulationRun, 40).status = SimulationStatus.CANCELLED

    def invalid(config):
        raise ValueError("private diagnostic")

    monkeypatch.setattr(tasks, "run_simulation", invalid)
    assert tasks.run_simulation_task.delay(40, {}).result["status"] == "cancelled"
    created = client.post(RUNS, json={"parameters": {}}, headers=token()).json()
    assert created["status"] == "failed" and "private" not in created["error_message"]
    details = client.get(f"{RUNS}/{created['id']}/status", headers=token()).json()
    assert details["task_status"] == "FAILURE"
    assert not service.backend.list_files("results")


def test_hdf5_requires_optional_runtime(workflow, monkeypatch):
    client, sessions, service = workflow
    complete_run(sessions, service)
    monkeypatch.setattr(simulation_runs, "find_spec", lambda _: None)
    formats = client.get(f"{RUNS}/40/results", headers=token()).json()["export_formats"]
    assert "hdf5" not in formats
    response = client.post(f"{RUNS}/40/export", json={"export_format": "hdf5"}, headers=token())
    assert response.status_code == 503


@pytest.mark.parametrize(("engine", "cloud"), [("ins_drift", False), ("dvl_aiding", True)])
def test_monte_carlo_storage_and_export_match_seeded_batch(workflow, monkeypatch, engine, cloud):
    client, _, service = workflow
    if cloud:
        service, objects = _memory_s3()
        monkeypatch.setattr(storage, "_storage_service", service)
    config = {
        "simulation_type": engine,
        "seed": 0,
        "duration_s": 3,
        "dt": 0.5,
        "n_runs": 2,
        "randomize_biases": False,
        "randomize_initial_conditions": False,
        "randomize_noise": False,
    }
    response = client.post(
        RUNS,
        json={"simulation_type": "monte_carlo", "parameters": config},
        headers=token(),
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "completed", run
    assert run["parameters"]["num_runs"] == 2
    assert run["results_location"].startswith(f"results/simulations/{run['id']}/")
    if cloud:
        assert ("lab", run["results_location"]) in objects

    # The worker must preserve the same controls and seed=0 as the shared engine.
    reference = tasks.MonteCarloSimulator(tasks.MonteCarloConfig.from_request(config, queued=True))
    reference.base_config = config
    expected = reference.run_analysis()
    url = f"{RUNS}/{run['id']}"
    payload = client.get(f"{url}/results", headers=token(2)).json()
    assert payload["results"] == expected
    assert payload["summary_metrics"]["num_runs"] == expected["n_runs"]
    assert payload["summary_metrics"]["mean_final_error"] == expected["mean_final_error"]
    queued = client.post(f"{url}/export", json={"export_format": "csv"}, headers=token()).json()
    csv_response = client.get(f"{url}/exports/{queued['task_id']}/download", headers=token())
    rows = dict(csv.reader(io.StringIO(csv_response.text)))
    assert float(rows["mean_final_error"]) == expected["mean_final_error"]
    assert rows["n_runs"] == "2"
    assert client.post(f"{url}/cancel", headers=token()).status_code == 409
    assert client.patch(url, headers=token(), json={"status": "cancelled"}).status_code == 409


def test_cancel_queued_batch_before_broker_revoke(workflow, monkeypatch):
    from kombu.exceptions import OperationalError

    client, sessions, service = workflow
    job = {}
    worker = tasks.run_monte_carlo_task._get_current_object()
    monkeypatch.setattr(worker, "apply_async", lambda **kwargs: job.update(kwargs))
    created = client.post(
        RUNS,
        headers=token(),
        json={"simulation_type": "monte_carlo", "parameters": {"num_runs": 2, "duration_s": 1}},
    ).json()
    url = f"{RUNS}/{created['id']}"
    assert created["status"] == "pending" and created["parameters"]["task_id"] == job["task_id"]
    assert client.get(f"{url}/results", headers=token()).json()["can_cancel"] is True
    assert client.get(f"{url}/results", headers=token(2)).json()["can_cancel"] is False
    for user in (2, 3):
        assert client.post(f"{url}/cancel", headers=token(user)).status_code == 403

    revoked = []

    def offline(task_id, terminate):
        # Another process must already see the terminal state before the broker call.
        with sessions() as db:
            assert db.get(SimulationRun, created["id"]).status == SimulationStatus.CANCELLED
        revoked.append((task_id, terminate))
        raise OperationalError("broker offline")

    monkeypatch.setattr(celery_app.control, "revoke", offline)
    assert client.post(f"{url}/cancel", headers=token()).status_code == 200
    assert revoked == [(job["task_id"], False)]
    assert client.post(f"{url}/cancel", headers=token()).status_code == 409
    assert client.patch(url, headers=token(), json={"status": "completed"}).status_code == 409
    # Even a late delivery following failed broker revocation must not start work.
    result = worker.apply(**job)
    assert result.result["status"] == "cancelled"
    data = client.get(f"{url}/status", headers=token()).json()
    assert data["status"] == "cancelled" and data["completed_at"] and data["started_at"] is None
    assert service.backend.list_files("results") == []


@pytest.mark.parametrize("when", ["between_trials", "during_upload", "after_error"])
def test_cancellation_wins_monte_carlo_races(workflow, monkeypatch, when):
    client, sessions, service = workflow
    with sessions.begin() as db:
        db.get(SimulationRun, 40).simulation_type = SimulationType.MONTE_CARLO
    url = f"{RUNS}/40"
    steps = []
    real_analysis = tasks.MonteCarloSimulator.run_analysis
    real_upload = service.store_simulation_results

    def cancel():
        response = client.post(f"{url}/cancel", headers=token())
        assert response.status_code == 200, response.text

    def run_analysis(simulator, progress_callback):
        def progress(index, count):
            steps.append(index)
            if when == "between_trials":
                cancel()
            if when == "after_error":
                cancel()
                raise RuntimeError("concurrent worker failure")
            progress_callback(index, count)

        return real_analysis(simulator, progress)

    def upload(**kwargs):
        key = real_upload(**kwargs)
        if when == "during_upload":
            cancel()
        return key

    monkeypatch.setattr(tasks.MonteCarloSimulator, "run_analysis", run_analysis)
    monkeypatch.setattr(service, "store_simulation_results", upload)
    result = tasks.run_monte_carlo_task.delay(40, {"duration_s": 1, "dt": 0.5}, 3)
    assert result.result["status"] == "cancelled"
    assert steps == ([1, 2, 3] if when == "during_upload" else [1])
    run = client.get(url, headers=token()).json()
    assert run["status"] == "cancelled" and run["started_at"] and run["completed_at"]
    assert run["summary_metrics"] is None and run["results_location"] is None
    assert run["error_message"] is None
    assert client.post(f"{url}/export", headers=token()).status_code == 409
    assert not list(service.backend.base_path.rglob("*.json*"))


def test_stale_task_reference_is_never_revoked(workflow, monkeypatch):
    client, sessions, _ = workflow
    with sessions.begin() as db:
        run = db.get(SimulationRun, 40)
        run.parameters = {"task_id": "run-11-42-" + "a" * 32}

    def unexpected(*args, **kwargs):
        pytest.fail("A foreign task ID must not reach Celery")

    monkeypatch.setattr(celery_app.control, "revoke", unexpected)
    monkeypatch.setattr(celery_app, "AsyncResult", unexpected)
    assert client.get(f"{RUNS}/40/status", headers=token()).status_code == 200
    response = client.patch(f"{RUNS}/40", headers=token(), json={"status": "cancelled"})
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
