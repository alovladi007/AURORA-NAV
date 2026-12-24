"""
Pydantic schemas for link configurations.
"""
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from app.models.link_config import FECScheme, LinkType, MACProtocol, ModulationScheme


class LinkConfigBase(BaseModel):
    """Base schema for link configuration."""
    name: str = Field(..., min_length=1, max_length=255)
    link_type: LinkType
    center_frequency_hz: Optional[float] = None
    bandwidth_hz: Optional[float] = None
    tx_power_db: Optional[float] = None
    noise_figure_db: Optional[float] = 3.0
    range_m: Optional[float] = None
    depth_m: Optional[float] = None
    modulation_scheme: ModulationScheme = ModulationScheme.QPSK
    fec_scheme: FECScheme = FECScheme.NONE
    code_rate: Optional[float] = 0.5
    mac_protocol: MACProtocol = MACProtocol.ALOHA
    additional_params: Optional[Dict[str, Any]] = None
    is_active: bool = True


class LinkConfigCreate(LinkConfigBase):
    """Schema for creating a link configuration."""
    comm_scenario_id: int


class LinkConfigUpdate(BaseModel):
    """Schema for updating a link configuration."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    link_type: Optional[LinkType] = None
    center_frequency_hz: Optional[float] = None
    bandwidth_hz: Optional[float] = None
    tx_power_db: Optional[float] = None
    noise_figure_db: Optional[float] = None
    range_m: Optional[float] = None
    depth_m: Optional[float] = None
    modulation_scheme: Optional[ModulationScheme] = None
    fec_scheme: Optional[FECScheme] = None
    code_rate: Optional[float] = None
    mac_protocol: Optional[MACProtocol] = None
    additional_params: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class LinkConfigResponse(LinkConfigBase):
    """Schema for link configuration response."""
    id: int
    comm_scenario_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
