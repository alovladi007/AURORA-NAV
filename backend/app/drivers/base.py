"""
Base classes for hardware sensor drivers.

To integrate real hardware:
1. Create a driver class inheriting from SensorDriver
2. Implement connect(), disconnect(), read() methods
3. Register in SensorManager with USE_HARDWARE=true

Example:
    class TeledyneDVL(SensorDriver):
        def read(self):
            # Parse DVL protocol, return velocity
            return {"velocity": [vx, vy, vz], "altitude": alt}
"""

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class SensorType(Enum):
    INS = "ins"
    DVL = "dvl"
    LBL = "lbl"
    PRESSURE = "pressure"
    ACOUSTIC_MODEM = "acoustic_modem"
    GPS = "gps"


@dataclass
class SensorConfig:
    """Configuration for a hardware sensor."""
    sensor_type: SensorType
    port: Optional[str] = None  # Serial port, e.g., "/dev/ttyUSB0"
    ip_address: Optional[str] = None  # Ethernet IP
    tcp_port: Optional[int] = None
    baudrate: int = 115200
    timeout_s: float = 1.0
    poll_rate_hz: float = 10.0

    # Calibration
    offset: tuple = (0.0, 0.0, 0.0)
    scale: tuple = (1.0, 1.0, 1.0)
    rotation_deg: tuple = (0.0, 0.0, 0.0)  # Mounting alignment


class SensorDriver(ABC):
    """
    Abstract base class for all hardware sensor drivers.

    Lifecycle:
        driver = MySensorDriver(config)
        driver.connect()
        while running:
            data = driver.read()
            process(data)
        driver.disconnect()
    """

    def __init__(self, config: SensorConfig):
        self.config = config
        self.is_connected = False
        self.last_reading_time = 0.0
        self.error_count = 0
        self.reading_count = 0

    @abstractmethod
    def connect(self) -> bool:
        """
        Establish connection to hardware.
        Returns True if successful.
        """
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Close connection to hardware."""
        pass

    @abstractmethod
    def read(self) -> Dict[str, Any]:
        """
        Read current sensor data.
        Returns dict with sensor-specific fields.
        """
        pass

    def read_with_timestamp(self) -> Dict[str, Any]:
        """Read data with automatic timestamping and error handling."""
        try:
            data = self.read()
            data["timestamp"] = time.time()
            data["is_valid"] = True
            self.last_reading_time = data["timestamp"]
            self.reading_count += 1
            return data
        except Exception as e:
            self.error_count += 1
            logger.error(f"Sensor read error ({self.config.sensor_type}): {e}")
            return {
                "timestamp": time.time(),
                "is_valid": False,
                "error": str(e)
            }

    def get_health(self) -> Dict[str, Any]:
        """Get sensor health/status info."""
        return {
            "sensor_type": self.config.sensor_type.value,
            "is_connected": self.is_connected,
            "reading_count": self.reading_count,
            "error_count": self.error_count,
            "error_rate": self.error_count / max(1, self.reading_count),
            "last_reading_age_s": time.time() - self.last_reading_time,
        }


class SimulatedSensor(SensorDriver):
    """
    Base class for simulated sensors (current implementation).
    Used when USE_HARDWARE=false.
    """

    def connect(self) -> bool:
        self.is_connected = True
        logger.info(f"Simulated {self.config.sensor_type.value} connected")
        return True

    def disconnect(self) -> None:
        self.is_connected = False
        logger.info(f"Simulated {self.config.sensor_type.value} disconnected")


# -----------------------------------------------------------------------------
# Example hardware driver templates (implement for your specific hardware)
# -----------------------------------------------------------------------------

class SerialSensorDriver(SensorDriver):
    """Base class for serial port sensors (INS, DVL, etc.)."""

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.serial = None

    def connect(self) -> bool:
        try:
            import serial
            self.serial = serial.Serial(
                port=self.config.port,
                baudrate=self.config.baudrate,
                timeout=self.config.timeout_s
            )
            self.is_connected = True
            logger.info(f"Connected to {self.config.port} at {self.config.baudrate} baud")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to {self.config.port}: {e}")
            return False

    def disconnect(self) -> None:
        if self.serial and self.serial.is_open:
            self.serial.close()
        self.is_connected = False

    @abstractmethod
    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse sensor-specific protocol. Override in subclass."""
        pass

    def read(self) -> Dict[str, Any]:
        if not self.serial or not self.serial.is_open:
            raise RuntimeError("Serial port not connected")

        data = self.serial.read(self.serial.in_waiting or 256)
        return self.parse_message(data)


class EthernetSensorDriver(SensorDriver):
    """Base class for Ethernet/TCP sensors."""

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.socket = None

    def connect(self) -> bool:
        try:
            import socket
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.config.timeout_s)
            self.socket.connect((self.config.ip_address, self.config.tcp_port))
            self.is_connected = True
            logger.info(f"Connected to {self.config.ip_address}:{self.config.tcp_port}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to {self.config.ip_address}: {e}")
            return False

    def disconnect(self) -> None:
        if self.socket:
            self.socket.close()
        self.is_connected = False
