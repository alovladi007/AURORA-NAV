# Sensor simulation and hardware adapters

Use the local simulator to exercise the inertial navigation system (INS), Doppler velocity log (DVL) and acoustic modem interfaces. The hardware classes are experimental protocol adapters. Registration alone does not establish compatibility with a particular instrument, firmware or message format. This guide covers software behavior and makes no claim of field readiness.

## Overview

The [HTTP router](../backend/app/api/hardware.py) manages one [SensorManager](../backend/app/drivers/sensor_manager.py) per API process. The manager selects drivers, supports individual reads and can poll sensors in background threads.

| Mode | Drivers | HTTP access |
|---|---|---|
| `simulation` (default) | Three simulated sensors | Public while the process is uninitialized or running a simulation |
| `hardware` | Only configured hardware adapters, with at least one required | Active global superadmin |
| `hybrid` | The Python manager can select individual hardware adapters. The HTTP interface leaves all three simulated. | Active global superadmin |

**Sessions are shared within a process.** Another public client can change or replace a public simulation. Separate workers have independent sessions, and restarting the process loses its session. Use an isolated local process for the examples. Keep confidential data out of public simulations.

The access check covers both the requested and existing modes. Entering, reading, streaming, controlling, disconnecting or replacing a hardware or hybrid session requires an active superadmin with a valid bearer access token. This includes switching back to simulation. An organization admin role alone is insufficient. Driver descriptions remain public. Python library calls run directly in the caller's process and bypass the HTTP authorization layer.

## Local simulation

With the backend dependencies installed, run this Python example from the [backend directory](../backend). It creates its own simulated manager, leaves disk logging off and uses no API server, device files or network connections.

```python
from app.drivers import OperationMode, SensorManager, SensorManagerConfig

manager = SensorManager(SensorManagerConfig(
    mode=OperationMode.SIMULATION,
    imu_grade="tactical",
    log_sensor_data=False,
))
try:
    print(manager.selected_drivers)
    print(manager.connect())
    manager.set_simulated_state(
        position=[18.0, -66.0, 0.0],
        velocity=[0.5, 0.0, 0.0],
        attitude=[0.0, 0.0, 0.0],
        altitude=12.0,
    )
    print(manager.read_ins())
    print(manager.read_dvl())
    print(manager.read_modem())
finally:
    manager.disconnect()
```

Expect all three driver names to be `simulated`. INS and DVL readings vary because the models use random noise. The simulated DVL can report a missing bottom track. An empty simulated modem queue returns `{"type": "idle"}` with reading metadata. The supplied state stays fixed until changed, apart from the simulator's measurement noise and drift.

## API usage

The [local API reference](http://localhost:8000/api/v1/docs) uses the default Compose port. All paths below are relative to `/api/v1/hardware`. Use a dedicated local instance without device mounts, hardware network access or credentials.

First send `POST /init` with this JSON body. An empty object also selects the simulation defaults.

```json
{
  "mode": "simulation",
  "imu_grade": "tactical",
  "update_rate_hz": 10
}
```

Initialization selects drivers without connecting them. Check that the returned `mode` is `simulation` and that `drivers` maps `ins`, `dvl` and `modem` to `simulated` before continuing. If initialization fails or the session is restricted, stop the example.

| Request | Expected behavior in the local simulation |
|---|---|
| `GET /drivers` | List registered adapters and example port names. The service performs no device discovery. |
| `POST /connect` | Set the simulated connections and return per-sensor results. |
| `POST /simulate/state` | Set any of the simulated state fields shown below. Omitted fields retain their previous values. |
| `GET /read/ins`, `GET /read/dvl`, `GET /read/modem` | Take individual readings immediately. These reads do not populate the polling cache. |
| `POST /start` | Start background polling. The modem polls at one tenth of the requested INS and DVL frequency. |
| `GET /read/all` | Return the latest cached readings. A sensor can have an empty object before its first poll. |
| `GET /stream` | Receive server-sent events with cached readings and health approximately every 100 ms. Events can repeat readings. The stream ends on session replacement or disconnect. |
| `GET /health` | Inspect the selected drivers, polling status, connection state, read counters and reported errors. |
| `POST /stop` | Stop background polling. The session remains initialized. |
| `POST /disconnect` | Stop polling, release the drivers and clear the session. |

For `POST /simulate/state`, the three vectors are position (latitude, longitude, altitude), velocity (north, east, down) and attitude (roll, pitch, heading). The separate `altitude` field controls simulated DVL bottom clearance. Zero is accepted as a state value, although the DVL measurement model applies noise and a minimum reported clearance.

```json
{
  "position": [18.0, -66.0, 0.0],
  "velocity": [0.5, 0.0, 0.0],
  "attitude": [0.0, 0.0, 0.0],
  "altitude": 12.0
}
```

The top-level timestamp in `/read/all` and `/stream` records when the response snapshot was taken. Each available sensor reading carries its own timestamp. Use those timestamps to detect stale readings and differences in acquisition time.

## Supported hardware

The registry lists the software adapters below. LinkQuest and Benthos classes exist in the source tree but are unregistered and rejected by the manager. The DVL registry also includes one Python-only adapter.

| Sensor | Driver | Transport and scope |
|---|---|---|
| [INS](../backend/app/drivers/ins.py) | `phins` | PHINS over TCP |
| INS | `sbg` | SBG Ellipse/Ekinox over serial only |
| INS | `kvh` | KVH 1750 over serial |
| [DVL](../backend/app/drivers/dvl.py) | `teledyne` | Teledyne RDI over serial, with simplified PD0 parsing |
| DVL | `nortek` | Nortek DVL1000/500 over TCP through the Python manager only. HTTP accepts only a serial DVL port. |
| [Modem](../backend/app/drivers/acoustic_modem.py) | `evologics` | EvoLogics S2C over TCP |
| Each sensor | `simulated` | In-process model with no physical transport |

### Hardware configuration

- Driver overrides belong to one manager. An explicit `ins_driver`, `dvl_driver` or `modem_driver` takes precedence over the corresponding deployment default. Requests never write process environment variables.
- An enabled hardware sensor with no explicit driver reads `INS_DRIVER`, `DVL_DRIVER` or `MODEM_DRIVER`, falling back to `phins`, `teledyne` or `evologics` respectively when the variable is absent. Unknown names fail validation. Simulation ignores these environment variables.
- The HTTP request supplies the mode and connection settings. The router does not read `AURORA_HARDWARE_MODE`, device addresses or port names from the environment. Hardware mode omits unconfigured sensors. A named hardware driver needs compatible connection settings.
- Serial adapters require a serial port. TCP adapters require an address and TCP port. The HTTP schema has no serial INS baud-rate override. The optional serial library is needed only for physical serial connections.
- Hybrid hardware selection requires explicit per-sensor flags in `SensorManagerConfig` and matching settings. The HTTP schema rejects those flags and rejects hardware endpoints in hybrid and simulation modes.
- The API accepts IMU grades `consumer`, `tactical`, `navigation` and `strategic`. The grade affects the simulated INS. The HTTP polling rate must be finite and between 0.1 and 1,000 Hz inclusive. Actual timing depends on driver latency and scheduling.

### Calibration and data quality

The fields `offset`, `scale` and `rotation_deg` on [SensorConfig](../backend/app/drivers/base.py) describe calibration metadata. The manager provides no general correction stage. Alignment, scale factors, frame transformations, clock synchronization and instrument-specific validation require independent verification before interpreting any recorded measurements.

The base read wrapper sets `is_valid` to true when the driver's read method returns normally. A parser can return empty fields or an idle result after handling a failure internally. Check required fields, individual timestamps, sensor-specific status and `bottom_track_valid` before using a reading. Health counters alone cannot establish measurement quality.

## Integration with the EKF navigation filter

The manager exposes polling callbacks through `on_ins_data`, `on_dvl_data` and `on_modem_data`. Register callbacks before starting polling to capture the first samples. They run on sensor threads, so keep them short and pass work to a synchronized consumer.

The manager does not instantiate or update an extended Kalman filter automatically. A separate consumer must verify units, coordinate frames, timing, quality flags and uncertainty before passing measurements to a filter. Direct single-sensor reads do not invoke polling callbacks.

## Troubleshooting

| Symptom | What to check |
|---|---|
| `400` on a read or start | Initialize a local simulation first. Confirm requests reach the same API process. |
| `401` or `403` | A restricted session or mode requires an active global superadmin. Use a separate local simulation process. |
| `409` when updating state | The hardware session has no simulated sensors. |
| `422` on initialization | Check the mode, driver names, transport fields, polling rate and IMU grade. Unsupported keys are rejected. Validation failure preserves the current session. |
| `422` on a state change | Supply exactly three finite values for each vector and a finite scalar for DVL altitude. |
| Empty or repeated snapshots | Check `running` and reading counts in `/health`. Compare individual timestamps with the snapshot timestamp. |
| No DVL bottom track | The simulator includes random dropouts. A missing velocity is different from zero velocity. |
| Stream ends | Check the session status before subscribing again. A replacement session may require different authorization. |

HTTP simulation and hybrid sessions disable sensor-file logging. HTTP hardware sessions and the default Python manager append polling records to `sensor_log.jsonl` in the process working directory. Records can contain location and telemetry data. The manager has no built-in log rotation. For local simulation, use `log_sensor_data=False` as in the example.

See the [hardware contract tests](../backend/tests/test_hardware_contracts.py) for examples of public simulation, restricted session transitions, inert driver substitutes and stream isolation.
