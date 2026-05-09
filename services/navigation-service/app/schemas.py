"""
Navigation Service Schemas
"""
from datetime import datetime
from typing import List, Dict, Any
from pydantic import BaseModel


class NavigationSolutionCreate(BaseModel):
    mission_id: int
    imu_data: Dict[str, Any]
    dvl_data: Dict[str, Any]
    depth_data: float


class NavigationSolutionResponse(BaseModel):
    id: int
    mission_id: int
    timestamp: datetime
    position: List[float]
    velocity: List[float]
    attitude: List[float]
    uncertainty: Dict[str, float]

    class Config:
        from_attributes = True


class INSDriftRequest(BaseModel):
    mission_id: int
    current_position: List[float]
    last_fix_position: List[float]
    time_since_last_fix: float


class DVLAidingRequest(BaseModel):
    mission_id: int
    timestamp: datetime
    ins_velocity: List[float]
    dvl_velocity: List[float]
    quality_factor: float


class AcousticFixRequest(BaseModel):
    mission_id: int
    timestamp: datetime
    beacon_ranges: Dict[int, float]
    beacon_positions: Dict[int, List[float]]
