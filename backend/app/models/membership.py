"""
Membership model linking users to organizations with roles.
"""
import enum

from sqlalchemy import Column, Enum, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class MemberRole(str, enum.Enum):
    """Role within an organization."""

    ADMIN = "admin"  # Manage organization, users, settings
    ENGINEER = "engineer"  # Create/edit projects, run simulations, export data
    VIEWER = "viewer"  # Read-only access to assigned projects


class Membership(BaseModel):
    """
    Membership model representing the many-to-many relationship between users and organizations.

    Each membership defines a user's role within a specific organization.

    Attributes:
        user_id: Foreign key to User
        organization_id: Foreign key to Organization
        role: User's role within the organization
        user: Relationship to User
        organization: Relationship to Organization
    """

    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "organization_id", name="unique_user_organization"),
    )

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    role = Column(Enum(MemberRole), default=MemberRole.VIEWER, nullable=False)

    # Relationships
    user = relationship("User", back_populates="memberships")
    organization = relationship("Organization", back_populates="memberships")

    def __repr__(self) -> str:
        return f"<Membership(user_id={self.user_id}, org_id={self.organization_id}, role={self.role})>"
