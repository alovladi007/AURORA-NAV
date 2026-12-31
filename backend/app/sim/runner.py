"""
Simulation runner that orchestrates all sensor models and produces results.
"""
from typing import Any, Dict, List, Optional

import numpy as np
from numpy.typing import NDArray

from app.sim.demo_inputs import DemoInputs
from app.sim.dvl import (
    DVLConfig,
    DVLSimulator,
    compute_dvl_aiding_improvement,
    simulate_dvl_aided_trajectory,
)
from app.sim.ekf import (
    EKFConfig,
    ExtendedKalmanFilter,
    create_initial_ekf_state,
)
from app.sim.imu import IMUConfig, IMUSimulator
from app.sim.ins import (
    INSState,
    compute_ins_errors,
    compute_specific_force,
    simulate_ins_trajectory,
)
from app.sim.lbl import LBLConfig, LBLSimulator, compute_lbl_cep, simulate_lbl_trajectory
from app.sim.motion import TrajectoryGenerator, VehicleState
from app.sim.pressure import PressureConfig, PressureSensorSimulator


class SimulationRunner:
    """
    High-level simulation runner that coordinates all sensor models.
    """

    def __init__(self, config: Dict[str, Any], seed: Optional[int] = None):
        """
        Initialize simulation runner.

        Args:
            config: Simulation configuration dictionary
            seed: Random seed for reproducibility
        """
        self.config = config
        self.seed = seed

    def _apply_imu_overrides(self, imu_config):
        """Apply Monte-Carlo per-run randomization from config['imu_config'].

        The MC engine writes accel_bias_init / gyro_bias_init / noise_factor
        into the run config; without this hook those overrides were silently
        ignored and every run produced near-identical results.
        """
        overrides = self.config.get('imu_config') or {}
        if not overrides:
            return imu_config

        if overrides.get('accel_bias_init') is not None:
            imu_config.accel_bias_init = np.asarray(overrides['accel_bias_init'], dtype=float)
        if overrides.get('gyro_bias_init') is not None:
            imu_config.gyro_bias_init = np.asarray(overrides['gyro_bias_init'], dtype=float)
        noise_factor = overrides.get('noise_factor')
        if noise_factor is not None:
            imu_config.accel_noise_density *= float(noise_factor)
            imu_config.gyro_noise_density *= float(noise_factor)
        return imu_config

    @staticmethod
    def _align_imu_rate(imu_config, dt: float):
        """Match the IMU sample rate to the integration step.

        Noise standard deviations scale with sqrt(rate_hz); simulating a
        100 Hz IMU while integrating 1 s steps injects 10x too much noise
        per step and wildly overstates drift.
        """
        if dt and dt > 0:
            imu_config.rate_hz = 1.0 / dt
        return imu_config

    def _demo_imu(self, controls: DemoInputs) -> IMUSimulator:
        presets = {
            'consumer': IMUConfig.consumer_grade,
            'tactical': IMUConfig.tactical_grade,
            'navigation': IMUConfig.navigation_grade,
        }
        imu = self._align_imu_rate(presets[controls.imu_grade](), controls.dt)
        # The sliders supply per-sample standard deviations in SI units.
        # Invert IMUSimulator's g/√Hz and deg/√hour conversions at this rate.
        if controls.accel_noise_m_s2 is not None:
            imu.accel_noise_density = controls.accel_noise_m_s2 / (9.81 * np.sqrt(imu.rate_hz))
        if controls.gyro_noise_rad_s is not None:
            imu.gyro_noise_density = np.degrees(controls.gyro_noise_rad_s) * np.sqrt(3600 / imu.rate_hz)
        return IMUSimulator(self._apply_imu_overrides(imu), seed=self.seed)

    @staticmethod
    def _imu_settings(imu: IMUSimulator, grade: str) -> dict:
        return {
            'grade': grade,
            'rate_hz': imu.config.rate_hz,
            'accel_noise_density': imu.config.accel_noise_density,
            'gyro_noise_density': imu.config.gyro_noise_density,
            'accel_noise_m_s2': imu.accel_noise_std,
            'gyro_noise_rad_s': imu.gyro_noise_std,
        }

    @staticmethod
    def _demo_trajectory(controls: DemoInputs, *, dvl: bool) -> List[VehicleState]:
        path = controls.trajectory
        start = np.asarray(path.start)
        if controls.duration_s is not None:
            # Use the same timed straight line for both comparisons. Generate
            # one spare interval to avoid floor rounding dropping the endpoint.
            intervals = round(controls.duration_s / controls.dt)
            end = start + np.array([(intervals + 1) * controls.dt * path.speed, 0.0])
            states = TrajectoryGenerator.straight_line(start, end, path.speed, controls.dt)
            return states[:intervals + 1]
        if dvl and path.end is None:
            return TrajectoryGenerator.lawnmower_pattern(
                origin=start, length=500.0, width=300.0, spacing=50.0,
                speed=path.speed, dt=controls.dt, depth=-50.0,
            )
        end = np.asarray(path.end or [1000.0, 0.0])
        return TrajectoryGenerator.straight_line(start, end, path.speed, controls.dt)

    def run_ins_drift_demo(self) -> Dict[str, Any]:
        """
        Run INS drift demonstration.

        Shows unbounded drift without corrections.

        Returns:
            Results dictionary with trajectories and errors
        """
        controls = DemoInputs.parse(self.config, dvl=False)
        true_states = self._demo_trajectory(controls, dvl=False)
        imu_simulator = self._demo_imu(controls)

        # Run INS simulation
        ins_states, _ = simulate_ins_trajectory(
            true_states,
            imu_simulator,
            initial_alignment_perfect=True
        )

        # Compute errors
        errors = compute_ins_errors(ins_states, true_states)

        # Format results
        return {
            'type': 'ins_drift',
            'duration_s': true_states[-1].time,
            'dt': controls.dt,
            'true_trajectory': self._format_vehicle_states(true_states),
            'ins_trajectory': self._format_ins_states(ins_states),
            'errors': errors,
            'imu_config': self._imu_settings(imu_simulator, controls.imu_grade),
        }

    def run_dvl_aiding_demo(self) -> Dict[str, Any]:
        """
        Run DVL aiding demonstration.

        Shows drift reduction from INS+DVL.

        Returns:
            Results dictionary
        """
        controls = DemoInputs.parse(self.config, dvl=True)
        true_states = self._demo_trajectory(controls, dvl=True)
        imu_simulator = self._demo_imu(controls)

        # INS-only
        ins_states, _ = simulate_ins_trajectory(true_states, imu_simulator)

        # DVL configuration
        dvl_config = DVLConfig.standard()
        if controls.dvl_noise_ms is not None:
            dvl_config.velocity_noise_std = dvl_config.velocity_noise_std_ms = controls.dvl_noise_ms
        dvl_simulator = DVLSimulator(dvl_config, seed=self.seed)

        # DVL-aided
        aided_states, dvl_measurements = simulate_dvl_aided_trajectory(
            true_states,
            ins_states,
            dvl_simulator,
            seafloor_depth=true_states[0].position[2] - controls.altitude_m
        )

        # Compute improvement
        improvement = compute_dvl_aiding_improvement(ins_states, aided_states, true_states)
        if not np.isfinite(improvement['improvement_factor']):
            improvement['improvement_factor'] = None

        return {
            'type': 'dvl_aiding',
            'duration_s': true_states[-1].time,
            'dt': controls.dt,
            'true_trajectory': self._format_vehicle_states(true_states),
            'ins_trajectory': self._format_ins_states(ins_states),
            'aided_trajectory': self._format_ins_states(aided_states),
            'improvement': improvement,
            'imu_config': self._imu_settings(imu_simulator, controls.imu_grade),
            'dvl_velocities': [v.tolist() if v is not None else None for v in dvl_measurements],
            'measurement_counts': {
                'dvl_attempts': len(dvl_measurements) - 1,
                'dvl_updates': sum(v is not None for v in dvl_measurements),
            },
            'dvl_config': {
                'rate_hz': dvl_config.rate_hz,
                'sample_rate_hz': 1.0 / controls.dt,
                'velocity_noise_std': dvl_config.velocity_noise_std,
                'altitude_m': controls.altitude_m,
                'min_altitude_m': dvl_config.min_altitude_m,
                'max_altitude_m': dvl_config.max_altitude_m,
            }
        }

    def run_lbl_positioning_demo(self) -> Dict[str, Any]:
        """
        Run LBL positioning demonstration.

        Shows acoustic positioning with GDOP analysis.

        Returns:
            Results dictionary
        """
        # Trajectory
        dt = 0.5
        true_states = TrajectoryGenerator.circular_path(
            center=np.array([0.0, 0.0]),
            radius=200.0,
            speed=1.5,
            dt=dt,
            n_loops=2,
            depth=-50.0
        )

        # LBL configuration - square array
        lbl_config = LBLConfig.square_array(
            center=np.array([0.0, 0.0]),
            size=500.0,
            depth=-80.0
        )

        lbl_simulator = LBLSimulator(lbl_config, seed=self.seed)

        # Simulate LBL
        lbl_positions, gdops, valid_flags = simulate_lbl_trajectory(
            true_states,
            lbl_simulator
        )

        # Compute errors for valid measurements
        position_errors = []
        for i, (lbl_pos, valid) in enumerate(zip(lbl_positions, valid_flags)):
            if valid and lbl_pos is not None:
                err = lbl_pos - true_states[i].position
                position_errors.append(err)

        position_errors = np.array(position_errors)

        # CEP
        if len(position_errors) > 0:
            cep = compute_lbl_cep(position_errors)
            rms_error = np.sqrt(np.mean(np.sum(position_errors[:, :2]**2, axis=1)))
        else:
            cep = 0.0
            rms_error = 0.0

        # Spatial GDOP map over the operating area (for the frontend heatmap).
        # GDOP at a point = sqrt(trace((G^T G)^-1)) where G's rows are unit
        # vectors from the point to each transponder.
        transponders = lbl_simulator.get_transponder_positions()
        grid_n = 25
        gdop_x = np.linspace(-400.0, 400.0, grid_n)
        gdop_y = np.linspace(-400.0, 400.0, grid_n)
        gdop_grid = np.zeros((grid_n, grid_n))
        for gi, north in enumerate(gdop_x):
            for gj, east in enumerate(gdop_y):
                point = np.array([north, east, -50.0])
                vectors = transponders - point
                dists = np.linalg.norm(vectors, axis=1)
                dists[dists < 1e-6] = 1e-6
                G = vectors / dists[:, None]
                try:
                    gdop_grid[gi, gj] = float(
                        np.sqrt(np.trace(np.linalg.inv(G.T @ G)))
                    )
                except np.linalg.LinAlgError:
                    gdop_grid[gi, gj] = float('nan')
        # Cap extreme values so the heatmap color scale stays readable
        gdop_grid = np.nan_to_num(gdop_grid, nan=10.0)
        gdop_grid = np.clip(gdop_grid, 0.0, 10.0)

        return {
            'type': 'lbl_positioning',
            'true_trajectory': self._format_vehicle_states(true_states),
            'lbl_positions': [pos.tolist() if pos is not None else None for pos in lbl_positions],
            'gdops': [g if np.isfinite(g) else None for g in gdops],
            'valid_flags': valid_flags,
            'transponder_positions': transponders.tolist(),
            'cep_m': cep,
            'rms_error_m': rms_error,
            'num_valid_measurements': sum(valid_flags),
            'gdop_grid': gdop_grid.tolist(),
            'gdop_x': gdop_x.tolist(),
            'gdop_y': gdop_y.tolist(),
        }

    def run_full_fusion_demo(self) -> Dict[str, Any]:
        """
        Run full 15-state EKF sensor fusion demonstration.

        Combines INS (IMU), DVL, LBL, and pressure measurements in a
        15-state Extended Kalman Filter. Demonstrates how multi-sensor fusion
        bounds the unbounded INS drift to a steady-state error.

        Returns:
            Results dictionary with true trajectory, INS-only drift,
            EKF fused estimate, per-axis errors, and uncertainty bounds.
        """
        # --- Configuration ---
        trajectory_config = self.config.get('trajectory', {})
        dt = trajectory_config.get('dt', 0.5)

        seafloor_depth = trajectory_config.get('seafloor_depth', -100.0)
        cruise_depth = trajectory_config.get('depth', -50.0)

        # Sensor update rates (relative to IMU/prediction at every step)
        dvl_interval = max(1, int(self.config.get('dvl_rate_divisor', 2)))   # DVL every 2 steps
        lbl_interval = max(1, int(self.config.get('lbl_rate_divisor', 2)))   # LBL absolute fix every 2 steps
        pressure_interval = max(1, int(self.config.get('pressure_rate_divisor', 2)))

        # --- Generate true trajectory (lawnmower for an interesting path) ---
        origin = np.array([0.0, 0.0])
        true_states = TrajectoryGenerator.lawnmower_pattern(
            origin=origin,
            length=400.0,
            width=200.0,
            spacing=50.0,
            speed=2.0,
            dt=dt,
            depth=cruise_depth,
        )

        if len(true_states) < 2:
            return {
                'type': 'full_fusion',
                'error': 'Trajectory too short for fusion',
            }

        # --- Sensor simulators ---
        imu_grade = self.config.get('imu_grade', 'tactical')
        if imu_grade == 'consumer':
            imu_config = IMUConfig.consumer_grade()
        elif imu_grade == 'navigation':
            imu_config = IMUConfig.navigation_grade()
        else:
            imu_config = IMUConfig.tactical_grade()
        imu_config.dt = dt
        imu_config = self._apply_imu_overrides(imu_config)
        imu_config = self._align_imu_rate(imu_config, dt)
        imu_simulator = IMUSimulator(imu_config, seed=self.seed)

        dvl_config = DVLConfig.standard()
        dvl_simulator = DVLSimulator(dvl_config, seed=self.seed)

        lbl_config = LBLConfig.square_array(
            center=np.array([0.0, 0.0]),
            size=600.0,
            depth=-80.0,
        )
        lbl_simulator = LBLSimulator(lbl_config, seed=self.seed)

        pressure_config = PressureConfig()
        pressure_simulator = PressureSensorSimulator(pressure_config, seed=self.seed)

        # --- INS-only baseline (for comparison) ---
        ins_states, _ = simulate_ins_trajectory(true_states, imu_simulator)

        # Reset IMU simulator so the EKF run uses a fresh (but statistically
        # equivalent) error realization.
        imu_config = self._apply_imu_overrides(imu_config)
        imu_config = self._align_imu_rate(imu_config, dt)
        imu_simulator = IMUSimulator(imu_config, seed=self.seed)

        # --- Initialize EKF ---
        # DVL measurement noise must account not only for the sensor's own
        # body-frame noise but also for the heading-coupling error introduced
        # when transforming the body-frame velocity to NED using the (unaided,
        # drifting) attitude estimate. At cruise speed v, a heading error
        # sigma_psi maps to a cross-track velocity error ~ v * sigma_psi. We
        # inflate R accordingly so the filter stays consistent and lets the
        # absolute LBL fixes bound the solution.
        cruise_speed = 2.0
        heading_sigma_rad = np.radians(self.config.get('heading_sigma_deg', 1.5))
        dvl_effective_noise = float(
            np.sqrt(dvl_config.velocity_noise_std ** 2 + (cruise_speed * heading_sigma_rad) ** 2)
        )

        ekf_cfg = EKFConfig(
            dt=dt,
            position_noise=self.config.get('position_noise', 0.5),
            velocity_noise=self.config.get('velocity_noise', 0.3),
            attitude_noise=self.config.get('attitude_noise', 0.001),
            dvl_noise=self.config.get('dvl_noise', dvl_effective_noise),
            lbl_noise=self.config.get('lbl_noise', 0.5),
            pressure_noise=pressure_config.depth_noise_std if hasattr(pressure_config, 'depth_noise_std') else 0.1,
        )

        initial_ins = INSState(
            time=true_states[0].time,
            position=true_states[0].position.copy(),
            velocity=true_states[0].velocity.copy(),
            attitude=true_states[0].attitude.copy(),
            accel_bias=np.zeros(3),
            gyro_bias=np.zeros(3),
        )
        initial_ekf_state = create_initial_ekf_state(
            initial_ins,
            initial_uncertainty={
                'position': 1.0,
                'velocity': 0.1,
                'attitude_deg': 1.0,
                'accel_bias': 0.01,
                'gyro_bias': 0.001,
            },
        )

        ekf = ExtendedKalmanFilter(
            initial_state=initial_ekf_state,
            process_noise=ekf_cfg.to_process_noise_dict(),
            dt=dt,
        )

        # --- Run fusion loop ---
        ekf_positions: List[NDArray] = [initial_ekf_state.position.copy()]
        position_uncertainty: List[float] = [ekf.get_position_uncertainty()]
        ekf_times: List[float] = [initial_ekf_state.time]

        n_dvl = n_lbl = n_pressure = 0

        for i in range(1, len(true_states)):
            true_state = true_states[i]
            prev_state = true_states[i - 1]
            step_dt = true_state.time - prev_state.time
            if step_dt <= 0:
                step_dt = dt

            # True specific force from finite-difference acceleration
            accel_ned = (true_state.velocity - prev_state.velocity) / step_dt
            specific_force_true = compute_specific_force(
                accel_ned,
                true_state.attitude[0],
                true_state.attitude[1],
                true_state.attitude[2],
            )

            # IMU measurement -> EKF predict
            accel_meas, gyro_meas = imu_simulator.measure(
                specific_force_true,
                true_state.angular_velocity,
            )
            ekf.predict(accel_meas, gyro_meas)

            # DVL update (body-frame velocity transformed to NED)
            if i % dvl_interval == 0:
                # Altitude above seafloor (positive). Trajectory uses
                # negative-down convention, so altitude = |vehicle - seafloor|.
                altitude = abs(true_state.position[2] - seafloor_depth)
                vel_body_meas, valid = dvl_simulator.measure_ned(
                    true_state.velocity,
                    altitude,
                    true_state.attitude[0],
                    true_state.attitude[1],
                    true_state.attitude[2],
                )
                if valid and vel_body_meas is not None:
                    # Transform body-frame DVL measurement back to NED using
                    # the EKF's current attitude estimate.
                    from app.sim.utils import euler_to_dcm
                    est_att = ekf.state.attitude
                    C_bn = euler_to_dcm(est_att[0], est_att[1], est_att[2])
                    vel_ned_meas = C_bn @ vel_body_meas
                    ekf.update_dvl(vel_ned_meas, measurement_noise=ekf_cfg.dvl_noise)
                    n_dvl += 1

            # Pressure / depth update
            if i % pressure_interval == 0:
                depth_meas = pressure_simulator.measure_depth(true_state.position[2])
                ekf.update_pressure(depth_meas, measurement_noise=ekf_cfg.pressure_noise)
                n_pressure += 1

            # LBL position update (range measurements -> position fix)
            if i % lbl_interval == 0:
                ranges = lbl_simulator.measure_ranges(true_state.position)
                lbl_pos, gdop = lbl_simulator.compute_position(
                    ranges,
                    initial_guess=ekf.state.position.copy(),
                )
                if lbl_pos is not None and np.isfinite(gdop):
                    ekf.update_lbl(np.asarray(lbl_pos), measurement_noise=ekf_cfg.lbl_noise)
                    n_lbl += 1

            ekf_positions.append(ekf.state.position.copy())
            position_uncertainty.append(ekf.get_position_uncertainty())
            ekf_times.append(ekf.state.time)

        # --- Error analysis ---
        true_positions = np.array([s.position for s in true_states])
        ins_positions = np.array([s.position for s in ins_states])
        ekf_positions_arr = np.array(ekf_positions)

        n = min(len(true_positions), len(ekf_positions_arr), len(ins_positions))
        true_positions = true_positions[:n]
        ins_positions = ins_positions[:n]
        ekf_positions_arr = ekf_positions_arr[:n]

        ins_horizontal_error = np.linalg.norm(
            ins_positions[:, :2] - true_positions[:, :2], axis=1
        )
        ekf_horizontal_error = np.linalg.norm(
            ekf_positions_arr[:, :2] - true_positions[:, :2], axis=1
        )

        ins_final_error = float(ins_horizontal_error[-1])
        ekf_final_error = float(ekf_horizontal_error[-1])
        ekf_rms_error = float(np.sqrt(np.mean(ekf_horizontal_error ** 2)))
        ins_rms_error = float(np.sqrt(np.mean(ins_horizontal_error ** 2)))

        distance_traveled = float(
            np.sum(np.linalg.norm(np.diff(true_positions[:, :2], axis=0), axis=1))
        )
        ins_drift_percent = (
            ins_final_error / distance_traveled * 100 if distance_traveled > 0 else 0.0
        )
        ekf_drift_percent = (
            ekf_final_error / distance_traveled * 100 if distance_traveled > 0 else 0.0
        )
        improvement_factor = (
            ins_final_error / ekf_final_error if ekf_final_error > 1e-6 else float('inf')
        )

        return {
            'type': 'full_fusion',
            'simulation_type': 'full_fusion',
            'true_trajectory': self._format_vehicle_states(true_states[:n]),
            'ins_trajectory': self._format_ins_states(ins_states[:n]),
            'ekf_trajectory': [
                {
                    'time': float(ekf_times[i]),
                    'position': ekf_positions_arr[i].tolist(),
                }
                for i in range(n)
            ],
            'errors': {
                'ins_horizontal_error_m': ins_horizontal_error.tolist(),
                'ekf_horizontal_error_m': ekf_horizontal_error.tolist(),
                'position_uncertainty_1sigma_m': position_uncertainty[:n],
                'ins_final_error_m': ins_final_error,
                'ekf_final_error_m': ekf_final_error,
                'ins_rms_error_m': ins_rms_error,
                'ekf_rms_error_m': ekf_rms_error,
                'final_horizontal_error_m': ekf_final_error,
                'drift_percent': ekf_drift_percent,
            },
            'improvement': {
                'ins_drift_percent': ins_drift_percent,
                'ekf_drift_percent': ekf_drift_percent,
                'position_improvement_factor': float(improvement_factor),
                'distance_traveled_m': distance_traveled,
            },
            'measurement_counts': {
                'imu_predictions': n - 1,
                'dvl_updates': n_dvl,
                'lbl_updates': n_lbl,
                'pressure_updates': n_pressure,
            },
            'config': {
                'imu_grade': imu_grade,
                'dt': dt,
                'ekf_states': 15,
                'sensors_fused': ['IMU', 'DVL', 'LBL', 'Pressure'],
            },
        }

    def _format_vehicle_states(self, states: List[VehicleState]) -> List[Dict]:
        """Convert VehicleState list to dictable format."""
        return [
            {
                'time': s.time,
                'position': s.position.tolist(),
                'velocity': s.velocity.tolist(),
                'attitude': s.attitude.tolist(),
            }
            for s in states
        ]

    def _format_ins_states(self, states: List[INSState]) -> List[Dict]:
        """Convert INSState list to dictable format."""
        return [
            {
                'time': s.time,
                'position': s.position.tolist(),
                'velocity': s.velocity.tolist(),
                'attitude': s.attitude.tolist(),
            }
            for s in states
        ]


def run_simulation(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Main entry point for running simulations.

    Args:
        config: Simulation configuration

    Returns:
        Results dictionary
    """
    sim_type = config.get('simulation_type', 'ins_drift')
    seed = config.get('seed', None)

    runner = SimulationRunner(config, seed=seed)

    if sim_type == 'ins_drift':
        return runner.run_ins_drift_demo()
    elif sim_type == 'dvl_aiding':
        return runner.run_dvl_aiding_demo()
    elif sim_type == 'lbl_positioning':
        return runner.run_lbl_positioning_demo()
    elif sim_type == 'full_fusion':
        return runner.run_full_fusion_demo()
    else:
        raise ValueError(f"Unknown simulation type: {sim_type}")
