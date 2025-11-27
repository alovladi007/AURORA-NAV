# AURORA-NAV User Guide

## AUV Navigation & Communications Simulator

**Version:** 1.0
**Last Updated:** November 2025

---

## Table of Contents

1. [Introduction](#introduction)
2. [Getting Started](#getting-started)
3. [Dashboard Overview](#dashboard-overview)
4. [Navigation Simulations](#navigation-simulations)
5. [Communications Simulations](#communications-simulations)
6. [Mission Configuration](#mission-configuration)
7. [System Presets](#system-presets)
8. [Best Practices](#best-practices)
9. [Troubleshooting](#troubleshooting)

---

## 1. Introduction

AURORA-NAV is a comprehensive AUV (Autonomous Underwater Vehicle) navigation and communications simulation platform designed for:

- **Algorithm Development**: Test EKF tuning, sensor fusion algorithms
- **Mission Planning**: Plan and validate mission profiles before deployment
- **Communications Design**: Optimize acoustic link parameters and MAC protocols
- **Training**: Educate operators on system behavior and limitations

### Mission Parameters Supported

| Parameter | Range | Recommended |
|-----------|-------|-------------|
| Depth | 50-150m | 75-100m |
| Operating Radius | 3-8km | 5km |
| Total Path | 10-15km | 12km |
| Duration | 1.5-3 hours | 2.5 hours |
| Navigation Drift | <2% | <0.5% |
| CEP | <20m | <10m |

---

## 2. Getting Started

### Accessing the Platform

1. Open your browser to `http://localhost:5003`
2. The dashboard provides access to all simulation modules

### System Requirements

- Docker Desktop (for containerized deployment)
- Modern web browser (Chrome, Firefox, Safari)
- Minimum 8GB RAM for Monte Carlo simulations

### Quick Start

1. Navigate to **Simulations > Navigation > INS** for basic navigation testing
2. Use **Simulations > Communications > Link Budget** for comms analysis
3. Access **Mission Config** to configure complete mission profiles

---

## 3. Dashboard Overview

### Main Navigation

```
├── Simulations
│   ├── Navigation
│   │   ├── INS Drift          - Pure INS without corrections
│   │   ├── IMU Simulation     - Detailed IMU sensor modeling
│   │   ├── DVL Aiding         - DVL-corrected navigation
│   │   ├── LBL Positioning    - Acoustic positioning
│   │   ├── EKF Fusion         - Extended Kalman Filter
│   │   ├── Monte Carlo        - Statistical analysis
│   │   └── More...
│   ├── Communications
│   │   ├── Link Budget        - Power/margin calculations
│   │   ├── MAC Protocols      - ALOHA, CSMA, TDMA
│   │   ├── FEC Coding         - Error correction
│   │   ├── Channel Model      - Multipath, delay spread
│   │   └── More...
│   └── ML
│       ├── INS Correction     - ML-enhanced navigation
│       └── Channel Prediction - Adaptive communications
├── Mission Config              - Complete mission setup
└── Organizations               - Multi-tenant management
```

---

## 4. Navigation Simulations

### 4.1 INS Drift Simulation

**Purpose:** Demonstrate unbounded INS error growth without external corrections.

**Parameters:**
- **IMU Grade:** Consumer, Tactical, Navigation
- **Trajectory:** Start/End points, speed
- **Duration:** Simulation length

**Key Outputs:**
- Position error over time
- Drift percentage (error / distance traveled)
- RMS errors (horizontal, vertical)

**Expected Results:**
| IMU Grade | Drift at 10km |
|-----------|---------------|
| Consumer | ~2.0% (200m) |
| Tactical | ~1.5% (150m) |
| Navigation | ~0.5% (50m) |

### 4.2 DVL Aiding

**Purpose:** Show improvement from Doppler Velocity Log corrections.

**Key Parameters:**
- **DVL Rate:** 5-10 Hz typical
- **Velocity Noise:** 0.001-0.01 m/s
- **Max Altitude:** 200m (bottom lock range)

**Expected Improvement:**
- 2000-3000x reduction in final position error
- <0.2% drift with tactical IMU + DVL

### 4.3 LBL Positioning

**Purpose:** Acoustic positioning with transponder array.

**Configuration:**
- **Array Size:** 500-3000m baseline
- **Transponders:** 4 (square array recommended)
- **Update Rate:** 0.1-0.5 Hz

**Outputs:**
- CEP (Circular Error Probable) at 50%
- GDOP map across operating area
- Valid measurement percentage

### 4.4 Monte Carlo Analysis

**Purpose:** Statistical confidence in navigation performance.

**Configuration:**
- **N Runs:** 100-1000+ recommended
- **Randomize:** Biases, noise, initial conditions
- **Simulation Type:** INS drift or DVL aiding

**Outputs:**
- CEP50 and R95 (95th percentile error)
- Success rate (percentage meeting targets)
- Error distribution histograms

---

## 5. Communications Simulations

### 5.1 Link Budget Analysis

**Purpose:** Verify acoustic communication viability.

**Parameters:**
- **Frequency:** 10-30 kHz
- **Range:** 500-1500m
- **Depth:** 50-150m

**Key Outputs:**
- Transmission loss (dB)
- SNR at receiver
- Fade margin (should be >10-15 dB)

**Recommended Configurations:**
| Range | Frequency | Data Rate | Margin |
|-------|-----------|-----------|--------|
| 500m | 25 kHz | 1000 bps | 78 dB |
| 1000m | 15 kHz | 500 bps | 87 dB |
| 1500m | 10 kHz | 300 bps | 90 dB |

### 5.2 MAC Protocol Comparison

**Purpose:** Select optimal medium access control.

**Protocols Available:**
- **Pure ALOHA:** Lowest latency, good for low traffic
- **Slotted ALOHA:** Better throughput than pure
- **CSMA/CA:** Best for multi-node networks
- **TDMA:** Guaranteed access, highest latency

**Key Metrics:**
- Average delay (ms)
- Throughput (bps)
- Collision probability
- Packet delivery ratio

### 5.3 FEC Coding

**Purpose:** Error correction strategy selection.

**Coding Types:**
- **Convolutional:** 5.4 dB coding gain (recommended)
- **Turbo:** Higher gain, more complexity
- **LDPC:** Best for high SNR
- **Reed-Solomon:** Block codes, burst errors

### 5.4 Relay Buoy Network

**Purpose:** Extended range operations.

**Configuration:**
- **Number of Buoys:** 3-4 for 8km radius
- **Buoy Spacing:** 2-3 km
- **Acoustic Link:** Same as vehicle config
- **RF Uplink:** 2.4 GHz, 1 Mbps

---

## 6. Mission Configuration

### Access
Navigate to `/mission-config` for the Mission Configurator interface.

### Step-by-Step Configuration

1. **Select Navigation Preset:**
   - Basic: Consumer IMU + DVL (testing only)
   - Tactical: Tactical IMU + DVL (recommended)
   - Precision: Tactical IMU + DVL + LBL (high accuracy)
   - Survey: Navigation IMU + DVL + LBL + GPS

2. **Select Communications Preset:**
   - Short Range: 500m, 25kHz, 1000bps
   - Standard: 1km, 15kHz, 500bps (recommended)
   - Long Range: 1.5km, 10kHz, 300bps
   - Satellite: Long range + Iridium uplink

3. **Select Mission Preset (Optional):**
   - Survey: Deep water scientific survey
   - Inspection: Harbor infrastructure inspection
   - Transit: Long-range point-to-point
   - Search: Spiral search pattern

4. **Review Configuration:**
   - Expected drift percentage
   - CEP estimate
   - Communications range/margin
   - Mission feasibility analysis

### Feasibility Analysis

The configurator calculates:
- **Mission Time:** Based on path length and speed
- **Available Time:** Duration minus reserve
- **Time Margin:** Safety buffer
- **Feasibility:** Pass/Fail assessment

---

## 7. System Presets

### Navigation Presets

| Preset | IMU | DVL | LBL | Drift | CEP |
|--------|-----|-----|-----|-------|-----|
| Basic | Consumer | ✓ | - | 2.0% | 100m |
| Tactical | Tactical | ✓ | - | 0.2% | 50m |
| Precision | Tactical | ✓ | ✓ | 0.1% | 5m |
| Survey | Navigation | ✓ | ✓ | 0.05% | 2m |

### Communications Presets

| Preset | Freq | Range | Rate | Use Case |
|--------|------|-------|------|----------|
| Short Range | 25kHz | 500m | 1000bps | Harbor ops |
| Standard | 15kHz | 1000m | 500bps | General use |
| Long Range | 10kHz | 1500m | 300bps | Extended |
| Satellite | 10kHz | 1500m+ | 300bps | Remote ops |

### Mission Presets

| Preset | Depth | Path | Duration | Nav | Comms |
|--------|-------|------|----------|-----|-------|
| Survey | 100-150m | 12km | 2.5hr | Tactical | Standard |
| Inspection | 5-25m | 3km | 1.5hr | Precision | Short Range |
| Transit | 50-100m | 15km | 3hr | Survey | Satellite |
| Search | 50-100m | 10km | 2hr | Tactical | Standard |

---

## 8. Best Practices

### Mission Planning

1. **Always run Monte Carlo** before deployment (1000+ runs)
2. **Verify communications coverage** with link budget
3. **Plan for 25-30% battery reserve**
4. **Include abort procedures** in mission plan

### Sensor Selection

1. **Tactical IMU + DVL** is sufficient for most missions
2. **Add LBL** only for high-precision requirements (<10m CEP)
3. **GPS surface fixes** extend transit range accuracy

### Communications

1. **Use 15kHz standard** unless specific requirements
2. **Plan relay buoys** for ranges >1km
3. **Enable FEC** (convolutional coding recommended)
4. **Allow 10-15dB fade margin** minimum

### Safety

1. **Enable emergency surfacing** capability
2. **Set comms loss abort timer** (5 min recommended)
3. **Monitor battery reserve** throughout mission
4. **Have manual override procedures** ready

---

## 9. Troubleshooting

### Common Issues

**Issue:** High INS drift
- Check IMU grade selection
- Verify DVL bottom lock (altitude < max range)
- Consider LBL aiding for long missions

**Issue:** Poor communications reliability
- Verify link budget margin (>15dB)
- Check for multipath interference
- Consider lower frequency for longer range

**Issue:** Monte Carlo returns NaN
- Ensure valid trajectory configuration
- Check IMU parameters are reasonable
- Reduce parallel workers if memory limited

**Issue:** Frontend not loading
- Verify Docker containers running: `docker ps`
- Check backend health: `curl http://localhost:5002/health`
- Restart frontend: `docker compose restart frontend`

### Getting Help

- API Documentation: http://localhost:5002/api/v1/docs
- GitHub Issues: [Project Repository]
- System Logs: `docker logs aurora-backend`

---

## Appendix A: API Reference

### Key Endpoints

```
GET  /api/v1/presets/summary          - All available presets
GET  /api/v1/presets/navigation       - Navigation presets
GET  /api/v1/presets/communications   - Communications presets
GET  /api/v1/presets/missions         - Mission presets
POST /api/v1/presets/configure        - Configure complete system
POST /api/v1/simulations/run/ins-drift    - Run INS simulation
POST /api/v1/simulations/run/dvl-aiding   - Run DVL simulation
POST /api/v1/simulations/run/monte-carlo  - Run statistical analysis
POST /api/v1/communications/link-budget   - Calculate link budget
POST /api/v1/communications/mac/compare   - Compare MAC protocols
```

### Example: Configure Tactical Mission

```bash
curl -X POST http://localhost:5002/api/v1/presets/configure \
  -H "Content-Type: application/json" \
  -d '{
    "navigation_preset": "tactical",
    "communications_preset": "standard",
    "mission_preset": "survey"
  }'
```

---

## Appendix B: Glossary

- **CEP:** Circular Error Probable (50th percentile horizontal error)
- **DVL:** Doppler Velocity Log
- **EKF:** Extended Kalman Filter
- **FEC:** Forward Error Correction
- **GDOP:** Geometric Dilution of Precision
- **IMU:** Inertial Measurement Unit
- **INS:** Inertial Navigation System
- **LBL:** Long Baseline (acoustic positioning)
- **MAC:** Medium Access Control
- **R95:** 95th percentile error radius
- **USBL:** Ultra-Short Baseline

---

*AURORA-NAV - Autonomous Underwater Research & Operations Navigation*
