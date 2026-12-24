"""
Pydantic schemas for Organization model.
"""
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.organization import BillingTier


class OrganizationBase(BaseModel):
    """Base schema with common organization fields."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")


class OrganizationCreate(OrganizationBase):
    """Schema for creating a new organization."""

    billing_tier: BillingTier = BillingTier.FREE


class OrganizationUpdate(BaseModel):
    """Schema for updating organization information."""

    name: str | None = Field(None, min_length=1, max_length=255)
    billing_tier: BillingTier | None = None


class OrganizationResponse(OrganizationBase):
    """Schema for organization response."""

    id: int
    billing_tier: BillingTier
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrganizationWithStats(OrganizationResponse):
    """Schema for organization with statistics."""

    project_count: int = 0
    member_count: int = 0
