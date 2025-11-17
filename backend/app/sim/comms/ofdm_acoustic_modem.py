"""
OFDM Acoustic Modem Simulation

Implements Orthogonal Frequency Division Multiplexing (OFDM) for underwater
acoustic communications with:
- FFT/IFFT baseband processing
- Cyclic prefix for ISI mitigation
- Pilot tones for Doppler estimation and compensation
- Channel estimation
- Integration with underwater acoustic channel

Typical underwater OFDM parameters:
- Bandwidth: 4-12 kHz
- Subcarriers: 256-1024
- Data rates: 350-900 bps @ 1 km
- Cyclic prefix: 1/4 to 1/8 of symbol duration
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import Tuple, List, Optional, Dict, Any
import scipy.signal
import scipy.fft

from app.sim.comms.modulation_schemes import ModulationType, get_constellation_points
from app.sim.comms.underwater_channel import (
    UnderwaterChannelParams,
    simulate_underwater_channel,
    ChannelOutput
)


@dataclass
class OFDMParams:
    """OFDM system parameters."""
    # FFT parameters
    fft_size: int = 512  # Number of FFT points
    num_data_subcarriers: int = 400  # Number of data-carrying subcarriers
    num_pilot_subcarriers: int = 50  # Number of pilot subcarriers
    cp_length: int = 128  # Cyclic prefix length (samples)

    # Modulation
    modulation: ModulationType = ModulationType.QPSK

    # Frequency parameters
    sample_rate_hz: float = 48000.0  # Sampling rate
    center_frequency_khz: float = 25.0  # Carrier frequency

    # Pilot configuration
    pilot_spacing: int = 8  # Insert pilot every N subcarriers
    pilot_value: complex = 1.0 + 0.0j  # Known pilot symbol

    # Frame structure
    symbols_per_frame: int = 20  # Number of OFDM symbols per frame
    preamble_symbols: int = 2  # Training symbols at start


@dataclass
class OFDMFrame:
    """OFDM frame structure."""
    preamble: NDArray[np.complex128]  # Training sequence
    data_symbols: NDArray[np.complex128]  # Data symbols (time domain)
    pilot_symbols: NDArray[np.complex128]  # Pilot symbols
    time_samples: NDArray[np.complex128]  # Complete time-domain frame


@dataclass
class OFDMDemodResult:
    """OFDM demodulation result."""
    data_bits: NDArray[np.uint8]  # Recovered data bits
    channel_estimate: NDArray[np.complex128]  # Estimated channel response
    doppler_estimate_hz: float  # Estimated Doppler shift
    snr_estimate_db: float  # Estimated SNR
    ber: Optional[float] = None  # BER if original bits known


def generate_pilot_pattern(params: OFDMParams) -> NDArray[np.int32]:
    """
    Generate pilot subcarrier indices.

    Args:
        params: OFDM parameters

    Returns:
        Array of pilot subcarrier indices
    """
    # Distribute pilots evenly across data subcarriers
    num_pilots = params.num_pilot_subcarriers
    total_data = params.num_data_subcarriers

    pilot_indices = np.linspace(0, total_data - 1, num_pilots, dtype=int)

    return pilot_indices


def ofdm_modulate(
    data_bits: NDArray[np.uint8],
    params: OFDMParams
) -> OFDMFrame:
    """
    Modulate data bits into OFDM time-domain signal.

    Args:
        data_bits: Input data bits
        params: OFDM parameters

    Returns:
        OFDM frame with time-domain samples
    """
    # Get modulation constellation
    constellation = get_constellation_points(params.modulation)
    M = len(constellation.labels)
    bits_per_symbol = int(np.log2(M))

    # Pad data bits to fit into symbols
    num_symbols_needed = int(np.ceil(len(data_bits) / bits_per_symbol))
    padded_bits = np.pad(data_bits, (0, num_symbols_needed * bits_per_symbol - len(data_bits)))

    # Map bits to symbols
    data_symbols = np.zeros(num_symbols_needed, dtype=np.complex128)
    for i in range(num_symbols_needed):
        bit_chunk = padded_bits[i * bits_per_symbol:(i + 1) * bits_per_symbol]
        symbol_idx = int(''.join(map(str, bit_chunk)), 2)
        data_symbols[i] = constellation.i_values[symbol_idx] + 1j * constellation.q_values[symbol_idx]

    # Determine pilot positions
    pilot_indices = generate_pilot_pattern(params)

    # Organize into OFDM symbols
    num_data_per_symbol = params.num_data_subcarriers - params.num_pilot_subcarriers
    num_ofdm_symbols = int(np.ceil(len(data_symbols) / num_data_per_symbol))

    # Generate preamble (known sequence for synchronization and channel estimation)
    preamble_freq = np.zeros(params.fft_size, dtype=np.complex128)
    # Use Zadoff-Chu sequence for preamble (good autocorrelation properties)
    zc_length = params.num_data_subcarriers
    u = 1  # Root index
    zc_seq = np.exp(-1j * np.pi * u * np.arange(zc_length)**2 / zc_length)

    # Place in middle of spectrum
    start_idx = (params.fft_size - params.num_data_subcarriers) // 2
    preamble_freq[start_idx:start_idx + zc_length] = zc_seq

    # IFFT for preamble
    preamble_time = scipy.fft.ifft(preamble_freq)
    preamble_with_cp = np.concatenate([preamble_time[-params.cp_length:], preamble_time])

    # Replicate preamble
    preamble_full = np.tile(preamble_with_cp, params.preamble_symbols)

    # Generate data OFDM symbols
    time_symbols = []
    symbol_idx = 0

    for ofdm_sym_idx in range(num_ofdm_symbols):
        # Frequency-domain symbol
        freq_symbol = np.zeros(params.fft_size, dtype=np.complex128)

        # Place data and pilots
        data_counter = 0
        for sub_idx in range(params.num_data_subcarriers):
            actual_sub_idx = start_idx + sub_idx

            if sub_idx in pilot_indices:
                # Pilot subcarrier
                freq_symbol[actual_sub_idx] = params.pilot_value
            else:
                # Data subcarrier
                if symbol_idx < len(data_symbols):
                    freq_symbol[actual_sub_idx] = data_symbols[symbol_idx]
                    symbol_idx += 1
                data_counter += 1

        # IFFT
        time_symbol = scipy.fft.ifft(freq_symbol)

        # Add cyclic prefix
        time_symbol_with_cp = np.concatenate([time_symbol[-params.cp_length:], time_symbol])

        time_symbols.append(time_symbol_with_cp)

    # Concatenate all
    data_symbols_time = np.concatenate(time_symbols)

    # Complete frame
    complete_frame = np.concatenate([preamble_full, data_symbols_time])

    return OFDMFrame(
        preamble=preamble_full,
        data_symbols=data_symbols_time,
        pilot_symbols=np.zeros(0),  # Not separately stored
        time_samples=complete_frame
    )


def estimate_doppler_from_pilots(
    rx_pilots: NDArray[np.complex128],
    tx_pilots: NDArray[np.complex128],
    symbol_duration_s: float,
    carrier_freq_hz: float
) -> float:
    """
    Estimate Doppler shift from pilot tones.

    Uses phase rotation between consecutive pilot symbols.

    Args:
        rx_pilots: Received pilot symbols (time series)
        tx_pilots: Transmitted pilot symbols
        symbol_duration_s: Duration of one OFDM symbol
        carrier_freq_hz: Carrier frequency

    Returns:
        Estimated Doppler shift in Hz
    """
    if len(rx_pilots) < 2 or len(tx_pilots) < 2:
        return 0.0

    # Compute phase rotation
    phase_diff = np.angle(rx_pilots[1:] * np.conj(rx_pilots[:-1]))
    avg_phase_diff = np.mean(phase_diff)

    # Convert to frequency offset
    freq_offset_hz = avg_phase_diff / (2.0 * np.pi * symbol_duration_s)

    # This is the Doppler shift
    doppler_hz = freq_offset_hz

    return doppler_hz


def compensate_doppler(
    signal: NDArray[np.complex128],
    doppler_hz: float,
    sample_rate_hz: float,
    carrier_freq_hz: float
) -> NDArray[np.complex128]:
    """
    Compensate for Doppler shift in time-domain signal.

    Args:
        signal: Time-domain signal
        doppler_hz: Estimated Doppler shift
        sample_rate_hz: Sampling rate
        carrier_freq_hz: Carrier frequency

    Returns:
        Doppler-compensated signal
    """
    t = np.arange(len(signal)) / sample_rate_hz
    compensation = np.exp(-1j * 2.0 * np.pi * doppler_hz * t)

    return signal * compensation


def ofdm_demodulate(
    rx_signal: NDArray[np.complex128],
    params: OFDMParams,
    tx_frame: Optional[OFDMFrame] = None
) -> OFDMDemodResult:
    """
    Demodulate OFDM signal and recover data bits.

    Args:
        rx_signal: Received time-domain signal
        params: OFDM parameters
        tx_frame: Original transmitted frame (for BER calculation)

    Returns:
        Demodulation result with data bits and estimates
    """
    # Simplified demodulation (assumes perfect synchronization)
    # In practice, would need frame detection, timing sync, etc.

    symbol_length = params.fft_size + params.cp_length
    preamble_length = symbol_length * params.preamble_symbols

    # Skip preamble
    data_start = preamble_length

    # Extract OFDM symbols
    num_symbols = (len(rx_signal) - data_start) // symbol_length

    # Get constellation
    constellation = get_constellation_points(params.modulation)
    M = len(constellation.labels)
    bits_per_symbol = int(np.log2(M))

    pilot_indices = generate_pilot_pattern(params)
    start_idx = (params.fft_size - params.num_data_subcarriers) // 2

    recovered_symbols = []
    channel_estimates = []

    for sym_idx in range(num_symbols):
        # Extract symbol
        sym_start = data_start + sym_idx * symbol_length
        sym_end = sym_start + symbol_length

        if sym_end > len(rx_signal):
            break

        rx_sym = rx_signal[sym_start:sym_end]

        # Remove cyclic prefix
        rx_sym_no_cp = rx_sym[params.cp_length:]

        # FFT
        freq_sym = scipy.fft.fft(rx_sym_no_cp)

        # Extract pilots for channel estimation
        pilot_rx = []
        for pilot_idx in pilot_indices:
            actual_idx = start_idx + pilot_idx
            pilot_rx.append(freq_sym[actual_idx])

        # Simple channel estimate from pilots (assume flat per pilot)
        if len(pilot_rx) > 0:
            avg_channel = np.mean(np.array(pilot_rx) / params.pilot_value)
            channel_estimates.append(avg_channel)

        # Extract data subcarriers and equalize
        for sub_idx in range(params.num_data_subcarriers):
            actual_sub_idx = start_idx + sub_idx

            if sub_idx not in pilot_indices:
                # Data subcarrier
                rx_data = freq_sym[actual_sub_idx]

                # Simple equalization (zero-forcing)
                if len(channel_estimates) > 0:
                    eq_data = rx_data / channel_estimates[-1]
                else:
                    eq_data = rx_data

                # Nearest-neighbor detection
                distances = np.abs(constellation.i_values + 1j * constellation.q_values - eq_data)
                symbol_idx = np.argmin(distances)

                recovered_symbols.append(symbol_idx)

    # Convert symbols to bits
    recovered_bits = []
    for sym in recovered_symbols:
        bits_str = format(sym, f'0{bits_per_symbol}b')
        recovered_bits.extend([int(b) for b in bits_str])

    recovered_bits = np.array(recovered_bits, dtype=np.uint8)

    # Channel estimate
    if len(channel_estimates) > 0:
        avg_channel_est = np.mean(channel_estimates)
    else:
        avg_channel_est = 1.0 + 0.0j

    # Doppler estimate (simplified - would use preamble or pilots)
    doppler_estimate = 0.0  # Placeholder

    # SNR estimate
    snr_estimate_db = 20.0  # Placeholder

    return OFDMDemodResult(
        data_bits=recovered_bits,
        channel_estimate=np.array([avg_channel_est]),
        doppler_estimate_hz=doppler_estimate,
        snr_estimate_db=snr_estimate_db
    )


def simulate_ofdm_acoustic_link(
    data_bits: NDArray[np.uint8],
    ofdm_params: OFDMParams,
    channel_params: UnderwaterChannelParams,
    add_doppler: bool = True
) -> Dict[str, Any]:
    """
    Simulate complete OFDM acoustic link through underwater channel.

    Args:
        data_bits: Data bits to transmit
        ofdm_params: OFDM parameters
        channel_params: Underwater channel parameters
        add_doppler: Whether to add Doppler effects

    Returns:
        Dictionary with simulation results
    """
    # Modulate
    tx_frame = ofdm_modulate(data_bits, ofdm_params)

    # Apply Doppler if requested
    if add_doppler and channel_params.relative_velocity_ms != 0.0:
        carrier_freq_hz = ofdm_params.center_frequency_khz * 1000.0
        c_sound = 1500.0
        doppler_factor = 1.0 + (channel_params.relative_velocity_ms / c_sound)

        # Resample to simulate Doppler (simplified)
        # In practice, would use fractional resampling
        tx_signal_doppler = tx_frame.time_samples
    else:
        tx_signal_doppler = tx_frame.time_samples

    # Pass through underwater channel
    channel_output = simulate_underwater_channel(
        tx_signal_doppler,
        ofdm_params.sample_rate_hz,
        channel_params
    )

    # Demodulate
    rx_result = ofdm_demodulate(
        channel_output.rx_signal,
        ofdm_params,
        tx_frame
    )

    # Compute BER
    min_len = min(len(data_bits), len(rx_result.data_bits))
    bit_errors = np.sum(data_bits[:min_len] != rx_result.data_bits[:min_len])
    ber = bit_errors / min_len if min_len > 0 else 0.0

    # Compute throughput
    symbol_duration = (ofdm_params.fft_size + ofdm_params.cp_length) / ofdm_params.sample_rate_hz
    bits_per_symbol = int(np.log2(len(get_constellation_points(ofdm_params.modulation).labels)))
    num_data_per_symbol = ofdm_params.num_data_subcarriers - ofdm_params.num_pilot_subcarriers

    data_rate_bps = (num_data_per_symbol * bits_per_symbol) / symbol_duration

    return {
        "ber": float(ber),
        "bit_errors": int(bit_errors),
        "total_bits": int(min_len),
        "data_rate_bps": float(data_rate_bps),
        "data_rate_kbps": float(data_rate_bps / 1000.0),
        "snr_db": float(channel_output.snr_db),
        "transmission_loss_db": float(channel_output.transmission_loss_db),
        "doppler_estimate_hz": float(rx_result.doppler_estimate_hz),
        "channel_estimate_magnitude": float(np.abs(rx_result.channel_estimate[0])),
        "ofdm_params": {
            "fft_size": ofdm_params.fft_size,
            "num_data_subcarriers": ofdm_params.num_data_subcarriers,
            "num_pilot_subcarriers": ofdm_params.num_pilot_subcarriers,
            "modulation": ofdm_params.modulation.value,
            "symbol_duration_ms": symbol_duration * 1000.0
        },
        "channel_params": {
            "range_m": channel_params.range_m,
            "frequency_khz": channel_params.frequency_khz,
            "delay_spread_ms": channel_params.delay_spread_ms
        }
    }


def get_ofdm_info(params: OFDMParams) -> Dict[str, Any]:
    """
    Get information about OFDM configuration.

    Args:
        params: OFDM parameters

    Returns:
        Dictionary with OFDM system info
    """
    symbol_duration = (params.fft_size + params.cp_length) / params.sample_rate_hz
    subcarrier_spacing = params.sample_rate_hz / params.fft_size

    constellation = get_constellation_points(params.modulation)
    bits_per_symbol = int(np.log2(len(constellation.labels)))
    num_data_per_symbol = params.num_data_subcarriers - params.num_pilot_subcarriers

    data_rate_bps = (num_data_per_symbol * bits_per_symbol) / symbol_duration

    return {
        "fft_size": params.fft_size,
        "num_data_subcarriers": params.num_data_subcarriers,
        "num_pilot_subcarriers": params.num_pilot_subcarriers,
        "num_data_carrying": num_data_per_symbol,
        "cp_length": params.cp_length,
        "cp_overhead_percent": (params.cp_length / params.fft_size) * 100.0,
        "modulation": params.modulation.value,
        "bits_per_symbol": bits_per_symbol,
        "symbol_duration_ms": symbol_duration * 1000.0,
        "subcarrier_spacing_hz": subcarrier_spacing,
        "total_bandwidth_hz": params.num_data_subcarriers * subcarrier_spacing,
        "theoretical_data_rate_bps": data_rate_bps,
        "theoretical_data_rate_kbps": data_rate_bps / 1000.0,
        "sample_rate_hz": params.sample_rate_hz,
        "center_frequency_khz": params.center_frequency_khz
    }
