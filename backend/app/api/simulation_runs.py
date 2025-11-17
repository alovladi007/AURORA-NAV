"""
Simulation Run API endpoints.
Handles CRUD operations and execution of simulation runs.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.permissions import check_org_permission, require_org_engineer
from app.db.session import get_db
from app.models.user import User
from app.models.project import Project
from app.models.mission import Mission
from app.models.simulation_run import SimulationRun
from app.schemas.simulation_run import (
    SimulationRunCreate,
    SimulationRunUpdate,
    SimulationRunResponse,
)
from app.schemas.common import MessageResponse

router = APIRouter(
    prefix="/organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs",
    tags=["Simulation Runs"]
)


def verify_mission_access(
    db: Session, org_id: int, project_id: int, mission_id: int
) -> Mission:
    """Verify that mission exists and belongs to project and organization."""
    mission = (
        db.query(Mission)
        .join(Project)
        .filter(
            Mission.id == mission_id,
            Mission.project_id == project_id,
            Project.organization_id == org_id,
        )
        .first()
    )
    if not mission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mission not found",
        )
    return mission


@router.post("", response_model=SimulationRunResponse, status_code=status.HTTP_201_CREATED)
def create_simulation_run(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_data: SimulationRunCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationRun:
    """
    Create and queue a new simulation run.

    Requires ENGINEER or ADMIN role.
    The simulation will be queued and executed asynchronously.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)
    verify_mission_access(db, org_id, project_id, mission_id)

    # Create simulation run
    new_run = SimulationRun(
        mission_id=mission_id,
        simulation_type=run_data.simulation_type,
        parameters=run_data.parameters,
    )
    db.add(new_run)
    db.commit()
    db.refresh(new_run)

    # TODO: Queue Celery task for execution

    return new_run


@router.get("", response_model=list[SimulationRunResponse])
def list_simulation_runs(
    org_id: int,
    project_id: int,
    mission_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[SimulationRun]:
    """List all simulation runs for a mission."""
    # Check permission
    check_org_permission(db, current_user, org_id)
    verify_mission_access(db, org_id, project_id, mission_id)

    runs = (
        db.query(SimulationRun)
        .filter(SimulationRun.mission_id == mission_id)
        .order_by(SimulationRun.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return runs


@router.get("/{run_id}", response_model=SimulationRunResponse)
def get_simulation_run(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationRun:
    """Get simulation run details."""
    # Check permission
    check_org_permission(db, current_user, org_id)
    verify_mission_access(db, org_id, project_id, mission_id)

    run = (
        db.query(SimulationRun)
        .filter(SimulationRun.id == run_id, SimulationRun.mission_id == mission_id)
        .first()
    )
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simulation run not found",
        )

    return run


@router.patch("/{run_id}", response_model=SimulationRunResponse)
def update_simulation_run(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    run_data: SimulationRunUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulationRun:
    """
    Update simulation run status and results.

    Typically used by the simulation engine to update progress.
    Requires ENGINEER or ADMIN role.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)
    verify_mission_access(db, org_id, project_id, mission_id)

    run = (
        db.query(SimulationRun)
        .filter(SimulationRun.id == run_id, SimulationRun.mission_id == mission_id)
        .first()
    )
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simulation run not found",
        )

    # Update fields
    update_data = run_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(run, field, value)

    db.commit()
    db.refresh(run)

    return run


@router.delete("/{run_id}", response_model=MessageResponse)
def delete_simulation_run(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Delete a simulation run.

    Requires ENGINEER or ADMIN role.
    """
    # Check permission
    require_org_engineer(db, current_user, org_id)
    verify_mission_access(db, org_id, project_id, mission_id)

    run = (
        db.query(SimulationRun)
        .filter(SimulationRun.id == run_id, SimulationRun.mission_id == mission_id)
        .first()
    )
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simulation run not found",
        )

    db.delete(run)
    db.commit()

    return MessageResponse(message="Simulation run deleted successfully")
