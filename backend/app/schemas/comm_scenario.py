"""
Pydantic schemas for communications scenarios.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.comm_scenario import DomainMode


class CommScenarioBase(BaseModel):
    """Base schema for communication scenario."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    domain_modes: List[DomainMode] = Field(default_factory=list)
    environment_config_id: Optional[int] = None
    traffic_profile: Optional[Dict[str, Any]] = None
    latency_budget_ms: Optional[int] = 250
    throughput_target_bps: Optional[int] = None


class CommScenarioCreate(CommScenarioBase):
    """Schema for creating a communication scenario."""
    project_id: int


class CommScenarioUpdate(BaseModel):
    """Schema for updating a communication scenario."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    domain_modes: Optional[List[DomainMode]] = None
    environment_config_id: Optional[int] = None
    traffic_profile: Optional[Dict[str, Any]] = None
    latency_budget_ms: Optional[int] = None
    throughput_target_bps: Optional[int] = None


class CommScenarioResponse(CommScenarioBase):
    """Schema for communication scenario response."""
    id: int
    project_id: int
    created_at: datetime
    created_by: int
    updated_at: datetime

    class Config:
        from_attributes = True
