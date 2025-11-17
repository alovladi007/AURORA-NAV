"""
Permission checking utilities for RBAC.
"""
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.membership import Membership, MemberRole
from app.models.organization import Organization


def check_org_permission(
    db: Session,
    user: User,
    org_id: int,
    required_roles: list[MemberRole] | None = None,
) -> Membership:
    """
    Check if user has permission to access an organization.

    Args:
        db: Database session
        user: Current authenticated user
        org_id: Organization ID to check
        required_roles: List of acceptable roles (None means any membership is ok)

    Returns:
        User's membership in the organization

    Raises:
        HTTPException: If user doesn't have access or doesn't have required role
    """
    # Superadmins bypass all checks
    if user.is_superadmin:
        # Create a dummy membership for superadmins
        membership = (
            db.query(Membership)
            .filter(Membership.organization_id == org_id, Membership.user_id == user.id)
            .first()
        )
        if not membership:
            # Verify org exists
            org = db.query(Organization).filter(Organization.id == org_id).first()
            if not org:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Organization not found",
                )
            # Return a dummy admin membership for superadmins
            return Membership(
                user_id=user.id,
                organization_id=org_id,
                role=MemberRole.ADMIN,
            )
        return membership

    # Check membership
    membership = (
        db.query(Membership)
        .filter(Membership.organization_id == org_id, Membership.user_id == user.id)
        .first()
    )

    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have access to this organization",
        )

    # Check role if specified
    if required_roles and membership.role not in required_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient permissions. Required roles: {[r.value for r in required_roles]}",
        )

    return membership


def require_org_admin(db: Session, user: User, org_id: int) -> Membership:
    """Require user to be an admin of the organization."""
    return check_org_permission(db, user, org_id, required_roles=[MemberRole.ADMIN])


def require_org_engineer(db: Session, user: User, org_id: int) -> Membership:
    """Require user to be at least an engineer (admin or engineer) of the organization."""
    return check_org_permission(
        db, user, org_id, required_roles=[MemberRole.ADMIN, MemberRole.ENGINEER]
    )
