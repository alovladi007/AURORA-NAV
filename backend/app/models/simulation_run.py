"""
SimulationRun model representing an execution instance of a mission simulation.
"""
import enum

from sqlalchemy import JSON, Column, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class SimulationStatus(str, enum.Enum):
    """Status of a simulation run."""

    PENDING = "pending"  # Queued, not started
    RUNNING = "running"  # Currently executing
    COMPLETED = "completed"  # Successfully completed
    FAILED = "failed"  # Failed with errors
    CANCELLED = "cancelled"  # Cancelled by user


class SimulationType(str, enum.Enum):
    """Type of simulation run."""

    SINGLE = "single"  # Single deterministic run
    MONTE_CARLO = "monte_carlo"  # Statistical batch run


class SimulationRun(BaseModel):
    """
    SimulationRun model representing an execution of a mission simulation.

    Tracks the status, parameters, and results of navigation simulations.

    Attributes:
        mission_id: Foreign key to Mission
        simulation_type: Type of simulation (single or Monte Carlo)
        status: Current execution status
        started_at: Timestamp when execution started
        completed_at: Timestamp when execution completed
        parameters: JSON configuration for this specific run
        results_location: Path or URL to detailed results data
        summary_metrics: JSON summary of key metrics (CEP, drift %, etc.)
        error_message: Error details if status is FAILED
        mission: Relationship to Mission
    """

    __tablename__ = "simulation_runs"

    mission_id = Column(
        Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_type = Column(Enum(SimulationType), default=SimulationType.SINGLE, nullable=False)
    status = Column(Enum(SimulationStatus), default=SimulationStatus.PENDING, nullable=False)

    # Execution timestamps
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Configuration and results
    parameters = Column(JSON, nullable=True)  # Run-specific parameters (seed, noise levels, etc.)
    results_location = Column(
        String(500), nullable=True
    )  # Path to results file or S3 URL
    summary_metrics = Column(
        JSON, nullable=True
    )  # {cep: 1.2, drift_percent: 0.3, final_error_m: 5.4, ...}
    error_message = Column(Text, nullable=True)  # Error details if failed

    # Relationships
    mission = relationship("Mission", back_populates="simulation_runs")

    def __repr__(self) -> str:
        return f"<SimulationRun(id={self.id}, mission_id={self.mission_id}, status={self.status})>"
