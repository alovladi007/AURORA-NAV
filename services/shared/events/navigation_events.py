"""
Navigation Service Events
"""
from datetime import datetime
from typing import List, Dict, Any
from pydantic import Field
from .base import BaseEvent


class NavigationSolutionComputedEvent(BaseEvent):
    """Emitted when navigation solution is computed"""

    event_type: str = "navigation.solution_computed"
    source_service: str = "navigation-service"

    mission_id: int
    timestamp: datetime
    position: List[float]  # [lat, lon, depth]
    velocity: List[float]  # [vx, vy, vz]
    attitude: List[float]  # [roll, pitch, yaw]
    uncertainty: Dict[str, float]
    sensor_status: Dict[str, str]


class INSDriftDetectedEvent(BaseEvent):
    """Emitted when significant INS drift is detected"""

    event_type: str = "navigation.ins_drift_detected"
    source_service: str = "navigation-service"

    mission_id: int
    drift_magnitude: float
    drift_direction: List[float]
    time_since_last_fix: float
    recommended_action: str


class DVLAidingAppliedEvent(BaseEvent):
    """Emitted when DVL aiding is applied"""

    event_type: str = "navigation.dvl_aiding_applied"
    source_service: str = "navigation-service"

    mission_id: int
    timestamp: datetime
    dvl_velocity: List[float]
    correction_applied: List[float]
    quality_factor: float


class AcousticFixObtainedEvent(BaseEvent):
    """Emitted when acoustic positioning fix is obtained"""

    event_type: str = "navigation.acoustic_fix_obtained"
    source_service: str = "navigation-service"

    mission_id: int
    timestamp: datetime
    position: List[float]
    beacon_ranges: Dict[int, float]
    gdop: float
    fix_quality: str


class NavigationAnomalyEvent(BaseEvent):
    """Emitted when navigation anomaly is detected"""

    event_type: str = "navigation.anomaly_detected"
    source_service: str = "navigation-service"

    mission_id: int
    anomaly_type: str
    severity: str
    sensor_readings: Dict[str, float]
    anomaly_score: float
    recommendations: List[str]
