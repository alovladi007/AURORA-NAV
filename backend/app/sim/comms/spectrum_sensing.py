"""
Spectrum Sensing for Cognitive Underwater Acoustic Networks

Implements spectrum sensing techniques for detecting occupied frequency bands:
- Energy detection (simple threshold-based)
- Cyclostationary feature detection
- Matched filter detection (for known signals)

Used for dynamic spectrum access and interference avoidance.
"""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import scipy.fft
import scipy.signal
from numpy.typing import NDArray


@dataclass
class SpectrumSensingParams:
    """Parameters for spectrum sensing."""
    sample_rate_hz: float = 48000.0
    fft_size: int = 1024
    frequency_resolution_hz: float = None  # Computed from sample_rate and fft_size

    # Energy detection
    detection_threshold_db: float = -10.0  # Threshold above noise floor
    noise_power_estimate_dbm: float = -90.0  # Estimated noise power

    # Cyclostationary detection
    cyclic_frequencies: List[float] = None  # List of cyclic frequencies to test

    def __post_init__(self):
        """Compute derived parameters."""
        if self.frequency_resolution_hz is None:
            self.frequency_resolution_hz = self.sample_rate_hz / self.fft_size

        if self.cyclic_frequencies is None:
            self.cyclic_frequencies = []


@dataclass
class EnergyDetectionResult:
    """Energy detection result."""
    frequencies_hz: NDArray[np.float64]
    power_spectrum_db: NDArray[np.float64]
    detected_bands: List[Tuple[float, float]]  # List of (start_freq, end_freq) for occupied bands
    threshold_db: float
    noise_floor_db: float


@dataclass
class CyclostationaryResult:
    """Cyclostationary detection result."""
    cyclic_frequencies_tested: NDArray[np.float64]
    spectral_correlation: NDArray[np.float64]  # Spectral correlation function
    detected_cyclic_freq: Optional[float]  # Primary detected cyclic frequency
    confidence: float  # Detection confidence (0-1)


def energy_detection(
    signal: NDArray[np.complex128],
    params: SpectrumSensingParams
) -> EnergyDetectionResult:
    """
    Perform energy detection on signal.

    Computes power spectral density and identifies occupied frequency bands.

    Args:
        signal: Complex baseband signal
        params: Sensing parameters

    Returns:
        Energy detection result
    """
    # Compute periodogram (Welch's method)
    frequencies, psd = scipy.signal.welch(
        signal,
        fs=params.sample_rate_hz,
        nperseg=params.fft_size,
        scaling='density',
        return_onesided=False
    )

    # Convert to dBm/Hz (assuming signal in volts across 50 ohms)
    psd_db = 10.0 * np.log10(psd + 1e-12) + 30.0  # +30 for dBm

    # Estimate noise floor (lower percentile of PSD)
    noise_floor_db = np.percentile(psd_db, 10)

    # Detection threshold
    threshold_db = noise_floor_db + params.detection_threshold_db

    # Detect occupied bands
    occupied = psd_db > threshold_db

    # Find contiguous occupied regions
    detected_bands = []
    in_band = False
    band_start = 0

    for i, occ in enumerate(occupied):
        if occ and not in_band:
            # Start of new band
            band_start = frequencies[i]
            in_band = True
        elif not occ and in_band:
            # End of band
            band_end = frequencies[i - 1]
            detected_bands.append((band_start, band_end))
            in_band = False

    if in_band:
        # Close last band
        detected_bands.append((band_start, frequencies[-1]))

    return EnergyDetectionResult(
        frequencies_hz=frequencies,
        power_spectrum_db=psd_db,
        detected_bands=detected_bands,
        threshold_db=threshold_db,
        noise_floor_db=noise_floor_db
    )


def cyclostationary_detection(
    signal: NDArray[np.complex128],
    params: SpectrumSensingParams,
    cyclic_freq_hz: float
) -> float:
    """
    Compute cyclic spectral correlation for a given cyclic frequency.

    Cyclostationary signals (e.g., modulated carriers) exhibit correlation
    at cyclic frequencies related to symbol rate, carrier frequency, etc.

    Args:
        signal: Complex baseband signal
        params: Sensing parameters
        cyclic_freq_hz: Cyclic frequency to test

    Returns:
        Spectral correlation magnitude (higher = more likely present)
    """
    N = len(signal)

    # Compute cyclic autocorrelation
    # R_x(τ, α) = E[x(t) * x*(t-τ) * exp(-j2παt)]
    # Where α is the cyclic frequency

    # Simplified: use FFT-based method
    # Shift signal by cyclic frequency
    t = np.arange(N) / params.sample_rate_hz
    shifted_signal = signal * np.exp(-1j * 2.0 * np.pi * cyclic_freq_hz * t)

    # Compute spectral correlation (simplified)
    # True cyclostationary detection would compute S_x^α(f)
    correlation = np.abs(np.corrcoef(signal, shifted_signal)[0, 1])

    return correlation


def cyclostationary_feature_detection(
    signal: NDArray[np.complex128],
    params: SpectrumSensingParams
) -> CyclostationaryResult:
    """
    Perform cyclostationary feature detection.

    Tests for presence of cyclostationary features at various cyclic frequencies.

    Args:
        signal: Complex baseband signal
        params: Sensing parameters

    Returns:
        Cyclostationary detection result
    """
    # Test cyclic frequencies (typically related to symbol rate, carrier freq)
    if not params.cyclic_frequencies:
        # Default: test a range of cyclic frequencies
        max_cyclic = params.sample_rate_hz / 4.0
        cyclic_freqs_test = np.linspace(0, max_cyclic, 50)
    else:
        cyclic_freqs_test = np.array(params.cyclic_frequencies)

    # Compute spectral correlation for each cyclic frequency
    correlations = []
    for alpha in cyclic_freqs_test:
        corr = cyclostationary_detection(signal, params, alpha)
        correlations.append(corr)

    correlations = np.array(correlations)

    # Find peak correlation
    max_idx = np.argmax(correlations)
    max_corr = correlations[max_idx]
    detected_cyclic = cyclic_freqs_test[max_idx] if max_corr > 0.5 else None

    return CyclostationaryResult(
        cyclic_frequencies_tested=cyclic_freqs_test,
        spectral_correlation=correlations,
        detected_cyclic_freq=detected_cyclic,
        confidence=float(max_corr)
    )


def generate_spectrum_occupancy_map(
    signal: NDArray[np.complex128],
    params: SpectrumSensingParams,
    time_window_s: float = 0.1
) -> Dict[str, Any]:
    """
    Generate time-frequency occupancy map (spectrogram-based).

    Args:
        signal: Complex baseband signal
        params: Sensing parameters
        time_window_s: Duration of each time window

    Returns:
        Dictionary with spectrogram data and occupancy map
    """
    # Compute spectrogram
    nperseg = int(time_window_s * params.sample_rate_hz)
    frequencies, times, Sxx = scipy.signal.spectrogram(
        signal,
        fs=params.sample_rate_hz,
        nperseg=nperseg,
        return_onesided=False
    )

    # Convert to dB
    Sxx_db = 10.0 * np.log10(Sxx + 1e-12)

    # Threshold for occupancy
    noise_floor = np.percentile(Sxx_db, 10)
    threshold = noise_floor + params.detection_threshold_db

    # Binary occupancy map
    occupancy_map = (Sxx_db > threshold).astype(int)

    # Compute occupancy statistics
    total_bins = occupancy_map.size
    occupied_bins = np.sum(occupancy_map)
    occupancy_ratio = occupied_bins / total_bins

    return {
        "frequencies_hz": frequencies.tolist(),
        "times_s": times.tolist(),
        "spectrogram_db": Sxx_db.tolist(),
        "occupancy_map": occupancy_map.tolist(),
        "occupancy_ratio": float(occupancy_ratio),
        "noise_floor_db": float(noise_floor),
        "threshold_db": float(threshold)
    }


def find_free_channels(
    energy_result: EnergyDetectionResult,
    desired_bandwidth_hz: float
) -> List[Tuple[float, float]]:
    """
    Find free (unoccupied) frequency channels of desired bandwidth.

    Args:
        energy_result: Energy detection result
        desired_bandwidth_hz: Required channel bandwidth

    Returns:
        List of (center_freq, bandwidth) tuples for free channels
    """
    # Invert detected bands to get free bands
    total_bandwidth = energy_result.frequencies_hz[-1] - energy_result.frequencies_hz[0]

    free_channels = []

    if not energy_result.detected_bands:
        # Entire spectrum is free
        center = (energy_result.frequencies_hz[0] + energy_result.frequencies_hz[-1]) / 2.0
        free_channels.append((center, total_bandwidth))
        return free_channels

    # Check gap before first occupied band
    if energy_result.detected_bands[0][0] - energy_result.frequencies_hz[0] >= desired_bandwidth_hz:
        gap_start = energy_result.frequencies_hz[0]
        gap_end = energy_result.detected_bands[0][0]
        center = (gap_start + gap_end) / 2.0
        bw = gap_end - gap_start
        free_channels.append((center, bw))

    # Check gaps between occupied bands
    for i in range(len(energy_result.detected_bands) - 1):
        gap_start = energy_result.detected_bands[i][1]
        gap_end = energy_result.detected_bands[i + 1][0]
        gap_size = gap_end - gap_start

        if gap_size >= desired_bandwidth_hz:
            center = (gap_start + gap_end) / 2.0
            free_channels.append((center, gap_size))

    # Check gap after last occupied band
    if energy_result.frequencies_hz[-1] - energy_result.detected_bands[-1][1] >= desired_bandwidth_hz:
        gap_start = energy_result.detected_bands[-1][1]
        gap_end = energy_result.frequencies_hz[-1]
        center = (gap_start + gap_end) / 2.0
        bw = gap_end - gap_start
        free_channels.append((center, bw))

    return free_channels


def spectrum_sensing_report(
    signal: NDArray[np.complex128],
    params: SpectrumSensingParams
) -> Dict[str, Any]:
    """
    Generate comprehensive spectrum sensing report.

    Args:
        signal: Complex baseband signal
        params: Sensing parameters

    Returns:
        Dictionary with all sensing results
    """
    # Energy detection
    energy_result = energy_detection(signal, params)

    # Cyclostationary detection
    cyclo_result = cyclostationary_feature_detection(signal, params)

    # Find free channels (assume 5 kHz desired bandwidth)
    free_channels = find_free_channels(energy_result, 5000.0)

    return {
        "energy_detection": {
            "frequencies_hz": energy_result.frequencies_hz.tolist(),
            "power_spectrum_db": energy_result.power_spectrum_db.tolist(),
            "detected_bands": energy_result.detected_bands,
            "num_occupied_bands": len(energy_result.detected_bands),
            "threshold_db": energy_result.threshold_db,
            "noise_floor_db": energy_result.noise_floor_db
        },
        "cyclostationary_detection": {
            "cyclic_frequencies_hz": cyclo_result.cyclic_frequencies_tested.tolist(),
            "spectral_correlation": cyclo_result.spectral_correlation.tolist(),
            "detected_cyclic_freq_hz": cyclo_result.detected_cyclic_freq,
            "confidence": cyclo_result.confidence
        },
        "free_channels": [
            {"center_freq_hz": fc, "bandwidth_hz": bw}
            for fc, bw in free_channels
        ],
        "summary": {
            "spectrum_occupied": len(energy_result.detected_bands) > 0,
            "num_free_channels": len(free_channels),
            "cyclostationary_signal_detected": cyclo_result.detected_cyclic_freq is not None
        }
    }


def generate_test_signal(
    signal_type: str,
    duration_s: float,
    sample_rate_hz: float,
    carrier_freq_hz: float = 10000.0,
    snr_db: float = 10.0
) -> NDArray[np.complex128]:
    """
    Generate test signal for spectrum sensing demos.

    Args:
        signal_type: "noise", "tone", "qpsk", "ofdm"
        duration_s: Signal duration
        sample_rate_hz: Sampling rate
        carrier_freq_hz: Carrier frequency (for modulated signals)
        snr_db: Signal-to-noise ratio

    Returns:
        Complex baseband signal
    """
    num_samples = int(duration_s * sample_rate_hz)
    t = np.arange(num_samples) / sample_rate_hz
    rng = np.random.RandomState(42)

    if signal_type == "noise":
        # White Gaussian noise
        signal = (rng.normal(0, 1, num_samples) + 1j * rng.normal(0, 1, num_samples)) / np.sqrt(2)

    elif signal_type == "tone":
        # Single tone
        signal = np.exp(1j * 2.0 * np.pi * carrier_freq_hz * t)

        # Add noise
        noise = (rng.normal(0, 1, num_samples) + 1j * rng.normal(0, 1, num_samples)) / np.sqrt(2)
        snr_linear = 10.0 ** (snr_db / 10.0)
        noise_power = 1.0 / snr_linear
        signal = signal + noise * np.sqrt(noise_power)

    elif signal_type == "qpsk":
        # QPSK modulated signal
        symbol_rate = 1000.0  # 1 kHz symbol rate
        num_symbols = int(duration_s * symbol_rate)

        # Generate random QPSK symbols
        symbols = rng.choice([1+1j, 1-1j, -1+1j, -1-1j], num_symbols) / np.sqrt(2)

        # Upsample
        samples_per_symbol = int(sample_rate_hz / symbol_rate)
        upsampled = np.zeros(num_samples, dtype=np.complex128)
        for i, sym in enumerate(symbols):
            idx = i * samples_per_symbol
            if idx < num_samples:
                upsampled[idx] = sym

        # Pulse shape (simple moving average)
        h = np.ones(samples_per_symbol) / samples_per_symbol
        signal = scipy.signal.convolve(upsampled, h, mode='same')

        # Upconvert to carrier
        signal = signal * np.exp(1j * 2.0 * np.pi * carrier_freq_hz * t)

        # Add noise
        noise = (rng.normal(0, 1, num_samples) + 1j * rng.normal(0, 1, num_samples)) / np.sqrt(2)
        snr_linear = 10.0 ** (snr_db / 10.0)
        noise_power = np.var(signal) / snr_linear
        signal = signal + noise * np.sqrt(noise_power)

    else:
        # Default to noise
        signal = (rng.normal(0, 1, num_samples) + 1j * rng.normal(0, 1, num_samples)) / np.sqrt(2)

    return signal
