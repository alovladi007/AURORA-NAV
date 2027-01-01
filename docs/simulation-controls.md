# Reproducing the navigation demos

These simulations illustrate error accumulation under simplified motion and sensor models. They have no vehicle interface. Instantaneous turns in the legacy survey pattern and long integrations with noisy gyroscopes can produce very large errors. Treat the numbers as model outputs, with no guaranteed drift or improvement.

## Running a fixed experiment

Send this body to `POST /api/v1/simulations/run/monte-carlo` to compare four seeded DVL runs.

```json
{
  "simulation_type": "dvl_aiding",
  "duration_s": 60,
  "dt": 0.5,
  "altitude_m": 50,
  "dvl_noise_ms": 0.005,
  "n_runs": 4,
  "sample_trajectories": 2,
  "seed": 0,
  "parallel": false
}
```

For a queued mission run, use `"simulation_type": "monte_carlo"` on the run record and put the example body inside `parameters`. Both `n_runs` and the existing `num_runs` key are accepted. The worker computes the same summary sequentially. It stores summary statistics only. The direct endpoint also returns individual error vectors and selected traces.

For a single run, send the same motion and sensor controls to `/api/v1/simulations/run/dvl-aiding` or `/api/v1/simulations/run/ins-drift`. To reproduce a specific Monte Carlo run individually, disable `randomize_noise` in the batch and set the single-run seed to the base seed plus the zero-based run index. The default batch varies the IMU noise scale by up to 20% around `imu_config.noise_factor`. Initial biases are drawn from the selected grade unless supplied explicitly or disabled with `randomize_biases: false`. Both demos start with perfect alignment.

## Motion and units

| Control | Interpretation |
| --- | --- |
| `duration_s`, `dt` | Positive seconds. A timed run requires a whole number of intervals. The initial state at zero is included, so 60 s at 0.5 s produces 121 states. |
| `trajectory` | A timed run follows a northward straight line from `start` at `speed` in m/s, defaulting to 2. For an endpoint-defined path, provide `end` in place of `duration_s`. Positions use north and east in metres. |
| `imu_grade` | The default is `tactical`. The other presets are `consumer` and `navigation`. |
| `gyro_noise_rad_s`, `accel_noise_m_s2` | Per-axis, per-sample standard deviations in rad/s and m/s². The runner converts them to the IMU's density units at the integration rate. Omitting them uses the preset densities. |
| `dvl_noise_ms` | Per-axis velocity standard deviation in m/s. |
| `altitude_m` | Height above the seafloor in metres. The simulated standard DVL can receive bottom-track samples at 0.5–200 m. Outside this interval the aided trajectory follows INS alone. |

The demo accepts `dt` and `duration_s` at the top level or inside `trajectory`. Conflicting values return HTTP 422. Each trajectory may contain 1–100,000 intervals. With no duration or endpoint, INS retains its 1,000 m line and DVL retains its seven-track survey. The DVL simulator attempts a measurement on every integration step after the initial state. `dvl_config.sample_rate_hz` reports that cadence. `rate_hz` describes the preset.

## Checking results

- A missing `dvl_velocities` sample is `null`, including the initial state. Check `measurement_counts.dvl_updates` before interpreting the comparison. An undefined improvement ratio is also `null`.
- `results.final_errors` contains one signed position error vector per run in seed order. Each horizontal radius is the Euclidean norm of its north and east components. `cep_values` holds these radii. Their median is `cep_50_m` and their 95th percentile is `r95_m`.
- The API keeps up to 20 sampled traces from the batch itself. Each trace includes the final point and uses east as x and north as y. A failed run fails the batch.
- Only `ins_drift` and `dvl_aiding` provide Monte Carlo metrics. Invalid requests are rejected before queueing.

Run `python -m pytest tests/test_simulation_controls.py` in `backend` to check the API contracts, seeds and statistics. The frontend chart mapping tests live in `frontend/src/lib/__tests__/sim-adapters.test.ts`.
