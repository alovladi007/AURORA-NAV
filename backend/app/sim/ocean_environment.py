"""
Ocean Environment Modeling

Models dynamic ocean environments including:
- Ocean currents (steady and time-varying)
- Sound velocity profiles (temperature/salinity stratification)
- Surface wave effects on buoys
- Seafloor scattering
- Temporal and spatial variability

Enables realistic simulation of environmental effects on navigation and communications.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Callable, Tuple
from enum import Enum


class CurrentModel(str, Enum):
    """Ocean current model types."""
    UNIFORM = "uniform"  # Constant current
    SHEAR = "shear"  # Depth-dependent shear
    TIDAL = "tidal"  # Tidal oscillation
    EDDY = "eddy"  # Rotating eddy/gyre
    RANDOM = "random"  # Random walk


@dataclass
class OceanCurrent:
    """Ocean current at a point."""
    velocity: NDArray[np.float64]  # [vx, vy, vz] in m/s
    position: NDArray[np.float64]  # [x, y, z]
    timestamp: float


@dataclass
class SoundVelocityProfile:
    """Sound velocity profile with depth."""
    depths_m: NDArray[np.float64]  # Depth values (negative, e.g., -100 m)
    velocities_ms: NDArray[np.float64]  # Sound speed at each depth
    temperature_c: Optional[NDArray[np.float64]] = None
    salinity_ppt: Optional[NDArray[np.float64]] = None


@dataclass
class WaveState:
    """Sea surface wave state."""
    significant_wave_height_m: float  # H_s
    peak_period_s: float  # T_p
    direction_deg: float  # Mean wave direction
    timestamp: float


class OceanEnvironment:
    """
    Dynamic ocean environment model.
    """

    def __init__(
        self,
        current_model: CurrentModel = CurrentModel.UNIFORM,
        base_current_ms: NDArray[np.float64] = None
    ):
        """
        Initialize ocean environment.

        Args:
            current_model: Type of current model
            base_current_ms: Base current velocity [vx, vy, vz]
        """
        self.current_model = current_model

        if base_current_ms is None:
            self.base_current = np.array([0.5, 0.0, 0.0])  # 0.5 m/s eastward
        else:
            self.base_current = base_current_ms

        self.time = 0.0

    def get_current(
        self,
        position: NDArray[np.float64],
        time: float
    ) -> OceanCurrent:
        """
        Get ocean current at position and time.

        Args:
            position: [x, y, z] position
            time: Current time

        Returns:
            Ocean current
        """
        if self.current_model == CurrentModel.UNIFORM:
            velocity = self.base_current.copy()

        elif self.current_model == CurrentModel.SHEAR:
            # Depth-dependent (stronger at surface)
            depth = position[2]
            # Exponential decay with depth
            magnitude_factor = np.exp(depth / 50.0)  # Decay over 50 m
            velocity = self.base_current * magnitude_factor

        elif self.current_model == CurrentModel.TIDAL:
            # Tidal oscillation (12.42 hr period)
            tidal_period_s = 12.42 * 3600.0
            omega = 2.0 * np.pi / tidal_period_s

            # Oscillating east-west component
            tidal_amplitude = 0.3  # m/s
            vx = self.base_current[0] + tidal_amplitude * np.sin(omega * time)
            vy = self.base_current[1]
            vz = self.base_current[2]

            velocity = np.array([vx, vy, vz])

        elif self.current_model == CurrentModel.EDDY:
            # Rotating eddy centered at origin
            x, y, z = position
            r = np.sqrt(x**2 + y**2)

            if r < 1e-6:
                velocity = self.base_current.copy()
            else:
                # Tangential velocity (counter-clockwise)
                # v_theta = V_max * (r / R) * exp(-r / R)
                R = 1000.0  # Eddy radius
                V_max = 1.0  # Max velocity

                v_theta = V_max * (r / R) * np.exp(-r / R)

                # Convert to Cartesian
                vx = -v_theta * y / r
                vy = v_theta * x / r
                vz = 0.0

                velocity = np.array([vx, vy, vz]) + self.base_current

        elif self.current_model == CurrentModel.RANDOM:
            # Random walk current (changes slowly)
            # Use time-based seed for consistency
            rng = np.random.RandomState(int(time / 10.0))  # Update every 10 s
            perturbation = rng.randn(3) * 0.1  # 0.1 m/s std
            velocity = self.base_current + perturbation

        else:
            velocity = self.base_current.copy()

        return OceanCurrent(
            velocity=velocity,
            position=position,
            timestamp=time
        )

    def get_sound_velocity_profile(
        self,
        position: NDArray[np.float64],
        time: float,
        max_depth_m: float = -200.0
    ) -> SoundVelocityProfile:
        """
        Get sound velocity profile at location.

        Uses Munk profile or simplified model.

        Args:
            position: [x, y, z] position
            time: Current time
            max_depth_m: Maximum depth to compute

        Returns:
            Sound velocity profile
        """
        # Depth range
        depths = np.linspace(0, max_depth_m, 50)

        # Simplified model: temperature-driven
        # T(z) = T_surface + dT/dz * z
        T_surface = 20.0  # °C
        thermocline_depth = -50.0
        T_deep = 4.0

        temperatures = np.where(
            depths > thermocline_depth,
            T_surface,
            T_surface + (T_deep - T_surface) * (depths - thermocline_depth) / (max_depth_m - thermocline_depth)
        )

        # Salinity (assumed constant)
        salinity = np.full_like(depths, 35.0)

        # Mackenzie equation for sound speed
        # c = 1448.96 + 4.591*T - 0.05304*T^2 + 0.0002374*T^3 + ...
        #     + 1.340*(S - 35) + 0.0163*z + ...

        T = temperatures
        S = salinity
        z = -depths  # Positive depth for formula

        c = (1448.96 +
             4.591 * T -
             0.05304 * T**2 +
             0.0002374 * T**3 +
             1.340 * (S - 35) +
             0.0163 * z +
             1.675e-7 * z**2)

        return SoundVelocityProfile(
            depths_m=depths,
            velocities_ms=c,
            temperature_c=temperatures,
            salinity_ppt=salinity
        )

    def get_wave_state(
        self,
        position: NDArray[np.float64],
        time: float
    ) -> WaveState:
        """
        Get surface wave state.

        Uses simplified Pierson-Moskowitz spectrum.

        Args:
            position: [x, y, z] position
            time: Current time

        Returns:
            Wave state
        """
        # Simplified: wave height varies with time (storm passage)
        # Base significant wave height
        H_s_base = 2.0  # meters

        # Modulate with slow variation
        variation_period_s = 6 * 3600.0  # 6 hours
        omega = 2.0 * np.pi / variation_period_s
        H_s = H_s_base * (1.0 + 0.5 * np.sin(omega * time))

        # Peak period (related to wave height)
        # T_p ≈ 3.6 * sqrt(H_s) for PM spectrum
        T_p = 3.6 * np.sqrt(H_s)

        # Wave direction (assume constant for simplicity)
        direction_deg = 90.0  # Coming from east

        return WaveState(
            significant_wave_height_m=H_s,
            peak_period_s=T_p,
            direction_deg=direction_deg,
            timestamp=time
        )

    def apply_current_to_trajectory(
        self,
        vehicle_velocity: NDArray[np.float64],
        position: NDArray[np.float64],
        time: float,
        dt: float
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Apply ocean current to vehicle trajectory.

        Args:
            vehicle_velocity: Vehicle velocity through water
            position: Current position
            time: Current time
            dt: Time step

        Returns:
            (new_position, over_ground_velocity)
        """
        current = self.get_current(position, time)

        # Velocity over ground = velocity through water + current
        velocity_over_ground = vehicle_velocity + current.velocity

        # Update position
        new_position = position + velocity_over_ground * dt

        return new_position, velocity_over_ground


def generate_environmental_report(
    environment: OceanEnvironment,
    position: NDArray[np.float64],
    time: float
) -> Dict[str, Any]:
    """
    Generate environmental conditions report.

    Args:
        environment: Ocean environment
        position: Position to query
        time: Time to query

    Returns:
        Environmental report dictionary
    """
    # Current
    current = environment.get_current(position, time)

    # Sound velocity profile
    svp = environment.get_sound_velocity_profile(position, time)

    # Wave state
    waves = environment.get_wave_state(position, time)

    return {
        "position": position.tolist(),
        "time": time,
        "current": {
            "velocity_ms": current.velocity.tolist(),
            "speed_ms": float(np.linalg.norm(current.velocity)),
            "direction_deg": float(np.rad2deg(np.arctan2(current.velocity[1], current.velocity[0])))
        },
        "sound_velocity_profile": {
            "depths_m": svp.depths_m.tolist(),
            "velocities_ms": svp.velocities_ms.tolist(),
            "surface_speed_ms": float(svp.velocities_ms[0]),
            "deep_speed_ms": float(svp.velocities_ms[-1]),
            "min_speed_ms": float(np.min(svp.velocities_ms)),
            "max_speed_ms": float(np.max(svp.velocities_ms))
        },
        "waves": {
            "significant_height_m": waves.significant_wave_height_m,
            "peak_period_s": waves.peak_period_s,
            "direction_deg": waves.direction_deg
        }
    }
