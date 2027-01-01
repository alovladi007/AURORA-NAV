"""
Communications API endpoints for interactive demos and simulation.

Provides endpoints for:
- Modulation & BER analysis
- Underwater channel simulation
- Link budget calculation
- Channel coding demos
- Comm scenarios management
"""
from typing import Any, Dict, List, Literal, Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from scipy.signal import welch
from sqlalchemy.orm import Session

from app.core.permissions import check_org_permission, require_org_engineer
from app.core.security import get_current_user, get_optional_user
from app.db.session import get_db
from app.models.comm_scenario import CommScenario
from app.models.project import Project
from app.models.user import User
from app.schemas.comm_scenario import CommScenarioCreate, CommScenarioResponse, CommScenarioUpdate
from app.sim.comms.channel_coding import (
    ConvCodeConfig,
    FECType,
    conv_decode_viterbi,
    conv_encode,
    get_fec_info,
)
from app.sim.comms.link_budget import (
    AcousticLinkParams,
    LinkBudgetResult,
    LinkDomain,
    OpticalLinkParams,
    RFLinkParams,
    compute_link_budget,
    link_budget_to_dict,
)
from app.sim.comms.mac_protocols import (
    MACConfig,
    MACProtocolType,
    compare_mac_protocols,
    get_mac_protocol_info,
    simulate_mac_protocol,
)

# Import simulation modules
from app.sim.comms.modulation_schemes import (
    ModulationType,
    generate_eye_diagram_data,
    get_constellation_points,
    get_modulation_info,
    simulate_ber_curve,
)
from app.sim.comms.ofdm_acoustic_modem import (
    OFDMParams,
    generate_pilot_pattern,
    get_ofdm_info,
    ofdm_modulate,
)
from app.sim.comms.rf_relay_buoy import (
    BuoyConfig,
    RFRelayBuoy,
    end_to_end_latency_breakdown,
)
from app.sim.comms.spectrum_sensing import generate_test_signal
from app.sim.comms.underwater_channel import (
    UnderwaterChannelParams,
    get_channel_characteristics,
    thorp_attenuation_db_per_km,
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

class _DemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


# Bounds keep the logarithmic calculators finite and reject cross-domain units.
_BUDGET_LIMITS = {
    "tx_power_db": (0, 240),
    "tx_power_dbm": (-100, 100),
    "tx_gain_db": (-100, 100),
    "rx_gain_db": (-100, 100),
    "range_m": (1, 100000),
    "range_km": (0.001, 100000),
    "frequency_khz": (0.01, 1000),
    "frequency_ghz": (0.001, 1000),
    "bandwidth_hz": (1, 1e10),
    "wind_speed_ms": (0, 100),
    "shipping_level": (0, 1),
    "processing_gain_db": (0, 100),
    "beam_divergence_mrad": (0.01, 1000),
    "aperture_diameter_cm": (0.01, 1000),
    "turbidity_ntu": (0, 1000),
    "pointing_error_mrad": (0, 1000),
    "detector_noise_psd_dbm_hz": (-300, 0),
    "system_noise_temp_k": (1, 1e5),
    "atmospheric_loss_db": (0, 100),
}


@router.get("/link-budget/defaults/{domain}", response_model=Dict[str, Any])
def get_link_budget_defaults(domain: LinkDomain):
    """Only return parameters used by the selected model."""
    params = {
        LinkDomain.ACOUSTIC: AcousticLinkParams,
        LinkDomain.OPTICAL: OpticalLinkParams,
        LinkDomain.RF: RFLinkParams,
    }[domain]()
    return {name: value for name, value in vars(params).items() if name in _BUDGET_LIMITS}


_OPTICAL_BANDWIDTH_HZ = 100e6
_OPTICAL_CONVERSION_DB = 3.0


def _optical_budget(p: OpticalLinkParams) -> LinkBudgetResult:
    # The legacy optical calculator exponentiates log10(e) and allows a receiver
    # larger than the beam to collect more power than was emitted.
    radius_ratio = p.range_m * p.beam_divergence_mrad / (5 * p.aperture_diameter_cm)
    geometric = 20 * np.log10(max(1.0, radius_ratio))
    absorption = 10 * np.log10(np.e) * (0.05 + 0.2 * p.turbidity_ntu) * p.range_m
    pointing = 20 * np.log10(np.e) * (p.pointing_error_mrad / p.beam_divergence_mrad) ** 2
    loss = geometric + absorption + pointing
    received = p.tx_power_dbm - loss - _OPTICAL_CONVERSION_DB
    bandwidth = _OPTICAL_BANDWIDTH_HZ
    noise = p.detector_noise_psd_dbm_hz + 10 * np.log10(bandwidth)
    snr = received - noise
    return LinkBudgetResult(
        domain=LinkDomain.OPTICAL,
        tx_power_db=p.tx_power_dbm,
        tx_gain_db=0,
        rx_gain_db=0,
        path_loss_db=loss,
        rx_signal_power_db=received,
        noise_power_db=noise,
        noise_psd_dbhz=p.detector_noise_psd_dbm_hz,
        snr_db=snr,
        capacity_bps=bandwidth * np.log1p(10 ** (snr / 10)) / np.log(2),
        required_snr_db=15,
        fade_margin_db=snr - 15,
        additional_losses_db=pointing,
        notes=f"Optical model over {p.range_m:g} m at {p.turbidity_ntu:g} NTU.",
    )


@router.post("/link-budget/{domain}", response_model=Dict[str, Any])
def calculate_link_budget(domain: LinkDomain, params: Dict[str, Any]):
    """Compute a domain-specific illustrative link budget in its native units."""
    settings = get_link_budget_defaults(domain)
    if domain == LinkDomain.ACOUSTIC and "frequency_hz" in params:
        hz = params.pop("frequency_hz")
        if "frequency_khz" in params or type(hz) not in (float, int) or not 10 <= hz <= 1e6:
            raise HTTPException(422, "Supply one valid acoustic frequency in Hz or kHz")
        params["frequency_khz"] = hz / 1000
    for key, value in params.items():
        if key not in settings:
            raise HTTPException(422, f"Unsupported {domain.value} parameter: {key}")
        low, high = _BUDGET_LIMITS[key]
        if domain == LinkDomain.OPTICAL and key == "range_m":
            low, high = 0.01, 1000
        if type(value) not in (int, float) or not low <= value <= high:
            raise HTTPException(422, f"{key} must be between {low} and {high}")
        settings[key] = float(value)
    if domain == LinkDomain.OPTICAL:
        result = _optical_budget(OpticalLinkParams(**settings))
    else:
        result = compute_link_budget(domain, settings)
    response = link_budget_to_dict(result)
    if result.additional_losses_db is not None:
        response["additional_losses_db"] = float(result.additional_losses_db)
    return {
        **response,
        "params": settings,
        "bandwidth_hz": settings.get("bandwidth_hz", _OPTICAL_BANDWIDTH_HZ),
        "conversion_loss_db": _OPTICAL_CONVERSION_DB if domain == LinkDomain.OPTICAL else 0.0,
    }


# ============================================================================
# Channel coding exercises
# ============================================================================


class _CodingRequest(_DemoRequest):
    fec_types: list[Literal["none", "repetition", "hamming", "conv"]] = Field(
        default=["none", "conv"], min_length=1, max_length=4
    )
    num_bits: int = Field(default=256, ge=1, le=10000)
    flip_probability: float | None = Field(default=None, ge=0, le=1)
    snr_min_db: float = Field(default=0, ge=-20, le=60)
    snr_max_db: float = Field(default=15, ge=-20, le=60)
    num_points: int = Field(default=8, ge=1, le=32)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)


@router.get("/coding/schemes", response_model=Dict[str, Any])
def list_coding_schemes():
    schemes = {
        "none": get_fec_info(FECType.NONE),
        "conv": get_fec_info(FECType.CONV),
        "hamming": {"type": "hamming", "name": "Hamming (7,4)", "code_rate": 4 / 7},
        "repetition": {"type": "repetition", "name": "Repetition (3)", "code_rate": 1 / 3},
    }
    return {"schemes": schemes, "count": len(schemes)}


def _encode(bits: np.ndarray, scheme: str) -> np.ndarray:
    if scheme == "conv":
        return conv_encode(bits, ConvCodeConfig())
    if scheme == "repetition":
        return np.repeat(bits, 3)
    if scheme == "hamming":
        a, b, c, d = np.pad(bits, (0, -len(bits) % 4)).reshape(-1, 4).T
        return np.column_stack((a ^ b ^ d, a ^ c ^ d, a, b ^ c ^ d, b, c, d)).ravel()
    return bits


def _decode(bits: np.ndarray, scheme: str) -> np.ndarray:
    if scheme == "conv":
        return conv_decode_viterbi(bits, ConvCodeConfig())
    if scheme == "repetition":
        return (bits.reshape(-1, 3).sum(axis=1) >= 2).astype(np.uint8)
    if scheme == "hamming":
        words = bits.reshape(-1, 7).copy()
        p, q, a, r, b, c, d = words.T
        # Positions 1, 2 and 4 check the corresponding bits of the position number.
        position = (p ^ a ^ b ^ d) + 2 * (q ^ a ^ c ^ d) + 4 * (r ^ b ^ c ^ d)
        rows = np.flatnonzero(position)
        words[rows, position[rows] - 1] ^= 1
        return words[:, [2, 4, 5, 6]].ravel()
    return bits


@router.post("/coding/compare-ber", response_model=Dict[str, Any])
def compare_coding_ber(config: _CodingRequest):
    """Compare exact payload errors on a bit-flip trial or a BPSK SNR sweep."""
    trial = config.flip_probability is not None
    if len(set(config.fec_types)) != len(config.fec_types):
        raise HTTPException(422, "Choose distinct coding schemes")
    if trial and config.model_fields_set & {"snr_min_db", "snr_max_db", "num_points"}:
        raise HTTPException(422, "Choose either bit flips or an SNR sweep")
    if not trial and config.snr_min_db > config.snr_max_db:
        raise HTTPException(422, "Minimum SNR exceeds maximum")
    points = 1 if trial else config.num_points
    # The legacy Viterbi implementation copies survivor paths at each step.
    if "conv" in config.fec_types and (config.num_bits > 1024 or config.num_bits * points > 8192):
        raise HTTPException(422, "Convolutional trials allow 1024 bits and 8192 bit-points")
    rng = np.random.default_rng(config.seed)
    payload = rng.integers(0, 2, config.num_bits, dtype=np.uint8)
    encoded = {key: _encode(payload, key) for key in config.fec_types}
    snrs = [] if trial else np.linspace(config.snr_min_db, config.snr_max_db, points).tolist()
    results = {
        key: {
            "snr_db": snrs,
            "uncoded_ber": [],
            "coded_ber": [],
            "channel_errors": [],
            "decoded_errors": [],
            "encoded_bits": len(bits),
            "code_rate": len(payload) / len(bits),
            "coding_gain_db": None,
        }
        for key, bits in encoded.items()
    }
    # Common random draws pair the comparisons. BPSK hard decisions flip
    # under unit Gaussian noise below -sqrt(signal power / noise variance).
    size = max(map(len, encoded.values()))
    draws = rng.random(size) if trial else rng.standard_normal(size)
    for point in range(points):
        mask = draws < config.flip_probability if trial else draws < -(10 ** (snrs[point] / 20))
        baseline = float(mask[: len(payload)].mean())
        for key, bits in encoded.items():
            errors = mask[: len(bits)]
            recovered = _decode(bits ^ errors, key)[: len(payload)]
            count = int(np.count_nonzero(payload != recovered))
            result = results[key]
            result["channel_errors"].append(int(errors.sum()))
            result["decoded_errors"].append(count)
            result["coded_ber"].append(count / len(payload))
            result["uncoded_ber"].append(baseline)
    return {
        "results": results,
        "config": config.model_dump(
            exclude={"snr_min_db", "snr_max_db", "num_points"} if trial else {"flip_probability"}
        ),
        "channel": "binary_symmetric" if trial else "bpsk_awgn",
    }


# ============================================================================
# Comm Scenarios CRUD (Organization-scoped)
# ============================================================================

def _verify_project_access(db: Session, user: User, project_id: int) -> Project:
    """Verify user has access to project and return project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )
    # Check organization permission
    check_org_permission(db, user, project.organization_id)
    return project


def _verify_scenario_access(db: Session, user: User, scenario_id: int) -> CommScenario:
    """Verify user has access to scenario via its project/organization."""
    scenario = db.query(CommScenario).filter(CommScenario.id == scenario_id).first()
    if not scenario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comm scenario {scenario_id} not found"
        )
    # Verify access through project
    _verify_project_access(db, user, scenario.project_id)
    return scenario


@router.post("/scenarios", response_model=CommScenarioResponse, status_code=status.HTTP_201_CREATED)
def create_comm_scenario(
    scenario: CommScenarioCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new communication scenario."""
    # Verify project access and require at least engineer role
    project = _verify_project_access(db, current_user, scenario.project_id)
    require_org_engineer(db, current_user, project.organization_id)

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
    # Verify access through project/organization
    scenario = _verify_scenario_access(db, current_user, scenario_id)
    return scenario


@router.put("/scenarios/{scenario_id}", response_model=CommScenarioResponse)
def update_comm_scenario(
    scenario_id: int,
    scenario_update: CommScenarioUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a communication scenario."""
    # Verify access and get scenario
    scenario = _verify_scenario_access(db, current_user, scenario_id)

    # Require engineer role for updates
    project = db.query(Project).filter(Project.id == scenario.project_id).first()
    require_org_engineer(db, current_user, project.organization_id)

    # Update fields
    update_data = scenario_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(scenario, field, value)

    db.commit()
    db.refresh(scenario)
    return scenario


@router.delete("/scenarios/{scenario_id}", response_model=Dict[str, str])
def delete_comm_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a communication scenario."""
    # Verify access and get scenario
    scenario = _verify_scenario_access(db, current_user, scenario_id)

    # Require engineer role for deletion
    project = db.query(Project).filter(Project.id == scenario.project_id).first()
    require_org_engineer(db, current_user, project.organization_id)

    db.delete(scenario)
    db.commit()

    return {"message": f"Comm scenario {scenario_id} deleted successfully"}


@router.get("/scenarios", response_model=List[CommScenarioResponse])
def list_comm_scenarios(
    project_id: int,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List communication scenarios for a project."""
    # Verify project access
    _verify_project_access(db, current_user, project_id)

    scenarios = (
        db.query(CommScenario)
        .filter(CommScenario.project_id == project_id)
        .offset(skip)
        .limit(limit)
        .all()
    )
    return scenarios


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
            "description": "Compare repetition, Hamming and convolutional payload errors",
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

# ============================================================================
# OFDM Acoustic Modem (Phase 5)
# ============================================================================

class _OFDMRequest(_DemoRequest):
    fft_size: int = Field(
        default=512,
        ge=32,
        le=1024,
        multiple_of=32,
        validation_alias=AliasChoices("fft_size", "num_subcarriers"),
    )
    cp_length: int | None = Field(
        default=None,
        ge=1,
        le=512,
        validation_alias=AliasChoices("cp_length", "cyclic_prefix_length"),
    )
    modulation: Literal["bpsk", "qpsk", "8psk", "16qam", "64qam", "256qam"] = "qpsk"
    frequency_khz: float = Field(default=25, ge=1, le=100)
    range_m: float = Field(default=1000, ge=1, le=10000)
    num_bits: int | None = Field(default=None, ge=1, le=32768)
    num_symbols: int | None = Field(default=None, ge=1, le=128)
    snr_db: float | None = Field(default=None, ge=-20, le=60)
    doppler_hz: float = Field(default=0, ge=-200, le=200)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)


def _ofdm_params(config: _OFDMRequest):
    cp = config.cp_length or config.fft_size // 4
    if cp > config.fft_size:
        raise HTTPException(422, "Prefix length exceeds FFT size")
    active = config.fft_size * 25 // 32
    return OFDMParams(
        fft_size=config.fft_size,
        cp_length=cp,
        num_data_subcarriers=active,
        num_pilot_subcarriers=round(active / 8),
        modulation=ModulationType(config.modulation),
        center_frequency_khz=config.frequency_khz,
    )


@router.get("/ofdm/info", response_model=Dict[str, Any])
def get_ofdm_configuration_info(
    fft_size: int = Query(512, ge=32, le=1024, multiple_of=32),
    modulation: ModulationType = ModulationType.QPSK,
    cp_length: int | None = Query(None, ge=1, le=512),
):
    config = _OFDMRequest(fft_size=fft_size, modulation=modulation.value, cp_length=cp_length)
    return get_ofdm_info(_ofdm_params(config))


@router.post("/ofdm/simulate", response_model=Dict[str, Any])
def simulate_ofdm_link(config: _OFDMRequest):
    """Seeded complex baseband data symbols with AWGN and a residual frequency offset."""
    params = _ofdm_params(config)
    info = get_ofdm_info(params)
    bits_per_point = info["bits_per_symbol"]
    bits_per_block = bits_per_point * info["num_data_carrying"]
    if config.num_symbols is not None and config.num_bits is not None:
        raise HTTPException(422, "Specify either num_bits or num_symbols")
    count = config.num_symbols * bits_per_block if config.num_symbols else config.num_bits or 1000
    if count > 32768 or count > 256 * bits_per_block:
        raise HTTPException(422, "Maximum frame is 32768 bits and 256 symbols")
    rng = np.random.default_rng(config.seed)
    payload = rng.integers(0, 2, count, dtype=np.uint8)
    size, cp = params.fft_size, params.cp_length
    frame = ofdm_modulate(payload, params)
    # The modem places its active bins in the middle of an unshifted FFT.
    # Translate them to complex baseband, keeping the prefix phase consistent.
    tx = frame.data_symbols.reshape(-1, size + cp) * (-1.0) ** np.arange(-cp, size)
    power = np.abs(tx) ** 2
    papr = 10 * np.log10(power.max(axis=1) / power.mean(axis=1))

    budget = compute_link_budget(
        LinkDomain.ACOUSTIC,
        {
            "range_m": config.range_m,
            "frequency_khz": config.frequency_khz,
            "bandwidth_hz": params.sample_rate_hz,
        },
    )
    snr = float(budget.snr_db) if config.snr_db is None else config.snr_db
    phase = 2 * np.pi * config.doppler_hz * np.arange(tx.size) / params.sample_rate_hz
    signal = tx * np.exp(1j * phase.reshape(tx.shape))
    noise_std = np.sqrt(power.mean() / (2 * 10 ** (snr / 10)))
    noise = noise_std * (rng.normal(size=tx.shape) + 1j * rng.normal(size=tx.shape))
    received = signal + noise
    spectrum = np.fft.fftshift(np.fft.fft(received[:, cp:]), axes=1)
    bins = (np.abs(spectrum) ** 2).mean(axis=0)
    active = params.num_data_subcarriers
    offset = (size - active) // 2
    pilots = generate_pilot_pattern(params) + offset
    carriers = np.setdiff1d(np.arange(offset, offset + active), pilots)
    gains = spectrum[:, pilots].mean(axis=1) / params.pilot_value
    if np.any(np.abs(gains) < 1e-12):
        raise HTTPException(422, "Pilot estimate too small for equalization")
    points = (spectrum[:, carriers] / gains[:, None]).ravel()
    points = points[: (count + bits_per_point - 1) // bits_per_point]
    constellation = get_constellation_points(params.modulation)
    reference = constellation.i_values + 1j * constellation.q_values
    nearest = np.abs(points[:, None] - reference).argmin(axis=1)
    shifts = np.arange(bits_per_point - 1, -1, -1)
    recovered = ((nearest[:, None] >> shifts) & 1).ravel()[:count]
    errors = int(np.count_nonzero(payload != recovered))
    preview = points[:512]
    rate = info["theoretical_data_rate_bps"]
    return {
        "ber": errors / count,
        "bit_errors": errors,
        "total_bits": count,
        "data_rate_bps": rate,
        "data_rate_kbps": rate / 1000,
        "spectral_efficiency": rate / info["total_bandwidth_hz"],
        "snr_db": snr,
        "snr_source": "link_budget" if config.snr_db is None else "configured",
        "measured_snr_db": float(10 * np.log10(power.mean() / np.mean(np.abs(noise) ** 2))),
        "transmission_loss_db": float(budget.path_loss_db),
        "doppler_hz": config.doppler_hz,
        "seed": config.seed,
        "ofdm_params": {**info, "num_symbols": len(tx)},
        "channel_params": {"range_m": config.range_m, "frequency_khz": config.frequency_khz},
        "constellation": {
            "real": preview.real.tolist(),
            "imag": preview.imag.tolist(),
            "bins": (np.resize(carriers, len(preview)) - size // 2).tolist(),
        },
        "waveform": {"real": tx[0].real.tolist(), "imag": tx[0].imag.tolist()},
        "spectrum": {
            "frequency_hz": (
                (np.arange(size) - size // 2) * info["subcarrier_spacing_hz"]
            ).tolist(),
            "relative_power_db": (10 * np.log10(bins / bins.max())).tolist(),
        },
        "papr_db": papr.tolist(),
        "pilot_gain": np.abs(gains).tolist(),
    }


# ============================================================================
# MAC Protocols (Phase 5)
# ============================================================================

@router.get("/mac/protocols", response_model=Dict[str, Any])
def list_mac_protocols():
    """List available MAC protocols with info."""
    protocols = {}

    for protocol_type in MACProtocolType:
        protocols[protocol_type.value] = get_mac_protocol_info(protocol_type)

    return {
        "protocols": protocols,
        "count": len(protocols)
    }


@router.post("/mac/simulate", response_model=Dict[str, Any])
def simulate_mac(config: Dict[str, Any]):
    """
    Simulate MAC protocol.

    Body params:
    - protocol: MAC protocol type (pure_aloha, slotted_aloha, csma_ca, tdma)
    - num_nodes: Number of nodes (default: 5)
    - simulation_duration_s: Duration (default: 100)
    - packet_generation_rate_hz: Packets per second per node (default: 0.1)
    """
    protocol_str = config.get("protocol", "pure_aloha")

    try:
        protocol = MACProtocolType(protocol_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid protocol: {protocol_str}"
        )

    mac_config = MACConfig(
        protocol_type=protocol,
        num_nodes=config.get("num_nodes", 5),
        simulation_duration_s=config.get("simulation_duration_s", 100.0),
        packet_generation_rate_hz=config.get("packet_generation_rate_hz", 0.1)
    )

    result = simulate_mac_protocol(mac_config)

    return {
        "protocol": result.protocol_type.value,
        "total_packets_generated": result.total_packets_generated,
        "total_packets_successful": result.total_packets_successful,
        "total_collisions": result.total_collisions,
        "throughput_bps": result.throughput_bps,
        "throughput_kbps": result.throughput_bps / 1000.0,
        "average_delay_s": result.average_delay_s,
        "average_delay_ms": result.average_delay_s * 1000.0,
        "collision_probability": result.collision_probability,
        "channel_utilization": result.channel_utilization,
        "packet_delivery_ratio": result.packet_delivery_ratio,
        "detailed_stats": result.detailed_stats
    }


@router.post("/mac/compare", response_model=Dict[str, Any])
def compare_macs(config: Dict[str, Any]):
    """
    Compare multiple MAC protocols.

    Body params:
    - protocols: List of protocol names
    - num_nodes: Number of nodes
    - simulation_duration_s: Duration
    """
    protocol_strs = config.get("protocols", ["pure_aloha", "slotted_aloha", "csma_ca", "tdma"])

    protocols = []
    for p in protocol_strs:
        try:
            protocols.append(MACProtocolType(p))
        except ValueError:
            continue

    base_config = MACConfig(
        protocol_type=MACProtocolType.PURE_ALOHA,  # Will be overridden
        num_nodes=config.get("num_nodes", 5),
        simulation_duration_s=config.get("simulation_duration_s", 100.0),
        packet_generation_rate_hz=config.get("packet_generation_rate_hz", 0.1)
    )

    results = compare_mac_protocols(protocols, base_config)

    # Convert to serializable format
    output = {}
    for protocol_name, result in results.items():
        output[protocol_name] = {
            "throughput_bps": result.throughput_bps,
            "throughput_kbps": result.throughput_bps / 1000.0,
            "average_delay_ms": result.average_delay_s * 1000.0,
            "collision_probability": result.collision_probability,
            "packet_delivery_ratio": result.packet_delivery_ratio,
            "channel_utilization": result.channel_utilization
        }

    return {
        "results": output,
        "config": config
    }


# ============================================================================
# Spectrum Sensing (Phase 5)
# ============================================================================

class _SpectrumRequest(_DemoRequest):
    signal_type: Literal["noise", "tone", "qpsk"] = "tone"
    duration_s: float = Field(default=1.0, ge=0.1, le=2)
    sample_rate_hz: float = Field(default=48000, ge=8000, le=96000, multiple_of=1000)
    carrier_freq_hz: float = Field(default=10000, ge=0)
    snr_db: float = Field(default=10, ge=-20, le=60)
    fft_size: Literal[256, 512, 1024, 2048, 4096] = 1024
    detection_threshold_db: float = Field(default=10, ge=0, le=60)


@router.post("/spectrum/sense", response_model=Dict[str, Any])
def perform_spectrum_sensing(config: _SpectrumRequest):
    """Welch density for generated complex samples. There is no calibrated receiver."""
    if config.signal_type == "noise":
        if config.model_fields_set & {"snr_db", "carrier_freq_hz"}:
            raise HTTPException(422, "Noise-only trials have no carrier or signal SNR")
    elif config.carrier_freq_hz >= config.sample_rate_hz / 2:
        raise HTTPException(422, "Carrier must be below half the sample rate")
    if int(config.duration_s * config.sample_rate_hz) < config.fft_size:
        raise HTTPException(422, "Choose a longer sample record or smaller FFT")
    signal = generate_test_signal(
        config.signal_type,
        config.duration_s,
        config.sample_rate_hz,
        config.carrier_freq_hz,
        config.snr_db,
    )
    # Use the same total-power reference across generator types and sample rates.
    signal /= np.sqrt(np.mean(np.abs(signal) ** 2))
    frequencies, density = welch(
        signal,
        fs=config.sample_rate_hz,
        nperseg=config.fft_size,
        return_onesided=False,
        detrend=False,
        scaling="density",
    )
    frequencies = np.fft.fftshift(frequencies)
    power = 10 * np.log10(np.maximum(np.fft.fftshift(density), np.finfo(float).tiny))
    floor = float(np.percentile(power, 10))
    threshold = floor + config.detection_threshold_db
    occupied = power > threshold
    # Pairs are inclusive bin centers. Count bins, not intervals, for occupancy.
    boundaries = np.flatnonzero(np.diff(np.r_[False, occupied, False]))
    bands = [
        [float(frequencies[a]), float(frequencies[b - 1])] for a, b in boundaries.reshape(-1, 2)
    ]
    return {
        "energy_detection": {
            "frequencies_hz": frequencies.tolist(),
            "power_spectrum_db": power.tolist(),
            "noise_floor_db": floor,
            "threshold_db": threshold,
            "detected_bands": bands,
            "num_occupied_bands": len(bands),
            "bin_width_hz": config.sample_rate_hz / config.fft_size,
            "occupied_bins": int(occupied.sum()),
            "occupancy_pct": float(100 * occupied.mean()),
            "peak_bin_hz": float(frequencies[np.argmax(power)]),
        },
        "summary": {"spectrum_occupied": bool(occupied.any()), "samples": len(signal), "seed": 42},
    }


# ============================================================================
# Relay buoy timing
# ============================================================================


class _RelayRequest(_DemoRequest):
    acoustic_range_m: float = Field(default=1000, ge=1, le=10000)
    rf_range_km: float = Field(default=500, ge=0.001, le=100000)
    acoustic_data_rate_bps: float = Field(default=1000, ge=1, le=1e6)
    rf_data_rate_bps: float = Field(default=1e6, ge=1, le=1e9)
    processing_delay_ms: float = Field(default=10, ge=0, le=10000)


class _TrafficRequest(_RelayRequest):
    duration_s: float = Field(default=100, ge=1, le=300)
    uplink_packet_rate_hz: float = Field(default=0.5, ge=0, le=5)
    downlink_packet_rate_hz: float = Field(default=0.2, ge=0, le=5)


@router.post("/relay-buoy/latency-breakdown", response_model=Dict[str, Any])
def get_relay_latency_breakdown(config: _RelayRequest):
    """One idealized 1000-byte path with serialization and propagation on each link."""
    params = BuoyConfig(**config.model_dump())
    return {
        **end_to_end_latency_breakdown(params),
        "packet_size_bytes": 1000,
        "params": config.model_dump(),
    }


@router.post("/relay-buoy/simulate", response_model=Dict[str, Any])
def simulate_relay_buoy(config: _TrafficRequest):
    """Simplified queue dispatch counts, independent of the analytical path timing."""
    params = BuoyConfig(**config.model_dump(include=set(_RelayRequest.model_fields)))
    result = RFRelayBuoy(params).simulate_traffic(
        duration_s=config.duration_s,
        uplink_packet_rate_hz=config.uplink_packet_rate_hz,
        downlink_packet_rate_hz=config.downlink_packet_rate_hz,
    )
    offered = result["packets_received"] + result["packets_dropped"]
    result.update(
        packets_offered=offered,
        packet_delivery_ratio=result["packets_transmitted"] / offered if offered else None,
        packet_drop_ratio=result["packets_dropped"] / offered if offered else None,
        note="The 10 ms queue model counts dispatches, with no in-flight serialization blocking, "
        "propagation or packet corruption. Delivery ratio is dispatched / offered.",
    )
    for direction in ("uplink", "downlink"):
        if not result["throughput"][f"{direction}_bps"]:
            result["latency"][f"{direction}_avg_ms"] = None
            result["latency"][f"{direction}_max_ms"] = None
    if not result["packets_transmitted"]:
        result["latency"]["total_avg_ms"] = None
    return result


@router.post("/modulation/simulate", response_model=Dict[str, Any])
def simulate_modulation_ber(
    config: Dict[str, Any],
    current_user: Optional[User] = Depends(get_optional_user)
):
    """
    Simulate modulation with constellation diagram and BER analysis.

    Body params:
    - modulation_type: BPSK, QPSK, PSK8, QAM16, QAM64, QAM256
    - snr_db: Signal-to-noise ratio
    - num_symbols: Number of symbols to generate
    """
    mod_type_str = config.get("modulation_type", "QPSK")
    snr_db = config.get("snr_db", 10.0)
    num_symbols = config.get("num_symbols", 1000)

    try:
        mod_type = ModulationType(mod_type_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid modulation type: {mod_type_str}"
        )

    # Get modulation info
    mod_info = get_modulation_info(mod_type)

    # Generate constellation
    constellation_data = get_constellation_points(mod_type)
    # Convert to complex array for simulation
    constellation = constellation_data.i_values + 1j * constellation_data.q_values

    # Generate random symbols
    rng = np.random.RandomState(42)
    symbol_indices = rng.randint(0, len(constellation), num_symbols)
    tx_symbols = constellation[symbol_indices]

    # Add AWGN noise
    snr_linear = 10.0 ** (snr_db / 10.0)
    noise_power = 1.0 / snr_linear
    noise = np.sqrt(noise_power / 2.0) * (
        rng.randn(num_symbols) + 1j * rng.randn(num_symbols)
    )
    rx_symbols = tx_symbols + noise

    # Demodulate (nearest neighbor)
    rx_symbol_indices = np.zeros(num_symbols, dtype=int)
    for i, rx_sym in enumerate(rx_symbols):
        distances = np.abs(constellation - rx_sym)
        rx_symbol_indices[i] = np.argmin(distances)

    # Compute BER
    # Simplified: assume Gray coding, count symbol errors
    symbol_errors = np.sum(symbol_indices != rx_symbol_indices)
    ber = symbol_errors * mod_info['bits_per_symbol'] / (num_symbols * mod_info['bits_per_symbol'])

    # Theoretical BER curve
    ber_curve = simulate_ber_curve(mod_type, snr_db_values=np.linspace(-5, 30, 50))

    # Find error symbols
    error_mask = symbol_indices != rx_symbol_indices
    error_symbols = rx_symbols[error_mask]

    # Eye diagram data
    eye_data = generate_eye_diagram_data(mod_type, snr_db=snr_db, num_symbols=min(100, num_symbols))

    return {
        "modulation_type": mod_type.value,
        "modulation_info": mod_info,
        "snr_db": snr_db,
        "num_symbols": num_symbols,
        "ber": float(ber),
        "theoretical_ber": float(ber_curve.ber[np.argmin(np.abs(ber_curve.snr_db - snr_db))]),
        "tx_symbols_real": tx_symbols.real.tolist(),
        "tx_symbols_imag": tx_symbols.imag.tolist(),
        "rx_symbols_real": rx_symbols.real.tolist(),
        "rx_symbols_imag": rx_symbols.imag.tolist(),
        "error_symbols_real": error_symbols.real.tolist() if len(error_symbols) > 0 else [],
        "error_symbols_imag": error_symbols.imag.tolist() if len(error_symbols) > 0 else [],
        "ber_curve": {
            "snr_db": ber_curve.snr_db.tolist(),
            "theoretical_ber": ber_curve.ber.tolist()
        },
        "eye_diagram": {
            "time": eye_data['time'],
            "amplitude": eye_data['signal']
        }
    }


# ============================================================================
# Updated Demos List
# ============================================================================

@router.get("/demos/phase5", response_model=Dict[str, Any])
def list_phase5_demos():
    """List Phase 5 advanced communications demos."""
    demos = {
        "ofdm_modem": {
            "name": "OFDM Acoustic Modem",
            "description": "Seeded baseband OFDM with noise and residual frequency offset",
            "endpoint": "/api/v1/communications/ofdm/simulate"
        },
        "mac_protocols": {
            "name": "MAC Protocol Comparison",
            "description": "Compare ALOHA, CSMA/CA, and TDMA performance",
            "endpoint": "/api/v1/communications/mac/compare"
        },
        "spectrum_sensing": {
            "name": "Spectrum Sensing",
            "description": "Welch density and threshold crossings on synthetic signals",
            "endpoint": "/api/v1/communications/spectrum/sense"
        },
        "rf_relay": {
            "name": "RF Relay Buoy",
            "description": "Single-packet propagation, serialization and processing delays",
            "endpoint": "/api/v1/communications/relay-buoy/latency-breakdown"
        }
    }

    return {
        "demos": demos,
        "count": len(demos)
    }


@router.post("/lpi-waveforms", response_model=Dict[str, Any])
def simulate_lpi_waveforms(
    config: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Simulate Low Probability of Intercept (LPI) waveforms.

    Analyzes DSSS, FHSS, and chirp spread spectrum waveforms.
    """
    from app.sim.comms.lpi_waveforms import generate_dsss_signal, generate_fhss_signal

    waveform_type = config.get("waveform_type", "dsss")
    duration = config.get("duration", 1.0)
    sample_rate = config.get("sample_rate", 100000)

    if waveform_type == "dsss":
        results = generate_dsss_signal(
            duration=duration,
            sample_rate=sample_rate,
            spreading_factor=config.get("spreading_factor", 10),
        )
    elif waveform_type == "fhss":
        results = generate_fhss_signal(
            duration=duration,
            sample_rate=sample_rate,
            num_hops=config.get("num_hops", 10),
        )
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown waveform type: {waveform_type}"
        )

    return {
        "waveform_type": waveform_type,
        "duration_s": duration,
        **results
    }


@router.post("/routing", response_model=Dict[str, Any])
def simulate_network_routing(
    config: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Simulate underwater acoustic network routing protocols.

    Compares flooding, geographic routing, and depth-based routing.
    """
    from app.sim.comms.network_routing import simulate_routing_protocol

    num_nodes = config.get("num_nodes", 10)
    network_size = config.get("network_size", 1000)
    protocol = config.get("protocol", "geographic")

    results = simulate_routing_protocol(
        num_nodes=num_nodes,
        network_size=network_size,
        protocol=protocol,
    )

    return {
        "protocol": protocol,
        "num_nodes": num_nodes,
        "network_size_m": network_size,
        **results
    }


@router.post("/doppler", response_model=Dict[str, Any])
def simulate_doppler_effect(
    config: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Simulate Doppler effect in underwater acoustic communications.

    Models frequency shift due to relative motion between transmitter and receiver.
    Includes compensation techniques and velocity estimation.

    Parameters:
    - carrier_freq_hz: Carrier frequency (default: 25000 Hz)
    - relative_velocity_ms: Relative velocity (default: 2.0 m/s)
    - duration_s: Simulation duration (default: 10 seconds)
    - modulation: "cw", "bpsk", or "fsk" (default: "cw")
    - compensation: Optional compensation method ("frequency_tracking", "resampling", "pilot_tones")
    """
    from app.sim.comms.doppler_effect import (
        DopplerConfig,
        generate_doppler_shifted_signal,
        simulate_doppler_compensation,
    )

    # Build configuration
    doppler_config = DopplerConfig(
        carrier_freq_hz=config.get("carrier_freq_hz", 25000.0),
        sound_speed_ms=config.get("sound_speed_ms", 1500.0),
        relative_velocity_ms=config.get("relative_velocity_ms", 2.0),
        duration_s=config.get("duration_s", 10.0),
        sample_rate_hz=config.get("sample_rate_hz", 100000.0),
        modulation=config.get("modulation", "cw"),
    )

    # Check if compensation is requested
    compensation_method = config.get("compensation")

    if compensation_method:
        results = simulate_doppler_compensation(doppler_config, compensation_method)
    else:
        results = generate_doppler_shifted_signal(doppler_config)

    return {
        "simulation_type": "doppler_effect",
        **results
    }
