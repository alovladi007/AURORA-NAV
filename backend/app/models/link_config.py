"""
Link Configuration Model
Represents a single communication link (acoustic, optical, or RF) within a scenario.
"""
import enum
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from app.db.session import Base


class LinkType(str, enum.Enum):
    """Communication link types."""
    ACOUSTIC = "acoustic"
    OPTICAL = "optical"
    RF = "rf"


class ModulationScheme(str, enum.Enum):
    """Modulation schemes."""
    BPSK = "bpsk"
    QPSK = "qpsk"
    PSK8 = "8psk"
    QAM16 = "16qam"
    QAM64 = "64qam"
    QAM256 = "256qam"


class FECScheme(str, enum.Enum):
    """Forward Error Correction schemes."""
    NONE = "none"
    RS = "rs"  # Reed-Solomon
    CONV = "conv"  # Convolutional
    LDPC = "ldpc"  # Low-Density Parity-Check


class MACProtocol(str, enum.Enum):
    """MAC protocols."""
    ALOHA = "aloha"
    CSMA_CA = "csma_ca"
    TDMA = "tdma"
    HYBRID = "hybrid"


class LinkConfig(Base):
    """
    Configuration for a single communication link within a scenario.
    Specifies physical, modulation, coding, and MAC parameters.
    """
    __tablename__ = "link_configs"

    id = Column(Integer, primary_key=True, index=True)
    comm_scenario_id = Column(Integer, ForeignKey("comm_scenarios.id", ondelete="CASCADE"), nullable=False)

    # Basic info
    name = Column(String(255), nullable=False)
    link_type = Column(SQLEnum(LinkType), nullable=False)

    # Physical parameters
    center_frequency_hz = Column(Float, nullable=True)
    bandwidth_hz = Column(Float, nullable=True)
    tx_power_db = Column(Float, nullable=True)
    noise_figure_db = Column(Float, nullable=True, default=3.0)
    range_m = Column(Float, nullable=True)
    depth_m = Column(Float, nullable=True)  # For underwater links

    # Modulation & coding
    modulation_scheme = Column(SQLEnum(ModulationScheme), nullable=False, default=ModulationScheme.QPSK)
    fec_scheme = Column(SQLEnum(FECScheme), nullable=False, default=FECScheme.NONE)
    code_rate = Column(Float, nullable=True, default=0.5)  # For FEC

    # MAC protocol
    mac_protocol = Column(SQLEnum(MACProtocol), nullable=False, default=MACProtocol.ALOHA)

    # Additional parameters (flexible JSON)
    additional_params = Column(JSON, nullable=True)

    # Status
    is_active = Column(Boolean, default=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    comm_scenario = relationship("CommScenario", back_populates="link_configs")
