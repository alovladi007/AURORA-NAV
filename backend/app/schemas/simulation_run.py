"""
Pydantic schemas for SimulationRun model.
"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models.simulation_run import SimulationStatus, SimulationType


class SimulationRunBase(BaseModel):
    """Base schema with common simulation run fields."""

    simulation_type: SimulationType = SimulationType.SINGLE


class SimulationRunCreate(SimulationRunBase):
    """Schema for creating a new simulation run."""

    parameters: dict[str, Any] | None = None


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
