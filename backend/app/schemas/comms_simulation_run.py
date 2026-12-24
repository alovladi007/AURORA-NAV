"""
Pydantic schemas for communications simulation runs.
"""
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel

from app.models.comms_simulation_run import SimulationStatus


class CommsSimulationRunBase(BaseModel):
    """Base schema for communications simulation run."""
    parameters: Optional[Dict[str, Any]] = None


class CommsSimulationRunCreate(CommsSimulationRunBase):
    """Schema for creating a communications simulation run."""
    comm_scenario_id: int


class CommsSimulationRunUpdate(BaseModel):
    """Schema for updating a communications simulation run."""
    status: Optional[SimulationStatus] = None
    results_location: Optional[str] = None
    summary_metrics: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


class CommsSimulationRunResponse(CommsSimulationRunBase):
    """Schema for communications simulation run response."""
    id: int
    comm_scenario_id: int
    status: SimulationStatus
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    results_location: Optional[str] = None
    summary_metrics: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    created_by: int

    class Config:
        from_attributes = True
