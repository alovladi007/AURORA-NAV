"""
User model representing authenticated users in the system.
"""
from sqlalchemy import Boolean, Column, String
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class User(BaseModel):
    """
    User model for authentication and authorization.

    Attributes:
        email: Unique email address for login
        full_name: User's display name
        password_hash: Hashed password (never stored in plain text)
        is_active: Whether the user account is active
        is_superadmin: Global admin flag for system-wide privileges
        memberships: Relationship to organization memberships
    """

    __tablename__ = "users"

    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_superadmin = Column(Boolean, default=False, nullable=False)

    # Relationships
    memberships = relationship("Membership", back_populates="user", cascade="all, delete-orphan")
    created_projects = relationship("Project", back_populates="creator", foreign_keys="Project.created_by")

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email='{self.email}', full_name='{self.full_name}')>"
