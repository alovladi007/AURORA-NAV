# AURORA-NAV User Guide

## Table of Contents
1. [Getting Started](#getting-started)
2. [User Accounts and Organizations](#user-accounts-and-organizations)
3. [Projects and Missions](#projects-and-missions)
4. [Navigation Demos](#navigation-demos)
5. [Communications Demos](#communications-demos)
6. [Machine Learning Demos](#machine-learning-demos)
7. [Running Simulations](#running-simulations)
8. [Interpreting Results](#interpreting-results)
9. [Exporting Data](#exporting-data)
10. [Best Practices](#best-practices)
11. [Troubleshooting](#troubleshooting)

## Getting Started

### Accessing AURORA-NAV

1. **Navigate to the Application**
   - Open your web browser
   - Go to `http://localhost:3000` (development) or your deployed URL
   - You'll be presented with the login page

2. **Creating an Account**
   - Click "Sign Up" on the login page
   - Enter your email address
   - Create a strong password (minimum 8 characters)
   - Enter your full name
   - Click "Create Account"
   - You'll be automatically logged in

3. **Logging In**
   - Enter your email and password
   - Click "Sign In"
   - You'll be redirected to the organizations dashboard

### First Time Setup

After logging in for the first time:

1. **Create an Organization**
   - Click "Create Organization" button
   - Enter organization name (e.g., "Ocean Research Lab")
   - Add optional description
   - Click "Create"

2. **Invite Team Members** (ADMIN role required)
   - Navigate to Organization Settings
   - Click "Members" tab
   - Click "Invite Member"
   - Enter email address and select role:
     - **ADMIN**: Full access, can manage users
     - **ENGINEER**: Can create projects and run simulations
     - **VIEWER**: Read-only access

## User Accounts and Organizations

### User Roles

**ADMIN**
- Manage organization settings
- Invite and remove members
- Assign roles to members
- Create, edit, and delete projects
- Run simulations
- Export data

**ENGINEER**
- Create and edit assigned projects
- Configure missions
- Run simulations
- Export results
- View all organization projects

**VIEWER**
- View assigned projects
- View simulation results
- Cannot modify or run new simulations

### Managing Your Profile

1. Click your name in the top-right corner
2. Select "Profile Settings"
3. Update your information:
   - Full name
   - Email address
   - Password (click "Change Password")
4. Click "Save Changes"

## Projects and Missions

### Creating a Project

Projects are containers for related missions and simulations.

1. Navigate to your organization
2. Click "Create Project"
3. Enter project details:
   - **Name**: Descriptive project name
   - **Description**: Purpose and objectives
   - **Start/End Dates**: Optional timeline
4. Click "Create Project"

### Configuring a Mission

Missions define specific AUV deployments with waypoints and sensor configurations.

1. Open a project
2. Click "New Mission"
3. Configure mission parameters:

**Vehicle Configuration**:
- Mass (kg): 50-500 kg typical
- Length (m): 1-5 m typical
- Maximum speed (m/s): 0.5-5.0 m/s

**Sensor Suite**:
- **IMU Grade**: Consumer, Tactical, Navigation, or Strategic
- **DVL**: Enable for velocity measurements
- **LBL**: Enable for acoustic positioning
- **Number of Transponders**: 3-6 recommended
- **Depth Sensor**: Enabled by default

**Waypoints**:
- Click "Add Waypoint" to define path
- Enter latitude, longitude, and depth for each point
- Waypoints define the mission trajectory

4. Click "Save Mission"

## Navigation Demos

Access via `/demos/nav` or click "Demos" → "Navigation"

### INS Drift Simulator

**Purpose**: Understand unbounded position drift from IMU errors

**How to Use**:
1. Set mission duration (60-7200 seconds)
2. Adjust gyro noise (0.0001-0.05 rad/s)
3. Adjust accel noise (0.00001-0.01 m/s²)
4. Click "Run Simulation"

**Interpreting Results**:
- **Position Error**: Grows quadratically with time
- **Drift Percentage**: Typical 1-2% for tactical grade IMUs
- **Final Error**: Total position error at mission end

**Key Insights**:
- Higher noise = faster drift
- Position error scales with t²
- Demonstrates need for external aiding

### DVL Velocity Measurements

**Purpose**: Show how Doppler Velocity Log constrains drift

**How to Use**:
1. Configure DVL parameters
2. Set bottom-lock altitude range
3. Run comparison with/without DVL

**Results**:
- DVL-aided: < 0.2% drift
- INS-only: 1-2% drift
- Improvement factor: 5-10×

### LBL Acoustic Positioning

**Purpose**: Demonstrate absolute positioning with transponders

**How to Use**:
1. Place 3-4 transponders on virtual seafloor
2. Define vehicle trajectory
3. Set range measurement noise (0.5-5 m typical)
4. Click "Run Simulation"

**Metrics**:
- **CEP (Circular Error Probable)**: 50% of fixes within this radius
- **GDOP**: Geometric Dilution of Precision (lower is better)
- **RMS Error**: Root mean square position error

**Best Practices**:
- Use 4+ transponders for redundancy
- Maximize horizontal baseline
- Keep GDOP < 3 for good geometry

### Extended Kalman Filter

**Purpose**: Multi-sensor fusion for optimal navigation

**How to Use**:
1. Enable multiple sensors (INS, DVL, LBL, depth)
2. Configure sensor update rates
3. Run fusion simulation

**Results**:
- Fused estimate (green) vs individual sensors
- Covariance bounds showing uncertainty
- < 0.5% drift with all sensors

### Terrain-Aided Navigation (TAN)

**Purpose**: Position correction using bathymetric maps

**How to Use**:
1. Load terrain map or use synthetic terrain
2. Set altimeter measurement noise
3. Configure correlation parameters
4. Run TAN simulation

**Performance**:
- Works best in rugged terrain
- 10× error reduction vs INS-only
- Requires high-resolution maps

### USBL Positioning

**Purpose**: Track AUV from surface vessel

**How to Use**:
1. Define USBL transceiver position (surface)
2. Set range and angle noise
3. Generate AUV trajectory
4. Visualize 3D tracking

**Accuracy**:
- Range: 0.1-1% of slant range
- Angle: 0.1-1° depending on array

### Monte Carlo Uncertainty Analysis

**Purpose**: Statistical performance analysis for mission planning

**How to Use**:
1. Set number of simulation runs (10-500)
2. Configure noise parameters
3. Run Monte Carlo analysis

**Outputs**:
- Trajectory dispersion plot
- Error distribution histograms
- CEP 50% and CEP 95% bounds
- Mean and standard deviation

**Applications**:
- Pre-mission planning
- Sensor requirement analysis
- Risk assessment

### IMU Characterization

**Purpose**: Understand sensor quality tradeoffs

**How to Use**:
1. Select IMU grade (Consumer to Strategic)
2. Set operating temperature
3. Run characterization

**Comparisons**:
| Grade | Bias (deg/hr) | Cost |
|-------|--------------|------|
| Consumer | 10 | $10-100 |
| Tactical | 1 | $1k-10k |
| Navigation | 0.01 | $10k-100k |
| Strategic | 0.001 | $100k+ |

## Communications Demos

Access via `/demos/comms` or click "Demos" → "Communications"

### Modulation Schemes

**Purpose**: Compare modulation with BER vs SNR analysis

**Schemes Available**:
- BPSK: 1 bit/symbol, most robust
- QPSK: 2 bits/symbol
- 8-PSK: 3 bits/symbol
- QAM-16: 4 bits/symbol
- QAM-64: 6 bits/symbol, highest rate

**How to Use**:
1. Select modulation scheme
2. Set SNR range (-5 to 30 dB)
3. Generate BER curve

**Interpreting Results**:
- Waterfall region shows where BER drops rapidly
- Higher order modulation requires more SNR
- Trade spectral efficiency vs robustness

### OFDM Transmission

**Purpose**: Frequency-diverse transmission for multipath channels

**Parameters**:
- Number of subcarriers: 64-1024
- Cyclic prefix length: Must exceed delay spread
- Subcarrier spacing: 1/symbol_duration

**Benefits**:
- Combats frequency-selective fading
- Efficient FFT implementation
- Per-subcarrier equalization

### MAC Protocols

**Purpose**: Compare medium access control strategies

**Protocols**:
- **ALOHA**: Simple, 18% max throughput
- **Slotted ALOHA**: 36% max throughput
- **CSMA/CA**: Carrier sensing, avoids collisions
- **TDMA**: Time slots, collision-free

**Metrics**:
- Throughput vs offered load
- Average delay
- Collision rate

### Link Budget Calculator

**Purpose**: Design reliable acoustic links

**Inputs**:
- Range (m)
- Frequency (kHz)
- TX power (dB re 1μPa @ 1m)
- Required SNR (dB)

**Outputs**:
- Path loss
- Received signal level
- Link margin
- Maximum achievable range

**Example**:
- Range: 1 km
- Frequency: 25 kHz
- TX Power: 180 dB
- Result: 40 dB link margin, 5+ km max range

### Channel Model & Multipath

**Purpose**: Understand underwater acoustic channel

**Visualizations**:
- Impulse response (multipath arrivals)
- Frequency response (selective fading)
- Delay spread and coherence bandwidth

### Forward Error Correction (FEC)

**Purpose**: Improve reliability with coding

**Codes Available**:
- Repetition (Rate 1/3): Simple, inefficient
- Hamming (7,4): Rate 4/7, corrects 1 error
- Reed-Solomon: Excellent for bursts
- Convolutional: Good general purpose

**Performance**:
- Coding gain: 3-6 dB typical
- Rate vs robustness tradeoff

### Spectrum Sensing

**Purpose**: Cognitive radio and dynamic spectrum access

**How to Use**:
1. Set center frequency and bandwidth
2. Define number of interfering users
3. Run spectrum analysis

**Outputs**:
- Power spectral density
- Detected users
- Available channels for opportunistic use

### RF Relay Buoy Gateway

**Purpose**: Bridge underwater acoustic to surface RF

**Architecture**:
- AUVs ← acoustic → Buoys ← RF → Base station

**Benefits**:
- Real-time communication with submerged vehicles
- High-bandwidth uplink (Mbps RF vs kbps acoustic)
- Extended operational range

### LPI Waveforms

**Purpose**: Covert communications

**Waveforms**:
- **DSSS**: Direct sequence spread spectrum
- **FHSS**: Frequency hopping
- **Chirp**: Linear frequency modulation

**Metrics**:
- Processing gain (dB)
- Detection probability
- Jam resistance

### Doppler Effect

**Purpose**: Analyze frequency shifts from motion

**How to Use**:
1. Set carrier frequency
2. Define relative velocity (+ approaching, - receding)
3. Visualize time and frequency domains

**Formula**: f_d = (v/c) × f_c

### Network Routing

**Purpose**: Multi-hop packet routing

**Protocols**:
- **Flooding**: Simple, high overhead
- **Dijkstra**: Optimal path, requires topology
- **VBF**: Geographic, vector-based
- **DBR**: Depth-based, for vertical networks

**Comparison**:
- Energy efficiency
- Latency
- Scalability

## Machine Learning Demos

Access via `/demos/ml` or click "Demos" → "Machine Learning"

### Channel Prediction (LSTM)

**Purpose**: Forecast future channel states

**How to Use**:
1. Provide recent channel measurements (10 samples)
2. Click "Predict Channel State"
3. View predicted parameters and confidence

**Output**:
- Predicted coherence bandwidth
- Predicted SNR
- Modulation recommendation

**Application**: Proactive link management

### INS Error Correction (CNN)

**Purpose**: Learn systematic drift patterns

**How to Use**:
1. Upload IMU time series (100 samples)
2. Provide mission context (depth, duration)
3. Get ML-corrected position estimate

**Performance**: 30-50% error reduction vs traditional EKF

### Sensor Anomaly Detection (Autoencoder)

**Purpose**: Real-time fault detection

**How to Use**:
1. Select anomaly type to inject:
   - Normal operation
   - Gyro failure
   - DVL bottom-lock loss
   - Pressure sensor spike
   - Acoustic range outlier
2. Click "Run Anomaly Detection"
3. View anomaly score and severity

**Metrics**:
- Anomaly score (>1.0 indicates anomaly)
- True positive rate: 95%+
- False positive rate: <5%

## Running Simulations

### From Demos

1. Navigate to any demo page
2. Configure parameters using sliders/inputs
3. Click "Run Simulation" or "Predict"
4. View real-time results in interactive charts

### From Projects

1. Open a project
2. Select a configured mission
3. Click "Run Simulation"
4. Choose simulation type:
   - INS-only
   - DVL-aided
   - LBL-aided
   - Full EKF fusion
5. Click "Execute"
6. Monitor progress bar
7. View results when complete

## Interpreting Results

### Navigation Simulation Results

**Position Error Plots**:
- X-axis: Time (seconds)
- Y-axis: Error magnitude (meters)
- Multiple traces for X, Y, Z components

**Interpretation**:
- Linear growth: Constant bias error
- Quadratic growth: Accelerometer bias (INS)
- Bounded error: External aiding active

**2D Trajectory Plots**:
- Shows horizontal (X-Y) drift
- Color indicates time progression
- Compare true vs estimated path

### Communications Simulation Results

**BER Curves**:
- X-axis: SNR (dB)
- Y-axis: Bit Error Rate (log scale)
- Lower is better

**Typical Performance**:
- BER = 10⁻³: Acceptable for voice
- BER = 10⁻⁵: Good for data
- BER = 10⁻⁹: Excellent (with FEC)

**Throughput Curves**:
- X-axis: Offered load or SNR
- Y-axis: Throughput (bps or %)

### ML Model Results

**Confidence Scores**:
- > 0.8: High confidence, trust prediction
- 0.5-0.8: Medium confidence, use with caution
- < 0.5: Low confidence, collect more data

## Exporting Data

### Export Simulation Results

1. Complete a simulation
2. Click "Export Results" button
3. Choose format:
   - **JSON**: Full data with metadata
   - **CSV**: Tabular time series
   - **MATLAB**: .mat file for analysis
   - **HDF5**: Large datasets
4. Download file

### Export Visualizations

1. Hover over any Plotly chart
2. Click camera icon in top-right
3. Choose format:
   - PNG: Static image
   - SVG: Vector graphics for papers
4. Save to computer

### Batch Export

For multiple missions:
1. Select project
2. Click "Batch Export"
3. Select missions to export
4. Choose format and compression
5. Download ZIP archive

## Best Practices

### Navigation

1. **Always use multiple sensors**: INS + DVL minimum for < 1% drift
2. **Plan LBL fixes**: Schedule based on EKF uncertainty
3. **Optimize transponder placement**: GDOP < 3, maximize baseline
4. **Consider terrain**: Use TAN in rugged areas
5. **Predict uncertainty**: Run Monte Carlo before mission

### Communications

1. **Link budget first**: Always calculate before mission
2. **Choose frequency wisely**:
   - Long range (>5 km): 10-20 kHz
   - Medium range (1-5 km): 20-40 kHz
   - Short range (<1 km): 40-100 kHz
3. **Use FEC**: Always for long delays (no ARQ)
4. **Account for Doppler**: Vc = 2 m/s = 33 Hz shift @ 25 kHz
5. **Test MAC protocol**: High collision rate? Switch from ALOHA to TDMA

### Machine Learning

1. **Train on mission-specific data**: Generic models good for demos only
2. **Monitor confidence scores**: Don't trust low-confidence predictions
3. **Retrain regularly**: Channel conditions change
4. **Use ensemble methods**: Combine ML with traditional algorithms
5. **Validate predictions**: Check ML output against physics

## Troubleshooting

### Cannot Log In

**Problem**: "Invalid credentials" error

**Solution**:
1. Verify email and password are correct
2. Click "Forgot Password" to reset
3. Check CAPS LOCK is off
4. Clear browser cache and cookies

### Simulation Won't Run

**Problem**: "Simulation failed" or timeout

**Solutions**:
1. **Check parameter ranges**: Extreme values may cause numerical issues
2. **Reduce duration**: Start with shorter simulations (< 1 hour)
3. **Verify backend is running**: http://localhost:8000/docs should load
4. **Check browser console**: Look for error messages
5. **Try different browser**: Chrome or Firefox recommended

### ML Model Not Available

**Problem**: "ML model unavailable" error

**Solutions**:
1. Check TensorFlow is installed in backend: `pip list | grep tensorflow`
2. Verify models are loaded: GET /api/v1/ml/models/status
3. Train models if needed: POST /api/v1/ml/{model}/train
4. Check backend logs for import errors

### Plots Not Rendering

**Problem**: Blank charts or "Loading..." stuck

**Solutions**:
1. **Disable ad blocker**: Some block Plotly CDN
2. **Check network**: Open dev tools → Network tab
3. **Increase timeout**: Large datasets may take time
4. **Reduce data points**: Downsample if > 10,000 points

### Poor Performance

**Problem**: Slow simulations or UI

**Solutions**:
1. **Use smaller datasets**: Reduce simulation duration
2. **Close unused tabs**: Free up memory
3. **Clear browser cache**: Tools → Clear Data
4. **Upgrade hardware**: Minimum 8 GB RAM recommended
5. **Use production build**: `npm run build && npm start`

### Permission Denied

**Problem**: "Insufficient permissions" error

**Solutions**:
1. **Check your role**: Contact organization ADMIN
2. **Verify organization membership**: You must be added to org
3. **Request project access**: ADMINs can assign projects
4. **Re-login**: Token may have expired

### Can't Create Organization

**Problem**: First-time user can't create org

**Solution**:
- After registration, click "Create Organization" on dashboard
- If button missing, refresh page
- Contact administrator if still unavailable

## Getting Help

### Documentation

- **Theory Guides**: `/docs/navigation-theory.md`, `/docs/communications-theory.md`
- **API Reference**: `/docs/api-reference.md`
- **Architecture**: `/docs/architecture.md`

### Support Channels

- **Email**: support@aurora-nav.example.com
- **GitHub Issues**: Report bugs and feature requests
- **Community Forum**: Ask questions and share tips

### Reporting Bugs

Include in bug report:
1. Steps to reproduce
2. Expected vs actual behavior
3. Browser and version
4. Screenshots or screen recordings
5. Browser console errors (F12 → Console)

## Appendix

### Keyboard Shortcuts

- `Ctrl/Cmd + K`: Open command palette
- `Esc`: Close modal dialogs
- `Tab`: Navigate between form fields
- `Enter`: Submit forms

### Glossary

- **AUV**: Autonomous Underwater Vehicle
- **BER**: Bit Error Rate
- **CEP**: Circular Error Probable
- **DVL**: Doppler Velocity Log
- **EKF**: Extended Kalman Filter
- **FEC**: Forward Error Correction
- **GDOP**: Geometric Dilution of Precision
- **IMU**: Inertial Measurement Unit
- **INS**: Inertial Navigation System
- **LBL**: Long Baseline acoustic positioning
- **LPI**: Low Probability of Intercept
- **MAC**: Medium Access Control
- **OFDM**: Orthogonal Frequency Division Multiplexing
- **SNR**: Signal-to-Noise Ratio
- **TAN**: Terrain-Aided Navigation
- **USBL**: Ultra-Short Baseline acoustic positioning

### Units Reference

**Navigation**:
- Distance: meters (m)
- Velocity: meters/second (m/s)
- Angle: degrees (°) or radians (rad)
- Gyro bias: deg/hr or rad/s
- Acceleration: m/s²

**Communications**:
- Frequency: Hertz (Hz), kiloHertz (kHz)
- Power: dB re 1μPa @ 1m (acoustic), dBm (RF)
- Data rate: bits/second (bps), kilobits/second (kbps)
- Range: meters (m), kilometers (km)

**Machine Learning**:
- Confidence: 0.0 to 1.0 (0-100%)
- Anomaly score: 0.0 to infinity (> 1.0 indicates anomaly)
- Processing gain: decibels (dB)
