"""
DVL (Doppler Velocity Log) Hardware Drivers.

Implementations for common DVL units:
- Teledyne RDI Workhorse/Pathfinder
- Nortek DVL1000
- LinkQuest NavQuest

Each DVL outputs bottom-track velocity (Vx, Vy, Vz) and altitude.
"""

from typing import Dict, Any, Optional
import struct
import logging
from .base import SerialSensorDriver, EthernetSensorDriver, SensorConfig, SensorType

logger = logging.getLogger(__name__)


class TeledyneDVL(SerialSensorDriver):
    """
    Driver for Teledyne RDI DVL (Workhorse, Pathfinder, Explorer).

    Protocol: PD0 binary format or simple ASCII output
    Default baud: 9600 or 115200
    """

    # PD0 header bytes
    PD0_HEADER = b'\x7f\x7f'

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''
        self.use_pd0 = True  # Set False for simple ASCII mode

    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse Teledyne PD0 or ASCII format."""
        self.buffer += data

        if self.use_pd0:
            return self._parse_pd0()
        else:
            return self._parse_ascii()

    def _parse_pd0(self) -> Dict[str, Any]:
        """Parse PD0 binary ensemble format."""
        # Find header
        header_idx = self.buffer.find(self.PD0_HEADER)
        if header_idx == -1:
            return {"velocity": None, "altitude": None, "bottom_track_valid": False}

        # Trim buffer
        self.buffer = self.buffer[header_idx:]

        # Need at least header + size bytes
        if len(self.buffer) < 6:
            return {"velocity": None, "altitude": None, "bottom_track_valid": False}

        # Get ensemble size (little-endian uint16 at offset 2)
        ensemble_size = struct.unpack('<H', self.buffer[2:4])[0] + 2

        if len(self.buffer) < ensemble_size:
            return {"velocity": None, "altitude": None, "bottom_track_valid": False}

        ensemble = self.buffer[:ensemble_size]
        self.buffer = self.buffer[ensemble_size:]

        # Parse bottom track data (simplified - actual PD0 is more complex)
        # Bottom track velocity typically at fixed offset in ensemble
        try:
            # This is a simplified example - real implementation needs full PD0 parsing
            # Velocity in mm/s, convert to m/s
            bt_offset = self._find_data_type(ensemble, 0x0600)  # Bottom Track ID
            if bt_offset:
                vx = struct.unpack('<h', ensemble[bt_offset+2:bt_offset+4])[0] / 1000.0
                vy = struct.unpack('<h', ensemble[bt_offset+4:bt_offset+6])[0] / 1000.0
                vz = struct.unpack('<h', ensemble[bt_offset+6:bt_offset+8])[0] / 1000.0

                # Range to bottom (4 beams, use average)
                ranges = []
                for i in range(4):
                    r = struct.unpack('<H', ensemble[bt_offset+16+i*2:bt_offset+18+i*2])[0]
                    if r > 0:
                        ranges.append(r / 100.0)  # cm to m

                altitude = sum(ranges) / len(ranges) if ranges else None

                return {
                    "velocity": [vx, vy, vz],
                    "altitude": altitude,
                    "bottom_track_valid": True,
                    "beam_ranges": ranges,
                }
        except Exception as e:
            logger.warning(f"PD0 parse error: {e}")

        return {"velocity": None, "altitude": None, "bottom_track_valid": False}

    def _find_data_type(self, ensemble: bytes, type_id: int) -> Optional[int]:
        """Find offset of data type in PD0 ensemble."""
        # Number of data types at offset 5
        n_types = ensemble[5]
        # Offsets start at byte 6
        for i in range(n_types):
            offset = struct.unpack('<H', ensemble[6+i*2:8+i*2])[0]
            if offset < len(ensemble) - 2:
                dt = struct.unpack('<H', ensemble[offset:offset+2])[0]
                if dt == type_id:
                    return offset
        return None

    def _parse_ascii(self) -> Dict[str, Any]:
        """Parse simple ASCII velocity output."""
        # Format: "VEL,Vx,Vy,Vz,Alt\r\n"
        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]  # Keep incomplete line

        for line in lines[:-1]:
            try:
                parts = line.decode('ascii').strip().split(',')
                if parts[0] == 'VEL' and len(parts) >= 5:
                    return {
                        "velocity": [float(parts[1]), float(parts[2]), float(parts[3])],
                        "altitude": float(parts[4]),
                        "bottom_track_valid": True,
                    }
            except Exception as e:
                logger.warning(f"ASCII parse error: {e}")

        return {"velocity": None, "altitude": None, "bottom_track_valid": False}

    def send_command(self, cmd: str) -> None:
        """Send command to DVL."""
        if self.serial and self.serial.is_open:
            self.serial.write(f"{cmd}\r".encode())

    def start_pinging(self) -> None:
        """Start DVL pinging (CS command)."""
        self.send_command("CS")

    def stop_pinging(self) -> None:
        """Stop DVL pinging (BREAK)."""
        if self.serial:
            self.serial.send_break()


class NortekDVL(EthernetSensorDriver):
    """
    Driver for Nortek DVL1000/500 over Ethernet.

    Protocol: NMEA-like ASCII or binary
    Default port: 9000
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''

    def read(self) -> Dict[str, Any]:
        """Read and parse Nortek DVL data."""
        if not self.socket:
            raise RuntimeError("Socket not connected")

        try:
            data = self.socket.recv(1024)
            self.buffer += data
            return self._parse_nortek()
        except Exception as e:
            logger.error(f"Nortek read error: {e}")
            return {"velocity": None, "altitude": None, "bottom_track_valid": False}

    def _parse_nortek(self) -> Dict[str, Any]:
        """Parse Nortek proprietary format."""
        # Nortek uses $PNOR,... NMEA-style sentences
        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]

        for line in lines[:-1]:
            try:
                text = line.decode('ascii').strip()
                if text.startswith('$PNORBT'):  # Bottom Track
                    # $PNORBT,time,vx,vy,vz,valid,alt,fom*cs
                    parts = text.split('*')[0].split(',')
                    if len(parts) >= 7:
                        return {
                            "velocity": [float(parts[2]), float(parts[3]), float(parts[4])],
                            "altitude": float(parts[6]),
                            "bottom_track_valid": parts[5] == '1',
                            "figure_of_merit": float(parts[7]) if len(parts) > 7 else None,
                        }
            except Exception as e:
                logger.warning(f"Nortek parse error: {e}")

        return {"velocity": None, "altitude": None, "bottom_track_valid": False}


class LinkQuestDVL(SerialSensorDriver):
    """
    Driver for LinkQuest NavQuest DVL.

    Protocol: ASCII NMEA-style
    Default baud: 115200
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''

    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse LinkQuest NavQuest format."""
        self.buffer += data
        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]

        for line in lines[:-1]:
            try:
                text = line.decode('ascii').strip()
                # NavQuest uses $PLQBT for bottom track
                if text.startswith('$PLQBT'):
                    parts = text.split('*')[0].split(',')
                    # $PLQBT,vx,vy,vz,alt,status
                    if len(parts) >= 5:
                        return {
                            "velocity": [float(parts[1]), float(parts[2]), float(parts[3])],
                            "altitude": float(parts[4]),
                            "bottom_track_valid": parts[5] == 'A' if len(parts) > 5 else True,
                        }
            except Exception as e:
                logger.warning(f"LinkQuest parse error: {e}")

        return {"velocity": None, "altitude": None, "bottom_track_valid": False}


# Simulated DVL for testing
from .base import SimulatedSensor
import numpy as np
import math


class SimulatedDVL(SimulatedSensor):
    """
    Simulated DVL for testing without hardware.
    Generates realistic velocity and altitude measurements.
    """

    def __init__(self, config: SensorConfig, true_velocity: list = None, true_altitude: float = 50.0):
        super().__init__(config)
        self.true_velocity = true_velocity or [1.0, 0.0, 0.0]
        self.true_altitude = true_altitude
        self.noise_std = 0.01  # 1 cm/s velocity noise
        self.altitude_noise_std = 0.1  # 10 cm altitude noise
        self.dropout_probability = 0.02  # 2% chance of no bottom track

    def read(self) -> Dict[str, Any]:
        """Generate simulated DVL measurement."""
        # Random dropout
        if np.random.random() < self.dropout_probability:
            return {
                "velocity": None,
                "altitude": None,
                "bottom_track_valid": False,
            }

        # Add noise to true values
        velocity = [
            v + np.random.normal(0, self.noise_std)
            for v in self.true_velocity
        ]
        altitude = self.true_altitude + np.random.normal(0, self.altitude_noise_std)

        return {
            "velocity": velocity,
            "altitude": max(0.1, altitude),  # Ensure positive
            "bottom_track_valid": True,
        }

    def set_true_state(self, velocity: list, altitude: float):
        """Update true state for simulation."""
        self.true_velocity = velocity
        self.true_altitude = altitude
