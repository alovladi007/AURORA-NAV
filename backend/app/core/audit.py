"""
Audit logging service for AURORA-NAV.

Provides centralized audit logging functionality including:
- Middleware for automatic request logging
- Helper functions for logging specific events
- Query functions for audit log retrieval
"""
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from functools import wraps

from fastapi import Request, Response
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from app.models.audit_log import AuditLog, AuditAction, AuditLogCreate
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


class AuditService:
    """
    Service class for audit logging operations.

    Thread-safe and can be used from any part of the application.
    """

    @staticmethod
    def log(
        db: Session,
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
        """
        Create an audit log entry.

        Args:
            db: Database session
            action: Type of action being logged
            user_id: ID of user performing action
            organization_id: Organization context
            resource_type: Type of resource affected
            resource_id: ID of affected resource
            details: Additional action-specific details
            old_values: Previous values for updates
            new_values: New values for updates
            ip_address: Client IP address
            user_agent: Client user agent
            request_id: Request correlation ID

        Returns:
            Created AuditLog entry
        """
        audit_entry = AuditLogCreate.create(
            action=action,
            user_id=user_id,
            organization_id=organization_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
        )

        db.add(audit_entry)
        db.commit()
        db.refresh(audit_entry)

        logger.debug(
            f"Audit: {action.value} by user {user_id} on {resource_type}:{resource_id}"
        )

        return audit_entry

    @staticmethod
    def log_login(
        db: Session,
        user_id: int,
        success: bool,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> AuditLog:
        """Log a login attempt."""
        action = AuditAction.LOGIN if success else AuditAction.LOGIN_FAILED
        return AuditService.log(
            db=db,
            action=action,
            user_id=user_id if success else None,
            details={**(details or {}), "attempted_user_id": user_id} if not success else details,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    @staticmethod
    def log_logout(
        db: Session,
        user_id: int,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        """Log a logout event."""
        return AuditService.log(
            db=db,
            action=AuditAction.LOGOUT,
            user_id=user_id,
            ip_address=ip_address,
        )

    @staticmethod
    def log_create(
        db: Session,
        user_id: int,
        resource_type: str,
        resource_id: int,
        organization_id: Optional[int] = None,
        details: Optional[dict] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        """Log resource creation."""
        return AuditService.log(
            db=db,
            action=AuditAction.CREATE,
            user_id=user_id,
            organization_id=organization_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address,
        )

    @staticmethod
    def log_update(
        db: Session,
        user_id: int,
        resource_type: str,
        resource_id: int,
        old_values: dict,
        new_values: dict,
        organization_id: Optional[int] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        """Log resource update with before/after values."""
        return AuditService.log(
            db=db,
            action=AuditAction.UPDATE,
            user_id=user_id,
            organization_id=organization_id,
            resource_type=resource_type,
            resource_id=resource_id,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
        )

    @staticmethod
    def log_delete(
        db: Session,
        user_id: int,
        resource_type: str,
        resource_id: int,
        organization_id: Optional[int] = None,
        details: Optional[dict] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        """Log resource deletion."""
        return AuditService.log(
            db=db,
            action=AuditAction.DELETE,
            user_id=user_id,
            organization_id=organization_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address,
        )

    @staticmethod
    def log_simulation_event(
        db: Session,
        action: AuditAction,
        user_id: int,
        simulation_run_id: int,
        organization_id: Optional[int] = None,
        details: Optional[dict] = None,
    ) -> AuditLog:
        """Log simulation lifecycle events."""
        return AuditService.log(
            db=db,
            action=action,
            user_id=user_id,
            organization_id=organization_id,
            resource_type="simulation_run",
            resource_id=simulation_run_id,
            details=details,
        )

    @staticmethod
    def log_export(
        db: Session,
        user_id: int,
        resource_type: str,
        resource_id: int,
        export_format: str,
        organization_id: Optional[int] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        """Log data export events."""
        return AuditService.log(
            db=db,
            action=AuditAction.EXPORT,
            user_id=user_id,
            organization_id=organization_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details={"format": export_format},
            ip_address=ip_address,
        )

    @staticmethod
    def query_logs(
        db: Session,
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        action: Optional[AuditAction] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[AuditLog]:
        """
        Query audit logs with filters.

        Args:
            db: Database session
            user_id: Filter by user
            organization_id: Filter by organization
            action: Filter by action type
            resource_type: Filter by resource type
            resource_id: Filter by resource ID
            start_date: Filter by start date
            end_date: Filter by end date
            limit: Maximum results
            offset: Result offset

        Returns:
            List of matching audit log entries
        """
        query = db.query(AuditLog)

        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        if organization_id:
            query = query.filter(AuditLog.organization_id == organization_id)
        if action:
            query = query.filter(AuditLog.action == action)
        if resource_type:
            query = query.filter(AuditLog.resource_type == resource_type)
        if resource_id:
            query = query.filter(AuditLog.resource_id == resource_id)
        if start_date:
            query = query.filter(AuditLog.timestamp >= start_date)
        if end_date:
            query = query.filter(AuditLog.timestamp <= end_date)

        return (
            query.order_by(AuditLog.timestamp.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_user_activity_summary(
        db: Session,
        user_id: int,
        days: int = 30,
    ) -> Dict[str, Any]:
        """Get activity summary for a user."""
        from sqlalchemy import func

        start_date = datetime.utcnow() - timedelta(days=days)

        # Count by action type
        action_counts = (
            db.query(AuditLog.action, func.count(AuditLog.id))
            .filter(AuditLog.user_id == user_id)
            .filter(AuditLog.timestamp >= start_date)
            .group_by(AuditLog.action)
            .all()
        )

        # Recent activity
        recent = (
            db.query(AuditLog)
            .filter(AuditLog.user_id == user_id)
            .order_by(AuditLog.timestamp.desc())
            .limit(10)
            .all()
        )

        return {
            "user_id": user_id,
            "period_days": days,
            "action_counts": {action.value: count for action, count in action_counts},
            "recent_activity": [
                {
                    "action": log.action.value,
                    "resource_type": log.resource_type,
                    "timestamp": log.timestamp.isoformat(),
                }
                for log in recent
            ],
        }


class AuditMiddleware(BaseHTTPMiddleware):
    """
    Middleware for automatic request auditing.

    Logs all API requests with user context, timing, and response status.
    """

    # Endpoints to skip auditing (health checks, static files, etc.)
    SKIP_PATHS = {"/health", "/", "/api/v1/docs", "/api/v1/redoc", "/api/v1/openapi.json"}

    # Sensitive paths that should have detailed logging
    SENSITIVE_PATHS = {"/api/v1/auth", "/api/v1/organizations"}

    async def dispatch(self, request: Request, call_next):
        # Skip certain paths
        if request.url.path in self.SKIP_PATHS:
            return await call_next(request)

        # Generate request ID
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        # Get client info
        ip_address = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent", "")

        # Store in request state for later use
        request.state.ip_address = ip_address
        request.state.user_agent = user_agent

        # Process request
        start_time = datetime.utcnow()
        response = await call_next(request)
        duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000

        # Log response for sensitive endpoints
        if any(request.url.path.startswith(p) for p in self.SENSITIVE_PATHS):
            logger.info(
                f"Request {request_id}: {request.method} {request.url.path} "
                f"-> {response.status_code} ({duration_ms:.2f}ms)"
            )

        return response

    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP from request, handling proxies."""
        # Check X-Forwarded-For header (from reverse proxy)
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()

        # Check X-Real-IP header
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip

        # Fall back to direct client
        if request.client:
            return request.client.host

        return "unknown"


def get_request_context(request: Request) -> dict:
    """Extract audit context from request."""
    return {
        "request_id": getattr(request.state, "request_id", None),
        "ip_address": getattr(request.state, "ip_address", None),
        "user_agent": getattr(request.state, "user_agent", None),
    }


def audit_endpoint(action: AuditAction, resource_type: str):
    """
    Decorator for auditing endpoint calls.

    Usage:
        @router.post("/items")
        @audit_endpoint(AuditAction.CREATE, "item")
        def create_item(...):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Get request from kwargs
            request = kwargs.get("request")
            db = kwargs.get("db")
            current_user = kwargs.get("current_user")

            result = await func(*args, **kwargs)

            # Log after successful execution
            if db and current_user:
                try:
                    context = get_request_context(request) if request else {}
                    AuditService.log(
                        db=db,
                        action=action,
                        user_id=current_user.id,
                        resource_type=resource_type,
                        details={"endpoint": func.__name__},
                        **context,
                    )
                except Exception as e:
                    logger.error(f"Failed to create audit log: {e}")

            return result

        return wrapper
    return decorator
