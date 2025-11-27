"""
Acoustic Modem Hardware Drivers.

Implementations for common underwater acoustic modems:
- EvoLogics S2C series
- LinkQuest UWM
- Teledyne Benthos
- Sonardyne modem

Acoustic modems provide:
- Data transmission/reception
- USBL positioning
- Range measurements
"""

from typing import Dict, Any, Optional, Callable
import struct
import logging
import time
import threading
from queue import Queue
from .base import SerialSensorDriver, EthernetSensorDriver, SensorConfig, SensorType, SimulatedSensor

logger = logging.getLogger(__name__)


class EvoLogicsModem(EthernetSensorDriver):
    """
    Driver for EvoLogics S2C series acoustic modems.

    Protocol: AT commands over TCP
    Default port: 9200
    Features: Data, USBL, ranging
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''
        self.rx_queue = Queue()
        self.position_callback: Optional[Callable] = None
        self.local_address = 1
        self.remote_address = 2

    def read(self) -> Dict[str, Any]:
        """Read and parse EvoLogics data."""
        if not self.socket:
            raise RuntimeError("Socket not connected")

        try:
            self.socket.settimeout(0.1)
            data = self.socket.recv(4096)
            self.buffer += data
            return self._parse_evologics()
        except Exception as e:
            if "timed out" not in str(e):
                logger.error(f"EvoLogics read error: {e}")
            return {"type": "idle"}

    def _parse_evologics(self) -> Dict[str, Any]:
        """Parse EvoLogics AT protocol responses."""
        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]

        result = {"type": "idle"}

        for line in lines[:-1]:
            try:
                text = line.decode('ascii').strip()

                if text.startswith('RECV'):
                    # RECV,src,dest,ack,payload_len
                    # followed by binary payload
                    parts = text.split(',')
                    if len(parts) >= 5:
                        result = {
                            "type": "received",
                            "source": int(parts[1]),
                            "destination": int(parts[2]),
                            "ack": parts[3] == 'ack',
                            "length": int(parts[4]),
                        }

                elif text.startswith('RECVIM'):
                    # Instant message received
                    parts = text.split(',')
                    if len(parts) >= 4:
                        result = {
                            "type": "instant_message",
                            "source": int(parts[1]),
                            "destination": int(parts[2]),
                            "data": parts[3] if len(parts) > 3 else "",
                        }

                elif text.startswith('USBLLONG'):
                    # USBL position: USBLLONG,time,addr,x,y,z,e,n,u,roll,pitch,yaw,...
                    parts = text.split(',')
                    if len(parts) >= 12:
                        result = {
                            "type": "usbl_position",
                            "remote_address": int(parts[2]),
                            "local_xyz": [float(parts[3]), float(parts[4]), float(parts[5])],
                            "enu": [float(parts[6]), float(parts[7]), float(parts[8])],
                            "attitude": [float(parts[9]), float(parts[10]), float(parts[11])],
                        }
                        if self.position_callback:
                            self.position_callback(result)

                elif text.startswith('RECVPBM'):
                    # Piggyback message with positioning
                    parts = text.split(',')
                    result = {
                        "type": "piggyback",
                        "source": int(parts[1]) if len(parts) > 1 else 0,
                        "range": float(parts[5]) if len(parts) > 5 else None,
                    }

                elif text.startswith('DELIVEREDIM'):
                    result = {"type": "delivered", "success": True}

                elif text.startswith('FAILEDIM'):
                    result = {"type": "delivered", "success": False}

                elif text == 'OK':
                    result = {"type": "ok"}

                elif text.startswith('ERROR'):
                    result = {"type": "error", "message": text}

            except Exception as e:
                logger.warning(f"EvoLogics parse error: {e}")

        return result

    def send_data(self, data: bytes, destination: int = None, ack: bool = True) -> bool:
        """Send data to remote modem."""
        if not self.socket:
            return False

        dest = destination or self.remote_address
        ack_flag = "ack" if ack else "noack"

        try:
            cmd = f"AT*SEND,{len(data)},{dest},{ack_flag}\r\n"
            self.socket.send(cmd.encode())
            time.sleep(0.05)
            self.socket.send(data)
            return True
        except Exception as e:
            logger.error(f"Send error: {e}")
            return False

    def send_instant_message(self, message: str, destination: int = None) -> bool:
        """Send instant message (low latency, no ack)."""
        if not self.socket:
            return False

        dest = destination or self.remote_address

        try:
            cmd = f"AT*SENDIM,{len(message)},{dest},noack,{message}\r\n"
            self.socket.send(cmd.encode())
            return True
        except Exception as e:
            logger.error(f"Instant message error: {e}")
            return False

    def request_range(self, destination: int = None) -> bool:
        """Request range measurement to remote modem."""
        if not self.socket:
            return False

        dest = destination or self.remote_address

        try:
            cmd = f"AT@ZR,{dest}\r\n"
            self.socket.send(cmd.encode())
            return True
        except Exception as e:
            logger.error(f"Range request error: {e}")
            return False

    def request_usbl_position(self, destination: int = None) -> bool:
        """Request USBL position of remote modem."""
        if not self.socket:
            return False

        dest = destination or self.remote_address

        try:
            cmd = f"AT@ZU,{dest}\r\n"
            self.socket.send(cmd.encode())
            return True
        except Exception as e:
            logger.error(f"USBL request error: {e}")
            return False

    def set_position_callback(self, callback: Callable):
        """Set callback for position updates."""
        self.position_callback = callback


class LinkQuestModem(SerialSensorDriver):
    """
    Driver for LinkQuest UWM acoustic modems.

    Protocol: ASCII/Binary over serial
    Default baud: 9600
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''
        self.address = 1

    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse LinkQuest modem responses."""
        self.buffer += data
        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]

        for line in lines[:-1]:
            try:
                text = line.decode('ascii').strip()

                if text.startswith('$LQRNG'):
                    # Range measurement: $LQRNG,addr,range,snr*cs
                    parts = text.split('*')[0].split(',')
                    if len(parts) >= 4:
                        return {
                            "type": "range",
                            "remote_address": int(parts[1]),
                            "range_m": float(parts[2]),
                            "snr_db": float(parts[3]),
                        }

                elif text.startswith('$LQRCV'):
                    # Received data: $LQRCV,src,len,data*cs
                    parts = text.split('*')[0].split(',')
                    if len(parts) >= 4:
                        return {
                            "type": "received",
                            "source": int(parts[1]),
                            "length": int(parts[2]),
                            "data": ','.join(parts[3:]),
                        }

                elif text.startswith('$LQACK'):
                    return {"type": "ack", "success": True}

                elif text.startswith('$LQNAK'):
                    return {"type": "ack", "success": False}

            except Exception as e:
                logger.warning(f"LinkQuest parse error: {e}")

        return {"type": "idle"}

    def send_data(self, data: str, destination: int) -> bool:
        """Send data to remote modem."""
        if not self.serial or not self.serial.is_open:
            return False

        try:
            cmd = f"$LQSND,{destination},{len(data)},{data}\r\n"
            self.serial.write(cmd.encode())
            return True
        except Exception as e:
            logger.error(f"Send error: {e}")
            return False

    def request_range(self, destination: int) -> bool:
        """Request range to remote modem."""
        if not self.serial or not self.serial.is_open:
            return False

        try:
            cmd = f"$LQRNG,{destination}\r\n"
            self.serial.write(cmd.encode())
            return True
        except Exception as e:
            logger.error(f"Range request error: {e}")
            return False


class TeledyneBenthosModem(SerialSensorDriver):
    """
    Driver for Teledyne Benthos ATM-900 series modems.

    Protocol: AT commands
    Default baud: 9600
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.buffer = b''

    def parse_message(self, data: bytes) -> Dict[str, Any]:
        """Parse Benthos modem responses."""
        self.buffer += data
        lines = self.buffer.split(b'\r\n')
        self.buffer = lines[-1]

        for line in lines[:-1]:
            try:
                text = line.decode('ascii').strip()

                if text.startswith('RECV:'):
                    # RECV: addr,length,data
                    content = text[5:].strip()
                    parts = content.split(',', 2)
                    if len(parts) >= 3:
                        return {
                            "type": "received",
                            "source": int(parts[0]),
                            "length": int(parts[1]),
                            "data": parts[2],
                        }

                elif text.startswith('RANGE:'):
                    # RANGE: addr,distance
                    content = text[6:].strip()
                    parts = content.split(',')
                    if len(parts) >= 2:
                        return {
                            "type": "range",
                            "remote_address": int(parts[0]),
                            "range_m": float(parts[1]),
                        }

                elif text == 'OK':
                    return {"type": "ok"}

                elif text.startswith('ERROR'):
                    return {"type": "error", "message": text}

            except Exception as e:
                logger.warning(f"Benthos parse error: {e}")

        return {"type": "idle"}

    def send_data(self, data: str, destination: int) -> bool:
        """Send data via Benthos modem."""
        if not self.serial or not self.serial.is_open:
            return False

        try:
            cmd = f"AT+SEND={destination},{len(data)},{data}\r"
            self.serial.write(cmd.encode())
            return True
        except Exception as e:
            logger.error(f"Send error: {e}")
            return False


class SimulatedAcousticModem(SimulatedSensor):
    """
    Simulated acoustic modem for testing.
    Models channel effects, latency, and packet loss.
    """

    def __init__(self, config: SensorConfig):
        super().__init__(config)
        self.rx_queue = Queue()
        self.tx_queue = Queue()

        # Channel parameters
        self.sound_speed = 1500.0  # m/s
        self.packet_loss_rate = 0.05  # 5% loss
        self.bit_error_rate = 1e-4
        self.max_range = 3000.0  # meters

        # Simulated remote positions
        self.remote_positions = {
            2: [100.0, 0.0, -50.0],  # x, y, z
            3: [0.0, 100.0, -50.0],
            4: [-100.0, 0.0, -50.0],
        }
        self.local_position = [0.0, 0.0, -30.0]

    def read(self) -> Dict[str, Any]:
        """Check for received messages."""
        if not self.rx_queue.empty():
            return self.rx_queue.get()
        return {"type": "idle"}

    def send_data(self, data: bytes, destination: int, ack: bool = True) -> bool:
        """Simulate sending data."""
        import numpy as np

        # Check if in range
        if destination in self.remote_positions:
            pos = self.remote_positions[destination]
            distance = np.linalg.norm(np.array(pos) - np.array(self.local_position))

            if distance > self.max_range:
                logger.warning(f"Destination {destination} out of range: {distance:.0f}m")
                return False

            # Simulate packet loss
            if np.random.random() < self.packet_loss_rate:
                logger.info("Simulated packet loss")
                return False

            # Simulate propagation delay
            delay = distance / self.sound_speed

            # Queue successful transmission (with delay)
            threading.Timer(delay, self._simulate_ack, args=[destination, ack]).start()

            return True

        return False

    def _simulate_ack(self, destination: int, ack_requested: bool):
        """Simulate acknowledgment after propagation delay."""
        if ack_requested:
            self.rx_queue.put({
                "type": "delivered",
                "success": True,
                "destination": destination,
            })

    def request_range(self, destination: int) -> bool:
        """Simulate range measurement."""
        import numpy as np

        if destination in self.remote_positions:
            pos = self.remote_positions[destination]
            true_range = np.linalg.norm(np.array(pos) - np.array(self.local_position))

            # Add measurement noise (proportional to range)
            noise = np.random.normal(0, 0.001 * true_range)
            measured_range = true_range + noise

            # Two-way travel time delay
            delay = 2 * true_range / self.sound_speed

            def queue_range():
                self.rx_queue.put({
                    "type": "range",
                    "remote_address": destination,
                    "range_m": measured_range,
                    "true_range": true_range,
                })

            threading.Timer(delay, queue_range).start()
            return True

        return False

    def simulate_receive(self, source: int, data: str):
        """Simulate receiving a message from a remote modem."""
        self.rx_queue.put({
            "type": "received",
            "source": source,
            "data": data,
            "length": len(data),
        })

    def set_local_position(self, position: list):
        """Update local position for simulation."""
        self.local_position = position

    def set_remote_position(self, address: int, position: list):
        """Update remote modem position."""
        self.remote_positions[address] = position
