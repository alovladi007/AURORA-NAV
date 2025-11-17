"""
Organization API endpoints.
Handles CRUD operations for organizations and member management.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.permissions import check_org_permission, require_org_admin
from app.db.session import get_db
from app.models.user import User
from app.models.organization import Organization
from app.models.membership import Membership, MemberRole
from app.models.project import Project
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationUpdate,
    OrganizationResponse,
    OrganizationWithStats,
)
from app.schemas.membership import (
    MembershipResponse,
    MembershipWithUser,
    MembershipCreate,
    MembershipUpdate,
)
from app.schemas.common import PaginatedResponse, MessageResponse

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
