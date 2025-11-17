"""
AUV motion model and trajectory generation.

Provides 6-DOF kinematics and trajectory patterns for simulation.
"""
import numpy as np
from typing import Dict, List, Tuple
from numpy.typing import NDArray
from dataclasses import dataclass

from app.sim.utils import euler_to_dcm


@dataclass
class VehicleState:
    """
    Complete 6-DOF vehicle state.

    Position and velocity in NED (North-East-Down) frame.
    Orientation as Euler angles (roll, pitch, yaw).
    """
    time: float
    position: NDArray[np.float64]  # [north, east, down] in meters
    velocity: NDArray[np.float64]  # [vn, ve, vd] in m/s
    attitude: NDArray[np.float64]  # [roll, pitch, yaw] in radians
    angular_velocity: NDArray[np.float64]  # [p, q, r] in rad/s

    def copy(self) -> 'VehicleState':
        """Create a deep copy of the state."""
        return VehicleState(
            time=self.time,
            position=self.position.copy(),
            velocity=self.velocity.copy(),
            attitude=self.attitude.copy(),
            angular_velocity=self.angular_velocity.copy()
        )


class TrajectoryGenerator:
    """
    Generates common AUV trajectory patterns.
    """

    @staticmethod
    def straight_line(start: NDArray[np.float64],
                       end: NDArray[np.float64],
                       speed: float,
                       dt: float,
                       depth: float = -50.0) -> List[VehicleState]:
        """
        Generate straight-line trajectory from start to end.

        Args:
            start: Start position [north, east] in meters
            end: End position [north, east] in meters
            speed: Vehicle speed in m/s
            dt: Time step in seconds
            depth: Constant depth (negative down) in meters

        Returns:
            List of VehicleState objects
        """
        # Compute direction and distance
        delta = end - start
        distance = np.linalg.norm(delta)
        direction = delta / distance

        # Heading (yaw)
        yaw = np.arctan2(direction[1], direction[0])

        # Time duration
        duration = distance / speed
        n_steps = int(duration / dt) + 1

        # Generate states
        states = []
        for i in range(n_steps):
            t = i * dt
            alpha = min(t / duration, 1.0)

            pos = np.array([
                start[0] + alpha * delta[0],
                start[1] + alpha * delta[1],
                depth
            ])

            vel = np.array([direction[0] * speed, direction[1] * speed, 0.0])

            state = VehicleState(
                time=t,
                position=pos,
                velocity=vel,
                attitude=np.array([0.0, 0.0, yaw]),
                angular_velocity=np.zeros(3)
            )
            states.append(state)

        return states

    @staticmethod
    def lawnmower_pattern(origin: NDArray[np.float64],
                          length: float,
                          width: float,
                          spacing: float,
                          speed: float,
                          dt: float,
                          depth: float = -50.0,
                          heading: float = 0.0) -> List[VehicleState]:
        """
        Generate lawnmower (boustrophedon) survey pattern.

        Args:
            origin: Starting position [north, east] in meters
            length: Pattern length in meters (along heading direction)
            width: Pattern width in meters (perpendicular to heading)
            spacing: Track spacing in meters
            speed: Vehicle speed in m/s
            dt: Time step in seconds
            depth: Constant depth in meters
            heading: Pattern orientation in radians (0 = North)

        Returns:
            List of VehicleState objects
        """
        # Number of tracks
        n_tracks = int(width / spacing) + 1

        # Rotation matrix for pattern orientation
        cos_h, sin_h = np.cos(heading), np.sin(heading)
        R = np.array([[cos_h, -sin_h], [sin_h, cos_h]])

        states = []
        t = 0.0

        for track in range(n_tracks):
            # Lateral offset
            lateral_offset = track * spacing

            # Direction (alternate)
            if track % 2 == 0:
                # Forward
                start_along, end_along = 0.0, length
                direction = 1.0
            else:
                # Backward
                start_along, end_along = length, 0.0
                direction = -1.0

            # Local coordinates
            start_local = np.array([start_along, lateral_offset])
            end_local = np.array([end_along, lateral_offset])

            # Transform to global
            start_global = origin + R @ start_local
            end_global = origin + R @ end_local

            # Generate track
            delta = end_global - start_global
            track_distance = np.linalg.norm(delta)
            track_direction = delta / track_distance
            track_yaw = np.arctan2(track_direction[1], track_direction[0])

            track_duration = track_distance / speed
            n_steps = int(track_duration / dt) + 1

            for i in range(n_steps):
                alpha = i / (n_steps - 1) if n_steps > 1 else 0.0

                pos = np.array([
                    start_global[0] + alpha * delta[0],
                    start_global[1] + alpha * delta[1],
                    depth
                ])

                vel = np.array([
                    track_direction[0] * speed,
                    track_direction[1] * speed,
                    0.0
                ])

                state = VehicleState(
                    time=t,
                    position=pos,
                    velocity=vel,
                    attitude=np.array([0.0, 0.0, track_yaw]),
                    angular_velocity=np.zeros(3)
                )
                states.append(state)
                t += dt

            # Turn time (assume instantaneous heading change for simplicity)
            # In reality, add circular arc turn here

        return states

    @staticmethod
    def circular_path(center: NDArray[np.float64],
                      radius: float,
                      speed: float,
                      dt: float,
                      n_loops: int = 1,
                      depth: float = -50.0) -> List[VehicleState]:
        """
        Generate circular trajectory.

        Args:
            center: Circle center [north, east] in meters
            radius: Circle radius in meters
            speed: Vehicle speed in m/s
            dt: Time step in seconds
            n_loops: Number of complete loops
            depth: Constant depth in meters

        Returns:
            List of VehicleState objects
        """
        # Angular velocity
        omega = speed / radius

        # Total time
        period = 2 * np.pi / omega
        duration = period * n_loops
        n_steps = int(duration / dt) + 1

        states = []
        for i in range(n_steps):
            t = i * dt
            theta = omega * t

            # Position (circle in NE plane)
            pos = np.array([
                center[0] + radius * np.cos(theta),
                center[1] + radius * np.sin(theta),
                depth
            ])

            # Velocity (tangent to circle)
            vel = np.array([
                -radius * omega * np.sin(theta),
                radius * omega * np.cos(theta),
                0.0
            ])

            # Heading (tangent direction)
            yaw = theta + np.pi / 2

            state = VehicleState(
                time=t,
                position=pos,
                velocity=vel,
                attitude=np.array([0.0, 0.0, yaw]),
                angular_velocity=np.array([0.0, 0.0, omega])
            )
            states.append(state)

        return states

    @staticmethod
    def figure_eight(center: NDArray[np.float64],
                     radius: float,
                     speed: float,
                     dt: float,
                     n_loops: int = 1,
                     depth: float = -50.0) -> List[VehicleState]:
        """
        Generate figure-eight (lemniscate) trajectory.

        Args:
            center: Pattern center [north, east] in meters
            radius: Lobe radius in meters
            speed: Vehicle speed in m/s (approximate, varies along path)
            dt: Time step in seconds
            n_loops: Number of complete figure-eights
            depth: Constant depth in meters

        Returns:
            List of VehicleState objects
        """
        # Parametric lemniscate: r^2 = a^2 * cos(2*theta)
        # We'll use a simpler parametric form:
        # x(t) = a * sin(t)
        # y(t) = a * sin(t) * cos(t)

        a = radius
        omega = speed / (2 * a)  # Approximate angular velocity

        period = 2 * np.pi / omega
        duration = period * n_loops
        n_steps = int(duration / dt) + 1

        states = []
        for i in range(n_steps):
            t = i * dt
            theta = omega * t

            # Position
            x = a * np.sin(theta)
            y = a * np.sin(theta) * np.cos(theta)

            pos = np.array([
                center[0] + x,
                center[1] + y,
                depth
            ])

            # Velocity
            dx = a * omega * np.cos(theta)
            dy = a * omega * (np.cos(2*theta))

            vel = np.array([dx, dy, 0.0])

            # Heading
            yaw = np.arctan2(dy, dx)

            state = VehicleState(
                time=t,
                position=pos,
                velocity=vel,
                attitude=np.array([0.0, 0.0, yaw]),
                angular_velocity=np.zeros(3)
            )
            states.append(state)

        return states

    @staticmethod
    def from_waypoints(waypoints: List[Dict],
                       dt: float) -> List[VehicleState]:
        """
        Generate trajectory from waypoints with straight-line segments.

        Args:
            waypoints: List of dicts with 'north', 'east', 'depth', 'speed' keys
            dt: Time step in seconds

        Returns:
            List of VehicleState objects
        """
        if len(waypoints) < 2:
            raise ValueError("Need at least 2 waypoints")

        states = []
        t = 0.0

        for i in range(len(waypoints) - 1):
            wp_start = waypoints[i]
            wp_end = waypoints[i + 1]

            # Positions
            pos_start = np.array([wp_start['north'], wp_start['east'], wp_start['depth']])
            pos_end = np.array([wp_end['north'], wp_end['east'], wp_end['depth']])

            # Horizontal distance and direction
            delta_horiz = pos_end[:2] - pos_start[:2]
            dist_horiz = np.linalg.norm(delta_horiz)
            dir_horiz = delta_horiz / dist_horiz if dist_horiz > 0 else np.zeros(2)

            # Vertical change
            delta_depth = pos_end[2] - pos_start[2]

            # Speed and heading
            speed = wp_end.get('speed', 1.0)
            yaw = np.arctan2(dir_horiz[1], dir_horiz[0])

            # Pitch (dive angle)
            total_dist = np.linalg.norm(pos_end - pos_start)
            pitch = np.arcsin(-delta_depth / total_dist) if total_dist > 0 else 0.0

            # Duration
            duration = total_dist / speed if speed > 0 else 0.0
            n_steps = int(duration / dt) + 1

            # Generate segment
            for step in range(n_steps):
                alpha = step / (n_steps - 1) if n_steps > 1 else 0.0

                pos = pos_start + alpha * (pos_end - pos_start)

                # Velocity in body frame then transform to NED
                vel_body = np.array([speed, 0.0, 0.0])
                dcm = euler_to_dcm(0.0, pitch, yaw)
                vel_ned = dcm @ vel_body

                state = VehicleState(
                    time=t,
                    position=pos,
                    velocity=vel_ned,
                    attitude=np.array([0.0, pitch, yaw]),
                    angular_velocity=np.zeros(3)
                )
                states.append(state)
                t += dt

        return states


def propagate_6dof(state: VehicleState,
                   accel_body: NDArray[np.float64],
                   angular_accel: NDArray[np.float64],
                   dt: float) -> VehicleState:
    """
    Propagate 6-DOF vehicle dynamics forward one time step.

    Simple Euler integration for demonstration.
    In practice, use higher-order integration.

    Args:
        state: Current vehicle state
        accel_body: Specific force in body frame [fx, fy, fz] in m/s^2
        angular_accel: Angular acceleration [p_dot, q_dot, r_dot] in rad/s^2
        dt: Time step in seconds

    Returns:
        New vehicle state at time t + dt
    """
    # Extract current state
    pos = state.position
    vel = state.velocity
    att = state.attitude
    omega = state.angular_velocity

    # Transform acceleration to NED frame
    dcm = euler_to_dcm(att[0], att[1], att[2])
    accel_ned = dcm @ accel_body

    # Add gravity
    gravity_ned = np.array([0.0, 0.0, 9.81])
    accel_ned = accel_ned + gravity_ned

    # Update velocity and position
    vel_new = vel + accel_ned * dt
    pos_new = pos + vel * dt + 0.5 * accel_ned * dt**2

    # Update angular velocity and attitude
    omega_new = omega + angular_accel * dt
    att_new = att + omega * dt

    # Wrap angles
    att_new[0] = np.arctan2(np.sin(att_new[0]), np.cos(att_new[0]))  # roll
    att_new[1] = np.arctan2(np.sin(att_new[1]), np.cos(att_new[1]))  # pitch
    att_new[2] = np.arctan2(np.sin(att_new[2]), np.cos(att_new[2]))  # yaw

    return VehicleState(
        time=state.time + dt,
        position=pos_new,
        velocity=vel_new,
        attitude=att_new,
        angular_velocity=omega_new
    )
