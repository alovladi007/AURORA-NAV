"""
Audit Log API endpoints.

Provides endpoints for querying and analyzing audit logs.
Requires admin permissions.
"""
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.security import get_current_user
from app.core.permissions import check_org_permission, require_org_admin
from app.db.session import get_db
from app.models.user import User
from app.models.audit_log import AuditLog, AuditAction
from app.core.audit import AuditService

router = APIRouter(prefix="/audit", tags=["Audit Logs"])


class AuditLogResponse(BaseModel):
    """Response model for audit log entries."""
    id: int
    user_id: Optional[int]
    organization_id: Optional[int]
    action: str
    resource_type: Optional[str]
    resource_id: Optional[int]
    details: Optional[dict]
    old_values: Optional[dict]
    new_values: Optional[dict]
    ip_address: Optional[str]
    timestamp: datetime

    class Config:
        from_attributes = True


class ActivitySummaryResponse(BaseModel):
    """Response model for user activity summary."""
    user_id: int
    period_days: int
    action_counts: dict
    recent_activity: List[dict]


@router.get("/organizations/{org_id}/logs", response_model=List[AuditLogResponse])
def get_organization_audit_logs(
    org_id: int,
    action: Optional[str] = Query(None, description="Filter by action type"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    user_id: Optional[int] = Query(None, description="Filter by user"),
    start_date: Optional[datetime] = Query(None, description="Start date filter"),
    end_date: Optional[datetime] = Query(None, description="End date filter"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[AuditLog]:
    """
    Get audit logs for an organization.

    Requires ADMIN role in the organization.
    """
    # Require admin permission
    require_org_admin(db, current_user, org_id)

    # Parse action filter
    action_enum = None
    if action:
        try:
            action_enum = AuditAction(action)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid action type: {action}"
            )

    # Query logs
    logs = AuditService.query_logs(
        db=db,
        organization_id=org_id,
        user_id=user_id,
        action=action_enum,
        resource_type=resource_type,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=skip,
    )

    return logs


@router.get("/organizations/{org_id}/users/{user_id}/activity", response_model=ActivitySummaryResponse)
def get_user_activity_summary(
    org_id: int,
    user_id: int,
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """
    Get activity summary for a user in an organization.

    Requires ADMIN role in the organization.
    """
    require_org_admin(db, current_user, org_id)

    summary = AuditService.get_user_activity_summary(db, user_id, days)
    return summary


@router.get("/organizations/{org_id}/resources/{resource_type}/{resource_id}/history", response_model=List[AuditLogResponse])
def get_resource_history(
    org_id: int,
    resource_type: str,
    resource_id: int,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[AuditLog]:
    """
    Get audit history for a specific resource.

    Shows all changes made to the resource over time.
    """
    check_org_permission(db, current_user, org_id)

    logs = AuditService.query_logs(
        db=db,
        organization_id=org_id,
        resource_type=resource_type,
        resource_id=resource_id,
        limit=limit,
    )

    return logs


@router.get("/actions", response_model=List[str])
def list_audit_actions() -> List[str]:
    """List all available audit action types."""
    return [action.value for action in AuditAction]


@router.get("/me/activity", response_model=ActivitySummaryResponse)
def get_my_activity(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Get activity summary for the current user."""
    return AuditService.get_user_activity_summary(db, current_user.id, days)


@router.get("/me/logs", response_model=List[AuditLogResponse])
def get_my_audit_logs(
    action: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[AuditLog]:
    """Get audit logs for the current user."""
    action_enum = None
    if action:
        try:
            action_enum = AuditAction(action)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid action type: {action}"
            )

    return AuditService.query_logs(
        db=db,
        user_id=current_user.id,
        action=action_enum,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=skip,
    )
