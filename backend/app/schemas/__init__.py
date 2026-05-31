"""
Pydantic schemas for API requests and responses.
"""
from app.schemas.auth import (
    UserSignup,
    UserLogin,
    Token,
    TokenRefresh,
    AccessToken,
)
from app.schemas.user import (
    UserCreate,
    UserUpdate,
    UserPasswordUpdate,
    UserResponse,
    UserInDB,
)
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationUpdate,
    OrganizationResponse,
    OrganizationWithStats,
)
from app.schemas.membership import (
    MembershipCreate,
    MembershipUpdate,
    MembershipResponse,
    MembershipWithUser,
    MembershipWithOrganization,
)
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectWithStats,
)
from app.schemas.mission import (
    MissionCreate,
    MissionUpdate,
    MissionResponse,
    MissionWithStats,
)
from app.schemas.simulation_run import (
    SimulationRunCreate,
    SimulationRunUpdate,
    SimulationRunResponse,
)
from app.schemas.common import (
    PaginationParams,
    PaginatedResponse,
    MessageResponse,
    ErrorResponse,
)
from app.schemas.dashboard import (
    DashboardStats,
    ActivityItem,
    SimulationStats,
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
