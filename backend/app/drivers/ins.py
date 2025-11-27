"""
INS (Inertial Navigation System) Hardware Drivers.

Implementations for common marine INS units:
- iXblue PHINS
- Honeywell Ring Laser Gyro
- KVH 1750 FOG
- SBG Systems Ellipse/Ekinox

INS outputs: position, velocity, attitude (roll/pitch/heading), sensor data.
"""

from typing import Dict, Any, Optional
import struct
import logging
import math
from .base import SerialSensorDriver, EthernetSensorDriver, SensorConfig, SensorType

logger = logging.getLogger(__name__)


class PhinsINS(EthernetSensorDriver):
    """
    Driver for iXblue PHINS Inertial Navigation System.

    Protocol: Standard output (PHINS protocol or NMEA)
    Default port: 4001 (configurable)
    Output rate: Up to 200 Hz
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''

    def read(self) -> Dict[str, Any]:
        """Read and parse PHINS data."""
        if not self.socket:
            raise RuntimeError("Socket not connected")

        try:
            data = self.socket.recv(4096)
            self.buffer += data
            return self._parse_phins()
        except Exception as e:
            logger.error(f"PHINS read error: {e}")
            return self._empty_result()

    def _parse_phins(self) -> Dict[str, Any]:
        """Parse PHINS standard output format."""
        # PHINS can output in various formats: NMEA, binary, ASCII
        # This handles the common ASCII format

        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]

        result = self._empty_result()

        for line in lines[:-1]:
            try:
                text = line.decode('ascii').strip()

                # Parse different PHINS sentence types
                if text.startswith('$HEHDT'):  # True heading
                    parts = text.split('*')[0].split(',')
                    if len(parts) >= 2 and parts[1]:
                        result['heading'] = float(parts[1])

                elif text.startswith('$PHTRO'):  # Roll/Pitch
                    # $PHTRO,pitch,P,roll,R*cs
                    parts = text.split('*')[0].split(',')
                    if len(parts) >= 5:
                        result['pitch'] = float(parts[1]) if parts[2] == 'P' else -float(parts[1])
                        result['roll'] = float(parts[3]) if parts[4] == 'R' else -float(parts[3])

                elif text.startswith('$PIXSE'):  # PHINS extended
                    # Various PIXSE sentences for position, velocity, heave, etc.
                    result = self._parse_pixse(text, result)

                elif text.startswith('$GPGGA'):  # Position (if GPS fused)
                    result = self._parse_gga(text, result)

            except Exception as e:
                logger.warning(f"PHINS parse error for line: {e}")

        return result

    def _parse_pixse(self, text: str, result: Dict[str, Any]) -> Dict[str, Any]:
        """Parse PHINS PIXSE extended sentences."""
        parts = text.split('*')[0].split(',')
        sentence_type = parts[0]

        try:
            if sentence_type == '$PIXSE,POSITI':  # Position
                if len(parts) >= 5:
                    result['latitude'] = float(parts[2])
                    result['longitude'] = float(parts[3])
                    result['altitude'] = float(parts[4])

            elif sentence_type == '$PIXSE,SPEED_':  # Velocity
                if len(parts) >= 5:
                    result['velocity_north'] = float(parts[2])
                    result['velocity_east'] = float(parts[3])
                    result['velocity_down'] = float(parts[4])

            elif sentence_type == '$PIXSE,ATITUD':  # Attitude
                if len(parts) >= 5:
                    result['heading'] = float(parts[2])
                    result['roll'] = float(parts[3])
                    result['pitch'] = float(parts[4])

            elif sentence_type == '$PIXSE,HEAVE_':  # Heave
                if len(parts) >= 3:
                    result['heave'] = float(parts[2])
                    result['heave_velocity'] = float(parts[3]) if len(parts) > 3 else 0.0

        except (ValueError, IndexError) as e:
            logger.warning(f"PIXSE parse error: {e}")

        return result

    def _parse_gga(self, text: str, result: Dict[str, Any]) -> Dict[str, Any]:
        """Parse GGA sentence for position."""
        parts = text.split('*')[0].split(',')
        try:
            if len(parts) >= 10 and parts[2] and parts[4]:
                lat = self._nmea_to_decimal(parts[2], parts[3])
                lon = self._nmea_to_decimal(parts[4], parts[5])
                result['latitude'] = lat
                result['longitude'] = lon
                if parts[9]:
                    result['altitude'] = float(parts[9])
        except (ValueError, IndexError):
            pass
        return result

    def _nmea_to_decimal(self, nmea: str, direction: str) -> float:
        """Convert NMEA lat/lon to decimal degrees."""
        if len(nmea) < 4:
            return 0.0
        # NMEA format: DDDMM.MMMMM
        deg_len = 3 if len(nmea.split('.')[0]) > 4 else 2
        degrees = float(nmea[:deg_len])
        minutes = float(nmea[deg_len:])
        decimal = degrees + minutes / 60.0
        if direction in ('S', 'W'):
            decimal = -decimal
        return decimal

    def _empty_result(self) -> Dict[str, Any]:
        """Return empty result structure."""
        return {
            'latitude': None,
            'longitude': None,
            'altitude': None,
            'heading': None,
            'roll': None,
            'pitch': None,
            'velocity_north': None,
            'velocity_east': None,
            'velocity_down': None,
            'heave': None,
            'ins_status': 'unknown',
        }


class KVH1750(SerialSensorDriver):
    """
    Driver for KVH 1750 Fiber Optic Gyro IMU.

    Protocol: Binary or ASCII
    Default baud: 921600
    Output rate: Up to 1000 Hz
    """

    KVH_HEADER = b'\xfe\x81\xff\x55'

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''

    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse KVH 1750 binary format."""
        self.buffer += data

        # Find header
        header_idx = self.buffer.find(self.KVH_HEADER)
        if header_idx == -1:
            return self._empty_result()

        self.buffer = self.buffer[header_idx:]

        # KVH 1750 packet is 36 bytes
        if len(self.buffer) < 36:
            return self._empty_result()

        packet = self.buffer[:36]
        self.buffer = self.buffer[36:]

        try:
            # Parse IMU data (big-endian floats)
            # Gyros (deg/s)
            gyro_x = struct.unpack('>f', packet[4:8])[0]
            gyro_y = struct.unpack('>f', packet[8:12])[0]
            gyro_z = struct.unpack('>f', packet[12:16])[0]

            # Accelerometers (g)
            accel_x = struct.unpack('>f', packet[16:20])[0]
            accel_y = struct.unpack('>f', packet[20:24])[0]
            accel_z = struct.unpack('>f', packet[24:28])[0]

            # Status and temperature
            status = struct.unpack('>B', packet[28:29])[0]
            temp = struct.unpack('>h', packet[30:32])[0] / 100.0

            return {
                'gyro': [gyro_x, gyro_y, gyro_z],  # deg/s
                'accel': [accel_x, accel_y, accel_z],  # g
                'temperature': temp,
                'status': status,
                'is_valid': (status & 0x3F) == 0,  # Check error bits
            }

        except Exception as e:
            logger.warning(f"KVH parse error: {e}")
            return self._empty_result()

    def _empty_result(self) -> Dict[str, Any]:
        return {
            'gyro': None,
            'accel': None,
            'temperature': None,
            'status': None,
            'is_valid': False,
        }


class SBGEllipse(SerialSensorDriver):
    """
    Driver for SBG Ellipse/Ekinox INS.

    Protocol: SBG Binary Protocol (sbgECom)
    Default baud: 115200 or 921600
    Output rate: Up to 200 Hz
    """

    SBG_SYNC1 = 0xFF
    SBG_SYNC2 = 0x5A

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''

    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse SBG binary protocol."""
        self.buffer += data
        result = self._empty_result()

        while len(self.buffer) >= 9:  # Minimum frame size
            # Find sync bytes
            sync_idx = -1
            for i in range(len(self.buffer) - 1):
                if self.buffer[i] == self.SBG_SYNC1 and self.buffer[i+1] == self.SBG_SYNC2:
                    sync_idx = i
                    break

            if sync_idx == -1:
                self.buffer = self.buffer[-1:]
                break

            self.buffer = self.buffer[sync_idx:]

            if len(self.buffer) < 9:
                break

            # Parse header
            msg_id = self.buffer[2]
            msg_class = self.buffer[3]
            length = struct.unpack('<H', self.buffer[4:6])[0]

            frame_size = 9 + length  # header(6) + data(length) + crc(2) + etx(1)

            if len(self.buffer) < frame_size:
                break

            frame = self.buffer[:frame_size]
            self.buffer = self.buffer[frame_size:]

            # Parse based on message class/id
            payload = frame[6:6+length]
            result = self._parse_sbg_message(msg_class, msg_id, payload, result)

        return result

    def _parse_sbg_message(self, msg_class: int, msg_id: int, payload: bytes, result: Dict) -> Dict:
        """Parse individual SBG message."""
        try:
            if msg_class == 0x00:  # Output class
                if msg_id == 0x01:  # IMU Data
                    result['gyro'] = [
                        struct.unpack('<f', payload[4:8])[0],
                        struct.unpack('<f', payload[8:12])[0],
                        struct.unpack('<f', payload[12:16])[0],
                    ]
                    result['accel'] = [
                        struct.unpack('<f', payload[16:20])[0],
                        struct.unpack('<f', payload[20:24])[0],
                        struct.unpack('<f', payload[24:28])[0],
                    ]

                elif msg_id == 0x02:  # Euler angles
                    result['roll'] = math.degrees(struct.unpack('<f', payload[4:8])[0])
                    result['pitch'] = math.degrees(struct.unpack('<f', payload[8:12])[0])
                    result['heading'] = math.degrees(struct.unpack('<f', payload[12:16])[0])

                elif msg_id == 0x04:  # Position
                    result['latitude'] = struct.unpack('<d', payload[4:12])[0]
                    result['longitude'] = struct.unpack('<d', payload[12:20])[0]
                    result['altitude'] = struct.unpack('<d', payload[20:28])[0]

                elif msg_id == 0x05:  # Velocity NED
                    result['velocity_north'] = struct.unpack('<f', payload[4:8])[0]
                    result['velocity_east'] = struct.unpack('<f', payload[8:12])[0]
                    result['velocity_down'] = struct.unpack('<f', payload[12:16])[0]

        except Exception as e:
            logger.warning(f"SBG message parse error: {e}")

        return result

    def _empty_result(self) -> Dict[str, Any]:
        return {
            'latitude': None,
            'longitude': None,
            'altitude': None,
            'heading': None,
            'roll': None,
            'pitch': None,
            'velocity_north': None,
            'velocity_east': None,
            'velocity_down': None,
            'gyro': None,
            'accel': None,
        }


# Simulated INS for testing
from .base import SimulatedSensor
import numpy as np


class SimulatedINS(SimulatedSensor):
    """
    Simulated INS for testing without hardware.
    Models INS drift characteristics based on IMU grade.
    """

    # IMU grade specifications (deg/hr, mg)
    IMU_GRADES = {
        'consumer': {'gyro_bias': 100.0, 'accel_bias': 10.0, 'arw': 0.5},
        'tactical': {'gyro_bias': 1.0, 'accel_bias': 0.5, 'arw': 0.05},
        'navigation': {'gyro_bias': 0.01, 'accel_bias': 0.05, 'arw': 0.002},
        'strategic': {'gyro_bias': 0.001, 'accel_bias': 0.01, 'arw': 0.0002},
    }

    def __init__(self, config: SensorConfig, imu_grade: str = 'tactical'):
        super().__init__(config)
        self.grade = self.IMU_GRADES.get(imu_grade, self.IMU_GRADES['tactical'])

        # True state
        self.true_position = [0.0, 0.0, 0.0]  # lat, lon, alt
        self.true_velocity = [0.0, 0.0, 0.0]  # NED
        self.true_attitude = [0.0, 0.0, 0.0]  # roll, pitch, heading

        # Biases (randomized on init)
        self.gyro_bias = np.random.normal(0, self.grade['gyro_bias'], 3)
        self.accel_bias = np.random.normal(0, self.grade['accel_bias'], 3)

        # Accumulated drift
        self.position_drift = [0.0, 0.0, 0.0]
        self.last_time = None

    def read(self) -> Dict[str, Any]:
        """Generate simulated INS measurement with drift."""
        import time
        current_time = time.time()

        if self.last_time is None:
            self.last_time = current_time
            dt = 0.01
        else:
            dt = current_time - self.last_time
            self.last_time = current_time

        # Add angular random walk noise
        arw_noise = np.random.normal(0, self.grade['arw'] * np.sqrt(dt), 3)

        # Accumulate position drift (simplified model)
        drift_rate = np.linalg.norm(self.gyro_bias) * 0.1  # m/hr due to gyro drift
        self.position_drift[0] += drift_rate * dt / 3600.0
        self.position_drift[1] += drift_rate * dt / 3600.0

        # Generate measurements
        gyro = [
            self.gyro_bias[i] + arw_noise[i]
            for i in range(3)
        ]

        accel = [
            self.accel_bias[i] + np.random.normal(0, 0.01)
            for i in range(3)
        ]

        return {
            'latitude': self.true_position[0] + self.position_drift[0] / 111000.0,
            'longitude': self.true_position[1] + self.position_drift[1] / 111000.0,
            'altitude': self.true_position[2] + self.position_drift[2],
            'heading': self.true_attitude[2] + np.random.normal(0, 0.1),
            'roll': self.true_attitude[0] + np.random.normal(0, 0.05),
            'pitch': self.true_attitude[1] + np.random.normal(0, 0.05),
            'velocity_north': self.true_velocity[0] + np.random.normal(0, 0.01),
            'velocity_east': self.true_velocity[1] + np.random.normal(0, 0.01),
            'velocity_down': self.true_velocity[2] + np.random.normal(0, 0.01),
            'gyro': gyro,
            'accel': accel,
            'ins_status': 'aligned',
        }

    def set_true_state(self, position: list, velocity: list, attitude: list):
        """Update true state for simulation."""
        self.true_position = position
        self.true_velocity = velocity
        self.true_attitude = attitude

    def reset_drift(self):
        """Reset accumulated drift (e.g., after GPS fix)."""
        self.position_drift = [0.0, 0.0, 0.0]
        self.gyro_bias = np.random.normal(0, self.grade['gyro_bias'], 3)
        self.accel_bias = np.random.normal(0, self.grade['accel_bias'], 3)
