"""
Pydantic schemas for API requests and responses.
"""
from app.schemas.auth import (
    AccessToken,
    Token,
    TokenRefresh,
    UserLogin,
    UserSignup,
)
from app.schemas.common import (
    ErrorResponse,
    MessageResponse,
    PaginatedResponse,
    PaginationParams,
)
from app.schemas.dashboard import (
    ActivityItem,
    DashboardStats,
    SimulationStats,
)
from app.schemas.membership import (
    MembershipCreate,
    MembershipResponse,
    MembershipUpdate,
    MembershipWithOrganization,
    MembershipWithUser,
)
from app.schemas.mission import (
    MissionCreate,
    MissionResponse,
    MissionUpdate,
    MissionWithStats,
)
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
    OrganizationWithStats,
)
from app.schemas.project import (
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    ProjectWithStats,
)
from app.schemas.simulation_run import (
    SimulationRunCreate,
    SimulationRunResponse,
    SimulationRunUpdate,
)
from app.schemas.user import (
    UserCreate,
    UserInDB,
    UserPasswordUpdate,
    UserResponse,
    UserUpdate,
)

__all__ = [
    # Auth
    "UserSignup",
    "UserLogin",
    "Token",
    "TokenRefresh",
    "AccessToken",
    # User
    "UserCreate",
    "UserUpdate",
    "UserPasswordUpdate",
    "UserResponse",
    "UserInDB",
    # Organization
    "OrganizationCreate",
    "OrganizationUpdate",
    "OrganizationResponse",
    "OrganizationWithStats",
    # Membership
    "MembershipCreate",
    "MembershipUpdate",
    "MembershipResponse",
    "MembershipWithUser",
    "MembershipWithOrganization",
    # Project
    "ProjectCreate",
    "ProjectUpdate",
    "ProjectResponse",
    "ProjectWithStats",
    # Mission
    "MissionCreate",
    "MissionUpdate",
    "MissionResponse",
    "MissionWithStats",
    # SimulationRun
    "SimulationRunCreate",
    "SimulationRunUpdate",
    "SimulationRunResponse",
    # Common
    "PaginationParams",
    "PaginatedResponse",
    "MessageResponse",
    "ErrorResponse",
    # Dashboard
    "DashboardStats",
    "ActivityItem",
    "SimulationStats",
]
