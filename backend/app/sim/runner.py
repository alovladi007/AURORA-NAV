"""
Simulation runner that orchestrates all sensor models and produces results.
"""
import numpy as np
from typing import Dict, List, Any, Optional
from dataclasses import asdict

from app.sim.motion import TrajectoryGenerator, VehicleState
from app.sim.imu import IMUConfig, IMUSimulator
from app.sim.ins import simulate_ins_trajectory, compute_ins_errors, INSState
from app.sim.dvl import DVLConfig, DVLSimulator, simulate_dvl_aided_trajectory, compute_dvl_aiding_improvement
from app.sim.lbl import LBLConfig, LBLSimulator, simulate_lbl_trajectory, compute_lbl_cep
from app.sim.pressure import PressureConfig, PressureSensorSimulator
from app.sim.usbl import USBLConfig, USBLSimulator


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
        self.rng = np.random.default_rng(seed)

    def run_ins_drift_demo(self) -> Dict[str, Any]:
        """
        Run INS drift demonstration.

        Shows unbounded drift without corrections.

        Returns:
            Results dictionary with trajectories and errors
        """
        # Generate trajectory
        trajectory_config = self.config.get('trajectory', {})
        dt = trajectory_config.get('dt', 0.1)

        # Create simple straight-line trajectory
        start = np.array(trajectory_config.get('start', [0.0, 0.0]))
        end = np.array(trajectory_config.get('end', [1000.0, 0.0]))
        speed = trajectory_config.get('speed', 2.0)

        true_states = TrajectoryGenerator.straight_line(
            start, end, speed, dt, depth=-50.0
        )

        # IMU configuration
        imu_grade = self.config.get('imu_grade', 'tactical')
        if imu_grade == 'consumer':
            imu_config = IMUConfig.consumer_grade()
        elif imu_grade == 'navigation':
            imu_config = IMUConfig.navigation_grade()
        else:
            imu_config = IMUConfig.tactical_grade()

        imu_simulator = IMUSimulator(imu_config, seed=self.seed)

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
            'true_trajectory': self._format_vehicle_states(true_states),
            'ins_trajectory': self._format_ins_states(ins_states),
            'errors': errors,
            'imu_config': {
                'grade': imu_grade,
                'accel_noise_density': imu_config.accel_noise_density,
                'gyro_noise_density': imu_config.gyro_noise_density,
            }
        }

    def run_dvl_aiding_demo(self) -> Dict[str, Any]:
        """
        Run DVL aiding demonstration.

        Shows drift reduction from INS+DVL.

        Returns:
            Results dictionary
        """
        # Generate trajectory (lawnmower pattern for more interesting path)
        trajectory_config = self.config.get('trajectory', {})
        dt = trajectory_config.get('dt', 0.1)

        origin = np.array([0.0, 0.0])
        true_states = TrajectoryGenerator.lawnmower_pattern(
            origin=origin,
            length=500.0,
            width=300.0,
            spacing=50.0,
            speed=2.0,
            dt=dt,
            depth=-50.0
        )

        # IMU
        imu_config = IMUConfig.tactical_grade()
        imu_simulator = IMUSimulator(imu_config, seed=self.seed)

        # INS-only
        ins_states, _ = simulate_ins_trajectory(true_states, imu_simulator)

        # DVL configuration
        dvl_config = DVLConfig.standard()
        dvl_simulator = DVLSimulator(dvl_config, seed=self.seed)

        # DVL-aided
        aided_states, dvl_measurements = simulate_dvl_aided_trajectory(
            true_states,
            ins_states,
            dvl_simulator,
            seafloor_depth=-100.0
        )

        # Compute improvement
        improvement = compute_dvl_aiding_improvement(ins_states, aided_states, true_states)

        return {
            'type': 'dvl_aiding',
            'true_trajectory': self._format_vehicle_states(true_states),
            'ins_trajectory': self._format_ins_states(ins_states),
            'aided_trajectory': self._format_ins_states(aided_states),
            'improvement': improvement,
            'dvl_config': {
                'rate_hz': dvl_config.rate_hz,
                'velocity_noise_std': dvl_config.velocity_noise_std,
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

        return {
            'type': 'lbl_positioning',
            'true_trajectory': self._format_vehicle_states(true_states),
            'lbl_positions': [pos.tolist() if pos is not None else None for pos in lbl_positions],
            'gdops': [g if np.isfinite(g) else None for g in gdops],
            'valid_flags': valid_flags,
            'transponder_positions': lbl_simulator.get_transponder_positions().tolist(),
            'cep_m': cep,
            'rms_error_m': rms_error,
            'num_valid_measurements': sum(valid_flags),
        }

    def run_full_fusion_demo(self) -> Dict[str, Any]:
        """
        Run full sensor fusion demonstration.

        Combines INS, DVL, LBL, pressure in simplified fusion.

        Returns:
            Results dictionary
        """
        # For now, return placeholder
        # Full EKF implementation would go here
        return {
            'type': 'full_fusion',
            'message': 'Full EKF fusion - coming soon',
            'status': 'placeholder'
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
