"""
Mission Planning Utilities

Provides tools for:
- Waypoint generation and path planning
- Coverage path planning (lawnmower, spiral patterns)
- GDOP heatmap computation for transponder placement
- Pre-mission uncertainty prediction
- Communication coverage analysis
- Multi-objective mission optimization

Enables automated mission design and analysis.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

from app.sim.utils import compute_gdop
from app.sim.ekf import ExtendedKalmanFilter, EKFConfig
from app.sim.comms.link_budget import calculate_acoustic_link_budget, AcousticLinkParams


class PathPattern(str, Enum):
    """Path planning patterns."""
    LAWNMOWER = "lawnmower"
    SPIRAL = "spiral"
    PERIMETER = "perimeter"
    WAYPOINTS = "waypoints"
    GRID = "grid"


@dataclass
class MissionArea:
    """Mission area definition."""
    center: NDArray[np.float64]  # [x, y] center point
    length_m: float  # North-South extent
    width_m: float  # East-West extent
    depth_m: float = -50.0  # Operating depth


@dataclass
class WaypointPath:
    """Generated waypoint path."""
    waypoints: NDArray[np.float64]  # Nx3 array of [x, y, z] positions
    distances: NDArray[np.float64]  # Distance between consecutive waypoints
    headings: NDArray[np.float64]  # Heading at each waypoint (radians)
    total_distance_m: float
    estimated_duration_s: float


@dataclass
class GDOPHeatmap:
    """GDOP heatmap over area."""
    x_grid: NDArray[np.float64]  # X grid points
    y_grid: NDArray[np.float64]  # Y grid points
    gdop_values: NDArray[np.float64]  # 2D array of GDOP values
    transponder_positions: NDArray[np.float64]  # Transponder locations
    min_gdop: float
    max_gdop: float
    mean_gdop: float


@dataclass
class CoverageHeatmap:
    """Communication coverage heatmap."""
    x_grid: NDArray[np.float64]
    y_grid: NDArray[np.float64]
    coverage_probability: NDArray[np.float64]  # 2D array, 0-1
    snr_db: NDArray[np.float64]  # SNR at each point
    relay_positions: Optional[NDArray[np.float64]] = None


@dataclass
class UncertaintyPrediction:
    """Pre-mission uncertainty prediction."""
    time_s: NDArray[np.float64]  # Time vector
    position_std_m: NDArray[np.float64]  # Position uncertainty (std dev)
    velocity_std_ms: NDArray[np.float64]  # Velocity uncertainty
    attitude_std_deg: NDArray[np.float64]  # Attitude uncertainty
    final_position_cep_m: float  # Final CEP


def generate_lawnmower_path(
    area: MissionArea,
    track_spacing_m: float = 50.0,
    speed_ms: float = 2.0
) -> WaypointPath:
    """
    Generate lawnmower survey pattern.

    Args:
        area: Mission area
        track_spacing_m: Spacing between parallel tracks
        speed_ms: Vehicle speed

    Returns:
        Waypoint path
    """
    # Start at southwest corner
    x_start = area.center[0] - area.width_m / 2
    y_start = area.center[1] - area.length_m / 2

    # Number of tracks
    num_tracks = int(np.ceil(area.width_m / track_spacing_m)) + 1

    waypoints = []
    direction = 1  # 1 = north, -1 = south

    for i in range(num_tracks):
        x = x_start + i * track_spacing_m

        if direction == 1:
            # Going north
            y_begin = y_start
            y_end = y_start + area.length_m
        else:
            # Going south
            y_begin = y_start + area.length_m
            y_end = y_start

        waypoints.append([x, y_begin, area.depth_m])
        waypoints.append([x, y_end, area.depth_m])

        direction *= -1  # Alternate direction

    waypoints = np.array(waypoints)

    # Compute distances
    distances = np.linalg.norm(np.diff(waypoints, axis=0), axis=1)
    total_distance = np.sum(distances)

    # Headings
    headings = np.arctan2(
        np.diff(waypoints[:, 1]),
        np.diff(waypoints[:, 0])
    )
    headings = np.append(headings, headings[-1])  # Duplicate last

    # Duration
    estimated_duration = total_distance / speed_ms

    return WaypointPath(
        waypoints=waypoints,
        distances=distances,
        headings=headings,
        total_distance_m=total_distance,
        estimated_duration_s=estimated_duration
    )


def generate_spiral_path(
    center: NDArray[np.float64],
    radius_m: float = 100.0,
    turns: int = 5,
    depth_m: float = -50.0,
    speed_ms: float = 2.0
) -> WaypointPath:
    """
    Generate spiral pattern (Archimedean spiral).

    Args:
        center: Spiral center [x, y]
        radius_m: Maximum radius
        turns: Number of complete turns
        depth_m: Operating depth
        speed_ms: Vehicle speed

    Returns:
        Waypoint path
    """
    # Parametric spiral: r = a * theta
    a = radius_m / (turns * 2 * np.pi)

    # Generate points
    num_points = turns * 50  # 50 points per turn
    theta = np.linspace(0, turns * 2 * np.pi, num_points)
    r = a * theta

    x = center[0] + r * np.cos(theta)
    y = center[1] + r * np.sin(theta)
    z = np.full(num_points, depth_m)

    waypoints = np.column_stack([x, y, z])

    # Compute distances
    distances = np.linalg.norm(np.diff(waypoints, axis=0), axis=1)
    total_distance = np.sum(distances)

    # Headings
    headings = np.arctan2(
        np.diff(waypoints[:, 1]),
        np.diff(waypoints[:, 0])
    )
    headings = np.append(headings, headings[-1])

    estimated_duration = total_distance / speed_ms

    return WaypointPath(
        waypoints=waypoints,
        distances=distances,
        headings=headings,
        total_distance_m=total_distance,
        estimated_duration_s=estimated_duration
    )


def compute_gdop_heatmap(
    transponder_positions: NDArray[np.float64],
    area: MissionArea,
    resolution_m: float = 10.0,
    depth_m: float = -50.0
) -> GDOPHeatmap:
    """
    Compute GDOP heatmap over mission area.

    Args:
        transponder_positions: Nx3 array of transponder positions
        area: Mission area
        resolution_m: Grid resolution
        depth_m: Evaluation depth

    Returns:
        GDOP heatmap
    """
    # Create grid
    x_min = area.center[0] - area.width_m / 2
    x_max = area.center[0] + area.width_m / 2
    y_min = area.center[1] - area.length_m / 2
    y_max = area.center[1] + area.length_m / 2

    x_grid = np.arange(x_min, x_max, resolution_m)
    y_grid = np.arange(y_min, y_max, resolution_m)

    X, Y = np.meshgrid(x_grid, y_grid)

    # Compute GDOP at each point
    gdop_values = np.zeros_like(X)

    for i in range(X.shape[0]):
        for j in range(X.shape[1]):
            vehicle_pos = np.array([X[i, j], Y[i, j], depth_m])
            gdop = compute_gdop(vehicle_pos, transponder_positions)
            gdop_values[i, j] = gdop

    return GDOPHeatmap(
        x_grid=x_grid,
        y_grid=y_grid,
        gdop_values=gdop_values,
        transponder_positions=transponder_positions,
        min_gdop=float(np.min(gdop_values)),
        max_gdop=float(np.max(gdop_values)),
        mean_gdop=float(np.mean(gdop_values))
    )


def optimize_transponder_placement(
    area: MissionArea,
    num_transponders: int = 4,
    depth_m: float = -100.0
) -> NDArray[np.float64]:
    """
    Optimize transponder placement for minimum average GDOP.

    Uses simple grid placement as baseline.

    Args:
        area: Mission area
        num_transponders: Number of transponders
        depth_m: Transponder depth

    Returns:
        Nx3 array of optimized transponder positions
    """
    # Simple strategy: place at corners and center
    x_min = area.center[0] - area.width_m / 2
    x_max = area.center[0] + area.width_m / 2
    y_min = area.center[1] - area.length_m / 2
    y_max = area.center[1] + area.length_m / 2

    if num_transponders == 4:
        # Four corners
        positions = np.array([
            [x_min, y_min, depth_m],
            [x_max, y_min, depth_m],
            [x_min, y_max, depth_m],
            [x_max, y_max, depth_m]
        ])
    else:
        # Distributed grid
        cols = int(np.ceil(np.sqrt(num_transponders)))
        rows = int(np.ceil(num_transponders / cols))

        x_positions = np.linspace(x_min, x_max, cols)
        y_positions = np.linspace(y_min, y_max, rows)

        positions = []
        for x in x_positions:
            for y in y_positions:
                positions.append([x, y, depth_m])
                if len(positions) >= num_transponders:
                    break
            if len(positions) >= num_transponders:
                break

        positions = np.array(positions[:num_transponders])

    return positions


def compute_coverage_heatmap(
    relay_positions: NDArray[np.float64],
    area: MissionArea,
    frequency_khz: float = 25.0,
    resolution_m: float = 20.0
) -> CoverageHeatmap:
    """
    Compute acoustic communication coverage heatmap.

    Args:
        relay_positions: Nx3 array of relay/buoy positions
        area: Mission area
        frequency_khz: Acoustic frequency
        resolution_m: Grid resolution

    Returns:
        Coverage heatmap
    """
    # Create grid
    x_min = area.center[0] - area.width_m / 2
    x_max = area.center[0] + area.width_m / 2
    y_min = area.center[1] - area.length_m / 2
    y_max = area.center[1] + area.length_m / 2

    x_grid = np.arange(x_min, x_max, resolution_m)
    y_grid = np.arange(y_min, y_max, resolution_m)

    X, Y = np.meshgrid(x_grid, y_grid)

    # Coverage probability and SNR
    coverage = np.zeros_like(X)
    snr_db = np.zeros_like(X)

    for i in range(X.shape[0]):
        for j in range(X.shape[1]):
            vehicle_pos = np.array([X[i, j], Y[i, j], area.depth_m])

            # Find best relay
            best_snr = -np.inf

            for relay_pos in relay_positions:
                range_m = np.linalg.norm(vehicle_pos - relay_pos)

                # Link budget
                link_params = AcousticLinkParams(
                    range_m=range_m,
                    frequency_khz=frequency_khz
                )

                try:
                    link_budget = calculate_acoustic_link_budget(link_params)
                    snr = link_budget.snr_db

                    if snr > best_snr:
                        best_snr = snr

                except:
                    snr = -50.0

            snr_db[i, j] = best_snr

            # Coverage probability (sigmoid based on SNR)
            # Assume SNR > 10 dB is good, < 0 dB is bad
            coverage[i, j] = 1.0 / (1.0 + np.exp(-(best_snr - 5.0) / 2.0))

    return CoverageHeatmap(
        x_grid=x_grid,
        y_grid=y_grid,
        coverage_probability=coverage,
        snr_db=snr_db,
        relay_positions=relay_positions
    )


def predict_mission_uncertainty(
    path: WaypointPath,
    ekf_config: EKFConfig,
    update_rate_hz: float = 1.0,
    has_dvl: bool = True,
    has_lbl: bool = True
) -> UncertaintyPrediction:
    """
    Predict navigation uncertainty along mission path.

    Uses EKF covariance propagation.

    Args:
        path: Mission waypoint path
        ekf_config: EKF configuration
        update_rate_hz: Sensor update rate
        has_dvl: DVL available
        has_lbl: LBL available

    Returns:
        Uncertainty prediction
    """
    # Initialize EKF
    ekf = ExtendedKalmanFilter(ekf_config)

    # Time vector
    dt = 1.0 / update_rate_hz
    num_steps = int(path.estimated_duration_s / dt)
    time = np.arange(num_steps) * dt

    # Storage
    position_std = np.zeros(num_steps)
    velocity_std = np.zeros(num_steps)
    attitude_std = np.zeros(num_steps)

    for i in range(num_steps):
        # Propagate (IMU-only)
        accel_meas = np.array([0.0, 0.0, -9.81])  # Simplified
        gyro_meas = np.array([0.0, 0.0, 0.0])

        state = ekf.predict(accel_meas, gyro_meas, dt)

        # DVL update
        if has_dvl and i % 10 == 0:  # Every 10 steps
            vel_meas = np.array([2.0, 0.0, 0.0])  # Nominal
            state = ekf.update_dvl(vel_meas)

        # LBL update
        if has_lbl and i % 20 == 0:  # Every 20 steps
            # Simplified: assume position measurement
            pass

        # Extract uncertainties from covariance
        P = state.P

        # Position uncertainty (indices 0:3)
        pos_var = np.trace(P[0:3, 0:3]) / 3.0
        position_std[i] = np.sqrt(pos_var)

        # Velocity uncertainty (indices 3:6)
        vel_var = np.trace(P[3:6, 3:6]) / 3.0
        velocity_std[i] = np.sqrt(vel_var)

        # Attitude uncertainty (indices 6:9)
        att_var = np.trace(P[6:9, 6:9]) / 3.0
        attitude_std[i] = np.sqrt(att_var)

    # Final CEP (assume 2D circular error)
    final_cep = 1.177 * position_std[-1]  # CEP = 1.177 * sigma for 2D Gaussian

    return UncertaintyPrediction(
        time_s=time,
        position_std_m=position_std,
        velocity_std_ms=velocity_std,
        attitude_std_deg=np.rad2deg(attitude_std),
        final_position_cep_m=final_cep
    )


def generate_mission_plan(
    pattern: PathPattern,
    area: MissionArea,
    speed_ms: float = 2.0,
    **kwargs
) -> Dict[str, Any]:
    """
    Generate complete mission plan.

    Args:
        pattern: Path pattern type
        area: Mission area
        speed_ms: Vehicle speed
        **kwargs: Pattern-specific parameters

    Returns:
        Mission plan dictionary
    """
    # Generate path
    if pattern == PathPattern.LAWNMOWER:
        track_spacing = kwargs.get("track_spacing_m", 50.0)
        path = generate_lawnmower_path(area, track_spacing, speed_ms)

    elif pattern == PathPattern.SPIRAL:
        radius = kwargs.get("radius_m", 100.0)
        turns = kwargs.get("turns", 5)
        path = generate_spiral_path(area.center, radius, turns, area.depth_m, speed_ms)

    else:
        # Default: simple perimeter
        corners = np.array([
            [area.center[0] - area.width_m/2, area.center[1] - area.length_m/2, area.depth_m],
            [area.center[0] + area.width_m/2, area.center[1] - area.length_m/2, area.depth_m],
            [area.center[0] + area.width_m/2, area.center[1] + area.length_m/2, area.depth_m],
            [area.center[0] - area.width_m/2, area.center[1] + area.length_m/2, area.depth_m],
            [area.center[0] - area.width_m/2, area.center[1] - area.length_m/2, area.depth_m],
        ])
        distances = np.linalg.norm(np.diff(corners, axis=0), axis=1)
        headings = np.arctan2(np.diff(corners[:, 1]), np.diff(corners[:, 0]))
        headings = np.append(headings, headings[-1])

        path = WaypointPath(
            waypoints=corners,
            distances=distances,
            headings=headings,
            total_distance_m=np.sum(distances),
            estimated_duration_s=np.sum(distances) / speed_ms
        )

    # Optimize transponder placement
    transponders = optimize_transponder_placement(area)

    # GDOP heatmap
    gdop_map = compute_gdop_heatmap(transponders, area)

    # Coverage heatmap (assume buoys at area corners)
    buoys = transponders.copy()
    buoys[:, 2] = 0.0  # Surface buoys
    coverage_map = compute_coverage_heatmap(buoys, area)

    return {
        "pattern": pattern.value,
        "area": {
            "center": area.center.tolist(),
            "length_m": area.length_m,
            "width_m": area.width_m,
            "depth_m": area.depth_m
        },
        "path": {
            "waypoints": path.waypoints.tolist(),
            "total_distance_m": float(path.total_distance_m),
            "estimated_duration_s": float(path.estimated_duration_s),
            "num_waypoints": len(path.waypoints)
        },
        "transponders": {
            "positions": transponders.tolist(),
            "num_transponders": len(transponders)
        },
        "gdop_map": {
            "x_grid": gdop_map.x_grid.tolist(),
            "y_grid": gdop_map.y_grid.tolist(),
            "gdop_values": gdop_map.gdop_values.tolist(),
            "min_gdop": gdop_map.min_gdop,
            "max_gdop": gdop_map.max_gdop,
            "mean_gdop": gdop_map.mean_gdop
        },
        "coverage_map": {
            "x_grid": coverage_map.x_grid.tolist(),
            "y_grid": coverage_map.y_grid.tolist(),
            "coverage_probability": coverage_map.coverage_probability.tolist(),
            "snr_db": coverage_map.snr_db.tolist()
        }
    }
