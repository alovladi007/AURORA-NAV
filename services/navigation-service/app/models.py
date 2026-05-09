"""
Navigation Service Database Models
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, JSON, DateTime, ARRAY
from app.core.database import Base


class NavigationSolution(Base):
    """Navigation solution model"""

    __tablename__ = "navigation_solutions"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, index=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    position = Column(ARRAY(Float), nullable=False)  # [lat, lon, depth]
    velocity = Column(ARRAY(Float), nullable=False)  # [vx, vy, vz]
    attitude = Column(ARRAY(Float), nullable=False)  # [roll, pitch, yaw]
    uncertainty = Column(JSON, nullable=False)  # {position_std, velocity_std, etc}
    created_at = Column(DateTime, default=datetime.utcnow)


class SensorReading(Base):
    """Sensor reading model"""

    __tablename__ = "sensor_readings"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, index=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    sensor_type = Column(String, nullable=False)  # imu, dvl, depth, acoustic
    data = Column(JSON, nullable=False)
    quality_indicator = Column(Float, default=1.0)
    created_at = Column(DateTime, default=datetime.utcnow)
