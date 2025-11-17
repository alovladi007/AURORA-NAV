"""
Communications Scenario Model
Represents a cross-domain underwater communications simulation scenario.
"""
from datetime import datetime
from typing import List, Optional
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON, Enum as SQLEnum
from sqlalchemy.orm import relationship
from app.db.session import Base
import enum


class DomainMode(str, enum.Enum):
    """Communication domain types."""
    ACOUSTIC = "acoustic"
    OPTICAL = "optical"
    RF = "rf"


class CommScenario(Base):
    """
    Communication scenario configuration for cross-domain undersea communications.
    Belongs to a project within an organization.
    """
    __tablename__ = "comm_scenarios"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)

    # Basic info
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    # Domain configuration
    domain_modes = Column(JSON, nullable=False, default=list)  # List of DomainMode values

    # Environment reference
    environment_config_id = Column(Integer, nullable=True)  # Future: link to environment configs

    # Traffic profile
    traffic_profile = Column(JSON, nullable=True)  # {packet_rate, payload_sizes, distribution}

    # Performance targets
    latency_budget_ms = Column(Integer, nullable=True, default=250)
    throughput_target_bps = Column(Integer, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    project = relationship("Project", back_populates="comm_scenarios")
    link_configs = relationship("LinkConfig", back_populates="comm_scenario", cascade="all, delete-orphan")
    simulation_runs = relationship("CommsSimulationRun", back_populates="comm_scenario", cascade="all, delete-orphan")
    creator = relationship("User")
