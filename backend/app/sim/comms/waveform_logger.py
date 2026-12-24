"""
Waveform Logger and Exporter

Exports simulated waveforms and channel data to standard formats:
- GNU Radio compatible binary files (.iq, .cfile)
- HDF5 datasets with metadata
- CSV for simple time-series data
- JSON for configuration and metadata

Enables integration with external tools:
- GNU Radio for signal processing
- MATLAB/Python for analysis
- Custom SDR applications
"""
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
from numpy.typing import NDArray


@dataclass
class WaveformMetadata:
    """Metadata for waveform export."""
    # Signal properties
    sample_rate_hz: float
    center_frequency_hz: float
    num_samples: int
    duration_s: float

    # Data format
    data_type: str  # "complex64", "complex128", "float32"
    byte_order: str  # "little", "big"

    # Simulation info
    timestamp: str
    description: str
    simulation_params: Dict[str, Any]


class WaveformLogger:
    """
    Handles waveform export to various formats.
    """

    def __init__(self, output_dir: str = "./waveform_exports"):
        """
        Initialize waveform logger.

        Args:
            output_dir: Directory for exported files
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_to_gnuradio(
        self,
        waveform: NDArray[np.complex128],
        filename: str,
        metadata: WaveformMetadata,
        file_format: str = "complex64"
    ) -> str:
        """
        Export waveform to GNU Radio compatible format.

        GNU Radio expects:
        - Binary file with interleaved I/Q samples
        - Complex64 (float32 I, float32 Q) or Complex32 (int16 I, int16 Q)
        - Native byte order

        Args:
            waveform: Complex waveform samples
            filename: Output filename (without extension)
            metadata: Waveform metadata
            file_format: "complex64" or "complex32"

        Returns:
            Path to exported file
        """
        # Ensure .cfile extension for GNU Radio
        filepath = self.output_dir / f"{filename}.cfile"

        # Convert to appropriate format
        if file_format == "complex64":
            # 32-bit float I/Q (most common)
            waveform_export = waveform.astype(np.complex64)
        elif file_format == "complex32":
            # 16-bit integer I/Q (scaled)
            # Scale to ±32767
            scale_factor = 32767.0 / max(np.max(np.abs(waveform)), 1e-10)
            waveform_scaled = waveform * scale_factor
            # Create complex with int16 components (GNU Radio doesn't have native int16 complex)
            # We'll write as float32 anyway for compatibility
            waveform_export = waveform_scaled.astype(np.complex64)
        else:
            raise ValueError(f"Unknown format: {file_format}")

        # Write binary file
        with open(filepath, 'wb') as f:
            waveform_export.tofile(f)

        # Write metadata JSON
        metadata_filepath = self.output_dir / f"{filename}.json"
        metadata_dict = asdict(metadata)
        metadata_dict['gnuradio_format'] = file_format
        metadata_dict['file_path'] = str(filepath)

        with open(metadata_filepath, 'w') as f:
            json.dump(metadata_dict, f, indent=2)

        return str(filepath)

    def export_to_hdf5(
        self,
        waveform: NDArray[np.complex128],
        filename: str,
        metadata: WaveformMetadata,
        additional_datasets: Optional[Dict[str, NDArray]] = None
    ) -> str:
        """
        Export waveform to HDF5 format with metadata.

        HDF5 provides:
        - Self-describing format with metadata
        - Compression
        - Multiple datasets in single file

        Args:
            waveform: Complex waveform samples
            filename: Output filename (without extension)
            metadata: Waveform metadata
            additional_datasets: Optional additional data arrays

        Returns:
            Path to exported file
        """
        try:
            import h5py
        except ImportError:
            raise ImportError("h5py required for HDF5 export. Install with: pip install h5py")

        filepath = self.output_dir / f"{filename}.h5"

        with h5py.File(filepath, 'w') as f:
            # Main waveform dataset
            # Store as separate real and imaginary parts for compatibility
            waveform_group = f.create_group('waveform')

            waveform_group.create_dataset(
                'real',
                data=waveform.real,
                compression='gzip',
                compression_opts=9
            )

            waveform_group.create_dataset(
                'imag',
                data=waveform.imag,
                compression='gzip',
                compression_opts=9
            )

            # Also store as complex for convenience (if h5py supports it)
            try:
                waveform_group.create_dataset(
                    'complex',
                    data=waveform,
                    compression='gzip',
                    compression_opts=9
                )
            except Exception:
                pass  # Some h5py versions don't support complex directly

            # Time axis
            time_axis = np.arange(len(waveform)) / metadata.sample_rate_hz
            waveform_group.create_dataset('time_s', data=time_axis)

            # Metadata as attributes
            for key, value in asdict(metadata).items():
                if isinstance(value, dict):
                    # Store dict as JSON string
                    waveform_group.attrs[key] = json.dumps(value)
                else:
                    try:
                        waveform_group.attrs[key] = value
                    except Exception:
                        waveform_group.attrs[key] = str(value)

            # Additional datasets
            if additional_datasets:
                extra_group = f.create_group('additional_data')
                for name, data in additional_datasets.items():
                    extra_group.create_dataset(
                        name,
                        data=data,
                        compression='gzip',
                        compression_opts=9
                    )

        return str(filepath)

    def export_to_csv(
        self,
        waveform: NDArray[np.complex128],
        filename: str,
        metadata: WaveformMetadata
    ) -> str:
        """
        Export waveform to CSV format.

        Columns: time_s, real, imag, magnitude, phase_rad

        Args:
            waveform: Complex waveform samples
            filename: Output filename (without extension)
            metadata: Waveform metadata

        Returns:
            Path to exported file
        """
        filepath = self.output_dir / f"{filename}.csv"

        # Compute derived quantities
        time_axis = np.arange(len(waveform)) / metadata.sample_rate_hz
        magnitude = np.abs(waveform)
        phase = np.angle(waveform)

        # Create CSV content
        header = "time_s,real,imag,magnitude,phase_rad\n"

        with open(filepath, 'w') as f:
            f.write(header)
            for t, sample in zip(time_axis, waveform):
                mag = np.abs(sample)
                ph = np.angle(sample)
                f.write(f"{t:.10e},{sample.real:.10e},{sample.imag:.10e},{mag:.10e},{ph:.10e}\n")

        return str(filepath)

    def export_spectrogram_data(
        self,
        waveform: NDArray[np.complex128],
        filename: str,
        metadata: WaveformMetadata,
        nfft: int = 1024,
        overlap: int = 512
    ) -> str:
        """
        Export spectrogram data for visualization.

        Args:
            waveform: Complex waveform samples
            filename: Output filename (without extension)
            metadata: Waveform metadata
            nfft: FFT size
            overlap: Overlap samples

        Returns:
            Path to exported HDF5 file
        """
        from scipy import signal

        # Compute spectrogram
        frequencies, times, Sxx = signal.spectrogram(
            waveform,
            fs=metadata.sample_rate_hz,
            nperseg=nfft,
            noverlap=overlap,
            return_onesided=False
        )

        # Shift to center DC
        frequencies = np.fft.fftshift(frequencies)
        Sxx = np.fft.fftshift(Sxx, axes=0)

        # Convert to dB
        Sxx_db = 10.0 * np.log10(Sxx + 1e-10)

        # Export to HDF5
        additional_data = {
            'frequencies_hz': frequencies,
            'times_s': times,
            'magnitude_db': Sxx_db
        }

        return self.export_to_hdf5(
            waveform,
            f"{filename}_spectrogram",
            metadata,
            additional_datasets=additional_data
        )


def export_simulation_results(
    transmitted_signal: NDArray[np.complex128],
    received_signal: NDArray[np.complex128],
    channel_impulse_response: NDArray[np.complex128],
    sample_rate_hz: float,
    output_name: str,
    simulation_params: Dict[str, Any],
    output_dir: str = "./waveform_exports"
) -> Dict[str, str]:
    """
    Export complete simulation results including TX, RX, and channel.

    Args:
        transmitted_signal: Transmitted waveform
        received_signal: Received waveform
        channel_impulse_response: Channel impulse response
        sample_rate_hz: Sampling rate
        output_name: Base name for output files
        simulation_params: Simulation parameters
        output_dir: Output directory

    Returns:
        Dictionary of exported file paths
    """
    logger = WaveformLogger(output_dir)

    # Metadata
    timestamp = datetime.now().isoformat()

    tx_metadata = WaveformMetadata(
        sample_rate_hz=sample_rate_hz,
        center_frequency_hz=simulation_params.get('center_frequency_hz', 25000.0),
        num_samples=len(transmitted_signal),
        duration_s=len(transmitted_signal) / sample_rate_hz,
        data_type="complex64",
        byte_order="little",
        timestamp=timestamp,
        description="Transmitted signal",
        simulation_params=simulation_params
    )

    rx_metadata = WaveformMetadata(
        sample_rate_hz=sample_rate_hz,
        center_frequency_hz=simulation_params.get('center_frequency_hz', 25000.0),
        num_samples=len(received_signal),
        duration_s=len(received_signal) / sample_rate_hz,
        data_type="complex64",
        byte_order="little",
        timestamp=timestamp,
        description="Received signal",
        simulation_params=simulation_params
    )

    channel_metadata = WaveformMetadata(
        sample_rate_hz=sample_rate_hz,
        center_frequency_hz=simulation_params.get('center_frequency_hz', 25000.0),
        num_samples=len(channel_impulse_response),
        duration_s=len(channel_impulse_response) / sample_rate_hz,
        data_type="complex64",
        byte_order="little",
        timestamp=timestamp,
        description="Channel impulse response",
        simulation_params=simulation_params
    )

    # Export all signals
    exported_files = {}

    # Transmitted signal
    exported_files['tx_gnuradio'] = logger.export_to_gnuradio(
        transmitted_signal,
        f"{output_name}_tx",
        tx_metadata
    )

    exported_files['tx_hdf5'] = logger.export_to_hdf5(
        transmitted_signal,
        f"{output_name}_tx",
        tx_metadata
    )

    # Received signal
    exported_files['rx_gnuradio'] = logger.export_to_gnuradio(
        received_signal,
        f"{output_name}_rx",
        rx_metadata
    )

    exported_files['rx_hdf5'] = logger.export_to_hdf5(
        received_signal,
        f"{output_name}_rx",
        rx_metadata
    )

    # Channel impulse response
    exported_files['channel_hdf5'] = logger.export_to_hdf5(
        channel_impulse_response,
        f"{output_name}_channel",
        channel_metadata
    )

    # Spectrograms
    try:
        exported_files['tx_spectrogram'] = logger.export_spectrogram_data(
            transmitted_signal,
            f"{output_name}_tx",
            tx_metadata
        )

        exported_files['rx_spectrogram'] = logger.export_spectrogram_data(
            received_signal,
            f"{output_name}_rx",
            rx_metadata
        )
    except Exception as e:
        print(f"Warning: Could not export spectrograms: {e}")

    return exported_files


def load_gnuradio_file(filepath: str, data_type: str = "complex64") -> NDArray[np.complex128]:
    """
    Load GNU Radio binary file.

    Args:
        filepath: Path to .cfile
        data_type: "complex64" or "complex32"

    Returns:
        Complex waveform
    """
    if data_type == "complex64":
        data = np.fromfile(filepath, dtype=np.complex64)
    elif data_type == "complex32":
        # Read as float32 pairs and convert
        data = np.fromfile(filepath, dtype=np.float32)
        # Reshape to I/Q pairs
        data = data[::2] + 1j * data[1::2]
    else:
        raise ValueError(f"Unknown data type: {data_type}")

    return data.astype(np.complex128)


def load_hdf5_file(filepath: str) -> Dict[str, Any]:
    """
    Load HDF5 waveform file.

    Args:
        filepath: Path to .h5 file

    Returns:
        Dictionary with waveform and metadata
    """
    try:
        import h5py
    except ImportError:
        raise ImportError("h5py required. Install with: pip install h5py")

    result = {}

    with h5py.File(filepath, 'r') as f:
        # Load waveform
        if 'waveform/complex' in f:
            result['waveform'] = f['waveform/complex'][:]
        else:
            # Reconstruct from real/imag
            real = f['waveform/real'][:]
            imag = f['waveform/imag'][:]
            result['waveform'] = real + 1j * imag

        # Load time axis if available
        if 'waveform/time_s' in f:
            result['time_s'] = f['waveform/time_s'][:]

        # Load metadata
        result['metadata'] = dict(f['waveform'].attrs)

        # Load additional datasets
        if 'additional_data' in f:
            result['additional_data'] = {}
            for key in f['additional_data'].keys():
                result['additional_data'][key] = f['additional_data'][key][:]

    return result


def create_gnuradio_flowgraph_example(
    input_file: str,
    sample_rate_hz: float,
    center_freq_hz: float
) -> str:
    """
    Generate example GNU Radio Python flowgraph for loading exported waveform.

    Args:
        input_file: Path to .cfile
        sample_rate_hz: Sample rate
        center_freq_hz: Center frequency

    Returns:
        Python code for GNU Radio flowgraph
    """
    code = f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Generated GNU Radio flowgraph for AURORA-NAV waveform
"""

from gnuradio import gr
from gnuradio import blocks
from gnuradio import analog
from gnuradio import filter
from gnuradio.filter import firdes
import sys

class aurora_nav_waveform(gr.top_block):

    def __init__(self):
        gr.top_block.__init__(self, "AURORA-NAV Waveform Replay")

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = {sample_rate_hz}
        self.center_freq = center_freq = {center_freq_hz}

        ##################################################
        # Blocks
        ##################################################

        # File Source
        self.blocks_file_source_0 = blocks.file_source(
            gr.sizeof_gr_complex*1,
            '{input_file}',
            True,  # Repeat
            0,     # Offset
            0      # Length (0 = all)
        )
        self.blocks_file_source_0.set_begin_tag(gr.pmt.PMT_NIL)

        # Throttle (to prevent CPU overload)
        self.blocks_throttle_0 = blocks.throttle(
            gr.sizeof_gr_complex*1,
            samp_rate,
            True
        )

        # QT GUI Frequency Sink (optional - requires gr-qtgui)
        # Uncomment if you have GNU Radio with QT GUI support
        # from gnuradio import qtgui
        # self.qtgui_freq_sink_0 = qtgui.freq_sink_c(
        #     1024,  # FFT size
        #     firdes.WIN_BLACKMAN_hARRIS,
        #     center_freq,
        #     samp_rate,
        #     "AURORA-NAV Waveform",
        #     1
        # )

        ##################################################
        # Connections
        ##################################################
        self.connect((self.blocks_file_source_0, 0), (self.blocks_throttle_0, 0))
        # self.connect((self.blocks_throttle_0, 0), (self.qtgui_freq_sink_0, 0))


def main(top_block_cls=aurora_nav_waveform, options=None):
    tb = top_block_cls()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()
        sys.exit(0)

    import signal
    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    tb.start()
    tb.wait()


if __name__ == '__main__':
    main()
'''
    return code
