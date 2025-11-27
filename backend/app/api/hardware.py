"""
Hardware sensor API endpoints.
Control and monitor hardware sensors for real-world AUV deployment.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Body, WebSocket
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, Optional, List
from pydantic import BaseModel
import asyncio
import json
import time
import os

from app.core.security import get_current_user, get_optional_user
from app.db.session import get_db
from app.models.user import User
from app.drivers import (
    SensorManager,
    SensorManagerConfig,
    OperationMode,
    SensorConfig,
    SensorType,
    create_sensor_manager,
)

router = APIRouter(prefix="/hardware", tags=["Hardware"])

# Global sensor manager instance
_sensor_manager: Optional[SensorManager] = None


class SensorConfigRequest(BaseModel):
    """Configuration for connecting to hardware sensors."""
    mode: str = "simulation"  # "simulation", "hardware", "hybrid"
    imu_grade: str = "tactical"
    update_rate_hz: float = 10.0

    # INS configuration
    ins_driver: Optional[str] = None  # "phins", "sbg", "kvh"
    ins_port: Optional[str] = None
    ins_ip: Optional[str] = None
    ins_tcp_port: int = 4001

    # DVL configuration
    dvl_driver: Optional[str] = None  # "teledyne", "nortek", "linkquest"
    dvl_port: Optional[str] = None
    dvl_baudrate: int = 9600

    # Acoustic modem configuration
    modem_driver: Optional[str] = None  # "evologics", "linkquest", "benthos"
    modem_ip: Optional[str] = None
    modem_port: int = 9200


def get_sensor_manager() -> Optional[SensorManager]:
    """Get the global sensor manager instance."""
    return _sensor_manager


@router.post("/init", response_model=Dict[str, Any])
def initialize_sensors(
    config: SensorConfigRequest = Body(...),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Initialize the sensor manager with the specified configuration.

    In simulation mode, no hardware is required.
    In hardware mode, actual sensor connections are established.
    In hybrid mode, a mix of real and simulated sensors can be used.

    Example config for simulation:
    ```json
    {
        "mode": "simulation",
        "imu_grade": "tactical",
        "update_rate_hz": 10.0
    }
    ```

    Example config for hardware:
    ```json
    {
        "mode": "hardware",
        "ins_driver": "phins",
        "ins_ip": "192.168.1.100",
        "dvl_driver": "teledyne",
        "dvl_port": "/dev/ttyUSB0",
        "modem_driver": "evologics",
        "modem_ip": "192.168.1.101"
    }
    ```
    """
    global _sensor_manager

    try:
        # Clean up existing manager
        if _sensor_manager:
            _sensor_manager.disconnect()

        # Parse mode
        mode = OperationMode(config.mode)

        # Build sensor configs
        ins_config = None
        if config.ins_ip or config.ins_port:
            ins_config = SensorConfig(
                sensor_type=SensorType.INS,
                ip_address=config.ins_ip,
                tcp_port=config.ins_tcp_port,
                port=config.ins_port,
            )
            # Set driver environment variable
            if config.ins_driver:
                os.environ["INS_DRIVER"] = config.ins_driver

        dvl_config = None
        if config.dvl_port:
            dvl_config = SensorConfig(
                sensor_type=SensorType.DVL,
                port=config.dvl_port,
                baudrate=config.dvl_baudrate,
            )
            if config.dvl_driver:
                os.environ["DVL_DRIVER"] = config.dvl_driver

        modem_config = None
        if config.modem_ip:
            modem_config = SensorConfig(
                sensor_type=SensorType.ACOUSTIC_MODEM,
                ip_address=config.modem_ip,
                tcp_port=config.modem_port,
            )
            if config.modem_driver:
                os.environ["MODEM_DRIVER"] = config.modem_driver

        # Create sensor manager config
        manager_config = SensorManagerConfig(
            mode=mode,
            ins_config=ins_config,
            dvl_config=dvl_config,
            modem_config=modem_config,
            imu_grade=config.imu_grade,
            update_rate_hz=config.update_rate_hz,
        )

        _sensor_manager = SensorManager(manager_config)

        return {
            "success": True,
            "mode": mode.value,
            "message": f"Sensor manager initialized in {mode.value} mode",
            "sensors": {
                "ins": ins_config is not None or mode == OperationMode.SIMULATION,
                "dvl": dvl_config is not None or mode == OperationMode.SIMULATION,
                "modem": modem_config is not None or mode == OperationMode.SIMULATION,
            },
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to initialize sensors: {str(e)}"
        )


@router.post("/connect", response_model=Dict[str, Any])
def connect_sensors(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Connect to all configured sensors.

    Must call /init first to configure the sensor manager.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized. Call /init first."
        )

    try:
        results = _sensor_manager.connect()
        return {
            "success": all(results.values()),
            "connections": results,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to connect sensors: {str(e)}"
        )


@router.post("/disconnect", response_model=Dict[str, Any])
def disconnect_sensors(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Disconnect from all sensors and stop polling.
    """
    global _sensor_manager

    if not _sensor_manager:
        return {"success": True, "message": "No sensors connected"}

    try:
        _sensor_manager.disconnect()
        _sensor_manager = None
        return {"success": True, "message": "All sensors disconnected"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to disconnect sensors: {str(e)}"
        )


@router.post("/start", response_model=Dict[str, Any])
def start_polling(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Start sensor polling threads.

    Sensors will be read at the configured update rate and
    data will be available via /read endpoints or WebSocket.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized. Call /init first."
        )

    try:
        _sensor_manager.start()
        return {"success": True, "message": "Sensor polling started"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start polling: {str(e)}"
        )


@router.post("/stop", response_model=Dict[str, Any])
def stop_polling(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Stop sensor polling threads.
    """
    if not _sensor_manager:
        return {"success": True, "message": "No sensors polling"}

    try:
        _sensor_manager.stop()
        return {"success": True, "message": "Sensor polling stopped"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to stop polling: {str(e)}"
        )


@router.get("/health", response_model=Dict[str, Any])
def get_sensor_health(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Get health status of all sensors.

    Returns connection status, error rates, and last reading times.
    """
    if not _sensor_manager:
        return {
            "initialized": False,
            "message": "Sensor manager not initialized",
        }

    return {
        "initialized": True,
        **_sensor_manager.get_health(),
    }


@router.get("/read/ins", response_model=Dict[str, Any])
def read_ins(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Read current INS data.

    Returns position, velocity, attitude, and raw IMU data.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized"
        )

    return _sensor_manager.read_ins()


@router.get("/read/dvl", response_model=Dict[str, Any])
def read_dvl(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Read current DVL data.

    Returns bottom-track velocity and altitude.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized"
        )

    return _sensor_manager.read_dvl()


@router.get("/read/modem", response_model=Dict[str, Any])
def read_modem(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Read current acoustic modem data.

    Returns received messages, range measurements, and USBL positions.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized"
        )

    return _sensor_manager.read_modem()


@router.get("/read/all", response_model=Dict[str, Any])
def read_all_sensors(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Read data from all sensors at once.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized"
        )

    return {
        "timestamp": time.time(),
        "ins": _sensor_manager.latest_ins_data,
        "dvl": _sensor_manager.latest_dvl_data,
        "modem": _sensor_manager.latest_modem_data,
    }


class SimulatedStateRequest(BaseModel):
    """Request to update simulated sensor states."""
    position: Optional[List[float]] = None  # [lat, lon, alt]
    velocity: Optional[List[float]] = None  # [north, east, down]
    attitude: Optional[List[float]] = None  # [roll, pitch, heading]
    altitude: Optional[float] = None  # DVL altitude


@router.post("/simulate/state", response_model=Dict[str, Any])
def set_simulated_state(
    state: SimulatedStateRequest = Body(...),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Update the true state for simulated sensors.

    Only works in simulation or hybrid mode.
    Use this to test the navigation filter with known trajectories.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized"
        )

    try:
        _sensor_manager.set_simulated_state(
            position=state.position,
            velocity=state.velocity,
            attitude=state.attitude,
            altitude=state.altitude,
        )
        return {"success": True, "message": "Simulated state updated"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to set state: {str(e)}"
        )


@router.get("/stream")
async def stream_sensor_data(
    current_user: Optional[User] = Depends(get_optional_user),
):
    """
    Stream sensor data as Server-Sent Events (SSE).

    Connect to this endpoint to receive real-time sensor updates.
    Each event contains data from all sensors.
    """
    if not _sensor_manager:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sensor manager not initialized"
        )

    async def event_generator():
        while True:
            data = {
                "timestamp": time.time(),
                "ins": _sensor_manager.latest_ins_data,
                "dvl": _sensor_manager.latest_dvl_data,
                "modem": _sensor_manager.latest_modem_data,
                "health": _sensor_manager.get_health(),
            }
            yield f"data: {json.dumps(data)}\n\n"
            await asyncio.sleep(0.1)  # 10 Hz update rate

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


# ============================================================================
# Available Hardware Configurations (for reference)
# ============================================================================

@router.get("/drivers", response_model=Dict[str, Any])
def list_available_drivers(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    List all available hardware driver options.
    """
    return {
        "ins_drivers": {
            "phins": "iXblue PHINS (Ethernet)",
            "sbg": "SBG Ellipse/Ekinox (Serial/Ethernet)",
            "kvh": "KVH 1750 FOG (Serial)",
            "simulated": "Simulated INS",
        },
        "dvl_drivers": {
            "teledyne": "Teledyne RDI Workhorse/Pathfinder (Serial)",
            "nortek": "Nortek DVL1000/500 (Ethernet)",
            "linkquest": "LinkQuest NavQuest (Serial)",
            "simulated": "Simulated DVL",
        },
        "modem_drivers": {
            "evologics": "EvoLogics S2C (Ethernet)",
            "linkquest": "LinkQuest UWM (Serial)",
            "benthos": "Teledyne Benthos ATM-900 (Serial)",
            "simulated": "Simulated Modem",
        },
        "common_ports": {
            "linux": ["/dev/ttyUSB0", "/dev/ttyUSB1", "/dev/ttyS0"],
            "macos": ["/dev/tty.usbserial", "/dev/cu.usbserial"],
            "windows": ["COM1", "COM2", "COM3"],
        },
    }
