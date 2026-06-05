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
from typing import Dict, Any, List, Optional
import numpy as np

from app.core.security import get_current_user, get_optional_user
from app.core.permissions import check_org_permission, require_org_engineer
from app.db.session import get_db
from app.models.user import User
from app.models.project import Project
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
from app.sim.comms.ofdm_acoustic_modem import (
    OFDMParams,
    simulate_ofdm_acoustic_link,
    get_ofdm_info
)
from app.sim.comms.mac_protocols import (
    MACProtocolType,
    MACConfig,
    simulate_mac_protocol,
    compare_mac_protocols,
    get_mac_protocol_info
)
from app.sim.comms.spectrum_sensing import (
    SpectrumSensingParams,
    energy_detection,
    spectrum_sensing_report,
    generate_test_signal
)
from app.sim.comms.rf_relay_buoy import (
    BuoyConfig,
    RFRelayBuoy,
    PacketPriority,
    end_to_end_latency_breakdown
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

# ============================================================================
# OFDM Acoustic Modem (Phase 5)
# ============================================================================

@router.get("/ofdm/info", response_model=Dict[str, Any])
def get_ofdm_configuration_info(
    fft_size: int = 512,
    modulation: str = "qpsk"
):
    """
    Get OFDM configuration information.

    Query params:
    - fft_size: FFT size (default: 512)
    - modulation: Modulation type (default: qpsk)
    """
    try:
        mod_type = ModulationType(modulation)
    except ValueError:
        mod_type = ModulationType.QPSK

    params = OFDMParams(fft_size=fft_size, modulation=mod_type)
    info = get_ofdm_info(params)

    return info


@router.post("/ofdm/simulate", response_model=Dict[str, Any])
def simulate_ofdm_link(config: Dict[str, Any]):
    """
    Simulate OFDM acoustic link.

    Body params:
    - num_bits: Number of data bits (default: 1000)
    - range_m: Communication range (default: 1000)
    - frequency_khz: Carrier frequency (default: 25)
    - modulation: Modulation type (default: qpsk)
    - fft_size: FFT size (default: 512)
    """
    num_bits = config.get("num_bits", 1000)
    range_m = config.get("range_m", 1000.0)
    frequency_khz = config.get("frequency_khz", 25.0)
    modulation = config.get("modulation", "qpsk")
    fft_size = config.get("fft_size", 512)

    # Generate random data
    rng = np.random.RandomState(42)
    data_bits = rng.randint(0, 2, num_bits).astype(np.uint8)

    # OFDM parameters
    try:
        mod_type = ModulationType(modulation)
    except ValueError:
        mod_type = ModulationType.QPSK

    ofdm_params = OFDMParams(fft_size=fft_size, modulation=mod_type, center_frequency_khz=frequency_khz)

    # Channel parameters
    channel_params = UnderwaterChannelParams(range_m=range_m, frequency_khz=frequency_khz)

    # Simulate
    result = simulate_ofdm_acoustic_link(data_bits, ofdm_params, channel_params)

    return result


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

@router.post("/spectrum/sense", response_model=Dict[str, Any])
def perform_spectrum_sensing(config: Dict[str, Any]):
    """
    Perform spectrum sensing on generated or provided signal.

    Body params:
    - signal_type: "noise", "tone", "qpsk", "ofdm" (default: tone)
    - duration_s: Signal duration (default: 1.0)
    - sample_rate_hz: Sampling rate (default: 48000)
    - carrier_freq_hz: Carrier frequency (default: 10000)
    - snr_db: SNR for test signal (default: 10)
    """
    signal_type = config.get("signal_type", "tone")
    duration_s = config.get("duration_s", 1.0)
    sample_rate_hz = config.get("sample_rate_hz", 48000.0)
    carrier_freq_hz = config.get("carrier_freq_hz", 10000.0)
    snr_db = config.get("snr_db", 10.0)

    # Generate test signal
    signal = generate_test_signal(
        signal_type=signal_type,
        duration_s=duration_s,
        sample_rate_hz=sample_rate_hz,
        carrier_freq_hz=carrier_freq_hz,
        snr_db=snr_db
    )

    # Spectrum sensing
    params = SpectrumSensingParams(sample_rate_hz=sample_rate_hz)
    report = spectrum_sensing_report(signal, params)

    return report


# ============================================================================
# RF Relay Buoy (Phase 5)
# ============================================================================

@router.post("/relay-buoy/latency-breakdown", response_model=Dict[str, Any])
def get_relay_latency_breakdown(config: Dict[str, Any]):
    """
    Get end-to-end latency breakdown for AUV → Buoy → Shore path.

    Body params:
    - acoustic_range_m: Range to AUV (default: 1000)
    - rf_range_km: Range to satellite (default: 500)
    - acoustic_data_rate_bps: Acoustic link rate (default: 1000)
    - rf_data_rate_bps: RF link rate (default: 1e6)
    """
    buoy_config = BuoyConfig(
        acoustic_range_m=config.get("acoustic_range_m", 1000.0),
        rf_range_km=config.get("rf_range_km", 500.0),
        acoustic_data_rate_bps=config.get("acoustic_data_rate_bps", 1000.0),
        rf_data_rate_bps=config.get("rf_data_rate_bps", 1e6)
    )

    breakdown = end_to_end_latency_breakdown(buoy_config)

    return breakdown


@router.post("/relay-buoy/simulate", response_model=Dict[str, Any])
def simulate_relay_buoy(config: Dict[str, Any]):
    """
    Simulate RF relay buoy traffic.

    Body params:
    - duration_s: Simulation duration (default: 100)
    - uplink_packet_rate_hz: Packet rate from AUV (default: 0.5)
    - downlink_packet_rate_hz: Packet rate from shore (default: 0.2)
    - acoustic_range_m: Range to AUV (default: 1000)
    - rf_range_km: Range to satellite (default: 500)
    """
    buoy_config = BuoyConfig(
        acoustic_range_m=config.get("acoustic_range_m", 1000.0),
        rf_range_km=config.get("rf_range_km", 500.0),
        acoustic_data_rate_bps=config.get("acoustic_data_rate_bps", 1000.0),
        rf_data_rate_bps=config.get("rf_data_rate_bps", 1e6)
    )

    buoy = RFRelayBuoy(buoy_config)

    result = buoy.simulate_traffic(
        duration_s=config.get("duration_s", 100.0),
        uplink_packet_rate_hz=config.get("uplink_packet_rate_hz", 0.5),
        downlink_packet_rate_hz=config.get("downlink_packet_rate_hz", 0.2)
    )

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
            "description": "Simulate OFDM with FFT/IFFT and Doppler compensation",
            "endpoint": "/api/v1/communications/ofdm/simulate"
        },
        "mac_protocols": {
            "name": "MAC Protocol Comparison",
            "description": "Compare ALOHA, CSMA/CA, and TDMA performance",
            "endpoint": "/api/v1/communications/mac/compare"
        },
        "spectrum_sensing": {
            "name": "Spectrum Sensing",
            "description": "Energy detection and cyclostationary feature detection",
            "endpoint": "/api/v1/communications/spectrum/sense"
        },
        "rf_relay": {
            "name": "RF Relay Buoy",
            "description": "End-to-end AUV ↔ Buoy ↔ Satellite latency and throughput",
            "endpoint": "/api/v1/communications/relay-buoy/simulate"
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
