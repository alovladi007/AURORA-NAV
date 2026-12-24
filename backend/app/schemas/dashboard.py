"""
Dashboard schemas for organization overview and analytics.
"""
from datetime import datetime
from typing import Dict, List

from pydantic import BaseModel, Field


class ActivityItem(BaseModel):
    """Recent activity item."""

    id: int
    type: str = Field(..., description="Activity type (simulation, project, mission, etc.)")
    description: str = Field(..., description="Human-readable description of the activity")
    timestamp: datetime
    user_name: str = Field(..., description="Name of the user who performed the action")

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": 1,
                "type": "simulation",
                "description": "Completed EKF Navigation simulation",
                "timestamp": "2026-05-31T10:30:00Z",
                "user_name": "John Doe",
            }
        },
    }


class SimulationStats(BaseModel):
    """Statistics about simulation runs."""

    by_type: Dict[str, int] = Field(
        default_factory=dict, description="Simulation count by category"
    )
    recent_runs: List[int] = Field(
        default_factory=list, description="Number of runs per time period"
    )
    timestamps: List[str] = Field(
        default_factory=list, description="Time labels for recent_runs"
    )

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "by_type": {"Navigation": 65, "Communications": 48, "ML": 28},
                "recent_runs": [12, 18, 15, 22, 19, 25, 21],
                "timestamps": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            }
        },
    }


class DashboardStats(BaseModel):
    """Dashboard statistics for an organization."""

    total_projects: int = Field(..., description="Total number of projects")
    total_missions: int = Field(..., description="Total number of missions")
    total_simulations: int = Field(..., description="Total number of simulation runs")
    active_members: int = Field(..., description="Number of active members")
    recent_activity: List[ActivityItem] = Field(
        default_factory=list, description="Recent activity items"
    )
    simulation_stats: SimulationStats = Field(
        default_factory=SimulationStats, description="Simulation statistics"
    )

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "total_projects": 12,
                "total_missions": 45,
                "total_simulations": 156,
                "active_members": 8,
                "recent_activity": [],
                "simulation_stats": {
                    "by_type": {},
                    "recent_runs": [],
                    "timestamps": [],
                },
            }
        },
    }
