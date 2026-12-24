"""
Pydantic schemas for Membership model.
"""
from datetime import datetime

from pydantic import BaseModel

from app.models.membership import MemberRole
from app.schemas.organization import OrganizationResponse
from app.schemas.user import UserResponse


class MembershipBase(BaseModel):
    """Base schema with common membership fields."""

    role: MemberRole


class MembershipCreate(MembershipBase):
    """Schema for creating a new membership."""

    user_id: int
    organization_id: int


class MembershipUpdate(BaseModel):
    """Schema for updating membership role."""

    role: MemberRole


class MembershipResponse(MembershipBase):
    """Schema for membership response."""

    id: int
    user_id: int
    organization_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class MembershipWithUser(MembershipResponse):
    """Schema for membership with embedded user details."""

    user: UserResponse


class MembershipWithOrganization(MembershipResponse):
    """Schema for membership with embedded organization details."""

    organization: OrganizationResponse
