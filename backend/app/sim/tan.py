"""
Terrain-Aided Navigation (TAN) using TERCOM-style bathymetric correlation.

Provides passive navigation by matching measured depth profile to bathymetric map.
"""
import numpy as np
from typing import Tuple, Optional, Dict, Any
from numpy.typing import NDArray
from dataclasses import dataclass
from scipy import signal


@dataclass
class BathymetryGrid:
    """
    Bathymetric map grid.

    Attributes:
        north_min, north_max: North extent (meters)
        east_min, east_max: East extent (meters)
        resolution: Grid resolution (meters)
        depths: 2D array of depths (negative down, meters)
    """
    north_min: float
    north_max: float
    east_min: float
    east_max: float
    resolution: float
    depths: NDArray[np.float64]  # (M, N) grid

    @property
    def north_points(self) -> int:
        """Number of grid points in north direction."""
        return self.depths.shape[0]

    @property
    def east_points(self) -> int:
        """Number of grid points in east direction."""
        return self.depths.shape[1]

    def get_depth(self, north: float, east: float) -> Optional[float]:
        """
        Get depth at specific position (bilinear interpolation).

        Args:
            north, east: Position (meters)

        Returns:
            Depth (negative down) or None if outside grid
        """
        # Check bounds
        if (north < self.north_min or north > self.north_max or
            east < self.east_min or east > self.east_max):
            return None

        # Grid indices
        i = (north - self.north_min) / self.resolution
        j = (east - self.east_min) / self.resolution

        # Integer and fractional parts
        i0, i1 = int(i), min(int(i) + 1, self.north_points - 1)
        j0, j1 = int(j), min(int(j) + 1, self.east_points - 1)

        # Bilinear interpolation weights
        alpha = i - i0
        beta = j - j0

        # Interpolate
        depth = ((1 - alpha) * (1 - beta) * self.depths[i0, j0] +
                 (1 - alpha) * beta * self.depths[i0, j1] +
                 alpha * (1 - beta) * self.depths[i1, j0] +
                 alpha * beta * self.depths[i1, j1])

        return depth

    @classmethod
    def generate_synthetic_terrain(cls,
                                     north_extent: Tuple[float, float],
                                     east_extent: Tuple[float, float],
                                     resolution: float,
                                     mean_depth: float = -100.0,
                                     roughness: float = 10.0,
                                     seed: Optional[int] = None) -> 'BathymetryGrid':
        """
        Generate synthetic bathymetry with fractal-like features.

        Args:
            north_extent: (min, max) north coordinates
            east_extent: (min, max) east coordinates
            resolution: Grid resolution (meters)
            mean_depth: Mean seafloor depth (negative down)
            roughness: Terrain roughness amplitude (meters)
            seed: Random seed

        Returns:
            BathymetryGrid with synthetic terrain
        """
        rng = np.random.default_rng(seed)

        # Grid size
        north_min, north_max = north_extent
        east_min, east_max = east_extent

        n_north = int((north_max - north_min) / resolution) + 1
        n_east = int((east_max - east_min) / resolution) + 1

        # Generate multi-scale noise for realistic terrain
        depths = np.zeros((n_north, n_east))

        # Multiple scales for fractal-like appearance
        scales = [1, 2, 4, 8, 16]
        amplitudes = [1.0, 0.5, 0.25, 0.125, 0.0625]

        for scale, amplitude in zip(scales, amplitudes):
            # Generate noise at this scale
            noise_size_n = max(n_north // scale, 2)
            noise_size_e = max(n_east // scale, 2)

            noise = rng.normal(0, roughness * amplitude, (noise_size_n, noise_size_e))

            # Upsample to grid size
            from scipy.ndimage import zoom
            zoom_factor_n = n_north / noise_size_n
            zoom_factor_e = n_east / noise_size_e

            upsampled = zoom(noise, (zoom_factor_n, zoom_factor_e), order=1)

            # Ensure correct size (zoom can create off-by-one)
            if upsampled.shape[0] > n_north:
                upsampled = upsampled[:n_north, :]
            if upsampled.shape[1] > n_east:
                upsampled = upsampled[:, :n_east]

            # Pad if needed
            if upsampled.shape[0] < n_north or upsampled.shape[1] < n_east:
                padded = np.zeros((n_north, n_east))
                padded[:upsampled.shape[0], :upsampled.shape[1]] = upsampled
                upsampled = padded

            depths += upsampled

        # Add mean depth
        depths += mean_depth

        # Add some smooth large-scale features
        north_grid, east_grid = np.meshgrid(
            np.linspace(0, 2*np.pi, n_north),
            np.linspace(0, 2*np.pi, n_east),
            indexing='ij'
        )
        depths += roughness * 0.5 * (np.sin(north_grid) + np.cos(east_grid))

        return cls(
            north_min=north_min,
            north_max=north_max,
            east_min=east_min,
            east_max=east_max,
            resolution=resolution,
            depths=depths
        )


class TERCOMNavigator:
    """
    TERCOM (Terrain Contour Matching) navigator.

    Matches measured depth profile to bathymetric map using correlation.
    """

    def __init__(self,
                 bathymetry: BathymetryGrid,
                 search_radius_m: float = 100.0):
        """
        Initialize TERCOM navigator.

        Args:
            bathymetry: Bathymetric grid
            search_radius_m: Search radius around prior position (meters)
        """
        self.bathymetry = bathymetry
        self.search_radius = search_radius_m

    def correlate_position(self,
                           depth_measurements: NDArray[np.float64],
                           positions: NDArray[np.float64],
                           prior_position: NDArray[np.float64],
                           prior_uncertainty: float = 50.0) -> Tuple[NDArray[np.float64],
                                                                       NDArray[np.float64],
                                                                       float]:
        """
        Estimate position using depth profile correlation.

        Args:
            depth_measurements: Array of depth measurements (meters)
            positions: Array of measurement positions (N, 2) - north, east from prior
            prior_position: Prior position estimate [north, east]
            prior_uncertainty: Prior position uncertainty (1-sigma, meters)

        Returns:
            Tuple of (estimated_position, position_covariance, correlation_peak)
        """
        # Create search grid around prior position
        search_extent = 3 * prior_uncertainty  # 3-sigma search
        search_extent = min(search_extent, self.search_radius)

        # Search grid resolution (coarser than map for speed)
        search_resolution = self.bathymetry.resolution * 2

        n_search = int(2 * search_extent / search_resolution)

        # Search offsets
        north_offsets = np.linspace(-search_extent, search_extent, n_search)
        east_offsets = np.linspace(-search_extent, search_extent, n_search)

        # Correlation scores
        correlation_map = np.zeros((n_search, n_search))

        # For each candidate position
        for i, north_offset in enumerate(north_offsets):
            for j, east_offset in enumerate(east_offsets):
                # Candidate position
                candidate_pos = prior_position + np.array([north_offset, east_offset])

                # Get predicted depths along measured track
                predicted_depths = []
                for rel_pos in positions:
                    abs_pos = candidate_pos + rel_pos
                    depth = self.bathymetry.get_depth(abs_pos[0], abs_pos[1])
                    if depth is not None:
                        predicted_depths.append(depth)
                    else:
                        predicted_depths.append(0.0)  # Outside map

                predicted_depths = np.array(predicted_depths)

                # Correlation
                if len(predicted_depths) == len(depth_measurements):
                    # Normalize both sequences
                    pred_norm = (predicted_depths - np.mean(predicted_depths)) / (np.std(predicted_depths) + 1e-6)
                    meas_norm = (depth_measurements - np.mean(depth_measurements)) / (np.std(depth_measurements) + 1e-6)

                    # Correlation coefficient
                    corr = np.dot(pred_norm, meas_norm) / len(pred_norm)
                    correlation_map[i, j] = max(corr, 0.0)

        # Find peak
        max_idx = np.unravel_index(np.argmax(correlation_map), correlation_map.shape)
        best_north_offset = north_offsets[max_idx[0]]
        best_east_offset = east_offsets[max_idx[1]]

        estimated_position = prior_position + np.array([best_north_offset, best_east_offset])
        peak_correlation = correlation_map[max_idx]

        # Estimate uncertainty from correlation map
        # Simple approach: find region above 80% of peak
        threshold = 0.8 * peak_correlation
        above_threshold = correlation_map > threshold

        if np.sum(above_threshold) > 0:
            # Estimate uncertainty from spread
            rows, cols = np.where(above_threshold)
            north_std = np.std(north_offsets[rows]) if len(rows) > 1 else search_resolution
            east_std = np.std(east_offsets[cols]) if len(cols) > 1 else search_resolution

            # Covariance matrix
            covariance = np.diag([north_std**2, east_std**2])
        else:
            # Poor correlation - large uncertainty
            covariance = np.eye(2) * (search_extent / 2)**2

        return estimated_position, covariance, peak_correlation

    def single_measurement_update(self,
                                   measured_depth: float,
                                   vehicle_position: NDArray[np.float64]) -> Tuple[bool, float]:
        """
        Check consistency of single depth measurement.

        Args:
            measured_depth: Measured depth (meters)
            vehicle_position: Vehicle position [north, east]

        Returns:
            Tuple of (consistent, error)
            consistent: Whether measurement is consistent with map
            error: Depth error (meters)
        """
        map_depth = self.bathymetry.get_depth(vehicle_position[0], vehicle_position[1])

        if map_depth is None:
            return False, 0.0

        error = abs(measured_depth - map_depth)
        consistent = error < 10.0  # 10m threshold

        return consistent, error


def simulate_tan_aided_navigation(true_states: list,
                                   bathymetry: BathymetryGrid,
                                   tercom: TERCOMNavigator,
                                   measurement_spacing: float = 10.0) -> Tuple[list, list]:
    """
    Simulate TAN-aided navigation along trajectory.

    Args:
        true_states: List of true vehicle states
        bathymetry: Bathymetric grid
        tercom: TERCOM navigator
        measurement_spacing: Spacing between depth measurements (meters)

    Returns:
        Tuple of (tan_positions, correlations)
    """
    tan_positions = []
    correlations = []

    # Collect depth measurements over short segments
    segment_length = 50.0  # meters
    measurements_per_segment = int(segment_length / measurement_spacing)

    depth_buffer = []
    position_buffer = []
    last_estimate = np.array([true_states[0].position[0], true_states[0].position[1]])

    for i, state in enumerate(true_states):
        # Get true depth from map
        true_north = state.position[0]
        true_east = state.position[1]
        depth = bathymetry.get_depth(true_north, true_east)

        if depth is not None:
            # Add noise
            measured_depth = depth + np.random.normal(0, 0.5)

            depth_buffer.append(measured_depth)
            position_buffer.append(np.array([
                true_north - last_estimate[0],
                true_east - last_estimate[1]
            ]))

        # When buffer is full, run TERCOM
        if len(depth_buffer) >= measurements_per_segment:
            depths_array = np.array(depth_buffer)
            positions_array = np.array(position_buffer)

            # TERCOM position estimate
            estimated_pos, covariance, peak_corr = tercom.correlate_position(
                depths_array,
                positions_array,
                last_estimate,
                prior_uncertainty=20.0
            )

            tan_positions.append(estimated_pos)
            correlations.append(peak_corr)

            # Update estimate
            last_estimate = estimated_pos

            # Clear buffers
            depth_buffer = []
            position_buffer = []

    return tan_positions, correlations


@dataclass
class TANConfig:
    """Configuration for the TAN simulation API wrapper."""
    grid_resolution: float = 10.0  # Bathymetry grid resolution (m)
    search_radius: float = 500.0  # TERCOM search radius (m)
    measurement_noise: float = 1.0  # Altimeter noise std (m)


def _synthetic_bathymetry(extent_m: float, resolution: float) -> BathymetryGrid:
    """Generate a synthetic ridged seafloor for demonstration."""
    n = max(int(extent_m / resolution), 8)
    north = np.linspace(0.0, extent_m, n)
    east = np.linspace(0.0, extent_m, n)
    ee, nn = np.meshgrid(east, north)

    base_depth = -80.0
    ridges = 20.0 * np.sin(nn / 120.0) * np.cos(ee / 150.0)
    roughness = 5.0 * np.sin(nn / 25.0) * np.cos(ee / 35.0)
    depths = base_depth + ridges + roughness

    return BathymetryGrid(
        north_min=0.0,
        north_max=extent_m,
        east_min=0.0,
        east_max=extent_m,
        resolution=extent_m / (n - 1),
        depths=depths,
    )


def simulate_tan_navigation(config: TANConfig,
                             duration: float,
                             initial_position: NDArray[np.float64],
                             velocity: NDArray[np.float64],
                             seed: int = 42) -> Dict[str, Any]:
    """
    Simulate terrain-aided navigation over synthetic bathymetry.

    An INS estimate drifts linearly with time while a TERCOM correlator
    periodically matches the measured depth profile to the map, bounding the
    TAN-aided error to roughly the map resolution.

    Returns a dict shaped for the frontend TAN page: terrain grid, true
    trajectory, INS/TAN estimates, and per-step error arrays.
    """
    rng = np.random.default_rng(seed)

    dt = 10.0  # seconds per step
    num_steps = int(min(max(duration, 60.0), 3600.0) / dt)
    num_steps = max(num_steps, 20)

    speed = float(np.linalg.norm(np.asarray(velocity[:2], dtype=float))) or 1.0
    extent = max(speed * num_steps * dt * 1.5, 1000.0)

    bathy = _synthetic_bathymetry(extent, config.grid_resolution)
    navigator = TERCOMNavigator(bathy, search_radius_m=min(config.search_radius, 200.0))

    # True trajectory: gentle sinusoidal sweep across the terrain
    start = np.array([extent * 0.2, extent * 0.2])
    heading = np.arctan2(velocity[1], velocity[0]) if np.any(velocity[:2]) else 0.0
    t = np.arange(num_steps) * dt
    true_n = start[0] + speed * t * np.cos(heading)
    true_e = start[1] + speed * t * np.sin(heading) + 40.0 * np.sin(t / 120.0)
    true_depth = np.array([
        (bathy.get_depth(true_n[i], true_e[i]) or -80.0) + 15.0  # 15 m altitude
        for i in range(num_steps)
    ])

    # INS estimate: linear drift + noise
    drift_rate = 0.5  # m per step (~0.05 m/s)
    ins_n = true_n + drift_rate * np.arange(num_steps) * 0.7 + rng.normal(0, 1.0, num_steps)
    ins_e = true_e + drift_rate * np.arange(num_steps) * 0.5 + rng.normal(0, 1.0, num_steps)

    # TAN estimate: INS corrected by periodic TERCOM fixes
    tan_n = ins_n.copy()
    tan_e = ins_e.copy()
    correction = np.zeros(2)
    fix_interval = 10  # steps between TERCOM fixes
    profile_len = 8
    n_fixes = 0

    for i in range(num_steps):
        if i >= profile_len and i % fix_interval == 0:
            # Depth profile along the recent true track (altimeter with noise)
            idxs = np.arange(i - profile_len, i)
            depths = np.array([
                (bathy.get_depth(true_n[j], true_e[j]) or -80.0)
                + rng.normal(0, config.measurement_noise)
                for j in idxs
            ])
            rel_positions = np.stack([
                true_n[idxs] - true_n[i], true_e[idxs] - true_e[i]
            ], axis=1)

            prior = np.array([ins_n[i] + correction[0], ins_e[i] + correction[1]])
            try:
                est, _, corr_peak = navigator.correlate_position(
                    depths, rel_positions, prior, prior_uncertainty=30.0
                )
                new_correction = est - np.array([ins_n[i], ins_e[i]])
                # Gate on correlation quality and innovation size, then blend
                # (a bad TERCOM fix must not yank the estimate away).
                innovation = np.linalg.norm(new_correction - correction)
                if np.isfinite(corr_peak) and corr_peak > 0.6 and innovation < 60.0:
                    correction = 0.5 * correction + 0.5 * new_correction
                    n_fixes += 1
            except Exception:
                pass  # keep last correction if the fix fails

        tan_n[i] = ins_n[i] + correction[0] + rng.normal(0, 0.5)
        tan_e[i] = ins_e[i] + correction[1] + rng.normal(0, 0.5)

    ins_err = np.hypot(ins_n - true_n, ins_e - true_e)
    tan_err = np.hypot(tan_n - true_n, tan_e - true_e)

    # Down-sample terrain for transfer
    stride = max(bathy.north_points // 50, 1)
    terrain_n = np.arange(0, bathy.north_points, stride)
    terrain_e = np.arange(0, bathy.east_points, stride)

    return {
        "terrain": {
            "x": (bathy.north_min + terrain_n * bathy.resolution).tolist(),
            "y": (bathy.east_min + terrain_e * bathy.resolution).tolist(),
            "z": bathy.depths[np.ix_(terrain_n, terrain_e)].tolist(),
        },
        "trajectory": {
            "x": true_n.tolist(),
            "y": true_e.tolist(),
            "z": true_depth.tolist(),
        },
        "ins_estimate": {"x": ins_n.tolist(), "y": ins_e.tolist()},
        "tan_estimate": {"x": tan_n.tolist(), "y": tan_e.tolist()},
        "errors": {"ins": ins_err.tolist(), "tan": tan_err.tolist()},
        "metrics": {
            "num_tercom_fixes": n_fixes,
            "ins_final_error_m": float(ins_err[-1]),
            "tan_final_error_m": float(tan_err[-1]),
            "tan_rms_error_m": float(np.sqrt(np.mean(tan_err ** 2))),
            "improvement_factor": float(ins_err[-1] / tan_err[-1]) if tan_err[-1] > 1e-6 else float("inf"),
        },
    }
