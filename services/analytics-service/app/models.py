"""
Analytics Service Database Models
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, JSON, DateTime
from app.core.database import Base


class Metric(Base):
    """Metric model"""

    __tablename__ = "metrics"

    id = Column(Integer, primary_key=True, index=True)
    metric_name = Column(String, index=True, nullable=False)
    metric_type = Column(String, nullable=False)  # counter, gauge, histogram
    metric_value = Column(Float, nullable=False)
    tags = Column(JSON, default={})
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Report(Base):
    """Report model"""

    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    report_type = Column(String, nullable=False)  # performance, usage, analytics
    time_range_start = Column(DateTime, nullable=False)
    time_range_end = Column(DateTime, nullable=False)
    generated_for_user_id = Column(Integer, nullable=False)
    data = Column(JSON, nullable=False)
    file_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
