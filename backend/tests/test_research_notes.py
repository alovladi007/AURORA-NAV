"""Project scoping and reproducible notebook evidence without a broker or network."""

import hashlib
import json
import runpy
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, delete, event, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.session import Base, get_db
from app.models import MemberRole, Membership, Organization, Project, User
from app.notebooks import api, snapshot
from app.notebooks.models import ResearchNote

NOTES = "/organizations/1/projects/10/notes"
OTHER = "/organizations/2/projects/12/notes"
POINT = {
    "title": "Near Puerto Rico",
    "text": "Surface context, depth < 100 m?",
    "lat": 18.5,
    "lon": -66.5,
}
SELECTED = {**POINT, "station_id": "41043", "year": 2025, "month": 9, "storm_id": "al152017"}


def headers(user=1):
    return {"Authorization": f"Bearer {create_access_token(user)}"}


@pytest.fixture
def workspace(monkeypatch):
    monkeypatch.delenv("AURORA_HYDROGRAPHY_DIR", raising=False)
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def sqlite_constraints(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(
        engine,
        tables=[
            model.__table__ for model in (User, Organization, Membership, Project, ResearchNote)
        ],
    )
    sessions = sessionmaker(bind=engine)
    with sessions.begin() as db:
        db.add_all(
            User(
                id=i, full_name=f"Member {i}", email=f"user{i}@example.org", password_hash="unused"
            )
            for i in (1, 2, 3, 4)
        )
        db.add_all(Organization(id=i, name=f"Lab {i}", slug=f"lab-{i}") for i in (1, 2))
        db.flush()
        db.add_all(
            [
                Membership(user_id=1, organization_id=1, role=MemberRole.ENGINEER),
                Membership(user_id=2, organization_id=1, role=MemberRole.VIEWER),
                Membership(user_id=3, organization_id=2, role=MemberRole.ENGINEER),
                Membership(user_id=4, organization_id=1, role=MemberRole.ADMIN),
                Project(id=10, organization_id=1, name="One"),
                Project(id=11, organization_id=1, name="Two"),
                Project(id=12, organization_id=2, name="Three"),
            ]
        )

    def get_session():
        with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[get_db] = get_session
    with TestClient(app) as client:
        yield client, sessions
    engine.dispose()


def test_verified_snapshot_is_frozen_and_exportable(workspace, monkeypatch):
    client, sessions = workspace
    response = client.post(NOTES, headers=headers(), json=SELECTED)
    assert response.status_code == 201, response.text
    note = response.json()
    assert note["author_id"] == 1 and note["author_name"] == "Member 1"
    assert datetime.fromisoformat(note["created_at"]).tzinfo == UTC
    assert note["project_id"] == 10 and note["storm_id"] == "AL152017"
    evidence = note["snapshot"]
    assert evidence["version"] == 1
    encoded = json.dumps(
        evidence, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    assert hashlib.sha256(encoded.encode()).hexdigest() == note["snapshot_sha256"]
    assert len(encoded) < 8000
    for source in ("etopo", "woa23", "ndbc", "hurdat2"):
        assert evidence[source]["source_url"].startswith("https://")
        assert len(evidence[source]["sha256"]) == 64
    assert evidence["etopo"]["mean_m"] == -55
    assert list(evidence["etopo"]["source_files"]) == ["ETOPO_2022_v1_15s_N30W075_surface.tif"]
    assert len(evidence["woa23"]["source_files"]) == 4
    assert evidence["woa23"]["temperature_c"] == 28.741
    assert evidence["woa23"]["period"] == "1991-2020" and evidence["woa23"]["month"] == 9
    assert evidence["ndbc"]["mean_wave_m"] == 1.317
    assert evidence["ndbc"]["hours"] == 720
    assert evidence["hurdat2"]["name"] == "Maria"
    assert evidence["hurdat2"]["distance_km"] == 45.99
    assert evidence["hurdat2"]["wind_kt"] == 115 and evidence["hurdat2"]["max_wind_kt"] == 150
    assert any("outside the recorded storm" in msg for msg in evidence["warnings"])
    duplicate = client.post(
        NOTES, headers=headers(4), json={**SELECTED, "title": "Different title"}
    )
    assert duplicate.json()["snapshot_sha256"] == note["snapshot_sha256"]

    # Later user profile edits or archive changes cannot alter the saved evidence.
    with sessions.begin() as db:
        db.get(User, 1).full_name = "Changed display name"
    monkeypatch.setattr(api, "capture", lambda *a: pytest.fail("recomputed stored data"))
    path = f"{NOTES}/{note['id']}"
    for url in (path, f"{path}/export.json"):
        saved = client.get(url, headers=headers(2))
        assert saved.json() == note
        assert "no-store" in saved.headers["cache-control"]
        assert saved.headers["x-content-type-options"] == "nosniff"
    assert saved.headers["content-disposition"].startswith("attachment;")
    assert client.patch(path, headers=headers(), json={}).status_code == 405
    assert client.delete(path, headers=headers()).status_code == 405


def test_permission_boundaries_and_revocation(workspace, monkeypatch):
    client, sessions = workspace
    created = client.post(NOTES, headers=headers(), json=POINT).json()
    assert created["snapshot"]["woa23"]["month"] == 0
    assert created["snapshot"]["ndbc"] is None and created["snapshot"]["hurdat2"] is None
    note_id = created["id"]
    monkeypatch.setattr(api, "capture", lambda *a: pytest.fail("capture before authorization"))
    assert client.post(NOTES, headers=headers(2), json=POINT).status_code == 403
    assert client.post(NOTES, headers=headers(3), json=POINT).status_code == 403
    assert (
        client.post("/organizations/1/projects/12/notes", headers=headers(), json=POINT).status_code
        == 404
    )
    assert client.get(f"{OTHER}/{note_id}", headers=headers(3)).status_code == 404
    assert (
        client.get(
            f"/organizations/1/projects/11/notes/{note_id}/export.json", headers=headers()
        ).status_code
        == 404
    )
    assert client.get(NOTES, headers=headers(2)).json()["can_create"] is False
    with sessions.begin() as db:
        db.execute(delete(Membership).where(Membership.user_id == 2))
    for suffix in ("", "/export.json", f"/{note_id}", f"/{note_id}/export.json"):
        assert client.get(NOTES + suffix).status_code in (401, 403)
        for user_id in (2, 3):
            assert client.get(NOTES + suffix, headers=headers(user_id)).status_code == 403


def test_paged_export_and_deletion_rules(workspace):
    client, sessions = workspace
    for index in range(3):
        assert (
            client.post(
                NOTES, headers=headers(), json={**POINT, "title": f"Entry {index}"}
            ).status_code
            == 201
        )
    query = "?skip=1&limit=1"
    page = client.get(NOTES + query, headers=headers(4)).json()
    assert page["can_create"] and page["total"] == 3
    assert len(page["items"]) == 1 and page["items"][0]["title"] == "Entry 1"
    downloaded = client.get(NOTES + "/export.json" + query, headers=headers(4))
    assert downloaded.json() == page
    assert "attachment" in downloaded.headers["content-disposition"]
    assert client.get(NOTES + "/export.json?limit=51", headers=headers()).status_code == 422
    assert client.get(NOTES + "?skip=-1", headers=headers()).status_code == 422
    with sessions.begin() as db:
        db.execute(delete(User).where(User.id == 1))
    retained = client.get(NOTES, headers=headers(2)).json()["items"][0]
    assert retained["author_id"] is None and retained["author_name"] == "Member 1"
    with sessions.begin() as db:
        db.execute(delete(Project).where(Project.id == 10))
        assert db.query(ResearchNote).count() == 0


def test_unknown_selectors_and_unavailable_sources_are_distinct(workspace, monkeypatch):
    client, sessions = workspace
    for invalid in ({"station_id": "99999"}, {"year": 1970}, {"storm_id": "AL992025"}):
        response = client.post(NOTES, json={**SELECTED, **invalid}, headers=headers())
        assert response.status_code == 404

    def broken():
        raise snapshot.atlas.Unavailable("internal diagnostic")

    monkeypatch.setattr(snapshot.atlas, "current_release", broken)
    failed = client.post(NOTES, headers=headers(), json=POINT)
    assert failed.status_code == 503 and "internal" not in failed.text
    with sessions() as db:
        assert db.query(ResearchNote).count() == 0


def test_no_coverage_is_explicit_and_corruption_fails_closed(workspace):
    client, sessions = workspace
    response = client.post(NOTES, headers=headers(), json={**POINT, "lat": 88, "lon": 150})
    assert response.status_code == 201
    note = response.json()
    assert note["snapshot"]["woa23"] is None
    assert note["snapshot"]["warnings"]
    with sessions.begin() as db:
        row = db.get(ResearchNote, note["id"])
        row.snapshot = {**row.snapshot, "warnings": ["changed"]}
    assert client.get(f"{NOTES}/{note['id']}/export.json", headers=headers()).status_code == 503


@pytest.mark.parametrize(
    "values",
    [
        {"title": "  "},
        {"title": "x" * 161},
        {"text": "n" * 4001},
        {"text": "\x00"},
        {"text": "<img src=x>"},
        {"title": "<script>alert(0)</script>"},
        {"lat": True},
        {"lon": float("inf")},
        {"lon": -181},
        {"lat": 91},
        {"year": 2020},
        {"station_id": "41043"},
        {"station_id": "../01", "year": 2025, "month": 9},
        {"storm_id": "https://example.org"},
        {"source_url": "file:///tmp/note"},
        {"author_id": 99},
        {"snapshot": {}},
        {"project_id": 11},
    ],
)
def test_invalid_input(values):
    with pytest.raises(ValidationError):
        api.NoteInput.model_validate({**POINT, **values})


def test_migration_single_table_roundtrip():
    migration = runpy.run_path(
        str(Path(__file__).parents[1] / "alembic/versions/20261231_research_notes.py")
    )
    assert migration["down_revision"] == "enum_labels_20261230"
    engine = create_engine("sqlite://")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        migration["upgrade"]()
        db = inspect(connection)
        assert db.has_table("research_notes")
        assert db.get_indexes("research_notes")[0]["column_names"] == ["project_id", "id"]
        assert {v["referred_table"] for v in db.get_foreign_keys("research_notes")} == {
            "users",
            "projects",
        }
        migration["downgrade"]()
        assert not inspect(connection).has_table("research_notes")
    engine.dispose()
