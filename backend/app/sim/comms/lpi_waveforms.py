"""
Low Probability of Intercept (LPI) Waveforms

Implements LPI/LPD (Low Probability of Detection) waveforms for covert
underwater acoustic communications:

- Direct Sequence Spread Spectrum (DSSS) BPSK
- Frequency Hopping Spread Spectrum (FHSS)
- Linear Frequency Modulation (LFM) / Chirp
- Processing gain analysis
- Time/frequency representations

Used for tactical communications where detection avoidance is critical.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum
import scipy.signal


class LPIWaveformType(str, Enum):
    """LPI waveform types."""
    DSSS_BPSK = "dsss_bpsk"  # Direct Sequence Spread Spectrum with BPSK
    FHSS = "fhss"  # Frequency Hopping Spread Spectrum
    LFM_CHIRP = "lfm_chirp"  # Linear Frequency Modulation
    HYBRID = "hybrid"  # Hybrid DSSS + FHSS


@dataclass
class LPIWaveformParams:
    """Parameters for LPI waveform generation."""
    waveform_type: LPIWaveformType

    # Common parameters
    sample_rate_hz: float = 48000.0
    carrier_freq_hz: float = 12000.0
    duration_s: float = 0.1

    # DSSS parameters
    chip_rate_hz: float = 10000.0  # Spreading code rate
    pn_sequence_length: int = 127  # PN sequence length

    # FHSS parameters
    num_hops: int = 10
    hop_bandwidth_hz: float = 1000.0
    hop_duration_s: float = 0.01

    # Chirp parameters
    chirp_bandwidth_hz: float = 5000.0
    chirp_start_freq_hz: float = 10000.0
    chirp_end_freq_hz: float = 15000.0


@dataclass
class LPIWaveformResult:
    """LPI waveform generation result."""
    waveform: NDArray[np.complex128]  # Time-domain waveform
    time_s: NDArray[np.float64]  # Time vector
    processing_gain_db: float
    bandwidth_hz: float

    # For visualization
    spectrogram_data: Optional[Dict[str, Any]] = None
    autocorrelation: Optional[NDArray[np.float64]] = None


def generate_pn_sequence(length: int, seed: int = 42) -> NDArray[np.int8]:
    """
    Generate pseudo-random noise (PN) sequence.

    Uses maximal-length sequence (m-sequence) properties.

    Args:
        length: Sequence length (typically 2^n - 1)
        seed: Random seed

    Returns:
        PN sequence with values {-1, +1}
    """
    # For simplicity, use random sequence
    # In practice, would use LFSR-based m-sequence
    rng = np.random.RandomState(seed)
    bits = rng.randint(0, 2, length)
    pn_seq = 2 * bits - 1  # Map {0,1} to {-1,+1}

    return pn_seq.astype(np.int8)


def generate_dsss_bpsk_waveform(
    data_bits: NDArray[np.uint8],
    params: LPIWaveformParams
) -> LPIWaveformResult:
    """
    Generate DSSS-BPSK waveform.

    Each data bit is spread by a PN sequence, then BPSK modulated.

    Args:
        data_bits: Data bits to transmit
        params: Waveform parameters

    Returns:
        LPI waveform result
    """
    # Generate PN sequence
    pn_sequence = generate_pn_sequence(params.pn_sequence_length)

    # Samples per chip
    samples_per_chip = int(params.sample_rate_hz / params.chip_rate_hz)

    # Spread each data bit with PN sequence
    spread_signal = []
    for bit in data_bits:
        # BPSK: 0 -> -1, 1 -> +1 (cast to int to avoid uint8 overflow)
        symbol = 2 * int(bit) - 1

        # Multiply by PN sequence
        spread_bits = symbol * pn_sequence

        # Upsample to sample rate
        for chip in spread_bits:
            spread_signal.extend([chip] * samples_per_chip)

    spread_signal = np.array(spread_signal)

    # Carrier modulation
    num_samples = len(spread_signal)
    t = np.arange(num_samples) / params.sample_rate_hz
    carrier = np.exp(1j * 2.0 * np.pi * params.carrier_freq_hz * t)

    waveform = spread_signal * carrier

    # Processing gain = spreading factor
    spreading_factor = params.pn_sequence_length
    processing_gain_db = 10.0 * np.log10(spreading_factor)

    # Bandwidth (chip rate)
    bandwidth_hz = params.chip_rate_hz

    # Compute spectrogram
    f, t_spec, Sxx = scipy.signal.spectrogram(
        waveform,
        fs=params.sample_rate_hz,
        nperseg=256
    )

    spectrogram_data = {
        "frequencies_hz": f.tolist(),
        "times_s": t_spec.tolist(),
        "magnitude_db": (10.0 * np.log10(np.abs(Sxx) + 1e-12)).tolist()
    }

    # Autocorrelation
    autocorr = np.correlate(spread_signal, spread_signal, mode='same')
    autocorr = autocorr / np.max(np.abs(autocorr))

    return LPIWaveformResult(
        waveform=waveform,
        time_s=t,
        processing_gain_db=processing_gain_db,
        bandwidth_hz=bandwidth_hz,
        spectrogram_data=spectrogram_data,
        autocorrelation=autocorr
    )


def generate_fhss_waveform(
    data_bits: NDArray[np.uint8],
    params: LPIWaveformParams
) -> LPIWaveformResult:
    """
    Generate Frequency Hopping Spread Spectrum waveform.

    Carrier frequency hops across a set of frequencies.

    Args:
        data_bits: Data bits to transmit
        params: Waveform parameters

    Returns:
        LPI waveform result
    """
    # Generate frequency hop pattern
    rng = np.random.RandomState(42)
    base_freq = params.carrier_freq_hz - params.hop_bandwidth_hz * params.num_hops / 2
    hop_freqs = base_freq + np.arange(params.num_hops) * params.hop_bandwidth_hz

    # Random hop sequence
    hop_sequence = rng.choice(hop_freqs, size=len(data_bits), replace=True)

    # Samples per hop
    samples_per_hop = int(params.hop_duration_s * params.sample_rate_hz)

    # Generate waveform
    waveform = []
    time_vec = []
    current_time = 0.0

    for i, (bit, freq) in enumerate(zip(data_bits, hop_sequence)):
        # BPSK symbol
        symbol = 2 * int(bit) - 1

        # Generate hop
        t_hop = np.arange(samples_per_hop) / params.sample_rate_hz
        carrier = np.exp(1j * 2.0 * np.pi * freq * t_hop)

        hop_signal = symbol * carrier
        waveform.extend(hop_signal)
        time_vec.extend(t_hop + current_time)

        current_time += params.hop_duration_s

    waveform = np.array(waveform)
    time_vec = np.array(time_vec)

    # Processing gain (frequency diversity)
    processing_gain_db = 10.0 * np.log10(params.num_hops)

    # Total bandwidth
    bandwidth_hz = params.num_hops * params.hop_bandwidth_hz

    # Spectrogram
    f, t_spec, Sxx = scipy.signal.spectrogram(
        waveform,
        fs=params.sample_rate_hz,
        nperseg=256
    )

    spectrogram_data = {
        "frequencies_hz": f.tolist(),
        "times_s": t_spec.tolist(),
        "magnitude_db": (10.0 * np.log10(np.abs(Sxx) + 1e-12)).tolist()
    }

    return LPIWaveformResult(
        waveform=waveform,
        time_s=time_vec,
        processing_gain_db=processing_gain_db,
        bandwidth_hz=bandwidth_hz,
        spectrogram_data=spectrogram_data,
        autocorrelation=None
    )


def generate_lfm_chirp_waveform(
    params: LPIWaveformParams
) -> LPIWaveformResult:
    """
    Generate Linear Frequency Modulation (chirp) waveform.

    Args:
        params: Waveform parameters

    Returns:
        LPI waveform result
    """
    # Time vector
    num_samples = int(params.duration_s * params.sample_rate_hz)
    t = np.arange(num_samples) / params.sample_rate_hz

    # Chirp parameters
    f0 = params.chirp_start_freq_hz
    f1 = params.chirp_end_freq_hz
    T = params.duration_s

    # Linear chirp: f(t) = f0 + (f1 - f0) * t / T
    # Phase: φ(t) = 2π * [f0*t + (f1-f0)/(2T) * t^2]
    instantaneous_freq = f0 + (f1 - f0) * t / T
    phase = 2.0 * np.pi * (f0 * t + (f1 - f0) / (2.0 * T) * t**2)

    waveform = np.exp(1j * phase)

    # Processing gain (time-bandwidth product)
    bandwidth_hz = abs(f1 - f0)
    time_bandwidth_product = bandwidth_hz * T
    processing_gain_db = 10.0 * np.log10(time_bandwidth_product)

    # Spectrogram (shows chirp slope)
    f, t_spec, Sxx = scipy.signal.spectrogram(
        waveform,
        fs=params.sample_rate_hz,
        nperseg=512
    )

    spectrogram_data = {
        "frequencies_hz": f.tolist(),
        "times_s": t_spec.tolist(),
        "magnitude_db": (10.0 * np.log10(np.abs(Sxx) + 1e-12)).tolist(),
        "chirp_slope": (f1 - f0) / T
    }

    # Autocorrelation (matched filter response)
    autocorr = np.correlate(waveform, waveform, mode='same')
    autocorr = autocorr / np.max(np.abs(autocorr))

    return LPIWaveformResult(
        waveform=waveform,
        time_s=t,
        processing_gain_db=processing_gain_db,
        bandwidth_hz=bandwidth_hz,
        spectrogram_data=spectrogram_data,
        autocorrelation=np.abs(autocorr)
    )


def analyze_lpi_waveform(
    waveform_type: LPIWaveformType,
    params: LPIWaveformParams
) -> Dict[str, Any]:
    """
    Analyze LPI waveform characteristics.

    Args:
        waveform_type: Type of LPI waveform
        params: Waveform parameters

    Returns:
        Analysis results
    """
    # Generate test data
    num_bits = 10
    data_bits = np.random.randint(0, 2, num_bits).astype(np.uint8)

    # Generate waveform
    if waveform_type == LPIWaveformType.DSSS_BPSK:
        result = generate_dsss_bpsk_waveform(data_bits, params)
    elif waveform_type == LPIWaveformType.FHSS:
        result = generate_fhss_waveform(data_bits, params)
    elif waveform_type == LPIWaveformType.LFM_CHIRP:
        result = generate_lfm_chirp_waveform(params)
    else:
        raise ValueError(f"Unsupported waveform type: {waveform_type}")

    # Compute additional metrics
    signal_duration_s = len(result.waveform) / params.sample_rate_hz

    # Probability of intercept (simplified metric)
    # Lower bandwidth and longer duration = harder to detect
    poi_metric = params.sample_rate_hz / (result.bandwidth_hz * signal_duration_s)

    return {
        "waveform_type": waveform_type.value,
        "processing_gain_db": float(result.processing_gain_db),
        "bandwidth_hz": float(result.bandwidth_hz),
        "signal_duration_s": float(signal_duration_s),
        "probability_of_intercept_metric": float(poi_metric),
        "time_bandwidth_product": float(result.bandwidth_hz * signal_duration_s),
        "spectrogram": result.spectrogram_data,
        "waveform_samples": {
            "time_s": result.time_s[:1000].tolist(),  # First 1000 samples
            "real": np.real(result.waveform[:1000]).tolist(),
            "imag": np.imag(result.waveform[:1000]).tolist()
        },
        "autocorrelation": result.autocorrelation[:500].tolist() if result.autocorrelation is not None else None
    }


def _lpi_api_response(result: LPIWaveformResult,
                      params: LPIWaveformParams,
                      spreading_metric: float) -> Dict[str, Any]:
    """Shape an LPIWaveformResult for the frontend LPI page."""
    signal_real = np.real(result.waveform)

    # Cap transferred samples
    max_samples = 4000
    stride = max(len(signal_real) // max_samples, 1)
    signal_out = signal_real[::stride]

    # Power spectrum
    n_fft = min(len(signal_real), 4096)
    spectrum = np.abs(np.fft.rfft(signal_real[:n_fft])) ** 2
    spectrum = spectrum / (np.max(spectrum) + 1e-12)
    freq_axis = np.fft.rfftfreq(n_fft, d=1.0 / params.sample_rate_hz)

    processing_gain_db = float(result.processing_gain_db)
    detection_probability = float(10 ** (-processing_gain_db / 10.0))

    return {
        "sample_rate": params.sample_rate_hz,
        "signal": signal_out.tolist(),
        "freq_axis": freq_axis.tolist(),
        "spectrum": spectrum.tolist(),
        "metrics": {
            "processingGain": processing_gain_db,
            "detectionProbability": detection_probability,
            "powerSpectralDensity": -processing_gain_db,
            "bandwidth_hz": float(result.bandwidth_hz),
            "spreading_metric": spreading_metric,
        },
    }


def generate_dsss_signal(duration: float = 1.0,
                         sample_rate: float = 100000.0,
                         spreading_factor: int = 10,
                         seed: int = 42) -> Dict[str, Any]:
    """
    API wrapper: generate a DSSS waveform and return a frontend-shaped dict.

    spreading_factor scales the chip rate relative to the data rate; higher
    values spread energy over more bandwidth (higher processing gain).
    """
    rng = np.random.default_rng(seed)
    duration = float(np.clip(duration, 0.05, 5.0))

    params = LPIWaveformParams(
        waveform_type=LPIWaveformType.DSSS_BPSK,
        sample_rate_hz=float(np.clip(sample_rate, 8000.0, 200000.0)),
        duration_s=duration,
        chip_rate_hz=1000.0 * max(int(spreading_factor), 2),
        pn_sequence_length=127,
    )
    num_bits = max(int(duration * params.chip_rate_hz / max(spreading_factor, 2) / 10), 8)
    data_bits = rng.integers(0, 2, num_bits).astype(np.uint8)

    result = generate_dsss_bpsk_waveform(data_bits, params)
    return _lpi_api_response(result, params, spreading_metric=float(spreading_factor))


def generate_fhss_signal(duration: float = 1.0,
                         sample_rate: float = 100000.0,
                         num_hops: int = 10,
                         seed: int = 42) -> Dict[str, Any]:
    """
    API wrapper: generate an FHSS waveform and return a frontend-shaped dict.
    """
    rng = np.random.default_rng(seed)
    duration = float(np.clip(duration, 0.05, 5.0))
    num_hops = int(np.clip(num_hops, 2, 100))

    params = LPIWaveformParams(
        waveform_type=LPIWaveformType.FHSS,
        sample_rate_hz=float(np.clip(sample_rate, 8000.0, 200000.0)),
        duration_s=duration,
        num_hops=num_hops,
        hop_duration_s=duration / num_hops,
        hop_bandwidth_hz=1000.0,
    )
    data_bits = rng.integers(0, 2, max(num_hops * 4, 16)).astype(np.uint8)

    result = generate_fhss_waveform(data_bits, params)
    return _lpi_api_response(result, params, spreading_metric=float(num_hops))
