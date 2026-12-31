"""In-memory simulation exports shared by API and Celery workers."""

import csv
import json
import math
import re
from io import BytesIO, StringIO
from typing import Any, Dict, List

import numpy as np

# Extensions and response types are server-controlled, never client filenames.
EXPORT_FORMATS = {
    "json": ("json", "application/json"),
    "csv": ("csv", "text/csv"),
    "matlab": ("mat", "application/x-matlab-data"),
    "hdf5": ("h5", "application/x-hdf5"),
}


def json_values(value: Any) -> Any:
    """Preserve NumPy scalars and arrays as numbers, mapping undefined values to null."""
    if isinstance(value, (np.ndarray, np.generic)):
        return json_values(value.tolist())
    if isinstance(value, dict):
        return {k: json_values(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_values(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def export_to_json(data: Dict[str, Any], pretty: bool = True) -> str:
    """Serialize all results, including metadata, as standards-compliant JSON."""
    # Already-decoded worker data can be very large. Avoid a second copy unless
    # there are non-finite floats or NumPy objects that need conversion.
    indent = 2 if pretty else None
    try:
        return json.dumps(data, indent=indent, allow_nan=False)
    except (TypeError, ValueError):
        return json.dumps(json_values(data), indent=indent, allow_nan=False)


def _series(data: dict) -> dict[str, np.ndarray]:
    """Named numerical time series in their original order and sampling intervals."""
    series = {}
    for source in ("true", "ins", "aided", "ekf", "estimated"):
        states = data.get(f"{source}_trajectory")
        if not states:
            continue
        prefix = "" if source == "true" else source + "_"
        for field in ("time", "position", "velocity", "attitude"):
            if field in states[0]:
                series[prefix + field] = np.asarray([s[field] for s in states], dtype=float)
    if data.get("lbl_positions"):
        series["lbl_position"] = np.asarray(
            [pos if pos is not None else [np.nan] * 3 for pos in data["lbl_positions"]],
            dtype=float,
        )
    for field in ("gdops", "valid_flags"):
        if field in data:
            series[field] = np.asarray(data[field], dtype=float)
    errors = data.get("errors", {})
    if isinstance(errors, list) and errors:
        # export_trajectory_comparison emits records instead of arrays.
        errors = {k: [s[k] for s in errors] for k in ("position_error", "horizontal_error")}
    if isinstance(errors, dict):
        for key, values in errors.items():
            if isinstance(values, (list, np.ndarray)) and re.fullmatch(r"\w+", key):
                series["error_" + key] = np.asarray(values, dtype=float)
    return series


def _csv_column_names(name: str, width: int) -> list[str]:
    for field, components in {
        "position": ("north", "east", "down"),
        "velocity": ("vn", "ve", "vd"),
        "attitude": ("roll", "pitch", "yaw"),
    }.items():
        if name.endswith(field) and width == 3:
            return [name.removesuffix(field) + c for c in components]
    return [f"{name}_{i}" for i in range(width)]


def _metrics(data: Any, path: str = ""):
    """Flatten summary-only runs (including nested Monte Carlo statistics)."""
    if isinstance(data, dict):
        for key, value in data.items():
            yield from _metrics(value, f"{path}.{key}" if path else key)
    elif isinstance(data, list):
        for index, value in enumerate(data):
            yield from _metrics(value, f"{path}[{index}]")
    else:
        yield path, data


def _csv_safe(value: Any):
    # Spreadsheet programs can interpret strings in summary metadata as formulas.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_to_csv(data: Dict[str, Any]) -> str:
    """One rectangular table of samples, or key/value rows for summary-only runs."""
    output = StringIO()
    writer = csv.writer(output)
    series = _series(data)
    if not series:
        writer.writerow(["metric", "value"])
        for key, value in _metrics(json_values(data)):
            writer.writerow([_csv_safe(key), _csv_safe(value)])
        return output.getvalue()

    columns = {}
    for key, values in series.items():
        if values.ndim == 1:
            columns[key] = values
        elif values.ndim == 2:
            columns.update(zip(_csv_column_names(key, values.shape[1]), values.T))
    writer.writerow(columns)
    for i in range(max(map(len, columns.values()))):
        writer.writerow(
            col[i] if i < len(col) and np.isfinite(col[i]) else "" for col in columns.values()
        )
    return output.getvalue()


def _numeric_export(data: dict) -> dict:
    """Expose native arrays and preserve the full document for lossless recovery."""
    payload = _series(data)
    payload["simulation_type"] = data.get("type", "monte_carlo" if "n_runs" in data else "unknown")
    payload["results_json"] = export_to_json(data, pretty=False)
    for section, prefix in (
        (data, ""),
        (data.get("errors"), "error_"),
        (data.get("summary_statistics"), "summary_"),
    ):
        if isinstance(section, dict):
            for key, value in section.items():
                if isinstance(value, (int, float)) and re.fullmatch(r"[A-Za-z]\w*", key):
                    payload.setdefault(prefix + key, value)
    return payload


def export_to_matlab(data: Dict[str, Any]) -> bytes:
    """MAT file with native numeric arrays, scalar metrics and results_json."""
    from scipy.io import savemat

    output = BytesIO()
    savemat(output, _numeric_export(data))
    return output.getvalue()


def export_to_hdf5(data: Dict[str, Any]) -> bytes:
    """HDF5 equivalent of the MATLAB payload, using the optional h5py package."""
    import h5py

    output = BytesIO()
    with h5py.File(output, "w") as file:
        for name, value in _numeric_export(data).items():
            file.create_dataset(name, data=value)
    return output.getvalue()


def render_export(data: dict, export_format: str) -> bytes:
    """Render an artifact without assuming a local filesystem."""
    if export_format == "json":
        return export_to_json(data).encode("utf-8")
    if export_format == "csv":
        return export_to_csv(data).encode("utf-8")
    if export_format == "matlab":
        return export_to_matlab(data)
    if export_format == "hdf5":
        return export_to_hdf5(data)
    raise ValueError("Unsupported export format")


def export_trajectory_comparison(
    true_states: List[Dict], estimated_states: List[Dict], format: str = "csv"
) -> str | bytes:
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
        "type": "trajectory_comparison",
        "true_trajectory": true_states,
        "estimated_trajectory": estimated_states,
    }

    # Compute errors
    errors = []
    for true, est in zip(true_states, estimated_states):
        true_pos = np.array(true["position"])
        est_pos = np.array(est["position"])
        error = est_pos - true_pos
        errors.append(
            {
                "time": true["time"],
                "position_error": error.tolist(),
                "horizontal_error": np.linalg.norm(error[:2]),
            }
        )

    data["errors"] = errors

    if format == "csv":
        return export_to_csv(data)
    elif format == "json":
        return export_to_json(data)
    elif format == "mat":
        return export_to_matlab(data)
    else:
        raise ValueError(f"Unknown format: {format}")


def create_mission_data_package(
    mission_data: Dict[str, Any], results: Dict[str, Any]
) -> Dict[str, bytes]:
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
        "mission": mission_data,
        "results": results,
    }

    # Export in multiple formats
    package["results.json"] = export_to_json(full_data).encode("utf-8")
    package["results.csv"] = export_to_csv(results).encode("utf-8")

    try:
        package["results.mat"] = export_to_matlab(results)
    except ImportError:
        pass  # Skip MATLAB if scipy not available

    # Create README
    readme = f"""AURORA-NAV Simulation Results
================================

Mission: {mission_data.get("name", "Unnamed")}
Date: {mission_data.get("date", "N/A")}
Simulation Type: {results.get("type", "unknown")}

Files:
- results.json: Complete results in JSON format
- results.csv: Trajectory data in CSV format
- results.mat: MATLAB-compatible data (if available)

For more information, visit: https://aurora-nav.example.com
"""

    package["README.txt"] = readme.encode("utf-8")

    return package
