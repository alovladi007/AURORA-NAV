"""
Mission model representing a navigation scenario with specific configuration.
"""
from sqlalchemy import Column, Integer, String, Text, ForeignKey, JSON, Float
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class Mission(BaseModel):
    """
    Mission model defining a navigation scenario.

    Missions contain vehicle configuration, sensor setup, waypoints, and environment parameters.

    Attributes:
        project_id: Foreign key to Project
        name: Mission name
        description: Detailed mission description
        vehicle_model: Vehicle model identifier (e.g., "REMUS-100", "Bluefin-21")
        environment_config: JSON configuration for ocean environment (SVP, currents, etc.)
        sensor_config: JSON configuration for sensor suite (IMU, DVL, LBL, etc.)
        waypoints: JSON array of waypoints with lat/lon/depth/time
        mission_duration_estimate_s: Estimated mission duration in seconds
        project: Relationship to Project
        simulation_runs: Relationship to simulation runs of this mission
    """

    __tablename__ = "missions"

    project_id = Column(
        Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    vehicle_model = Column(String(100), nullable=False, default="generic-auv")

    # Configuration stored as JSON
    environment_config = Column(JSON, nullable=True)  # SVP, currents, bathymetry ref, etc.
    sensor_config = Column(JSON, nullable=True)  # IMU, DVL, LBL, USBL, TAN, pressure specs
    waypoints = Column(JSON, nullable=True)  # Array of {lat, lon, depth, time} objects

    # Mission metadata
    mission_duration_estimate_s = Column(Float, nullable=True)

    # Relationships
    project = relationship("Project", back_populates="missions")
    simulation_runs = relationship(
        "SimulationRun", back_populates="mission", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Mission(id={self.id}, name='{self.name}', project_id={self.project_id})>"
