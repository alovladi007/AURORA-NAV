"""
Pytest configuration and fixtures for AURORA-NAV backend tests.

Provides:
- Database fixtures for testing
- Common test data
- Utility functions
"""
import os
import sys
from pathlib import Path

import pytest

# Add parent directory to path to import app modules
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))

# Provide required settings for tests that import app.main / app.core.config
# (set BEFORE any app import so pydantic-settings picks them up).
os.environ.setdefault("DATABASE_URL", "postgresql://aurora:aurora_test@localhost:5432/aurora_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")


@pytest.fixture
def sample_imu_config():
    """Sample IMU configuration for testing."""
    from app.sim.ins import IMUConfig

    return IMUConfig(
        gyro_noise_density=0.01,
        accel_noise_density=0.001,
        gyro_bias_instability=0.001,
        accel_bias_instability=0.0001
    )


@pytest.fixture
def sample_dvl_config():
    """Sample DVL configuration for testing."""
    from app.sim.dvl import DVLConfig

    return DVLConfig(
        velocity_noise_std_ms=0.005,
        max_altitude_m=100.0,
        min_altitude_m=2.0
    )


@pytest.fixture
def sample_lbl_config():
    """Sample LBL configuration for testing."""
    from app.sim.lbl import LBLConfig

    return LBLConfig(
        num_transponders=4,
        range_noise_std_m=0.5
    )


@pytest.fixture
def sample_transponder_positions():
    """Sample transponder positions for LBL testing."""
    import numpy as np

    # Square array
    baseline = 1000.0
    return [
        np.array([-baseline/2, -baseline/2, 0.0]),
        np.array([baseline/2, -baseline/2, 0.0]),
        np.array([baseline/2, baseline/2, 0.0]),
        np.array([-baseline/2, baseline/2, 0.0]),
    ]


@pytest.fixture
def sample_channel_config():
    """Sample underwater channel configuration."""
    from app.sim.comms.underwater_channel import UnderwaterChannelParams

    return UnderwaterChannelParams()


@pytest.fixture
def random_seed():
    """Fix random seed for reproducible tests."""
    import numpy as np

    np.random.seed(42)
    yield 42
    # Reset random state after test
    np.random.seed(None)


# Markers for test categories
def pytest_configure(config):
    """Configure custom pytest markers."""
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests"
    )
    config.addinivalue_line(
        "markers", "unit: marks tests as unit tests"
    )
    config.addinivalue_line(
        "markers", "navigation: marks tests for navigation modules"
    )
    config.addinivalue_line(
        "markers", "communications: marks tests for communications modules"
    )
