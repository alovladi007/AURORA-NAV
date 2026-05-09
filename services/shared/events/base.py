"""
Base Event Schema for Microservices Communication
"""
from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
import uuid


class BaseEvent(BaseModel):
    """Base event schema for all domain events"""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    version: str = "1.0"
    source_service: str
    correlation_id: Optional[str] = None
    user_id: Optional[int] = None
    organization_id: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class EventEnvelope(BaseModel):
    """Event envelope for message broker"""

    event: BaseEvent
    routing_key: str
    headers: Dict[str, str] = Field(default_factory=dict)
