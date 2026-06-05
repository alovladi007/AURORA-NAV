"""
Modulation Schemes and BER Analysis

Implements digital modulation schemes and bit error rate (BER) analysis for
underwater acoustic and optical communications.

Supports:
- BPSK, QPSK, 8-PSK
- 16-QAM, 64-QAM, 256-QAM
- BER vs SNR curves under AWGN
- Constellation diagrams
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import Tuple, List, Dict, Any
from enum import Enum
import scipy.special


class ModulationType(str, Enum):
    """Supported modulation types."""
    BPSK = "bpsk"
    QPSK = "qpsk"
    PSK8 = "8psk"
    QAM16 = "16qam"
    QAM64 = "64qam"
    QAM256 = "256qam"


@dataclass
class ConstellationPoints:
    """Constellation diagram representation."""
    i_values: NDArray[np.float64]  # In-phase component
    q_values: NDArray[np.float64]  # Quadrature component
    labels: NDArray[np.int32]  # Symbol labels
    modulation_type: ModulationType


@dataclass
class BerCurveResult:
    """BER curve simulation result."""
    snr_db: NDArray[np.float64]
    ber: NDArray[np.float64]
    modulation_type: ModulationType
    num_bits_per_point: int


def get_constellation_points(mod_type: ModulationType) -> ConstellationPoints:
    """
    Generate constellation points for a given modulation scheme.

    Args:
        mod_type: Modulation type

    Returns:
        Constellation points with I/Q coordinates and labels
    """
    if mod_type == ModulationType.BPSK:
        # BPSK: [-1, +1]
        i_vals = np.array([-1.0, 1.0])
        q_vals = np.array([0.0, 0.0])
        labels = np.array([0, 1])

    elif mod_type == ModulationType.QPSK:
        # QPSK: 4 points at ±1/√2, ±1/√2
        norm = 1.0 / np.sqrt(2.0)
        i_vals = np.array([-norm, norm, -norm, norm])
        q_vals = np.array([-norm, -norm, norm, norm])
        labels = np.array([0, 1, 2, 3])

    elif mod_type == ModulationType.PSK8:
        # 8-PSK: 8 points equally spaced on unit circle
        angles = np.linspace(0, 2*np.pi, 8, endpoint=False) + np.pi/8
        i_vals = np.cos(angles)
        q_vals = np.sin(angles)
        labels = np.arange(8)

    elif mod_type == ModulationType.QAM16:
        # 16-QAM: 4x4 grid
        norm = 1.0 / np.sqrt(10.0)  # Normalize average power to 1
        coords_1d = np.array([-3, -1, 1, 3]) * norm
        i_vals = np.repeat(coords_1d, 4)
        q_vals = np.tile(coords_1d, 4)
        labels = np.arange(16)

    elif mod_type == ModulationType.QAM64:
        # 64-QAM: 8x8 grid
        norm = 1.0 / np.sqrt(42.0)
        coords_1d = np.array([-7, -5, -3, -1, 1, 3, 5, 7]) * norm
        i_vals = np.repeat(coords_1d, 8)
        q_vals = np.tile(coords_1d, 8)
        labels = np.arange(64)

    elif mod_type == ModulationType.QAM256:
        # 256-QAM: 16x16 grid
        norm = 1.0 / np.sqrt(170.0)
        coords_1d = np.array([-15, -13, -11, -9, -7, -5, -3, -1,
                              1, 3, 5, 7, 9, 11, 13, 15]) * norm
        i_vals = np.repeat(coords_1d, 16)
        q_vals = np.tile(coords_1d, 16)
        labels = np.arange(256)

    else:
        raise ValueError(f"Unsupported modulation type: {mod_type}")

    return ConstellationPoints(
        i_values=i_vals,
        q_values=q_vals,
        labels=labels,
        modulation_type=mod_type
    )


def theoretical_ber_awgn(snr_db: NDArray[np.float64], mod_type: ModulationType) -> NDArray[np.float64]:
    """
    Compute theoretical BER for AWGN channel.

    Args:
        snr_db: Signal-to-noise ratio in dB (array)
        mod_type: Modulation type

    Returns:
        Theoretical BER values
    """
    snr_linear = 10.0 ** (snr_db / 10.0)

    if mod_type == ModulationType.BPSK:
        # BER = Q(√(2*Eb/N0))
        ber = 0.5 * scipy.special.erfc(np.sqrt(snr_linear))

    elif mod_type == ModulationType.QPSK:
        # Same as BPSK for Gray coding
        ber = 0.5 * scipy.special.erfc(np.sqrt(snr_linear))

    elif mod_type == ModulationType.PSK8:
        # Approximate for 8-PSK
        ber = (1.0/3.0) * scipy.special.erfc(np.sqrt(snr_linear) * np.sin(np.pi/8))

    elif mod_type == ModulationType.QAM16:
        # Approximate for 16-QAM with Gray coding
        ber = (3.0/8.0) * scipy.special.erfc(np.sqrt(snr_linear / 10.0))

    elif mod_type == ModulationType.QAM64:
        # Approximate for 64-QAM
        ber = (7.0/24.0) * scipy.special.erfc(np.sqrt(snr_linear / 42.0))

    elif mod_type == ModulationType.QAM256:
        # Approximate for 256-QAM
        ber = (15.0/64.0) * scipy.special.erfc(np.sqrt(snr_linear / 170.0))

    else:
        raise ValueError(f"Unsupported modulation type: {mod_type}")

    return ber


def simulate_ber_montecarlo(
    snr_db: float,
    mod_type: ModulationType,
    num_bits: int = 100000,
    seed: int = 42
) -> float:
    """
    Monte Carlo BER simulation for a single SNR point.

    Args:
        snr_db: Signal-to-noise ratio in dB
        mod_type: Modulation type
        num_bits: Number of bits to simulate
        seed: Random seed for reproducibility

    Returns:
        Simulated BER
    """
    rng = np.random.RandomState(seed)

    # Get constellation
    constellation = get_constellation_points(mod_type)
    M = len(constellation.labels)  # Number of symbols
    bits_per_symbol = int(np.log2(M))

    # Generate random bits
    num_symbols = num_bits // bits_per_symbol
    data_bits = rng.randint(0, 2, num_symbols * bits_per_symbol)

    # Group into symbols (simple mapping, not Gray coded)
    symbols_idx = np.zeros(num_symbols, dtype=int)
    for i in range(num_symbols):
        symbol_bits = data_bits[i*bits_per_symbol:(i+1)*bits_per_symbol]
        symbols_idx[i] = int(''.join(map(str, symbol_bits)), 2)

    # Map to constellation points
    tx_i = constellation.i_values[symbols_idx]
    tx_q = constellation.q_values[symbols_idx]

    # Add AWGN
    snr_linear = 10.0 ** (snr_db / 10.0)
    noise_power = 1.0 / snr_linear  # Assume unit signal power
    noise_std = np.sqrt(noise_power / 2.0)  # Per dimension

    rx_i = tx_i + rng.normal(0, noise_std, num_symbols)
    rx_q = tx_q + rng.normal(0, noise_std, num_symbols)

    # Nearest-neighbor detection
    rx_symbols_idx = np.zeros(num_symbols, dtype=int)
    for i in range(num_symbols):
        distances = (constellation.i_values - rx_i[i])**2 + (constellation.q_values - rx_q[i])**2
        rx_symbols_idx[i] = np.argmin(distances)

    # Decode symbols to bits
    rx_bits = np.zeros(num_symbols * bits_per_symbol, dtype=int)
    for i in range(num_symbols):
        symbol_value = rx_symbols_idx[i]
        symbol_bits_str = format(symbol_value, f'0{bits_per_symbol}b')
        rx_bits[i*bits_per_symbol:(i+1)*bits_per_symbol] = [int(b) for b in symbol_bits_str]

    # Count bit errors
    bit_errors = np.sum(data_bits != rx_bits)
    ber = bit_errors / num_bits

    return ber


def simulate_ber_curve(
    mod_type: ModulationType,
    snr_db_values: NDArray[np.float64],
    num_bits: int = 100000,
    use_theoretical: bool = True
) -> BerCurveResult:
    """
    Generate BER vs SNR curve.

    Args:
        mod_type: Modulation type
        snr_db_values: Array of SNR values in dB
        num_bits: Number of bits per SNR point (for Monte Carlo)
        use_theoretical: Use theoretical BER (fast) or Monte Carlo (slow but realistic)

    Returns:
        BER curve result
    """
    if use_theoretical:
        ber_values = theoretical_ber_awgn(snr_db_values, mod_type)
    else:
        ber_values = np.array([
            simulate_ber_montecarlo(snr_db, mod_type, num_bits, seed=42+i)
            for i, snr_db in enumerate(snr_db_values)
        ])

    return BerCurveResult(
        snr_db=snr_db_values,
        ber=ber_values,
        modulation_type=mod_type,
        num_bits_per_point=num_bits
    )


def generate_eye_diagram_data(
    mod_type: ModulationType,
    snr_db: float = 20.0,
    samples_per_symbol: int = 8,
    num_symbols: int = 100,
    seed: int = 42
) -> Dict[str, Any]:
    """
    Generate eye diagram data for visualization.

    Args:
        mod_type: Modulation type
        snr_db: Signal-to-noise ratio
        samples_per_symbol: Oversampling factor
        num_symbols: Number of symbols to generate
        seed: Random seed

    Returns:
        Dictionary with time samples and waveforms
    """
    rng = np.random.RandomState(seed)

    # Get constellation (use I-component for eye diagram)
    constellation = get_constellation_points(mod_type)
    M = len(constellation.labels)

    # Generate random symbols
    symbols_idx = rng.randint(0, M, num_symbols)
    symbol_values = constellation.i_values[symbols_idx]

    # Upsample with pulse shaping (simple raised-cosine approximation)
    upsampled = np.zeros(num_symbols * samples_per_symbol)
    for i, val in enumerate(symbol_values):
        upsampled[i * samples_per_symbol] = val

    # Apply simple low-pass filter (moving average)
    kernel = np.ones(samples_per_symbol) / samples_per_symbol
    filtered = np.convolve(upsampled, kernel, mode='same')

    # Add noise
    snr_linear = 10.0 ** (snr_db / 10.0)
    noise_std = np.sqrt(1.0 / snr_linear)
    noisy_signal = filtered + rng.normal(0, noise_std, len(filtered))

    # Generate time vector
    time = np.arange(len(noisy_signal)) / samples_per_symbol

    return {
        "time": time.tolist(),
        "signal": noisy_signal.tolist(),
        "samples_per_symbol": samples_per_symbol,
        "num_symbols": num_symbols,
        "modulation": mod_type.value
    }


def get_modulation_info(mod_type: ModulationType) -> Dict[str, Any]:
    """
    Get information about a modulation scheme.

    Args:
        mod_type: Modulation type

    Returns:
        Dictionary with modulation parameters
    """
    constellation = get_constellation_points(mod_type)
    M = len(constellation.labels)
    bits_per_symbol = int(np.log2(M))

    # Estimate required SNR for BER = 10^-3
    snr_range = np.linspace(0, 30, 100)
    ber_vals = theoretical_ber_awgn(snr_range, mod_type)
    idx = np.argmin(np.abs(ber_vals - 1e-3))
    snr_for_1e3 = snr_range[idx]

    return {
        "modulation_type": mod_type.value,
        "order": M,
        "bits_per_symbol": bits_per_symbol,
        "symbol_rate_factor": bits_per_symbol,
        "required_snr_db_for_ber_1e3": float(snr_for_1e3),
        "constellation_points": {
            "i": constellation.i_values.tolist(),
            "q": constellation.q_values.tolist(),
            "labels": constellation.labels.tolist()
        }
    }


def modulate(bits: NDArray[np.int_], mod_type: ModulationType) -> NDArray[np.complex128]:
    """
    Map a bit stream to complex constellation symbols.

    Args:
        bits: 1-D array of bits (0/1). Length should be a multiple of
              bits_per_symbol; trailing bits are zero-padded.
        mod_type: Modulation scheme.

    Returns:
        Array of complex baseband symbols (I + jQ).
    """
    bits = np.asarray(bits, dtype=int).ravel()
    constellation = get_constellation_points(mod_type)
    M = len(constellation.labels)
    bits_per_symbol = int(np.log2(M))

    # Zero-pad to a whole number of symbols
    remainder = len(bits) % bits_per_symbol
    if remainder != 0:
        bits = np.concatenate([bits, np.zeros(bits_per_symbol - remainder, dtype=int)])

    num_symbols = len(bits) // bits_per_symbol
    symbols = np.zeros(num_symbols, dtype=np.complex128)

    # Constellation lookup keyed by integer label
    iq = constellation.i_values + 1j * constellation.q_values

    for i in range(num_symbols):
        chunk = bits[i * bits_per_symbol:(i + 1) * bits_per_symbol]
        symbol_value = int("".join(str(b) for b in chunk), 2)
        symbols[i] = iq[symbol_value]

    return symbols


def demodulate(symbols: NDArray[np.complex128], mod_type: ModulationType) -> NDArray[np.int_]:
    """
    Demodulate complex symbols back to bits via nearest-constellation decision.

    Args:
        symbols: Received complex baseband symbols.
        mod_type: Modulation scheme.

    Returns:
        Recovered bit stream (0/1).
    """
    symbols = np.asarray(symbols, dtype=np.complex128).ravel()
    constellation = get_constellation_points(mod_type)
    M = len(constellation.labels)
    bits_per_symbol = int(np.log2(M))

    iq = constellation.i_values + 1j * constellation.q_values

    bits = np.zeros(len(symbols) * bits_per_symbol, dtype=int)
    for i, sym in enumerate(symbols):
        # Nearest constellation point (minimum Euclidean distance)
        nearest = int(np.argmin(np.abs(iq - sym)))
        sym_bits = [int(b) for b in format(nearest, f"0{bits_per_symbol}b")]
        bits[i * bits_per_symbol:(i + 1) * bits_per_symbol] = sym_bits

    return bits


def calculate_spectral_efficiency(
    mod_type: ModulationType, code_rate: float = 1.0
) -> float:
    """
    Spectral efficiency in bits/s/Hz for a modulation + coding combination.

    For an ideal Nyquist-shaped channel the spectral efficiency equals
    bits_per_symbol * code_rate.

    Args:
        mod_type: Modulation scheme.
        code_rate: FEC code rate in (0, 1]; 1.0 = uncoded.

    Returns:
        Spectral efficiency (bits/s/Hz).
    """
    if not (0.0 < code_rate <= 1.0):
        raise ValueError("code_rate must be in (0, 1]")

    constellation = get_constellation_points(mod_type)
    bits_per_symbol = int(np.log2(len(constellation.labels)))
    return bits_per_symbol * code_rate
