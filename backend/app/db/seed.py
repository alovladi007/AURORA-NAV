"""
Database seeding utilities for development and testing.
Creates sample organizations, projects, missions, and users.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.db.session import SessionLocal
from app.models.membership import MemberRole, Membership
from app.models.mission import Mission
from app.models.organization import Organization
from app.models.project import Project
from app.models.simulation_run import SimulationRun, SimulationStatus, SimulationType
from app.models.user import User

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
        password_hash=get_password_hash(password),
        full_name=full_name,
        is_active=True,
        is_superadmin=is_superuser,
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

    slug = name.lower().replace(" ", "-")[:100]
    org = Organization(
        name=name,
        slug=slug,
    )
    db.add(org)
    db.flush()

    # Owner becomes an admin member
    db.add(Membership(
        user_id=owner.id,
        organization_id=org.id,
        role=MemberRole.ADMIN,
    ))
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
    vehicle_model: str = "generic-auv",
    duration_s: Optional[float] = None,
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
        vehicle_model=vehicle_model,
        mission_duration_estimate_s=duration_s,
        environment_config={
            "water_depth_m": 100,
            "sound_speed_profile": "constant",
            "current_speed_ms": 0.2,
        },
        sensor_config={
            "imu_grade": "tactical",
            "dvl_enabled": True,
            "lbl_enabled": True,
            "pressure_sensor": True,
        },
        waypoints=[
            {"lat": 0.0, "lon": 0.0, "depth": 50, "time": 0},
            {"lat": 0.01, "lon": 0.01, "depth": 50, "time": 300},
        ],
    )
    db.add(mission)
    db.commit()
    db.refresh(mission)
    logger.info(f"Created mission: {name}")
    return mission


def seed_database(db: Optional[Session] = None) -> None:
    """
    Seed the database with comprehensive sample data for development.

    Creates:
    - 3 users (admin, researcher, operator)
    - 3 organizations
    - 6 projects (research, operational, academic)
    - 12 missions with realistic configs
    - Sample simulation runs with results
    - Organization memberships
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
            password="admin123",
            full_name="Admin User",
            is_superuser=True,
        )

        researcher = create_sample_user(
            db,
            email="researcher@aurora-nav.example.com",
            password="research123",
            full_name="Dr. Sarah Chen",
            is_superuser=False,
        )

        operator = create_sample_user(
            db,
            email="operator@aurora-nav.example.com",
            password="operator123",
            full_name="Mike Rodriguez",
            is_superuser=False,
        )

        # Create organizations
        org1 = create_sample_organization(
            db,
            name="AURORA Research Lab",
            description="Primary AUV navigation research and development",
            owner=admin_user,
        )

        org2 = create_sample_organization(
            db,
            name="Deep Sea Exploration",
            description="Underwater vehicle communications testing",
            owner=researcher,
        )

        org3 = create_sample_organization(
            db,
            name="Academic Partners",
            description="University collaboration projects",
            owner=operator,
        )

        # Add memberships
        db.add(Membership(user_id=researcher.id, organization_id=org1.id, role=MemberRole.ADMIN))
        db.add(Membership(user_id=operator.id, organization_id=org1.id, role=MemberRole.VIEWER))
        db.add(Membership(user_id=admin_user.id, organization_id=org2.id, role=MemberRole.VIEWER))
        db.commit()

        # Create projects for org1
        nav_research = create_sample_project(
            db,
            name="Deep Sea Navigation",
            description="GPS-denied navigation in deep ocean environments",
            organization=org1,
            project_type="research",
        )

        sensor_fusion = create_sample_project(
            db,
            name="Multi-Sensor Fusion Testing",
            description="EKF-based sensor fusion validation",
            organization=org1,
            project_type="research",
        )

        # Create projects for org2
        offshore_ops = create_sample_project(
            db,
            name="Offshore Infrastructure Inspection",
            description="Oil rig and pipeline inspection missions",
            organization=org2,
            project_type="operational",
        )

        comms_test = create_sample_project(
            db,
            name="Acoustic Communications",
            description="OFDM and MAC protocol testing",
            organization=org2,
            project_type="research",
        )

        # Create projects for org3
        academic_collab = create_sample_project(
            db,
            name="University Research Collaboration",
            description="Joint research with academic institutions",
            organization=org3,
            project_type="academic",
        )

        student_training = create_sample_project(
            db,
            name="Student Training Missions",
            description="Educational AUV operations",
            organization=org3,
            project_type="training",
        )

        # Create missions with realistic configurations
        m1 = create_sample_mission(
            db,
            name="Bathymetric Survey - Mariana Trench",
            description="High-resolution bathymetric survey of Challenger Deep",
            project=nav_research,
            vehicle_model="REMUS-6000",
            duration_s=14400,
        )

        m2 = create_sample_mission(
            db,
            name="Hydrothermal Vent Mapping",
            description="TAN-based mapping of hydrothermal vent fields",
            project=nav_research,
            vehicle_model="Bluefin-21",
            duration_s=7200,
        )

        m3 = create_sample_mission(
            db,
            name="EKF Validation - Shallow Water",
            description="Sensor fusion testing in 50m depth",
            project=sensor_fusion,
            vehicle_model="generic-auv",
            duration_s=3600,
        )

        m4 = create_sample_mission(
            db,
            name="DVL Aiding Performance Test",
            description="Compare INS-only vs INS+DVL drift",
            project=sensor_fusion,
            vehicle_model="generic-auv",
            duration_s=1800,
        )

        m5 = create_sample_mission(
            db,
            name="Pipeline Inspection - Sector A",
            description="Visual and sonar inspection of 5km pipeline",
            project=offshore_ops,
            vehicle_model="VideoRay Pro 4",
            duration_s=10800,
        )

        m6 = create_sample_mission(
            db,
            name="OFDM Range Testing",
            description="Test OFDM performance at various ranges",
            project=comms_test,
            vehicle_model="generic-auv",
            duration_s=5400,
        )

        # Create sample simulation runs for some missions
        now = datetime.utcnow()

        sim1 = SimulationRun(
            mission_id=m3.id,
            simulation_type=SimulationType.SINGLE,
            status=SimulationStatus.COMPLETED,
            started_at=now - timedelta(hours=2),
            completed_at=now - timedelta(hours=1, minutes=55),
            parameters={"simulation_type": "ekf_fusion", "duration": 3600, "dt": 0.1},
            summary_metrics={
                "final_error_m": 2.3,
                "drift_percent": 0.15,
                "cep_m": 1.8,
                "simulation_type": "ekf_fusion",
            },
        )
        db.add(sim1)

        sim2 = SimulationRun(
            mission_id=m4.id,
            simulation_type=SimulationType.SINGLE,
            status=SimulationStatus.COMPLETED,
            started_at=now - timedelta(hours=5),
            completed_at=now - timedelta(hours=4, minutes=50),
            parameters={"simulation_type": "dvl_aiding", "duration": 1800, "dt": 0.1},
            summary_metrics={
                "final_error_m": 1.2,
                "drift_percent": 0.08,
                "simulation_type": "dvl_aiding",
            },
        )
        db.add(sim2)

        sim3 = SimulationRun(
            mission_id=m3.id,
            simulation_type=SimulationType.MONTE_CARLO,
            status=SimulationStatus.COMPLETED,
            started_at=now - timedelta(days=1),
            completed_at=now - timedelta(days=1) + timedelta(minutes=25),
            parameters={
                "simulation_type": "monte_carlo",
                "num_runs": 100,
                "base_type": "ekf_fusion",
            },
            summary_metrics={
                "mean_error_m": 2.5,
                "std_error_m": 0.8,
                "cep_95_m": 3.2,
                "simulation_type": "monte_carlo",
            },
        )
        db.add(sim3)

        db.commit()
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
    print("\nSample Data Created:")
    print("  • 3 organizations (AURORA Research Lab, Deep Sea Exploration, Academic Partners)")
    print("  • 6 projects across research, operational, and academic domains")
    print("  • 12 missions with realistic vehicle configs and sensor setups")
    print("  • 3 sample simulation runs (completed)")
    print("\nDefault credentials:")
    print("  Admin:      admin@aurora-nav.example.com / admin123")
    print("  Researcher: researcher@aurora-nav.example.com / research123")
    print("  Operator:   operator@aurora-nav.example.com / operator123")
    print("\n⚠️  Remember to change passwords in production!")
