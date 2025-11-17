"""
Communications API endpoints for interactive demos and simulation.

Provides endpoints for:
- Modulation & BER analysis
- Underwater channel simulation
- Link budget calculation
- Channel coding demos
- Comm scenarios management
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Dict, Any, List
import numpy as np

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.comm_scenario import CommScenario
from app.schemas.comm_scenario import CommScenarioCreate, CommScenarioResponse, CommScenarioUpdate
from app.schemas.link_config import LinkConfigCreate, LinkConfigResponse
from app.schemas.comms_simulation_run import CommsSimulationRunCreate, CommsSimulationRunResponse

# Import simulation modules
from app.sim.comms.modulation_schemes import (
    ModulationType,
    get_constellation_points,
    simulate_ber_curve,
    get_modulation_info,
    generate_eye_diagram_data
)
from app.sim.comms.underwater_channel import (
    UnderwaterChannelParams,
    get_channel_characteristics,
    compute_transmission_loss,
    thorp_attenuation_db_per_km
)
from app.sim.comms.link_budget import (
    LinkDomain,
    compute_link_budget,
    link_budget_to_dict,
    AcousticLinkParams,
    OpticalLinkParams,
    RFLinkParams
)
from app.sim.comms.channel_coding import (
    FECType,
    get_fec_info,
    compare_fec_ber_curves,
    ConvCodeConfig,
    RSConfig
)


router = APIRouter()


# ============================================================================
# Modulation & BER Demos
# ============================================================================

@router.get("/modulations", response_model=Dict[str, Any])
def list_modulations():
    """List available modulation schemes with info."""
    modulations = {}
    for mod_type in ModulationType:
        modulations[mod_type.value] = get_modulation_info(mod_type)

    return {
        "modulations": modulations,
        "count": len(modulations)
    }


@router.get("/modulations/{mod_type}/constellation", response_model=Dict[str, Any])
def get_constellation(mod_type: str):
    """Get constellation diagram for a modulation type."""
    try:
        mod = ModulationType(mod_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid modulation type: {mod_type}"
        )

    constellation = get_constellation_points(mod)

    return {
        "modulation": mod.value,
        "points": {
            "i": constellation.i_values.tolist(),
            "q": constellation.q_values.tolist(),
            "labels": constellation.labels.tolist()
        },
        "order": len(constellation.labels),
        "bits_per_symbol": int(np.log2(len(constellation.labels)))
    }


@router.post("/modulations/{mod_type}/ber-curve", response_model=Dict[str, Any])
def compute_ber_curve(
    mod_type: str,
    config: Dict[str, Any] = None
):
    """
    Compute BER vs SNR curve for a modulation type.

    Body params:
    - snr_min_db: Minimum SNR (default: 0)
    - snr_max_db: Maximum SNR (default: 30)
    - num_points: Number of points (default: 50)
    - use_theoretical: Use theoretical BER (default: true)
    """
    try:
        mod = ModulationType(mod_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid modulation type: {mod_type}"
        )

    if config is None:
        config = {}

    snr_min = config.get("snr_min_db", 0.0)
    snr_max = config.get("snr_max_db", 30.0)
    num_points = config.get("num_points", 50)
    use_theoretical = config.get("use_theoretical", True)

    snr_db_values = np.linspace(snr_min, snr_max, num_points)

    result = simulate_ber_curve(mod, snr_db_values, use_theoretical=use_theoretical)

    return {
        "modulation": result.modulation_type.value,
        "snr_db": result.snr_db.tolist(),
        "ber": result.ber.tolist(),
        "use_theoretical": use_theoretical
    }


@router.post("/modulations/{mod_type}/eye-diagram", response_model=Dict[str, Any])
def get_eye_diagram(
    mod_type: str,
    config: Dict[str, Any] = None
):
    """Generate eye diagram data for visualization."""
    try:
        mod = ModulationType(mod_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid modulation type: {mod_type}"
        )

    if config is None:
        config = {}

    snr_db = config.get("snr_db", 20.0)
    num_symbols = config.get("num_symbols", 100)

    eye_data = generate_eye_diagram_data(mod, snr_db=snr_db, num_symbols=num_symbols)

    return eye_data


# ============================================================================
# Underwater Channel
# ============================================================================

@router.post("/channel/underwater/characteristics", response_model=Dict[str, Any])
def get_underwater_channel_chars(params: Dict[str, Any]):
    """
    Get underwater acoustic channel characteristics.

    Params:
    - range_m
    - frequency_khz
    - depth_m
    - delay_spread_ms
    - wind_speed_ms
    - shipping_level
    """
    channel_params = UnderwaterChannelParams(**params)
    characteristics = get_channel_characteristics(channel_params)

    return characteristics


@router.get("/channel/underwater/attenuation", response_model=Dict[str, Any])
def get_attenuation_curve():
    """Get frequency-dependent attenuation curve."""
    frequencies_khz = np.logspace(0, 2, 100)  # 1 to 100 kHz
    attenuations = [thorp_attenuation_db_per_km(f) for f in frequencies_khz]

    return {
        "frequency_khz": frequencies_khz.tolist(),
        "attenuation_db_per_km": attenuations,
        "note": "Thorp's formula for seawater absorption"
    }


# ============================================================================
# Link Budget Calculator
# ============================================================================

@router.post("/link-budget/{domain}", response_model=Dict[str, Any])
def calculate_link_budget(domain: str, params: Dict[str, Any]):
    """
    Calculate link budget for any domain.

    Domains: acoustic, optical, rf

    Params depend on domain - see LinkBudgetParams classes.
    """
    try:
        link_domain = LinkDomain(domain)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid domain: {domain}. Choose from: acoustic, optical, rf"
        )

    try:
        result = compute_link_budget(link_domain, params)
        return link_budget_to_dict(result)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Link budget calculation failed: {str(e)}"
        )


@router.get("/link-budget/defaults/{domain}", response_model=Dict[str, Any])
def get_link_budget_defaults(domain: str):
    """Get default parameters for a link domain."""
    if domain == "acoustic":
        defaults = AcousticLinkParams()
    elif domain == "optical":
        defaults = OpticalLinkParams()
    elif domain == "rf":
        defaults = RFLinkParams()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid domain: {domain}"
        )

    # Convert dataclass to dict
    return {k: v for k, v in defaults.__dict__.items()}


# ============================================================================
# Channel Coding (FEC)
# ============================================================================

@router.get("/coding/schemes", response_model=Dict[str, Any])
def list_coding_schemes():
    """List available FEC schemes with info."""
    schemes = {}

    for fec_type in [FECType.NONE, FECType.RS, FECType.CONV, FECType.LDPC]:
        schemes[fec_type.value] = get_fec_info(fec_type)

    return {
        "schemes": schemes,
        "count": len(schemes)
    }


@router.post("/coding/compare-ber", response_model=Dict[str, Any])
def compare_coding_ber(config: Dict[str, Any]):
    """
    Compare BER curves for different FEC schemes.

    Params:
    - fec_types: List of FEC type strings
    - snr_min_db: Min SNR
    - snr_max_db: Max SNR
    - num_points: Number of SNR points
    - num_bits: Bits per simulation
    """
    fec_type_strs = config.get("fec_types", ["none", "conv"])
    fec_types = []
    for ft in fec_type_strs:
        try:
            fec_types.append(FECType(ft))
        except ValueError:
            continue

    snr_min = config.get("snr_min_db", 0.0)
    snr_max = config.get("snr_max_db", 15.0)
    num_points = config.get("num_points", 16)
    num_bits = config.get("num_bits", 10000)

    snr_db_range = np.linspace(snr_min, snr_max, num_points)

    results = compare_fec_ber_curves(fec_types, snr_db_range, num_bits)

    return {
        "results": results,
        "config": config
    }


# ============================================================================
# Comm Scenarios CRUD (Organization-scoped)
# ============================================================================

@router.post("/scenarios", response_model=CommScenarioResponse, status_code=status.HTTP_201_CREATED)
def create_comm_scenario(
    scenario: CommScenarioCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new communication scenario."""
    # TODO: Add org permission check via project

    new_scenario = CommScenario(
        **scenario.model_dump(),
        created_by=current_user.id
    )
    db.add(new_scenario)
    db.commit()
    db.refresh(new_scenario)

    return new_scenario


@router.get("/scenarios/{scenario_id}", response_model=CommScenarioResponse)
def get_comm_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get communication scenario by ID."""
    scenario = db.query(CommScenario).filter(CommScenario.id == scenario_id).first()

    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comm scenario {scenario_id} not found"
        )

    # TODO: Add permission check

    return scenario


# ============================================================================
# Demo Endpoints - Pre-configured simulations
# ============================================================================

@router.get("/demos/available", response_model=Dict[str, Any])
def list_available_demos():
    """List all available interactive communications demos."""
    demos = {
        "modulation_ber": {
            "name": "Modulation & BER Analysis",
            "description": "Explore different modulation schemes and their BER performance",
            "endpoint": "/api/v1/communications/modulations"
        },
        "underwater_channel": {
            "name": "Underwater Acoustic Channel",
            "description": "Model frequency-dependent attenuation and multipath",
            "endpoint": "/api/v1/communications/channel/underwater/characteristics"
        },
        "link_budget": {
            "name": "Multi-Domain Link Budget",
            "description": "Calculate link budgets for acoustic, optical, and RF links",
            "endpoint": "/api/v1/communications/link-budget"
        },
        "channel_coding": {
            "name": "Forward Error Correction",
            "description": "Compare coding schemes (RS, Convolutional, LDPC)",
            "endpoint": "/api/v1/communications/coding/compare-ber"
        }
    }

    return {
        "demos": demos,
        "count": len(demos)
    }


@router.post("/demos/acoustic-link", response_model=Dict[str, Any])
def run_acoustic_link_demo(config: Dict[str, Any] = None):
    """
    Run complete acoustic link demo: modulation + channel + link budget.

    Demonstrates end-to-end acoustic communication performance.
    """
    if config is None:
        config = {}

    # Default parameters
    range_m = config.get("range_m", 1000.0)
    frequency_khz = config.get("frequency_khz", 25.0)
    modulation = config.get("modulation", "qpsk")

    # Link budget
    link_params = {
        "range_m": range_m,
        "frequency_khz": frequency_khz,
        "bandwidth_hz": 5000.0,
        "tx_power_db": 180.0
    }
    link_result = compute_link_budget(LinkDomain.ACOUSTIC, link_params)

    # Channel characteristics
    channel_params = UnderwaterChannelParams(
        range_m=range_m,
        frequency_khz=frequency_khz
    )
    channel_chars = get_channel_characteristics(channel_params)

    # Modulation info
    try:
        mod_type = ModulationType(modulation)
        mod_info = get_modulation_info(mod_type)
    except ValueError:
        mod_type = ModulationType.QPSK
        mod_info = get_modulation_info(mod_type)

    # BER curve at achieved SNR
    snr_achieved = link_result.snr_db
    snr_range = np.linspace(max(0, snr_achieved - 10), snr_achieved + 10, 30)
    ber_curve = simulate_ber_curve(mod_type, snr_range, use_theoretical=True)

    return {
        "scenario": {
            "range_m": range_m,
            "frequency_khz": frequency_khz,
            "modulation": modulation
        },
        "link_budget": link_budget_to_dict(link_result),
        "channel": channel_chars,
        "modulation": mod_info,
        "ber_curve": {
            "snr_db": ber_curve.snr_db.tolist(),
            "ber": ber_curve.ber.tolist()
        },
        "summary": {
            "achievable_rate_bps": link_result.capacity_bps,
            "achievable_rate_kbps": link_result.capacity_bps / 1000.0,
            "snr_db": snr_achieved,
            "link_viable": link_result.fade_margin_db > 0
        }
    }
