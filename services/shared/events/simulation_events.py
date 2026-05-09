"""
Simulation Service Events
"""
from datetime import datetime
from typing import List, Dict, Any, Optional
from pydantic import Field
from .base import BaseEvent


class SimulationStartedEvent(BaseEvent):
    """Emitted when simulation starts"""

    event_type: str = "simulation.started"
    source_service: str = "simulation-service"

    simulation_id: int
    mission_id: int
    scenario_type: str
    start_time: datetime = Field(default_factory=datetime.utcnow)
    duration_hours: float
    parameters: Dict[str, Any]


class SimulationCompletedEvent(BaseEvent):
    """Emitted when simulation completes"""

    event_type: str = "simulation.completed"
    source_service: str = "simulation-service"

    simulation_id: int
    mission_id: int
    end_time: datetime = Field(default_factory=datetime.utcnow)
    success: bool
    total_waypoints: int
    final_position_error: float
    execution_time_seconds: float


class SimulationFailedEvent(BaseEvent):
    """Emitted when simulation fails"""

    event_type: str = "simulation.failed"
    source_service: str = "simulation-service"

    simulation_id: int
    mission_id: int
    error_type: str
    error_message: str
    failed_at: datetime = Field(default_factory=datetime.utcnow)


class WaypointReachedEvent(BaseEvent):
    """Emitted when AUV reaches a waypoint"""

    event_type: str = "simulation.waypoint_reached"
    source_service: str = "simulation-service"

    simulation_id: int
    mission_id: int
    waypoint_index: int
    position: List[float]
    time_elapsed: float
    distance_error: float


class SensorDataGeneratedEvent(BaseEvent):
    """Emitted when sensor data is generated"""

    event_type: str = "simulation.sensor_data_generated"
    source_service: str = "simulation-service"

    simulation_id: int
    mission_id: int
    timestamp: datetime
    sensor_type: str
    data: Dict[str, Any]
    noise_level: float


class MissionCreatedEvent(BaseEvent):
    """Emitted when mission is created"""

    event_type: str = "mission.created"
    source_service: str = "simulation-service"

    mission_id: int
    project_id: int
    name: str
    mission_type: str
    created_by: int


class MissionStatusChangedEvent(BaseEvent):
    """Emitted when mission status changes"""

    event_type: str = "mission.status_changed"
    source_service: str = "simulation-service"

    mission_id: int
    old_status: str
    new_status: str
    changed_by: int
