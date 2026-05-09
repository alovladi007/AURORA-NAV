"""
Analytics Service Events
"""
from datetime import datetime
from typing import Dict, Any, List, Optional
from pydantic import Field
from .base import BaseEvent


class MetricRecordedEvent(BaseEvent):
    """Emitted when metric is recorded"""

    event_type: str = "analytics.metric_recorded"
    source_service: str = "analytics-service"

    metric_name: str
    metric_value: float
    metric_type: str  # counter, gauge, histogram
    tags: Dict[str, str] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ReportGeneratedEvent(BaseEvent):
    """Emitted when report is generated"""

    event_type: str = "analytics.report_generated"
    source_service: str = "analytics-service"

    report_id: int
    report_type: str
    time_range: Dict[str, datetime]
    generated_for: int  # user_id
    file_url: str


class DashboardUpdatedEvent(BaseEvent):
    """Emitted when dashboard metrics are updated"""

    event_type: str = "analytics.dashboard_updated"
    source_service: str = "analytics-service"

    dashboard_id: str
    metrics: Dict[str, Any]
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class AnomalyDetectedInAnalyticsEvent(BaseEvent):
    """Emitted when analytics detects anomalous pattern"""

    event_type: str = "analytics.anomaly_detected"
    source_service: str = "analytics-service"

    metric_name: str
    anomaly_score: float
    expected_range: List[float]
    actual_value: float
    severity: str
    recommendations: List[str]


class PerformanceBenchmarkEvent(BaseEvent):
    """Emitted when performance benchmark is completed"""

    event_type: str = "analytics.performance_benchmark"
    source_service: str = "analytics-service"

    benchmark_type: str
    metrics: Dict[str, float]
    comparison_baseline: Optional[Dict[str, float]] = None
    improvement_percentage: Optional[float] = None
