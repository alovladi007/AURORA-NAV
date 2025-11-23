"""
Integration tests for AURORA-NAV API endpoints.

Tests:
- Authentication flow (signup, login, token refresh)
- Organization CRUD operations
- Project management
- Mission configuration
- Simulation execution
- ML model inference

Requires a test database.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Import app and models
import sys
from pathlib import Path
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))

from app.main import app
from app.core.database import Base, get_db
from app.models.user import User
from app.models.organization import Organization
from app.core.security import get_password_hash


# Test database setup
SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    """Create a fresh database session for each test."""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    """Create a test client with overridden database dependency."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(db_session):
    """Create a test user in the database."""
    user = User(
        email="test@example.com",
        hashed_password=get_password_hash("testpassword123"),
        full_name="Test User",
        is_active=True
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def test_organization(db_session, test_user):
    """Create a test organization."""
    org = Organization(
        name="Test Organization",
        description="Organization for testing",
        owner_id=test_user.id
    )
    db_session.add(org)
    db_session.commit()
    db_session.refresh(org)
    return org


@pytest.fixture
def auth_headers(client, test_user):
    """Get authentication headers for test user."""
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "test@example.com",
            "password": "testpassword123"
        }
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.integration
class TestAuthentication:
    """Test authentication endpoints."""

    def test_signup_success(self, client):
        """Test successful user registration."""
        response = client.post(
            "/api/v1/auth/signup",
            json={
                "email": "newuser@example.com",
                "password": "SecurePassword123!",
                "full_name": "New User"
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["full_name"] == "New User"
        assert "id" in data

    def test_signup_duplicate_email(self, client, test_user):
        """Test signup with duplicate email fails."""
        response = client.post(
            "/api/v1/auth/signup",
            json={
                "email": "test@example.com",
                "password": "AnotherPassword123!",
                "full_name": "Duplicate User"
            }
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()

    def test_login_success(self, client, test_user):
        """Test successful login."""
        response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "test@example.com",
                "password": "testpassword123"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    def test_login_invalid_credentials(self, client, test_user):
        """Test login with invalid credentials."""
        response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "test@example.com",
                "password": "wrongpassword"
            }
        )
        assert response.status_code == 401
        assert "incorrect" in response.json()["detail"].lower()

    def test_get_current_user(self, client, auth_headers, test_user):
        """Test getting current user profile."""
        response = client.get(
            "/api/v1/auth/me",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        assert data["full_name"] == test_user.full_name

    def test_unauthorized_access(self, client):
        """Test accessing protected endpoint without auth."""
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 401


@pytest.mark.integration
class TestOrganizations:
    """Test organization management endpoints."""

    def test_create_organization(self, client, auth_headers):
        """Test creating a new organization."""
        response = client.post(
            "/api/v1/organizations",
            headers=auth_headers,
            json={
                "name": "My Organization",
                "description": "Test organization"
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "My Organization"
        assert data["description"] == "Test organization"
        assert "id" in data

    def test_list_organizations(self, client, auth_headers, test_organization):
        """Test listing user's organizations."""
        response = client.get(
            "/api/v1/organizations",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert any(org["id"] == test_organization.id for org in data)

    def test_get_organization(self, client, auth_headers, test_organization):
        """Test getting organization details."""
        response = client.get(
            f"/api/v1/organizations/{test_organization.id}",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == test_organization.id
        assert data["name"] == test_organization.name

    def test_update_organization(self, client, auth_headers, test_organization):
        """Test updating organization."""
        response = client.put(
            f"/api/v1/organizations/{test_organization.id}",
            headers=auth_headers,
            json={
                "name": "Updated Organization",
                "description": "Updated description"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Organization"
        assert data["description"] == "Updated description"

    def test_delete_organization(self, client, auth_headers, test_organization):
        """Test deleting organization."""
        response = client.delete(
            f"/api/v1/organizations/{test_organization.id}",
            headers=auth_headers
        )
        assert response.status_code == 204

        # Verify deletion
        get_response = client.get(
            f"/api/v1/organizations/{test_organization.id}",
            headers=auth_headers
        )
        assert get_response.status_code == 404


@pytest.mark.integration
class TestProjects:
    """Test project management endpoints."""

    def test_create_project(self, client, auth_headers, test_organization):
        """Test creating a new project."""
        response = client.post(
            f"/api/v1/organizations/{test_organization.id}/projects",
            headers=auth_headers,
            json={
                "name": "Test Project",
                "description": "Project for integration testing",
                "settings": {
                    "default_depth": 100.0,
                    "default_duration": 3600
                }
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Project"
        assert data["organization_id"] == test_organization.id

    def test_list_projects(self, client, auth_headers, test_organization):
        """Test listing organization projects."""
        # Create a project first
        client.post(
            f"/api/v1/organizations/{test_organization.id}/projects",
            headers=auth_headers,
            json={"name": "Project 1", "description": "First project"}
        )

        response = client.get(
            f"/api/v1/organizations/{test_organization.id}/projects",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1


@pytest.mark.integration
class TestMissions:
    """Test mission configuration endpoints."""

    def test_create_mission(self, client, auth_headers, test_organization):
        """Test creating a mission."""
        # First create a project
        project_response = client.post(
            f"/api/v1/organizations/{test_organization.id}/projects",
            headers=auth_headers,
            json={"name": "Mission Project", "description": "Project for missions"}
        )
        project_id = project_response.json()["id"]

        # Create mission
        response = client.post(
            f"/api/v1/projects/{project_id}/missions",
            headers=auth_headers,
            json={
                "name": "Test Mission",
                "description": "Integration test mission",
                "vehicle_config": {
                    "length": 3.0,
                    "diameter": 0.5,
                    "mass": 200.0
                },
                "sensor_config": {
                    "imu": {"gyro_noise": 0.01, "accel_noise": 0.001},
                    "dvl": {"velocity_noise": 0.005},
                    "depth": {"noise_std": 0.1}
                },
                "waypoints": [
                    {"x": 0, "y": 0, "z": -50},
                    {"x": 100, "y": 0, "z": -50},
                    {"x": 100, "y": 100, "z": -50}
                ],
                "duration_seconds": 1800
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Mission"
        assert data["project_id"] == project_id
        assert len(data["waypoints"]) == 3


@pytest.mark.integration
@pytest.mark.slow
class TestSimulations:
    """Test simulation execution endpoints."""

    def test_run_ins_simulation(self, client, auth_headers):
        """Test running INS drift simulation."""
        response = client.post(
            "/api/v1/simulations/ins/drift",
            headers=auth_headers,
            json={
                "duration_seconds": 60,
                "imu_grade": "tactical",
                "sample_rate_hz": 100,
                "trajectory": {
                    "velocity": [1.0, 0.5, 0.0],
                    "turn_rate": 0.1
                }
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "time" in data
        assert "position_error" in data
        assert "velocity_error" in data
        assert len(data["time"]) > 0

    def test_run_dvl_simulation(self, client, auth_headers):
        """Test running DVL measurement simulation."""
        response = client.post(
            "/api/v1/simulations/dvl/measurements",
            headers=auth_headers,
            json={
                "duration_seconds": 30,
                "true_velocity": [1.5, 0.5, 0.1],
                "altitude": 20.0,
                "noise_level": 0.005
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "time" in data
        assert "measured_velocity" in data
        assert "true_velocity" in data

    def test_run_lbl_positioning(self, client, auth_headers):
        """Test LBL acoustic positioning simulation."""
        response = client.post(
            "/api/v1/simulations/lbl/positioning",
            headers=auth_headers,
            json={
                "transponders": [
                    {"x": -500, "y": -500, "z": 0},
                    {"x": 500, "y": -500, "z": 0},
                    {"x": 500, "y": 500, "z": 0},
                    {"x": -500, "y": 500, "z": 0}
                ],
                "vehicle_trajectory": {
                    "start": [0, 0, -50],
                    "end": [400, 400, -50],
                    "duration": 300
                },
                "range_noise_std": 0.5
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "time" in data
        assert "position" in data
        assert "gdop" in data


@pytest.mark.integration
class TestCommunications:
    """Test communications simulation endpoints."""

    def test_modulation_ber(self, client, auth_headers):
        """Test modulation BER analysis."""
        response = client.post(
            "/api/v1/comms/modulation/ber",
            headers=auth_headers,
            json={
                "modulation_type": "QPSK",
                "snr_range_db": [0, 20],
                "num_points": 21,
                "num_symbols": 10000
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "snr_db" in data
        assert "ber" in data
        assert len(data["snr_db"]) == 21

    def test_underwater_channel(self, client, auth_headers):
        """Test underwater channel model."""
        response = client.post(
            "/api/v1/comms/channel/model",
            headers=auth_headers,
            json={
                "range_m": 1000,
                "depth_m": 50,
                "frequency_khz": 25,
                "num_paths": 5,
                "doppler_hz": 10
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "impulse_response" in data
        assert "delay_spread" in data
        assert "coherence_bandwidth" in data

    def test_link_budget(self, client, auth_headers):
        """Test link budget calculation."""
        response = client.post(
            "/api/v1/comms/link/budget",
            headers=auth_headers,
            json={
                "range_m": 2000,
                "frequency_khz": 25,
                "transmit_power_db": 190,
                "tx_gain_db": 10,
                "rx_gain_db": 10,
                "bandwidth_hz": 10000
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "received_power_db" in data
        assert "noise_power_db" in data
        assert "snr_db" in data
        assert "path_loss_db" in data


@pytest.mark.integration
class TestMachineLearning:
    """Test ML model inference endpoints."""

    def test_channel_prediction(self, client, auth_headers):
        """Test channel prediction endpoint."""
        response = client.post(
            "/api/v1/ml/channel/predict",
            headers=auth_headers,
            json={
                "recent_measurements": [
                    {
                        "coherence_bandwidth_hz": 8500,
                        "delay_spread_s": 0.002,
                        "doppler_spread_hz": 5,
                        "snr_db": 15
                    }
                    for _ in range(10)
                ],
                "prediction_horizon": 5
            }
        )
        # May return 200 if model loaded, or 503 if not available
        assert response.status_code in [200, 503]

        if response.status_code == 200:
            data = response.json()
            assert "predicted_states" in data
            assert len(data["predicted_states"]) == 5

    def test_ins_error_correction(self, client, auth_headers):
        """Test INS error correction endpoint."""
        response = client.post(
            "/api/v1/ml/ins/correct",
            headers=auth_headers,
            json={
                "ins_state": {
                    "position": [100, 50, -50],
                    "velocity": [1.5, 0.5, 0.0],
                    "orientation": [0, 0, 0]
                },
                "sensor_measurements": {
                    "accelerometer": [0.1, 0.05, -9.81],
                    "gyroscope": [0.01, 0.01, 0.02],
                    "time_since_update": 60
                }
            }
        )
        assert response.status_code in [200, 503]

        if response.status_code == 200:
            data = response.json()
            assert "corrected_position" in data
            assert "confidence" in data

    def test_anomaly_detection(self, client, auth_headers):
        """Test sensor anomaly detection."""
        response = client.post(
            "/api/v1/ml/anomaly/detect",
            headers=auth_headers,
            json={
                "sensor_readings": {
                    "imu": [0.1, 0.05, -9.81, 0.01, 0.01, 0.02],
                    "dvl": [1.5, 0.5, 0.0],
                    "depth": 50.2,
                    "timestamp": "2024-01-01T12:00:00Z"
                },
                "historical_data": [
                    {
                        "imu": [0.1, 0.05, -9.81, 0.01, 0.01, 0.02],
                        "dvl": [1.5, 0.5, 0.0],
                        "depth": 50.0
                    }
                    for _ in range(100)
                ]
            }
        )
        assert response.status_code in [200, 503]

        if response.status_code == 200:
            data = response.json()
            assert "is_anomalous" in data
            assert "anomaly_score" in data
            assert "affected_sensors" in data


@pytest.mark.integration
class TestHealthAndStatus:
    """Test health check and status endpoints."""

    def test_health_check(self, client):
        """Test health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    def test_api_version(self, client):
        """Test API version endpoint."""
        response = client.get("/api/v1/version")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "environment" in data


@pytest.mark.integration
class TestErrorHandling:
    """Test API error handling."""

    def test_404_not_found(self, client, auth_headers):
        """Test 404 for non-existent resources."""
        response = client.get(
            "/api/v1/organizations/99999",
            headers=auth_headers
        )
        assert response.status_code == 404

    def test_422_validation_error(self, client, auth_headers):
        """Test validation errors."""
        response = client.post(
            "/api/v1/simulations/ins/drift",
            headers=auth_headers,
            json={
                "duration_seconds": -100,  # Invalid negative duration
                "imu_grade": "invalid_grade"  # Invalid enum value
            }
        )
        assert response.status_code == 422

    def test_rate_limiting(self, client, auth_headers):
        """Test rate limiting (if implemented)."""
        # Make multiple rapid requests
        responses = []
        for _ in range(100):
            resp = client.get("/api/v1/auth/me", headers=auth_headers)
            responses.append(resp.status_code)

        # May return 429 if rate limiting is active
        # Otherwise all should be 200
        assert all(status in [200, 429] for status in responses)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "integration"])
