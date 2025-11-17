"""
Pressure/depth sensor model.

Provides accurate depth measurements for underwater navigation.
"""
import numpy as np
from typing import Optional
from numpy.typing import NDArray
from dataclasses import dataclass


@dataclass
class PressureConfig:
    """Pressure sensor configuration."""
    rate_hz: float = 10.0
    depth_noise_std: float = 0.1  # meters
    depth_bias: float = 0.0  # meters
    max_depth: float = 6000.0  # meters

    @classmethod
    def standard(cls) -> 'PressureConfig':
        """Standard commercial depth sensor."""
        return cls(rate_hz=10.0, depth_noise_std=0.1)

    @classmethod
    def high_accuracy(cls) -> 'PressureConfig':
        """High-accuracy depth sensor."""
        return cls(rate_hz=20.0, depth_noise_std=0.01)


class PressureSensorSimulator:
    """Simulates pressure/depth sensor."""

    def __init__(self, config: PressureConfig, seed: Optional[int] = None):
        self.config = config
        self.rng = np.random.default_rng(seed)

    def measure_depth(self, true_depth: float) -> float:
        """
        Measure depth.

        Args:
            true_depth: True depth (negative down, meters)

        Returns:
            Measured depth (negative down, meters)
        """
        noise = self.rng.normal(0, self.config.depth_noise_std)
        return true_depth + self.config.depth_bias + noise
