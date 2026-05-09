"""
Analytics Service Schemas
"""
from datetime import datetime
from typing import Dict, Any, Optional
from pydantic import BaseModel


class MetricCreate(BaseModel):
    metric_name: str
    metric_type: str
    metric_value: float
    tags: Optional[Dict[str, Any]] = None


class MetricResponse(BaseModel):
    id: int
    metric_name: str
    metric_type: str
    metric_value: float
    tags: Dict[str, Any]
    timestamp: datetime

    class Config:
        from_attributes = True


class ReportCreate(BaseModel):
    report_type: str
    time_range_start: datetime
    time_range_end: datetime
    generated_for_user_id: int


class ReportResponse(BaseModel):
    id: int
    report_type: str
    time_range_start: datetime
    time_range_end: datetime
    file_url: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class DashboardMetrics(BaseModel):
    total_simulations: int
    total_users_active: int
    avg_position_error: float
    system_uptime_hours: float
    time_range_hours: int
