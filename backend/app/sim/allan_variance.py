"""
Allan Variance analysis for IMU characterization.

Computes Allan variance and Allan deviation to extract noise parameters from IMU data.
"""
from typing import Any, Dict, Tuple

import numpy as np
from numpy.typing import NDArray


def compute_allan_variance(data: NDArray[np.float64],
                             rate_hz: float,
                             max_tau_factor: int = 100) -> Tuple[NDArray[np.float64],
                                                                   NDArray[np.float64]]:
    """
    Compute Allan variance for a time series.

    Args:
        data: Time series data (1D array)
        rate_hz: Sampling rate (Hz)
        max_tau_factor: Maximum averaging time as factor of sampling interval

    Returns:
        Tuple of (tau_values, allan_variance)
        tau_values: Averaging times (seconds)
        allan_variance: Allan variance at each tau
    """
    n = len(data)
    dt = 1.0 / rate_hz

    # Averaging times (tau) to evaluate
    # Use log spacing for better coverage
    m_values = np.unique(np.logspace(0, np.log10(min(n // 10, max_tau_factor)), 50, dtype=int))

    tau_values = []
    allan_var = []

    for m in m_values:
        if m >= n // 2:
            break

        tau = m * dt
        tau_values.append(tau)

        # Compute clusters (averaged values)
        n_clusters = n // m
        clusters = np.zeros(n_clusters)

        for i in range(n_clusters):
            clusters[i] = np.mean(data[i*m:(i+1)*m])

        # Allan variance: 0.5 * mean((cluster[i+1] - cluster[i])^2)
        if len(clusters) > 1:
            diffs = np.diff(clusters)
            avar = 0.5 * np.mean(diffs**2)
            allan_var.append(avar)
        else:
            allan_var.append(0.0)

    return np.array(tau_values), np.array(allan_var)


def compute_allan_deviation(data: NDArray[np.float64],
                              rate_hz: float,
                              max_tau_factor: int = 100) -> Tuple[NDArray[np.float64],
                                                                    NDArray[np.float64]]:
    """
    Compute Allan deviation (square root of Allan variance).

    Args:
        data: Time series data
        rate_hz: Sampling rate (Hz)
        max_tau_factor: Maximum averaging time factor

    Returns:
        Tuple of (tau_values, allan_deviation)
    """
    tau, avar = compute_allan_variance(data, rate_hz, max_tau_factor)
    adev = np.sqrt(avar)
    return tau, adev


def identify_noise_parameters(tau: NDArray[np.float64],
                                adev: NDArray[np.float64],
                                sensor_type: str = 'gyro') -> Dict[str, float]:
    """
    Identify noise parameters from Allan deviation curve.

    Extracts:
    - Quantization noise (slope = -1)
    - Random walk (slope = -0.5)
    - Bias instability (minimum)
    - Rate random walk (slope = +0.5)

    Args:
        tau: Averaging times (seconds)
        adev: Allan deviation values
        sensor_type: 'gyro' or 'accel'

    Returns:
        Dictionary with identified parameters
    """
    # Find bias instability (minimum of Allan deviation)
    min_idx = np.argmin(adev)
    bias_instability = adev[min_idx]
    bias_instability_tau = tau[min_idx]

    # Estimate random walk at tau = 1 second
    # ADEV(tau=1) ≈ random_walk / sqrt(1)
    tau_1_idx = np.argmin(np.abs(tau - 1.0))
    random_walk = adev[tau_1_idx]

    # Estimate rate random walk at tau = 100 seconds (slope = +0.5)
    # ADEV(tau) = rate_rw * sqrt(tau / 3)
    if len(tau) > 10:
        tau_100_idx = np.argmin(np.abs(tau - 100.0))
        if tau_100_idx < len(tau):
            rate_random_walk = adev[tau_100_idx] / np.sqrt(tau[tau_100_idx] / 3.0)
        else:
            rate_random_walk = 0.0
    else:
        rate_random_walk = 0.0

    # Units depend on sensor type
    if sensor_type == 'gyro':
        units_bi = 'deg/hr'
        units_rw = 'deg/sqrt(hr)'
        units_rrw = 'deg/hr^(3/2)'

        # Convert if data was in rad/s
        # Assume input data was in rad/s for gyro
        bias_instability_deg_hr = np.degrees(bias_instability) * 3600
        random_walk_deg_sqrthr = np.degrees(random_walk) * 60  # sqrt(hr) = 60*sqrt(s)
        rate_rw_deg = np.degrees(rate_random_walk) * 60 * np.sqrt(3600)
    else:
        units_bi = 'mg'
        units_rw = 'mg/sqrt(Hz)'
        units_rrw = 'mg'

        # Convert if data was in m/s^2
        # Assume input was in m/s^2
        bias_instability_mg = bias_instability / 9.81 * 1000
        random_walk_mg = random_walk / 9.81 * 1000
        rate_rw_mg = rate_random_walk / 9.81 * 1000

        bias_instability_deg_hr = bias_instability_mg
        random_walk_deg_sqrthr = random_walk_mg
        rate_rw_deg = rate_rw_mg

    return {
        'bias_instability': bias_instability,
        'bias_instability_tau': bias_instability_tau,
        'random_walk': random_walk,
        'rate_random_walk': rate_random_walk,
        'bias_instability_units': f'{bias_instability_deg_hr:.6f} {units_bi}',
        'random_walk_units': f'{random_walk_deg_sqrthr:.6f} {units_rw}',
        'rate_random_walk_units': f'{rate_rw_deg:.6f} {units_rrw}',
    }


def generate_imu_sample_data(duration_hours: float,
                               rate_hz: float,
                               bias_instability: float,
                               random_walk: float,
                               sensor_type: str = 'gyro',
                               seed: int | None = None) -> NDArray[np.float64]:
    """
    Generate synthetic IMU data with known characteristics for testing.

    Args:
        duration_hours: Duration of data (hours)
        rate_hz: Sampling rate (Hz)
        bias_instability: Bias instability parameter
        random_walk: Random walk parameter
        sensor_type: 'gyro' or 'accel'
        seed: Random seed

    Returns:
        Synthetic IMU data array
    """
    rng = np.random.default_rng(seed)

    n_samples = int(duration_hours * 3600 * rate_hz)
    dt = 1.0 / rate_hz

    # Generate time-varying bias (Brownian motion)
    bias = np.zeros(n_samples)
    bias_walk_std = bias_instability / np.sqrt(dt)

    for i in range(1, n_samples):
        bias[i] = bias[i-1] + rng.normal(0, bias_walk_std) * dt

    # Add random walk (white noise)
    white_noise = rng.normal(0, random_walk * np.sqrt(rate_hz), n_samples)

    # Combined signal
    data = bias + white_noise

    return data


def plot_allan_deviation_slope_lines(tau: NDArray[np.float64]) -> Dict[str, NDArray[np.float64]]:
    """
    Generate reference slope lines for Allan deviation plot.

    Args:
        tau: Averaging times

    Returns:
        Dictionary with reference lines
    """
    tau_ref = tau

    # Reference slopes
    slopes = {
        'slope_minus_1': tau_ref**(-1),  # Quantization noise
        'slope_minus_0.5': tau_ref**(-0.5),  # Random walk
        'slope_0': np.ones_like(tau_ref),  # Bias instability
        'slope_plus_0.5': tau_ref**(0.5),  # Rate random walk
        'slope_plus_1': tau_ref,  # Rate ramp
    }

    return slopes


def characterize_imu_from_data(gyro_data: NDArray[np.float64],
                                 accel_data: NDArray[np.float64],
                                 rate_hz: float) -> Dict[str, Any]:
    """
    Characterize IMU from measured data.

    Args:
        gyro_data: Gyroscope data (3, N) - [gx, gy, gz]
        accel_data: Accelerometer data (3, N) - [ax, ay, az]
        rate_hz: Sampling rate (Hz)

    Returns:
        Dictionary with characterization results
    """
    results = {
        'gyro': {},
        'accel': {},
        'rate_hz': rate_hz,
    }

    # Analyze each gyro axis
    for axis_idx, axis_name in enumerate(['x', 'y', 'z']):
        tau, adev = compute_allan_deviation(gyro_data[axis_idx], rate_hz)
        params = identify_noise_parameters(tau, adev, sensor_type='gyro')

        results['gyro'][axis_name] = {
            'tau': tau.tolist(),
            'adev': adev.tolist(),
            'parameters': params
        }

    # Analyze each accel axis
    for axis_idx, axis_name in enumerate(['x', 'y', 'z']):
        tau, adev = compute_allan_deviation(accel_data[axis_idx], rate_hz)
        params = identify_noise_parameters(tau, adev, sensor_type='accel')

        results['accel'][axis_name] = {
            'tau': tau.tolist(),
            'adev': adev.tolist(),
            'parameters': params
        }

    return results
