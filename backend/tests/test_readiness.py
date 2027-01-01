"""Separate HTTP liveness, API dependencies, and job workers."""

import asyncio
import os
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Enum, inspect

from app.core import health
from app.db.session import Base, SessionLocal, engine
from app.main import app
from app.models import AuditAction, AuditLog


def test_liveness_skips_dependencies(monkeypatch):
    probe = AsyncMock(side_effect=RuntimeError("SECRETS"))
    monkeypatch.setattr(health, "dependency_status", probe)
    with TestClient(app) as client:
        response = client.get("/live")
        assert response.json() == {"status": "alive"}
    probe.assert_not_called()


@pytest.mark.parametrize("database,broker", [(True, True), (False, True), (True, False)])
def test_readiness_checks_dependencies_independently(monkeypatch, database, broker):
    worker = Mock(return_value=False)
    monkeypatch.setattr(health, "workers_online", worker)
    monkeypatch.setattr(health, "check_database", AsyncMock(return_value=database))
    monkeypatch.setattr(health, "check_redis", AsyncMock(return_value=broker))
    with TestClient(app) as client:
        response = client.get("/ready")
        assert response.status_code == (200 if database and broker else 503)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["checks"]["database"] == ("healthy" if database else "unhealthy")
        assert response.json()["checks"]["redis"] == ("healthy" if broker else "unhealthy")
        worker.assert_not_called()
        diagnostic = client.get("/health")
        assert diagnostic.json()["status"] == "degraded"
        assert worker.called == broker


def test_timeout_and_errors_are_sanitized(monkeypatch):
    async def delayed():
        await asyncio.sleep(10)
        return True

    monkeypatch.setattr(health, "PROBE_SECONDS", 0.02)
    monkeypatch.setattr(health, "check_database", delayed)
    monkeypatch.setattr(health, "check_redis", AsyncMock(side_effect=RuntimeError("SECRETS")))
    with TestClient(app) as client:
        for endpoint in ("/ready", "/health"):
            response = client.get(endpoint)
            assert response.json()["checks"]["database"] == "unhealthy"
            assert response.json()["checks"]["redis"] == "unhealthy"
            assert "SECRETS" not in response.text


@pytest.mark.skipif(os.getenv("AURORA_TEST_SERVICES") != "1", reason="Requires migrated test services")
def test_real_dependencies_and_enum_contract():
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
    schema = inspect(engine)
    for table in Base.metadata.sorted_tables:
        cols = {col["name"]: col for col in schema.get_columns(table.name)}
        for col in table.columns:
            assert col.name in cols
            if isinstance(col.type, Enum):
                assert set(col.type.enums) <= set(cols[col.name]["type"].enums)
    with SessionLocal() as session:
        log = AuditLog(action=AuditAction.LOGIN)
        session.add(log)
        session.flush()
        session.refresh(log)
        assert log.action == AuditAction.LOGIN
        session.rollback()
