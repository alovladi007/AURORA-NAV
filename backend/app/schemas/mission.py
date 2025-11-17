"""
Pydantic schemas for Mission model.
"""
from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class MissionBase(BaseModel):
    """Base schema with common mission fields."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    vehicle_model: str = Field(default="generic-auv", max_length=100)


class MissionCreate(MissionBase):
    """Schema for creating a new mission."""

    environment_config: dict[str, Any] | None = None
    sensor_config: dict[str, Any] | None = None
    waypoints: list[dict[str, Any]] | None = None
    mission_duration_estimate_s: float | None = None


class MissionUpdate(BaseModel):
    """Schema for updating mission information."""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    vehicle_model: str | None = Field(None, max_length=100)
    environment_config: dict[str, Any] | None = None
    sensor_config: dict[str, Any] | None = None
    waypoints: list[dict[str, Any]] | None = None
    mission_duration_estimate_s: float | None = None


class MissionResponse(MissionBase):
    """Schema for mission response."""

    id: int
    project_id: int
    environment_config: dict[str, Any] | None
    sensor_config: dict[str, Any] | None
    waypoints: list[dict[str, Any]] | None
    mission_duration_estimate_s: float | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MissionWithStats(MissionResponse):
    """Schema for mission with statistics."""

    simulation_run_count: int = 0
    latest_run_status: str | None = None
