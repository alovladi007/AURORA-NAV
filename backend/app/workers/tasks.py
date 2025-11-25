"""
Celery background tasks for AURORA-NAV.

Provides asynchronous task execution for:
- Navigation simulations
- Monte Carlo analysis
- ML model training
- Result export
"""
import logging
from datetime import datetime
from typing import Dict, Any, Optional
import json
import os

from celery import shared_task
from sqlalchemy.orm import Session

from app.workers.celery_app import celery_app
from app.db.session import SessionLocal
from app.models.simulation_run import SimulationRun, SimulationStatus
from app.models.comms_simulation_run import CommsSimulationRun
from app.sim.runner import run_simulation
from app.sim.monte_carlo import MonteCarloSimulator, MonteCarloConfig
from app.core.config import settings
from app.core.storage import get_storage_service

logger = logging.getLogger(__name__)


def get_db() -> Session:
    """Get database session for background tasks."""
    db = SessionLocal()
    try:
        return db
    except Exception:
        db.close()
        raise


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def run_simulation_task(
    self,
    simulation_run_id: int,
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute a navigation simulation in the background.

    Args:
        simulation_run_id: ID of the SimulationRun record
        config: Simulation configuration parameters

    Returns:
        Dictionary with simulation results
    """
    db = get_db()
    try:
        # Get simulation run record
        sim_run = db.query(SimulationRun).filter(
            SimulationRun.id == simulation_run_id
        ).first()

        if not sim_run:
            logger.error(f"SimulationRun {simulation_run_id} not found")
            return {"error": "Simulation run not found"}

        # Update status to running
        sim_run.status = SimulationStatus.RUNNING
        sim_run.started_at = datetime.utcnow()
        db.commit()

        # Update task state
        self.update_state(state="RUNNING", meta={
            "simulation_run_id": simulation_run_id,
            "started_at": sim_run.started_at.isoformat()
        })

        # Run the simulation
        logger.info(f"Starting simulation {simulation_run_id}")
        results = run_simulation(config)

        # Save results using storage service
        storage = get_storage_service()
        results_location = storage.store_simulation_results(
            simulation_run_id=simulation_run_id,
            results=results,
            format="json"
        )

        # Extract summary metrics
        summary_metrics = _extract_summary_metrics(results)

        # Update simulation run record
        sim_run.status = SimulationStatus.COMPLETED
        sim_run.completed_at = datetime.utcnow()
        sim_run.results_location = results_location
        sim_run.summary_metrics = summary_metrics
        db.commit()

        logger.info(f"Simulation {simulation_run_id} completed successfully")

        return {
            "status": "completed",
            "simulation_run_id": simulation_run_id,
            "results_location": results_location,
            "summary_metrics": summary_metrics
        }

    except Exception as e:
        logger.error(f"Simulation {simulation_run_id} failed: {str(e)}")

        # Update status to failed
        if sim_run:
            sim_run.status = SimulationStatus.FAILED
            sim_run.error_message = str(e)
            sim_run.completed_at = datetime.utcnow()
            db.commit()

        # Retry on transient errors
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e)

        return {
            "status": "failed",
            "simulation_run_id": simulation_run_id,
            "error": str(e)
        }

    finally:
        db.close()


@shared_task(bind=True, max_retries=2, default_retry_delay=120)
def run_monte_carlo_task(
    self,
    simulation_run_id: int,
    config: Dict[str, Any],
    num_runs: int = 100
) -> Dict[str, Any]:
    """
    Execute Monte Carlo simulation analysis.

    Args:
        simulation_run_id: ID of the SimulationRun record
        config: Base simulation configuration
        num_runs: Number of Monte Carlo iterations

    Returns:
        Statistical analysis results
    """
    db = get_db()
    try:
        sim_run = db.query(SimulationRun).filter(
            SimulationRun.id == simulation_run_id
        ).first()

        if not sim_run:
            return {"error": "Simulation run not found"}

        # Update status
        sim_run.status = SimulationStatus.RUNNING
        sim_run.started_at = datetime.utcnow()
        db.commit()

        # Create Monte Carlo configuration
        mc_config = MonteCarloConfig(
            n_runs=num_runs,
            parallel=False,  # Run sequentially in background task
            seed_base=config.get("seed", 42) or 42
        )

        # Run Monte Carlo analysis
        logger.info(f"Starting Monte Carlo simulation {simulation_run_id} with {num_runs} runs")

        mc_simulator = MonteCarloSimulator(mc_config)
        mc_simulator.base_config = config

        # Update progress periodically
        def progress_callback(completed: int, total: int):
            self.update_state(state="RUNNING", meta={
                "simulation_run_id": simulation_run_id,
                "progress": f"{completed}/{total}",
                "percent_complete": round(completed / total * 100, 1)
            })

        results = mc_simulator.run_analysis(progress_callback=progress_callback)

        # Save results
        results_filename = f"mc_run_{simulation_run_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        results_path = os.path.join(settings.UPLOAD_DIR, "results", results_filename)

        os.makedirs(os.path.dirname(results_path), exist_ok=True)

        with open(results_path, "w") as f:
            json.dump(results, f, indent=2, default=str)

        # Extract summary metrics
        summary_metrics = {
            "num_runs": num_runs,
            "cep_50": results.get("cep_50"),
            "cep_95": results.get("cep_95"),
            "mean_final_error": results.get("mean_final_error"),
            "std_final_error": results.get("std_final_error"),
        }

        # Update record
        sim_run.status = SimulationStatus.COMPLETED
        sim_run.completed_at = datetime.utcnow()
        sim_run.results_location = results_path
        sim_run.summary_metrics = summary_metrics
        db.commit()

        logger.info(f"Monte Carlo simulation {simulation_run_id} completed")

        return {
            "status": "completed",
            "simulation_run_id": simulation_run_id,
            "results_location": results_path,
            "summary_metrics": summary_metrics
        }

    except Exception as e:
        logger.error(f"Monte Carlo simulation {simulation_run_id} failed: {str(e)}")

        if sim_run:
            sim_run.status = SimulationStatus.FAILED
            sim_run.error_message = str(e)
            sim_run.completed_at = datetime.utcnow()
            db.commit()

        if self.request.retries < self.max_retries:
            raise self.retry(exc=e)

        return {"status": "failed", "error": str(e)}

    finally:
        db.close()


@shared_task(bind=True, max_retries=1, default_retry_delay=300)
def train_ml_model_task(
    self,
    model_type: str,
    training_config: Dict[str, Any],
    user_id: int,
    org_id: int
) -> Dict[str, Any]:
    """
    Train an ML model in the background.

    Args:
        model_type: Type of model (channel_predictor, ins_correction, anomaly_detector)
        training_config: Training hyperparameters and data configuration
        user_id: ID of user who initiated training
        org_id: Organization ID for model storage

    Returns:
        Training results and model path
    """
    try:
        logger.info(f"Starting ML training for {model_type}")

        # Update state
        self.update_state(state="TRAINING", meta={
            "model_type": model_type,
            "phase": "initializing"
        })

        # Import ML modules
        from app.ml import (
            UnderwaterChannelPredictor,
            INSErrorCorrectionModel,
            SensorAnomalyDetector
        )

        # Select model class
        model_classes = {
            "channel_predictor": UnderwaterChannelPredictor,
            "ins_correction": INSErrorCorrectionModel,
            "anomaly_detector": SensorAnomalyDetector,
        }

        model_class = model_classes.get(model_type)
        if not model_class:
            return {"error": f"Unknown model type: {model_type}"}

        # Initialize model
        model = model_class(config=training_config)

        # Generate or load training data
        self.update_state(state="TRAINING", meta={
            "model_type": model_type,
            "phase": "generating_data"
        })

        training_data = model.generate_synthetic_training_data(
            num_samples=training_config.get("num_samples", 10000)
        )

        # Train model
        self.update_state(state="TRAINING", meta={
            "model_type": model_type,
            "phase": "training"
        })

        epochs = training_config.get("epochs", 50)
        batch_size = training_config.get("batch_size", 32)

        history = model.train(
            training_data,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=0.2
        )

        # Save model
        model_filename = f"{model_type}_{org_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        model_path = os.path.join(settings.UPLOAD_DIR, "models", model_filename)

        os.makedirs(os.path.dirname(model_path), exist_ok=True)
        model.save(model_path)

        logger.info(f"ML model {model_type} trained and saved to {model_path}")

        return {
            "status": "completed",
            "model_type": model_type,
            "model_path": model_path,
            "training_history": {
                "final_loss": float(history.history["loss"][-1]) if hasattr(history, "history") else None,
                "final_val_loss": float(history.history.get("val_loss", [None])[-1]) if hasattr(history, "history") else None,
                "epochs_trained": epochs
            }
        }

    except Exception as e:
        logger.error(f"ML training failed: {str(e)}")

        if self.request.retries < self.max_retries:
            raise self.retry(exc=e)

        return {"status": "failed", "error": str(e)}


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def export_results_task(
    self,
    simulation_run_id: int,
    export_format: str,
    options: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Export simulation results to various formats.

    Args:
        simulation_run_id: ID of simulation run to export
        export_format: Output format (csv, json, matlab, hdf5)
        options: Export options (compression, precision, etc.)

    Returns:
        Path to exported file
    """
    db = get_db()
    try:
        sim_run = db.query(SimulationRun).filter(
            SimulationRun.id == simulation_run_id
        ).first()

        if not sim_run:
            return {"error": "Simulation run not found"}

        if not sim_run.results_location:
            return {"error": "No results available for export"}

        # Load results
        with open(sim_run.results_location, "r") as f:
            results = json.load(f)

        # Import export module
        from app.sim.export import ResultsExporter

        # Create exporter
        exporter = ResultsExporter()

        # Export to requested format
        export_filename = f"export_{simulation_run_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        export_dir = os.path.join(settings.UPLOAD_DIR, "exports")
        os.makedirs(export_dir, exist_ok=True)

        if export_format == "csv":
            export_path = os.path.join(export_dir, f"{export_filename}.csv")
            exporter.to_csv(results, export_path)
        elif export_format == "json":
            export_path = os.path.join(export_dir, f"{export_filename}.json")
            exporter.to_json(results, export_path, indent=2)
        elif export_format == "matlab":
            export_path = os.path.join(export_dir, f"{export_filename}.mat")
            exporter.to_matlab(results, export_path)
        elif export_format == "hdf5":
            export_path = os.path.join(export_dir, f"{export_filename}.h5")
            exporter.to_hdf5(results, export_path)
        else:
            return {"error": f"Unsupported export format: {export_format}"}

        logger.info(f"Results exported to {export_path}")

        return {
            "status": "completed",
            "export_path": export_path,
            "format": export_format,
            "simulation_run_id": simulation_run_id
        }

    except Exception as e:
        logger.error(f"Export failed: {str(e)}")

        if self.request.retries < self.max_retries:
            raise self.retry(exc=e)

        return {"status": "failed", "error": str(e)}

    finally:
        db.close()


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
        metrics["improvement_factor"] = results["improvement"].get("position_improvement_factor")

    metrics["simulation_type"] = sim_type

    return metrics
