"""
Celery background tasks for AURORA-NAV.

Provides asynchronous task execution for:
- Navigation simulations
- Monte Carlo analysis
- ML model training
- Result export
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any, Dict, Optional

from celery import shared_task
from sqlalchemy.orm import Session

from app.core.storage import get_storage_service
from app.db.session import SessionLocal
from app.models.simulation_run import SimulationRun, SimulationStatus
from app.sim.export import EXPORT_FORMATS, json_values, render_export
from app.sim.monte_carlo import MonteCarloConfig, MonteCarloSimulator
from app.sim.runner import run_simulation

logger = logging.getLogger(__name__)


def get_db() -> Session:
    """Get database session for background tasks."""
    return SessionLocal()


def _transition(run_id: int, expected: tuple[SimulationStatus, ...], **fields) -> bool:
    """Only one terminal transition can win, including cancellation during upload."""
    with get_db() as db:
        changed = (
            db.query(SimulationRun)
            .filter(SimulationRun.id == run_id, SimulationRun.status.in_(expected))
            .update(fields, synchronize_session=False)
        )
        db.commit()
        return changed == 1


def _run_status(run_id: int) -> SimulationStatus | None:
    # Keep numerical work and storage I/O outside database transactions. A fresh
    # query also observes cancellation from another API process between trials.
    with get_db() as db:
        return db.query(SimulationRun.status).filter(SimulationRun.id == run_id).scalar()


def _existing_state(run_id: int) -> dict:
    status = _run_status(run_id)
    if status is None:
        return {"error": "Simulation run not found", "simulation_run_id": run_id}
    return {"status": status.value, "simulation_run_id": run_id}


class _RunStopped(Exception):
    """Internal control flow for a cancelled or removed Monte Carlo batch."""


def _execute_run(task, run_id: int, compute: Callable[[], tuple[dict, dict]]) -> dict:
    """Coordinate single and Monte Carlo jobs using the same status and storage rules."""
    running = (SimulationStatus.RUNNING,)
    allowed = (SimulationStatus.PENDING,)
    if task.request.retries or (task.request.delivery_info or {}).get("redelivered"):
        allowed += running
    started = datetime.utcnow()
    try:
        if not _transition(
            run_id,
            allowed,
            status=SimulationStatus.RUNNING,
            started_at=started,
            completed_at=None,
            error_message=None,
        ):
            return _existing_state(run_id)
        task.update_state(
            state="RUNNING",
            meta={"simulation_run_id": run_id, "started_at": started.isoformat()},
        )
        results, summary = compute()
        if _run_status(run_id) != SimulationStatus.RUNNING:
            return _existing_state(run_id)

        storage = get_storage_service()
        summary = json_values(summary)
        key = storage.store_simulation_results(simulation_run_id=run_id, results=results)
        if not _transition(
            run_id,
            running,
            status=SimulationStatus.COMPLETED,
            completed_at=datetime.utcnow(),
            results_location=key,
            summary_metrics=summary,
        ):
            # This unique object lost a race to cancellation, deletion or another
            # delivery. Never remove a different worker's successful artifact.
            if not storage.delete_file(key):
                logger.warning("Unable to remove unpublished result for run %s", run_id)
            return _existing_state(run_id)
        return {
            "status": "completed",
            "simulation_run_id": run_id,
            "results_location": key,
            "summary_metrics": summary,
        }

    except _RunStopped:
        return _existing_state(run_id)
    except Exception as exc:
        logger.exception("Simulation %s failed", run_id)
        if _run_status(run_id) not in (SimulationStatus.PENDING, SimulationStatus.RUNNING):
            return _existing_state(run_id)
        if not isinstance(exc, ValueError) and task.request.retries < task.max_retries:
            raise task.retry(exc=exc)
        if not _transition(
            run_id,
            (SimulationStatus.PENDING, SimulationStatus.RUNNING),
            status=SimulationStatus.FAILED,
            completed_at=datetime.utcnow(),
            error_message="Simulation failed. Consult the worker logs.",
        ):
            return _existing_state(run_id)
        raise


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def run_simulation_task(self, simulation_run_id: int, config: Dict[str, Any]) -> Dict[str, Any]:
    """Execute one simulation and publish it only if the run remains active."""

    def compute():
        results = run_simulation(config)
        if results.get("error"):
            raise ValueError(results["error"])
        return results, _extract_summary_metrics(results)

    return _execute_run(self, simulation_run_id, compute)


@shared_task(bind=True, max_retries=2, default_retry_delay=120)
def run_monte_carlo_task(
    self,
    simulation_run_id: int,
    config: Dict[str, Any],
    num_runs: int | None = None,
) -> Dict[str, Any]:
    """Run the validated sequential batch, checking cancellation between trials."""

    def progress(completed: int, total: int) -> None:
        if _run_status(simulation_run_id) != SimulationStatus.RUNNING:
            raise _RunStopped
        self.update_state(
            state="RUNNING",
            meta={
                "simulation_run_id": simulation_run_id,
                "progress": f"{completed}/{total}",
                "percent_complete": round(completed / total * 100, 1),
            },
        )

    def compute():
        parameters = dict(config)
        if num_runs is not None:
            if parameters.get("num_runs", num_runs) != num_runs:
                raise ValueError("Conflicting Monte Carlo run counts")
            parameters["num_runs"] = num_runs
        batch = MonteCarloConfig.from_request(parameters, queued=True)
        simulator = MonteCarloSimulator(batch)
        simulator.base_config = parameters
        results = simulator.run_analysis(progress_callback=progress)
        return results, {
            "num_runs": results["n_runs"],
            "cep_50": results["cep_50"],
            "cep_95": results["cep_95"],
            "mean_final_error": results["mean_final_error"],
            "std_final_error": results["std_final_error"],
        }

    return _execute_run(self, simulation_run_id, compute)


@shared_task(bind=True)
def train_ml_model_task(
    self,
    model_type: str,
    training_config: Dict[str, Any],
    user_id: int,
    org_id: int,
) -> Dict[str, Any]:
    """Use the same synthetic training adapters as synchronous API jobs."""
    from app.ml.training import new_training_id, train_and_store

    # Direct invocations and older queue clients may use Celery's default UUID.
    training_id = self.request.id
    if not training_id or not training_id.startswith("train-"):
        training_id = new_training_id(user_id, org_id)

    def update(phase: str) -> None:
        self.update_state(state="TRAINING", meta={"model_type": model_type, "phase": phase})

    # Exceptions must reach Celery so a failed training job never reports SUCCESS.
    return train_and_store(model_type, training_config, user_id, org_id, training_id, update)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def export_results_task(
    self, simulation_run_id: int, export_format: str, options: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Read only this run's stored JSON, then publish one private artifact."""
    if export_format not in EXPORT_FORMATS:
        raise ValueError("Unsupported export format")

    db = get_db()
    try:
        run = db.get(SimulationRun, simulation_run_id)
        if not run or run.status != SimulationStatus.COMPLETED or not run.results_location:
            raise ValueError("Completed simulation results are required")
        location = run.results_location
    finally:
        db.close()

    storage = get_storage_service()
    try:
        results = storage.get_simulation_results(location, simulation_run_id=simulation_run_id)
        contents = render_export(results, export_format)
        extension, _ = EXPORT_FORMATS[export_format]
        key = storage.store_export("simulation", simulation_run_id, contents, extension)
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise self.retry(exc=exc)

    return {
        "status": "completed",
        "export_path": key,
        "format": export_format,
        "simulation_run_id": simulation_run_id,
        "size_bytes": len(contents),
    }


def _extract_summary_metrics(results: Dict[str, Any]) -> Dict[str, Any]:
    """Extract key metrics from simulation results."""
    metrics = {}

    sim_type = results.get("type", "")

    if "errors" in results:
        errors = results["errors"]
        if "final_horizontal_error_m" in errors:
            metrics["final_error_m"] = errors["final_horizontal_error_m"]
        if "drift_percent" in errors:
            metrics["drift_percent"] = errors["drift_percent"]

    if "cep_m" in results:
        metrics["cep_m"] = results["cep_m"]

    if "rms_error_m" in results:
        metrics["rms_error_m"] = results["rms_error_m"]

    if "improvement" in results:
        improvement = results["improvement"]
        metrics["improvement_factor"] = improvement.get(
            "position_improvement_factor", improvement.get("improvement_factor")
        )

    metrics["simulation_type"] = sim_type

    return metrics
