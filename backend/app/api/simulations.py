"""
Simulation execution API endpoints.
Run navigation simulations and retrieve results.
"""
from typing import Any, Dict, Optional

import numpy as np
from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import get_optional_user
from app.db.session import get_db
from app.models.user import User
from app.sim.allan_variance import characterize_imu_from_data, generate_imu_sample_data
from app.sim.export import export_to_csv, export_to_json, export_to_matlab
from app.sim.imu import simulate_imu_measurements
from app.sim.monte_carlo import (
    MonteCarloConfig,
    UnsupportedMonteCarloType,
    generate_monte_carlo_report,
    run_monte_carlo,
)
from app.sim.runner import run_simulation
from app.sim.tan import TANConfig, simulate_tan_navigation
from app.sim.usbl import simulate_usbl_positioning

router = APIRouter(prefix="/simulations", tags=["Simulations"])


def _optional_seed(config: Dict[str, Any]) -> int | None:
    """Apply the same seed constraints as DemoInputs to the dictionary-based routes."""
    seed = config.get("seed")
    if seed is not None and (type(seed) is not int or seed < 0):
        raise HTTPException(status_code=422, detail="seed must be a nonnegative integer")
    return seed


def _demo_seed(config: Dict[str, Any]) -> int:
    """Keep the original default for the repeatable sensor demos."""
    seed = _optional_seed(config)
    return 42 if seed is None else seed


@router.post("/run/ins-drift", response_model=Dict[str, Any])
def run_ins_drift_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run INS drift demonstration.

    Use duration_s and dt for a timed straight line, or supply a trajectory
    with endpoints. Optional gyro_noise_rad_s and accel_noise_m_s2 set the
    per-sample standard deviations. A seed makes the run reproducible.

    Example config:
    ```json
    {
        "trajectory": {
            "start": [0, 0],
            "end": [1000, 0],
            "speed": 2.0,
            "dt": 0.1
        },
        "imu_grade": "tactical"
    }
    ```

    Possible imu_grade values: "consumer", "tactical", "navigation"
    """
    try:
        return run_simulation({**config, 'simulation_type': 'ins_drift'})
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.post("/run/dvl-aiding", response_model=Dict[str, Any])
def run_dvl_aiding_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run DVL aiding demonstration.

    A timed straight line uses duration_s and dt. Omit duration_s and
    trajectory.end to use the original survey pattern. dvl_noise_ms is a
    per-sample velocity standard deviation in m/s. Out-of-range altitude_m
    gives no measurements. Missing samples appear as null in dvl_velocities.

    Example config:
    ```json
    {
        "duration_s": 60,
        "dt": 1.0,
        "altitude_m": 50,
        "dvl_noise_ms": 0.005
    }
    ```
    """
    try:
        return run_simulation({**config, 'simulation_type': 'dvl_aiding'})
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.post("/run/lbl-positioning", response_model=Dict[str, Any])
def run_lbl_positioning_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run LBL positioning demonstration.

    Runs a circular trajectory with a fixed square array. An optional
    nonnegative integer seed controls range noise and initial position guesses.

    Example config:
    ```json
    {
        "seed": 42
    }
    ```
    """
    seed = _optional_seed(config)
    try:
        return run_simulation({**config, 'simulation_type': 'lbl_positioning', 'seed': seed})
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.post("/run/full-fusion", response_model=Dict[str, Any])
def run_full_fusion_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run full sensor fusion demonstration (placeholder).

    Combines INS, DVL, LBL, pressure in 15-state EKF.
    """
    seed = _optional_seed(config)
    try:
        return run_simulation({**config, 'simulation_type': 'full_fusion', 'seed': seed})
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.get("/demos/available", response_model=Dict[str, Any])
def list_available_demos(
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    List all available simulation demos.

    Returns metadata about each demo type.
    """
    return {
        "demos": [
            {
                "type": "ins_drift",
                "name": "INS Drift Simulator",
                "description": "Demonstrates unbounded drift from IMU errors without corrections",
                "configurable": ["imu_grade", "trajectory", "duration_s", "dt",
                                 "gyro_noise_rad_s", "accel_noise_m_s2", "seed"]
            },
            {
                "type": "dvl_aiding",
                "name": "DVL Aiding Demo",
                "description": "Compares simulated INS errors with and without Doppler Velocity Log aiding",
                "configurable": ["trajectory", "duration_s", "dt", "altitude_m", "dvl_noise_ms", "seed"]
            },
            {
                "type": "lbl_positioning",
                "name": "LBL Acoustic Positioning",
                "description": "Long Baseline positioning with GDOP analysis",
                "expected_accuracy": "< 2m CEP",
                "configurable": ["seed"]
            },
            {
                "type": "full_fusion",
                "name": "Full Sensor Fusion",
                "description": "15-state EKF combining all sensors",
                "expected_accuracy": "< 0.5% drift, < 2m acoustic CEP",
                "status": "coming_soon"
            },
            {
                "type": "monte_carlo",
                "name": "Monte Carlo Analysis",
                "description": "Statistical performance analysis with batch simulations",
                "configurable": ["simulation_type", "n_runs", "seed", "parallel",
                                 "randomize_biases", "randomize_noise", "sample_trajectories"]
            },
            {
                "type": "allan_variance",
                "name": "Allan Variance Tool",
                "description": "IMU characterization and noise analysis",
                "configurable": ["duration", "rate_hz"]
            }
        ]
    }


@router.post("/run/monte-carlo", response_model=Dict[str, Any])
def run_monte_carlo_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run Monte Carlo simulation analysis.

    Performs multiple randomized runs to compute statistical performance.

    Example config:
    ```json
    {
        "simulation_type": "ins_drift",
        "n_runs": 100,
        "randomize_biases": true,
        "trajectory": {
            "start": [0, 0],
            "end": [1000, 0],
            "speed": 2.0
        }
    }
    ```
    """
    try:
        mc_config = MonteCarloConfig.from_request(config)
        results = run_monte_carlo(mc_config, config)
        return {
            'type': 'monte_carlo',
            'simulation_type': config.get('simulation_type', 'ins_drift'),
            'config': mc_config.__dict__,
            'results': results.to_dict(),
            'report': generate_monte_carlo_report(results),
            'sample_trajectories': results.sample_trajectories,
        }
    except UnsupportedMonteCarloType as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Monte Carlo simulation failed: {str(e)}"
        )


@router.post("/analyze/allan-variance", response_model=Dict[str, Any])
def analyze_allan_variance(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Perform Allan variance analysis on IMU data. The optional seed defaults to 42.

    Example config:
    ```json
    {
        "duration_hours": 2.0,
        "rate_hz": 100.0,
        "imu_grade": "tactical"
    }
    ```
    """
    seed = _demo_seed(config)
    try:
        duration = config.get('duration_hours', 2.0)
        rate_hz = config.get('rate_hz', 100.0)
        imu_grade = config.get('imu_grade', 'tactical')

        # Generate sample IMU data
        if imu_grade == 'consumer':
            bias_inst = 0.1
            random_walk = 0.01
        elif imu_grade == 'navigation':
            bias_inst = 0.001
            random_walk = 0.0001
        else:  # tactical
            bias_inst = 0.01
            random_walk = 0.001

        # Generate data for all 6 axes
        gyro_data = np.zeros((3, int(duration * 3600 * rate_hz)))
        accel_data = np.zeros((3, int(duration * 3600 * rate_hz)))

        # Preserve the historical default streams (42–44 and 100–102).
        for i in range(3):
            gyro_data[i] = generate_imu_sample_data(
                duration, rate_hz, bias_inst, random_walk, 'gyro', seed=seed + i
            )
            accel_data[i] = generate_imu_sample_data(
                duration, rate_hz, bias_inst * 10, random_walk * 10, 'accel', seed=seed + 58 + i
            )

        # Characterize
        results = characterize_imu_from_data(gyro_data, accel_data, rate_hz)

        return {
            'type': 'allan_variance',
            'config': {
                'duration_hours': duration,
                'rate_hz': rate_hz,
                'imu_grade': imu_grade
            },
            'results': results
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Allan variance analysis failed: {str(e)}"
        )


@router.post("/export/{format}")
def export_simulation_results(
    format: str,
    data: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Response:
    """
    Export simulation results in various formats.

    Supported formats: csv, json, mat

    Args:
        format: Export format ('csv', 'json', 'mat')
        data: Simulation results to export
    """
    try:
        if format == 'csv':
            content = export_to_csv(data)
            media_type = 'text/csv'
            filename = 'simulation_results.csv'
        elif format == 'json':
            content = export_to_json(data)
            media_type = 'application/json'
            filename = 'simulation_results.json'
        elif format == 'mat':
            content = export_to_matlab(data)
            media_type = 'application/octet-stream'
            filename = 'simulation_results.mat'
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported export format: {format}"
            )

        return Response(
            content=content,
            media_type=media_type,
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"'
            }
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Export failed: {str(e)}"
        )


# ============================================================================
# Phase 6: Advanced Features
# ============================================================================

from app.sim.mission_planning import MissionArea, PathPattern, generate_mission_plan
from app.sim.multi_auv_network import FormationType, simulate_multi_auv_mission
from app.sim.ocean_environment import CurrentModel, OceanEnvironment, generate_environmental_report


@router.post("/multi-auv/simulate", response_model=Dict[str, Any])
def simulate_multi_auv(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Simulate multi-AUV cooperative mission.

    Body params:
    - num_auvs: Number of AUVs (default: 5)
    - formation_type: Formation geometry (grid, line, triangle, circle)
    - duration_s: Mission duration (default: 300)
    - cooperative_localization: Enable cooperative positioning (default: true)
    """
    num_auvs = config.get("num_auvs", 5)
    formation_str = config.get("formation_type", "grid")
    duration_s = config.get("duration_s", 300.0)
    coop_loc = config.get("cooperative_localization", True)

    try:
        formation = FormationType(formation_str)
    except ValueError:
        formation = FormationType.GRID

    result = simulate_multi_auv_mission(
        num_auvs=num_auvs,
        formation_type=formation,
        duration_s=duration_s,
        cooperative_localization=coop_loc
    )

    return result


@router.post("/mission-planning/generate", response_model=Dict[str, Any])
def generate_mission(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Generate mission plan with waypoints, GDOP map, and coverage analysis.

    Body params:
    - pattern: Path pattern (lawnmower, spiral, perimeter)
    - area: {center: [x, y], length_m, width_m, depth_m}
    - speed_ms: Vehicle speed (default: 2.0)
    - track_spacing_m: For lawnmower pattern (default: 50)
    """
    pattern_str = config.get("pattern", "lawnmower")
    area_config = config.get("area", {})
    speed_ms = config.get("speed_ms", 2.0)

    try:
        pattern = PathPattern(pattern_str)
    except ValueError:
        pattern = PathPattern.LAWNMOWER

    # Mission area
    center = np.array(area_config.get("center", [0.0, 0.0]))
    area = MissionArea(
        center=center,
        length_m=area_config.get("length_m", 500.0),
        width_m=area_config.get("width_m", 500.0),
        depth_m=area_config.get("depth_m", -50.0)
    )

    # Generate plan
    plan = generate_mission_plan(
        pattern=pattern,
        area=area,
        speed_ms=speed_ms,
        track_spacing_m=config.get("track_spacing_m", 50.0),
        radius_m=config.get("radius_m", 100.0),
        turns=config.get("turns", 5)
    )

    return plan


@router.post("/environment/report", response_model=Dict[str, Any])
def get_environment_report(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Get environmental conditions report.

    Body params:
    - position: [x, y, z]
    - time: Time in seconds
    - current_model: uniform, shear, tidal, eddy (default: uniform)
    """
    position = np.array(config.get("position", [0.0, 0.0, -50.0]))
    time = config.get("time", 0.0)
    current_model_str = config.get("current_model", "uniform")

    try:
        current_model = CurrentModel(current_model_str)
    except ValueError:
        current_model = CurrentModel.UNIFORM

    environment = OceanEnvironment(current_model=current_model)
    report = generate_environmental_report(environment, position, time)

    return report


@router.post("/ins-drift", response_model=Dict[str, Any])
def simulate_ins_drift(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Simulate INS drift without aiding. Supply a nonnegative integer seed to repeat the noise.

    Body params:
    - duration_s: Simulation duration
    - gyro_noise_rad_s: Gyro noise
    - accel_noise_m_s2: Accelerometer noise
    - dt: Time step
    """
    from app.sim.ins import INS, IMUConfig

    duration_s = config.get("duration_s", 3600.0)
    dt = config.get("dt", 1.0)
    num_steps = int(duration_s / dt)

    # Create IMU config
    imu_config = IMUConfig(
        gyro_noise_density=config.get("gyro_noise_rad_s", 0.01),
        accel_noise_density=config.get("accel_noise_m_s2", 0.001),
        gyro_bias_instability=0.001,
        accel_bias_instability=0.0001
    )

    # Initialize INS
    ins = INS(imu_config=imu_config, seed=_optional_seed(config))

    # Simulate
    time_steps = []
    position_errors = []
    velocity_errors = []
    attitude_errors = []

    for i in range(num_steps):
        t = i * dt

        # Stationary (all zeros)
        accel = np.array([0.0, 0.0, 0.0])
        gyro = np.array([0.0, 0.0, 0.0])

        ins.update(accel, gyro, dt)

        time_steps.append(t)
        position_errors.append(ins.position.tolist())
        velocity_errors.append(ins.velocity.tolist())

        # Attitude as Euler angles
        roll = np.arctan2(ins.orientation[1, 2], ins.orientation[2, 2])
        pitch = np.arcsin(-ins.orientation[0, 2])
        yaw = np.arctan2(ins.orientation[0, 1], ins.orientation[0, 0])
        attitude_errors.append([np.rad2deg(roll), np.rad2deg(pitch), np.rad2deg(yaw)])

    return {
        "duration_s": duration_s,
        "num_steps": num_steps,
        "time_s": time_steps,
        "position_error_m": position_errors,
        "velocity_error_ms": velocity_errors,
        "attitude_error_deg": attitude_errors,
        "final_position_error_m": float(np.linalg.norm(ins.position)),
        "final_velocity_error_ms": float(np.linalg.norm(ins.velocity)),
        "final_attitude_error_deg": float(np.linalg.norm(attitude_errors[-1]))
    }


@router.post("/dvl-aiding", response_model=Dict[str, Any])
def simulate_dvl_aiding(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Compare INS-only vs DVL-aided navigation.
    A nonnegative integer seed matches IMU noise across both runs and repeats DVL noise.

    Body params:
    - duration_s: Simulation duration
    - dvl_noise_ms: DVL velocity noise
    - altitude_m: Altitude above seafloor
    - dt: Time step
    """
    from app.sim.dvl import DVL, DVLConfig
    from app.sim.ins import INS, IMUConfig

    duration_s = config.get("duration_s", 1800.0)
    dt = config.get("dt", 1.0)
    num_steps = int(duration_s / dt)

    # IMU config
    imu_config = IMUConfig(
        gyro_noise_density=0.01,
        accel_noise_density=0.001,
        gyro_bias_instability=0.001,
        accel_bias_instability=0.0001
    )

    # DVL config
    dvl_config = DVLConfig(
        velocity_noise_std_ms=config.get("dvl_noise_ms", 0.005),
        max_altitude_m=500.0
    )

    # With an explicit seed, compare the same IMU noise against a separate DVL stream.
    seed = _optional_seed(config)
    imu_seed = None if seed is None else np.random.SeedSequence(seed).spawn(1)[0]
    ins_only = INS(imu_config=imu_config, seed=imu_seed)
    ins_aided = INS(imu_config=imu_config, seed=imu_seed)
    dvl = DVL(dvl_config, seed=0 if seed is None else seed)

    # Simulate
    time_steps = []
    ins_only_errors = []
    dvl_aided_errors = []
    ins_only_traj = []
    dvl_aided_traj = []
    dvl_velocities = []

    altitude = config.get("altitude_m", 50.0)

    for i in range(num_steps):
        t = i * dt

        # Stationary
        accel = np.array([0.0, 0.0, 0.0])
        gyro = np.array([0.0, 0.0, 0.0])

        # INS-only update
        ins_only.update(accel, gyro, dt)

        # DVL-aided update
        ins_aided.update(accel, gyro, dt)

        # DVL measurement
        true_velocity = np.array([0.0, 0.0, 0.0])
        dvl_meas = dvl.measure(true_velocity, altitude, np.eye(3))
        dvl_velocities.append(dvl_meas.velocity.tolist())

        # Simple correction (in real system, use EKF)
        if dvl_meas.bottom_lock:
            ins_aided.velocity = dvl_meas.velocity * 0.8 + ins_aided.velocity * 0.2

        time_steps.append(t)
        ins_only_errors.append(float(np.linalg.norm(ins_only.position)))
        dvl_aided_errors.append(float(np.linalg.norm(ins_aided.position)))
        ins_only_traj.append(ins_only.position.tolist())
        dvl_aided_traj.append(ins_aided.position.tolist())

    return {
        "duration_s": duration_s,
        "time_s": time_steps,
        "ins_only_error_m": ins_only_errors,
        "dvl_aided_error_m": dvl_aided_errors,
        "ins_only_trajectory": ins_only_traj,
        "dvl_aided_trajectory": dvl_aided_traj,
        "dvl_velocities": dvl_velocities,
        "ins_only_final_error_m": ins_only_errors[-1],
        "dvl_aided_final_error_m": dvl_aided_errors[-1],
        "improvement_factor": ins_only_errors[-1] / max(dvl_aided_errors[-1], 0.01)
    }


@router.post("/lbl-positioning", response_model=Dict[str, Any])
def simulate_lbl_positioning(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Simulate LBL positioning with GDOP analysis.
    A nonnegative integer seed repeats range noise on the fixed test track.

    Body params:
    - num_transponders: Number of transponders
    - range_noise_m: Range measurement noise
    - baseline_length_m: Baseline length
    - num_positions: Number of test positions
    """
    from app.sim.lbl import LBLArray, compute_gdop, compute_lbl_position
    from app.sim.lbl import SimpleLBLConfig as LBLConfig

    num_transponders = config.get("num_transponders", 4)
    range_noise = config.get("range_noise_m", 0.5)
    baseline = config.get("baseline_length_m", 1000.0)
    num_positions = config.get("num_positions", 100)

    if type(num_transponders) is not int or not 3 <= num_transponders <= 64:
        raise HTTPException(status_code=422, detail="Choose 3 to 64 transponders")
    if type(num_positions) is not int or not 1 <= num_positions <= 10000:
        raise HTTPException(status_code=422, detail="Choose 1 to 10000 test positions")
    if type(range_noise) not in (int, float) or not 0 <= range_noise <= 10000:
        raise HTTPException(status_code=422, detail="Range noise must be 0 to 10000 meters")
    if type(baseline) not in (int, float) or not 0 < baseline <= 20000:
        raise HTTPException(status_code=422, detail="Choose a baseline above 0 up to 20000 meters")

    # Create LBL array (square pattern)
    lbl_config = LBLConfig(
        num_transponders=num_transponders,
        range_noise_std_m=range_noise
    )

    # Position transponders in square
    transponder_positions = []
    if num_transponders == 4:
        transponder_positions = [
            np.array([-baseline/2, -baseline/2, 0.0]),
            np.array([baseline/2, -baseline/2, 0.0]),
            np.array([baseline/2, baseline/2, 0.0]),
            np.array([-baseline/2, baseline/2, 0.0]),
        ]
    else:
        # Circular pattern
        for i in range(num_transponders):
            angle = 2 * np.pi * i / num_transponders
            transponder_positions.append(
                np.array([baseline * np.cos(angle), baseline * np.sin(angle), 0.0])
            )

    lbl_array = LBLArray(lbl_config, transponder_positions, seed=_optional_seed(config))

    # Use the same test positions across runs to isolate changes in range noise.
    rng = np.random.RandomState(42)
    true_positions = []
    estimated_positions = []
    position_errors = []
    gdop_values = []

    for _ in range(num_positions):
        true_pos = np.array([
            rng.uniform(-baseline*0.8, baseline*0.8),
            rng.uniform(-baseline*0.8, baseline*0.8),
            -50.0
        ])

        # Measure ranges
        ranges = lbl_array.measure_ranges(true_pos)

        available = [transponder_positions[i] for i in ranges["indices"]]
        if len(available) < 3:
            raise HTTPException(status_code=422, detail="Fewer than three transponders in range")
        est_pos = compute_lbl_position(
            available, ranges["ranges"], initial_guess=np.array([0.0, 0.0, -50.0])
        )
        gdop = compute_gdop(available, true_pos)

        true_positions.append(true_pos.tolist())
        estimated_positions.append(est_pos.tolist())
        position_errors.append(float(np.linalg.norm(est_pos - true_pos)))
        gdop_values.append(gdop)

    # Create GDOP heatmap
    grid_size = 50
    x_range = np.linspace(-baseline*1.2, baseline*1.2, grid_size)
    y_range = np.linspace(-baseline*1.2, baseline*1.2, grid_size)
    gdop_grid = np.zeros((grid_size, grid_size))

    for i, x in enumerate(x_range):
        for j, y in enumerate(y_range):
            pos = np.array([x, y, -50.0])
            gdop_grid[j, i] = compute_gdop(transponder_positions, pos)

    # CEP (Circular Error Probable - 50th percentile)
    cep = float(np.median(position_errors))

    return {
        "num_transponders": num_transponders,
        "baseline_length_m": baseline,
        "num_positions": num_positions,
        "transponder_positions": [p.tolist() for p in transponder_positions],
        "true_positions": true_positions,
        "estimated_positions": estimated_positions,
        "position_errors": position_errors,
        "average_position_error_m": float(np.mean(position_errors)),
        "average_gdop": float(np.mean(gdop_values)),
        "cep_m": cep,
        "gdop_grid": gdop_grid.tolist(),
        "gdop_x": x_range.tolist(),
        "gdop_y": y_range.tolist()
    }


@router.post("/run/tan", response_model=Dict[str, Any])
def run_tan_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run Terrain-Aided Navigation (TAN) simulation.

    Uses bathymetric map correlation for position estimation. The noise seed defaults to 42.
    """

    # Parse config
    duration = config.get("duration", 3600)
    initial_position = config.get("initial_position", [0.0, 0.0, -100.0])
    velocity = config.get("velocity", [1.0, 0.0, 0.0])

    tan_config = TANConfig(
        grid_resolution=config.get("grid_resolution", 10.0),
        search_radius=config.get("search_radius", 500.0),
        measurement_noise=config.get("measurement_noise", 1.0),
    )

    # Run simulation
    results = simulate_tan_navigation(
        config=tan_config,
        duration=duration,
        initial_position=np.array(initial_position),
        velocity=np.array(velocity),
        seed=_demo_seed(config),
    )

    return {
        "simulation_type": "tan_correlation",
        "duration_s": duration,
        **results
    }


@router.post("/run/usbl", response_model=Dict[str, Any])
def run_usbl_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run Ultra-Short Baseline (USBL) positioning simulation.

    Simulates acoustic positioning with range and bearing measurements. The noise seed defaults to 42.
    """

    # Parse config
    num_fixes = config.get("num_fixes", 100)
    baseline_length = config.get("baseline_length", 0.5)
    range_noise = config.get("range_noise", 0.1)
    bearing_noise_deg = config.get("bearing_noise_deg", 1.0)

    # Run simulation
    results = simulate_usbl_positioning(
        num_fixes=num_fixes,
        baseline_length=baseline_length,
        range_noise=range_noise,
        bearing_noise_deg=bearing_noise_deg,
        seed=_demo_seed(config),
    )

    return {
        "simulation_type": "usbl_positioning",
        "num_fixes": num_fixes,
        **results
    }


@router.post("/run/imu-characterization", response_model=Dict[str, Any])
def run_imu_characterization(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Run IMU characterization simulation.

    Generates IMU measurements and characterizes noise properties. The noise seed defaults to 42.
    """

    # Parse config
    duration = config.get("duration", 3600)
    sample_rate = config.get("sample_rate", 100)
    accel_noise = config.get("accel_noise", 0.01)
    gyro_noise = config.get("gyro_noise", 0.001)

    # Run simulation
    results = simulate_imu_measurements(
        duration=duration,
        sample_rate=sample_rate,
        accel_noise=accel_noise,
        gyro_noise=gyro_noise,
        seed=_demo_seed(config),
    )

    return {
        "simulation_type": "imu_characterization",
        "duration_s": duration,
        "sample_rate_hz": sample_rate,
        **results
    }
