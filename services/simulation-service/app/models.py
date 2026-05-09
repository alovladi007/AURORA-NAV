"""
Simulation Service Database Models
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, JSON, DateTime, ARRAY, ForeignKey
from app.core.database import Base


class Mission(Base):
    """Mission model"""

    __tablename__ = "missions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    mission_type = Column(String, nullable=False)  # survey, inspection, search, etc
    project_id = Column(Integer, nullable=False)
    start_location = Column(ARRAY(Float), nullable=False)  # [lat, lon, depth]
    waypoints = Column(JSON, nullable=False)  # List of waypoints
    parameters = Column(JSON, default={})
    status = Column(String, default="planned")  # planned, active, completed
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Simulation(Base):
    """Simulation model"""

    __tablename__ = "simulations"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id"), nullable=False)
    scenario_type = Column(String, nullable=False)  # baseline, degraded, stressed
    parameters = Column(JSON, default={})
    status = Column(String, default="pending")  # pending, running, completed, failed
    progress = Column(Float, default=0.0)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SimulationResult(Base):
    """Simulation result model"""

    __tablename__ = "simulation_results"

    id = Column(Integer, primary_key=True, index=True)
    simulation_id = Column(Integer, ForeignKey("simulations.id"), nullable=False)
    metrics = Column(JSON, nullable=False)  # Performance metrics
    trajectory_data = Column(JSON, nullable=False)  # AUV trajectory
    sensor_data = Column(JSON, nullable=False)  # Sensor readings
    created_at = Column(DateTime, default=datetime.utcnow)
