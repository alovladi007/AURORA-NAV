"""
Authentication Service Events
"""
from datetime import datetime
from typing import Optional
from pydantic import Field
from .base import BaseEvent


class UserCreatedEvent(BaseEvent):
    """Emitted when a new user is created"""

    event_type: str = "user.created"
    source_service: str = "auth-service"

    user_id: int
    email: str
    full_name: str
    organization_id: int
    role: str
    is_active: bool = True


class UserUpdatedEvent(BaseEvent):
    """Emitted when user is updated"""

    event_type: str = "user.updated"
    source_service: str = "auth-service"

    user_id: int
    changes: dict


class UserDeletedEvent(BaseEvent):
    """Emitted when user is deleted"""

    event_type: str = "user.deleted"
    source_service: str = "auth-service"

    user_id: int
    deleted_at: datetime = Field(default_factory=datetime.utcnow)


class UserLoginEvent(BaseEvent):
    """Emitted when user logs in"""

    event_type: str = "user.login"
    source_service: str = "auth-service"

    user_id: int
    ip_address: str
    user_agent: str
    success: bool


class OrganizationCreatedEvent(BaseEvent):
    """Emitted when organization is created"""

    event_type: str = "organization.created"
    source_service: str = "auth-service"

    organization_id: int
    name: str
    subscription_tier: str


class PermissionChangedEvent(BaseEvent):
    """Emitted when user permissions change"""

    event_type: str = "permission.changed"
    source_service: str = "auth-service"

    user_id: int
    old_role: str
    new_role: str
    changed_by: int
