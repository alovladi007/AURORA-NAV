"""
LBL (Long Baseline) acoustic positioning system.

Uses ranges from multiple seafloor transponders to compute position.
Demonstrates GDOP effects and typical <2m CEP accuracy.
"""
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray

from app.sim.utils import compute_gdop as _compute_gdop
from app.sim.utils import compute_range


# Re-export compute_gdop for API compatibility
def compute_gdop(transponder_positions: List[NDArray[np.float64]],
                  vehicle_position: NDArray[np.float64]) -> float:
    """
    Compute GDOP at a position given transponder positions.

    Args:
        transponder_positions: List of transponder positions
        vehicle_position: Vehicle position

    Returns:
        GDOP value
    """
    transponder_array = np.array(transponder_positions)
    return _compute_gdop(vehicle_position, transponder_array)


@dataclass
class TransponderConfig:
    """Configuration for a single acoustic transponder."""
    id: int
    position: NDArray[np.float64]  # [x, y, z] in NED (meters)
    range_noise_std: float = 0.1  # meters
    max_range: float = 10000.0  # meters


@dataclass
class LBLConfig:
    """
    LBL system configuration.
    """
    # Transponders
    transponders: List[TransponderConfig]

    # Measurement rate
    rate_hz: float = 0.5  # Typically slower than other sensors

    # Range measurement accuracy
    range_error_fraction: float = 0.0005  # 0.05% of range
    range_noise_std: float = 0.1  # meters (additive)

    # Maximum range
    max_range_m: float = 10000.0  # 10 km

    @classmethod
    def square_array(cls,
                     center: NDArray[np.float64],
                     size: float,
                     depth: float) -> 'LBLConfig':
        """
        Create square transponder array.

        Args:
            center: Array center [north, east] (meters)
            size: Side length of square (meters)
            depth: Transponder depth (negative down, meters)

        Returns:
            LBL configuration with 4 transponders
        """
        half_size = size / 2.0

        transponders = [
            TransponderConfig(
                id=1,
                position=np.array([center[0] - half_size, center[1] - half_size, depth])
            ),
            TransponderConfig(
                id=2,
                position=np.array([center[0] + half_size, center[1] - half_size, depth])
            ),
            TransponderConfig(
                id=3,
                position=np.array([center[0] + half_size, center[1] + half_size, depth])
            ),
            TransponderConfig(
                id=4,
                position=np.array([center[0] - half_size, center[1] + half_size, depth])
            ),
        ]

        return cls(transponders=transponders)

    @classmethod
    def triangular_array(cls,
                          center: NDArray[np.float64],
                          radius: float,
                          depth: float) -> 'LBLConfig':
        """
        Create triangular transponder array.

        Args:
            center: Array center [north, east] (meters)
            radius: Distance from center to transponders (meters)
            depth: Transponder depth (negative down, meters)

        Returns:
            LBL configuration with 3 transponders
        """
        transponders = []
        for i in range(3):
            angle = i * 2 * np.pi / 3.0
            pos = np.array([
                center[0] + radius * np.cos(angle),
                center[1] + radius * np.sin(angle),
                depth
            ])
            transponders.append(TransponderConfig(id=i+1, position=pos))

        return cls(transponders=transponders, rate_hz=0.5)


class LBLSimulator:
    """
    Simulates LBL acoustic positioning system.
    """

    def __init__(self, config: LBLConfig, seed: Optional[int] = None):
        """
        Initialize LBL simulator.

        Args:
            config: LBL configuration
            seed: Random seed for reproducibility
        """
        self.config = config
        # Keep the original range stream intact when generating solver guesses.
        self.rng = np.random.default_rng(seed)
        self.guess_rng = self.rng.spawn(1)[0]

        if len(config.transponders) < 3:
            raise ValueError("LBL requires at least 3 transponders")

    def measure_ranges(self,
                        vehicle_position: NDArray[np.float64]) -> List[Tuple[int, float, bool]]:
        """
        Measure ranges from vehicle to all transponders.

        Args:
            vehicle_position: Vehicle position [x, y, z] (meters)

        Returns:
            List of (transponder_id, range_measurement, valid) tuples
        """
        measurements = []

        for transponder in self.config.transponders:
            # True range
            true_range = compute_range(vehicle_position, transponder.position)

            # Check max range
            if true_range > self.config.max_range_m:
                measurements.append((transponder.id, 0.0, False))
                continue

            # Add errors
            range_error_frac = self.config.range_error_fraction * true_range
            range_noise = self.rng.normal(0, self.config.range_noise_std)

            range_meas = true_range + range_error_frac + range_noise

            # Ensure positive
            range_meas = max(range_meas, 0.0)

            measurements.append((transponder.id, range_meas, True))

        return measurements

    def compute_position(self,
                          ranges: List[Tuple[int, float, bool]],
                          initial_guess: Optional[NDArray[np.float64]] = None) -> Tuple[Optional[NDArray[np.float64]], float]:
        """
        Compute position from range measurements using least squares.

        Args:
            ranges: List of (transponder_id, range, valid) tuples
            initial_guess: Initial position guess for iteration (optional)

        Returns:
            Tuple of (position_estimate, gdop)
            position_estimate: Estimated position [x, y, z] or None if failed
            gdop: Geometric dilution of precision
        """
        # Filter valid measurements
        valid_ranges = [(tid, r) for tid, r, valid in ranges if valid]

        if len(valid_ranges) < 3:
            return None, np.inf

        # Get transponder positions
        transponder_positions = []
        measured_ranges = []

        for tid, r in valid_ranges:
            for transponder in self.config.transponders:
                if transponder.id == tid:
                    transponder_positions.append(transponder.position)
                    measured_ranges.append(r)
                    break

        transponder_positions = np.array(transponder_positions)
        measured_ranges = np.array(measured_ranges)

        # Initial guess (center of transponders if not provided)
        if initial_guess is None:
            x_est = np.mean(transponder_positions, axis=0)
        else:
            x_est = initial_guess.copy()

        # Gauss-Newton iteration
        max_iterations = 20
        tolerance = 1e-6

        for iteration in range(max_iterations):
            # Predicted ranges
            predicted_ranges = np.array([
                compute_range(x_est, tp) for tp in transponder_positions
            ])

            # Residuals
            residuals = measured_ranges - predicted_ranges

            # Check convergence
            if np.linalg.norm(residuals) < tolerance:
                break

            # Jacobian matrix (H)
            H = np.zeros((len(transponder_positions), 3))
            for i, tp in enumerate(transponder_positions):
                delta = x_est - tp
                range_val = predicted_ranges[i]
                if range_val > 1e-6:
                    H[i, :] = delta / range_val
                else:
                    H[i, :] = 0.0

            # Least squares update
            try:
                HTH = H.T @ H
                HTH_inv = np.linalg.inv(HTH)
                dx = HTH_inv @ H.T @ residuals
                x_est = x_est + dx
            except np.linalg.LinAlgError:
                return None, np.inf

        # Compute GDOP
        gdop = _compute_gdop(x_est, transponder_positions)

        return x_est, gdop

    def get_transponder_positions(self) -> NDArray[np.float64]:
        """
        Get all transponder positions.

        Returns:
            (N, 3) array of transponder positions
        """
        return np.array([t.position for t in self.config.transponders])


def compute_lbl_cep(position_errors: NDArray[np.float64]) -> float:
    """
    Compute Circular Error Probable from LBL position errors.

    Args:
        position_errors: (N, 2) or (N, 3) array of position errors

    Returns:
        CEP value (meters)
    """
    # Use horizontal errors only
    horizontal_errors = position_errors[:, :2]
    radial_errors = np.linalg.norm(horizontal_errors, axis=1)
    cep = np.median(radial_errors)
    return cep


def simulate_lbl_trajectory(true_states: list,
                             lbl_simulator: 'LBLSimulator') -> Tuple[list, list, list]:
    """
    Simulate LBL positioning along trajectory.

    Args:
        true_states: List of true VehicleState objects
        lbl_simulator: LBL simulator

    Returns:
        Tuple of (lbl_positions, gdops, valid_flags)
        lbl_positions: Estimated positions from LBL (None for invalid)
        gdops: GDOP values
        valid_flags: Whether measurement was valid
    """
    lbl_positions = []
    gdops = []
    valid_flags = []

    for state in true_states:
        # Measure ranges
        ranges = lbl_simulator.measure_ranges(state.position)

        # Compute position
        position_est, gdop = lbl_simulator.compute_position(
            ranges,
            initial_guess=state.position + lbl_simulator.guess_rng.normal(0, 10, 3)
        )

        if position_est is not None:
            lbl_positions.append(position_est)
            gdops.append(gdop)
            valid_flags.append(True)
        else:
            lbl_positions.append(None)
            gdops.append(np.inf)
            valid_flags.append(False)

    return lbl_positions, gdops, valid_flags


def compute_gdop_heatmap(lbl_config: LBLConfig,
                         north_range: Tuple[float, float],
                         east_range: Tuple[float, float],
                         depth: float,
                         resolution: int = 50) -> Tuple[NDArray, NDArray, NDArray]:
    """
    Compute GDOP heatmap over a 2D region.

    Args:
        lbl_config: LBL configuration
        north_range: (min, max) north coordinates (meters)
        east_range: (min, max) east coordinates (meters)
        depth: Constant depth for evaluation (meters)
        resolution: Grid resolution (points per dimension)

    Returns:
        Tuple of (north_grid, east_grid, gdop_grid)
    """
    north_vals = np.linspace(north_range[0], north_range[1], resolution)
    east_vals = np.linspace(east_range[0], east_range[1], resolution)

    north_grid, east_grid = np.meshgrid(north_vals, east_vals)
    gdop_grid = np.zeros_like(north_grid)

    transponder_positions = np.array([t.position for t in lbl_config.transponders])

    for i in range(resolution):
        for j in range(resolution):
            pos = np.array([north_grid[i, j], east_grid[i, j], depth])
            gdop = _compute_gdop(pos, transponder_positions)
            gdop_grid[i, j] = gdop

    return north_grid, east_grid, gdop_grid


@dataclass
class SimpleLBLConfig:
    """
    Simplified LBL config for API compatibility.
    """
    num_transponders: int = 4
    range_noise_std_m: float = 0.5


# Alias for API compatibility
LBLConfigSimple = SimpleLBLConfig


class LBLArray:
    """
    Simple LBL array class for API compatibility.
    Wrapper around LBLSimulator.
    """

    def __init__(self, config: LBLConfig | SimpleLBLConfig, transponder_positions: List[NDArray[np.float64]],
                 seed: Optional[int] = None):
        """
        Initialize LBL array.

        Args:
            config: LBL configuration (used for num_transponders, range_noise_std_m)
            transponder_positions: List of transponder positions
            seed: Optional seed for the range measurements
        """
        self.transponder_positions = transponder_positions

        # Create proper LBLConfig with TransponderConfig objects
        transponders = []
        range_noise = getattr(config, 'range_noise_std_m', 0.1)
        for i, pos in enumerate(transponder_positions):
            transponders.append(TransponderConfig(
                id=i+1,
                position=pos,
                range_noise_std=range_noise
            ))

        self.config = LBLConfig(transponders=transponders, range_noise_std=range_noise)
        self.simulator = LBLSimulator(self.config, seed=seed)

    def measure_ranges(self, vehicle_position: NDArray[np.float64]) -> dict:
        """
        Measure ranges to all transponders.

        Returns:
            Dictionary with 'ranges' list
        """
        measurements = self.simulator.measure_ranges(vehicle_position)
        # A missing measurement must not shift subsequent ranges to a different beacon.
        return {
            "ranges": [r for _, r, valid in measurements if valid],
            "indices": [i for i, (_, _, valid) in enumerate(measurements) if valid],
        }


def compute_lbl_position(transponder_positions: List[NDArray[np.float64]],
                          ranges: List[float],
                          initial_guess: NDArray[np.float64] = None) -> NDArray[np.float64]:
    """
    Compute position from range measurements.

    Args:
        transponder_positions: List of transponder positions
        ranges: List of range measurements
        initial_guess: Initial position guess

    Returns:
        Estimated position [x, y, z]
    """
    if len(ranges) < 3 or len(transponder_positions) < 3:
        return initial_guess if initial_guess is not None else np.zeros(3)

    # Simple least-squares position solution
    n = min(len(transponder_positions), len(ranges))
    transponder_positions = [np.array(tp) if not isinstance(tp, np.ndarray) else tp
                              for tp in transponder_positions[:n]]
    measured_ranges = np.array(ranges[:n])

    # Initial guess
    if initial_guess is None:
        x_est = np.mean(transponder_positions, axis=0)
    else:
        x_est = initial_guess.copy()

    # Gauss-Newton iteration
    for iteration in range(20):
        # Predicted ranges
        predicted_ranges = np.array([
            compute_range(x_est, tp) for tp in transponder_positions
        ])

        # Residuals
        residuals = measured_ranges - predicted_ranges

        # Check convergence
        if np.linalg.norm(residuals) < 1e-6:
            break

        # Jacobian
        H = np.zeros((n, 3))
        for i, tp in enumerate(transponder_positions):
            delta = x_est - tp
            range_val = predicted_ranges[i]
            if range_val > 1e-6:
                H[i, :] = delta / range_val

        # Least squares update
        try:
            HTH = H.T @ H
            HTH_inv = np.linalg.inv(HTH)
            dx = HTH_inv @ H.T @ residuals
            x_est = x_est + dx
        except np.linalg.LinAlgError:
            break

    return x_est


def analyze_lbl_geometry(lbl_config: LBLConfig,
                         survey_area: Tuple[float, float, float, float],
                         depth: float) -> dict:
    """
    Analyze LBL geometry for a survey area.

    Args:
        lbl_config: LBL configuration
        survey_area: (north_min, north_max, east_min, east_max) in meters
        depth: Survey depth (meters)

    Returns:
        Dictionary with geometry analysis
    """
    # Sample points in survey area
    n_samples = 100
    north_vals = np.linspace(survey_area[0], survey_area[1], n_samples)
    east_vals = np.linspace(survey_area[2], survey_area[3], n_samples)

    transponder_positions = np.array([t.position for t in lbl_config.transponders])

    gdop_values = []
    for n in north_vals:
        for e in east_vals:
            pos = np.array([n, e, depth])
            gdop = _compute_gdop(pos, transponder_positions)
            if np.isfinite(gdop):
                gdop_values.append(gdop)

    gdop_values = np.array(gdop_values)

    return {
        'num_transponders': len(lbl_config.transponders),
        'transponder_positions': transponder_positions.tolist(),
        'gdop_min': np.min(gdop_values) if len(gdop_values) > 0 else np.inf,
        'gdop_max': np.max(gdop_values) if len(gdop_values) > 0 else np.inf,
        'gdop_mean': np.mean(gdop_values) if len(gdop_values) > 0 else np.inf,
        'gdop_median': np.median(gdop_values) if len(gdop_values) > 0 else np.inf,
    }
