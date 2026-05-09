"""
Shared Event Schemas for AURORA-NAV Microservices
"""
from .base import BaseEvent, EventEnvelope
from .auth_events import (
    UserCreatedEvent,
    UserUpdatedEvent,
    UserDeletedEvent,
    UserLoginEvent,
    OrganizationCreatedEvent,
    PermissionChangedEvent,
)
from .navigation_events import (
    NavigationSolutionComputedEvent,
    INSDriftDetectedEvent,
    DVLAidingAppliedEvent,
    AcousticFixObtainedEvent,
    NavigationAnomalyEvent,
)
from .simulation_events import (
    SimulationStartedEvent,
    SimulationCompletedEvent,
    SimulationFailedEvent,
    WaypointReachedEvent,
    SensorDataGeneratedEvent,
    MissionCreatedEvent,
    MissionStatusChangedEvent,
)
from .analytics_events import (
    MetricRecordedEvent,
    ReportGeneratedEvent,
    DashboardUpdatedEvent,
    AnomalyDetectedInAnalyticsEvent,
    PerformanceBenchmarkEvent,
)

__all__ = [
    # Base
    "BaseEvent",
    "EventEnvelope",
    # Auth
    "UserCreatedEvent",
    "UserUpdatedEvent",
    "UserDeletedEvent",
    "UserLoginEvent",
    "OrganizationCreatedEvent",
    "PermissionChangedEvent",
    # Navigation
    "NavigationSolutionComputedEvent",
    "INSDriftDetectedEvent",
    "DVLAidingAppliedEvent",
    "AcousticFixObtainedEvent",
    "NavigationAnomalyEvent",
    # Simulation
    "SimulationStartedEvent",
    "SimulationCompletedEvent",
    "SimulationFailedEvent",
    "WaypointReachedEvent",
    "SensorDataGeneratedEvent",
    "MissionCreatedEvent",
    "MissionStatusChangedEvent",
    # Analytics
    "MetricRecordedEvent",
    "ReportGeneratedEvent",
    "DashboardUpdatedEvent",
    "AnomalyDetectedInAnalyticsEvent",
    "PerformanceBenchmarkEvent",
]
