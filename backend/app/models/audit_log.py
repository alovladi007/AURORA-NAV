"""
AuditLog model for tracking user actions and data modifications.

Provides comprehensive audit trail for:
- User authentication events
- Data creation, updates, and deletions
- API access patterns
- Security-relevant events
"""
import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from app.db.base import BaseModel


class AuditAction(str, enum.Enum):
    """Types of auditable actions."""

    # Authentication
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    TOKEN_REFRESH = "token_refresh"
    PASSWORD_CHANGE = "password_change"

    # Data operations
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"

    # Simulation operations
    SIMULATION_START = "simulation_start"
    SIMULATION_COMPLETE = "simulation_complete"
    SIMULATION_FAILED = "simulation_failed"
    SIMULATION_CANCEL = "simulation_cancel"

    # Export operations
    EXPORT = "export"
    DOWNLOAD = "download"

    # Administrative
    PERMISSION_CHANGE = "permission_change"
    SETTINGS_CHANGE = "settings_change"
    USER_INVITE = "user_invite"
    USER_REMOVE = "user_remove"


class AuditLog(BaseModel):
    """
    Audit log entry for tracking user actions.

    Attributes:
        user_id: User who performed the action (null for system events)
        organization_id: Organization context if applicable
        action: Type of action performed
        resource_type: Type of resource affected (e.g., 'mission', 'simulation_run')
        resource_id: ID of affected resource
        details: JSON object with action-specific details
        ip_address: Client IP address
        user_agent: Client user agent string
        request_id: Unique request identifier for correlation
        timestamp: When the action occurred
    """

    __tablename__ = "audit_logs"

    # Who
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    # Organization context
    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # What
    action = Column(SQLEnum(AuditAction), nullable=False, index=True)
    resource_type = Column(String(100), nullable=True, index=True)
    resource_id = Column(Integer, nullable=True)

    # Details
    details = Column(JSON, nullable=True)
    old_values = Column(JSON, nullable=True)  # For UPDATE actions
    new_values = Column(JSON, nullable=True)  # For UPDATE actions

    # Request metadata
    ip_address = Column(String(45), nullable=True)  # IPv6 max length
    user_agent = Column(Text, nullable=True)
    request_id = Column(String(36), nullable=True, index=True)  # UUID

    # Timestamp (overriding BaseModel's created_at for clarity)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    organization = relationship("Organization", foreign_keys=[organization_id])

    # Composite indexes for common queries
    __table_args__ = (
        Index("ix_audit_user_action", "user_id", "action"),
        Index("ix_audit_org_timestamp", "organization_id", "timestamp"),
        Index("ix_audit_resource", "resource_type", "resource_id"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action={self.action}, user_id={self.user_id})>"


class AuditLogCreate:
    """Factory for creating audit log entries."""

    @staticmethod
    def create(
        action: AuditAction,
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[int] = None,
        details: Optional[dict] = None,
        old_values: Optional[dict] = None,
        new_values: Optional[dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> AuditLog:
        """Create a new audit log entry."""
        return AuditLog(
            user_id=user_id,
            organization_id=organization_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            timestamp=datetime.utcnow(),
        )
