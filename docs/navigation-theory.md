# Navigation Theory Guide

## Table of Contents
1. [Introduction](#introduction)
2. [Inertial Navigation Systems (INS)](#inertial-navigation-systems)
3. [Doppler Velocity Log (DVL)](#doppler-velocity-log)
4. [Acoustic Positioning (LBL/USBL)](#acoustic-positioning)
5. [Terrain-Aided Navigation (TAN)](#terrain-aided-navigation)
6. [Extended Kalman Filter Fusion](#extended-kalman-filter-fusion)
7. [Uncertainty Analysis](#uncertainty-analysis)
8. [IMU Error Models](#imu-error-models)
9. [Performance Metrics](#performance-metrics)

## Introduction

Autonomous Underwater Vehicles (AUVs) operate in GPS-denied environments, requiring sophisticated navigation techniques combining multiple sensors. AURORA-NAV implements production-grade algorithms achieving sub-meter positioning accuracy through optimal sensor fusion.

### The Navigation Challenge

Unlike terrestrial or aerial vehicles, underwater platforms cannot access GPS signals due to electromagnetic wave attenuation in water. This necessitates alternative positioning methods:

- **Inertial Navigation**: High-rate dead-reckoning with unbounded drift
- **Acoustic Positioning**: Absolute fixes with limited update rates
- **Terrain Correlation**: Map-based position correction
- **Sensor Fusion**: Optimal combination via Extended Kalman Filter

## Inertial Navigation Systems

### Fundamentals

An INS integrates accelerometer and gyroscope measurements to compute position, velocity, and attitude through dead-reckoning:

```
Mechanization Equations:
ṗ = v                           (Position derivative)
v̇ = C_b^n f_b + g              (Velocity derivative)
Ċ_b^n = C_b^n [ω_b^{nb}×]      (Attitude derivative)
```

Where:
- `p`: Position (m)
- `v`: Velocity (m/s)
- `C_b^n`: Direction cosine matrix (body → navigation frame)
- `f_b`: Specific force from accelerometers (m/s²)
- `g`: Gravity vector (m/s²)
- `ω_b^{nb}`: Angular rate from gyroscopes (rad/s)

### Error Growth

INS errors grow unboundedly without external aiding:

**Position Error**:
```
δp(t) ≈ δp_0 + δv_0·t + ½·δa·t²
```

**Typical Drift Rates** (% of distance traveled):
- Consumer MEMS: 10-50%
- Tactical: 1-2%
- Navigation: 0.01-0.1%
- Strategic: < 0.001%

### Strapdown vs Gimbaled

**Strapdown** (used in modern AUVs):
- IMU rigidly mounted to vehicle body
- Computationally intensive (continuous attitude updates)
- No moving parts, higher reliability
- Lower cost

**Gimbaled** (legacy systems):
- IMU on stabilized platform
- Simpler computations
- Mechanical complexity, lower reliability
- Higher cost

## Doppler Velocity Log

### Operating Principle

DVL measures vehicle velocity relative to seafloor or water column using acoustic Doppler shift:

```
Doppler Shift:
f_d = 2·f_0·(v/c)·cos(θ)
```

Where:
- `f_d`: Doppler frequency shift (Hz)
- `f_0`: Transmit frequency (typically 300-1200 kHz)
- `v`: Velocity magnitude (m/s)
- `c`: Sound speed (~1500 m/s)
- `θ`: Beam angle from vertical

### Janus Configuration

Typical 4-beam DVL with beams at 30° from vertical:

```
Beam Geometry:
Beam 1: [+sin(30°), 0, cos(30°)]
Beam 2: [0, +sin(30°), cos(30°)]
Beam 3: [-sin(30°), 0, cos(30°)]
Beam 4: [0, -sin(30°), cos(30°)]
```

**Velocity Calculation**:
```
v_x = (v_1 - v_3) / (2·sin(30°))
v_y = (v_2 - v_4) / (2·sin(30°))
v_z = (v_1 + v_2 + v_3 + v_4) / (4·cos(30°))
```

### Bottom Lock vs Water Track

**Bottom Lock**:
- Measures velocity relative to seafloor
- Absolute velocity reference
- Range limited by altitude (typically 2-200m)
- Accuracy: 0.1-0.5% of velocity ± 1 mm/s

**Water Track**:
- Measures velocity relative to water column
- Subject to current errors
- Extended range (10-400m)
- Used when altitude exceeds bottom-lock range

### Error Sources

1. **Tilt Errors**: Incorrect attitude causes velocity projection errors
2. **Sound Speed**: Variations affect Doppler calculation (compensate with SVP)
3. **Sea State**: Surface reflections in shallow water
4. **Bottom Slope**: Terrain gradients violate flat-bottom assumption

## Acoustic Positioning

### Long Baseline (LBL)

**System Architecture**:
- 3-4+ transponders deployed on seafloor
- AUV interrogates transponders and measures round-trip time
- Trilateration computes position

**Range Measurement**:
```
Range = (t_roundtrip · c) / 2
```

Where sound speed `c` varies with temperature, salinity, pressure.

**Trilateration** (3 transponders):
```
||p - p_1||² = r_1²
||p - p_2||² = r_2²
||p - p_3||² = r_3²
```

Solve for position `p` using least-squares or Newton-Raphson.

**Geometric Dilution of Precision (GDOP)**:
```
GDOP = √(trace(H^T H)^-1)
```

Where `H` is the observation matrix. Lower GDOP indicates better geometry.

**Best Practices**:
- Deploy transponders at vehicle operating depth or deeper
- Maximize horizontal baseline
- Avoid collinear configurations
- GDOP < 3 for good positioning

### Ultra-Short Baseline (USBL)

**System Architecture**:
- Transceiver array on surface vessel
- Measures range + angle (azimuth, elevation) to AUV
- Single measurement provides 3D position

**Angle Measurement**:
- Phase difference between array elements
- Accuracy: 0.1-1° depending on array size and frequency

**Advantages**:
- Single surface installation
- No seafloor infrastructure
- Real-time tracking

**Limitations**:
- Surface vessel must maintain position
- Accuracy degrades with range
- Requires line-of-sight

## Terrain-Aided Navigation

### Concept

TAN correlates measured seafloor altitude with high-resolution bathymetric maps to correct position drift.

**Algorithm**:
1. **Dead Reckon**: INS propagates position estimate
2. **Measure**: Altimeter measures terrain elevation
3. **Correlate**: Match measured profile to map
4. **Correct**: Update position based on best match

### Terrain Selectivity

Good TAN performance requires distinctive terrain:

**Ruggedness Coefficient**:
```
R = √(∑(h_i - h_mean)² / N)
```

High ruggedness (R > 10m) enables accurate correlation.

**Terrain Types**:
- **Ideal**: Mid-ocean ridges, seamounts, canyons
- **Poor**: Abyssal plains, sand flats
- **Challenging**: Uniform slopes

### Correlation Methods

**Cross-Correlation**:
```
C(δx, δy) = ∑ m(x+δx, y+δy) · h_measured(x, y)
```

Find offset (δx, δy) that maximizes correlation.

**TERCOM** (Terrain Contour Matching):
- Compare altitude time series to map
- Sliding window correlation
- Robust to systematic altitude bias

**Kalman-Based TAN**:
- Treat terrain as pseudo-measurement
- Update EKF with altitude innovation
- Accounts for uncertainty in map and measurement

## Extended Kalman Filter Fusion

### State Vector (15 states)

```
x = [δp, δv, ε, b_a, b_g]^T
```

Where:
- `δp`: Position error (3)
- `δv`: Velocity error (3)
- `ε`: Attitude error (3)
- `b_a`: Accelerometer bias (3)
- `b_g`: Gyro bias (3)

### Process Model

```
ẋ = F·x + G·w
```

**State Transition Matrix F** (simplified):
```
F = [0    I    0     0     0   ]
    [0    0   -C·g   C    0   ]
    [0    0    0     0    -C  ]
    [0    0    0     0     0   ]
    [0    0    0     0     0   ]
```

### Measurement Models

**DVL Update**:
```
z_dvl = v_ins - v_dvl
H_dvl = [0  I  0  0  0]
```

**LBL Update**:
```
z_lbl = ||p_ins - p_transponder|| - r_measured
H_lbl = [(p_ins - p_transponder)/||p_ins - p_transponder||  0  0  0  0]
```

**Depth Update**:
```
z_depth = p_z,ins - depth_sensor
H_depth = [0 0 1 0 ... 0]
```

### EKF Algorithm

**Predict**:
```
x̂_k|k-1 = f(x̂_k-1|k-1, u_k)
P_k|k-1 = F_k P_k-1|k-1 F_k^T + Q_k
```

**Update**:
```
K_k = P_k|k-1 H_k^T (H_k P_k|k-1 H_k^T + R_k)^-1
x̂_k|k = x̂_k|k-1 + K_k (z_k - h(x̂_k|k-1))
P_k|k = (I - K_k H_k) P_k|k-1
```

### Tuning Guidelines

**Process Noise Q**:
- Accelerometer noise: σ_a ≈ 0.001-0.01 m/s²
- Gyro noise: σ_g ≈ 0.0001-0.001 rad/s
- Bias random walk: τ ≈ 100-1000 s

**Measurement Noise R**:
- DVL: 0.1-0.5% of velocity
- LBL: 1-5 m
- Depth: 0.1-1 m

## Uncertainty Analysis

### Monte Carlo Simulation

Run N trials with random noise to compute error statistics:

```
CEP_50 = median(||error||)
CEP_95 = 95th percentile(||error||)
```

**Circular Error Probable (CEP)**:
- 50% of fixes within CEP_50
- 95% of fixes within CEP_95

### Covariance Propagation

**Position Uncertainty Growth**:
```
σ_p(t) = √(σ_p0² + σ_v0²·t² + σ_a²·t⁴/4)
```

**Mission Planning**:
- Predict uncertainty at waypoints
- Schedule LBL fixes to constrain drift
- Optimize transponder placement

## IMU Error Models

### Bias Instability

Random walk of gyro/accel bias over time:

```
b(t) = b(0) + ∫_0^t n(τ) dτ
```

Where `n(τ)` is white noise with PSD σ².

**Allan Deviation**:
Characterizes noise vs averaging time:
```
σ(τ) = √(<(ω̄(t+τ) - ω̄(t))²> / 2)
```

**Interpretation**:
- Slope -1/2: White noise
- Slope 0: Bias instability
- Slope +1/2: Rate random walk

### Temperature Effects

Bias varies with temperature:
```
b(T) = b_0 + k·(T - T_0)
```

**Compensation**:
- Characterize temperature dependence
- Apply correction based on IMU temperature
- Reduces bias drift by 10-100×

## Performance Metrics

### Accuracy

**Position Accuracy**:
- INS-only: 1-2% of distance traveled
- DVL-aided: < 0.2%
- LBL-aided: < 2 m CEP

**Velocity Accuracy**:
- DVL: 0.1-0.5% ± 1 mm/s
- INS (unaided): Degrades with position error

### Update Rates

- **INS**: 100-1000 Hz
- **DVL**: 1-10 Hz
- **LBL**: 0.1-1 Hz (depends on range, number of transponders)
- **Depth**: 1-50 Hz
- **EKF**: Typically 10 Hz

### Latency

- **INS**: < 1 ms
- **DVL**: 10-100 ms
- **LBL**: 1-10 s (limited by sound propagation)

## References

1. Farrell, J. A. (2008). *Aided Navigation: GPS with High Rate Sensors*. McGraw-Hill.
2. Titterton, D., & Weston, J. (2004). *Strapdown Inertial Navigation Technology*. IET.
3. Kinsey, J. C., Eustice, R. M., & Whitcomb, L. L. (2006). "A survey of underwater vehicle navigation." *IEEE Journal of Oceanic Engineering*.
4. Paull, L., et al. (2014). "AUV navigation and localization: A review." *IEEE Journal of Oceanic Engineering*.
