"""
Link Budget Calculator for Multi-Domain Communications

Computes link budgets for:
- Underwater acoustic links
- Underwater optical (blue-green laser) links
- RF links (surface buoy to satellite/shore)

Provides SNR, capacity estimates, and fade margins.
"""
import numpy as np
from dataclasses import dataclass
from typing import Optional, Dict, Any
from enum import Enum
from app.sim.comms.underwater_channel import (
    compute_transmission_loss,
    compute_ambient_noise_psd,
    thorp_attenuation_db_per_km
)


class LinkDomain(str, Enum):
    """Communication link domain types."""
    ACOUSTIC = "acoustic"
    OPTICAL = "optical"
    RF = "rf"


@dataclass
class AcousticLinkParams:
    """Parameters for acoustic link budget."""
    tx_power_db: float = 180.0  # Source level in dB re 1 µPa @ 1m
    tx_gain_db: float = 0.0  # Transmit beam gain
    rx_gain_db: float = 0.0  # Receive beam gain
    range_m: float = 1000.0
    frequency_khz: float = 25.0
    frequency_hz: float = None  # Alias for API compatibility (will be converted to kHz)
    bandwidth_hz: float = 5000.0
    wind_speed_ms: float = 5.0
    shipping_level: float = 0.5
    processing_gain_db: float = 0.0  # From coding, spreading, etc.
    depth_m: float = 50.0  # Water depth for API compatibility

    def __post_init__(self):
        """Handle parameter aliases."""
        if self.frequency_hz is not None:
            self.frequency_khz = self.frequency_hz / 1000.0


@dataclass
class OpticalLinkParams:
    """Parameters for underwater optical link budget."""
    tx_power_dbm: float = 30.0  # Transmit power in dBm
    wavelength_nm: float = 520.0  # Green laser
    beam_divergence_mrad: float = 1.0  # Beam divergence
    aperture_diameter_cm: float = 10.0  # Receiver aperture
    range_m: float = 10.0
    turbidity_ntu: float = 1.0  # Nephelometric Turbidity Units
    pointing_error_mrad: float = 0.5
    detector_responsivity: float = 0.5  # A/W
    detector_noise_psd_dbm_hz: float = -160.0  # Noise PSD


@dataclass
class RFLinkParams:
    """Parameters for RF link budget (surface to satellite/shore)."""
    tx_power_dbm: float = 30.0  # Transmit power
    tx_gain_db: float = 10.0  # Antenna gain
    rx_gain_db: float = 25.0  # Receiver antenna gain (e.g., satellite dish)
    frequency_ghz: float = 2.4  # Frequency in GHz
    range_km: float = 500.0  # Distance (e.g., to satellite)
    bandwidth_hz: float = 1e6  # 1 MHz
    system_noise_temp_k: float = 290.0  # System noise temperature
    atmospheric_loss_db: float = 2.0  # Rain, atmospheric absorption


@dataclass
class LinkBudgetResult:
    """Link budget calculation result."""
    domain: LinkDomain

    # Power budget
    tx_power_db: float
    tx_gain_db: float
    path_loss_db: float
    rx_gain_db: float
    rx_signal_power_db: float

    # Noise
    noise_power_db: float
    noise_psd_dbhz: float

    # SNR and capacity
    snr_db: float
    capacity_bps: float

    # Margins
    required_snr_db: float  # For target BER/modulation
    fade_margin_db: float

    # Additional losses
    additional_losses_db: Optional[float] = None

    # Notes
    notes: Optional[str] = None


def calculate_acoustic_link_budget(params: AcousticLinkParams) -> LinkBudgetResult:
    """
    Calculate link budget for underwater acoustic communication.

    Args:
        params: Acoustic link parameters

    Returns:
        Link budget result
    """
    # Transmission loss
    tl_db = compute_transmission_loss(params.range_m, params.frequency_khz)

    # Received signal level
    rx_signal_db = (
        params.tx_power_db +
        params.tx_gain_db +
        params.rx_gain_db -
        tl_db
    )

    # Ambient noise PSD
    noise_psd_dbhz = compute_ambient_noise_psd(
        params.frequency_khz,
        params.wind_speed_ms,
        params.shipping_level
    )

    # Noise power in bandwidth
    noise_power_db = noise_psd_dbhz + 10.0 * np.log10(params.bandwidth_hz)

    # SNR
    snr_db = rx_signal_db - noise_power_db + params.processing_gain_db

    # Shannon capacity (theoretical upper bound)
    snr_linear = 10.0 ** (snr_db / 10.0)
    capacity_bps = params.bandwidth_hz * np.log2(1.0 + snr_linear)

    # Assume required SNR for QPSK with BER=10^-3 is ~10 dB
    required_snr_db = 10.0
    fade_margin_db = snr_db - required_snr_db

    return LinkBudgetResult(
        domain=LinkDomain.ACOUSTIC,
        tx_power_db=params.tx_power_db,
        tx_gain_db=params.tx_gain_db,
        path_loss_db=tl_db,
        rx_gain_db=params.rx_gain_db,
        rx_signal_power_db=rx_signal_db,
        noise_power_db=noise_power_db,
        noise_psd_dbhz=noise_psd_dbhz,
        snr_db=snr_db,
        capacity_bps=capacity_bps,
        required_snr_db=required_snr_db,
        fade_margin_db=fade_margin_db,
        notes=f"Acoustic link at {params.frequency_khz} kHz over {params.range_m} m"
    )


def calculate_optical_link_budget(params: OpticalLinkParams) -> LinkBudgetResult:
    """
    Calculate link budget for underwater optical communication.

    Args:
        params: Optical link parameters

    Returns:
        Link budget result
    """
    # Beam area at receiver (assuming divergence)
    beam_radius_m = params.range_m * (params.beam_divergence_mrad / 1000.0)
    beam_area_m2 = np.pi * beam_radius_m**2

    # Receiver aperture area
    aperture_radius_m = (params.aperture_diameter_cm / 100.0) / 2.0
    aperture_area_m2 = np.pi * aperture_radius_m**2

    # Geometric loss (spreading)
    geometric_loss_db = 10.0 * np.log10(beam_area_m2 / aperture_area_m2)

    # Absorption and scattering loss (Beer-Lambert law)
    # c(λ) = attenuation coefficient ~ 0.05 to 0.5 m^-1 depending on turbidity
    # For turbidity in NTU: c ≈ 0.05 + 0.2 * turbidity
    c_attenuation = 0.05 + 0.2 * params.turbidity_ntu
    absorption_loss_db = 10.0 * np.log10(np.exp(1))**(c_attenuation * params.range_m)

    # Pointing loss (Gaussian approximation)
    # Loss ~ exp(-2*(θ_error/θ_beam)^2)
    pointing_ratio = params.pointing_error_mrad / params.beam_divergence_mrad
    pointing_loss_db = -10.0 * np.log10(np.exp(-2.0 * pointing_ratio**2))

    # Total path loss
    total_path_loss_db = geometric_loss_db + absorption_loss_db + pointing_loss_db

    # Received optical power
    rx_power_dbm = params.tx_power_dbm - total_path_loss_db

    # Convert to electrical power (detector responsivity)
    # P_elec = R * P_opt, where R is responsivity in A/W
    # For power in dBm: P_elec_dbm = P_opt_dbm + 10*log10(R^2 * 50Ω)
    # Simplified: assume conversion loss of 3 dB
    rx_signal_dbm = rx_power_dbm - 3.0

    # Noise power
    noise_psd_dbm_hz = params.detector_noise_psd_dbm_hz
    # Assume bandwidth ~ 100 MHz for high-speed optical link
    bandwidth_hz = 100e6
    noise_power_dbm = noise_psd_dbm_hz + 10.0 * np.log10(bandwidth_hz)

    # SNR
    snr_db = rx_signal_dbm - noise_power_dbm

    # Capacity
    snr_linear = 10.0 ** (snr_db / 10.0)
    capacity_bps = bandwidth_hz * np.log2(1.0 + snr_linear)

    # Required SNR for high-rate modulation (e.g., 16-QAM)
    required_snr_db = 15.0
    fade_margin_db = snr_db - required_snr_db

    return LinkBudgetResult(
        domain=LinkDomain.OPTICAL,
        tx_power_db=params.tx_power_dbm,
        tx_gain_db=0.0,  # No antenna gain concept for optical
        path_loss_db=total_path_loss_db,
        rx_gain_db=0.0,
        rx_signal_power_db=rx_signal_dbm,
        noise_power_db=noise_power_dbm,
        noise_psd_dbhz=noise_psd_dbm_hz,
        snr_db=snr_db,
        capacity_bps=capacity_bps,
        required_snr_db=required_snr_db,
        fade_margin_db=fade_margin_db,
        additional_losses_db=pointing_loss_db,
        notes=f"Optical link at {params.wavelength_nm} nm over {params.range_m} m, turbidity={params.turbidity_ntu} NTU"
    )


def calculate_rf_link_budget(params: RFLinkParams) -> LinkBudgetResult:
    """
    Calculate link budget for RF communication (surface to satellite/shore).

    Args:
        params: RF link parameters

    Returns:
        Link budget result
    """
    # Free-space path loss (Friis equation)
    # FSPL = 20*log10(d) + 20*log10(f) + 20*log10(4π/c)
    wavelength_m = 3e8 / (params.frequency_ghz * 1e9)
    fspl_db = 20.0 * np.log10(params.range_km * 1000.0) + 20.0 * np.log10(params.frequency_ghz * 1e9) - 147.55

    # Total path loss
    total_path_loss_db = fspl_db + params.atmospheric_loss_db

    # Received signal power
    rx_signal_dbm = (
        params.tx_power_dbm +
        params.tx_gain_db +
        params.rx_gain_db -
        total_path_loss_db
    )

    # Noise power
    # N = k * T * B, where k = Boltzmann constant = 1.38e-23 J/K
    k_boltzmann_dbm_hz_k = -198.6  # 10*log10(k) in dBm/Hz/K
    noise_psd_dbm_hz = k_boltzmann_dbm_hz_k + 10.0 * np.log10(params.system_noise_temp_k)
    noise_power_dbm = noise_psd_dbm_hz + 10.0 * np.log10(params.bandwidth_hz)

    # SNR
    snr_db = rx_signal_dbm - noise_power_dbm

    # Capacity
    snr_linear = 10.0 ** (snr_db / 10.0)
    capacity_bps = params.bandwidth_hz * np.log2(1.0 + snr_linear)

    # Required SNR (depends on modulation/coding, assume QPSK with FEC needs ~5 dB)
    required_snr_db = 5.0
    fade_margin_db = snr_db - required_snr_db

    return LinkBudgetResult(
        domain=LinkDomain.RF,
        tx_power_db=params.tx_power_dbm,
        tx_gain_db=params.tx_gain_db,
        path_loss_db=total_path_loss_db,
        rx_gain_db=params.rx_gain_db,
        rx_signal_power_db=rx_signal_dbm,
        noise_power_db=noise_power_dbm,
        noise_psd_dbhz=noise_psd_dbm_hz,
        snr_db=snr_db,
        capacity_bps=capacity_bps,
        required_snr_db=required_snr_db,
        fade_margin_db=fade_margin_db,
        additional_losses_db=params.atmospheric_loss_db,
        notes=f"RF link at {params.frequency_ghz} GHz over {params.range_km} km"
    )


def compute_link_budget(
    domain: LinkDomain,
    params_dict: Dict[str, Any]
) -> LinkBudgetResult:
    """
    Compute link budget for any domain based on parameters dictionary.

    Args:
        domain: Link domain type
        params_dict: Dictionary of parameters

    Returns:
        Link budget result
    """
    if domain == LinkDomain.ACOUSTIC:
        params = AcousticLinkParams(**params_dict)
        return calculate_acoustic_link_budget(params)

    elif domain == LinkDomain.OPTICAL:
        params = OpticalLinkParams(**params_dict)
        return calculate_optical_link_budget(params)

    elif domain == LinkDomain.RF:
        params = RFLinkParams(**params_dict)
        return calculate_rf_link_budget(params)

    else:
        raise ValueError(f"Unsupported domain: {domain}")


def link_budget_to_dict(result: LinkBudgetResult) -> Dict[str, Any]:
    """
    Convert link budget result to dictionary for API response.

    Args:
        result: Link budget result

    Returns:
        Dictionary representation
    """
    return {
        "domain": result.domain.value,
        "tx_power_db": float(result.tx_power_db),
        "tx_gain_db": float(result.tx_gain_db),
        "path_loss_db": float(result.path_loss_db),
        "rx_gain_db": float(result.rx_gain_db),
        "rx_signal_power_db": float(result.rx_signal_power_db),
        "noise_power_db": float(result.noise_power_db),
        "noise_psd_dbhz": float(result.noise_psd_dbhz),
        "snr_db": float(result.snr_db),
        "capacity_bps": float(result.capacity_bps),
        "capacity_kbps": float(result.capacity_bps / 1000.0),
        "capacity_mbps": float(result.capacity_bps / 1e6),
        "required_snr_db": float(result.required_snr_db),
        "fade_margin_db": float(result.fade_margin_db),
        "additional_losses_db": float(result.additional_losses_db) if result.additional_losses_db else None,
        "link_viable": bool(result.fade_margin_db > 0),
        "notes": result.notes
    }
