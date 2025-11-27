"""
System Preset API Endpoints

Provides access to pre-configured navigation, communications, and mission presets
based on comprehensive system analysis.
"""
from fastapi import APIRouter, HTTPException, status
from typing import Dict, Any, List

from app.sim.system_presets import (
    NAVIGATION_PRESETS,
    COMMUNICATIONS_PRESETS,
    MISSION_PRESETS,
    get_navigation_preset,
    get_communications_preset,
    get_mission_preset,
    preset_to_dict
)

router = APIRouter(prefix="/presets", tags=["System Presets"])


@router.get("/navigation", response_model=Dict[str, Any])
def list_navigation_presets() -> Dict[str, Any]:
    """
    List all available navigation system presets.

    Presets include:
    - basic: Consumer IMU + DVL (educational/testing)
    - tactical: Tactical IMU + DVL (recommended for most missions)
    - precision: Tactical IMU + DVL + LBL (high accuracy operations)
    - survey: Navigation IMU + DVL + LBL + GPS (survey-grade)
    """
    return {
        "presets": NAVIGATION_PRESETS,
        "recommended": "tactical",
        "description": "Navigation system configuration presets based on mission requirements"
    }


@router.get("/navigation/{preset_name}", response_model=Dict[str, Any])
def get_navigation_preset_by_name(preset_name: str) -> Dict[str, Any]:
    """Get a specific navigation preset by name."""
    if preset_name not in NAVIGATION_PRESETS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Navigation preset '{preset_name}' not found. Available: {list(NAVIGATION_PRESETS.keys())}"
        )
    return NAVIGATION_PRESETS[preset_name]


@router.get("/communications", response_model=Dict[str, Any])
def list_communications_presets() -> Dict[str, Any]:
    """
    List all available communications system presets.

    Presets include:
    - short_range: 500m, 25kHz, 1000bps (harbor/inspection)
    - standard: 1km, 15kHz, 500bps (recommended)
    - long_range: 1.5km, 10kHz, 300bps (extended missions)
    - satellite: Long range + Iridium uplink (remote operations)
    """
    return {
        "presets": COMMUNICATIONS_PRESETS,
        "recommended": "standard",
        "description": "Communications system configuration presets"
    }


@router.get("/communications/{preset_name}", response_model=Dict[str, Any])
def get_communications_preset_by_name(preset_name: str) -> Dict[str, Any]:
    """Get a specific communications preset by name."""
    if preset_name not in COMMUNICATIONS_PRESETS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Communications preset '{preset_name}' not found. Available: {list(COMMUNICATIONS_PRESETS.keys())}"
        )
    return COMMUNICATIONS_PRESETS[preset_name]


@router.get("/missions", response_model=Dict[str, Any])
def list_mission_presets() -> Dict[str, Any]:
    """
    List all available mission presets.

    Presets include:
    - survey: Deep water scientific survey (100-150m depth)
    - inspection: Harbor infrastructure inspection (5-25m)
    - transit: Long-range point-to-point (15km)
    - search: Spiral/expanding search pattern
    """
    return {
        "presets": MISSION_PRESETS,
        "description": "Complete mission configuration presets with navigation and communications"
    }


@router.get("/missions/{preset_name}", response_model=Dict[str, Any])
def get_mission_preset_by_name(preset_name: str) -> Dict[str, Any]:
    """Get a specific mission preset by name."""
    if preset_name not in MISSION_PRESETS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Mission preset '{preset_name}' not found. Available: {list(MISSION_PRESETS.keys())}"
        )
    return MISSION_PRESETS[preset_name]


@router.post("/configure", response_model=Dict[str, Any])
def configure_system(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Configure complete system from preset selections.

    Body params:
    - navigation_preset: Name of navigation preset (default: tactical)
    - communications_preset: Name of communications preset (default: standard)
    - mission_preset: Optional mission preset override
    - custom_overrides: Dictionary of custom parameter overrides

    Returns complete system configuration ready for simulation.
    """
    nav_name = config.get("navigation_preset", "tactical")
    comm_name = config.get("communications_preset", "standard")
    mission_name = config.get("mission_preset")
    overrides = config.get("custom_overrides", {})

    # Get base presets
    nav_config = NAVIGATION_PRESETS.get(nav_name, NAVIGATION_PRESETS["tactical"])
    comm_config = COMMUNICATIONS_PRESETS.get(comm_name, COMMUNICATIONS_PRESETS["standard"])

    # Build system configuration
    system_config = {
        "navigation": nav_config,
        "communications": comm_config,
        "mission": None
    }

    # Apply mission preset if specified
    if mission_name and mission_name in MISSION_PRESETS:
        system_config["mission"] = MISSION_PRESETS[mission_name]

    # Apply custom overrides
    if overrides:
        _apply_overrides(system_config, overrides)

    # Calculate derived parameters
    system_config["derived"] = _calculate_derived_params(system_config)

    return system_config


def _apply_overrides(config: Dict[str, Any], overrides: Dict[str, Any]):
    """Apply custom overrides to configuration."""
    for key, value in overrides.items():
        if "." in key:
            # Nested key like "navigation.imu.grade"
            parts = key.split(".")
            current = config
            for part in parts[:-1]:
                if part in current:
                    current = current[part]
                else:
                    break
            else:
                current[parts[-1]] = value
        else:
            config[key] = value


def _calculate_derived_params(config: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate derived parameters from configuration."""
    nav = config.get("navigation", {})
    comm = config.get("communications", {})
    mission = config.get("mission", {})

    derived = {}

    # Expected navigation performance
    drift_percent = nav.get("expected_drift_percent", 1.5)
    cep = nav.get("expected_cep_m", 20.0)

    derived["navigation_performance"] = {
        "expected_drift_percent": drift_percent,
        "expected_cep_m": cep,
        "meets_2_percent_target": drift_percent <= 2.0,
        "meets_20m_cep_target": cep <= 20.0
    }

    # Communications range analysis
    acoustic = comm.get("acoustic_modem", {})
    max_range = acoustic.get("max_range_m", 1000)
    data_rate = acoustic.get("data_rate_bps", 500)

    derived["communications_performance"] = {
        "max_range_m": max_range,
        "data_rate_bps": data_rate,
        "estimated_latency_ms": max_range / 1500 * 1000 + 100,  # Propagation + processing
        "coverage_area_km2": 3.14159 * (max_range / 1000) ** 2
    }

    # Mission feasibility
    if mission:
        total_path = mission.get("total_path_km", 10) * 1000
        speed = mission.get("speed_ms", 1.5)
        duration = mission.get("duration_hr", 2.0)
        reserve = mission.get("battery_reserve_percent", 25)

        mission_time_hr = total_path / speed / 3600
        available_time = duration * (1 - reserve / 100)

        derived["mission_feasibility"] = {
            "estimated_mission_time_hr": mission_time_hr,
            "available_time_hr": available_time,
            "time_margin_hr": available_time - mission_time_hr,
            "feasible": mission_time_hr <= available_time
        }

    return derived


@router.get("/summary", response_model=Dict[str, Any])
def get_presets_summary() -> Dict[str, Any]:
    """
    Get summary of all available presets and recommendations.
    """
    return {
        "navigation": {
            "available": list(NAVIGATION_PRESETS.keys()),
            "recommended": "tactical",
            "description": "Tactical IMU + DVL provides <0.2% drift for most missions"
        },
        "communications": {
            "available": list(COMMUNICATIONS_PRESETS.keys()),
            "recommended": "standard",
            "description": "15kHz acoustic at 1km with 87dB margin"
        },
        "missions": {
            "available": list(MISSION_PRESETS.keys()),
            "description": "Pre-configured mission profiles"
        },
        "analysis_based_recommendations": {
            "navigation": {
                "imu": "Tactical grade (HG1700-class)",
                "dvl": "4-beam, 200m altitude",
                "lbl": "4-transponder 3km array for precision work",
                "pressure": "High accuracy (0.01% FS)"
            },
            "communications": {
                "acoustic_modem": "15kHz, 500bps minimum",
                "relay_buoys": "3-4 for 8km radius coverage",
                "fec": "Rate 1/2 convolutional coding",
                "mac": "Pure ALOHA for low traffic"
            },
            "power": {
                "reserve": "25-30% minimum",
                "emergency_surfacing": "Required"
            }
        }
    }
