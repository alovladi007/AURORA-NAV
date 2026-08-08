"""
Simulation Run API endpoints.
Handles CRUD operations and execution of simulation runs.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.core.security import get_current_user
from app.core.permissions import check_org_permission, require_org_engineer
from app.db.session import get_db
from app.models.user import User
from app.models.project import Project
from app.models.mission import Mission
from app.models.simulation_run import SimulationRun, SimulationType
from app.schemas.simulation_run import (
    SimulationRunCreate,
    SimulationRunUpdate,
    SimulationRunResponse,
)
from app.schemas.common import MessageResponse
from app.workers.tasks import run_simulation_task, run_monte_carlo_task, export_results_task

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

    # Queue Celery task for execution.
    # run_data.simulation_type is the DB-level run kind (single|monte_carlo);
    # the engine-level type (ins_drift, full_fusion, ...) lives in parameters.
    # Never clobber the engine type — default it only if absent.
    config = dict(run_data.parameters or {})
    config.setdefault("simulation_type", "ins_drift")

    if run_data.simulation_type == SimulationType.MONTE_CARLO:
        # Queue Monte Carlo simulation
        num_runs = config.get("num_runs", 100)
        task = run_monte_carlo_task.delay(new_run.id, config, num_runs)
    else:
        # Queue single simulation
        task = run_simulation_task.delay(new_run.id, config)

    # Store task ID for status tracking
    new_run.parameters = {**(new_run.parameters or {}), "task_id": task.id}
    db.commit()
    db.refresh(new_run)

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


@router.get("/{run_id}/status", response_model=dict)
def get_simulation_status(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    Get detailed status of a simulation run including Celery task progress.

    Returns current status, progress percentage, and any available metrics.
    """
    from celery.result import AsyncResult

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

    result = {
        "run_id": run.id,
        "status": run.status.value,
        "simulation_type": run.simulation_type.value,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }

    # Get Celery task status if available
    task_id = run.parameters.get("task_id") if run.parameters else None
    if task_id:
        task_result = AsyncResult(task_id)
        result["task_status"] = task_result.status
        if task_result.info and isinstance(task_result.info, dict):
            result["progress"] = task_result.info.get("progress")
            result["percent_complete"] = task_result.info.get("percent_complete")

    # Include summary metrics if available
    if run.summary_metrics:
        result["summary_metrics"] = run.summary_metrics

    # Include error message if failed
    if run.error_message:
        result["error_message"] = run.error_message

    return result


@router.get("/{run_id}/results", response_model=dict)
def get_simulation_results(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    Get the full results payload for a completed simulation run.

    Loads the stored results JSON (trajectories, errors, etc.) so the frontend
    can render visualizations. Falls back to summary_metrics if the full
    results file is unavailable.
    """
    import json
    import os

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

    payload: dict = {
        "run_id": run.id,
        "status": run.status.value,
        "simulation_type": run.simulation_type.value,
        "summary_metrics": run.summary_metrics or {},
        "parameters": run.parameters or {},
    }

    # Attempt to load full results from storage
    if run.results_location:
        try:
            if os.path.exists(run.results_location):
                with open(run.results_location, "r") as f:
                    payload["results"] = json.load(f)
            else:
                # Try storage service (handles cloud backends)
                from app.core.storage import get_storage_service

                storage = get_storage_service()
                key = os.path.basename(run.results_location)
                data = storage.download(f"results/{key}")
                payload["results"] = json.loads(data)
        except Exception as e:  # noqa: BLE001 - degrade gracefully
            payload["results_error"] = f"Could not load full results: {str(e)}"

    return payload


@router.post("/{run_id}/export", response_model=dict)
def export_simulation_results(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    export_format: str = Query("json", description="Export format: json, csv, matlab, hdf5"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    Export simulation results to specified format.

    Queues an export task and returns the task ID for tracking.
    """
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

    if not run.results_location:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No results available for export. Simulation may not be complete.",
        )

    # Validate export format
    valid_formats = ["json", "csv", "matlab", "hdf5"]
    if export_format not in valid_formats:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid export format. Choose from: {valid_formats}",
        )

    # Queue export task
    task = export_results_task.delay(run.id, export_format)

    return {
        "message": "Export task queued",
        "task_id": task.id,
        "export_format": export_format,
        "run_id": run.id,
    }


@router.post("/{run_id}/cancel", response_model=MessageResponse)
def cancel_simulation_run(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Cancel a running simulation.

    Terminates the Celery task and updates status to CANCELLED.
    """
    from celery.result import AsyncResult
    from app.models.simulation_run import SimulationStatus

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

    if run.status not in [SimulationStatus.PENDING, SimulationStatus.RUNNING]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel simulation with status: {run.status.value}",
        )

    # Revoke Celery task if exists
    task_id = run.parameters.get("task_id") if run.parameters else None
    if task_id:
        from app.workers.celery_app import celery_app
        celery_app.control.revoke(task_id, terminate=True)

    # Update status
    run.status = SimulationStatus.CANCELLED
    db.commit()

    return MessageResponse(message="Simulation run cancelled successfully")
