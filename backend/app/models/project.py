"""
Project model representing a container for related missions and simulation work.
"""
from sqlalchemy import Column, Integer, String, Text, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class Project(BaseModel):
    """
    Project model for organizing missions and simulation work.

    Projects belong to an organization and contain multiple missions.

    Attributes:
        organization_id: Foreign key to Organization
        name: Project name
        description: Detailed project description
        created_by: Foreign key to User who created the project
        organization: Relationship to Organization
        creator: Relationship to User who created the project
        missions: Relationship to missions in this project
    """

    __tablename__ = "projects"

    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    organization = relationship("Organization", back_populates="projects")
    creator = relationship("User", back_populates="created_projects", foreign_keys=[created_by])
    missions = relationship("Mission", back_populates="project", cascade="all, delete-orphan")
    comm_scenarios = relationship("CommScenario", back_populates="project", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name='{self.name}', org_id={self.organization_id})>"
