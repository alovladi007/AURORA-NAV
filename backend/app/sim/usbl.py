"""
USBL (Ultra-Short Baseline) positioning system.

Ship-mounted system that measures range and bearing to underwater vehicle.
Typical accuracy: 1-5m or ~1% of range.
"""
import numpy as np
from typing import Tuple, Optional
from numpy.typing import NDArray
from dataclasses import dataclass

from app.sim.utils import compute_range, compute_bearing_elevation


@dataclass
class USBLConfig:
    """USBL system configuration."""
    rate_hz: float = 1.0
    range_error_fraction: float = 0.01  # 1% of range
    bearing_error_std_deg: float = 0.5  # degrees
    elevation_error_std_deg: float = 0.5  # degrees
    max_range_m: float = 5000.0  # meters

    @classmethod
    def standard(cls) -> 'USBLConfig':
        return cls()


class USBLSimulator:
    """Simulates USBL positioning."""

    def __init__(self,
                 transponder_position: NDArray[np.float64],
                 config: USBLConfig,
                 seed: Optional[int] = None):
        """
        Initialize USBL.

        Args:
            transponder_position: USBL head position (typically on ship)
            config: USBL configuration
            seed: Random seed
        """
        self.transponder_position = transponder_position
        self.config = config
        self.rng = np.random.default_rng(seed)

    def measure(self,
                vehicle_position: NDArray[np.float64]) -> Tuple[Optional[float],
                                                                 Optional[float],
                                                                 Optional[float],
                                                                 bool]:
        """
        Measure range, bearing, elevation to vehicle.

        Args:
            vehicle_position: Vehicle position [x, y, z]

        Returns:
            Tuple of (range, bearing, elevation, valid)
            range: Distance in meters
            bearing: Horizontal angle in radians
            elevation: Vertical angle in radians
            valid: Whether measurement succeeded
        """
        # True range
        true_range = compute_range(self.transponder_position, vehicle_position)

        if true_range > self.config.max_range_m:
            return None, None, None, False

        # True bearing and elevation
        true_bearing, true_elevation = compute_bearing_elevation(
            self.transponder_position,
            vehicle_position
        )

        # Add errors
        range_noise = self.rng.normal(0, self.config.range_error_fraction * true_range)
        bearing_noise = np.radians(self.rng.normal(0, self.config.bearing_error_std_deg))
        elevation_noise = np.radians(self.rng.normal(0, self.config.elevation_error_std_deg))

        range_meas = true_range + range_noise
        bearing_meas = true_bearing + bearing_noise
        elevation_meas = true_elevation + elevation_noise

        return range_meas, bearing_meas, elevation_meas, True

    def compute_position_from_measurement(self,
                                           range_meas: float,
                                           bearing_meas: float,
                                           elevation_meas: float) -> NDArray[np.float64]:
        """
        Convert USBL measurement to position estimate.

        Args:
            range_meas, bearing_meas, elevation_meas: Measurements

        Returns:
            Estimated position [x, y, z]
        """
        # Horizontal distance
        horiz_dist = range_meas * np.cos(elevation_meas)

        # Position relative to transponder
        delta_north = horiz_dist * np.cos(bearing_meas)
        delta_east = horiz_dist * np.sin(bearing_meas)
        delta_down = -range_meas * np.sin(elevation_meas)

        return self.transponder_position + np.array([delta_north, delta_east, delta_down])
