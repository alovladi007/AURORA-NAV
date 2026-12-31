"""Authenticated research notes for a single organization and project."""

import re
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.permissions import check_org_permission, require_org_engineer
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.membership import MemberRole
from app.models.project import Project
from app.models.user import User

from .models import ResearchNote
from .snapshot import Digest, Selection, Snapshot, capture, digest

PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
INVALID_TEXT = re.compile(r"</?[A-Za-z]|<!|<\?|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
Identifier = Annotated[int, Path(ge=1, le=2147483647)]
Database = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(get_current_user)]


def _private(response: Response) -> None:
    response.headers.update(PRIVATE)


router = APIRouter(
    prefix="/organizations/{org_id}/projects/{project_id}/notes",
    tags=["Research notebooks"],
    dependencies=[Depends(_private)],
)


class NoteInput(Selection):
    title: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=4000)

    @field_validator("title", "text")
    @classmethod
    def plain_text(cls, value: str) -> str:
        value = value.strip()
        if not value or INVALID_TEXT.search(value):
            raise ValueError("Use nonempty plain text without HTML tags or control characters")
        return value


class Note(NoteInput):
    id: int
    project_id: int
    author_id: int | None
    author_name: str
    created_at: datetime
    snapshot: Snapshot
    snapshot_sha256: Digest

    @field_validator("created_at")
    @classmethod
    def timestamp_utc(cls, value: datetime) -> datetime:
        # SQLite returns the UTC value without timezone information.
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


class NotePage(BaseModel):
    items: list[Note]
    total: int
    skip: int
    limit: int
    can_create: bool


def _access(db: Session, user: User, org_id: int, project_id: int, *, write=False) -> bool:
    authorize = require_org_engineer if write else check_org_permission
    membership = authorize(db, user, org_id)
    project = (
        db.query(Project.id)
        .filter(Project.id == project_id, Project.organization_id == org_id)
        .first()
    )
    if not project:
        raise HTTPException(404, "Project not found")
    return user.is_superadmin or membership.role in (MemberRole.ADMIN, MemberRole.ENGINEER)


def _view(row: ResearchNote) -> Note:
    # Never refresh evidence from a newer archive during a read or export.
    try:
        if digest(row.snapshot) != row.snapshot_sha256:
            raise ValueError("Snapshot digest mismatch")
        evidence = Snapshot.model_validate(row.snapshot)
        return Note(
            id=row.id,
            project_id=row.project_id,
            author_id=row.author_id,
            author_name=row.author_name,
            created_at=row.created_at,
            title=row.title,
            text=row.text,
            snapshot=evidence,
            snapshot_sha256=row.snapshot_sha256,
            **evidence.selection.model_dump(),
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(503, "Stored notebook evidence failed validation") from exc


@router.post("", status_code=201)
def create_note(
    org_id: Identifier, project_id: Identifier, note: NoteInput, db: Database, current_user: Actor
) -> Note:
    """Save one plain-text note and its verified source evidence."""
    _access(db, current_user, org_id, project_id, write=True)
    point = Selection.model_validate(note.model_dump(exclude={"title", "text"}))
    snapshot = capture(point).model_dump(mode="json")
    author = current_user.full_name.strip()
    if not author or INVALID_TEXT.search(author):
        author = f"Contributor {current_user.id}"
    row = ResearchNote(
        project_id=project_id,
        author_id=current_user.id,
        author_name=author,
        title=note.title,
        text=note.text,
        snapshot=snapshot,
        snapshot_sha256=digest(snapshot),
    )
    db.add(row)
    db.flush()
    saved = _view(row)
    db.commit()
    return saved


@router.get("")
def list_notes(
    org_id: Identifier,
    project_id: Identifier,
    db: Database,
    current_user: Actor,
    skip: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(20, ge=1, le=50),
) -> NotePage:
    """Read one bounded page, newest first."""
    can_create = _access(db, current_user, org_id, project_id)
    notes = db.query(ResearchNote).filter(ResearchNote.project_id == project_id)
    total = notes.with_entities(func.count(ResearchNote.id)).scalar()
    rows = notes.order_by(ResearchNote.id.desc()).offset(skip).limit(limit).all()
    return NotePage(
        items=[_view(row) for row in rows],
        total=total,
        skip=skip,
        limit=limit,
        can_create=can_create,
    )


def _attachment(model: Note | NotePage, filename: str) -> JSONResponse:
    return JSONResponse(
        model.model_dump(mode="json"),
        headers={**PRIVATE, "Content-Disposition": f'attachment; filename="{filename}.json"'},
    )


@router.get("/export.json")
def export_page(
    project_id: Identifier, page: Annotated[NotePage, Depends(list_notes)]
) -> JSONResponse:
    """Download the same bounded, authenticated page as JSON."""
    return _attachment(page, f"geoantilles-project-{project_id}-notes-{page.skip}")


@router.get("/{note_id}")
def get_note(
    org_id: Identifier,
    project_id: Identifier,
    note_id: Identifier,
    db: Database,
    current_user: Actor,
) -> Note:
    """Read a historical snapshot from this project only."""
    _access(db, current_user, org_id, project_id)
    row = (
        db.query(ResearchNote)
        .filter(ResearchNote.project_id == project_id, ResearchNote.id == note_id)
        .first()
    )
    if not row:
        raise HTTPException(404, "Note not found")
    return _view(row)


@router.get("/{note_id}/export.json")
def export_note(note: Annotated[Note, Depends(get_note)]) -> JSONResponse:
    """Download one note with its frozen source values and checksums."""
    return _attachment(note, f"geoantilles-project-{note.project_id}-note-{note.id}")
