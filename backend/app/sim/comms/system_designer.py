"""
Automated Communication System Designer

Given mission requirements and constraints, recommends:
- Optimal modulation scheme
- FEC configuration
- MAC protocol
- Link budget analysis
- Expected performance metrics

Performs multi-objective optimization to balance:
- Data rate vs range
- Power consumption vs reliability
- Latency vs throughput
"""
import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

from app.sim.comms.modulation_schemes import ModulationType, get_modulation_info
from app.sim.comms.channel_coding import FECType, get_fec_info
from app.sim.comms.mac_protocols import MACProtocolType, get_mac_protocol_info
from app.sim.comms.link_budget import (
    LinkDomain,
    calculate_acoustic_link_budget,
    AcousticLinkParams
)


class MissionProfile(str, Enum):
    """Mission profile types."""
    SURVEILLANCE = "surveillance"  # Low rate, long duration
    TELEMETRY = "telemetry"  # Moderate rate, reliable
    VIDEO = "video"  # High rate, short range
    COMMAND_CONTROL = "command_control"  # Low latency, critical
    BULK_UPLOAD = "bulk_upload"  # High throughput


@dataclass
class MissionRequirements:
    """Mission requirements specification."""
    # Communication requirements
    min_data_rate_bps: float = 100.0
    max_latency_ms: float = 1000.0
    min_reliability: float = 0.95  # Packet delivery ratio

    # Environment
    range_m: float = 1000.0
    depth_m: float = -50.0
    frequency_khz: float = 25.0

    # Constraints
    max_power_w: float = 10.0
    max_bandwidth_hz: float = 10000.0

    # Mission profile
    profile: MissionProfile = MissionProfile.TELEMETRY


@dataclass
class SystemConfiguration:
    """Recommended system configuration."""
    modulation: ModulationType
    fec: FECType
    mac_protocol: MACProtocolType

    # Performance predictions
    achievable_data_rate_bps: float
    expected_latency_ms: float
    expected_reliability: float
    power_consumption_w: float
    link_margin_db: float

    # Justification
    score: float  # Multi-objective score (0-100)
    rationale: str


def evaluate_configuration(
    modulation: ModulationType,
    fec: FECType,
    mac: MACProtocolType,
    requirements: MissionRequirements
) -> SystemConfiguration:
    """
    Evaluate a specific system configuration against requirements.

    Args:
        modulation: Modulation scheme
        fec: FEC scheme
        mac: MAC protocol
        requirements: Mission requirements

    Returns:
        System configuration with performance predictions
    """
    # Get modulation info
    mod_info = get_modulation_info(modulation)

    # Link budget
    link_params = AcousticLinkParams(
        range_m=requirements.range_m,
        frequency_khz=requirements.frequency_khz,
        bandwidth_hz=requirements.max_bandwidth_hz
    )
    link_budget = calculate_acoustic_link_budget(link_params)

    # SNR from link budget
    snr_db = link_budget.snr_db

    # Estimate BER from SNR (simplified)
    # Use rough approximation: BER ≈ 0.5 * erfc(sqrt(SNR))
    snr_linear = 10.0 ** (snr_db / 10.0)
    ber_uncoded = 0.5 * np.exp(-snr_linear / 2.0)  # Approximation

    # FEC improvement
    fec_info = get_fec_info(fec)
    if fec == FECType.NONE:
        ber_coded = ber_uncoded
        code_rate = 1.0
    elif fec == FECType.CONV:
        # Convolutional code ~3-5 dB gain
        coding_gain_db = 4.0
        snr_effective = snr_db + coding_gain_db
        snr_eff_linear = 10.0 ** (snr_effective / 10.0)
        ber_coded = 0.5 * np.exp(-snr_eff_linear / 2.0)
        code_rate = 0.5
    elif fec == FECType.RS:
        # Reed-Solomon ~2-3 dB gain
        coding_gain_db = 2.5
        snr_effective = snr_db + coding_gain_db
        snr_eff_linear = 10.0 ** (snr_effective / 10.0)
        ber_coded = 0.5 * np.exp(-snr_eff_linear / 2.0)
        code_rate = 0.8
    else:
        ber_coded = ber_uncoded
        code_rate = 1.0

    # Data rate
    # Raw symbol rate limited by bandwidth
    symbol_rate = requirements.max_bandwidth_hz / 2.0  # Nyquist
    bits_per_symbol = mod_info['bits_per_symbol']
    raw_data_rate = symbol_rate * bits_per_symbol * code_rate

    # MAC efficiency
    mac_info = get_mac_protocol_info(mac)
    if mac == MACProtocolType.PURE_ALOHA:
        mac_efficiency = 0.18  # 18% max throughput
        latency_factor = 1.5
    elif mac == MACProtocolType.SLOTTED_ALOHA:
        mac_efficiency = 0.37  # 37% max throughput
        latency_factor = 1.3
    elif mac == MACProtocolType.CSMA_CA:
        mac_efficiency = 0.60  # 60% typical (degraded underwater)
        latency_factor = 2.0  # Higher due to long prop delays
    elif mac == MACProtocolType.TDMA:
        mac_efficiency = 0.90  # 90% efficient
        latency_factor = 1.1
    else:
        mac_efficiency = 0.50
        latency_factor = 1.5

    achievable_data_rate = raw_data_rate * mac_efficiency

    # Latency estimate
    # Propagation delay + transmission delay + MAC overhead
    prop_delay_ms = (requirements.range_m / 1500.0) * 1000.0  # Sound speed
    packet_size_bits = 1000.0  # Assume 1000 bit packets
    tx_delay_ms = (packet_size_bits / achievable_data_rate) * 1000.0 if achievable_data_rate > 0 else 1000.0
    latency_ms = (prop_delay_ms + tx_delay_ms) * latency_factor

    # Reliability (from BER to PER)
    per = 1.0 - (1.0 - ber_coded) ** packet_size_bits
    reliability = 1.0 - per

    # Power consumption (simplified)
    # Higher modulation = more power, FEC = processing power
    modulation_power_w = {
        ModulationType.BPSK: 1.0,
        ModulationType.QPSK: 1.5,
        ModulationType.PSK8: 2.0,
        ModulationType.QAM16: 3.0,
        ModulationType.QAM64: 5.0,
        ModulationType.QAM256: 8.0
    }

    power_w = modulation_power_w.get(modulation, 2.0)
    if fec != FECType.NONE:
        power_w *= 1.2  # FEC processing overhead

    # Link margin
    link_margin_db = link_budget.fade_margin_db

    # Scoring (multi-objective)
    score = 0.0

    # Check hard constraints
    if achievable_data_rate < requirements.min_data_rate_bps:
        score -= 50.0  # Major penalty
    else:
        score += 20.0

    if latency_ms > requirements.max_latency_ms:
        score -= 30.0
    else:
        score += 15.0

    if reliability < requirements.min_reliability:
        score -= 40.0
    else:
        score += 25.0

    if power_w > requirements.max_power_w:
        score -= 20.0
    else:
        score += 10.0

    if link_margin_db > 0:
        score += min(link_margin_db * 2, 30.0)  # Bonus for margin

    # Normalize to 0-100
    score = max(0.0, min(100.0, score + 50.0))

    # Rationale
    rationale_parts = []
    if achievable_data_rate >= requirements.min_data_rate_bps:
        rationale_parts.append(f"✓ Data rate: {achievable_data_rate:.0f} bps meets {requirements.min_data_rate_bps:.0f} bps requirement")
    else:
        rationale_parts.append(f"✗ Data rate: {achievable_data_rate:.0f} bps below {requirements.min_data_rate_bps:.0f} bps requirement")

    if latency_ms <= requirements.max_latency_ms:
        rationale_parts.append(f"✓ Latency: {latency_ms:.1f} ms within {requirements.max_latency_ms:.1f} ms budget")
    else:
        rationale_parts.append(f"✗ Latency: {latency_ms:.1f} ms exceeds {requirements.max_latency_ms:.1f} ms budget")

    if reliability >= requirements.min_reliability:
        rationale_parts.append(f"✓ Reliability: {reliability*100:.1f}% meets {requirements.min_reliability*100:.1f}% requirement")
    else:
        rationale_parts.append(f"✗ Reliability: {reliability*100:.1f}% below {requirements.min_reliability*100:.1f}% requirement")

    rationale_parts.append(f"Link margin: {link_margin_db:.1f} dB")

    rationale = "; ".join(rationale_parts)

    return SystemConfiguration(
        modulation=modulation,
        fec=fec,
        mac_protocol=mac,
        achievable_data_rate_bps=achievable_data_rate,
        expected_latency_ms=latency_ms,
        expected_reliability=reliability,
        power_consumption_w=power_w,
        link_margin_db=link_margin_db,
        score=score,
        rationale=rationale
    )


def design_communication_system(
    requirements: MissionRequirements
) -> Dict[str, Any]:
    """
    Design optimal communication system for given requirements.

    Evaluates all combinations and returns ranked recommendations.

    Args:
        requirements: Mission requirements

    Returns:
        Design recommendations
    """
    # Define search space
    modulations = [
        ModulationType.BPSK,
        ModulationType.QPSK,
        ModulationType.PSK8,
        ModulationType.QAM16
    ]

    fec_schemes = [
        FECType.NONE,
        FECType.CONV,
        FECType.RS
    ]

    mac_protocols = [
        MACProtocolType.PURE_ALOHA,
        MACProtocolType.SLOTTED_ALOHA,
        MACProtocolType.TDMA
    ]

    # Evaluate all combinations
    configurations = []

    for mod in modulations:
        for fec in fec_schemes:
            for mac in mac_protocols:
                config = evaluate_configuration(mod, fec, mac, requirements)
                configurations.append(config)

    # Sort by score
    configurations.sort(key=lambda x: x.score, reverse=True)

    # Top 5 recommendations
    top_configs = configurations[:5]

    # Format results
    recommendations = []
    for i, config in enumerate(top_configs):
        recommendations.append({
            "rank": i + 1,
            "score": float(config.score),
            "configuration": {
                "modulation": config.modulation.value,
                "fec": config.fec.value,
                "mac_protocol": config.mac_protocol.value
            },
            "predicted_performance": {
                "data_rate_bps": float(config.achievable_data_rate_bps),
                "data_rate_kbps": float(config.achievable_data_rate_bps / 1000.0),
                "latency_ms": float(config.expected_latency_ms),
                "reliability_percent": float(config.expected_reliability * 100.0),
                "power_w": float(config.power_consumption_w),
                "link_margin_db": float(config.link_margin_db)
            },
            "rationale": config.rationale
        })

    return {
        "requirements": {
            "min_data_rate_bps": requirements.min_data_rate_bps,
            "max_latency_ms": requirements.max_latency_ms,
            "min_reliability": requirements.min_reliability,
            "range_m": requirements.range_m,
            "profile": requirements.profile.value
        },
        "recommendations": recommendations,
        "num_evaluated": len(configurations)
    }
