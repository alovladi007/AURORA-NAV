"""
Organization API endpoints.
Handles CRUD operations for organizations and member management.
"""
from datetime import datetime, timedelta
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.permissions import check_org_permission, require_org_admin
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.audit_log import AuditAction, AuditLog
from app.models.membership import MemberRole, Membership
from app.models.mission import Mission
from app.models.organization import Organization
from app.models.project import Project
from app.models.simulation_run import SimulationRun
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.dashboard import ActivityItem, DashboardStats, SimulationStats
from app.schemas.membership import (
    MembershipCreate,
    MembershipResponse,
    MembershipUpdate,
    MembershipWithUser,
)
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
    OrganizationWithStats,
)

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    org_data: OrganizationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Organization:
    """
    Create a new organization.

    The creating user automatically becomes an admin of the organization.
    """
    # Check if slug already exists
    existing_org = db.query(Organization).filter(Organization.slug == org_data.slug).first()
    if existing_org:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Organization slug already exists",
        )

    # Create organization
    new_org = Organization(
        name=org_data.name,
        slug=org_data.slug,
        billing_tier=org_data.billing_tier,
    )
    db.add(new_org)
    db.flush()  # Get the org ID

    # Create admin membership for creator
    membership = Membership(
        user_id=current_user.id,
        organization_id=new_org.id,
        role=MemberRole.ADMIN,
    )
    db.add(membership)

    db.commit()
    db.refresh(new_org)

    return new_org


@router.get("", response_model=list[OrganizationWithStats])
def list_organizations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[OrganizationWithStats]:
    """
    List all organizations the current user is a member of.

    Superadmins can see all organizations.
    """
    if current_user.is_superadmin:
        # Superadmins see all organizations
        orgs = db.query(Organization).offset(skip).limit(limit).all()
    else:
        # Regular users see only their organizations
        orgs = (
            db.query(Organization)
            .join(Membership)
            .filter(Membership.user_id == current_user.id)
            .offset(skip)
            .limit(limit)
            .all()
        )

    # Add statistics
    result = []
    for org in orgs:
        project_count = db.query(func.count(Project.id)).filter(Project.organization_id == org.id).scalar()
        member_count = db.query(func.count(Membership.id)).filter(Membership.organization_id == org.id).scalar()

        result.append(
            OrganizationWithStats(
                **org.__dict__,
                project_count=project_count or 0,
                member_count=member_count or 0,
            )
        )

    return result


@router.get("/{org_id}", response_model=OrganizationWithStats)
def get_organization(
    org_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OrganizationWithStats:
    """Get organization details."""
    # Check permission
    check_org_permission(db, current_user, org_id)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    # Add statistics
    project_count = db.query(func.count(Project.id)).filter(Project.organization_id == org.id).scalar()
    member_count = db.query(func.count(Membership.id)).filter(Membership.organization_id == org.id).scalar()

    return OrganizationWithStats(
        **org.__dict__,
        project_count=project_count or 0,
        member_count=member_count or 0,
    )


@router.get("/{org_id}/dashboard", response_model=DashboardStats)
def get_organization_dashboard(
    org_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardStats:
    """
    Get dashboard statistics for an organization.

    Returns aggregated metrics including project count, mission count, simulation runs,
    active members, recent activity, and simulation statistics.
    """
    # Check permission
    check_org_permission(db, current_user, org_id)

    # Verify organization exists
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    # Count total projects
    total_projects = (
        db.query(func.count(Project.id))
        .filter(Project.organization_id == org_id)
        .scalar() or 0
    )

    # Count total missions (via projects)
    total_missions = (
        db.query(func.count(Mission.id))
        .join(Project)
        .filter(Project.organization_id == org_id)
        .scalar() or 0
    )

    # Count total simulation runs (via missions -> projects)
    total_simulations = (
        db.query(func.count(SimulationRun.id))
        .join(Mission)
        .join(Project)
        .filter(Project.organization_id == org_id)
        .scalar() or 0
    )

    # Count active members
    active_members = (
        db.query(func.count(Membership.id))
        .filter(Membership.organization_id == org_id)
        .scalar() or 0
    )

    # Get recent activity from audit logs
    recent_logs = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == org_id)
        .order_by(AuditLog.timestamp.desc())
        .limit(20)
        .all()
    )

    recent_activity = []
    for log in recent_logs:
        # Map audit action to activity type
        activity_type = "other"
        description = ""

        if log.action in [AuditAction.SIMULATION_START, AuditAction.SIMULATION_COMPLETE]:
            activity_type = "simulation"
            description = f"{'Completed' if log.action == AuditAction.SIMULATION_COMPLETE else 'Started'} simulation"
            if log.resource_type:
                description += f" ({log.resource_type})"
        elif log.action == AuditAction.CREATE:
            if log.resource_type == "project":
                activity_type = "project"
                description = "Created new project"
            elif log.resource_type == "mission":
                activity_type = "mission"
                description = "Created new mission"
            else:
                description = f"Created {log.resource_type or 'resource'}"
        elif log.action == AuditAction.UPDATE:
            description = f"Updated {log.resource_type or 'resource'}"
        elif log.action == AuditAction.DELETE:
            description = f"Deleted {log.resource_type or 'resource'}"
        else:
            description = f"{log.action.value} action"

        # Get user name
        user_name = "Unknown User"
        if log.user:
            user_name = log.user.full_name or log.user.email

        recent_activity.append(
            ActivityItem(
                id=log.id,
                type=activity_type,
                description=description,
                timestamp=log.timestamp,
                user_name=user_name,
            )
        )

    # Get simulation statistics
    # Group simulations by type from the last 30 days
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    simulation_runs = (
        db.query(SimulationRun)
        .join(Mission)
        .join(Project)
        .filter(Project.organization_id == org_id)
        .filter(SimulationRun.created_at >= thirty_days_ago)
        .all()
    )

    # Count by type (extracted from parameters or summary_metrics)
    by_type: Dict[str, int] = {}
    for run in simulation_runs:
        sim_type = "Unknown"
        if run.parameters and isinstance(run.parameters, dict):
            sim_type = run.parameters.get("simulation_type", "Unknown")
        elif run.summary_metrics and isinstance(run.summary_metrics, dict):
            sim_type = run.summary_metrics.get("simulation_type", "Unknown")

        # Categorize into broad types
        if any(x in sim_type.lower() for x in ["ins", "dvl", "ekf", "lbl", "usbl", "tan"]):
            category = "Navigation"
        elif any(x in sim_type.lower() for x in ["ofdm", "modulation", "mac", "channel", "link"]):
            category = "Communications"
        elif any(x in sim_type.lower() for x in ["ml", "neural", "lstm"]):
            category = "ML"
        elif "monte" in sim_type.lower():
            category = "Monte Carlo"
        else:
            category = "Other"

        by_type[category] = by_type.get(category, 0) + 1

    # Count runs per day for the last 7 days
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    recent_sims = (
        db.query(SimulationRun)
        .join(Mission)
        .join(Project)
        .filter(Project.organization_id == org_id)
        .filter(SimulationRun.created_at >= seven_days_ago)
        .all()
    )

    # Group by day
    daily_counts: Dict[str, int] = {}
    for i in range(7):
        day = (datetime.utcnow() - timedelta(days=6-i)).strftime("%a")
        daily_counts[day] = 0

    for run in recent_sims:
        day_label = run.created_at.strftime("%a")
        if day_label in daily_counts:
            daily_counts[day_label] += 1

    timestamps = list(daily_counts.keys())
    recent_runs = list(daily_counts.values())

    simulation_stats = SimulationStats(
        by_type=by_type,
        recent_runs=recent_runs,
        timestamps=timestamps,
    )

    return DashboardStats(
        total_projects=total_projects,
        total_missions=total_missions,
        total_simulations=total_simulations,
        active_members=active_members,
        recent_activity=recent_activity,
        simulation_stats=simulation_stats,
    )


@router.patch("/{org_id}", response_model=OrganizationResponse)
def update_organization(
    org_id: int,
    org_data: OrganizationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Organization:
    """
    Update organization details.

    Requires ADMIN role.
    """
    # Check admin permission
    require_org_admin(db, current_user, org_id)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    # Update fields
    update_data = org_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(org, field, value)

    db.commit()
    db.refresh(org)

    return org


@router.delete("/{org_id}", response_model=MessageResponse)
def delete_organization(
    org_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Delete an organization.

    Requires ADMIN role. Cascades to all projects, missions, and memberships.
    """
    # Check admin permission
    require_org_admin(db, current_user, org_id)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    db.delete(org)
    db.commit()

    return MessageResponse(message="Organization deleted successfully")


# Member management endpoints

@router.get("/{org_id}/members", response_model=list[MembershipWithUser])
def list_organization_members(
    org_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MembershipWithUser]:
    """List all members of an organization."""
    # Check permission
    check_org_permission(db, current_user, org_id)

    memberships = (
        db.query(Membership)
        .filter(Membership.organization_id == org_id)
        .all()
    )

    return memberships


@router.post("/{org_id}/members", response_model=MembershipResponse, status_code=status.HTTP_201_CREATED)
def add_organization_member(
    org_id: int,
    member_data: MembershipCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Membership:
    """
    Add a member to the organization.

    Requires ADMIN role.
    """
    # Check admin permission
    require_org_admin(db, current_user, org_id)

    # Verify org_id matches
    if member_data.organization_id != org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Organization ID mismatch",
        )

    # Check if membership already exists
    existing = (
        db.query(Membership)
        .filter(
            Membership.user_id == member_data.user_id,
            Membership.organization_id == org_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is already a member of this organization",
        )

    # Create membership
    membership = Membership(
        user_id=member_data.user_id,
        organization_id=org_id,
        role=member_data.role,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)

    return membership


@router.patch("/{org_id}/members/{membership_id}", response_model=MembershipResponse)
def update_member_role(
    org_id: int,
    membership_id: int,
    member_data: MembershipUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Membership:
    """
    Update a member's role.

    Requires ADMIN role.
    """
    # Check admin permission
    require_org_admin(db, current_user, org_id)

    membership = (
        db.query(Membership)
        .filter(
            Membership.id == membership_id,
            Membership.organization_id == org_id,
        )
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Membership not found",
        )

    membership.role = member_data.role
    db.commit()
    db.refresh(membership)

    return membership


@router.delete("/{org_id}/members/{membership_id}", response_model=MessageResponse)
def remove_organization_member(
    org_id: int,
    membership_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Remove a member from the organization.

    Requires ADMIN role.
    """
    # Check admin permission
    require_org_admin(db, current_user, org_id)

    membership = (
        db.query(Membership)
        .filter(
            Membership.id == membership_id,
            Membership.organization_id == org_id,
        )
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Membership not found",
        )

    db.delete(membership)
    db.commit()

    return MessageResponse(message="Member removed successfully")
