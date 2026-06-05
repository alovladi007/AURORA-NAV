"""
Tests for modulate / demodulate / spectral efficiency against the ACTUAL
modulation_schemes API (ConstellationPoints dataclass + integer-label mapping).

These complement the legacy test_modulation.py, which was written against an
earlier, divergent API shape.
"""
import numpy as np
import pytest

from app.sim.comms.modulation_schemes import (
    ModulationType,
    modulate,
    demodulate,
    calculate_spectral_efficiency,
    get_constellation_points,
)

ALL_MODS = [
    ModulationType.BPSK,
    ModulationType.QPSK,
    ModulationType.PSK8,
    ModulationType.QAM16,
    ModulationType.QAM64,
    ModulationType.QAM256,
]


class TestRoundTrip:
    @pytest.mark.parametrize("mod_type", ALL_MODS)
    def test_noiseless_roundtrip(self, mod_type):
        """Modulate then demodulate recovers the original bits exactly."""
        rng = np.random.default_rng(0)
        bits_per_symbol = int(np.log2(len(get_constellation_points(mod_type).labels)))
        bits = rng.integers(0, 2, bits_per_symbol * 50)

        symbols = modulate(bits, mod_type)
        recovered = demodulate(symbols, mod_type)

        assert np.array_equal(bits, recovered[: len(bits)])

    @pytest.mark.parametrize("mod_type", ALL_MODS)
    def test_symbol_count(self, mod_type):
        bps = int(np.log2(len(get_constellation_points(mod_type).labels)))
        bits = np.zeros(bps * 10, dtype=int)
        assert len(modulate(bits, mod_type)) == 10

    def test_zero_padding(self):
        """Bit streams not a multiple of bits_per_symbol are zero-padded."""
        # QAM16 has 4 bits/symbol; 6 bits -> 2 symbols (padded to 8 bits)
        bits = np.array([1, 0, 1, 1, 0, 1])
        symbols = modulate(bits, ModulationType.QAM16)
        assert len(symbols) == 2


class TestSpectralEfficiency:
    @pytest.mark.parametrize("mod_type,expected", [
        (ModulationType.BPSK, 1),
        (ModulationType.QPSK, 2),
        (ModulationType.PSK8, 3),
        (ModulationType.QAM16, 4),
        (ModulationType.QAM64, 6),
        (ModulationType.QAM256, 8),
    ])
    def test_uncoded(self, mod_type, expected):
        assert calculate_spectral_efficiency(mod_type) == expected

    def test_with_code_rate(self):
        assert calculate_spectral_efficiency(ModulationType.QAM16, 0.5) == 2.0

    def test_invalid_code_rate(self):
        with pytest.raises(ValueError):
            calculate_spectral_efficiency(ModulationType.BPSK, 1.5)
        with pytest.raises(ValueError):
            calculate_spectral_efficiency(ModulationType.BPSK, 0.0)
