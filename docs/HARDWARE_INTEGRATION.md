# Hardware Integration Guide

This guide explains how to transition AURORA-NAV from simulation mode to real-world hardware operation with actual AUV sensors.

## Table of Contents

1. [Overview](#overview)
2. [Supported Hardware](#supported-hardware)
3. [Hardware Configuration](#hardware-configuration)
4. [API Usage](#api-usage)
5. [Sensor Wiring and Connections](#sensor-wiring-and-connections)
6. [Calibration Procedures](#calibration-procedures)
7. [Troubleshooting](#troubleshooting)

---

## Overview

AURORA-NAV supports three operation modes:

| Mode | Description | Use Case |
|------|-------------|----------|
| **Simulation** | All sensors are simulated | Development, testing, training |
| **Hardware** | All sensors are real hardware | Production AUV deployment |
| **Hybrid** | Mix of real and simulated | Testing individual sensors |

### Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    AURORA-NAV Backend                        │
├─────────────────────────────────────────────────────────────┤
│                    Hardware API Layer                        │
│    /api/v1/hardware/init, /connect, /read, /stream          │
├─────────────────────────────────────────────────────────────┤
│                    Sensor Manager                            │
│    - Unified interface for all sensors                       │
│    - Thread-safe polling                                     │
│    - Data logging                                            │
├─────────────────────────────────────────────────────────────┤
│               Hardware Drivers                               │
│  ┌─────────┐  ┌─────────┐  ┌─────────────────┐              │
│  │   INS   │  │   DVL   │  │ Acoustic Modem  │              │
│  │ Drivers │  │ Drivers │  │    Drivers      │              │
│  └────┬────┘  └────┬────┘  └───────┬─────────┘              │
│       │            │               │                         │
├───────┼────────────┼───────────────┼─────────────────────────┤
│       ▼            ▼               ▼                         │
│  ┌─────────────────────────────────────────────────────┐    │
│  │           Physical Hardware Layer                    │    │
│  │  Serial Ports  │  Ethernet  │  USB  │  RS-422/485   │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

---

## Supported Hardware

### Inertial Navigation Systems (INS)

| Manufacturer | Model | Interface | Driver |
|--------------|-------|-----------|--------|
| iXblue | PHINS | Ethernet (TCP 4001) | `phins` |
| SBG Systems | Ellipse, Ekinox | Serial/Ethernet | `sbg` |
| KVH | 1750 FOG | Serial (921600 baud) | `kvh` |

### Doppler Velocity Logs (DVL)

| Manufacturer | Model | Interface | Driver |
|--------------|-------|-----------|--------|
| Teledyne RDI | Workhorse, Pathfinder | Serial (9600-115200) | `teledyne` |
| Nortek | DVL1000, DVL500 | Ethernet (TCP 9000) | `nortek` |
| LinkQuest | NavQuest | Serial (115200) | `linkquest` |

### Acoustic Modems

| Manufacturer | Model | Interface | Driver |
|--------------|-------|-----------|--------|
| EvoLogics | S2C series | Ethernet (TCP 9200) | `evologics` |
| LinkQuest | UWM series | Serial (9600) | `linkquest` |
| Teledyne Benthos | ATM-900 | Serial (9600) | `benthos` |

---

## Hardware Configuration

### Environment Variables

Set these before starting the backend:

```bash
# Operation mode
export AURORA_HARDWARE_MODE=hardware  # simulation, hardware, or hybrid

# INS Configuration
export INS_DRIVER=phins
export INS_IP=192.168.1.100
export INS_PORT=4001

# DVL Configuration
export DVL_DRIVER=teledyne
export DVL_SERIAL_PORT=/dev/ttyUSB0
export DVL_BAUDRATE=9600

# Acoustic Modem Configuration
export MODEM_DRIVER=evologics
export MODEM_IP=192.168.1.101
export MODEM_PORT=9200
```

### Docker Configuration

For Docker deployment, mount serial devices and configure networking:

```yaml
# docker-compose.hardware.yml
version: '3.8'
services:
  backend:
    build: ./backend
    ports:
      - "5002:5002"
    devices:
      - "/dev/ttyUSB0:/dev/ttyUSB0"  # DVL
      - "/dev/ttyUSB1:/dev/ttyUSB1"  # Optional: additional sensors
    environment:
      - AURORA_HARDWARE_MODE=hardware
      - INS_DRIVER=phins
      - INS_IP=192.168.1.100
      - DVL_DRIVER=teledyne
      - DVL_SERIAL_PORT=/dev/ttyUSB0
      - MODEM_DRIVER=evologics
      - MODEM_IP=192.168.1.101
    networks:
      - auv_network

networks:
  auv_network:
    driver: bridge
```

---

## API Usage

### Initialize Sensors

```bash
# Simulation mode (default)
curl -X POST http://localhost:5002/api/v1/hardware/init \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "simulation",
    "imu_grade": "tactical"
  }'

# Hardware mode
curl -X POST http://localhost:5002/api/v1/hardware/init \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "hardware",
    "ins_driver": "phins",
    "ins_ip": "192.168.1.100",
    "dvl_driver": "teledyne",
    "dvl_port": "/dev/ttyUSB0",
    "modem_driver": "evologics",
    "modem_ip": "192.168.1.101"
  }'
```

### Connect to Sensors

```bash
curl -X POST http://localhost:5002/api/v1/hardware/connect
```

### Start Polling

```bash
curl -X POST http://localhost:5002/api/v1/hardware/start
```

### Read Sensor Data

```bash
# Read all sensors
curl http://localhost:5002/api/v1/hardware/read/all

# Read individual sensors
curl http://localhost:5002/api/v1/hardware/read/ins
curl http://localhost:5002/api/v1/hardware/read/dvl
curl http://localhost:5002/api/v1/hardware/read/modem
```

### Stream Real-Time Data (SSE)

```bash
curl http://localhost:5002/api/v1/hardware/stream
```

### Check Sensor Health

```bash
curl http://localhost:5002/api/v1/hardware/health
```

### Disconnect

```bash
curl -X POST http://localhost:5002/api/v1/hardware/stop
curl -X POST http://localhost:5002/api/v1/hardware/disconnect
```

---

## Sensor Wiring and Connections

### Serial Port Configuration (Linux)

```bash
# Find connected serial devices
ls -la /dev/ttyUSB*
dmesg | grep tty

# Set permissions
sudo usermod -a -G dialout $USER
sudo chmod 666 /dev/ttyUSB0

# Verify configuration
stty -F /dev/ttyUSB0
```

### Network Configuration

For Ethernet sensors, ensure proper network setup:

```bash
# Set static IP for sensor network interface
sudo ip addr add 192.168.1.1/24 dev eth1
sudo ip link set eth1 up

# Verify connectivity
ping 192.168.1.100  # INS
ping 192.168.1.101  # Modem
```

### Typical AUV Wiring Diagram

```
┌────────────────────────────────────────────────────────────┐
│                      AUV Main Computer                      │
│                                                             │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐       │
│  │  eth0   │  │  eth1   │  │ ttyUSB0 │  │ ttyUSB1 │       │
│  └────┬────┘  └────┬────┘  └────┬────┘  └────┬────┘       │
└───────┼───────────┼───────────┼───────────┼────────────────┘
        │           │           │           │
        │           │           │           │
   To shore    ┌────┴────┐  ┌───┴────┐  ┌───┴────┐
   (surface)   │   INS   │  │  DVL   │  │ Modem  │
               │  PHINS  │  │Teledyne│  │EvoLogics│
               │Ethernet │  │ Serial │  │ Serial │
               │192.168. │  │ RS-232 │  │ RS-232 │
               │  1.100  │  │        │  │        │
               └─────────┘  └────────┘  └────────┘
```

---

## Calibration Procedures

### INS Alignment

1. **Static Alignment (Leveling)**
   - AUV must be stationary
   - Duration: 2-5 minutes
   - Determines roll/pitch reference

2. **Gyrocompassing**
   - Determines true heading
   - Duration: 5-15 minutes
   - Requires latitude input

3. **Transfer Alignment (if GPS available)**
   - Use surface GPS for initial position
   - More accurate than pure gyrocompassing

### DVL Calibration

1. **Mounting Alignment**
   - Measure physical mounting angles
   - Configure in sensor config:
   ```python
   dvl_config = SensorConfig(
       sensor_type=SensorType.DVL,
       rotation_deg=(0.0, 2.5, -1.0),  # Roll, Pitch, Heading offsets
   )
   ```

2. **Velocity Scale Factor**
   - Compare DVL velocity with known speed
   - Apply correction factor

### Acoustic Modem Configuration

1. **Set modem addresses**
   - Local address: Vehicle ID
   - Remote addresses: Surface buoy, other vehicles

2. **Configure acoustic parameters**
   - Transmission power
   - Modulation scheme
   - Carrier frequency

---

## Troubleshooting

### Common Issues

#### 1. Serial Port Permission Denied

```bash
# Error: Permission denied: '/dev/ttyUSB0'
sudo usermod -a -G dialout $USER
# Log out and back in
```

#### 2. Network Sensor Not Responding

```bash
# Check connectivity
ping 192.168.1.100

# Check if port is open
nc -zv 192.168.1.100 4001

# Check firewall
sudo iptables -L
```

#### 3. INS Not Aligning

- Verify AUV is stationary
- Check power supply stability
- Ensure proper latitude configuration
- Allow sufficient warm-up time (10+ minutes)

#### 4. DVL No Bottom Track

- Check altitude (must be < max range)
- Verify transducer not blocked
- Check for bubbles in water column
- Verify power supply

#### 5. Acoustic Modem Low Range

- Check transmit power setting
- Verify frequency matches environment
- Check for interference sources
- Verify transducer not fouled

### Logging and Diagnostics

Enable detailed logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

Check sensor health via API:

```bash
curl http://localhost:5002/api/v1/hardware/health | python -m json.tool
```

---

## Integration with EKF Navigation Filter

The SensorManager automatically feeds data to the EKF filter. Register callbacks:

```python
from app.drivers import create_sensor_manager

# Create manager
manager = create_sensor_manager(
    use_hardware=True,
    ins_ip="192.168.1.100",
    dvl_port="/dev/ttyUSB0",
)

# Connect and start
manager.connect()
manager.start()

# Register callbacks for EKF
def on_ins_update(data):
    if data.get("is_valid"):
        ekf.predict(data)

def on_dvl_update(data):
    if data.get("bottom_track_valid"):
        ekf.update_velocity(data["velocity"])

manager.on_ins_data(on_ins_update)
manager.on_dvl_data(on_dvl_update)
```

---

## Production Deployment Checklist

- [ ] All sensors powered and communicating
- [ ] Serial ports configured with correct baud rates
- [ ] Network addresses configured correctly
- [ ] INS completed alignment procedure
- [ ] DVL verified bottom track acquisition
- [ ] Acoustic modem range tested
- [ ] EKF filter initialized and converging
- [ ] Data logging enabled
- [ ] Emergency fallback procedures documented
- [ ] Pre-dive checklist completed
