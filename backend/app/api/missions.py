"""
Mission API endpoints.
Handles CRUD operations for missions within projects.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.permissions import check_org_permission, require_org_engineer
from app.db.session import get_db
from app.models.user import User
from app.models.project import Project
from app.models.mission import Mission
from app.models.simulation_run import SimulationRun
from app.schemas.mission import MissionCreate, MissionUpdate, MissionResponse, MissionWithStats
from app.schemas.common import MessageResponse

router = APIRouter(
    prefix="/organizations/{org_id}/projects/{project_id}/missions",
    tags=["Missions"]
)


def verify_project_access(db: Session, org_id: int, project_id: int) -> Project:
    """Verify that project exists and belongs to organization."""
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
    return project


@router.post("", response_model=MissionResponse, status_code=status.HTTP_201_CREATED)
def create_mission(
    org_id: int,
    project_id: int,
    mission_data: MissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Mission:
    """
    Create a new mission within a project.

    Requires ENGINEER or ADMIN role.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)
    verify_project_access(db, org_id, project_id)

    # Create mission
    new_mission = Mission(
        project_id=project_id,
        name=mission_data.name,
        description=mission_data.description,
        vehicle_model=mission_data.vehicle_model,
        environment_config=mission_data.environment_config,
        sensor_config=mission_data.sensor_config,
        waypoints=mission_data.waypoints,
        mission_duration_estimate_s=mission_data.mission_duration_estimate_s,
    )
    db.add(new_mission)
    db.commit()
    db.refresh(new_mission)

    return new_mission


@router.get("", response_model=list[MissionWithStats])
def list_missions(
    org_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[MissionWithStats]:
    """List all missions in a project."""
    # Check permission
    check_org_permission(db, current_user, org_id)
    verify_project_access(db, org_id, project_id)

    missions = (
        db.query(Mission)
        .filter(Mission.project_id == project_id)
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Add statistics
    result = []
    for mission in missions:
        run_count = (
            db.query(func.count(SimulationRun.id))
            .filter(SimulationRun.mission_id == mission.id)
            .scalar()
        )
        latest_run = (
            db.query(SimulationRun)
            .filter(SimulationRun.mission_id == mission.id)
            .order_by(SimulationRun.created_at.desc())
            .first()
        )

        result.append(
            MissionWithStats(
                **mission.__dict__,
                simulation_run_count=run_count or 0,
                latest_run_status=latest_run.status.value if latest_run else None,
            )
        )

    return result


@router.get("/{mission_id}", response_model=MissionWithStats)
def get_mission(
    org_id: int,
    project_id: int,
    mission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MissionWithStats:
    """Get mission details."""
    # Check permission
    check_org_permission(db, current_user, org_id)
    verify_project_access(db, org_id, project_id)

    mission = (
        db.query(Mission)
        .filter(Mission.id == mission_id, Mission.project_id == project_id)
        .first()
    )
    if not mission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission not found",
        )

    # Add statistics
    run_count = (
        db.query(func.count(SimulationRun.id))
        .filter(SimulationRun.mission_id == mission.id)
        .scalar()
    )
    latest_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.mission_id == mission.id)
        .order_by(SimulationRun.created_at.desc())
        .first()
    )

    return MissionWithStats(
        **mission.__dict__,
        simulation_run_count=run_count or 0,
        latest_run_status=latest_run.status.value if latest_run else None,
    )


@router.patch("/{mission_id}", response_model=MissionResponse)
def update_mission(
    org_id: int,
    project_id: int,
    mission_id: int,
    mission_data: MissionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Mission:
    """
    Update mission details.

    Requires ENGINEER or ADMIN role.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)
    verify_project_access(db, org_id, project_id)

    mission = (
        db.query(Mission)
        .filter(Mission.id == mission_id, Mission.project_id == project_id)
        .first()
    )
    if not mission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission not found",
        )

    # Update fields
    update_data = mission_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(mission, field, value)

    db.commit()
    db.refresh(mission)

    return mission


@router.delete("/{mission_id}", response_model=MessageResponse)
def delete_mission(
    org_id: int,
    project_id: int,
    mission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Delete a mission.

    Requires ENGINEER or ADMIN role. Cascades to all simulation runs.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)
    verify_project_access(db, org_id, project_id)

    mission = (
        db.query(Mission)
        .filter(Mission.id == mission_id, Mission.project_id == project_id)
        .first()
    )
    if not mission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission not found",
        )

    db.delete(mission)
    db.commit()

    return MessageResponse(message="Mission deleted successfully")
