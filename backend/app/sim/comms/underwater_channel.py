"""
Underwater Acoustic Channel Model

Implements realistic underwater acoustic propagation with:
- Frequency-dependent attenuation (Thorp's formula)
- Multipath with delay spread
- Ambient noise (shipping, wind, thermal)
- Doppler effects from relative motion

Based on standard underwater acoustics models.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict, Any
import scipy.signal


@dataclass
class UnderwaterChannelParams:
    """Parameters for underwater acoustic channel."""
    range_m: float = 1000.0  # Distance between transmitter and receiver
    depth_m: float = 50.0  # Water depth
    frequency_khz: float = 25.0  # Center frequency in kHz

    # Multipath parameters
    num_paths: int = 3  # Number of multipath components
    delay_spread_ms: float = 5.0  # RMS delay spread

    # Environmental parameters
    temperature_c: float = 15.0  # Water temperature
    salinity_ppt: float = 35.0  # Salinity in parts per thousand
    ph: float = 8.0  # pH level

    # Noise parameters
    wind_speed_ms: float = 5.0  # Wind speed in m/s
    shipping_level: float = 0.5  # Shipping activity level (0-1)

    # Motion parameters
    relative_velocity_ms: float = 0.0  # Relative velocity (positive = approaching)


@dataclass
class ChannelImpulseResponse:
    """Channel impulse response representation."""
    time_s: NDArray[np.float64]  # Time vector
    amplitude: NDArray[np.complex128]  # Complex amplitude
    delays_s: NDArray[np.float64]  # Path delays
    path_gains: NDArray[np.complex128]  # Complex path gains


@dataclass
class ChannelOutput:
    """Output of channel simulation."""
    rx_signal: NDArray[np.complex128]  # Received signal
    tx_signal: NDArray[np.complex128]  # Transmitted signal (for reference)
    impulse_response: ChannelImpulseResponse
    transmission_loss_db: float
    noise_power_dbhz: float
    snr_db: float


def thorp_attenuation_db_per_km(frequency_khz: float) -> float:
    """
    Compute frequency-dependent attenuation using Thorp's formula.

    Args:
        frequency_khz: Frequency in kHz

    Returns:
        Attenuation in dB/km
    """
    f = frequency_khz
    f2 = f * f

    # Thorp's empirical formula
    # α(f) = (0.11 f²)/(1 + f²) + (44 f²)/(4100 + f²) + 2.75×10⁻⁴ f² + 0.003
    alpha = (
        (0.11 * f2) / (1.0 + f2) +
        (44.0 * f2) / (4100.0 + f2) +
        2.75e-4 * f2 +
        0.003
    )

    return alpha


def compute_transmission_loss(
    range_m: float,
    frequency_khz: float,
    spreading_factor: float = 1.5
) -> float:
    """
    Compute total transmission loss.

    TL = spreading_loss + absorption_loss

    Args:
        range_m: Distance in meters
        frequency_khz: Frequency in kHz
        spreading_factor: Spreading factor (1=cylindrical, 2=spherical, 1.5=practical)

    Returns:
        Transmission loss in dB
    """
    range_km = range_m / 1000.0

    # Spreading loss
    spreading_loss_db = spreading_factor * 10.0 * np.log10(range_m)

    # Absorption loss
    attenuation_db_per_km = thorp_attenuation_db_per_km(frequency_khz)
    absorption_loss_db = attenuation_db_per_km * range_km

    total_loss_db = spreading_loss_db + absorption_loss_db

    return total_loss_db


def compute_ambient_noise_psd(
    frequency_khz: float,
    wind_speed_ms: float = 5.0,
    shipping_level: float = 0.5
) -> float:
    """
    Compute ambient noise power spectral density.

    Based on Wenz curves with contributions from:
    - Turbulence (low freq)
    - Shipping (mid freq)
    - Wind/waves (high freq)
    - Thermal noise (very high freq)

    Args:
        frequency_khz: Frequency in kHz
        wind_speed_ms: Wind speed in m/s
        shipping_level: Shipping activity (0-1)

    Returns:
        Noise PSD in dB re 1 µPa²/Hz
    """
    f = frequency_khz

    # Convert to log frequency
    log_f = np.log10(f)

    # Turbulence noise (very low frequencies)
    N_turb = 17.0 - 30.0 * log_f

    # Shipping noise (centered around 0.1-10 kHz)
    N_ship = 40.0 + 20.0 * (shipping_level - 0.5) + 26.0 * log_f - 60.0 * (log_f + 0.03)**2

    # Wind-driven noise
    N_wind = 50.0 + 7.5 * np.sqrt(wind_speed_ms) + 20.0 * log_f - 40.0 * (log_f + 0.4)**2

    # Thermal noise (very high frequencies)
    N_thermal = -15.0 + 20.0 * log_f

    # Combine noise sources (power sum)
    N_total_linear = (
        10.0**(N_turb/10.0) +
        10.0**(N_ship/10.0) +
        10.0**(N_wind/10.0) +
        10.0**(N_thermal/10.0)
    )

    N_total_db = 10.0 * np.log10(N_total_linear)

    return N_total_db


def generate_multipath_channel(
    params: UnderwaterChannelParams,
    sample_rate_hz: float = 48000.0
) -> ChannelImpulseResponse:
    """
    Generate multipath channel impulse response.

    Args:
        params: Channel parameters
        sample_rate_hz: Sampling rate

    Returns:
        Channel impulse response
    """
    # Direct path delay
    c_sound = 1500.0  # Sound speed in m/s (approximate)
    delay_direct = params.range_m / c_sound

    # Generate multipath delays
    num_paths = params.num_paths
    delays_s = np.zeros(num_paths)
    delays_s[0] = delay_direct  # Direct path

    # Additional paths with exponentially distributed delays
    rng = np.random.RandomState(42)
    for i in range(1, num_paths):
        extra_delay = rng.exponential(params.delay_spread_ms / 1000.0)
        delays_s[i] = delay_direct + extra_delay

    # Path gains with Rayleigh fading
    path_gains = np.zeros(num_paths, dtype=np.complex128)

    # Direct path: deterministic attenuation
    tl_db = compute_transmission_loss(params.range_m, params.frequency_khz)
    path_gains[0] = 10.0 ** (-tl_db / 20.0)

    # Reflected/scattered paths: weaker and phase-shifted
    for i in range(1, num_paths):
        # Additional loss for reflected paths
        extra_loss_db = 3.0 + 10.0 * np.log10(i)
        magnitude = 10.0 ** (-(tl_db + extra_loss_db) / 20.0)

        # Random phase
        phase = rng.uniform(0, 2*np.pi)
        path_gains[i] = magnitude * np.exp(1j * phase)

    # Normalize so direct path is reference
    # path_gains = path_gains / np.abs(path_gains[0])

    # Create discrete-time impulse response
    max_delay = np.max(delays_s)
    duration_s = max_delay + 0.01  # Add 10 ms buffer
    num_samples = int(duration_s * sample_rate_hz)

    time_s = np.arange(num_samples) / sample_rate_hz
    h = np.zeros(num_samples, dtype=np.complex128)

    # Place impulses at appropriate delays
    for delay, gain in zip(delays_s, path_gains):
        sample_idx = int(delay * sample_rate_hz)
        if sample_idx < num_samples:
            h[sample_idx] += gain

    return ChannelImpulseResponse(
        time_s=time_s,
        amplitude=h,
        delays_s=delays_s,
        path_gains=path_gains
    )


def apply_doppler_shift(
    signal: NDArray[np.complex128],
    sample_rate_hz: float,
    carrier_freq_hz: float,
    relative_velocity_ms: float,
    c_sound: float = 1500.0
) -> NDArray[np.complex128]:
    """
    Apply Doppler shift to signal.

    Args:
        signal: Complex baseband signal
        sample_rate_hz: Sample rate
        carrier_freq_hz: Carrier frequency
        relative_velocity_ms: Relative velocity (positive = approaching)
        c_sound: Speed of sound in m/s

    Returns:
        Doppler-shifted signal
    """
    # Doppler shift: Δf = f₀ × (v/c)
    doppler_shift_hz = carrier_freq_hz * (relative_velocity_ms / c_sound)

    # Apply frequency shift
    t = np.arange(len(signal)) / sample_rate_hz
    phase_shift = 2.0 * np.pi * doppler_shift_hz * t
    shifted_signal = signal * np.exp(1j * phase_shift)

    return shifted_signal


def simulate_underwater_channel(
    tx_signal: NDArray[np.complex128],
    sample_rate_hz: float,
    params: UnderwaterChannelParams
) -> ChannelOutput:
    """
    Simulate signal propagation through underwater acoustic channel.

    Args:
        tx_signal: Transmitted complex baseband signal
        sample_rate_hz: Sample rate in Hz
        params: Channel parameters

    Returns:
        Channel output with received signal and characteristics
    """
    # Generate channel impulse response
    cir = generate_multipath_channel(params, sample_rate_hz)

    # Convolve signal with channel
    rx_signal_no_noise = scipy.signal.convolve(tx_signal, cir.amplitude, mode='same')

    # Apply Doppler shift if there's relative motion
    if params.relative_velocity_ms != 0.0:
        carrier_freq_hz = params.frequency_khz * 1000.0
        rx_signal_no_noise = apply_doppler_shift(
            rx_signal_no_noise,
            sample_rate_hz,
            carrier_freq_hz,
            params.relative_velocity_ms
        )

    # Compute signal power
    signal_power = np.mean(np.abs(rx_signal_no_noise)**2)
    signal_power_db = 10.0 * np.log10(signal_power + 1e-12)

    # Compute noise power
    noise_psd_dbhz = compute_ambient_noise_psd(
        params.frequency_khz,
        params.wind_speed_ms,
        params.shipping_level
    )

    # Add AWGN based on ambient noise
    # Noise power = PSD × Bandwidth
    # For simplicity, use sample_rate_hz as effective bandwidth
    noise_power_db = noise_psd_dbhz + 10.0 * np.log10(sample_rate_hz)
    noise_power_linear = 10.0 ** (noise_power_db / 10.0)
    noise_std = np.sqrt(noise_power_linear / 2.0)  # Per I/Q component

    rng = np.random.RandomState(42)
    noise = (rng.normal(0, noise_std, len(tx_signal)) +
             1j * rng.normal(0, noise_std, len(tx_signal)))

    rx_signal = rx_signal_no_noise + noise

    # Compute SNR
    snr_db = signal_power_db - noise_power_db

    # Transmission loss
    tl_db = compute_transmission_loss(params.range_m, params.frequency_khz)

    return ChannelOutput(
        rx_signal=rx_signal,
        tx_signal=tx_signal,
        impulse_response=cir,
        transmission_loss_db=tl_db,
        noise_power_dbhz=noise_psd_dbhz,
        snr_db=snr_db
    )


def get_channel_characteristics(params: UnderwaterChannelParams) -> Dict[str, Any]:
    """
    Compute channel characteristics without running full simulation.

    Args:
        params: Channel parameters

    Returns:
        Dictionary of channel metrics
    """
    tl_db = compute_transmission_loss(params.range_m, params.frequency_khz)
    noise_psd = compute_ambient_noise_psd(
        params.frequency_khz,
        params.wind_speed_ms,
        params.shipping_level
    )
    attenuation_per_km = thorp_attenuation_db_per_km(params.frequency_khz)

    # Coherence bandwidth (approximate from delay spread)
    coherence_bw_hz = 1.0 / (2.0 * np.pi * params.delay_spread_ms / 1000.0)

    # Doppler spread (if there's motion)
    c_sound = 1500.0
    doppler_spread_hz = (params.frequency_khz * 1000.0) * (params.relative_velocity_ms / c_sound)

    return {
        "transmission_loss_db": float(tl_db),
        "attenuation_db_per_km": float(attenuation_per_km),
        "ambient_noise_psd_dbhz": float(noise_psd),
        "delay_spread_ms": params.delay_spread_ms,
        "coherence_bandwidth_hz": float(coherence_bw_hz),
        "num_paths": params.num_paths,
        "doppler_spread_hz": float(doppler_spread_hz),
        "frequency_khz": params.frequency_khz,
        "range_m": params.range_m,
        "depth_m": params.depth_m
    }
