"""
Simulation execution API endpoints.
Run navigation simulations and retrieve results.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.orm import Session
from typing import Dict, Any

from app.core.security import get_current_user
from app.core.permissions import check_org_permission
from app.db.session import get_db
from app.models.user import User
from app.sim.runner import run_simulation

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
            }
        ]
    }
