"""
Organization model representing tenant entities in the multi-tenant system.
"""
import enum

from sqlalchemy import Column, Enum, String
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class BillingTier(str, enum.Enum):
    """Billing tier for organization subscription."""

    FREE = "free"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


class Organization(BaseModel):
    """
    Organization model for multi-tenancy.

    Each organization is a separate tenant with its own projects, missions, and data.
    Users can belong to multiple organizations via Membership.

    Attributes:
        name: Organization display name
        slug: URL-friendly identifier (unique)
        billing_tier: Subscription tier
        memberships: Relationship to user memberships
        projects: Relationship to projects owned by this organization
    """

    __tablename__ = "organizations"

    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, index=True, nullable=False)
    billing_tier = Column(Enum(BillingTier), default=BillingTier.FREE, nullable=False)

    # Relationships
    memberships = relationship("Membership", back_populates="organization", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="organization", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Organization(id={self.id}, name='{self.name}', slug='{self.slug}')>"
