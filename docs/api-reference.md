# AURORA-NAV API Reference

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

All API endpoints (except `/auth/login` and `/auth/register`) require JWT authentication.

### Headers

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

### Token Acquisition

```http
POST /auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "password123"
}
```

**Response**:
```json
{
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "token_type": "bearer"
}
```

## Endpoints

### Authentication

#### POST `/auth/register`
Register a new user account.

**Request**:
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!",
  "full_name": "John Doe"
}
```

**Response** (201 Created):
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "full_name": "John Doe",
  "is_active": true,
  "created_at": "2025-01-15T10:30:00Z"
}
```

#### POST `/auth/login`
Authenticate and obtain access tokens.

#### POST `/auth/refresh`
Refresh access token using refresh token.

**Request**:
```json
{
  "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGc..."
}
```

### Organizations

#### GET `/organizations`
List all organizations the authenticated user belongs to.

**Response**:
```json
{
  "items": [
    {
      "id": "uuid",
      "name": "Ocean Research Lab",
      "description": "Marine robotics research",
      "created_at": "2025-01-01T00:00:00Z",
      "membership": {
        "role": "ADMIN",
        "joined_at": "2025-01-01T00:00:00Z"
      }
    }
  ],
  "total": 1
}
```

#### POST `/organizations`
Create a new organization.

**Request**:
```json
{
  "name": "Ocean Research Lab",
  "description": "Marine robotics research"
}
```

**Response** (201 Created):
```json
{
  "id": "uuid",
  "name": "Ocean Research Lab",
  "description": "Marine robotics research",
  "created_at": "2025-01-15T10:30:00Z"
}
```

#### GET `/organizations/{org_id}`
Get organization details.

#### PUT `/organizations/{org_id}`
Update organization (ADMIN only).

#### DELETE `/organizations/{org_id}`
Delete organization (ADMIN only).

### Projects

#### GET `/organizations/{org_id}/projects`
List projects in an organization.

**Query Parameters**:
- `skip`: int (default: 0)
- `limit`: int (default: 100)

**Response**:
```json
{
  "items": [
    {
      "id": "uuid",
      "name": "Bathymetric Survey Mission",
      "description": "Map seafloor topography",
      "organization_id": "uuid",
      "created_at": "2025-01-10T00:00:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ],
  "total": 1
}
```

#### POST `/organizations/{org_id}/projects`
Create a new project.

**Request**:
```json
{
  "name": "Bathymetric Survey Mission",
  "description": "Map seafloor topography"
}
```

### Missions

#### GET `/projects/{project_id}/missions`
List missions in a project.

#### POST `/projects/{project_id}/missions`
Create a new mission.

**Request**:
```json
{
  "name": "Survey Run 1",
  "description": "Initial survey pass",
  "vehicle_config": {
    "mass_kg": 80,
    "length_m": 2.5,
    "max_speed_ms": 2.5
  },
  "sensor_config": {
    "imu_grade": "tactical",
    "dvl_enabled": true,
    "lbl_enabled": true,
    "num_transponders": 4
  },
  "waypoints": [
    {"latitude": 36.8, "longitude": -121.8, "depth_m": 50},
    {"latitude": 36.81, "longitude": -121.81, "depth_m": 50}
  ]
}
```

#### GET `/missions/{mission_id}`
Get mission details including configuration and results.

### Simulations

#### POST `/simulations/ins-drift`
Run INS drift simulation.

**Request**:
```json
{
  "duration_s": 3600,
  "gyro_noise_rad_s": 0.01,
  "accel_noise_m_s2": 0.001,
  "dt": 1.0
}
```

**Response**:
```json
{
  "duration_s": 3600,
  "num_steps": 3600,
  "time_s": [0, 1, 2, ...],
  "position_error_m": [[0,0,0], [0.01,0.01,0], ...],
  "velocity_error_ms": [[0,0,0], ...],
  "attitude_error_deg": [[0,0,0], ...],
  "final_position_error_m": 125.4,
  "final_velocity_error_ms": 0.52,
  "final_attitude_error_deg": 0.15
}
```

#### POST `/simulations/dvl-aided`
Run DVL-aided navigation simulation.

#### POST `/simulations/lbl-positioning`
Run LBL positioning simulation.

**Request**:
```json
{
  "transponder_positions": [
    [0, 0, -100],
    [1000, 0, -100],
    [1000, 1000, -100],
    [0, 1000, -100]
  ],
  "vehicle_trajectory": {
    "start": [500, 500, -50],
    "end": [500, 500, -50],
    "num_points": 100
  },
  "range_noise_m": 2.0
}
```

**Response**:
```json
{
  "true_positions": [[500,500,-50], ...],
  "estimated_positions": [[501.2,499.8,-50.3], ...],
  "position_errors": [[1.2,-0.2,-0.3], ...],
  "gdop_values": [2.1, 2.0, 2.1, ...],
  "cep_m": 1.85,
  "rms_error_m": 1.52
}
```

#### POST `/simulations/ekf-fusion`
Run EKF sensor fusion simulation.

### Communications Simulations

#### POST `/communications/modulation`
Simulate modulation schemes with BER analysis.

**Request**:
```json
{
  "modulation": "QPSK",
  "snr_range": [-5, 30],
  "num_bits": 10000
}
```

**Response**:
```json
{
  "modulation": "QPSK",
  "snr_db": [-5, 0, 5, 10, 15, 20, 25, 30],
  "ber": [0.42, 0.28, 0.15, 0.05, 0.001, 0.00001, ...],
  "spectral_efficiency_bps_hz": 2.0
}
```

#### POST `/communications/ofdm`
Run OFDM transmission simulation.

#### POST `/communications/mac`
Simulate MAC protocol performance.

**Request**:
```json
{
  "protocol": "CSMA_CA",
  "num_nodes": 5,
  "offered_load": 0.7,
  "simulation_time_s": 100
}
```

**Response**:
```json
{
  "protocol": "CSMA_CA",
  "throughput": 0.52,
  "avg_delay_ms": 245,
  "collision_rate": 0.08,
  "channel_utilization": 0.58
}
```

#### POST `/communications/link-budget`
Calculate underwater acoustic link budget.

**Request**:
```json
{
  "range_m": 1000,
  "frequency_khz": 25,
  "tx_power_db": 180,
  "tx_gain_db": 10,
  "rx_gain_db": 10,
  "required_snr_db": 15
}
```

**Response**:
```json
{
  "path_loss_db": 75.2,
  "absorption_loss_db": 12.5,
  "spreading_loss_db": 62.7,
  "noise_level_db": 50,
  "received_signal_db": 104.8,
  "snr_db": 54.8,
  "link_margin_db": 39.8,
  "max_range_m": 5245
}
```

### Vehicle experiments

The public prediction routes can run without TensorFlow. Check `model_status` on
**each response**. The default `analytic_fallback` runs the calculations below.
`ml` requires a trained model loaded separately into that API process.
Legacy `confidence` fields are heuristic scores with no probability calibration.
Use the results as teaching examples only. The GeoAntilles buoy and language
model studies have separate evaluation protocols.

#### POST `/ml/channel/predict`

Submit one to 10,000 observations in chronological order. The baseline averages
up to three recent values with normalized weights drawn from the end of
[0.2, 0.3, 0.5]. Its horizon is 0.5 seconds. The browser samples at 0.1 s
intervals. Its synthetic two-path example assumes two equal-power arrivals
and estimates coherence bandwidth as 1/(5 × RMS delay spread).

```json
{
  "recent_measurements": [
    {"coherence_bandwidth_hz": 8500, "delay_spread_s": 0.002,
     "doppler_shift_hz": 5.2, "path_loss_db": 62.5, "snr_db": 18.5}
  ]
}
```

#### POST `/ml/ins/correct`

Send equal-length gyro and accelerometer histories of 1–10,000 finite xyz
triples. Use rad/s, m/s², meters, m/s, Euler radians and elapsed seconds.
The baseline assumes a steady, level vehicle with acceleration [0, 0, −9.81].
It scales residual mean offsets over up to 3600 s. The adjustments are
heuristic and can increase the actual trajectory error.

```json
{
  "gyro_readings": [[0.001, 0, 0]],
  "accel_readings": [[0.05, 0, -9.81]],
  "current_position": [1000, 500, -50],
  "current_velocity": [2, 1, 0],
  "current_attitude": [0, 0, 1.57],
  "depth": -50,
  "mission_duration": 600
}
```

#### POST `/ml/anomaly/detect`

Supply gauge pressure above surface pressure. Set `pressure_unit` explicitly
to `bar` or `Pa`. For legacy clients that omit the unit, negative depths
imply bar and nonnegative depths imply Pa. The baseline compares depth
magnitude to roughly 10 meters per bar, including zero gauge readings.

```json
{
  "timestamp": 1705315200, "gyro": [0.1, 0.05, 0.02],
  "accel": [0.5, 0.2, 9.8], "dvl_velocity": [2, 1, 0],
  "dvl_altitude": 45.2, "dvl_bottom_lock": true,
  "depth": -50, "pressure": 5, "pressure_unit": "bar",
  "acoustic_ranges": [1000, 1200, 900, 1100]
}
```

For the baseline, `indicators` reports ratios to illustrative limits.
The highest ratio becomes the score. A score greater than 1 triggers an
alert, with critical severity at 2 or higher. `reconstruction_error` is
null for this method. A single packet cannot establish a stuck sensor,
and this baseline does not test acoustic ranges.

#### Training and status

Authenticated users can POST to `/ml/channel/train`, `/ml/ins/train` or
`/ml/anomaly/train` on a TensorFlow-enabled installation. Jobs generate
synthetic samples. See [worker artifacts](worker-artifacts.md) for access,
downloads and worker prerequisites.

```json
{"num_samples": 1000, "epochs": 50, "batch_size": 32, "async_training": true}
```

A queued job returns `training_queued` and a `task_id`. Use
`GET /ml/training/{task_id}/status` and then `GET /ml/training/{task_id}/download`.
The private bundle does not alter the shared inference process.
`GET /ml/models/status` reports optional library availability, model loading
and training state separately. Public `GET /ml/demo` describes the routes.

## Error Responses

All endpoints return consistent error responses:

**401 Unauthorized**:
```json
{
  "detail": "Invalid authentication credentials"
}
```

**403 Forbidden**:
```json
{
  "detail": "Insufficient permissions"
}
```

**404 Not Found**:
```json
{
  "detail": "Resource not found"
}
```

**422 Validation Error**:
```json
{
  "detail": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    }
  ]
}
```

**500 Internal Server Error**:
```json
{
  "detail": "Internal server error"
}
```

## Rate Limiting

- 100 requests per minute per user
- 1000 requests per hour per organization
- ML inference: 10 requests per minute

## Pagination

List endpoints support pagination:

**Query Parameters**:
- `skip`: Offset (default: 0)
- `limit`: Max items (default: 100, max: 1000)

**Response Format**:
```json
{
  "items": [...],
  "total": 150,
  "skip": 0,
  "limit": 100
}
```

## WebSocket Endpoints

Real-time simulation updates:

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/simulations/{simulation_id}');

ws.onmessage = (event) => {
  const update = JSON.parse(event.data);
  console.log(update.progress, update.current_state);
};
```

## SDK Examples

### Python

```python
import requests

API_URL = "http://localhost:8000/api/v1"

# Login
response = requests.post(f"{API_URL}/auth/login", json={
    "email": "user@example.com",
    "password": "password123"
})
access_token = response.json()["access_token"]

# Authenticated request
headers = {"Authorization": f"Bearer {access_token}"}
response = requests.get(f"{API_URL}/organizations", headers=headers)
orgs = response.json()["items"]

# Run simulation
response = requests.post(
    f"{API_URL}/simulations/ins-drift",
    headers=headers,
    json={
        "duration_s": 3600,
        "gyro_noise_rad_s": 0.01,
        "accel_noise_m_s2": 0.001
    }
)
results = response.json()
```

### JavaScript

```javascript
const API_URL = 'http://localhost:8000/api/v1';

// Login
const loginResponse = await fetch(`${API_URL}/auth/login`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    email: 'user@example.com',
    password: 'password123'
  })
});
const { access_token } = await loginResponse.json();

// Authenticated request
const response = await fetch(`${API_URL}/organizations`, {
  headers: { 'Authorization': `Bearer ${access_token}` }
});
const orgs = await response.json();
```

## OpenAPI Specification

Full OpenAPI 3.0 specification available at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- JSON: http://localhost:8000/openapi.json
