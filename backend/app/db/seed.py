"""
Database seeding utilities for development and testing.
Creates sample organizations, projects, missions, and users.
"""
from sqlalchemy.orm import Session
from sqlalchemy import select
from typing import Optional
import logging

from app.models.user import User
from app.models.organization import Organization
from app.models.project import Project
from app.models.mission import Mission
from app.core.security import get_password_hash
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


def create_sample_user(
    db: Session,
    email: str,
    password: str,
    full_name: str,
    is_superuser: bool = False
) -> User:
    """Create a sample user if it doesn't exist."""
    stmt = select(User).where(User.email == email)
    existing_user = db.execute(stmt).scalar_one_or_none()

    if existing_user:
        logger.info(f"User {email} already exists")
        return existing_user

    user = User(
        email=email,
        hashed_password=get_password_hash(password),
        full_name=full_name,
        is_active=True,
        is_superuser=is_superuser,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info(f"Created user: {email}")
    return user


def create_sample_organization(
    db: Session,
    name: str,
    description: str,
    owner: User
) -> Organization:
    """Create a sample organization if it doesn't exist."""
    stmt = select(Organization).where(Organization.name == name)
    existing_org = db.execute(stmt).scalar_one_or_none()

    if existing_org:
        logger.info(f"Organization {name} already exists")
        return existing_org

    org = Organization(
        name=name,
        description=description,
        owner_id=owner.id,
    )
    db.add(org)
    db.commit()
    db.refresh(org)
    logger.info(f"Created organization: {name}")
    return org


def create_sample_project(
    db: Session,
    name: str,
    description: str,
    organization: Organization,
    project_type: str = "research"
) -> Project:
    """Create a sample project if it doesn't exist."""
    stmt = select(Project).where(
        Project.name == name,
        Project.organization_id == organization.id
    )
    existing_project = db.execute(stmt).scalar_one_or_none()

    if existing_project:
        logger.info(f"Project {name} already exists")
        return existing_project

    project = Project(
        name=name,
        description=description,
        organization_id=organization.id,
        project_type=project_type,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    logger.info(f"Created project: {name}")
    return project


def create_sample_mission(
    db: Session,
    name: str,
    description: str,
    project: Project,
    mission_type: str = "survey"
) -> Mission:
    """Create a sample mission if it doesn't exist."""
    stmt = select(Mission).where(
        Mission.name == name,
        Mission.project_id == project.id
    )
    existing_mission = db.execute(stmt).scalar_one_or_none()

    if existing_mission:
        logger.info(f"Mission {name} already exists")
        return existing_mission

    mission = Mission(
        name=name,
        description=description,
        project_id=project.id,
        mission_type=mission_type,
        status="planned",
    )
    db.add(mission)
    db.commit()
    db.refresh(mission)
    logger.info(f"Created mission: {name}")
    return mission


def seed_database(db: Optional[Session] = None) -> None:
    """
    Seed the database with sample data for development.

    Creates:
    - 2 users (admin and regular user)
    - 1 organization
    - 2 projects (research and operational)
    - 4 missions (survey, inspection, mapping, search)
    """
    if db is None:
        db = SessionLocal()
        close_session = True
    else:
        close_session = False

    try:
        logger.info("Starting database seeding...")

        # Create users
        admin_user = create_sample_user(
            db,
            email="admin@aurora-nav.example.com",
            password="admin123",  # Change in production!
            full_name="Admin User",
            is_superuser=True,
        )

        regular_user = create_sample_user(
            db,
            email="user@aurora-nav.example.com",
            password="user123",  # Change in production!
            full_name="Test User",
            is_superuser=False,
        )

        # Create organization
        org = create_sample_organization(
            db,
            name="Ocean Research Institute",
            description="Leading underwater robotics research organization",
            owner=admin_user,
        )

        # Create projects
        research_project = create_sample_project(
            db,
            name="Deep Sea Navigation",
            description="Research project for GPS-denied navigation in deep ocean environments",
            organization=org,
            project_type="research",
        )

        operational_project = create_sample_project(
            db,
            name="Offshore Infrastructure Inspection",
            description="Operational project for oil rig and pipeline inspection",
            organization=org,
            project_type="operational",
        )

        # Create missions for research project
        create_sample_mission(
            db,
            name="Bathymetric Survey - Mariana Trench",
            description="High-resolution bathymetric survey of Challenger Deep region",
            project=research_project,
            mission_type="survey",
        )

        create_sample_mission(
            db,
            name="Hydrothermal Vent Mapping",
            description="TAN-based mapping of hydrothermal vent fields",
            project=research_project,
            mission_type="mapping",
        )

        # Create missions for operational project
        create_sample_mission(
            db,
            name="Pipeline Inspection - Sector A",
            description="Visual and sonar inspection of subsea pipeline network",
            project=operational_project,
            mission_type="inspection",
        )

        create_sample_mission(
            db,
            name="Search and Recovery - ROV Tools",
            description="Search for lost ROV tools near Platform 7",
            project=operational_project,
            mission_type="search",
        )

        logger.info("Database seeding completed successfully!")

    except Exception as e:
        logger.error(f"Database seeding failed: {e}")
        raise
    finally:
        if close_session:
            db.close()


if __name__ == "__main__":
    """Run seeding script directly."""
    import sys
    from pathlib import Path

    # Add backend directory to path
    backend_dir = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(backend_dir))

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Run seeding
    seed_database()
    print("\n✅ Database seeded successfully!")
    print("\nDefault credentials:")
    print("  Admin: admin@aurora-nav.example.com / admin123")
    print("  User:  user@aurora-nav.example.com / user123")
    print("\n⚠️  Remember to change passwords in production!")
