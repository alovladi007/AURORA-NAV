"""
Sound Velocity Profile (SVP) module.

Models sound speed variation with depth for acoustic propagation.
"""
import numpy as np
from numpy.typing import NDArray


def compute_sound_speed(temperature: float,
                        salinity: float,
                        depth: float) -> float:
    """
    Compute sound speed using Mackenzie equation.

    Args:
        temperature: Temperature in Celsius
        salinity: Salinity in PSU
        depth: Depth in meters (positive)

    Returns:
        Sound speed in m/s
    """
    T = temperature
    S = salinity
    D = depth

    # Mackenzie equation
    c = (1448.96 + 4.591*T - 0.05304*T**2 + 0.0002374*T**3 +
         0.0160*D + (1.340 - 0.01025*T) * (S - 35.0) +
         1.675e-7*D**2 - 7.139e-13*T*D**3)

    return c


def generate_svp_profile(depths: NDArray[np.float64],
                         surface_temp: float = 15.0,
                         surface_salinity: float = 35.0,
                         temp_gradient: float = -0.1) -> NDArray[np.float64]:
    """
    Generate typical ocean SVP.

    Args:
        depths: Array of depths (positive, meters)
        surface_temp: Surface temperature (C)
        surface_salinity: Surface salinity (PSU)
        temp_gradient: Temperature gradient with depth (C/m)

    Returns:
        Array of sound speeds (m/s)
    """
    sound_speeds = np.zeros_like(depths)

    for i, depth in enumerate(depths):
        temp = surface_temp + temp_gradient * depth
        sound_speeds[i] = compute_sound_speed(temp, surface_salinity, depth)

    return sound_speeds


def apply_svp_correction(measured_range: float,
                          depth: float,
                          svp_profile: NDArray[np.float64]) -> float:
    """
    Apply SVP correction to acoustic range measurement.

    Simplified model - just adds bias based on depth.

    Args:
        measured_range: Measured range (m)
        depth: Vehicle depth (m)
        svp_profile: Sound speed profile

    Returns:
        Corrected range (m)
    """
    # Simplified: assume small correction
    return measured_range * (1.0 + 0.0001 * depth)
