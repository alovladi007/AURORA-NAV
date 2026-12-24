"""
Simulation utilities and common functions.
Coordinate transformations, rotations, statistics, etc.
"""
from typing import Tuple

import numpy as np
from numpy.typing import NDArray


def euler_to_dcm(roll: float, theta: float, psi: float) -> NDArray[np.float64]:
    """
    Convert Euler angles (roll, pitch, yaw) to Direction Cosine Matrix (DCM).

    Convention: ZYX (yaw-pitch-roll) rotation sequence.
    DCM transforms from body frame to navigation frame.

    Args:
        roll: Roll angle (phi) in radians
        theta: Pitch angle (theta) in radians
        psi: Yaw angle (psi) in radians

    Returns:
        3x3 DCM matrix
    """
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(theta), np.sin(theta)
    cy, sy = np.cos(psi), np.sin(psi)

    dcm = np.array([
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr]
    ])

    return dcm


def dcm_to_euler(dcm: NDArray[np.float64]) -> Tuple[float, float, float]:
    """
    Convert Direction Cosine Matrix to Euler angles.

    Args:
        dcm: 3x3 DCM matrix

    Returns:
        Tuple of (roll, pitch, yaw) in radians
    """
    pitch = np.arcsin(-dcm[2, 0])

    # Handle gimbal lock
    if np.abs(np.cos(pitch)) < 1e-8:
        roll = 0.0
        yaw = np.arctan2(-dcm[0, 1], dcm[1, 1])
    else:
        roll = np.arctan2(dcm[2, 1], dcm[2, 2])
        yaw = np.arctan2(dcm[1, 0], dcm[0, 0])

    return roll, pitch, yaw


def skew_symmetric(v: NDArray[np.float64]) -> NDArray[np.float64]:
    """
    Create skew-symmetric matrix from 3D vector.

    Used for cross product: skew(a) @ b = a x b

    Args:
        v: 3D vector [x, y, z]

    Returns:
        3x3 skew-symmetric matrix
    """
    return np.array([
        [0, -v[2], v[1]],
        [v[2], 0, -v[0]],
        [-v[1], v[0], 0]
    ])


def wrap_angle(angle: float) -> float:
    """
    Wrap angle to [-pi, pi] range.

    Args:
        angle: Angle in radians

    Returns:
        Wrapped angle in [-pi, pi]
    """
    return np.arctan2(np.sin(angle), np.cos(angle))


def quaternion_multiply(q1: NDArray[np.float64], q2: NDArray[np.float64]) -> NDArray[np.float64]:
    """
    Multiply two quaternions.

    Quaternion format: [w, x, y, z]

    Args:
        q1: First quaternion [w, x, y, z]
        q2: Second quaternion [w, x, y, z]

    Returns:
        Product quaternion
    """
    w1, x1, y1, z1 = q1
    w2, x2, y2, z2 = q2

    return np.array([
        w1*w2 - x1*x2 - y1*y2 - z1*z2,
        w1*x2 + x1*w2 + y1*z2 - z1*y2,
        w1*y2 - x1*z2 + y1*w2 + z1*x2,
        w1*z2 + x1*y2 - y1*x2 + z1*w2
    ])


def quaternion_to_dcm(q: NDArray[np.float64]) -> NDArray[np.float64]:
    """
    Convert quaternion to Direction Cosine Matrix.

    Args:
        q: Quaternion [w, x, y, z]

    Returns:
        3x3 DCM matrix
    """
    w, x, y, z = q

    dcm = np.array([
        [1 - 2*(y**2 + z**2), 2*(x*y - w*z), 2*(x*z + w*y)],
        [2*(x*y + w*z), 1 - 2*(x**2 + z**2), 2*(y*z - w*x)],
        [2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x**2 + y**2)]
    ])

    return dcm


def euler_to_quaternion(roll: float, pitch: float, yaw: float) -> NDArray[np.float64]:
    """
    Convert Euler angles to quaternion.

    Args:
        roll: Roll angle in radians
        pitch: Pitch angle in radians
        yaw: Yaw angle in radians

    Returns:
        Quaternion [w, x, y, z]
    """
    cr, sr = np.cos(roll/2), np.sin(roll/2)
    cp, sp = np.cos(pitch/2), np.sin(pitch/2)
    cy, sy = np.cos(yaw/2), np.sin(yaw/2)

    w = cr * cp * cy + sr * sp * sy
    x = sr * cp * cy - cr * sp * sy
    y = cr * sp * cy + sr * cp * sy
    z = cr * cp * sy - sr * sp * cy

    return np.array([w, x, y, z])


def geodetic_to_ned(lat: float, lon: float, alt: float,
                     lat0: float, lon0: float, alt0: float) -> NDArray[np.float64]:
    """
    Convert geodetic coordinates to local NED (North-East-Down) frame.

    Uses simple flat-earth approximation for short distances.

    Args:
        lat, lon, alt: Target position (degrees, degrees, meters)
        lat0, lon0, alt0: Reference position (degrees, degrees, meters)

    Returns:
        NED position [north, east, down] in meters
    """
    # Earth radius (approximate)
    R = 6371000.0  # meters

    # Convert to radians
    lat_rad, lon_rad = np.radians(lat), np.radians(lon)
    lat0_rad, lon0_rad = np.radians(lat0), np.radians(lon0)

    # Compute NED
    north = R * (lat_rad - lat0_rad)
    east = R * np.cos(lat0_rad) * (lon_rad - lon0_rad)
    down = -(alt - alt0)

    return np.array([north, east, down])


def ned_to_geodetic(ned: NDArray[np.float64],
                     lat0: float, lon0: float, alt0: float) -> Tuple[float, float, float]:
    """
    Convert local NED coordinates to geodetic.

    Args:
        ned: NED position [north, east, down] in meters
        lat0, lon0, alt0: Reference position (degrees, degrees, meters)

    Returns:
        Tuple of (lat, lon, alt) in degrees, degrees, meters
    """
    R = 6371000.0  # meters

    lat0_rad, lon0_rad = np.radians(lat0), np.radians(lon0)

    lat = lat0_rad + ned[0] / R
    lon = lon0_rad + ned[1] / (R * np.cos(lat0_rad))
    alt = alt0 - ned[2]

    return np.degrees(lat), np.degrees(lon), alt


def compute_range(pos1: NDArray[np.float64], pos2: NDArray[np.float64]) -> float:
    """
    Compute Euclidean distance between two 3D positions.

    Args:
        pos1: First position [x, y, z]
        pos2: Second position [x, y, z]

    Returns:
        Distance in same units as input
    """
    return np.linalg.norm(pos2 - pos1)


def compute_bearing_elevation(pos_vehicle: NDArray[np.float64],
                               pos_target: NDArray[np.float64]) -> Tuple[float, float]:
    """
    Compute bearing and elevation from vehicle to target.

    Args:
        pos_vehicle: Vehicle position [x, y, z]
        pos_target: Target position [x, y, z]

    Returns:
        Tuple of (bearing, elevation) in radians
        bearing: Horizontal angle from North (0 to 2*pi)
        elevation: Vertical angle from horizontal (-pi/2 to pi/2)
    """
    delta = pos_target - pos_vehicle

    # Horizontal distance
    horiz_dist = np.sqrt(delta[0]**2 + delta[1]**2)

    # Bearing (from North, clockwise)
    bearing = np.arctan2(delta[1], delta[0])
    if bearing < 0:
        bearing += 2 * np.pi

    # Elevation
    elevation = np.arctan2(-delta[2], horiz_dist)

    return bearing, elevation


def add_gaussian_noise(data: NDArray[np.float64],
                        noise_std: float,
                        rng: np.random.Generator | None = None) -> NDArray[np.float64]:
    """
    Add Gaussian noise to data.

    Args:
        data: Input data (any shape)
        noise_std: Standard deviation of noise
        rng: Random number generator (optional)

    Returns:
        Data with added noise
    """
    if rng is None:
        rng = np.random.default_rng()

    noise = rng.normal(0, noise_std, data.shape)
    return data + noise


def compute_gdop(vehicle_pos: NDArray[np.float64],
                 beacon_positions: NDArray[np.float64]) -> float:
    """
    Compute Geometric Dilution of Precision (GDOP) for ranging system.

    Args:
        vehicle_pos: Vehicle position [x, y, z]
        beacon_positions: Array of beacon positions (N x 3)

    Returns:
        GDOP value (lower is better)
    """
    n_beacons = beacon_positions.shape[0]

    if n_beacons < 4:
        return np.inf

    # Build geometry matrix
    H = np.zeros((n_beacons, 4))

    for i, beacon_pos in enumerate(beacon_positions):
        delta = vehicle_pos - beacon_pos
        range_val = np.linalg.norm(delta)

        if range_val < 1e-6:
            return np.inf

        # Unit vector and time component
        H[i, 0:3] = delta / range_val
        H[i, 3] = 1.0  # Clock bias term

    # GDOP = sqrt(trace((H'H)^-1))
    try:
        HTH_inv = np.linalg.inv(H.T @ H)
        gdop = np.sqrt(np.trace(HTH_inv))
        return gdop
    except np.linalg.LinAlgError:
        return np.inf


def generate_trajectory_waypoints(waypoints: list[dict],
                                    dt: float = 0.1) -> Tuple[NDArray[np.float64],
                                                               NDArray[np.float64],
                                                               NDArray[np.float64]]:
    """
    Generate smooth trajectory from waypoints with constant velocity segments.

    Args:
        waypoints: List of dicts with 'x', 'y', 'z', 'speed' keys
        dt: Time step in seconds

    Returns:
        Tuple of (times, positions, velocities)
        times: (N,) time array
        positions: (N, 3) position array
        velocities: (N, 3) velocity array
    """
    times = [0.0]
    positions = [np.array([waypoints[0]['x'], waypoints[0]['y'], waypoints[0]['z']])]
    velocities = [np.zeros(3)]

    for i in range(1, len(waypoints)):
        prev_wp = waypoints[i-1]
        curr_wp = waypoints[i]

        # Positions
        p_prev = np.array([prev_wp['x'], prev_wp['y'], prev_wp['z']])
        p_curr = np.array([curr_wp['x'], curr_wp['y'], curr_wp['z']])

        # Distance and direction
        delta = p_curr - p_prev
        distance = np.linalg.norm(delta)
        direction = delta / distance if distance > 0 else np.zeros(3)

        # Speed and time
        speed = curr_wp.get('speed', 1.0)
        segment_time = distance / speed if speed > 0 else 0.0
        n_steps = int(segment_time / dt) + 1

        # Generate segment
        for step in range(1, n_steps + 1):
            t = times[-1] + dt
            alpha = (step / n_steps)
            pos = p_prev + alpha * delta
            vel = direction * speed

            times.append(t)
            positions.append(pos)
            velocities.append(vel)

    return np.array(times), np.array(positions), np.array(velocities)


def compute_cep(errors: NDArray[np.float64]) -> float:
    """
    Compute Circular Error Probable (CEP) from 2D position errors.

    CEP is the radius of circle containing 50% of the errors.

    Args:
        errors: (N, 2) array of 2D position errors [x, y]

    Returns:
        CEP value in same units as errors
    """
    # Compute radial errors
    radial_errors = np.linalg.norm(errors, axis=1)

    # CEP is the median radial error (50th percentile)
    cep = np.median(radial_errors)

    return cep


def compute_r95(errors: NDArray[np.float64]) -> float:
    """
    Compute R95 (95th percentile) from 2D position errors.

    Args:
        errors: (N, 2) array of 2D position errors [x, y]

    Returns:
        R95 value in same units as errors
    """
    radial_errors = np.linalg.norm(errors, axis=1)
    r95 = np.percentile(radial_errors, 95)
    return r95
