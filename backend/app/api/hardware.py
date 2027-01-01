"""Process-local sensor session with public simulation and restricted hardware access."""

import asyncio
import json
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core.security import get_current_active_superadmin, get_optional_user
from app.drivers import (
    OperationMode,
    SensorConfig,
    SensorManager,
    SensorManagerConfig,
    SensorType,
)
from app.models.user import User

router = APIRouter(prefix="/hardware", tags=["Hardware"])

_sensor_manager: Optional[SensorManager] = None
_session_lock = threading.Lock()


class SensorConfigRequest(BaseModel):
    """Only hardware mode accepts device addresses. Hybrid hardware flags are Python-only."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)

    mode: OperationMode = OperationMode.SIMULATION
    imu_grade: str = "tactical"
    update_rate_hz: float = Field(default=10.0, ge=0.1, le=1000)

    ins_driver: Optional[str] = None
    ins_port: Optional[str] = Field(default=None, min_length=1)
    ins_ip: Optional[str] = Field(default=None, min_length=1)
    ins_tcp_port: int = Field(default=4001, ge=1, le=65535)

    dvl_driver: Optional[str] = None
    dvl_port: Optional[str] = Field(default=None, min_length=1)
    dvl_baudrate: int = Field(default=9600, gt=0)

    modem_driver: Optional[str] = None
    modem_ip: Optional[str] = Field(default=None, min_length=1)
    modem_port: int = Field(default=9200, ge=1, le=65535)

    def manager_config(self) -> SensorManagerConfig:
        config = SensorManagerConfig(
            mode=self.mode,
            imu_grade=self.imu_grade,
            update_rate_hz=self.update_rate_hz,
            ins_driver=self.ins_driver,
            dvl_driver=self.dvl_driver,
            modem_driver=self.modem_driver,
            # Public simulation must not generate unbounded server-side files.
            log_sensor_data=self.mode is OperationMode.HARDWARE,
        )
        if self.ins_ip or self.ins_port:
            config.ins_config = SensorConfig(
                sensor_type=SensorType.INS,
                ip_address=self.ins_ip,
                tcp_port=self.ins_tcp_port if self.ins_ip else None,
                port=self.ins_port,
            )
        if self.dvl_port:
            config.dvl_config = SensorConfig(
                sensor_type=SensorType.DVL,
                port=self.dvl_port,
                baudrate=self.dvl_baudrate,
            )
        if self.modem_ip:
            config.modem_config = SensorConfig(
                sensor_type=SensorType.ACOUSTIC_MODEM,
                ip_address=self.modem_ip,
                tcp_port=self.modem_port,
            )
        return config


@contextmanager
def _session(
    user: Optional[User],
    *,
    required: bool = True,
    requested: OperationMode = OperationMode.SIMULATION,
):
    """Authorize and use the same session, including both sides of a mode transition."""
    with _session_lock:
        active = _sensor_manager
        if requested is not OperationMode.SIMULATION or (
            active is not None and active.config.mode is not OperationMode.SIMULATION
        ):
            if user is None or not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required for hardware and hybrid sessions",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            get_current_active_superadmin(user)
        if active is None and required:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Sensor manager not initialized. Call /init first.",
            )
        yield active


@router.post("/init", response_model=Dict[str, Any])
def initialize_sensors(
    config: SensorConfigRequest = Body(...),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Configure a session without connecting. The default uses three simulated sensors.

    Superadmin access is required to enter, use or replace hardware and hybrid sessions.
    Device selection in hybrid mode requires the Python manager's explicit hardware flags.
    """
    global _sensor_manager

    with _session(current_user, required=False, requested=config.mode) as previous:
        try:
            candidate = SensorManager(config.manager_config())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        # An invalid request cannot tear down a running session.
        if previous is not None:
            try:
                previous.disconnect()
            except Exception:
                candidate.disconnect()
                raise
        _sensor_manager = candidate
        return {
            "success": True,
            "mode": config.mode.value,
            "message": f"Sensor manager initialized in {config.mode.value} mode",
            "sensors": {
                key: key in candidate.selected_drivers for key in SensorManager.SENSOR_TYPES
            },
            "drivers": dict(candidate.selected_drivers),
        }


@router.post("/connect", response_model=Dict[str, Any])
def connect_sensors(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Connect all configured sensors."""
    with _session(current_user) as manager:
        results = manager.connect()
        return {"success": bool(results) and all(results.values()), "connections": results}


@router.post("/disconnect", response_model=Dict[str, Any])
def disconnect_sensors(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Disconnect all sensors and stop polling."""
    global _sensor_manager

    with _session(current_user, required=False) as manager:
        if manager is None:
            return {"success": True, "message": "No sensors connected"}
        manager.disconnect()
        _sensor_manager = None
        return {"success": True, "message": "All sensors disconnected"}


@router.post("/start", response_model=Dict[str, Any])
def start_polling(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Start polling at the configured update rate."""
    with _session(current_user) as manager:
        manager.start()
        return {"success": True, "message": "Sensor polling started"}


@router.post("/stop", response_model=Dict[str, Any])
def stop_polling(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Stop sensor polling threads."""
    with _session(current_user, required=False) as manager:
        if manager is None:
            return {"success": True, "message": "No sensors polling"}
        manager.stop()
        return {"success": True, "message": "Sensor polling stopped"}


@router.get("/health", response_model=Dict[str, Any])
def get_sensor_health(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Get the active session's status and driver selections."""
    with _session(current_user, required=False) as manager:
        if manager is None:
            return {"initialized": False, "message": "Sensor manager not initialized"}
        return {"initialized": True, **manager.get_health()}


@router.get("/read/ins", response_model=Dict[str, Any])
def read_ins(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Read current INS data."""
    with _session(current_user) as manager:
        return manager.read_ins()


@router.get("/read/dvl", response_model=Dict[str, Any])
def read_dvl(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Read current DVL data."""
    with _session(current_user) as manager:
        return manager.read_dvl()


@router.get("/read/modem", response_model=Dict[str, Any])
def read_modem(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Read current acoustic modem data."""
    with _session(current_user) as manager:
        return manager.read_modem()


def _snapshot(manager: SensorManager) -> Dict[str, Any]:
    return {
        "timestamp": time.time(),
        "ins": manager.latest_ins_data,
        "dvl": manager.latest_dvl_data,
        "modem": manager.latest_modem_data,
    }


@router.get("/read/all", response_model=Dict[str, Any])
def read_all_sensors(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Get the latest readings from all sensors."""
    with _session(current_user) as manager:
        return _snapshot(manager)


class SimulatedStateRequest(BaseModel):
    """Request to update simulated sensor states."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    position: Optional[List[float]] = Field(default=None, min_length=3, max_length=3)
    velocity: Optional[List[float]] = Field(default=None, min_length=3, max_length=3)
    attitude: Optional[List[float]] = Field(default=None, min_length=3, max_length=3)
    altitude: Optional[float] = None


@router.post("/simulate/state", response_model=Dict[str, Any])
def set_simulated_state(
    state: SimulatedStateRequest = Body(...),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Update the true state for simulated sensors."""
    with _session(current_user) as manager:
        if manager.config.mode is OperationMode.HARDWARE:
            raise HTTPException(status_code=409, detail="This session has no simulated sensors")
        manager.set_simulated_state(**state.model_dump())
        return {"success": True, "message": "Simulated state updated"}


@router.get("/stream")
def stream_sensor_data(
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Stream readings for this session only. Reconnect after a session change."""
    with _session(current_user) as manager:
        # Never read from a replacement manager or hold a control lock while yielding.
        async def event_generator():
            while _sensor_manager is manager:
                data = {**_snapshot(manager), "health": manager.get_health()}
                yield f"data: {json.dumps(data)}\n\n"
                await asyncio.sleep(0.1)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "Connection": "keep-alive"},
        )


_DRIVER_LABELS = {
    "ins": {
        "phins": "iXblue PHINS (Ethernet)",
        "sbg": "SBG Ellipse/Ekinox (Serial)",
        "kvh": "KVH 1750 FOG (Serial)",
        "simulated": "Simulated INS",
    },
    "dvl": {
        "teledyne": "Teledyne RDI Workhorse/Pathfinder (Serial)",
        "nortek": "Nortek DVL1000/500 (Ethernet, Python manager only)",
        "simulated": "Simulated DVL",
    },
    "modem": {
        "evologics": "EvoLogics S2C (Ethernet)",
        "simulated": "Simulated Modem",
    },
}


@router.get("/drivers", response_model=Dict[str, Any])
def list_available_drivers(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """Public registry metadata. HTTP configuration accepts only serial DVL connections."""
    return {
        **{
            f"{key}_drivers": {
                name: _DRIVER_LABELS[key].get(name, driver.__name__)
                for name, driver in registry.items()
            }
            for key, registry in SensorManager.driver_registry().items()
        },
        "common_ports": {
            "linux": ["/dev/ttyUSB0", "/dev/ttyUSB1", "/dev/ttyS0"],
            "macos": ["/dev/tty.usbserial", "/dev/cu.usbserial"],
            "windows": ["COM1", "COM2", "COM3"],
        },
    }
