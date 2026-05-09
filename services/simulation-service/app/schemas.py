"""
Simulation Service Schemas
"""
from datetime import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class MissionCreate(BaseModel):
    name: str
    mission_type: str
    project_id: int
    start_location: List[float]
    waypoints: List[Dict[str, Any]]
    parameters: Optional[Dict[str, Any]] = None


class MissionResponse(BaseModel):
    id: int
    name: str
    mission_type: str
    project_id: int
    start_location: List[float]
    waypoints: List[Dict[str, Any]]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class SimulationCreate(BaseModel):
    mission_id: int
    scenario_type: str
    parameters: Optional[Dict[str, Any]] = None


class SimulationResponse(BaseModel):
    id: int
    mission_id: int
    scenario_type: str
    status: str
    progress: float
    started_at: datetime
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class SimulationResultResponse(BaseModel):
    id: int
    simulation_id: int
    metrics: Dict[str, Any]
    trajectory_data: Dict[str, Any]
    sensor_data: Dict[str, Any]

    class Config:
        from_attributes = True
