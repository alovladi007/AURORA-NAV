"""
Sensor Manager - Orchestrates all sensors for AUV navigation.

Provides unified interface for:
- Simulation mode (USE_HARDWARE=false): Uses simulated sensors
- Hardware mode (USE_HARDWARE=true): Uses real hardware drivers
- Hybrid mode: Mix of real and simulated sensors

The SensorManager feeds data to the EKF navigation filter.
"""

import os
import time
import logging
import threading
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field
from enum import Enum
import json

from .base import SensorDriver, SensorConfig, SensorType, SimulatedSensor
from .dvl import TeledyneDVL, NortekDVL, SimulatedDVL
from .ins import PhinsINS, SBGEllipse, KVH1750, SimulatedINS
from .acoustic_modem import EvoLogicsModem, SimulatedAcousticModem

logger = logging.getLogger(__name__)


class OperationMode(Enum):
    SIMULATION = "simulation"
    HARDWARE = "hardware"
    HYBRID = "hybrid"


@dataclass
class SensorManagerConfig:
    """Configuration for the sensor manager."""
    mode: OperationMode = OperationMode.SIMULATION

    # Hardware configurations (used when mode is HARDWARE or HYBRID)
    ins_config: Optional[SensorConfig] = None
    dvl_config: Optional[SensorConfig] = None
    modem_config: Optional[SensorConfig] = None

    # Simulation parameters
    imu_grade: str = "tactical"
    update_rate_hz: float = 10.0

    # Which sensors to use hardware for (in HYBRID mode)
    use_hardware_ins: bool = False
    use_hardware_dvl: bool = False
    use_hardware_modem: bool = False

    # Data logging
    log_sensor_data: bool = True
    log_file: str = "sensor_log.jsonl"


class SensorManager:
    """
    Unified sensor management for AUV navigation.

    Supports simulation, hardware, and hybrid operation modes.
    Provides data to the EKF filter via callbacks.
    """

    # Driver registry - maps sensor names to driver classes
    DVL_DRIVERS = {
        "teledyne": TeledyneDVL,
        "nortek": NortekDVL,
        "simulated": SimulatedDVL,
    }

    INS_DRIVERS = {
        "phins": PhinsINS,
        "sbg": SBGEllipse,
        "kvh": KVH1750,
        "simulated": SimulatedINS,
    }

    MODEM_DRIVERS = {
        "evologics": EvoLogicsModem,
        "simulated": SimulatedAcousticModem,
    }

    def __init__(self, config: SensorManagerConfig = None):
        self.config = config or SensorManagerConfig()

        # Active sensors
        self.ins: Optional[SensorDriver] = None
        self.dvl: Optional[SensorDriver] = None
        self.modem: Optional[SensorDriver] = None

        # Data callbacks
        self._ins_callbacks: List[Callable] = []
        self._dvl_callbacks: List[Callable] = []
        self._modem_callbacks: List[Callable] = []

        # Polling threads
        self._running = False
        self._threads: List[threading.Thread] = []

        # Latest readings
        self.latest_ins_data: Dict[str, Any] = {}
        self.latest_dvl_data: Dict[str, Any] = {}
        self.latest_modem_data: Dict[str, Any] = {}

        # Data logging
        self._log_file = None
        if self.config.log_sensor_data:
            self._log_file = open(self.config.log_file, 'a')

        # Initialize based on mode
        self._initialize_sensors()

    def _initialize_sensors(self):
        """Initialize sensors based on operation mode."""
        mode = self.config.mode

        logger.info(f"Initializing SensorManager in {mode.value} mode")

        if mode == OperationMode.SIMULATION:
            self._init_simulated_sensors()
        elif mode == OperationMode.HARDWARE:
            self._init_hardware_sensors()
        elif mode == OperationMode.HYBRID:
            self._init_hybrid_sensors()

    def _init_simulated_sensors(self):
        """Initialize all simulated sensors."""
        ins_config = SensorConfig(sensor_type=SensorType.INS)
        dvl_config = SensorConfig(sensor_type=SensorType.DVL)
        modem_config = SensorConfig(sensor_type=SensorType.ACOUSTIC_MODEM)

        self.ins = SimulatedINS(ins_config, imu_grade=self.config.imu_grade)
        self.dvl = SimulatedDVL(dvl_config)
        self.modem = SimulatedAcousticModem(modem_config)

        logger.info("Initialized simulated sensors")

    def _init_hardware_sensors(self):
        """Initialize all hardware sensors."""
        if self.config.ins_config:
            driver_name = os.environ.get("INS_DRIVER", "phins")
            driver_class = self.INS_DRIVERS.get(driver_name, PhinsINS)
            self.ins = driver_class(self.config.ins_config)
            logger.info(f"Initialized hardware INS: {driver_name}")

        if self.config.dvl_config:
            driver_name = os.environ.get("DVL_DRIVER", "teledyne")
            driver_class = self.DVL_DRIVERS.get(driver_name, TeledyneDVL)
            self.dvl = driver_class(self.config.dvl_config)
            logger.info(f"Initialized hardware DVL: {driver_name}")

        if self.config.modem_config:
            driver_name = os.environ.get("MODEM_DRIVER", "evologics")
            driver_class = self.MODEM_DRIVERS.get(driver_name, EvoLogicsModem)
            self.modem = driver_class(self.config.modem_config)
            logger.info(f"Initialized hardware modem: {driver_name}")

    def _init_hybrid_sensors(self):
        """Initialize mix of hardware and simulated sensors."""
        # INS
        if self.config.use_hardware_ins and self.config.ins_config:
            driver_name = os.environ.get("INS_DRIVER", "phins")
            driver_class = self.INS_DRIVERS.get(driver_name)
            self.ins = driver_class(self.config.ins_config)
        else:
            ins_config = SensorConfig(sensor_type=SensorType.INS)
            self.ins = SimulatedINS(ins_config, imu_grade=self.config.imu_grade)

        # DVL
        if self.config.use_hardware_dvl and self.config.dvl_config:
            driver_name = os.environ.get("DVL_DRIVER", "teledyne")
            driver_class = self.DVL_DRIVERS.get(driver_name)
            self.dvl = driver_class(self.config.dvl_config)
        else:
            dvl_config = SensorConfig(sensor_type=SensorType.DVL)
            self.dvl = SimulatedDVL(dvl_config)

        # Modem
        if self.config.use_hardware_modem and self.config.modem_config:
            driver_name = os.environ.get("MODEM_DRIVER", "evologics")
            driver_class = self.MODEM_DRIVERS.get(driver_name)
            self.modem = driver_class(self.config.modem_config)
        else:
            modem_config = SensorConfig(sensor_type=SensorType.ACOUSTIC_MODEM)
            self.modem = SimulatedAcousticModem(modem_config)

        logger.info("Initialized hybrid sensors")

    def connect(self) -> Dict[str, bool]:
        """Connect all sensors."""
        results = {}

        if self.ins:
            results["ins"] = self.ins.connect()
        if self.dvl:
            results["dvl"] = self.dvl.connect()
        if self.modem:
            results["modem"] = self.modem.connect()

        return results

    def disconnect(self):
        """Disconnect all sensors."""
        self.stop()

        if self.ins:
            self.ins.disconnect()
        if self.dvl:
            self.dvl.disconnect()
        if self.modem:
            self.modem.disconnect()

        if self._log_file:
            self._log_file.close()

    def start(self):
        """Start sensor polling threads."""
        if self._running:
            return

        self._running = True
        interval = 1.0 / self.config.update_rate_hz

        # Start polling threads
        if self.ins:
            t = threading.Thread(target=self._poll_sensor, args=(self.ins, "ins", interval))
            t.daemon = True
            t.start()
            self._threads.append(t)

        if self.dvl:
            t = threading.Thread(target=self._poll_sensor, args=(self.dvl, "dvl", interval))
            t.daemon = True
            t.start()
            self._threads.append(t)

        if self.modem:
            t = threading.Thread(target=self._poll_sensor, args=(self.modem, "modem", interval * 10))
            t.daemon = True
            t.start()
            self._threads.append(t)

        logger.info("Sensor polling started")

    def stop(self):
        """Stop sensor polling."""
        self._running = False
        for t in self._threads:
            t.join(timeout=1.0)
        self._threads.clear()
        logger.info("Sensor polling stopped")

    def _poll_sensor(self, sensor: SensorDriver, sensor_type: str, interval: float):
        """Poll a sensor at regular intervals."""
        while self._running:
            try:
                data = sensor.read_with_timestamp()

                # Store latest reading
                if sensor_type == "ins":
                    self.latest_ins_data = data
                    callbacks = self._ins_callbacks
                elif sensor_type == "dvl":
                    self.latest_dvl_data = data
                    callbacks = self._dvl_callbacks
                elif sensor_type == "modem":
                    self.latest_modem_data = data
                    callbacks = self._modem_callbacks
                else:
                    callbacks = []

                # Log data
                self._log_data(sensor_type, data)

                # Notify callbacks
                for callback in callbacks:
                    try:
                        callback(data)
                    except Exception as e:
                        logger.error(f"Callback error for {sensor_type}: {e}")

            except Exception as e:
                logger.error(f"Sensor poll error ({sensor_type}): {e}")

            time.sleep(interval)

    def _log_data(self, sensor_type: str, data: Dict[str, Any]):
        """Log sensor data to file."""
        if self._log_file:
            record = {
                "timestamp": time.time(),
                "sensor": sensor_type,
                "data": data,
            }
            self._log_file.write(json.dumps(record) + "\n")
            self._log_file.flush()

    # Callback registration
    def on_ins_data(self, callback: Callable[[Dict[str, Any]], None]):
        """Register callback for INS data."""
        self._ins_callbacks.append(callback)

    def on_dvl_data(self, callback: Callable[[Dict[str, Any]], None]):
        """Register callback for DVL data."""
        self._dvl_callbacks.append(callback)

    def on_modem_data(self, callback: Callable[[Dict[str, Any]], None]):
        """Register callback for modem data."""
        self._modem_callbacks.append(callback)

    # Direct reading methods
    def read_ins(self) -> Dict[str, Any]:
        """Read current INS data."""
        if self.ins:
            return self.ins.read_with_timestamp()
        return {}

    def read_dvl(self) -> Dict[str, Any]:
        """Read current DVL data."""
        if self.dvl:
            return self.dvl.read_with_timestamp()
        return {}

    def read_modem(self) -> Dict[str, Any]:
        """Read current modem data."""
        if self.modem:
            return self.modem.read_with_timestamp()
        return {}

    # Health and status
    def get_health(self) -> Dict[str, Any]:
        """Get health status of all sensors."""
        health = {
            "mode": self.config.mode.value,
            "running": self._running,
            "sensors": {},
        }

        if self.ins:
            health["sensors"]["ins"] = self.ins.get_health()
        if self.dvl:
            health["sensors"]["dvl"] = self.dvl.get_health()
        if self.modem:
            health["sensors"]["modem"] = self.modem.get_health()

        return health

    # Simulation control (only works in simulation/hybrid mode)
    def set_simulated_state(
        self,
        position: List[float] = None,
        velocity: List[float] = None,
        attitude: List[float] = None,
        altitude: float = None,
    ):
        """Update simulated sensor true states."""
        if isinstance(self.ins, SimulatedINS):
            if position or velocity or attitude:
                self.ins.set_true_state(
                    position or [0, 0, 0],
                    velocity or [0, 0, 0],
                    attitude or [0, 0, 0],
                )

        if isinstance(self.dvl, SimulatedDVL):
            if velocity is not None:
                self.dvl.set_true_state(velocity, altitude or 50.0)


# Factory function for easy creation
def create_sensor_manager(
    use_hardware: bool = False,
    ins_port: str = None,
    ins_ip: str = None,
    dvl_port: str = None,
    modem_ip: str = None,
    modem_port: int = 9200,
    imu_grade: str = "tactical",
) -> SensorManager:
    """
    Factory function to create a SensorManager with common configurations.

    Args:
        use_hardware: If True, uses hardware sensors; if False, uses simulation
        ins_port: Serial port for INS (e.g., "/dev/ttyUSB0")
        ins_ip: IP address for network INS (e.g., "192.168.1.100")
        dvl_port: Serial port for DVL
        modem_ip: IP address for acoustic modem
        modem_port: Port for acoustic modem
        imu_grade: IMU grade for simulation ("consumer", "tactical", "navigation")

    Returns:
        Configured SensorManager instance
    """
    if use_hardware:
        mode = OperationMode.HARDWARE

        ins_config = None
        if ins_ip:
            ins_config = SensorConfig(
                sensor_type=SensorType.INS,
                ip_address=ins_ip,
                tcp_port=4001,
            )
        elif ins_port:
            ins_config = SensorConfig(
                sensor_type=SensorType.INS,
                port=ins_port,
                baudrate=115200,
            )

        dvl_config = None
        if dvl_port:
            dvl_config = SensorConfig(
                sensor_type=SensorType.DVL,
                port=dvl_port,
                baudrate=9600,
            )

        modem_config = None
        if modem_ip:
            modem_config = SensorConfig(
                sensor_type=SensorType.ACOUSTIC_MODEM,
                ip_address=modem_ip,
                tcp_port=modem_port,
            )

        config = SensorManagerConfig(
            mode=mode,
            ins_config=ins_config,
            dvl_config=dvl_config,
            modem_config=modem_config,
        )
    else:
        config = SensorManagerConfig(
            mode=OperationMode.SIMULATION,
            imu_grade=imu_grade,
        )

    return SensorManager(config)
