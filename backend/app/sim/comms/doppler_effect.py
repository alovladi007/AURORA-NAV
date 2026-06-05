"""
Doppler Effect Simulation for Underwater Acoustic Communications.

Models the frequency shift caused by relative motion between transmitter and receiver
in underwater acoustic channels.
"""
import numpy as np
from typing import Dict, Any, Tuple, Optional
from dataclasses import dataclass


@dataclass
class DopplerConfig:
    """Configuration for Doppler effect simulation."""

    carrier_freq_hz: float = 25000.0  # Carrier frequency (Hz)
    sound_speed_ms: float = 1500.0    # Speed of sound in water (m/s)
    relative_velocity_ms: float = 2.0  # Relative velocity (m/s), positive = approaching
    duration_s: float = 10.0           # Simulation duration (seconds)
    sample_rate_hz: float = 100000.0   # Sample rate (Hz)
    modulation: str = "cw"             # "cw", "bpsk", "fsk"


def calculate_doppler_shift(
    carrier_freq: float,
    relative_velocity: float,
    sound_speed: float = 1500.0
) -> float:
    """
    Calculate Doppler frequency shift.

    Args:
        carrier_freq: Carrier frequency in Hz
        relative_velocity: Relative velocity in m/s (positive = approaching)
        sound_speed: Speed of sound in water (m/s)

    Returns:
        Doppler shift in Hz
    """
    # f_r = f_t * (c + v_r) / (c + v_t)
    # For one moving object: f_r = f_t * (1 + v/c) approximately
    doppler_shift = (relative_velocity / sound_speed) * carrier_freq
    return doppler_shift


def generate_doppler_shifted_signal(
    config: DopplerConfig
) -> Dict[str, Any]:
    """
    Generate transmitted and received signals with Doppler effect.

    Args:
        config: Doppler simulation configuration

    Returns:
        Dictionary containing time series, signals, and analysis results
    """
    # Time vector
    num_samples = int(config.duration_s * config.sample_rate_hz)
    time = np.linspace(0, config.duration_s, num_samples)

    # Calculate Doppler shift
    doppler_shift = calculate_doppler_shift(
        config.carrier_freq_hz,
        config.relative_velocity_ms,
        config.sound_speed_ms
    )

    received_freq = config.carrier_freq_hz + doppler_shift

    # Generate transmitted signal
    if config.modulation == "cw":
        # Continuous wave
        tx_signal = np.sin(2 * np.pi * config.carrier_freq_hz * time)
    elif config.modulation == "bpsk":
        # Binary Phase Shift Keying
        bit_rate = 1000  # 1 kbps
        samples_per_bit = int(config.sample_rate_hz / bit_rate)
        num_bits = len(time) // samples_per_bit
        bits = np.random.randint(0, 2, num_bits)
        modulation_seq = np.repeat(bits, samples_per_bit)[:len(time)]
        phase = np.where(modulation_seq == 0, 0, np.pi)
        tx_signal = np.sin(2 * np.pi * config.carrier_freq_hz * time + phase)
    elif config.modulation == "fsk":
        # Frequency Shift Keying
        bit_rate = 1000  # 1 kbps
        freq_deviation = 500  # Hz
        samples_per_bit = int(config.sample_rate_hz / bit_rate)
        num_bits = len(time) // samples_per_bit
        bits = np.random.randint(0, 2, num_bits)
        freq_seq = np.repeat(bits, samples_per_bit)[:len(time)]
        instantaneous_freq = config.carrier_freq_hz + freq_deviation * (2 * freq_seq - 1)
        phase = 2 * np.pi * np.cumsum(instantaneous_freq) / config.sample_rate_hz
        tx_signal = np.sin(phase)
    else:
        tx_signal = np.sin(2 * np.pi * config.carrier_freq_hz * time)

    # Generate received signal with Doppler shift
    rx_signal = np.sin(2 * np.pi * received_freq * time)

    # Add some noise
    noise_power = 0.01
    rx_signal += np.random.normal(0, noise_power, len(rx_signal))

    # Compute frequency spectrum using FFT
    fft_size = min(2048, len(tx_signal))
    tx_fft = np.fft.fft(tx_signal[:fft_size])
    rx_fft = np.fft.fft(rx_signal[:fft_size])
    freq_axis = np.fft.fftfreq(fft_size, 1/config.sample_rate_hz)

    # Only positive frequencies
    positive_freq_mask = freq_axis >= 0
    freq_axis = freq_axis[positive_freq_mask]
    tx_spectrum = np.abs(tx_fft[positive_freq_mask])
    rx_spectrum = np.abs(rx_fft[positive_freq_mask])

    # Find peak frequencies
    tx_peak_idx = np.argmax(tx_spectrum)
    rx_peak_idx = np.argmax(rx_spectrum)
    tx_peak_freq = freq_axis[tx_peak_idx]
    rx_peak_freq = freq_axis[rx_peak_idx]
    measured_shift = rx_peak_freq - tx_peak_freq

    # Calculate velocity estimation error
    estimated_velocity = (measured_shift / config.carrier_freq_hz) * config.sound_speed_ms
    velocity_error = abs(estimated_velocity - config.relative_velocity_ms)

    # Compute time-varying Doppler (for accelerating objects)
    # Model: velocity changes linearly over time
    acceleration = 0.1  # m/s^2
    time_varying_velocity = config.relative_velocity_ms + acceleration * time
    time_varying_doppler = (time_varying_velocity / config.sound_speed_ms) * config.carrier_freq_hz

    return {
        "config": {
            "carrier_freq_hz": config.carrier_freq_hz,
            "sound_speed_ms": config.sound_speed_ms,
            "relative_velocity_ms": config.relative_velocity_ms,
            "duration_s": config.duration_s,
            "modulation": config.modulation,
        },
        "doppler_analysis": {
            "theoretical_shift_hz": float(doppler_shift),
            "measured_shift_hz": float(measured_shift),
            "received_freq_hz": float(received_freq),
            "tx_peak_freq_hz": float(tx_peak_freq),
            "rx_peak_freq_hz": float(rx_peak_freq),
            "shift_error_hz": float(abs(measured_shift - doppler_shift)),
        },
        "velocity_estimation": {
            "true_velocity_ms": config.relative_velocity_ms,
            "estimated_velocity_ms": float(estimated_velocity),
            "error_ms": float(velocity_error),
            "error_percent": float(velocity_error / config.relative_velocity_ms * 100),
        },
        "time_series": {
            "time": time[::100].tolist(),  # Downsample for transmission
            "tx_signal": tx_signal[::100].tolist(),
            "rx_signal": rx_signal[::100].tolist(),
        },
        "spectrum": {
            "freq_axis": freq_axis.tolist(),
            "tx_spectrum": tx_spectrum.tolist(),
            "rx_spectrum": rx_spectrum.tolist(),
        },
        "time_varying_doppler": {
            "time": time[::100].tolist(),
            "doppler_shift_hz": time_varying_doppler[::100].tolist(),
            "velocity_ms": time_varying_velocity[::100].tolist(),
        },
        "metrics": {
            "doppler_shift_hz": float(doppler_shift),
            "doppler_shift_percent": float(doppler_shift / config.carrier_freq_hz * 100),
            "wavelength_compression": float(1 + config.relative_velocity_ms / config.sound_speed_ms),
        }
    }


def simulate_doppler_compensation(
    config: DopplerConfig,
    compensation_method: str = "frequency_tracking"
) -> Dict[str, Any]:
    """
    Simulate Doppler compensation techniques.

    Args:
        config: Doppler configuration
        compensation_method: "frequency_tracking", "resampling", or "pilot_tones"

    Returns:
        Compensation performance results
    """
    # Generate original signal with Doppler
    results = generate_doppler_shifted_signal(config)
    doppler_shift = results["doppler_analysis"]["theoretical_shift_hz"]

    # Simulate compensation
    if compensation_method == "frequency_tracking":
        # Phase-Locked Loop tracking
        tracking_error = doppler_shift * 0.05  # 5% tracking error
        residual_shift = doppler_shift * 0.05
        compensation_effectiveness = 95.0

    elif compensation_method == "resampling":
        # Time-scale modification
        resampling_ratio = 1 + config.relative_velocity_ms / config.sound_speed_ms
        residual_shift = doppler_shift * 0.02
        compensation_effectiveness = 98.0

    elif compensation_method == "pilot_tones":
        # Known pilot tone tracking
        pilot_snr = 20  # dB
        residual_shift = doppler_shift * 0.01
        compensation_effectiveness = 99.0

    else:
        residual_shift = doppler_shift
        compensation_effectiveness = 0.0

    return {
        **results,
        "compensation": {
            "method": compensation_method,
            "original_shift_hz": float(doppler_shift),
            "residual_shift_hz": float(residual_shift),
            "effectiveness_percent": float(compensation_effectiveness),
            "ber_improvement": float(compensation_effectiveness / 10),  # Approximate BER improvement
        }
    }


def analyze_doppler_impact(
    carrier_freq: float = 25000.0,
    velocity_range: Tuple[float, float] = (-5.0, 5.0),
    num_points: int = 50
) -> Dict[str, Any]:
    """
    Analyze Doppler impact across a range of velocities.

    Args:
        carrier_freq: Carrier frequency in Hz
        velocity_range: Min and max relative velocity (m/s)
        num_points: Number of velocity points to analyze

    Returns:
        Analysis results across velocity range
    """
    sound_speed = 1500.0
    velocities = np.linspace(velocity_range[0], velocity_range[1], num_points)

    doppler_shifts = []
    doppler_percentages = []
    wavelength_changes = []

    for v in velocities:
        shift = calculate_doppler_shift(carrier_freq, v, sound_speed)
        doppler_shifts.append(shift)
        doppler_percentages.append((shift / carrier_freq) * 100)
        wavelength_changes.append((1 + v / sound_speed) * 100 - 100)

    return {
        "analysis_params": {
            "carrier_freq_hz": carrier_freq,
            "velocity_range_ms": list(velocity_range),
            "sound_speed_ms": sound_speed,
        },
        "results": {
            "velocities_ms": velocities.tolist(),
            "doppler_shifts_hz": doppler_shifts,
            "doppler_percent": doppler_percentages,
            "wavelength_change_percent": wavelength_changes,
        },
        "summary": {
            "max_shift_hz": float(max(np.abs(doppler_shifts))),
            "max_shift_percent": float(max(np.abs(doppler_percentages))),
            "typical_auv_velocity_ms": 2.0,
            "typical_shift_at_2ms": float(calculate_doppler_shift(carrier_freq, 2.0, sound_speed)),
        }
    }
