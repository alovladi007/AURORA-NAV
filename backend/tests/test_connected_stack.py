"""Opt-in end-to-end check against a disposable migrated database, Redis and real Celery."""

import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("AURORA_TEST_STACK") != "1" or settings.ENVIRONMENT != "test",
    reason="Requires an isolated test stack with a Celery worker",
)


def test_project_evidence_and_background_exports():
    """Creates a temporary project and writes only to explicitly enabled test services."""
    suffix = uuid4().hex[:12]
    root = settings.API_V1_PREFIX
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200

        def post(path, **fields):
            response = client.post(root + path, json=fields)
            assert response.is_success, (path, response.status_code, response.text[:400])
            return response.json()

        def get(path):
            response = client.get(root + path)
            assert response.is_success, (path, response.status_code, response.text[:400])
            return response.json()

        def wait(path):
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                data = get(path)
                assert data["status"] not in {"failed", "cancelled"}, data
                if data["status"] == "completed":
                    return data
                time.sleep(0.4)
            pytest.fail(f"Worker timeout at {path}")

        login = dict(email=f"ocean-{suffix}@example.com", password=uuid4().hex)
        post("/auth/signup", full_name="Ocean Research Test", **login)
        client.headers["Authorization"] = "Bearer " + post("/auth/login", **login)["access_token"]
        org = post(
            "/organizations",
            name="Ocean Research Test",
            slug=f"ocean-{suffix}",
            billing_tier="free",
        )
        organization = f"/organizations/{org['id']}"
        project = post(organization + "/projects", name="Archive integration")
        base = organization + f"/projects/{project['id']}"
        note = post(
            base + "/notes",
            title="Station comparison",
            text="Retain the source identifiers.",
            lat=18.5,
            lon=-74.5,
            station_id="42058",
            year=2016,
            month=10,
            storm_id="AL142016",
        )
        download = get(base + f"/notes/{note['id']}/export.json")
        assert download["snapshot_sha256"] == note["snapshot_sha256"]
        assert all(
            download["snapshot"][key] is not None for key in ["etopo", "ndbc", "woa23", "hurdat2"]
        )
        mission = post(base + "/missions", name="Short numerical test")
        path = base + f"/missions/{mission['id']}/runs"
        for kind in ["single", "monte_carlo"]:
            params = dict(simulation_type="dvl_aiding", duration_s=60, dt=0.5, seed=0)
            if kind == "monte_carlo":
                params["n_runs"] = 3
            run = post(path, simulation_type=kind, parameters=params)
            prefix = path + f"/{run['id']}"
            wait(prefix)
            result = get(prefix + "/results")
            assert result["results"]
            if kind == "monte_carlo":
                assert result["summary_metrics"]["mean_final_error"] > 0
            queued = post(prefix + "/export", export_format="json")
            task = prefix + "/exports/" + queued["task_id"]
            final = wait(task)
            assert final["size_bytes"] > 0
            assert get(task + "/download") == result["results"]
            auth = client.headers.pop("Authorization")
            assert client.get(root + task + "/download").status_code in (401, 403)
            client.headers["Authorization"] = auth
