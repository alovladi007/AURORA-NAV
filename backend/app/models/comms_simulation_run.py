"""
Communications Simulation Run Model
Tracks execution of a communications simulation.
"""
import enum
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from app.db.session import Base


class SimulationStatus(str, enum.Enum):
    """Simulation execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class CommsSimulationRun(Base):
    """
    Represents a single execution of a communications simulation.
    Stores parameters, results, and summary metrics.
    """
    __tablename__ = "comms_simulation_runs"

    id = Column(Integer, primary_key=True, index=True)
    comm_scenario_id = Column(Integer, ForeignKey("comm_scenarios.id", ondelete="CASCADE"), nullable=False)

    # Execution info
    status = Column(SQLEnum(SimulationStatus), nullable=False, default=SimulationStatus.PENDING)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Configuration & results
    parameters = Column(JSON, nullable=True)  # Simulation-specific params
    results_location = Column(String(512), nullable=True)  # Path/URL to full results

    # Summary metrics
    summary_metrics = Column(JSON, nullable=True)
    # Example: {
    #   "ber": 1e-3,
    #   "per": 0.05,
    #   "throughput_bps": 850,
    #   "avg_latency_ms": 120,
    #   "max_latency_ms": 245,
    #   "packet_delivery_ratio": 0.95
    # }

    # Error tracking
    error_message = Column(Text, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Relationships
    comm_scenario = relationship("CommScenario", back_populates="simulation_runs")
    creator = relationship("User")
