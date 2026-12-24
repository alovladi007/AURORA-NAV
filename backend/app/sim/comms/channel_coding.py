"""
Forward Error Correction (FEC) Channel Coding

Implements:
- Reed-Solomon codes for burst error correction
- Convolutional codes with Viterbi decoding
- Simple LDPC code hooks (placeholder for future)
- BER performance comparison (coded vs uncoded)
"""
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray

try:
    # Try to import Reed-Solomon library if available
    from reedsolo import RSCodec
    HAS_REEDSOLO = True
except ImportError:
    HAS_REEDSOLO = False


class FECType(str, Enum):
    """Forward error correction types."""
    NONE = "none"
    RS = "rs"  # Reed-Solomon
    CONV = "conv"  # Convolutional
    LDPC = "ldpc"  # Low-Density Parity Check (placeholder)


@dataclass
class RSConfig:
    """Reed-Solomon code configuration."""
    n: int = 255  # Codeword length (symbols)
    k: int = 223  # Message length (symbols)
    symbol_size: int = 8  # Bits per symbol

    @property
    def code_rate(self) -> float:
        """Code rate k/n."""
        return self.k / self.n

    @property
    def num_parity_symbols(self) -> int:
        """Number of parity symbols."""
        return self.n - self.k

    @property
    def correction_capability(self) -> int:
        """Number of symbol errors that can be corrected."""
        return (self.n - self.k) // 2


@dataclass
class ConvCodeConfig:
    """Convolutional code configuration."""
    constraint_length: int = 7  # K (number of shift register stages)
    code_rate_num: int = 1  # Numerator of code rate
    code_rate_den: int = 2  # Denominator of code rate
    generator_polynomials: Tuple[int, ...] = (0o171, 0o133)  # Octal generator polynomials

    @property
    def code_rate(self) -> float:
        """Code rate."""
        return self.code_rate_num / self.code_rate_den

    @property
    def num_states(self) -> int:
        """Number of trellis states."""
        return 2 ** (self.constraint_length - 1)


@dataclass
class FECResult:
    """FEC encoding/decoding result."""
    success: bool
    encoded_data: Optional[bytes] = None
    decoded_data: Optional[bytes] = None
    num_errors_corrected: Optional[int] = None
    error_message: Optional[str] = None


# ============================================================================
# Reed-Solomon Implementation
# ============================================================================

def rs_encode(data: bytes, config: RSConfig) -> FECResult:
    """
    Encode data using Reed-Solomon code.

    Args:
        data: Input data bytes
        config: RS configuration

    Returns:
        Encoding result with encoded data
    """
    if not HAS_REEDSOLO:
        return FECResult(
            success=False,
            error_message="reedsolo library not installed. Install with: pip install reedsolo"
        )

    try:
        # Create RS codec
        # reedsolo uses (n-k) as the number of error correction symbols
        rs = RSCodec(config.num_parity_symbols, nsize=config.n)

        # Encode
        encoded = rs.encode(data)

        return FECResult(
            success=True,
            encoded_data=bytes(encoded)
        )

    except Exception as e:
        return FECResult(
            success=False,
            error_message=f"RS encoding failed: {str(e)}"
        )


def rs_decode(encoded_data: bytes, config: RSConfig) -> FECResult:
    """
    Decode Reed-Solomon encoded data.

    Args:
        encoded_data: Encoded data (possibly with errors)
        config: RS configuration

    Returns:
        Decoding result with corrected data
    """
    if not HAS_REEDSOLO:
        return FECResult(
            success=False,
            error_message="reedsolo library not installed"
        )

    try:
        rs = RSCodec(config.num_parity_symbols, nsize=config.n)

        # Decode (returns original data + number of corrected errors)
        decoded, decoded_full, errata_pos = rs.decode(encoded_data, return_full=True)

        num_errors = len(errata_pos) if errata_pos is not None else 0

        return FECResult(
            success=True,
            decoded_data=bytes(decoded),
            num_errors_corrected=num_errors
        )

    except Exception as e:
        return FECResult(
            success=False,
            error_message=f"RS decoding failed: {str(e)}"
        )


# ============================================================================
# Convolutional Code Implementation
# ============================================================================

def conv_encode(bits: NDArray[np.uint8], config: ConvCodeConfig) -> NDArray[np.uint8]:
    """
    Encode bits using convolutional code.

    Implements a simple shift-register based encoder.

    Args:
        bits: Input bit array
        config: Convolutional code configuration

    Returns:
        Encoded bit array (rate 1/2 produces 2x bits)
    """
    K = config.constraint_length
    num_generators = len(config.generator_polynomials)

    # Initialize shift register
    shift_reg = np.zeros(K, dtype=np.uint8)

    # Output array
    output_bits = []

    for bit in bits:
        # Shift in new bit
        shift_reg = np.roll(shift_reg, 1)
        shift_reg[0] = bit

        # Compute outputs for each generator polynomial
        for gen_poly in config.generator_polynomials:
            # Apply generator polynomial (bitwise AND with shift register)
            output_bit = 0
            for i in range(K):
                if (gen_poly >> i) & 1:
                    output_bit ^= shift_reg[i]
            output_bits.append(output_bit)

    return np.array(output_bits, dtype=np.uint8)


def conv_decode_viterbi(
    received_bits: NDArray[np.uint8],
    config: ConvCodeConfig
) -> NDArray[np.uint8]:
    """
    Decode convolutional code using Viterbi algorithm.

    Implements hard-decision Viterbi decoding.

    Args:
        received_bits: Received (possibly corrupted) encoded bits
        config: Convolutional code configuration

    Returns:
        Decoded bit array
    """
    K = config.constraint_length
    num_states = config.num_states
    num_generators = len(config.generator_polynomials)

    # Number of input bits
    num_encoded_bits = len(received_bits)
    num_symbols = num_encoded_bits // num_generators
    num_input_bits = num_symbols  # For rate 1/2

    # Precompute outputs for all state transitions
    # outputs[state][input_bit] = (next_state, output_bits)
    outputs = {}
    for state in range(num_states):
        outputs[state] = {}
        for input_bit in [0, 1]:
            # Simulate encoder for this state and input
            shift_reg = np.zeros(K, dtype=np.uint8)

            # Set shift register to current state
            for i in range(K-1):
                shift_reg[i+1] = (state >> i) & 1

            # Shift in input bit
            shift_reg[0] = input_bit

            # Compute output
            output_bits_list = []
            for gen_poly in config.generator_polynomials:
                output_bit = 0
                for i in range(K):
                    if (gen_poly >> i) & 1:
                        output_bit ^= shift_reg[i]
                output_bits_list.append(output_bit)

            # Next state
            next_state = 0
            for i in range(K-1):
                next_state |= (shift_reg[i] << i)

            outputs[state][input_bit] = (next_state, tuple(output_bits_list))

    # Viterbi algorithm
    # path_metrics[state] = accumulated metric
    path_metrics = np.full(num_states, np.inf)
    path_metrics[0] = 0.0  # Start at state 0

    # survivor_paths[state] = list of (state, input_bit) pairs
    survivor_paths = {state: [] for state in range(num_states)}

    # Process received symbols
    for symbol_idx in range(num_symbols):
        # Get received bits for this symbol
        rx_bits = received_bits[symbol_idx * num_generators:(symbol_idx + 1) * num_generators]

        # New path metrics
        new_metrics = np.full(num_states, np.inf)
        new_paths = {state: [] for state in range(num_states)}

        # For each current state
        for state in range(num_states):
            if path_metrics[state] == np.inf:
                continue

            # Try both input bits
            for input_bit in [0, 1]:
                next_state, expected_output = outputs[state][input_bit]

                # Compute Hamming distance (branch metric)
                branch_metric = sum([rx_bits[i] != expected_output[i] for i in range(num_generators)])

                # Update path metric
                new_metric = path_metrics[state] + branch_metric

                # Keep best path to next_state
                if new_metric < new_metrics[next_state]:
                    new_metrics[next_state] = new_metric
                    new_paths[next_state] = survivor_paths[state] + [(state, input_bit)]

        path_metrics = new_metrics
        survivor_paths = new_paths

    # Traceback: find state with best metric
    best_state = np.argmin(path_metrics)
    best_path = survivor_paths[best_state]

    # Extract decoded bits
    decoded_bits = np.array([input_bit for _, input_bit in best_path], dtype=np.uint8)

    return decoded_bits


# ============================================================================
# BER Performance with FEC
# ============================================================================

def simulate_ber_with_fec(
    snr_db: float,
    fec_type: FECType,
    num_bits: int = 10000,
    config: Optional[Any] = None,
    seed: int = 42
) -> Tuple[float, float]:
    """
    Simulate BER with FEC coding.

    Args:
        snr_db: Signal-to-noise ratio
        fec_type: FEC type
        num_bits: Number of information bits
        config: FEC configuration
        seed: Random seed

    Returns:
        (uncoded_ber, coded_ber) tuple
    """
    rng = np.random.RandomState(seed)

    # Generate random bits
    info_bits = rng.randint(0, 2, num_bits).astype(np.uint8)

    # Encode
    if fec_type == FECType.CONV:
        if config is None:
            config = ConvCodeConfig()
        encoded_bits = conv_encode(info_bits, config)
    else:
        # No encoding (or unsupported)
        encoded_bits = info_bits

    # BPSK modulation: 0 -> -1, 1 -> +1
    tx_symbols = 2.0 * encoded_bits.astype(float) - 1.0

    # AWGN channel
    snr_linear = 10.0 ** (snr_db / 10.0)
    noise_std = 1.0 / np.sqrt(snr_linear)
    rx_symbols = tx_symbols + rng.normal(0, noise_std, len(tx_symbols))

    # Hard decision
    rx_bits = (rx_symbols > 0).astype(np.uint8)

    # Uncoded BER (on encoded bits)
    uncoded_ber = np.mean(encoded_bits != rx_bits)

    # Decode
    if fec_type == FECType.CONV:
        decoded_bits = conv_decode_viterbi(rx_bits, config)
        # Trim to original length
        decoded_bits = decoded_bits[:num_bits]
    else:
        decoded_bits = rx_bits[:num_bits]

    # Coded BER (on information bits)
    coded_ber = np.mean(info_bits != decoded_bits)

    return float(uncoded_ber), float(coded_ber)


def compare_fec_ber_curves(
    fec_types: List[FECType],
    snr_db_range: NDArray[np.float64],
    num_bits: int = 10000
) -> Dict[str, Any]:
    """
    Compare BER curves for different FEC schemes.

    Args:
        fec_types: List of FEC types to compare
        snr_db_range: Range of SNR values
        num_bits: Number of bits per point

    Returns:
        Dictionary with BER curves for each FEC type
    """
    results = {}

    for fec_type in fec_types:
        uncoded_bers = []
        coded_bers = []

        for snr_db in snr_db_range:
            uncoded_ber, coded_ber = simulate_ber_with_fec(
                snr_db, fec_type, num_bits, seed=42
            )
            uncoded_bers.append(uncoded_ber)
            coded_bers.append(coded_ber)

        results[fec_type.value] = {
            "snr_db": snr_db_range.tolist(),
            "uncoded_ber": uncoded_bers,
            "coded_ber": coded_bers,
            "coding_gain_db": None  # Computed below
        }

    # Compute coding gain (SNR difference for same BER, e.g., at 10^-3)
    target_ber = 1e-3
    for fec_type in fec_types:
        if fec_type == FECType.NONE:
            continue

        coded_bers = results[fec_type.value]["coded_ber"]
        uncoded_bers = results[fec_type.value]["uncoded_ber"]

        # Find SNR where coded BER crosses target
        coded_idx = np.argmin(np.abs(np.array(coded_bers) - target_ber))
        uncoded_idx = np.argmin(np.abs(np.array(uncoded_bers) - target_ber))

        if coded_idx < len(snr_db_range) and uncoded_idx < len(snr_db_range):
            coding_gain = snr_db_range[uncoded_idx] - snr_db_range[coded_idx]
            results[fec_type.value]["coding_gain_db"] = float(coding_gain)

    return results


def get_fec_info(fec_type: FECType, config: Optional[Any] = None) -> Dict[str, Any]:
    """
    Get information about an FEC scheme.

    Args:
        fec_type: FEC type
        config: FEC configuration

    Returns:
        Dictionary with FEC parameters
    """
    if fec_type == FECType.RS:
        if config is None:
            config = RSConfig()
        return {
            "type": fec_type.value,
            "name": "Reed-Solomon",
            "n": config.n,
            "k": config.k,
            "code_rate": config.code_rate,
            "correction_capability_symbols": config.correction_capability,
            "overhead_percent": (1.0 - config.code_rate) * 100.0,
            "burst_error_capable": True
        }

    elif fec_type == FECType.CONV:
        if config is None:
            config = ConvCodeConfig()
        return {
            "type": fec_type.value,
            "name": "Convolutional (Viterbi)",
            "constraint_length": config.constraint_length,
            "code_rate": config.code_rate,
            "num_states": config.num_states,
            "overhead_percent": (1.0 / config.code_rate - 1.0) * 100.0,
            "soft_decision_capable": False  # This implementation is hard-decision only
        }

    elif fec_type == FECType.LDPC:
        return {
            "type": fec_type.value,
            "name": "LDPC (placeholder)",
            "status": "not_implemented",
            "note": "LDPC codes are planned for future implementation"
        }

    else:
        return {
            "type": fec_type.value,
            "name": "None",
            "code_rate": 1.0,
            "overhead_percent": 0.0
        }
