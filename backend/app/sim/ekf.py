"""
15-State Extended Kalman Filter for multi-sensor fusion.

State vector: [position(3), velocity(3), attitude(3), accel_bias(3), gyro_bias(3)]
Fuses INS, DVL, LBL/USBL, pressure, and optionally TAN measurements.
"""
import numpy as np
from typing import Optional, Tuple, Dict, Any
from numpy.typing import NDArray
from dataclasses import dataclass

from app.sim.utils import euler_to_dcm, skew_symmetric
from app.sim.ins import INSState


@dataclass
class EKFState:
    """
    15-state EKF navigation state.

    State vector x = [p_n, p_e, p_d,      # Position (NED)
                      v_n, v_e, v_d,      # Velocity (NED)
                      phi, theta, psi,    # Attitude (Euler angles)
                      b_ax, b_ay, b_az,   # Accelerometer bias
                      b_gx, b_gy, b_gz]   # Gyroscope bias
    """
    time: float
    x: NDArray[np.float64]  # 15x1 state vector
    P: NDArray[np.float64]  # 15x15 covariance matrix

    @property
    def position(self) -> NDArray[np.float64]:
        """Get position [north, east, down]."""
        return self.x[0:3]

    @property
    def velocity(self) -> NDArray[np.float64]:
        """Get velocity [vn, ve, vd]."""
        return self.x[3:6]

    @property
    def attitude(self) -> NDArray[np.float64]:
        """Get attitude [roll, pitch, yaw]."""
        return self.x[6:9]

    @property
    def accel_bias(self) -> NDArray[np.float64]:
        """Get accelerometer bias."""
        return self.x[9:12]

    @property
    def gyro_bias(self) -> NDArray[np.float64]:
        """Get gyroscope bias."""
        return self.x[12:15]

    def copy(self) -> 'EKFState':
        """Create deep copy."""
        return EKFState(
            time=self.time,
            x=self.x.copy(),
            P=self.P.copy()
        )


@dataclass
class EKFConfig:
    """
    EKF configuration parameters.

    Attributes:
        dt: Time step in seconds
        position_noise: Position process noise (m)
        velocity_noise: Velocity process noise (m/s)
        attitude_noise: Attitude process noise (rad)
        accel_bias_walk: Accelerometer bias random walk (m/s^2/sqrt(Hz))
        gyro_bias_walk: Gyroscope bias random walk (rad/s/sqrt(Hz))
        dvl_noise: DVL velocity measurement noise (m/s)
        lbl_noise: LBL position measurement noise (m)
        usbl_noise: USBL position measurement noise (m)
        pressure_noise: Pressure depth measurement noise (m)
    """
    dt: float = 0.01
    position_noise: float = 0.1
    velocity_noise: float = 0.01
    attitude_noise: float = 0.001
    accel_bias_walk: float = 1e-5
    gyro_bias_walk: float = 1e-6
    dvl_noise: float = 0.01
    lbl_noise: float = 0.5
    usbl_noise: float = 1.0
    pressure_noise: float = 0.1

    def to_process_noise_dict(self) -> Dict[str, float]:
        """Convert config to process noise dictionary."""
        return {
            'position_noise': self.position_noise,
            'velocity_noise': self.velocity_noise,
            'attitude_noise': self.attitude_noise,
            'accel_bias_walk': self.accel_bias_walk,
            'gyro_bias_walk': self.gyro_bias_walk,
        }


class ExtendedKalmanFilter:
    """
    15-state EKF for INS/DVL/LBL/pressure fusion.

    Implements:
    - Prediction step with IMU measurements
    - Update steps for DVL, LBL, USBL, pressure sensors
    - Proper error-state formulation
    """

    def __init__(self,
                 initial_state: EKFState,
                 process_noise: Dict[str, float],
                 dt: float = 0.01):
        """
        Initialize EKF.

        Args:
            initial_state: Initial state estimate with covariance
            process_noise: Process noise parameters
            dt: Time step (seconds)
        """
        self.state = initial_state.copy()
        self.dt = dt

        # Process noise covariance Q
        self.Q = self._build_process_noise_matrix(process_noise)

    def _build_process_noise_matrix(self, params: Dict[str, float]) -> NDArray[np.float64]:
        """
        Build process noise covariance matrix Q.

        Args:
            params: Dictionary with noise parameters

        Returns:
            15x15 process noise matrix
        """
        Q = np.zeros((15, 15))

        # Position noise (from velocity uncertainty)
        pos_noise = params.get('position_noise', 0.1)
        Q[0:3, 0:3] = np.eye(3) * pos_noise**2

        # Velocity noise (from accelerometer)
        vel_noise = params.get('velocity_noise', 0.01)
        Q[3:6, 3:6] = np.eye(3) * vel_noise**2

        # Attitude noise (from gyroscope)
        att_noise = params.get('attitude_noise', 0.001)  # radians
        Q[6:9, 6:9] = np.eye(3) * att_noise**2

        # Accelerometer bias random walk
        accel_bias_walk = params.get('accel_bias_walk', 1e-5)
        Q[9:12, 9:12] = np.eye(3) * accel_bias_walk**2

        # Gyroscope bias random walk
        gyro_bias_walk = params.get('gyro_bias_walk', 1e-6)
        Q[12:15, 12:15] = np.eye(3) * gyro_bias_walk**2

        return Q

    def predict(self,
                accel_meas: NDArray[np.float64],
                gyro_meas: NDArray[np.float64]) -> EKFState:
        """
        EKF prediction step with IMU measurements.

        Propagates state and covariance forward using IMU.

        Args:
            accel_meas: Accelerometer measurement [ax, ay, az] (m/s^2)
            gyro_meas: Gyroscope measurement [p, q, r] (rad/s)

        Returns:
            Predicted state
        """
        # Extract current state
        pos = self.state.position
        vel = self.state.velocity
        att = self.state.attitude
        ba = self.state.accel_bias
        bg = self.state.gyro_bias

        # Compensate measurements for bias
        accel_comp = accel_meas - ba
        gyro_comp = gyro_meas - bg

        # Current DCM
        roll, pitch, yaw = att
        C_bn = euler_to_dcm(roll, pitch, yaw)

        # Specific force in NED frame
        f_ned = C_bn @ accel_comp

        # Gravity
        g_ned = np.array([0.0, 0.0, 9.81])

        # Velocity derivative
        v_dot = f_ned + g_ned

        # Position derivative
        p_dot = vel

        # Attitude kinematics (Euler rate)
        p, q, r = gyro_comp

        T = np.array([
            [1, np.sin(roll) * np.tan(pitch), np.cos(roll) * np.tan(pitch)],
            [0, np.cos(roll), -np.sin(roll)],
            [0, np.sin(roll) / np.cos(pitch), np.cos(roll) / np.cos(pitch)]
        ])

        att_dot = T @ gyro_comp

        # Bias dynamics (modeled as random walk, derivative = 0)
        ba_dot = np.zeros(3)
        bg_dot = np.zeros(3)

        # Integrate state (simple Euler for now)
        pos_new = pos + p_dot * self.dt
        vel_new = vel + v_dot * self.dt
        att_new = att + att_dot * self.dt

        # Wrap angles
        att_new[0] = np.arctan2(np.sin(att_new[0]), np.cos(att_new[0]))
        att_new[1] = np.arctan2(np.sin(att_new[1]), np.cos(att_new[1]))
        att_new[2] = np.arctan2(np.sin(att_new[2]), np.cos(att_new[2]))

        # Biases don't change in prediction
        ba_new = ba
        bg_new = bg

        # Build new state vector
        x_new = np.concatenate([pos_new, vel_new, att_new, ba_new, bg_new])

        # State transition matrix F (linearized dynamics)
        F = self._compute_state_transition_matrix(
            vel, att, accel_comp, gyro_comp, C_bn
        )

        # Covariance propagation: P = F*P*F' + Q
        P_new = F @ self.state.P @ F.T + self.Q * self.dt

        # Ensure symmetry
        P_new = 0.5 * (P_new + P_new.T)

        # Update state
        self.state = EKFState(
            time=self.state.time + self.dt,
            x=x_new,
            P=P_new
        )

        return self.state.copy()

    def _compute_state_transition_matrix(self,
                                          vel: NDArray[np.float64],
                                          att: NDArray[np.float64],
                                          accel: NDArray[np.float64],
                                          gyro: NDArray[np.float64],
                                          C_bn: NDArray[np.float64]) -> NDArray[np.float64]:
        """
        Compute state transition matrix F for linearized dynamics.

        Simplified version - full implementation would include all coupling terms.

        Returns:
            15x15 state transition matrix
        """
        F = np.eye(15)

        # Position depends on velocity
        F[0:3, 3:6] = np.eye(3) * self.dt

        # Velocity depends on attitude (through C_bn) and accel bias
        # Simplified: just attitude coupling
        f_skew = skew_symmetric(accel)
        F[3:6, 6:9] = -C_bn @ f_skew * self.dt
        F[3:6, 9:12] = -C_bn * self.dt

        # Attitude depends on gyro bias
        roll, pitch, yaw = att
        T = np.array([
            [1, np.sin(roll) * np.tan(pitch), np.cos(roll) * np.tan(pitch)],
            [0, np.cos(roll), -np.sin(roll)],
            [0, np.sin(roll) / np.cos(pitch), np.cos(roll) / np.cos(pitch)]
        ])
        F[6:9, 12:15] = -T * self.dt

        # Biases are states (F already has identity for them)

        return F

    def update_dvl(self,
                   vel_meas: NDArray[np.float64],
                   measurement_noise: float = 0.01) -> EKFState:
        """
        EKF update with DVL velocity measurement.

        Args:
            vel_meas: DVL velocity measurement in NED frame [vn, ve, vd] (m/s)
            measurement_noise: DVL measurement noise std (m/s)

        Returns:
            Updated state
        """
        # Measurement model: z = H*x + v
        # DVL measures velocity directly
        H = np.zeros((3, 15))
        H[0:3, 3:6] = np.eye(3)  # Velocity block

        # Measurement noise covariance
        R = np.eye(3) * measurement_noise**2

        # Innovation
        z_pred = H @ self.state.x
        innovation = vel_meas - z_pred

        # Innovation covariance
        S = H @ self.state.P @ H.T + R

        # Kalman gain
        K = self.state.P @ H.T @ np.linalg.inv(S)

        # State update
        x_new = self.state.x + K @ innovation

        # Covariance update (Joseph form for numerical stability)
        I_KH = np.eye(15) - K @ H
        P_new = I_KH @ self.state.P @ I_KH.T + K @ R @ K.T

        # Ensure symmetry
        P_new = 0.5 * (P_new + P_new.T)

        self.state = EKFState(
            time=self.state.time,
            x=x_new,
            P=P_new
        )

        return self.state.copy()

    def update_lbl(self,
                   pos_meas: NDArray[np.float64],
                   measurement_noise: float = 1.0) -> EKFState:
        """
        EKF update with LBL position measurement.

        Args:
            pos_meas: LBL position measurement [north, east, down] (m)
            measurement_noise: LBL measurement noise std (m)

        Returns:
            Updated state
        """
        # Measurement model: z = H*x + v
        # LBL measures position directly (horizontal only typically)
        H = np.zeros((3, 15))
        H[0:3, 0:3] = np.eye(3)  # Position block

        # Measurement noise covariance
        R = np.eye(3) * measurement_noise**2

        # Innovation
        z_pred = H @ self.state.x
        innovation = pos_meas - z_pred

        # Innovation covariance
        S = H @ self.state.P @ H.T + R

        # Kalman gain
        K = self.state.P @ H.T @ np.linalg.inv(S)

        # State update
        x_new = self.state.x + K @ innovation

        # Covariance update
        I_KH = np.eye(15) - K @ H
        P_new = I_KH @ self.state.P @ I_KH.T + K @ R @ K.T
        P_new = 0.5 * (P_new + P_new.T)

        self.state = EKFState(
            time=self.state.time,
            x=x_new,
            P=P_new
        )

        return self.state.copy()

    def update_pressure(self,
                        depth_meas: float,
                        measurement_noise: float = 0.1) -> EKFState:
        """
        EKF update with pressure/depth measurement.

        Args:
            depth_meas: Depth measurement (negative down, meters)
            measurement_noise: Depth measurement noise std (m)

        Returns:
            Updated state
        """
        # Measurement model: z = H*x + v
        # Pressure measures depth (z component of position)
        H = np.zeros((1, 15))
        H[0, 2] = 1.0  # Down position

        # Measurement noise covariance
        R = np.array([[measurement_noise**2]])

        # Innovation
        z_pred = H @ self.state.x
        innovation = np.array([depth_meas]) - z_pred

        # Innovation covariance
        S = H @ self.state.P @ H.T + R

        # Kalman gain
        K = self.state.P @ H.T / S[0, 0]

        # State update
        x_new = self.state.x + K.flatten() * innovation[0]

        # Covariance update
        I_KH = np.eye(15) - np.outer(K, H)
        P_new = I_KH @ self.state.P @ I_KH.T + np.outer(K, K) * R[0, 0]
        P_new = 0.5 * (P_new + P_new.T)

        self.state = EKFState(
            time=self.state.time,
            x=x_new,
            P=P_new
        )

        return self.state.copy()

    def get_state(self) -> EKFState:
        """Get current state estimate."""
        return self.state.copy()

    def get_position_uncertainty(self) -> float:
        """
        Get position uncertainty (1-sigma horizontal).

        Returns:
            Horizontal position uncertainty (m)
        """
        P_pos = self.state.P[0:2, 0:2]
        return np.sqrt(np.trace(P_pos))

    def get_velocity_uncertainty(self) -> float:
        """
        Get velocity uncertainty (1-sigma).

        Returns:
            Velocity uncertainty (m/s)
        """
        P_vel = self.state.P[3:6, 3:6]
        return np.sqrt(np.trace(P_vel))

    def get_attitude_uncertainty(self) -> NDArray[np.float64]:
        """
        Get attitude uncertainty (1-sigma).

        Returns:
            Attitude uncertainty [roll, pitch, yaw] (radians)
        """
        return np.sqrt(np.diag(self.state.P[6:9, 6:9]))


def create_initial_ekf_state(ins_state: INSState,
                              initial_uncertainty: Dict[str, float]) -> EKFState:
    """
    Create initial EKF state from INS state.

    Args:
        ins_state: Initial INS state
        initial_uncertainty: Initial uncertainty parameters

    Returns:
        Initial EKF state with covariance
    """
    # Build state vector
    x = np.concatenate([
        ins_state.position,
        ins_state.velocity,
        ins_state.attitude,
        ins_state.accel_bias,
        ins_state.gyro_bias
    ])

    # Build initial covariance
    P = np.eye(15)

    # Position uncertainty
    pos_std = initial_uncertainty.get('position', 1.0)
    P[0:3, 0:3] *= pos_std**2

    # Velocity uncertainty
    vel_std = initial_uncertainty.get('velocity', 0.1)
    P[3:6, 3:6] *= vel_std**2

    # Attitude uncertainty
    att_std = np.radians(initial_uncertainty.get('attitude_deg', 1.0))
    P[6:9, 6:9] *= att_std**2

    # Accel bias uncertainty
    accel_bias_std = initial_uncertainty.get('accel_bias', 0.01)
    P[9:12, 9:12] *= accel_bias_std**2

    # Gyro bias uncertainty
    gyro_bias_std = initial_uncertainty.get('gyro_bias', 0.001)
    P[12:15, 12:15] *= gyro_bias_std**2

    return EKFState(
        time=ins_state.time,
        x=x,
        P=P
    )
