"""
Underwater Acoustic Channel Estimator

Estimates channel impulse response and characterizes channel properties:
- Impulse response estimation from training sequences
- Coherence bandwidth (frequency selectivity)
- Delay spread (time dispersion)
- Doppler spread (time variation)
- Channel state information for adaptive equalization

Supports both pilot-based and blind estimation techniques.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Tuple
from scipy import signal
from scipy.fft import fft, ifft, fftfreq

from app.sim.comms.underwater_channel import UnderwaterChannel, ChannelConfig


@dataclass
class ChannelEstimate:
    """Estimated channel impulse response and characteristics."""
    # Impulse response
    impulse_response: NDArray[np.complex128]  # h(t)
    delays_s: NDArray[np.float64]  # Delay axis

    # Channel characteristics
    delay_spread_s: float  # RMS delay spread
    coherence_bandwidth_hz: float  # 50% correlation bandwidth
    doppler_spread_hz: float  # Maximum Doppler shift
    coherence_time_s: float  # Time over which channel is stable

    # Frequency response
    frequency_response: NDArray[np.complex128]  # H(f)
    frequencies_hz: NDArray[np.float64]

    # Quality metrics
    estimation_snr_db: float
    estimation_method: str
    timestamp: float


@dataclass
class TrainingSequence:
    """Training sequence for channel estimation."""
    sequence_type: str  # "chirp", "pn", "zadoff_chu"
    symbols: NDArray[np.complex128]
    duration_s: float
    bandwidth_hz: float


def generate_training_sequence(
    sequence_type: str = "chirp",
    duration_s: float = 0.1,
    sample_rate_hz: float = 100000.0,
    bandwidth_hz: float = 10000.0
) -> TrainingSequence:
    """
    Generate training sequence for channel estimation.

    Args:
        sequence_type: Type of sequence ("chirp", "pn", "zadoff_chu")
        duration_s: Sequence duration
        sample_rate_hz: Sampling rate
        bandwidth_hz: Signal bandwidth

    Returns:
        Training sequence
    """
    num_samples = int(duration_s * sample_rate_hz)
    t = np.arange(num_samples) / sample_rate_hz

    if sequence_type == "chirp":
        # Linear frequency modulation (LFM) chirp
        f0 = -bandwidth_hz / 2.0
        f1 = bandwidth_hz / 2.0
        chirp_rate = (f1 - f0) / duration_s

        phase = 2.0 * np.pi * (f0 * t + 0.5 * chirp_rate * t**2)
        symbols = np.exp(1j * phase)

    elif sequence_type == "pn":
        # Pseudo-random binary sequence (BPSK modulated)
        num_bits = num_samples // 10  # 10 samples per bit
        pn_bits = 2 * (np.random.randint(0, 2, num_bits)) - 1  # ±1

        # Upsample and pulse shape
        symbols = np.repeat(pn_bits, 10)[:num_samples]
        symbols = symbols.astype(np.complex128)

    elif sequence_type == "zadoff_chu":
        # Zadoff-Chu sequence (constant amplitude, zero autocorrelation)
        N = num_samples
        u = 1  # Root index
        n = np.arange(N)

        phase = np.pi * u * n * (n + 1) / N
        symbols = np.exp(1j * phase)

    else:
        raise ValueError(f"Unknown sequence type: {sequence_type}")

    return TrainingSequence(
        sequence_type=sequence_type,
        symbols=symbols,
        duration_s=duration_s,
        bandwidth_hz=bandwidth_hz
    )


def estimate_channel_ls(
    received_signal: NDArray[np.complex128],
    training_sequence: TrainingSequence,
    sample_rate_hz: float = 100000.0,
    max_delay_s: float = 0.05
) -> ChannelEstimate:
    """
    Estimate channel using Least Squares (LS) method.

    Correlates received signal with known training sequence.

    Args:
        received_signal: Received training sequence
        training_sequence: Known transmitted sequence
        sample_rate_hz: Sampling rate
        max_delay_s: Maximum expected delay spread

    Returns:
        Channel estimate
    """
    # Cross-correlation to estimate impulse response
    correlation = signal.correlate(
        received_signal,
        training_sequence.symbols,
        mode='full',
        method='fft'
    )

    # Normalize
    correlation /= len(training_sequence.symbols)

    # Extract relevant portion (causal impulse response)
    center_idx = len(correlation) // 2
    max_delay_samples = int(max_delay_s * sample_rate_hz)

    impulse_response = correlation[center_idx:center_idx + max_delay_samples]
    delays_s = np.arange(len(impulse_response)) / sample_rate_hz

    # Compute channel characteristics
    characteristics = _compute_channel_characteristics(
        impulse_response,
        delays_s,
        sample_rate_hz
    )

    # Frequency response
    freq_response = fft(impulse_response, n=2048)
    frequencies = fftfreq(2048, 1.0 / sample_rate_hz)

    # Keep positive frequencies
    positive_freq_idx = frequencies >= 0
    freq_response = freq_response[positive_freq_idx]
    frequencies = frequencies[positive_freq_idx]

    # Estimate SNR from signal power
    signal_power = np.mean(np.abs(received_signal)**2)
    noise_power = np.var(received_signal - np.mean(received_signal))
    snr_db = 10.0 * np.log10(signal_power / max(noise_power, 1e-10))

    return ChannelEstimate(
        impulse_response=impulse_response,
        delays_s=delays_s,
        delay_spread_s=characteristics['delay_spread_s'],
        coherence_bandwidth_hz=characteristics['coherence_bandwidth_hz'],
        doppler_spread_hz=0.0,  # Not estimated from single snapshot
        coherence_time_s=characteristics['coherence_time_s'],
        frequency_response=freq_response,
        frequencies_hz=frequencies,
        estimation_snr_db=snr_db,
        estimation_method="least_squares",
        timestamp=0.0
    )


def estimate_channel_mmse(
    received_signal: NDArray[np.complex128],
    training_sequence: TrainingSequence,
    sample_rate_hz: float = 100000.0,
    noise_variance: float = 0.01,
    max_delay_s: float = 0.05
) -> ChannelEstimate:
    """
    Estimate channel using Minimum Mean Square Error (MMSE) method.

    Incorporates noise statistics for better performance in low SNR.

    Args:
        received_signal: Received training sequence
        training_sequence: Known transmitted sequence
        sample_rate_hz: Sampling rate
        noise_variance: Noise variance estimate
        max_delay_s: Maximum expected delay spread

    Returns:
        Channel estimate
    """
    # Start with LS estimate
    ls_estimate = estimate_channel_ls(
        received_signal,
        training_sequence,
        sample_rate_hz,
        max_delay_s
    )

    # Apply Wiener filter for noise reduction
    # H_mmse = H_ls * (|H_ls|^2 / (|H_ls|^2 + noise_variance))
    signal_power = np.abs(ls_estimate.impulse_response)**2
    wiener_gain = signal_power / (signal_power + noise_variance)

    impulse_response_mmse = ls_estimate.impulse_response * wiener_gain

    # Recompute characteristics
    characteristics = _compute_channel_characteristics(
        impulse_response_mmse,
        ls_estimate.delays_s,
        sample_rate_hz
    )

    # Frequency response
    freq_response = fft(impulse_response_mmse, n=2048)
    frequencies = fftfreq(2048, 1.0 / sample_rate_hz)

    positive_freq_idx = frequencies >= 0
    freq_response = freq_response[positive_freq_idx]
    frequencies = frequencies[positive_freq_idx]

    return ChannelEstimate(
        impulse_response=impulse_response_mmse,
        delays_s=ls_estimate.delays_s,
        delay_spread_s=characteristics['delay_spread_s'],
        coherence_bandwidth_hz=characteristics['coherence_bandwidth_hz'],
        doppler_spread_hz=0.0,
        coherence_time_s=characteristics['coherence_time_s'],
        frequency_response=freq_response,
        frequencies_hz=frequencies,
        estimation_snr_db=ls_estimate.estimation_snr_db,
        estimation_method="mmse",
        timestamp=0.0
    )


def _compute_channel_characteristics(
    impulse_response: NDArray[np.complex128],
    delays_s: NDArray[np.float64],
    sample_rate_hz: float
) -> Dict[str, float]:
    """
    Compute channel characteristics from impulse response.

    Args:
        impulse_response: Channel impulse response
        delays_s: Delay axis
        sample_rate_hz: Sampling rate

    Returns:
        Dictionary of channel characteristics
    """
    # Power delay profile
    power_delay_profile = np.abs(impulse_response)**2
    power_delay_profile /= np.sum(power_delay_profile)  # Normalize

    # Mean delay
    mean_delay = np.sum(delays_s * power_delay_profile)

    # RMS delay spread
    delay_spread = np.sqrt(
        np.sum((delays_s - mean_delay)**2 * power_delay_profile)
    )

    # Coherence bandwidth (50% correlation)
    # Bc ≈ 1 / (5 * τ_rms)
    coherence_bandwidth = 1.0 / (5.0 * max(delay_spread, 1e-6))

    # Coherence time (assume typical underwater Doppler)
    # Tc ≈ 1 / (2 * f_d)
    # Assume f_d ~ 10 Hz for underwater channel
    coherence_time = 1.0 / (2.0 * 10.0)  # ~50 ms

    return {
        'delay_spread_s': delay_spread,
        'coherence_bandwidth_hz': coherence_bandwidth,
        'coherence_time_s': coherence_time
    }


def estimate_doppler_spread(
    channel_estimates: List[ChannelEstimate],
    time_separation_s: float
) -> float:
    """
    Estimate Doppler spread from multiple channel snapshots.

    Args:
        channel_estimates: List of channel estimates at different times
        time_separation_s: Time between snapshots

    Returns:
        Doppler spread in Hz
    """
    if len(channel_estimates) < 2:
        return 0.0

    # Compute correlation between successive estimates
    correlations = []

    for i in range(len(channel_estimates) - 1):
        h1 = channel_estimates[i].impulse_response
        h2 = channel_estimates[i + 1].impulse_response

        # Align lengths
        min_len = min(len(h1), len(h2))
        h1 = h1[:min_len]
        h2 = h2[:min_len]

        # Normalized correlation
        corr = np.abs(np.sum(h1 * np.conj(h2))) / np.sqrt(
            np.sum(np.abs(h1)**2) * np.sum(np.abs(h2)**2)
        )
        correlations.append(corr)

    # Average correlation
    avg_correlation = np.mean(correlations)

    # Doppler spread from correlation time
    # ρ(Δt) ≈ exp(-π * f_d * Δt)
    # f_d ≈ -ln(ρ) / (π * Δt)
    if avg_correlation > 0:
        doppler_spread = -np.log(avg_correlation) / (np.pi * time_separation_s)
    else:
        doppler_spread = 0.0

    return max(doppler_spread, 0.0)


def simulate_channel_estimation(
    channel_config: ChannelConfig,
    training_sequence_type: str = "chirp",
    snr_db: float = 20.0,
    estimation_method: str = "ls"
) -> Dict[str, Any]:
    """
    Simulate complete channel estimation process.

    Args:
        channel_config: Underwater channel configuration
        training_sequence_type: Type of training sequence
        snr_db: Signal-to-noise ratio
        estimation_method: "ls" or "mmse"

    Returns:
        Simulation results with channel estimate
    """
    sample_rate_hz = 100000.0  # 100 kHz

    # Generate training sequence
    training = generate_training_sequence(
        sequence_type=training_sequence_type,
        duration_s=0.1,
        sample_rate_hz=sample_rate_hz,
        bandwidth_hz=10000.0
    )

    # Create channel
    channel = UnderwaterChannel(channel_config)

    # Transmit through channel
    received_signal = channel.apply_channel(
        training.symbols,
        sample_rate_hz=sample_rate_hz
    )

    # Add noise
    signal_power = np.mean(np.abs(received_signal)**2)
    noise_power = signal_power / (10.0 ** (snr_db / 10.0))
    noise = np.sqrt(noise_power / 2.0) * (
        np.random.randn(len(received_signal)) +
        1j * np.random.randn(len(received_signal))
    )
    received_signal_noisy = received_signal + noise

    # Estimate channel
    if estimation_method == "ls":
        estimate = estimate_channel_ls(
            received_signal_noisy,
            training,
            sample_rate_hz=sample_rate_hz
        )
    elif estimation_method == "mmse":
        estimate = estimate_channel_mmse(
            received_signal_noisy,
            training,
            sample_rate_hz=sample_rate_hz,
            noise_variance=noise_power
        )
    else:
        raise ValueError(f"Unknown method: {estimation_method}")

    # True channel response for comparison
    true_impulse_response = channel.impulse_response
    true_delays = channel.path_delays_s

    return {
        "training_sequence": {
            "type": training_sequence_type,
            "duration_s": training.duration_s,
            "bandwidth_hz": training.bandwidth_hz,
            "num_samples": len(training.symbols)
        },
        "channel_config": {
            "range_m": channel_config.range_m,
            "depth_m": channel_config.depth_m,
            "frequency_khz": channel_config.frequency_khz
        },
        "estimation": {
            "method": estimation_method,
            "snr_db": snr_db,
            "estimated_snr_db": float(estimate.estimation_snr_db)
        },
        "estimated_channel": {
            "delay_spread_s": float(estimate.delay_spread_s),
            "delay_spread_ms": float(estimate.delay_spread_s * 1000.0),
            "coherence_bandwidth_hz": float(estimate.coherence_bandwidth_hz),
            "coherence_bandwidth_khz": float(estimate.coherence_bandwidth_hz / 1000.0),
            "coherence_time_s": float(estimate.coherence_time_s),
            "coherence_time_ms": float(estimate.coherence_time_s * 1000.0),
            "num_taps": len(estimate.impulse_response),
            "impulse_response_real": estimate.impulse_response.real.tolist()[:100],  # First 100 taps
            "impulse_response_imag": estimate.impulse_response.imag.tolist()[:100],
            "delays_s": estimate.delays_s.tolist()[:100],
            "frequency_response_magnitude_db": (
                20.0 * np.log10(np.abs(estimate.frequency_response) + 1e-10)
            ).tolist()[:500],  # First 500 frequency points
            "frequencies_hz": estimate.frequencies_hz.tolist()[:500]
        },
        "true_channel": {
            "num_paths": len(true_impulse_response),
            "path_delays_s": true_delays.tolist(),
            "path_delays_ms": (true_delays * 1000.0).tolist(),
            "path_amplitudes": np.abs(true_impulse_response).tolist(),
            "path_phases_deg": np.angle(true_impulse_response, deg=True).tolist()
        },
        "performance": {
            "frequency_selective": estimate.coherence_bandwidth_hz < training.bandwidth_hz,
            "time_selective": estimate.coherence_time_s < training.duration_s,
            "recommended_symbol_rate_hz": float(estimate.coherence_bandwidth_hz / 10.0),
            "recommended_frame_duration_s": float(estimate.coherence_time_s / 2.0)
        }
    }


def analyze_channel_selectivity(
    estimate: ChannelEstimate,
    signal_bandwidth_hz: float,
    symbol_duration_s: float
) -> Dict[str, Any]:
    """
    Analyze frequency and time selectivity of channel.

    Args:
        estimate: Channel estimate
        signal_bandwidth_hz: Signal bandwidth
        symbol_duration_s: Symbol duration

    Returns:
        Selectivity analysis
    """
    # Frequency selectivity
    is_frequency_selective = estimate.coherence_bandwidth_hz < signal_bandwidth_hz
    frequency_selectivity_factor = signal_bandwidth_hz / estimate.coherence_bandwidth_hz

    # Time selectivity
    is_time_selective = estimate.coherence_time_s < symbol_duration_s
    time_selectivity_factor = symbol_duration_s / estimate.coherence_time_s

    # Channel type classification
    if is_frequency_selective and is_time_selective:
        channel_type = "doubly_selective"
    elif is_frequency_selective:
        channel_type = "frequency_selective"
    elif is_time_selective:
        channel_type = "time_selective"
    else:
        channel_type = "flat_fading"

    return {
        "frequency_selective": is_frequency_selective,
        "time_selective": is_time_selective,
        "channel_type": channel_type,
        "frequency_selectivity_factor": float(frequency_selectivity_factor),
        "time_selectivity_factor": float(time_selectivity_factor),
        "coherence_bandwidth_hz": float(estimate.coherence_bandwidth_hz),
        "coherence_time_s": float(estimate.coherence_time_s),
        "delay_spread_s": float(estimate.delay_spread_s),
        "recommendations": {
            "use_equalization": is_frequency_selective,
            "use_channel_coding": is_time_selective,
            "use_ofdm": is_frequency_selective and signal_bandwidth_hz > 2 * estimate.coherence_bandwidth_hz,
            "pilot_spacing_hz": float(estimate.coherence_bandwidth_hz / 2.0),
            "pilot_spacing_s": float(estimate.coherence_time_s / 2.0)
        }
    }
