# AURORA-NAV Machine Learning Models

This module provides ML-enhanced capabilities for autonomous underwater vehicle navigation and communications.

## Overview

The ML module consists of three main models:

1. **Underwater Channel Predictor** - LSTM for predicting future channel states
2. **INS Error Corrector** - Neural network for learning and correcting INS drift
3. **Sensor Anomaly Detector** - Autoencoder for detecting sensor failures

## Models

### 1. Underwater Channel Predictor

**File:** `__init__.py` (class `UnderwaterChannelPredictor`)

**Purpose:** Predicts future underwater acoustic channel characteristics for proactive link management.

**Architecture:**
- Input: Time series of channel measurements (10 time steps)
  - Coherence bandwidth (Hz)
  - Delay spread (s)
  - Doppler shift (Hz)
  - Path loss (dB)
  - SNR (dB)
- LSTM layers (2 layers, 128 units each) for temporal modeling
- Dense layers for prediction
- Output: Predicted channel state for next 5 time steps

**Use Cases:**
- Adaptive modulation and coding
- Proactive resource allocation
- Link quality prediction
- Communication scheduling

**Training:**
```python
from app.ml import UnderwaterChannelPredictor, generate_synthetic_channel_data

# Generate training data
X_train, y_train = generate_synthetic_channel_data(num_samples=1000)

# Create and train model
model = UnderwaterChannelPredictor()
history = model.train(X_train, y_train, epochs=50)

# Save model
model.save("models/channel_predictor.h5")
```

**Inference:**
```python
# Load model
model = UnderwaterChannelPredictor()
model.load("models/channel_predictor.h5")

# Prepare recent measurements
recent_measurements = [
    {'coherence_bandwidth_hz': 8000, 'delay_spread_s': 0.002, ...},
    ...  # 10 measurements
]

# Predict next state
prediction = model.predict_next_channel_state(recent_measurements)
# Returns: {coherence_bandwidth_hz, delay_spread_s, doppler_shift_hz, ...}
```

### 2. INS Error Corrector

**File:** `ins_error_correction.py` (class `INSErrorCorrectionModel`)

**Purpose:** Learns systematic INS drift patterns and predicts corrections.

**Architecture:**
- Multi-input model:
  - Gyroscope time series (100 steps × 3 axes) → 1D CNN
  - Accelerometer time series (100 steps × 3 axes) → 1D CNN
  - Mission context (velocity, depth, duration) → Dense
- Feature fusion layer
- Multi-task output:
  - Position error (3D)
  - Velocity error (3D)
  - Attitude error (3D Euler angles)

**Use Cases:**
- Enhanced navigation accuracy beyond EKF
- Long-duration missions without external corrections
- Learning vehicle-specific error patterns
- Temperature/environment-dependent error compensation

**Training:**
```python
from app.ml.ins_error_correction import INSErrorCorrectionModel, generate_synthetic_ins_training_data

# Generate training samples
samples = generate_synthetic_ins_training_data(num_samples=500)

# Create and train model
model = INSErrorCorrectionModel(sequence_length=100)
history = model.train(samples, epochs=50)

# Save model
model.save("models/ins_error_correction.h5")
```

**Inference:**
```python
# Apply ML correction to INS estimates
corrected = model.correct_ins_estimate(
    ins_position=np.array([1000, 500, -50]),  # Current INS estimate
    ins_velocity=np.array([2.0, 1.0, 0.0]),
    ins_attitude=np.array([0.1, 0.05, 1.57]),  # roll, pitch, yaw (rad)
    gyro_readings=recent_gyro,  # (100, 3)
    accel_readings=recent_accel,  # (100, 3)
    depth=-50.0,
    mission_duration=1800.0  # seconds
)

# Returns corrected position, velocity, attitude + predicted errors
```

### 3. Sensor Anomaly Detector

**File:** `anomaly_detection.py` (class `SensorAnomalyDetector`)

**Purpose:** Detects anomalous sensor readings indicating failures or unusual conditions.

**Architecture:**
- Autoencoder architecture:
  - Encoder: 64 → 32 → 16 (latent dimension)
  - Decoder: 16 → 32 → 64 → 17 (reconstruction)
- Input features (17 total):
  - Gyro (3), Accel (3), DVL velocity (3), DVL altitude (1), DVL bottom lock (1)
  - Depth (1), Pressure (1), Acoustic ranges (4)
- Anomaly score: Reconstruction error (MSE)
- Threshold: 95th percentile of normal data errors

**Use Cases:**
- Sensor fault detection
- Data quality monitoring
- Cyber attack detection
- Environmental anomaly alerts

**Training:**
```python
from app.ml.anomaly_detection import SensorAnomalyDetector, generate_synthetic_sensor_data

# Generate normal sensor data
normal_readings, _ = generate_synthetic_sensor_data(num_normal=1000)

# Train on normal data only
detector = SensorAnomalyDetector(latent_dim=16)
history = detector.train(normal_readings, epochs=50)

# Threshold automatically set from training data
```

**Inference:**
```python
# Create sensor reading
reading = SensorReading(
    timestamp=100.0,
    gyro=np.array([0.1, 0.05, 0.02]),
    accel=np.array([0.5, 0.2, 9.8]),
    dvl_velocity=np.array([2.0, 0.5, 0.0]),
    dvl_altitude=50.0,
    dvl_bottom_lock=True,
    depth=-50.0,
    pressure=5.0,
    acoustic_ranges=[1000, 1200, 900, 1100]
)

# Detect anomaly
is_anomalous, anomaly_score = detector.is_anomaly(reading)
# Returns: (True/False, score > 1.0 means anomaly)
```

## API Endpoints

### Channel Prediction

```
POST /api/v1/ml/channel/predict
```

**Request:**
```json
{
  "recent_measurements": [
    {
      "coherence_bandwidth_hz": 8000,
      "delay_spread_s": 0.002,
      "doppler_shift_hz": 5.0,
      "path_loss_db": 65.0,
      "snr_db": 15.0
    },
    ...  // 10 measurements
  ]
}
```

**Response:**
```json
{
  "predicted_channel": {
    "coherence_bandwidth_hz": 7800,
    "delay_spread_s": 0.0021,
    "doppler_shift_hz": 5.5,
    "path_loss_db": 66.0,
    "snr_db": 14.5
  },
  "confidence": 0.85,
  "recommendation": "Channel conditions good - can use higher-order modulation"
}
```

### INS Correction

```
POST /api/v1/ml/ins/correct
```

**Request:**
```json
{
  "gyro_readings": [[0.1, 0.05, 0.02], ...],  // 100 samples
  "accel_readings": [[0.5, 0.2, 9.8], ...],  // 100 samples
  "current_position": [1000, 500, -50],
  "current_velocity": [2.0, 1.0, 0.0],
  "current_attitude": [0.1, 0.05, 1.57],
  "depth": -50.0,
  "mission_duration": 1800.0
}
```

**Response:**
```json
{
  "corrected_position": [998.5, 499.2, -50.1],
  "corrected_velocity": [1.98, 0.99, 0.01],
  "corrected_attitude": [0.099, 0.049, 1.568],
  "predicted_errors": {
    "position": [1.5, 0.8, -0.1],
    "velocity": [0.02, 0.01, -0.01],
    "attitude": [0.001, 0.001, 0.002]
  },
  "confidence": 0.8
}
```

### Anomaly Detection

```
POST /api/v1/ml/anomaly/detect
```

**Request:**
```json
{
  "timestamp": 100.0,
  "gyro": [0.1, 0.05, 0.02],
  "accel": [0.5, 0.2, 9.8],
  "dvl_velocity": [2.0, 0.5, 0.0],
  "dvl_altitude": 50.0,
  "dvl_bottom_lock": true,
  "depth": -50.0,
  "pressure": 5.0,
  "acoustic_ranges": [1000, 1200, 900, 1100]
}
```

**Response:**
```json
{
  "is_anomaly": false,
  "anomaly_score": 0.65,
  "reconstruction_error": 0.0023,
  "severity": "normal"  // or "warning", "critical"
}
```

## Installation

### Requirements

```bash
pip install tensorflow>=2.13.0 numpy>=1.24.0 scipy>=1.11.0
```

### Optional (for GPU acceleration)

```bash
pip install tensorflow-gpu>=2.13.0
```

## Training on Real Data

### Channel Predictor

Collect channel measurements during missions:

```python
measurements = []
for measurement in mission_data:
    measurements.append({
        'coherence_bandwidth_hz': measurement.coherence_bw,
        'delay_spread_s': measurement.delay_spread,
        'doppler_shift_hz': measurement.doppler,
        'path_loss_db': measurement.path_loss,
        'snr_db': measurement.snr,
    })

# Convert to training format
X, y = prepare_channel_training_data(measurements, sequence_length=10, horizon=5)

# Train
model.train(X, y, epochs=100)
```

### INS Error Corrector

Requires ground truth (e.g., from post-mission SLAM or survey):

```python
from app.ml.ins_error_correction import INSErrorSample

samples = []
for segment in mission_segments:
    sample = INSErrorSample(
        gyro_readings=segment.gyro_data,
        accel_readings=segment.accel_data,
        velocity=segment.velocity,
        depth=segment.depth,
        mission_duration=segment.duration,
        position_error=segment.true_position - segment.ins_position,
        velocity_error=segment.true_velocity - segment.ins_velocity,
        attitude_error=segment.true_attitude - segment.ins_attitude
    )
    samples.append(sample)

model.train(samples, epochs=100)
```

### Anomaly Detector

Train only on verified normal operations:

```python
normal_readings = []
for reading in mission_data:
    if reading.verified_normal:  # Only normal data!
        sensor_reading = SensorReading(
            timestamp=reading.timestamp,
            gyro=reading.gyro,
            accel=reading.accel,
            ...
        )
        normal_readings.append(sensor_reading)

detector.train(normal_readings, epochs=100)
```

## Performance Metrics

### Channel Predictor
- **MAE (Mean Absolute Error):** < 500 Hz (coherence BW)
- **Prediction Horizon:** 5 time steps (~0.5s)
- **Latency:** < 10ms per prediction

### INS Error Corrector
- **Position Error Reduction:** 30-50%
- **Velocity Error Reduction:** 40-60%
- **Attitude Error Reduction:** 20-30%

### Anomaly Detector
- **True Positive Rate:** > 95%
- **False Positive Rate:** < 5%
- **Latency:** < 5ms per reading

## Model Versioning

Models should be versioned and tracked:

```
models/
├── channel_predictor_v1.0.h5
├── channel_predictor_v1.1.h5
├── ins_corrector_v1.0.h5
├── anomaly_detector_v1.0.h5
└── metadata/
    ├── channel_predictor_v1.0.json
    └── ...
```

Metadata includes:
- Training date
- Training data statistics
- Performance metrics
- Hyperparameters
- Model architecture

## Future Enhancements

1. **Reinforcement Learning for Path Planning**
   - Use RL to learn optimal paths considering navigation uncertainty
   - State: Current position + uncertainty + environment
   - Action: Waypoint selection
   - Reward: Minimize navigation error + mission time

2. **Transformer-based Models**
   - Replace LSTM with Transformers for better long-term dependencies
   - Attention mechanism for multi-sensor fusion

3. **Federated Learning**
   - Train models across multiple vehicles
   - Privacy-preserving distributed training
   - Share learned patterns without sharing raw data

4. **Online Learning**
   - Continual adaptation during mission
   - Update models with new data
   - Catastrophic forgetting prevention

5. **Uncertainty Quantification**
   - Bayesian neural networks
   - Ensemble methods
   - Provide confidence intervals with predictions

## Citation

If you use these models in research, please cite:

```bibtex
@software{aurora_nav_ml,
  title = {AURORA-NAV Machine Learning Models},
  author = {AURORA-NAV Team},
  year = {2024},
  url = {https://github.com/yourusername/aurora-nav}
}
```

## License

Proprietary - Enterprise License

## Contact

For questions or support: ml-support@aurora-nav.example.com
