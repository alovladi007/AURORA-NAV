"""
Pydantic schemas for SimulationRun model.
"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, model_validator

from app.models.simulation_run import SimulationStatus, SimulationType
from app.sim.demo_inputs import DemoInputs
from app.sim.monte_carlo import MonteCarloConfig


class SimulationRunBase(BaseModel):
    """Base schema with common simulation run fields."""

    simulation_type: SimulationType = SimulationType.SINGLE


class SimulationRunCreate(SimulationRunBase):
    """Schema for creating a new simulation run."""

    parameters: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_demo_parameters(self) -> "SimulationRunCreate":
        """Catch invalid demo requests before the API persists or queues them."""
        parameters = self.parameters or {}
        engine = parameters.get("simulation_type", "ins_drift")
        if self.simulation_type == SimulationType.MONTE_CARLO:
            batch = MonteCarloConfig.from_request(parameters, queued=True)
            # The synchronous API accepts n_runs. The Celery dispatcher reads num_runs.
            self.parameters = {**parameters, "num_runs": batch.n_runs}
        elif engine in ("ins_drift", "dvl_aiding"):
            DemoInputs.parse(parameters, dvl=engine == "dvl_aiding")
        return self


class SimulationRunUpdate(BaseModel):
    """Schema for updating simulation run information."""

    status: SimulationStatus | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    results_location: str | None = None
    summary_metrics: dict[str, Any] | None = None
    error_message: str | None = None


class SimulationRunResponse(SimulationRunBase):
    """Schema for simulation run response."""

    id: int
    mission_id: int
    status: SimulationStatus
    started_at: datetime | None
    completed_at: datetime | None
    parameters: dict[str, Any] | None
    results_location: str | None
    summary_metrics: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
