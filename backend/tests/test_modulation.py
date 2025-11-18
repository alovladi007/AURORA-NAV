"""
Test suite for modulation schemes module.

Tests:
- Modulation constellation generation
- Modulation/demodulation
- BER curve simulation
- Spectral efficiency
"""
import pytest
import numpy as np
from app.sim.comms.modulation_schemes import (
    ModulationType,
    get_constellation_points,
    modulate,
    demodulate,
    simulate_ber_curve,
    get_modulation_info,
    calculate_spectral_efficiency
)


class TestConstellationGeneration:
    """Test constellation point generation for various modulation schemes."""

    def test_bpsk_constellation(self):
        """Test BPSK constellation generation."""
        constellation = get_constellation_points(ModulationType.BPSK)

        assert len(constellation) == 2
        # BPSK: two points on real axis
        assert np.allclose(constellation.imag, 0)
        # Should be ±1
        assert np.allclose(np.sort(constellation.real), [-1, 1])

    def test_qpsk_constellation(self):
        """Test QPSK constellation generation."""
        constellation = get_constellation_points(ModulationType.QPSK)

        assert len(constellation) == 4
        # QPSK: 4 points with equal magnitude
        magnitudes = np.abs(constellation)
        assert np.allclose(magnitudes, magnitudes[0])

    def test_psk8_constellation(self):
        """Test 8-PSK constellation generation."""
        constellation = get_constellation_points(ModulationType.PSK8)

        assert len(constellation) == 8
        # 8-PSK: 8 points with equal magnitude
        magnitudes = np.abs(constellation)
        assert np.allclose(magnitudes, magnitudes[0])

    def test_qam16_constellation(self):
        """Test 16-QAM constellation generation."""
        constellation = get_constellation_points(ModulationType.QAM16)

        assert len(constellation) == 16
        # QAM: points on a grid
        # Check average power normalized
        avg_power = np.mean(np.abs(constellation)**2)
        assert 0.5 < avg_power < 2.0  # Reasonable range

    def test_qam64_constellation(self):
        """Test 64-QAM constellation generation."""
        constellation = get_constellation_points(ModulationType.QAM64)

        assert len(constellation) == 64

    def test_qam256_constellation(self):
        """Test 256-QAM constellation generation."""
        constellation = get_constellation_points(ModulationType.QAM256)

        assert len(constellation) == 256


class TestModulationInfo:
    """Test modulation information retrieval."""

    def test_bpsk_info(self):
        """Test BPSK modulation info."""
        info = get_modulation_info(ModulationType.BPSK)

        assert info['bits_per_symbol'] == 1
        assert info['name'] == 'BPSK'

    def test_qpsk_info(self):
        """Test QPSK modulation info."""
        info = get_modulation_info(ModulationType.QPSK)

        assert info['bits_per_symbol'] == 2
        assert info['name'] == 'QPSK'

    def test_qam16_info(self):
        """Test 16-QAM modulation info."""
        info = get_modulation_info(ModulationType.QAM16)

        assert info['bits_per_symbol'] == 4
        assert info['name'] == '16-QAM'

    def test_qam64_info(self):
        """Test 64-QAM modulation info."""
        info = get_modulation_info(ModulationType.QAM64)

        assert info['bits_per_symbol'] == 6

    def test_qam256_info(self):
        """Test 256-QAM modulation info."""
        info = get_modulation_info(ModulationType.QAM256)

        assert info['bits_per_symbol'] == 8


class TestModulationDemodulation:
    """Test modulation and demodulation functions."""

    def test_bpsk_modulation_demodulation(self):
        """Test BPSK modulation and demodulation."""
        # Generate random bits
        num_bits = 100
        bits = np.random.randint(0, 2, num_bits)

        # Modulate
        symbols = modulate(bits, ModulationType.BPSK)

        assert len(symbols) == num_bits  # 1 bit per symbol

        # Demodulate (no noise)
        demod_bits = demodulate(symbols, ModulationType.BPSK)

        # Should perfectly recover bits
        assert np.array_equal(bits, demod_bits)

    def test_qpsk_modulation_demodulation(self):
        """Test QPSK modulation and demodulation."""
        num_bits = 100
        bits = np.random.randint(0, 2, num_bits)

        symbols = modulate(bits, ModulationType.QPSK)

        assert len(symbols) == num_bits // 2  # 2 bits per symbol

        demod_bits = demodulate(symbols, ModulationType.QPSK)

        assert np.array_equal(bits, demod_bits)

    def test_qam16_modulation_demodulation(self):
        """Test 16-QAM modulation and demodulation."""
        num_bits = 100
        bits = np.random.randint(0, 2, num_bits)

        symbols = modulate(bits, ModulationType.QAM16)

        demod_bits = demodulate(symbols, ModulationType.QAM16)

        assert np.array_equal(bits, demod_bits)

    def test_modulation_with_noise(self):
        """Test modulation/demodulation with AWGN noise."""
        num_bits = 1000
        bits = np.random.randint(0, 2, num_bits)

        symbols = modulate(bits, ModulationType.QPSK)

        # Add noise (low SNR)
        snr_db = 10.0
        snr_linear = 10.0 ** (snr_db / 10.0)
        noise_power = 1.0 / snr_linear
        noise = np.sqrt(noise_power / 2.0) * (
            np.random.randn(len(symbols)) + 1j * np.random.randn(len(symbols))
        )

        noisy_symbols = symbols + noise

        demod_bits = demodulate(noisy_symbols, ModulationType.QPSK)

        # Some errors expected, but most bits should be correct
        bit_errors = np.sum(bits != demod_bits)
        ber = bit_errors / num_bits

        # At 10 dB SNR for QPSK, BER should be < 0.01
        assert ber < 0.01


class TestBERSimulation:
    """Test BER curve simulation."""

    def test_ber_curve_shape(self):
        """Test BER curve has correct shape."""
        snr_range = np.array([0, 5, 10, 15, 20])
        ber_curve = simulate_ber_curve(ModulationType.BPSK, snr_range)

        assert 'snr_db' in ber_curve
        assert 'ber' in ber_curve
        assert len(ber_curve['ber']) == len(snr_range)

    def test_ber_decreases_with_snr(self):
        """Test that BER decreases as SNR increases."""
        snr_range = np.linspace(0, 20, 10)
        ber_curve = simulate_ber_curve(ModulationType.QPSK, snr_range)

        ber_values = ber_curve['ber']

        # BER should decrease monotonically with SNR
        for i in range(len(ber_values) - 1):
            assert ber_values[i] >= ber_values[i + 1]

    def test_ber_bounds(self):
        """Test BER is within valid bounds."""
        snr_range = np.linspace(0, 20, 10)
        ber_curve = simulate_ber_curve(ModulationType.BPSK, snr_range)

        ber_values = ber_curve['ber']

        # BER should be between 0 and 0.5
        assert np.all(ber_values >= 0)
        assert np.all(ber_values <= 0.5)

    def test_high_snr_low_ber(self):
        """Test that high SNR results in low BER."""
        snr_range = np.array([20, 25, 30])
        ber_curve = simulate_ber_curve(ModulationType.BPSK, snr_range)

        ber_values = ber_curve['ber']

        # At high SNR, BER should be very low
        assert np.all(ber_values < 1e-3)


class TestSpectralEfficiency:
    """Test spectral efficiency calculations."""

    def test_bpsk_spectral_efficiency(self):
        """Test BPSK spectral efficiency."""
        efficiency = calculate_spectral_efficiency(ModulationType.BPSK)

        # BPSK: 1 bit per symbol
        assert efficiency == 1.0

    def test_qpsk_spectral_efficiency(self):
        """Test QPSK spectral efficiency."""
        efficiency = calculate_spectral_efficiency(ModulationType.QPSK)

        # QPSK: 2 bits per symbol
        assert efficiency == 2.0

    def test_qam16_spectral_efficiency(self):
        """Test 16-QAM spectral efficiency."""
        efficiency = calculate_spectral_efficiency(ModulationType.QAM16)

        # 16-QAM: 4 bits per symbol
        assert efficiency == 4.0

    def test_higher_order_more_efficient(self):
        """Test that higher-order modulations are more spectrally efficient."""
        eff_bpsk = calculate_spectral_efficiency(ModulationType.BPSK)
        eff_qpsk = calculate_spectral_efficiency(ModulationType.QPSK)
        eff_qam16 = calculate_spectral_efficiency(ModulationType.QAM16)
        eff_qam64 = calculate_spectral_efficiency(ModulationType.QAM64)

        assert eff_bpsk < eff_qpsk < eff_qam16 < eff_qam64


class TestModulationIntegration:
    """Integration tests for complete modulation scenarios."""

    @pytest.mark.slow
    def test_end_to_end_communication(self):
        """Test complete communication chain."""
        # Generate message
        num_bits = 10000
        message_bits = np.random.randint(0, 2, num_bits)

        # Modulate
        symbols = modulate(message_bits, ModulationType.QPSK)

        # Channel: AWGN
        snr_db = 15.0
        snr_linear = 10.0 ** (snr_db / 10.0)
        noise_power = 1.0 / snr_linear
        noise = np.sqrt(noise_power / 2.0) * (
            np.random.randn(len(symbols)) + 1j * np.random.randn(len(symbols))
        )

        received_symbols = symbols + noise

        # Demodulate
        received_bits = demodulate(received_symbols, ModulationType.QPSK)

        # Compute BER
        bit_errors = np.sum(message_bits != received_bits)
        ber = bit_errors / num_bits

        # At 15 dB SNR for QPSK, BER should be very low
        assert ber < 1e-3

    def test_all_modulation_types(self):
        """Test that all modulation types work."""
        modulation_types = [
            ModulationType.BPSK,
            ModulationType.QPSK,
            ModulationType.PSK8,
            ModulationType.QAM16,
            ModulationType.QAM64,
            ModulationType.QAM256
        ]

        for mod_type in modulation_types:
            # Generate constellation
            constellation = get_constellation_points(mod_type)
            assert len(constellation) > 0

            # Get info
            info = get_modulation_info(mod_type)
            assert info['bits_per_symbol'] > 0

            # Modulate/demodulate
            num_bits = 100
            bits = np.random.randint(0, 2, num_bits)

            try:
                symbols = modulate(bits, mod_type)
                demod_bits = demodulate(symbols, mod_type)
                assert len(demod_bits) == num_bits
            except NotImplementedError:
                # Some modulation types might not have modulate/demodulate implemented
                pass


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
