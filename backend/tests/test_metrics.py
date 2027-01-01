"""Offline checks for the FastAPI telemetry and the local monitoring overlay."""

import asyncio
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
import yaml
from fastapi import APIRouter, FastAPI, HTTPException, Response, WebSocket
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from prometheus_client import CONTENT_TYPE_LATEST
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool
from starlette.background import BackgroundTask

from app.core.metrics import install_metrics


def scrape(client, path="/metrics"):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == CONTENT_TYPE_LATEST
    assert response.headers["cache-control"] == "no-store"
    return [
        sample
        for family in text_string_to_metric_families(response.text)
        for sample in family.samples
    ]


def test_app_registries_are_independent_and_scrapes_do_not_count_themselves():
    app = FastAPI()
    registry = install_metrics(app, pool=object())
    assert install_metrics(app) is registry
    other = FastAPI()
    assert install_metrics(other) is not registry
    with TestClient(app) as client, TestClient(other) as second:
        assert client.get("/unknown").status_code == 404
        for _ in range(2):
            samples = scrape(client)
            assert sum(s.value for s in samples if s.name == "http_requests_total") == 1
            assert not any(s.name.startswith("database_") for s in samples)
        assert not any(s.name == "http_requests_total" for s in scrape(second))


def test_only_registered_route_templates_are_exposed_even_with_multiple_inclusions():
    app = FastAPI()
    router = APIRouter(prefix="/projects/{project_id}")

    @router.get("/notes")
    def get_notes(project_id: int):
        return [project_id]

    for prefix in ("/api/v1", "/alternative"):
        app.include_router(router, prefix=prefix)
    install_metrics(app)
    with TestClient(app, root_path="/gateway") as client:
        for project in range(32):
            url = f"/gateway/api/v1/projects/{project}/notes?private=classified"
            assert client.get(url, headers={"Authorization": "Bearer SECRET"}).json() == [project]
            assert (
                client.request(f"UNKNOWN{project}", f"/gateway/secret-{project}").status_code == 404
            )
        assert client.get("/gateway/alternative/projects/11/notes").json() == [11]
        assert client.get("/gateway/api/v1/projects/private-id/notes").status_code == 422
        assert client.put("/gateway/api/v1/projects/4/notes").status_code == 405
        samples = scrape(client, "/gateway/metrics")
    assert not any(
        text in str(samples)
        for text in ("gateway", "private-id", "SECRET", "classified", "secret-")
    )
    counts = {
        (s.labels["method"], s.labels["endpoint"], s.labels["status"]): s.value
        for s in samples
        if s.name == "http_requests_total"
    }
    template = "/api/v1/projects/{project_id}/notes"
    assert counts == {
        ("GET", template, "200"): 32,
        ("GET", template, "422"): 1,
        ("PUT", template, "405"): 1,
        ("GET", "/alternative/projects/{project_id}/notes", "200"): 1,
        ("OTHER", "unmatched", "404"): 32,
    }


def test_error_status_stream_completion_and_background_failures_count_once():
    app = FastAPI()

    def fail():
        raise RuntimeError("internal exception")

    @app.get("/unexpected")
    def unexpected():
        fail()

    @app.get("/forbidden")
    def forbidden():
        raise HTTPException(403, "insufficient access")

    @app.get("/background")
    def background():
        return Response("complete", background=BackgroundTask(fail))

    @app.get("/stream/{mode}")
    def stream(mode: str):
        async def pieces():
            yield b"one"
            if mode == "fail":
                fail()
            yield b"two"

        return StreamingResponse(pieces())

    registry = install_metrics(app)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/unexpected").status_code == 500
        assert client.get("/forbidden").status_code == 403
        assert client.get("/background").status_code == 200
        assert client.get("/stream/success").content == b"onetwo"
        assert client.get("/stream/fail").status_code == 200
        assert registry.get_sample_value("http_requests_in_progress") == 0
        assert sum(s.value for s in scrape(client) if s.name == "http_requests_total") == 5
    for endpoint, status, count in (
        ("/unexpected", "500", 1),
        ("/forbidden", "403", 1),
        ("/background", "200", 1),
        ("/stream/{mode}", "200", 2),
    ):
        labels = {"method": "GET", "endpoint": endpoint}
        assert (
            registry.get_sample_value("http_requests_total", {**labels, "status": status}) == count
        )
        assert registry.get_sample_value("http_request_duration_seconds_count", labels) == count
        assert registry.get_sample_value("http_request_duration_seconds_sum", labels) >= 0
    assert (
        registry.get_sample_value("http_responses_incomplete_total", {"endpoint": "/stream/{mode}"})
        == 1
    )


def test_cancelled_request_releases_gauges_and_preserves_cancellation():
    app = FastAPI()
    path = "/api/v1/simulations/run/ins-drift"

    @app.post(path)
    async def cancel():
        raise asyncio.CancelledError

    async def unused(*args):
        raise AssertionError("Cancelled before request body or headers")

    registry = install_metrics(app)
    scope = {"type": "http", "path": path, "method": "POST", "headers": [], "query_string": b""}
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(app(scope, unused, unused))
    labels = {"method": "POST", "endpoint": path, "status": "aborted"}
    assert registry.get_sample_value("http_requests_total", labels) == 1
    assert registry.get_sample_value("http_requests_in_progress") == 0
    assert registry.get_sample_value("active_simulations") == 0


@pytest.mark.parametrize("fail_on", ["http.response.start", "http.response.body"])
def test_disconnect_while_sending_never_marks_readiness_successful(fail_on):
    app = FastAPI()

    @app.get("/ready")
    async def probe():
        return Response("ready")

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == fail_on:
            raise BrokenPipeError

    registry = install_metrics(app)
    scope = {"type": "http", "path": "/ready", "method": "GET", "headers": [], "query_string": b""}
    with pytest.raises(BrokenPipeError):
        asyncio.run(app(scope, receive, send))
    status = "aborted" if fail_on == "http.response.start" else "200"
    labels = {"method": "GET", "endpoint": "/ready", "status": status}
    assert registry.get_sample_value("http_requests_total", labels) == 1
    assert registry.get_sample_value("aurora_ready") == 0
    assert registry.get_sample_value("http_requests_in_progress") == 0


def test_metrics_available_during_synchronous_simulation_and_ignore_queue_submissions():
    app = FastAPI()
    started, release = Event(), Event()
    path = "/custom/simulations/run/full-fusion"

    @app.post(path)
    def work():
        started.set()
        assert release.wait(10)
        return "finished"

    @app.post("/custom/jobs")
    def enqueue():
        return registry.get_sample_value("active_simulations")

    registry = install_metrics(app, api_prefix="/custom/")
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, path)
        try:
            assert started.wait(5)
            samples = {s.name: s.value for s in scrape(client)}
            assert samples["active_simulations"] == samples["http_requests_in_progress"] == 1
        finally:
            release.set()
        assert future.result(timeout=5).json() == "finished"
        assert client.post("/custom/jobs").json() == 0
        assert registry.get_sample_value("http_requests_in_progress") == 0


def test_readiness_gauges_follow_completed_checks_without_initiating_any():
    app = FastAPI()
    statuses = iter((503, 200))

    @app.get("/ready")
    def probe():
        return Response(status_code=next(statuses))

    registry = install_metrics(app)
    with TestClient(app) as client:
        samples = {s.name: s.value for s in scrape(client)}
        assert math.isnan(samples["aurora_ready"])
        assert samples["aurora_ready_last_check_timestamp_seconds"] == 0
        for code, expected in ((503, 0), (200, 1)):
            assert client.get("/ready").status_code == code
            assert registry.get_sample_value("aurora_ready") == expected
            checked = registry.get_sample_value("aurora_ready_last_check_timestamp_seconds")
            assert checked > 0
            assert any(s.name == "aurora_ready" and s.value == expected for s in scrape(client))
            assert registry.get_sample_value("aurora_ready_last_check_timestamp_seconds") == checked


def test_sqlalchemy_queue_pool_collected_without_checkout():
    engine = create_engine("sqlite://", poolclass=QueuePool, pool_size=1, max_overflow=1)
    app = FastAPI()
    install_metrics(app, pool=engine.pool)
    with TestClient(app) as client:

        def check(expected_open, expected_checked_out):
            samples = {s.name: s.value for s in scrape(client)}
            assert samples["database_pool_size"] == 1
            assert samples["database_connections_total"] == expected_open
            assert samples["database_connections_checked_out"] == expected_checked_out

        check(0, 0)
        with engine.connect():
            check(1, 1)
            with engine.connect():
                check(2, 2)
        check(1, 0)
    engine.dispose()


def test_non_http_protocols_pass_through_unobserved():
    app = FastAPI()

    @app.websocket("/socket")
    async def socket_route(socket: WebSocket):
        await socket.accept()
        await socket.send_text("ready")
        await socket.close()

    install_metrics(app)
    with TestClient(app) as client:
        with client.websocket_connect("/socket") as socket:
            assert socket.receive_text() == "ready"
        assert not any(s.name == "http_requests_total" for s in scrape(client))


MONITORING = Path(__file__).resolve().parents[2] / "monitoring"
repository_test = pytest.mark.skipif(
    not (MONITORING.parent / "docker-compose.yml").is_file(), reason="requires the repository tree"
)


def config(relative_path):
    return yaml.safe_load((MONITORING / relative_path).read_text())


@repository_test
def test_overlay_targets_internal_compose_services_and_only_publishes_loopback_uis():
    base = config("../docker-compose.yml")["services"]
    overlay = config("docker-compose.monitoring.yml")
    assert "networks" not in overlay
    services = overlay["services"]
    assert not (services.keys() & base.keys())
    assert (
        "GRAFANA_ADMIN_PASSWORD:?"
        in services["grafana"]["environment"]["GF_SECURITY_ADMIN_PASSWORD"]
    )
    for name, service in services.items():
        assert set(service.get("depends_on", ())) <= services.keys() | base.keys()
        if name in ("grafana", "alertmanager", "prometheus"):
            assert all(addr.startswith("127.0.0.1:") for addr in service["ports"])
        else:
            assert "ports" not in service
        for volume in service.get("volumes", ()):
            if volume.startswith("."):
                assert (MONITORING.parent / volume.split(":")[0]).exists()
                assert volume.endswith(":ro")

    prom = config("prometheus.yml")
    jobs = {j["job_name"]: j for j in prom["scrape_configs"]}
    targets = {name: job["static_configs"][0]["targets"] for name, job in jobs.items()}
    assert targets == {
        "aurora-backend": ["backend:8000"],
        "celery": ["flower:5555"],
        "node": ["node-exporter:9100"],
        "postgres": ["postgres-exporter:9187"],
        "redis": ["redis-exporter:9121"],
    }
    assert jobs["aurora-backend"]["metrics_path"] == "/metrics"
    assert jobs["celery"]["metric_relabel_configs"][0]["action"] == "keep"
    assert prom["alerting"]["alertmanagers"][0]["static_configs"][0]["targets"] == [
        "alertmanager:9093"
    ]
    assert config("alertmanager.yml")["receivers"] == [{"name": "local"}]


@repository_test
def test_provisioned_dashboard_and_rule_fixtures_use_configured_names():
    source = config("grafana/provisioning/datasources/prometheus.yml")["datasources"][0]
    assert source["url"] == "http://prometheus:9090"
    dashboard = json.loads((MONITORING / "grafana/dashboards/service.json").read_text())
    assert dashboard["uid"] == "aurora-service"
    panels = dashboard["panels"]
    assert len({p["id"] for p in panels}) == len(panels)
    assert all(p["datasource"]["uid"] == source["uid"] for p in panels)
    expressions = {t["expr"] for p in panels for t in p["targets"]}
    rules = [rule for group in config("alerts.yml")["groups"] for rule in group["rules"]]
    records = {rule["record"] for rule in rules if "record" in rule}
    assert records and records <= expressions
    alerts = {rule["alert"] for rule in rules if "alert" in rule}
    assert {"BackendDown", "BackendNotReady", "NoWorkerHeartbeats", "HighErrorRate"} <= alerts
    fixtures = config("alerts.test.yml")
    assert fixtures["rule_files"] == config("prometheus.yml")["rule_files"]
    for test in fixtures["tests"]:
        assert {case["alertname"] for case in test["alert_rule_test"]} <= alerts
