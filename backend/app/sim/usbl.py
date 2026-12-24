"""
USBL (Ultra-Short Baseline) positioning system.

Ship-mounted system that measures range and bearing to underwater vehicle.
Typical accuracy: 1-5m or ~1% of range.
"""
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import numpy as np
from numpy.typing import NDArray

from app.sim.utils import compute_bearing_elevation, compute_range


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


def simulate_usbl_positioning(num_fixes: int = 100,
                               baseline_length: float = 0.5,
                               range_noise: float = 0.1,
                               bearing_noise_deg: float = 1.0,
                               seed: int = 42) -> Dict[str, Any]:
    """
    Simulate USBL positioning of an AUV on a circular survey pattern.

    A surface-vessel transceiver at the origin measures range, azimuth, and
    elevation to the vehicle; noisy spherical measurements are converted back
    to Cartesian fixes. Angle noise dominates error growth with range, which
    is the defining USBL characteristic (~1% of slant range).

    Returns a dict shaped for the frontend USBL page.
    """
    rng = np.random.default_rng(seed)
    num_fixes = int(np.clip(num_fixes, 10, 2000))

    transceiver = np.zeros(3)
    radius = 100.0
    depth = -50.0

    theta = np.linspace(0.0, 2.0 * np.pi, num_fixes)
    true_x = radius * np.cos(theta)
    true_y = radius * np.sin(theta)
    true_z = np.full(num_fixes, depth)

    bearing_noise_rad = np.radians(bearing_noise_deg)

    true_ranges = np.sqrt(true_x ** 2 + true_y ** 2 + true_z ** 2)
    true_azimuth = np.arctan2(true_y, true_x)
    horizontal = np.hypot(true_x, true_y)
    true_elevation = np.arctan2(true_z, horizontal)

    meas_ranges = true_ranges + rng.normal(0.0, range_noise, num_fixes)
    meas_azimuth = true_azimuth + rng.normal(0.0, bearing_noise_rad, num_fixes)
    meas_elevation = true_elevation + rng.normal(0.0, bearing_noise_rad, num_fixes)

    meas_x = meas_ranges * np.cos(meas_elevation) * np.cos(meas_azimuth)
    meas_y = meas_ranges * np.cos(meas_elevation) * np.sin(meas_azimuth)
    meas_z = meas_ranges * np.sin(meas_elevation)

    errors = np.sqrt((meas_x - true_x) ** 2 + (meas_y - true_y) ** 2 + (meas_z - true_z) ** 2)

    return {
        "transceiver": transceiver.tolist(),
        "true_position": {"x": true_x.tolist(), "y": true_y.tolist(), "z": true_z.tolist()},
        "measured_position": {"x": meas_x.tolist(), "y": meas_y.tolist(), "z": meas_z.tolist()},
        "errors": errors.tolist(),
        "ranges": {"true": true_ranges.tolist(), "measured": meas_ranges.tolist()},
        "angles": {
            "azimuthTrue": np.degrees(true_azimuth).tolist(),
            "azimuthMeasured": np.degrees(meas_azimuth).tolist(),
            "elevationTrue": np.degrees(true_elevation).tolist(),
            "elevationMeasured": np.degrees(meas_elevation).tolist(),
        },
        "metrics": {
            "avg_error_m": float(np.mean(errors)),
            "max_error_m": float(np.max(errors)),
            "rms_error_m": float(np.sqrt(np.mean(errors ** 2))),
            "error_percent_of_range": float(np.mean(errors / true_ranges) * 100.0),
            "baseline_length_m": baseline_length,
        },
    }
