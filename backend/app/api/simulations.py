"""
Simulation execution API endpoints.
Run navigation simulations and retrieve results.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.orm import Session
from typing import Dict, Any

from fastapi.responses import Response

from app.core.security import get_current_user
from app.core.permissions import check_org_permission
from app.db.session import get_db
from app.models.user import User
from app.sim.runner import run_simulation
from app.sim.monte_carlo import MonteCarloConfig, run_monte_carlo_ins_drift, run_monte_carlo_dvl_aiding, generate_monte_carlo_report
from app.sim.allan_variance import generate_imu_sample_data, characterize_imu_from_data
from app.sim.export import export_to_csv, export_to_json, export_to_matlab
import numpy as np

router = APIRouter(prefix="/simulations", tags=["Simulations"])


@router.post("/run/ins-drift", response_model=Dict[str, Any])
def run_ins_drift_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Run INS drift demonstration.

    Shows unbounded position drift from IMU errors without corrections.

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
        config['simulation_type'] = 'ins_drift'
        results = run_simulation(config)
        return results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.post("/run/dvl-aiding", response_model=Dict[str, Any])
def run_dvl_aiding_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Run DVL aiding demonstration.

    Shows drift reduction from ~1-2% (INS-only) to < 0.2% (INS+DVL).

    Example config:
    ```json
    {
        "trajectory": {
            "dt": 0.1
        }
    }
    ```
    """
    try:
        config['simulation_type'] = 'dvl_aiding'
        results = run_simulation(config)
        return results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.post("/run/lbl-positioning", response_model=Dict[str, Any])
def run_lbl_positioning_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Run LBL positioning demonstration.

    Shows acoustic positioning with GDOP analysis and typical < 2m CEP.

    Example config:
    ```json
    {
        "transponder_array": "square"
    }
    ```
    """
    try:
        config['simulation_type'] = 'lbl_positioning'
        results = run_simulation(config)
        return results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.post("/run/full-fusion", response_model=Dict[str, Any])
def run_full_fusion_simulation(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Run full sensor fusion demonstration (placeholder).

    Combines INS, DVL, LBL, pressure in 15-state EKF.
    """
    try:
        config['simulation_type'] = 'full_fusion'
        results = run_simulation(config)
        return results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}"
        )


@router.get("/demos/available", response_model=Dict[str, Any])
def list_available_demos(
    current_user: User = Depends(get_current_user),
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
                "expected_drift": "1-2% of distance traveled",
                "configurable": ["imu_grade", "trajectory"]
            },
            {
                "type": "dvl_aiding",
                "name": "DVL Aiding Demo",
                "description": "Shows drift reduction with Doppler Velocity Log aiding",
                "expected_drift": "< 0.2% of distance traveled",
                "configurable": ["trajectory"]
            },
            {
                "type": "lbl_positioning",
                "name": "LBL Acoustic Positioning",
                "description": "Long Baseline positioning with GDOP analysis",
                "expected_accuracy": "< 2m CEP",
                "configurable": ["transponder_array", "trajectory"]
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
                "configurable": ["n_runs", "randomization_options"]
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
    current_user: User = Depends(get_current_user),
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
        # Extract Monte Carlo config
        mc_config = MonteCarloConfig(
            n_runs=config.get('n_runs', 100),
            randomize_biases=config.get('randomize_biases', True),
            randomize_noise=config.get('randomize_noise', True),
            randomize_initial_conditions=config.get('randomize_initial_conditions', True),
            parallel=config.get('parallel', True),
            seed_base=config.get('seed', 42)
        )

        # Base simulation config
        base_config = config.get('trajectory', {})

        # Run Monte Carlo
        sim_type = config.get('simulation_type', 'ins_drift')

        if sim_type == 'ins_drift':
            results = run_monte_carlo_ins_drift(mc_config, base_config)
        elif sim_type == 'dvl_aiding':
            results = run_monte_carlo_dvl_aiding(mc_config, base_config)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported simulation type for Monte Carlo: {sim_type}"
            )

        # Generate report
        report = generate_monte_carlo_report(results)

        return {
            'type': 'monte_carlo',
            'simulation_type': sim_type,
            'config': mc_config.__dict__,
            'results': results.to_dict(),
            'report': report
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Monte Carlo simulation failed: {str(e)}"
        )


@router.post("/analyze/allan-variance", response_model=Dict[str, Any])
def analyze_allan_variance(
    config: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Perform Allan variance analysis on IMU data.

    Example config:
    ```json
    {
        "duration_hours": 2.0,
        "rate_hz": 100.0,
        "imu_grade": "tactical"
    }
    ```
    """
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

        for i in range(3):
            gyro_data[i] = generate_imu_sample_data(
                duration, rate_hz, bias_inst, random_walk, 'gyro', seed=42+i
            )
            accel_data[i] = generate_imu_sample_data(
                duration, rate_hz, bias_inst * 10, random_walk * 10, 'accel', seed=100+i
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
    current_user: User = Depends(get_current_user),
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

from app.sim.multi_auv_network import (
    FormationType,
    simulate_multi_auv_mission
)
from app.sim.mission_planning import (
    PathPattern,
    MissionArea,
    generate_mission_plan
)
from app.sim.ocean_environment import (
    OceanEnvironment,
    CurrentModel,
    generate_environmental_report
)


@router.post("/multi-auv/simulate", response_model=Dict[str, Any])
def simulate_multi_auv(
    config: Dict[str, Any],
    current_user: User = Depends(get_current_user)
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
    current_user: User = Depends(get_current_user)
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
    current_user: User = Depends(get_current_user)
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
