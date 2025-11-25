"""
AURORA-NAV Background Workers Module.

Provides Celery-based background task processing for:
- Long-running simulations
- Monte Carlo analysis
- ML model training
- Result export and processing
"""
from app.workers.celery_app import celery_app
from app.workers.tasks import (
    run_simulation_task,
    run_monte_carlo_task,
    train_ml_model_task,
    export_results_task,
)

__all__ = [
    "celery_app",
    "run_simulation_task",
    "run_monte_carlo_task",
    "train_ml_model_task",
    "export_results_task",
]
