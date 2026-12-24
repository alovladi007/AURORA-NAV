"""
Pydantic schemas for Mission model.
"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


def _validate_waypoints(waypoints: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """
    Validate waypoint geometry.

    Each waypoint may contain lat/lon/depth/time. We bound-check the values
    that are present so malformed mission plans are rejected at the API edge.
    """
    if not waypoints:
        return waypoints

    for idx, wp in enumerate(waypoints):
        if not isinstance(wp, dict):
            raise ValueError(f"Waypoint {idx} must be an object")

        lat = wp.get("lat")
        if lat is not None and not (-90.0 <= float(lat) <= 90.0):
            raise ValueError(f"Waypoint {idx}: latitude {lat} out of range [-90, 90]")

        lon = wp.get("lon")
        if lon is not None and not (-180.0 <= float(lon) <= 180.0):
            raise ValueError(f"Waypoint {idx}: longitude {lon} out of range [-180, 180]")

        depth = wp.get("depth")
        if depth is not None and float(depth) > 11000.0:
            # Challenger Deep is ~10,935 m; reject clearly nonphysical depths.
            raise ValueError(f"Waypoint {idx}: depth {depth} exceeds ocean maximum (~11000 m)")

        time = wp.get("time")
        if time is not None and float(time) < 0:
            raise ValueError(f"Waypoint {idx}: time {time} cannot be negative")

    return waypoints


def _validate_duration(value: float | None) -> float | None:
    """Mission duration must be positive and within a sane bound (<= 30 days)."""
    if value is None:
        return value
    if value <= 0:
        raise ValueError("mission_duration_estimate_s must be positive")
    if value > 2_592_000:  # 30 days in seconds
        raise ValueError("mission_duration_estimate_s exceeds 30-day maximum")
    return value


def _validate_sensor_config(config: dict[str, Any] | None) -> dict[str, Any] | None:
    """Bound-check common numeric sensor parameters when present."""
    if not config:
        return config

    imu_grade = config.get("imu_grade")
    if imu_grade is not None and imu_grade not in ("consumer", "tactical", "navigation"):
        raise ValueError(
            f"imu_grade '{imu_grade}' invalid; expected consumer|tactical|navigation"
        )

    return config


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

    @field_validator("waypoints")
    @classmethod
    def _check_waypoints(cls, v):
        return _validate_waypoints(v)

    @field_validator("mission_duration_estimate_s")
    @classmethod
    def _check_duration(cls, v):
        return _validate_duration(v)

    @field_validator("sensor_config")
    @classmethod
    def _check_sensor_config(cls, v):
        return _validate_sensor_config(v)


class MissionUpdate(BaseModel):
    """Schema for updating mission information."""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    vehicle_model: str | None = Field(None, max_length=100)
    environment_config: dict[str, Any] | None = None
    sensor_config: dict[str, Any] | None = None
    waypoints: list[dict[str, Any]] | None = None
    mission_duration_estimate_s: float | None = None

    @field_validator("waypoints")
    @classmethod
    def _check_waypoints(cls, v):
        return _validate_waypoints(v)

    @field_validator("mission_duration_estimate_s")
    @classmethod
    def _check_duration(cls, v):
        return _validate_duration(v)

    @field_validator("sensor_config")
    @classmethod
    def _check_sensor_config(cls, v):
        return _validate_sensor_config(v)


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
