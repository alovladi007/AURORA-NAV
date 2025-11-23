"""
Unit tests for underwater communications modules.

Tests:
- Underwater acoustic channel model
- OFDM modem
- Channel coding (Reed-Solomon, Convolutional)
- MAC protocols (ALOHA, CSMA/CA, TDMA)
- Network routing algorithms
- LPI waveforms
"""
import pytest
import numpy as np
import sys
from pathlib import Path

backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))

from app.sim.comms.underwater_channel import UnderwaterChannel, ChannelConfig
from app.sim.comms.modulation import ModulationScheme, calculate_ber
from app.sim.comms.ofdm import OFDMModem, OFDMConfig
from app.sim.comms.channel_coding import ReedSolomonCode, ConvolutionalCode
from app.sim.comms.mac_protocols import AlohaMAC, CSMAMAC, TDMAMAC
from app.sim.comms.lpi_waveforms import generate_dsss, generate_fhss, generate_lfm_chirp


@pytest.mark.communications
@pytest.mark.unit
class TestUnderwaterChannel:
    """Test underwater acoustic channel model."""

    def test_channel_initialization(self):
        """Test channel model initialization."""
        config = ChannelConfig(
            range_m=1000.0,
            depth_m=-50.0,
            frequency_khz=25.0,
            num_paths=5
        )
        channel = UnderwaterChannel(config)
        assert channel.config.range_m == 1000.0
        assert channel.config.num_paths == 5

    def test_path_loss_calculation(self):
        """Test Thorp's absorption formula."""
        config = ChannelConfig(range_m=1000.0, frequency_khz=25.0)
        channel = UnderwaterChannel(config)

        path_loss = channel.calculate_path_loss()
        assert path_loss > 0  # Loss should be positive in dB
        assert path_loss < 200  # Reasonable upper bound

    def test_multipath_generation(self):
        """Test multipath impulse response generation."""
        config = ChannelConfig(
            range_m=500.0,
            depth_m=-30.0,
            frequency_khz=25.0,
            num_paths=3
        )
        channel = UnderwaterChannel(config)

        impulse_response = channel.generate_impulse_response()
        assert len(impulse_response['delays']) == 3
        assert len(impulse_response['amplitudes']) == 3
        assert all(d >= 0 for d in impulse_response['delays'])

    def test_doppler_effect(self):
        """Test Doppler frequency shift calculation."""
        config = ChannelConfig(frequency_khz=25.0)
        channel = UnderwaterChannel(config)

        relative_velocity = 2.0  # m/s
        doppler_shift = channel.calculate_doppler_shift(relative_velocity)

        # f_d = (v/c) * f_c where c ≈ 1500 m/s
        expected = (relative_velocity / 1500.0) * 25000
        assert abs(doppler_shift - expected) < 1.0  # Within 1 Hz

    def test_channel_coherence(self):
        """Test coherence bandwidth calculation."""
        config = ChannelConfig(num_paths=5)
        channel = UnderwaterChannel(config)

        ir = channel.generate_impulse_response()
        coherence_bw = channel.calculate_coherence_bandwidth(ir)

        assert coherence_bw > 0
        assert coherence_bw < 100000  # Reasonable for underwater channels


@pytest.mark.communications
@pytest.mark.unit
class TestOFDMModem:
    """Test OFDM modem implementation."""

    def test_ofdm_initialization(self):
        """Test OFDM modem configuration."""
        config = OFDMConfig(
            num_subcarriers=64,
            cyclic_prefix_length=16,
            modulation='QPSK'
        )
        modem = OFDMModem(config)
        assert modem.config.num_subcarriers == 64
        assert modem.config.cyclic_prefix_length == 16

    def test_ofdm_modulation(self):
        """Test OFDM symbol modulation."""
        config = OFDMConfig(num_subcarriers=64, modulation='QPSK')
        modem = OFDMModem(config)

        # Generate random data bits
        data_bits = np.random.randint(0, 2, 128)  # 64 QPSK symbols = 128 bits

        ofdm_symbol = modem.modulate(data_bits)

        # OFDM symbol length = N + CP
        expected_length = config.num_subcarriers + config.cyclic_prefix_length
        assert len(ofdm_symbol) == expected_length

    def test_ofdm_demodulation(self):
        """Test OFDM symbol demodulation."""
        config = OFDMConfig(num_subcarriers=64, modulation='BPSK')
        modem = OFDMModem(config)

        data_bits = np.random.randint(0, 2, 64)
        tx_symbol = modem.modulate(data_bits)

        # Demodulate without noise
        rx_bits = modem.demodulate(tx_symbol)

        # Should match original bits (no noise)
        assert len(rx_bits) == len(data_bits)
        # Allow small error rate due to numerical precision
        error_rate = np.mean(rx_bits != data_bits)
        assert error_rate < 0.05

    def test_ofdm_with_channel(self):
        """Test OFDM transmission through underwater channel."""
        config = OFDMConfig(num_subcarriers=128, modulation='QPSK')
        modem = OFDMModem(config)

        channel_config = ChannelConfig(range_m=500, num_paths=3)
        channel = UnderwaterChannel(channel_config)

        data_bits = np.random.randint(0, 2, 256)
        tx_symbol = modem.modulate(data_bits)

        # Pass through channel
        rx_symbol = channel.apply_channel(tx_symbol)

        # Equalize and demodulate
        equalized = modem.equalize(rx_symbol, channel.get_frequency_response())
        rx_bits = modem.demodulate(equalized)

        # Check BER is reasonable
        ber = np.mean(rx_bits != data_bits)
        assert ber < 0.5  # Better than random guessing


@pytest.mark.communications
@pytest.mark.unit
class TestChannelCoding:
    """Test forward error correction codes."""

    def test_reed_solomon_encoding(self):
        """Test Reed-Solomon encoding."""
        n, k = 255, 223  # Standard RS code
        rs_code = ReedSolomonCode(n, k)

        message = np.random.randint(0, 256, k)
        codeword = rs_code.encode(message)

        assert len(codeword) == n
        # First k symbols should match message
        assert np.array_equal(codeword[:k], message)

    def test_reed_solomon_error_correction(self):
        """Test Reed-Solomon error correction."""
        n, k = 15, 11  # Smaller code for testing
        rs_code = ReedSolomonCode(n, k)

        message = np.random.randint(0, 16, k)
        codeword = rs_code.encode(message)

        # Introduce errors (up to (n-k)/2)
        num_errors = (n - k) // 2
        error_positions = np.random.choice(n, num_errors, replace=False)
        corrupted = codeword.copy()
        for pos in error_positions:
            corrupted[pos] = (corrupted[pos] + 1) % 16

        # Decode and check correction
        decoded = rs_code.decode(corrupted)
        assert np.array_equal(decoded, message)

    def test_convolutional_encoding(self):
        """Test convolutional code encoding."""
        constraint_length = 7
        code_rate = 0.5  # Rate 1/2
        conv_code = ConvolutionalCode(constraint_length, code_rate)

        message_bits = np.random.randint(0, 2, 100)
        encoded_bits = conv_code.encode(message_bits)

        # Output should be 2x input for rate 1/2
        assert len(encoded_bits) == 2 * len(message_bits)

    def test_viterbi_decoding(self):
        """Test Viterbi algorithm for convolutional decoding."""
        conv_code = ConvolutionalCode(constraint_length=7, code_rate=0.5)

        message_bits = np.random.randint(0, 2, 50)
        encoded_bits = conv_code.encode(message_bits)

        # Add small amount of noise
        noisy_bits = encoded_bits.copy()
        flip_indices = np.random.choice(len(noisy_bits), 5, replace=False)
        noisy_bits[flip_indices] = 1 - noisy_bits[flip_indices]

        # Decode
        decoded_bits = conv_code.decode(noisy_bits)

        # Should recover most or all bits
        error_rate = np.mean(decoded_bits != message_bits)
        assert error_rate < 0.2

    def test_interleaving(self):
        """Test block interleaving for burst error correction."""
        from app.sim.comms.channel_coding import BlockInterleaver

        interleaver = BlockInterleaver(rows=5, cols=10)
        data = np.arange(50)

        interleaved = interleaver.interleave(data)
        deinterleaved = interleaver.deinterleave(interleaved)

        # Should restore original data
        assert np.array_equal(deinterleaved, data)


@pytest.mark.communications
@pytest.mark.unit
class TestMACProtocols:
    """Test Medium Access Control protocols."""

    def test_aloha_throughput(self):
        """Test ALOHA protocol throughput."""
        mac = AlohaMAC(num_nodes=10, packet_rate=0.5)

        # Run simulation
        results = mac.simulate(duration=1000)

        # Pure ALOHA max throughput ≈ 18.4%
        assert 0 < results['throughput'] < 0.25
        assert results['collision_rate'] > 0

    def test_slotted_aloha_improvement(self):
        """Test that slotted ALOHA improves throughput."""
        pure_aloha = AlohaMAC(num_nodes=10, slotted=False)
        slotted_aloha = AlohaMAC(num_nodes=10, slotted=True)

        pure_results = pure_aloha.simulate(duration=1000)
        slotted_results = slotted_aloha.simulate(duration=1000)

        # Slotted should have better throughput
        assert slotted_results['throughput'] > pure_results['throughput']

    def test_csma_carrier_sensing(self):
        """Test CSMA carrier sensing mechanism."""
        mac = CSMAMAC(num_nodes=5)

        # Test carrier sensing
        is_busy = mac.sense_carrier()
        assert isinstance(is_busy, bool)

    def test_csma_collision_avoidance(self):
        """Test CSMA/CA with RTS/CTS."""
        mac = CSMAMAC(num_nodes=10, use_rts_cts=True)

        results = mac.simulate(duration=1000)

        # CSMA/CA should reduce collisions vs ALOHA
        assert results['collision_rate'] < 0.3
        assert results['throughput'] > 0.3

    def test_tdma_no_collisions(self):
        """Test TDMA collision-free access."""
        num_nodes = 8
        mac = TDMAMAC(num_nodes=num_nodes, slot_duration=10)

        results = mac.simulate(duration=1000)

        # TDMA should have zero collisions
        assert results['collision_rate'] == 0
        assert results['throughput'] > 0.5

    def test_tdma_slot_allocation(self):
        """Test TDMA slot allocation."""
        num_nodes = 4
        mac = TDMAMAC(num_nodes=num_nodes)

        # Each node should get a slot
        for node_id in range(num_nodes):
            slot = mac.get_slot_for_node(node_id)
            assert 0 <= slot < num_nodes


@pytest.mark.communications
@pytest.mark.unit
class TestLPIWaveforms:
    """Test Low Probability of Intercept waveforms."""

    def test_dsss_generation(self):
        """Test Direct Sequence Spread Spectrum generation."""
        data_rate = 1000  # bps
        chip_rate = 10000  # cps
        duration = 0.01  # 10ms

        signal = generate_dsss(
            data_rate=data_rate,
            chip_rate=chip_rate,
            duration=duration
        )

        # Signal length should match duration
        sample_rate = chip_rate * 10  # Oversample
        expected_samples = int(duration * sample_rate)
        assert abs(len(signal) - expected_samples) < 100

    def test_dsss_processing_gain(self):
        """Test DSSS processing gain."""
        data_rate = 1000
        chip_rate = 100000

        # Processing gain = chip_rate / data_rate
        expected_gain_linear = chip_rate / data_rate
        expected_gain_db = 10 * np.log10(expected_gain_linear)

        assert expected_gain_db > 15  # Significant spreading

    def test_fhss_generation(self):
        """Test Frequency Hopping Spread Spectrum."""
        carrier_freq = 25000  # 25 kHz
        hop_rate = 100  # hops/second
        num_channels = 10
        duration = 0.1

        signal, hop_pattern = generate_fhss(
            carrier_freq=carrier_freq,
            hop_rate=hop_rate,
            num_channels=num_channels,
            duration=duration
        )

        # Should have hops
        num_hops = int(duration * hop_rate)
        assert len(hop_pattern) == num_hops
        assert all(0 <= h < num_channels for h in hop_pattern)

    def test_lfm_chirp_generation(self):
        """Test Linear Frequency Modulated chirp."""
        f_start = 20000  # 20 kHz
        f_end = 30000    # 30 kHz
        duration = 0.01  # 10 ms

        signal = generate_lfm_chirp(
            f_start=f_start,
            f_end=f_end,
            duration=duration
        )

        # Verify signal generated
        assert len(signal) > 0

        # FFT should show energy across bandwidth
        fft = np.fft.fft(signal)
        power = np.abs(fft) ** 2
        assert np.sum(power) > 0

    def test_chirp_compression(self):
        """Test matched filter compression of chirp."""
        from app.sim.comms.lpi_waveforms import matched_filter

        f_start, f_end = 20000, 30000
        duration = 0.01

        chirp = generate_lfm_chirp(f_start, f_end, duration)

        # Matched filter with itself
        compressed = matched_filter(chirp, chirp)

        # Peak should be at center
        peak_idx = np.argmax(np.abs(compressed))
        center_idx = len(compressed) // 2

        # Allow some tolerance
        assert abs(peak_idx - center_idx) < len(compressed) * 0.1


@pytest.mark.communications
@pytest.mark.unit
class TestNetworkRouting:
    """Test underwater network routing protocols."""

    def test_flooding_algorithm(self):
        """Test flooding routing."""
        from app.sim.comms.routing import FloodingRouter

        # Create simple network topology
        num_nodes = 10
        router = FloodingRouter(num_nodes=num_nodes)

        source = 0
        destination = 9
        packet_id = 1

        # Route packet
        path = router.route(source, destination, packet_id)

        # Flooding explores all paths
        assert destination in path
        assert len(path) > 0

    def test_dijkstra_shortest_path(self):
        """Test Dijkstra's algorithm."""
        from app.sim.comms.routing import DijkstraRouter

        num_nodes = 6
        router = DijkstraRouter(num_nodes=num_nodes)

        # Define topology (adjacency matrix)
        topology = np.array([
            [0, 1, 4, 0, 0, 0],
            [1, 0, 4, 2, 7, 0],
            [4, 4, 0, 3, 5, 0],
            [0, 2, 3, 0, 4, 6],
            [0, 7, 5, 4, 0, 7],
            [0, 0, 0, 6, 7, 0]
        ])
        router.set_topology(topology)

        source = 0
        destination = 5

        path, cost = router.route(source, destination)

        # Should find a path
        assert path[0] == source
        assert path[-1] == destination
        assert cost > 0

    def test_vbf_geographic_routing(self):
        """Test Vector-Based Forwarding."""
        from app.sim.comms.routing import VBFRouter

        num_nodes = 10
        router = VBFRouter(num_nodes=num_nodes)

        # Set node positions (3D)
        positions = np.random.rand(num_nodes, 3) * 1000  # 1km cube
        router.set_positions(positions)

        source = 0
        destination = 9

        path = router.route(source, destination, positions)

        # Should find path toward destination
        assert source in path
        assert destination in path

    def test_dbr_depth_based_routing(self):
        """Test Depth-Based Routing."""
        from app.sim.comms.routing import DBRRouter

        num_nodes = 8
        router = DBRRouter(num_nodes=num_nodes)

        # Set node depths (negative z)
        depths = -np.random.rand(num_nodes) * 100
        depths[0] = -80  # Deep source
        depths[-1] = -10  # Shallow destination
        router.set_depths(depths)

        source = 0
        destination = 7

        path = router.route(source, destination)

        # Should route to progressively shallower nodes
        for i in range(len(path) - 1):
            assert depths[path[i+1]] >= depths[path[i]]


@pytest.mark.communications
@pytest.mark.unit
class TestSpectrumSensing:
    """Test spectrum sensing for cognitive radio."""

    def test_energy_detection(self):
        """Test energy-based spectrum sensing."""
        from app.sim.comms.spectrum_sensing import EnergyDetector

        detector = EnergyDetector(threshold=-90)  # dBm

        # Generate signal + noise
        signal = np.random.randn(1000) + 0.5 * np.sin(2 * np.pi * 0.1 * np.arange(1000))
        noise = np.random.randn(1000) * 0.1

        # Detect signal
        signal_detected = detector.detect(signal + noise)
        noise_detected = detector.detect(noise)

        assert signal_detected is True
        assert noise_detected is False

    def test_feature_detection(self):
        """Test feature-based detection."""
        from app.sim.comms.spectrum_sensing import FeatureDetector

        detector = FeatureDetector()

        # Generate OFDM signal (has cyclic prefix)
        config = OFDMConfig(num_subcarriers=64, cyclic_prefix_length=16)
        modem = OFDMModem(config)
        data = np.random.randint(0, 2, 64)
        ofdm_signal = modem.modulate(data)

        # Should detect OFDM features
        is_ofdm = detector.detect_ofdm(ofdm_signal)
        assert is_ofdm is True

    def test_psd_estimation(self):
        """Test power spectral density estimation."""
        from app.sim.comms.spectrum_sensing import estimate_psd

        # Generate signal at specific frequency
        fs = 48000
        t = np.arange(0, 1, 1/fs)
        freq = 5000
        signal = np.sin(2 * np.pi * freq * t)

        freqs, psd = estimate_psd(signal, fs)

        # Peak should be near 5 kHz
        peak_freq = freqs[np.argmax(psd)]
        assert abs(peak_freq - freq) < fs / len(signal) * 10


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "communications"])
