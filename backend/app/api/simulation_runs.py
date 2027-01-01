"""
Simulation Run API endpoints.
Handles CRUD operations and execution of simulation runs.
"""

import logging
import re
from datetime import datetime
from importlib.util import find_spec
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from kombu.exceptions import OperationalError
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.permissions import check_org_permission, require_org_engineer
from app.core.security import get_current_user
from app.core.storage import get_storage_service
from app.db.session import get_db
from app.models.membership import MemberRole
from app.models.mission import Mission
from app.models.project import Project
from app.models.simulation_run import SimulationRun, SimulationStatus, SimulationType
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.simulation_run import (
    SimulationRunCreate,
    SimulationRunResponse,
    SimulationRunUpdate,
)
from app.sim.export import EXPORT_FORMATS
from app.workers.celery_app import celery_app
from app.workers.tasks import export_results_task, run_monte_carlo_task, run_simulation_task

logger = logging.getLogger(__name__)
ACTIVE = (SimulationStatus.PENDING, SimulationStatus.RUNNING)

router = APIRouter(
    prefix="/organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs",
    tags=["Simulation Runs"],
)


def verify_mission_access(db: Session, org_id: int, project_id: int, mission_id: int) -> Mission:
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

    # Only server-issued task IDs may be polled or revoked.
    parameters = dict(run_data.parameters or {})
    parameters.pop("task_id", None)
    new_run = SimulationRun(
        mission_id=mission_id,
        simulation_type=run_data.simulation_type,
        parameters=parameters,
    )
    db.add(new_run)
    db.flush()
    task_id = f"run-{org_id}-{new_run.id}-{uuid4().hex}"
    new_run.parameters = {**parameters, "task_id": task_id}
    db.commit()

    # Queue Celery task for execution.
    # run_data.simulation_type is the DB-level run kind (single|monte_carlo);
    # the engine-level type (ins_drift, full_fusion, ...) lives in parameters.
    # Never clobber the engine type — default it only if absent.
    config = dict(parameters)
    config.setdefault("simulation_type", "ins_drift")

    try:
        if run_data.simulation_type == SimulationType.MONTE_CARLO:
            num_runs = config.get("num_runs", 100)
            run_monte_carlo_task.apply_async(args=(new_run.id, config, num_runs), task_id=task_id)
        else:
            run_simulation_task.apply_async(args=(new_run.id, config), task_id=task_id)
    except (OperationalError, RedisError) as exc:
        # The row was committed before dispatch so the worker could see it.
        # Only mark undelivered work that has not already started.
        db.query(SimulationRun).filter(
            SimulationRun.id == new_run.id,
            SimulationRun.status == SimulationStatus.PENDING,
        ).update(
            {
                "status": SimulationStatus.FAILED,
                "completed_at": datetime.utcnow(),
                "error_message": "Simulation queue unavailable",
                "parameters": parameters,
            }
        )
        db.commit()
        raise HTTPException(status_code=503, detail="Simulation queue unavailable") from exc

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
    return _run_in_mission(db, org_id, project_id, mission_id, run_id)


def _run_in_mission(
    db: Session, org_id: int, project_id: int, mission_id: int, run_id: int
) -> SimulationRun:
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
    run = _run_in_mission(db, org_id, project_id, mission_id, run_id)

    # Update fields
    update_data = run_data.model_dump(exclude_unset=True)
    if "results_location" in update_data:
        raise HTTPException(status_code=422, detail="Only the worker can set a results location")
    if update_data.get("status") == SimulationStatus.CANCELLED:
        if len(update_data) != 1:
            raise HTTPException(status_code=422, detail="Request cancellation separately")
        _cancel_run(db, run, org_id)
    elif update_data:
        if "status" in update_data and update_data["status"] is None:
            raise HTTPException(status_code=422, detail="Status is required")
        # A late status or progress patch cannot overwrite a terminal state.
        updated = (
            db.query(SimulationRun)
            .filter(
                SimulationRun.id == run.id,
                SimulationRun.status.in_(ACTIVE),
            )
            .update(update_data, synchronize_session=False)
        )
        db.commit()
        if not updated:
            raise HTTPException(status_code=409, detail="Simulation has already finished")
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
    run = _run_in_mission(db, org_id, project_id, mission_id, run_id)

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
    run = get_simulation_run(org_id, project_id, mission_id, run_id, db, current_user)

    result = {
        "run_id": run.id,
        "status": run.status.value,
        "simulation_type": run.simulation_type.value,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }

    # Get Celery task status if available
    task_id = _run_task_id(run, org_id)
    if task_id and run.status != SimulationStatus.CANCELLED:
        try:
            task_result = celery_app.AsyncResult(task_id)
            result["task_status"] = task_result.status
            info = task_result.info
            if isinstance(info, dict):
                result["progress"] = info.get("progress")
                result["percent_complete"] = info.get("percent_complete")
        except RedisError:
            # The database remains authoritative for simulation state and summaries.
            result["task_status"] = "UNAVAILABLE"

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
    membership = check_org_permission(db, current_user, org_id)
    run = _run_in_mission(db, org_id, project_id, mission_id, run_id)

    payload: dict = {
        "run_id": run.id,
        "status": run.status.value,
        "simulation_type": run.simulation_type.value,
        "summary_metrics": run.summary_metrics or {},
        "parameters": run.parameters or {},
        "export_formats": [],
        "can_cancel": run.status in ACTIVE
        and (
            current_user.is_superadmin or membership.role in (MemberRole.ENGINEER, MemberRole.ADMIN)
        ),
    }

    if run.results_location and run.status == SimulationStatus.COMPLETED:
        try:
            payload["results"] = get_storage_service().get_simulation_results(
                run.results_location, simulation_run_id=run.id
            )
            payload["export_formats"] = [
                name for name in EXPORT_FORMATS if name != "hdf5" or find_spec("h5py") is not None
            ]
        except Exception:
            logger.exception("Could not retrieve results for simulation %s", run.id)
            payload["results_error"] = "Stored results are unavailable"
    return payload


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    export_format: str = Field(validation_alias=AliasChoices("export_format", "format"))


@router.post("/{run_id}/export", response_model=dict)
def export_simulation_results(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    body: ExportRequest | None = None,
    export_format: str | None = Query(None, description="json, csv, matlab, hdf5"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Queue an export. Retain the original query parameter for existing clients."""
    run = get_simulation_run(org_id, project_id, mission_id, run_id, db, current_user)
    if run.status != SimulationStatus.COMPLETED or not run.results_location:
        raise HTTPException(status_code=409, detail="Completed simulation results are required")
    if body and export_format is not None and body.export_format != export_format:
        raise HTTPException(status_code=400, detail="Conflicting export formats")
    selected = body.export_format if body else export_format
    if selected is None:
        selected = "json"
    if selected not in EXPORT_FORMATS:
        raise HTTPException(status_code=400, detail="Choose json, csv, matlab or hdf5")
    if selected == "hdf5" and find_spec("h5py") is None:
        raise HTTPException(status_code=503, detail="HDF5 export requires h5py")

    task_id = f"export-{org_id}-{run.id}-{uuid4().hex}"
    try:
        export_results_task.apply_async(args=(run.id, selected), task_id=task_id)
    except (OperationalError, RedisError) as exc:
        raise HTTPException(status_code=503, detail="Export queue unavailable") from exc
    return {
        "message": "Export task queued",
        "task_id": task_id,
        "export_format": selected,
        "run_id": run.id,
    }


def _export_state(org_id: int, run: SimulationRun, task_id: str) -> tuple[str, dict]:
    """Reject IDs of other runs or task types before asking the result backend."""
    if not re.fullmatch(rf"export-{org_id}-{run.id}-[0-9a-f]{{32}}", task_id):
        raise HTTPException(status_code=404, detail="Export not found")
    try:
        task = celery_app.AsyncResult(task_id)
        state = task.status
        result = task.result if state == "SUCCESS" else None
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Export status unavailable") from exc
    if state in {"FAILURE", "REVOKED"}:
        return "failed", {}
    if state != "SUCCESS":
        return "pending", {}
    if (
        not isinstance(result, dict)
        or result.get("status") != "completed"
        or result.get("simulation_run_id") != run.id
        or result.get("format") not in EXPORT_FORMATS
        or not result.get("export_path")
    ):
        return "failed", {}
    return "completed", result


@router.get("/{run_id}/exports/{task_id}")
def get_export_status(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Return only run-scoped progress and public file metadata."""
    run = get_simulation_run(org_id, project_id, mission_id, run_id, db, current_user)
    state, result = _export_state(org_id, run, task_id)
    return {
        "run_id": run.id,
        "task_id": task_id,
        "status": state,
        "export_format": result.get("format"),
        "size_bytes": result.get("size_bytes"),
    }


@router.get("/{run_id}/exports/{task_id}/download", response_class=Response)
def download_export(
    org_id: int,
    project_id: int,
    mission_id: int,
    run_id: int,
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Recheck membership and hierarchy for every download, including after queueing."""
    run = get_simulation_run(org_id, project_id, mission_id, run_id, db, current_user)
    state, result = _export_state(org_id, run, task_id)
    if state != "completed":
        raise HTTPException(status_code=409, detail="Export is not available")
    extension, media_type = EXPORT_FORMATS[result["format"]]
    try:
        contents = get_storage_service().get_simulation_export(
            result["export_path"], run.id, extension
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Export not found") from exc
    except Exception as exc:
        logger.exception("Storage unavailable for simulation %s", run.id)
        raise HTTPException(status_code=503, detail="Export storage unavailable") from exc
    return Response(
        contents,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="simulation-{run.id}.{extension}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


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
    Cancel a pending or running simulation. The database records the outcome first.
    """
    require_org_engineer(db, current_user, org_id)
    run = _run_in_mission(db, org_id, project_id, mission_id, run_id)

    _cancel_run(db, run, org_id)
    return MessageResponse(message="Simulation run cancelled successfully")


def _run_task_id(run: SimulationRun, org_id: int) -> str | None:
    """Only inspect or revoke Celery IDs issued for this organization and run."""
    task_id = (run.parameters or {}).get("task_id")
    if isinstance(task_id, str) and re.fullmatch(rf"run-{org_id}-{run.id}-[a-f0-9]{{32}}", task_id):
        return task_id
    return None


def _cancel_run(db: Session, run: SimulationRun, org_id: int) -> None:
    task_id = _run_task_id(run, org_id)
    cancelled = (
        db.query(SimulationRun)
        .filter(
            SimulationRun.id == run.id,
            SimulationRun.mission_id == run.mission_id,
            SimulationRun.status.in_(ACTIVE),
        )
        .update(
            {"status": SimulationStatus.CANCELLED, "completed_at": datetime.utcnow()},
            synchronize_session=False,
        )
    )
    db.commit()
    if not cancelled:
        raise HTTPException(status_code=409, detail="Simulation has already finished")
    if task_id:
        try:
            # Stop queued deliveries. Running workers check cancellation before
            # publishing and between trials. Never terminate a reused worker process.
            celery_app.control.revoke(task_id, terminate=False)
        except (OperationalError, RedisError):
            logger.warning("Cancellation recorded, broker revocation unavailable for %s", task_id)
