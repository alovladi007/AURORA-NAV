"""
Data export utilities for simulation results.

Supports CSV, JSON, and MATLAB .mat formats.
"""
import csv
import json
from io import BytesIO, StringIO
from typing import Any, Dict, List

import numpy as np


def export_to_csv(data: Dict[str, Any]) -> str:
    """
    Export simulation data to CSV format.

    Args:
        data: Simulation results dictionary

    Returns:
        CSV string
    """
    output = StringIO()
    writer = csv.writer(output)

    # Write header
    writer.writerow(['# AURORA-NAV Simulation Results'])
    writer.writerow(['# Simulation Type:', data.get('type', 'unknown')])
    writer.writerow([])

    # Extract trajectory data
    if 'true_trajectory' in data:
        trajectory = data['true_trajectory']

        # Header
        writer.writerow(['time', 'north', 'east', 'down', 'vn', 've', 'vd',
                          'roll', 'pitch', 'yaw'])

        # Data rows
        for state in trajectory:
            row = [
                state['time'],
                state['position'][0], state['position'][1], state['position'][2],
                state['velocity'][0], state['velocity'][1], state['velocity'][2],
                state['attitude'][0], state['attitude'][1], state['attitude'][2],
            ]
            writer.writerow(row)

    # Write error statistics if available
    if 'errors' in data:
        writer.writerow([])
        writer.writerow(['# Error Statistics'])
        for key, value in data['errors'].items():
            if isinstance(value, (int, float)):
                writer.writerow([key, value])

    return output.getvalue()


def export_to_json(data: Dict[str, Any], pretty: bool = True) -> str:
    """
    Export simulation data to JSON format.

    Args:
        data: Simulation results dictionary
        pretty: Whether to pretty-print

    Returns:
        JSON string
    """
    if pretty:
        return json.dumps(data, indent=2)
    else:
        return json.dumps(data)


def export_to_matlab(data: Dict[str, Any]) -> bytes:
    """
    Export simulation data to MATLAB .mat format.

    Args:
        data: Simulation results dictionary

    Returns:
        Binary .mat file data
    """
    try:
        from scipy.io import savemat
    except ImportError:
        raise ImportError("scipy required for MATLAB export")

    # Convert data to MATLAB-compatible format
    mat_data = {}

    # Metadata
    mat_data['simulation_type'] = data.get('type', 'unknown')

    # Trajectory data
    if 'true_trajectory' in data:
        trajectory = data['true_trajectory']
        n = len(trajectory)

        mat_data['time'] = np.array([s['time'] for s in trajectory])
        mat_data['position'] = np.array([s['position'] for s in trajectory])
        mat_data['velocity'] = np.array([s['velocity'] for s in trajectory])
        mat_data['attitude'] = np.array([s['attitude'] for s in trajectory])

    # Error statistics
    if 'errors' in data:
        for key, value in data['errors'].items():
            if isinstance(value, (int, float)):
                mat_data[f'error_{key}'] = value
            elif isinstance(value, np.ndarray):
                mat_data[f'error_{key}'] = value

    # Save to BytesIO
    output = BytesIO()
    savemat(output, mat_data)
    output.seek(0)

    return output.getvalue()


def export_trajectory_comparison(true_states: List[Dict],
                                   estimated_states: List[Dict],
                                   format: str = 'csv') -> str | bytes:
    """
    Export trajectory comparison data.

    Args:
        true_states: True trajectory states
        estimated_states: Estimated trajectory states
        format: Export format ('csv', 'json', 'mat')

    Returns:
        Exported data in requested format
    """
    data = {
        'type': 'trajectory_comparison',
        'true_trajectory': true_states,
        'estimated_trajectory': estimated_states,
    }

    # Compute errors
    errors = []
    for true, est in zip(true_states, estimated_states):
        true_pos = np.array(true['position'])
        est_pos = np.array(est['position'])
        error = est_pos - true_pos
        errors.append({
            'time': true['time'],
            'position_error': error.tolist(),
            'horizontal_error': np.linalg.norm(error[:2]),
        })

    data['errors'] = errors

    if format == 'csv':
        return export_to_csv(data)
    elif format == 'json':
        return export_to_json(data)
    elif format == 'mat':
        return export_to_matlab(data)
    else:
        raise ValueError(f"Unknown format: {format}")


def create_mission_data_package(mission_data: Dict[str, Any],
                                  results: Dict[str, Any]) -> Dict[str, bytes]:
    """
    Create complete mission data package with multiple formats.

    Args:
        mission_data: Mission configuration and metadata
        results: Simulation results

    Returns:
        Dictionary mapping filenames to file contents
    """
    package = {}

    # Combine mission and results
    full_data = {
        'mission': mission_data,
        'results': results,
    }

    # Export in multiple formats
    package['results.json'] = export_to_json(full_data).encode('utf-8')
    package['results.csv'] = export_to_csv(results).encode('utf-8')

    try:
        package['results.mat'] = export_to_matlab(results)
    except ImportError:
        pass  # Skip MATLAB if scipy not available

    # Create README
    readme = f"""AURORA-NAV Simulation Results
================================

Mission: {mission_data.get('name', 'Unnamed')}
Date: {mission_data.get('date', 'N/A')}
Simulation Type: {results.get('type', 'unknown')}

Files:
- results.json: Complete results in JSON format
- results.csv: Trajectory data in CSV format
- results.mat: MATLAB-compatible data (if available)

For more information, visit: https://aurora-nav.example.com
"""

    package['README.txt'] = readme.encode('utf-8')

    return package
