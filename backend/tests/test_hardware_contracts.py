"""Exercise process-local sensor contracts without serial, network or database access."""

import os
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import hardware
from app.core.security import get_optional_user
from app.drivers import (
    OperationMode,
    SensorConfig,
    SensorManager,
    SensorManagerConfig,
    SensorType,
    SerialSensorDriver,
)

ADMIN = SimpleNamespace(is_active=True, is_superadmin=True)
MEMBER = SimpleNamespace(is_active=True, is_superadmin=False)
INACTIVE = SimpleNamespace(is_active=False, is_superadmin=True)


class InertSerialDriver(SerialSensorDriver):
    def connect(self):
        raise AssertionError("Tests must never open a device")

    def parse_message(self, data):
        raise AssertionError("Tests must never read a device")


@pytest.fixture
def session(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(hardware, "_sensor_manager", None)
    monkeypatch.setitem(SensorManager.INS_DRIVERS, "kvh", InertSerialDriver)
    monkeypatch.setitem(SensorManager.INS_DRIVERS, "sbg", InertSerialDriver)
    for key in ("INS_DRIVER", "DVL_DRIVER", "MODEM_DRIVER"):
        monkeypatch.delenv(key, raising=False)
    identity = SimpleNamespace(user=None)
    app = FastAPI()
    app.include_router(hardware.router)
    app.dependency_overrides[get_optional_user] = lambda: identity.user
    with TestClient(app) as client:
        yield client, identity
    if hardware._sensor_manager is not None:
        hardware._sensor_manager.disconnect()


def test_public_registry_and_simulation(session, monkeypatch, tmp_path):
    client, _ = session
    drivers = client.get("/hardware/drivers").json()
    for key, registry in SensorManager.driver_registry().items():
        assert set(drivers[f"{key}_drivers"]) == set(registry)
        assert not {"benthos", "linkquest"} & set(registry)
    assert "Python manager only" in drivers["dvl_drivers"]["nortek"]

    monkeypatch.setenv("INS_DRIVER", "unknown")
    response = client.post("/hardware/init", json={"imu_grade": "navigation"})
    assert response.status_code == 200
    simulated = dict.fromkeys(("ins", "dvl", "modem"), "simulated")
    assert response.json()["drivers"] == simulated
    assert client.post("/hardware/connect").json()["success"]
    assert client.get("/hardware/health").json()["drivers"] == simulated
    assert not (tmp_path / "sensor_log.jsonl").exists()
    state = "/hardware/simulate/state"
    assert client.post(state, json={"velocity": [1, 2]}).status_code == 422
    assert client.post(state, json={"velocity": [1, 2, 3]}).status_code == 200
    assert client.post(state, json={"altitude": 0}).status_code == 200
    manager = hardware._sensor_manager
    assert manager.dvl.true_altitude == 0
    assert manager.dvl.true_velocity == manager.ins.true_velocity == [1, 2, 3]
    assert client.post("/hardware/disconnect").json()["success"]


@pytest.mark.parametrize(
    "payload",
    [
        {"mode": "unknown"},
        {"imu_grade": "unknown"},
        {"update_rate_hz": 0},
        {"ins_driver": "sbg"},
        {"dvl_driver": "linkquest"},
        {"modem_driver": "benthos"},
        {"mode": "hardware"},
        {"mode": "hardware", "ins_driver": "kvh"},
        {"mode": "hardware", "ins_driver": "simulated", "ins_port": "inert"},
        {"mode": "hardware", "ins_driver": "phins", "ins_port": "inert"},
        {"mode": "hardware", "dvl_driver": "nortek", "dvl_port": "inert"},
        {"mode": "hardware", "dvl_driver": "linkquest", "dvl_port": "inert"},
        {"mode": "hardware", "modem_driver": "benthos", "modem_ip": "example.invalid"},
        {"mode": "hybrid", "ins_port": "inert", "ins_driver": "sbg"},
        {"mode": "hybrid", "use_hardware_ins": True},
    ],
)
def test_invalid_configuration_preserves_running_simulation(session, payload):
    client, identity = session
    assert client.post("/hardware/init", json={}).status_code == 200
    assert client.post("/hardware/connect").status_code == 200
    original = hardware._sensor_manager
    identity.user = ADMIN
    assert client.post("/hardware/init", json=payload).status_code == 422
    assert hardware._sensor_manager is original
    assert original.ins.is_connected


def test_overrides_are_per_request_and_invalid_deployment_driver_fails_closed(session, monkeypatch):
    client, identity = session
    identity.user = ADMIN
    monkeypatch.setenv("INS_DRIVER", "sbg")
    config = {"mode": "hardware", "ins_port": "inert"}
    explicit = client.post("/hardware/init", json={**config, "ins_driver": "kvh"})
    assert explicit.json()["drivers"] == {"ins": "kvh"}
    assert explicit.json()["sensors"] == {"ins": True, "dvl": False, "modem": False}
    assert os.environ["INS_DRIVER"] == "sbg"
    assert client.post("/hardware/init", json=config).json()["drivers"] == {"ins": "sbg"}
    monkeypatch.setenv("INS_DRIVER", "unknown")
    assert client.post("/hardware/init", json=config).status_code == 422
    assert client.get("/hardware/health").json()["drivers"] == {"ins": "sbg"}
    assert client.post("/hardware/simulate/state", json={}).status_code == 409


@pytest.mark.parametrize("user,code", [(None, 401), (MEMBER, 403), (INACTIVE, 401)])
@pytest.mark.parametrize("mode", ["hardware", "hybrid"])
def test_authorize_before_entering_using_or_replacing_private_session(session, user, code, mode):
    client, identity = session
    config = {"mode": mode}
    if mode == "hardware":
        config.update(ins_driver="sbg", ins_port="inert")
    assert client.post("/hardware/init", json={}).status_code == 200
    simulation = hardware._sensor_manager
    identity.user = user
    assert client.post("/hardware/init", json=config).status_code == code
    assert hardware._sensor_manager is simulation
    identity.user = ADMIN
    assert client.post("/hardware/init", json=config).status_code == 200
    restricted = hardware._sensor_manager
    identity.user = user
    for route in ("init", "start", "stop", "connect", "disconnect", "simulate/state"):
        assert client.post(f"/hardware/{route}", json={}).status_code == code
    for route in ("health", "read/ins", "read/dvl", "read/modem", "read/all"):
        assert client.get(f"/hardware/{route}").status_code == code
    with pytest.raises(HTTPException) as denied:
        hardware.stream_sensor_data(current_user=user)
    assert denied.value.status_code == code
    assert hardware._sensor_manager is restricted
    identity.user = ADMIN
    assert client.post("/hardware/init", json={}).status_code == 200


@pytest.mark.asyncio
async def test_public_stream_stops_on_replacement(session):
    hardware.initialize_sensors(hardware.SensorConfigRequest(), current_user=None)
    response = hardware.stream_sensor_data(current_user=None)
    assert '"mode": "simulation"' in await anext(response.body_iterator)
    new = hardware.SensorConfigRequest(mode="hardware", ins_driver="sbg", ins_port="inert")
    hardware.initialize_sensors(new, current_user=ADMIN)
    with pytest.raises(StopAsyncIteration):
        await anext(response.body_iterator)


def test_python_hybrid_requires_an_explicit_flag_and_compatible_connection(session):
    config = SensorManagerConfig(
        mode=OperationMode.HYBRID,
        use_hardware_ins=True,
        ins_driver="kvh",
        log_sensor_data=False,
    )
    with pytest.raises(ValueError, match="Missing connection"):
        SensorManager.resolve_drivers(config)
    config.ins_config = SensorConfig(sensor_type=SensorType.INS, port="inert")
    assert SensorManager.resolve_drivers(config) == {
        "ins": "kvh",
        "dvl": "simulated",
        "modem": "simulated",
    }
    config.use_hardware_ins = False
    with pytest.raises(ValueError, match="Hardware is disabled"):
        SensorManager.resolve_drivers(config)
