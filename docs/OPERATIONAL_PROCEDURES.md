# AURORA-NAV Operational Procedures

## AUV Mission Planning and Execution Checklists

**Document Version:** 1.0
**Classification:** Operational
**Last Updated:** November 2025

---

## Table of Contents

1. [Pre-Mission Planning Checklist](#1-pre-mission-planning-checklist)
2. [Navigation System Validation](#2-navigation-system-validation)
3. [Communications System Validation](#3-communications-system-validation)
4. [Mission Configuration Procedure](#4-mission-configuration-procedure)
5. [Monte Carlo Analysis Procedure](#5-monte-carlo-analysis-procedure)
6. [Go/No-Go Decision Criteria](#6-gono-go-decision-criteria)
7. [Emergency Procedures](#7-emergency-procedures)
8. [Post-Mission Analysis](#8-post-mission-analysis)

---

## 1. Pre-Mission Planning Checklist

### 1.1 Mission Requirements Review

- [ ] **Objective defined:** Survey, inspection, transit, or search
- [ ] **Operating area:** Coordinates, boundaries, exclusion zones
- [ ] **Depth profile:** Min/max depth, seafloor topology
- [ ] **Duration:** Mission time + reserve (recommend 25-30%)
- [ ] **Accuracy requirements:** Navigation CEP, drift tolerance

### 1.2 Environmental Assessment

- [ ] **Weather forecast:** Sea state, current predictions
- [ ] **Sound velocity profile:** SVP data for area/season
- [ ] **Seafloor type:** Sand, rock, mud (affects DVL)
- [ ] **Biological activity:** Marine life interference potential
- [ ] **Shipping traffic:** AIS data, vessel avoidance

### 1.3 Equipment Status

- [ ] **AUV systems:** Power, propulsion, control surfaces
- [ ] **Navigation sensors:** IMU, DVL, pressure, GPS (surface)
- [ ] **Communications:** Acoustic modem, RF antenna
- [ ] **Support equipment:** Relay buoys, recovery gear

---

## 2. Navigation System Validation

### 2.1 Sensor Configuration

**Step 1:** Select IMU Grade
```
Run: GET /api/v1/presets/navigation
Select: tactical (recommended) or higher
```

**Step 2:** Verify DVL Parameters
- Update rate: 5-10 Hz
- Max altitude: 200m (confirm seafloor depth < max)
- Bottom track: Enabled
- Water track: Enabled (backup)

**Step 3:** Configure LBL (if required)
- Array baseline: 500-3000m
- Transponder count: 4 (square array)
- Calibration: Complete prior to mission

### 2.2 Navigation Validation Tests

**Test A: INS Drift Baseline**
```bash
curl -X POST http://localhost:5002/api/v1/simulations/run/ins-drift \
  -H "Content-Type: application/json" \
  -d '{
    "imu_grade": "tactical",
    "trajectory": {"start": [0,0], "end": [10000,0], "speed": 2.0}
  }'
```
- [ ] **Pass Criteria:** Drift < 2% at mission distance

**Test B: DVL Aiding Performance**
```bash
curl -X POST http://localhost:5002/api/v1/simulations/run/dvl-aiding \
  -H "Content-Type: application/json" \
  -d '{
    "imu_grade": "tactical",
    "dvl_rate_hz": 5.0
  }'
```
- [ ] **Pass Criteria:** Final error < 0.5% of distance traveled

**Test C: LBL Positioning (if applicable)**
```bash
curl -X POST http://localhost:5002/api/v1/simulations/run/lbl-positioning \
  -H "Content-Type: application/json" \
  -d '{
    "array_baseline_m": 3000,
    "num_transponders": 4
  }'
```
- [ ] **Pass Criteria:** CEP < 10m within array

### 2.3 Expected Performance Summary

| Configuration | 10km Drift | Expected CEP |
|---------------|------------|--------------|
| Tactical IMU + DVL | 0.2% (20m) | 50m |
| Tactical + DVL + LBL | 0.1% (10m) | 5m |
| Navigation + DVL + LBL | 0.05% (5m) | 2m |

---

## 3. Communications System Validation

### 3.1 Link Budget Analysis

**Step 1:** Calculate Operating Parameters
```bash
curl -X POST http://localhost:5002/api/v1/communications/link-budget \
  -H "Content-Type: application/json" \
  -d '{
    "frequency_khz": 15,
    "range_m": 1000,
    "depth_m": 75,
    "tx_power_db": 185
  }'
```

**Step 2:** Verify Results
- [ ] **Transmission Loss:** < 60 dB at operating range
- [ ] **SNR:** > 30 dB
- [ ] **Fade Margin:** > 15 dB (critical)

### 3.2 MAC Protocol Selection

**Decision Matrix:**

| Traffic Level | Nodes | Recommended MAC |
|---------------|-------|-----------------|
| Low | 1-3 | Pure ALOHA |
| Medium | 3-5 | Slotted ALOHA |
| High | 5+ | CSMA/CA |
| Scheduled | Any | TDMA |

**Validation Test:**
```bash
curl -X POST http://localhost:5002/api/v1/communications/mac/compare \
  -H "Content-Type: application/json" \
  -d '{
    "num_nodes": 5,
    "packet_rate_hz": 0.1,
    "simulation_duration_s": 300
  }'
```
- [ ] **Pass Criteria:** Delivery ratio > 95%, delay < 2000ms

### 3.3 FEC Configuration

**Recommended:** Convolutional coding (Rate 1/2)
- Coding gain: 5.4 dB
- Complexity: Low
- Latency impact: Minimal

### 3.4 Relay Buoy Network (Extended Range)

**Buoy Placement:**
```
Coverage Radius = 8km
Recommended Buoys = 4
Spacing = 2.5km apart

Pattern:
  B1 (0,0) - Base station
  B2 (2500,0)
  B3 (5000,0)
  B4 (7500,0)
```

**Validation:**
- [ ] All buoys responding
- [ ] RF uplink > -80 dBm
- [ ] Acoustic links > 15 dB margin

---

## 4. Mission Configuration Procedure

### 4.1 Using Mission Configurator

**Step 1:** Access Configuration Interface
- Navigate to: http://localhost:5003/mission-config

**Step 2:** Select Presets
1. Navigation: `tactical` (most missions) or `precision` (high accuracy)
2. Communications: `standard` (1km) or `long_range` (1.5km)
3. Mission: Select matching profile or leave blank for custom

**Step 3:** Review Configuration
```bash
curl -X POST http://localhost:5002/api/v1/presets/configure \
  -H "Content-Type: application/json" \
  -d '{
    "navigation_preset": "tactical",
    "communications_preset": "standard",
    "mission_preset": "survey"
  }'
```

**Step 4:** Verify Derived Parameters
- [ ] Navigation meets drift target
- [ ] Communications margin adequate
- [ ] Mission feasibility: PASS

### 4.2 Custom Configuration

For non-standard missions, override specific parameters:
```json
{
  "navigation_preset": "tactical",
  "communications_preset": "standard",
  "custom_overrides": {
    "navigation.dvl.rate_hz": 10.0,
    "communications.acoustic_modem.frequency_khz": 20.0
  }
}
```

---

## 5. Monte Carlo Analysis Procedure

### 5.1 Purpose

Monte Carlo analysis provides statistical confidence in mission success probability. **Required before any operational deployment.**

### 5.2 Execution Steps

**Step 1:** Configure Analysis
```bash
curl -X POST http://localhost:5002/api/v1/simulations/run/monte-carlo \
  -H "Content-Type: application/json" \
  -d '{
    "n_runs": 1000,
    "simulation_type": "ins_drift",
    "imu_grade": "tactical",
    "trajectory": {
      "start": [0, 0],
      "end": [10000, 0],
      "speed": 2.0,
      "dt": 0.5
    },
    "randomize_biases": true,
    "randomize_noise": true,
    "randomize_initial_conditions": true
  }'
```

**Step 2:** Review Results

Key metrics to evaluate:
- **CEP50:** Median position error
- **R95:** 95th percentile error
- **Success Rate (2%):** Percentage of runs with < 2% drift
- **Success Rate (0.5%):** Percentage meeting precision target

### 5.3 Acceptance Criteria

| Metric | Minimum | Recommended |
|--------|---------|-------------|
| n_runs | 100 | 1000 |
| CEP50 | < 50m | < 20m |
| R95 | < 100m | < 50m |
| Success Rate (2%) | > 90% | > 99% |
| Success Rate (0.5%) | > 50% | > 80% |

### 5.4 Action if Criteria Not Met

1. **Upgrade IMU grade** (consumer → tactical → navigation)
2. **Add DVL aiding** if not already configured
3. **Add LBL positioning** for precision requirements
4. **Reduce mission distance** or add waypoint corrections
5. **Review environmental conditions** (currents, temperature gradients)

---

## 6. Go/No-Go Decision Criteria

### 6.1 Navigation Go/No-Go

| Criterion | Go | No-Go |
|-----------|-----|-------|
| INS drift at mission distance | < 2% | > 2% |
| DVL bottom lock | Confirmed | Not available |
| LBL GDOP (if required) | < 5 | > 10 |
| Monte Carlo success rate | > 90% | < 90% |
| GPS fix quality (surface) | PDOP < 2 | PDOP > 5 |

### 6.2 Communications Go/No-Go

| Criterion | Go | No-Go |
|-----------|-----|-------|
| Link margin | > 15 dB | < 10 dB |
| Packet delivery ratio | > 95% | < 90% |
| Round-trip latency | < 5s | > 10s |
| Relay buoy status | All responding | Any failed |

### 6.3 Environmental Go/No-Go

| Criterion | Go | No-Go |
|-----------|-----|-------|
| Sea state | < 3 | > 4 |
| Visibility | > 3nm | < 1nm |
| Current speed | < 1.5 kt | > 2.5 kt |
| Shipping traffic | Clear | Heavy |

### 6.4 Final Decision Matrix

```
Total Go Criteria Met:
  - All Navigation: Required
  - All Communications: Required
  - Environmental: 3/4 minimum

Final Decision: GO / NO-GO / CONDITIONAL GO
Conditional: Document specific limitations/mitigations
```

---

## 7. Emergency Procedures

### 7.1 Communications Loss

**Trigger:** No contact for > 5 minutes (configurable)

**Automatic Response:**
1. Continue current waypoint for 2 minutes
2. Attempt high-power ping sequence
3. If no response, initiate abort pattern
4. Surface at pre-planned emergency waypoint

**Manual Response:**
1. Deploy backup acoustic source
2. Attempt RF contact if vehicle surfaced
3. Initiate visual/acoustic search pattern

### 7.2 Navigation Degradation

**DVL Loss:**
- Continue on INS only
- Reduce mission to 50% remaining
- Surface for GPS fix every 15 minutes

**LBL Loss (if primary):**
- Fall back to DVL-only mode
- Update mission limits per DVL capability

### 7.3 Emergency Surfacing

**Automatic Triggers:**
- Battery < 15%
- Communications loss > abort timer
- Depth exceeded safety limit
- Critical system fault

**Surface Procedure:**
1. Abort current waypoint
2. Ascend at 0.5 m/s
3. Deploy emergency beacon at surface
4. Transmit position via satellite (if equipped)

### 7.4 Recovery Procedures

**Normal Recovery:**
1. Surface at designated recovery waypoint
2. Deploy RF beacon
3. Visual acquisition
4. Hook and lift

**Emergency Recovery:**
1. Track emergency beacon
2. Visual/acoustic search
3. ROV assistance if necessary

---

## 8. Post-Mission Analysis

### 8.1 Data Download Checklist

- [ ] Navigation log (INS, DVL, LBL positions)
- [ ] Communications log (packets sent/received)
- [ ] Sensor data (payload)
- [ ] System health logs
- [ ] Battery usage profile

### 8.2 Navigation Performance Review

**Compare Actual vs. Predicted:**

| Metric | Pre-Mission | Actual | Variance |
|--------|-------------|--------|----------|
| Final Position Error | | | |
| Drift Percentage | | | |
| DVL Lock % | | | |
| LBL Fix Count | | | |

### 8.3 Communications Performance Review

| Metric | Pre-Mission | Actual | Variance |
|--------|-------------|--------|----------|
| Packets Sent | | | |
| Packets Received | | | |
| Delivery Ratio | | | |
| Avg Latency | | | |

### 8.4 Lessons Learned

Document any:
- Unexpected performance
- Environmental conditions not anticipated
- Equipment issues
- Procedure improvements needed

### 8.5 Report Generation

Generate formal post-mission report:
```bash
curl -X GET http://localhost:5002/api/v1/simulation-runs/{run_id}/export \
  -o mission_report.json
```

---

## Appendix A: Quick Reference Cards

### Navigation Preset Quick Reference

```
BASIC:    Consumer IMU + DVL     | Drift: 2%   | CEP: 100m | USE: Testing
TACTICAL: Tactical IMU + DVL     | Drift: 0.2% | CEP: 50m  | USE: Most missions
PRECISION: Tactical + DVL + LBL  | Drift: 0.1% | CEP: 5m   | USE: High accuracy
SURVEY:   Navigation + DVL + LBL | Drift: 0.05%| CEP: 2m   | USE: Premium
```

### Communications Preset Quick Reference

```
SHORT_RANGE: 25kHz | 500m  | 1000bps | USE: Harbor ops
STANDARD:    15kHz | 1000m | 500bps  | USE: General
LONG_RANGE:  10kHz | 1500m | 300bps  | USE: Extended range
SATELLITE:   10kHz + Iridium        | USE: Remote operations
```

### Emergency Contact Card

```
Mission Control:    [Phone Number]
Coast Guard:        [Channel/Number]
Recovery Vessel:    [Call Sign]
Emergency Freq:     [Frequency]
```

---

## Appendix B: Checklist Forms

### Pre-Mission Checklist Form

```
Mission ID: ________________  Date: ________________
Operator: ________________    Supervisor: ________________

NAVIGATION
[ ] IMU Grade: ________________ (Drift: ____%)
[ ] DVL Configured: Max Alt ____m, Rate ____Hz
[ ] LBL: [ ] Required [ ] Not Required
[ ] Monte Carlo: ____runs, Success: ____%

COMMUNICATIONS
[ ] Frequency: ____kHz, Range: ____m
[ ] Link Margin: ____dB (> 15dB required)
[ ] MAC Protocol: ________________
[ ] Relay Buoys: ____deployed, all responding: [ ]

ENVIRONMENTAL
[ ] Sea State: ____
[ ] Current: ____kt, Direction: ____
[ ] Weather: ________________

GO/NO-GO DECISION: [ ] GO  [ ] NO-GO  [ ] CONDITIONAL

Signatures:
Operator: ________________  Supervisor: ________________
```

---

## Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | Nov 2025 | AURORA Team | Initial release |

---

*AURORA-NAV Operational Procedures - For Official Use Only*
