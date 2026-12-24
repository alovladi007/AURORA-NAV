"""
Project API endpoints.
Handles CRUD operations for projects within organizations.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.permissions import check_org_permission, require_org_engineer
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.mission import Mission
from app.models.project import Project
from app.models.simulation_run import SimulationRun
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate, ProjectWithStats

router = APIRouter(prefix="/organizations/{org_id}/projects", tags=["Projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    org_id: int,
    project_data: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Project:
    """
    Create a new project within an organization.

    Requires ENGINEER or ADMIN role.
    """
    # Check permission (engineer or admin)
    require_org_engineer(db, current_user, org_id)

    # Create project
    new_project = Project(
        organization_id=org_id,
        name=project_data.name,
        description=project_data.description,
        created_by=current_user.id,
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    return new_project


@router.get("", response_model=list[ProjectWithStats])
def list_projects(
    org_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[ProjectWithStats]:
    """List all projects in an organization."""
    # Check permission
    check_org_permission(db, current_user, org_id)

    projects = (
        db.query(Project)
        .filter(Project.organization_id == org_id)
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Add statistics
    result = []
    for project in projects:
        mission_count = db.query(func.count(Mission.id)).filter(Mission.project_id == project.id).scalar()
        simulation_count = (
            db.query(func.count(SimulationRun.id))
            .join(Mission)
            .filter(Mission.project_id == project.id)
            .scalar()
        )

        result.append(
            ProjectWithStats(
                **project.__dict__,
                mission_count=mission_count or 0,
                simulation_count=simulation_count or 0,
            )
        )

    return result


@router.get("/{project_id}", response_model=ProjectWithStats)
def get_project(
    org_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectWithStats:
    """Get project details."""
    # Check permission
    check_org_permission(db, current_user, org_id)

    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.organization_id == org_id)
        .first()
    )
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # Add statistics
    mission_count = db.query(func.count(Mission.id)).filter(Mission.project_id == project.id).scalar()
    simulation_count = (
        db.query(func.count(SimulationRun.id))
        .join(Mission)
        .filter(Mission.project_id == project.id)
        .scalar()
    )

    return ProjectWithStats(
        **project.__dict__,
        mission_count=mission_count or 0,
        simulation_count=simulation_count or 0,
    )


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    org_id: int,
    project_id: int,
    project_data: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Project:
    """
    Update project details.

    Requires ENGINEER or ADMIN role.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)

    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.organization_id == org_id)
        .first()
    )
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # Update fields
    update_data = project_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(project, field, value)

    db.commit()
    db.refresh(project)

    return project


@router.delete("/{project_id}", response_model=MessageResponse)
def delete_project(
    org_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Delete a project.

    Requires ENGINEER or ADMIN role. Cascades to all missions and simulation runs.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)

    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.organization_id == org_id)
        .first()
    )
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    db.delete(project)
    db.commit()

    return MessageResponse(message="Project deleted successfully")
