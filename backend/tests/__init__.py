"""
AURORA-NAV Backend Test Suite

Test modules:
- test_ins.py: Inertial Navigation System tests
- test_dvl.py: Doppler Velocity Log tests
- test_lbl.py: Long Baseline positioning tests
- test_modulation.py: Modulation schemes tests
- test_channel.py: Underwater channel tests
- test_api.py: API endpoint tests

Run all tests:
    pytest

Run with coverage:
    pytest --cov=app --cov-report=html

Run specific test file:
    pytest tests/test_ins.py -v

Run tests by marker:
    pytest -m navigation
    pytest -m communications
    pytest -m "not slow"
"""
