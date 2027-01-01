"""Seawater acoustics shared by the climatology and simulation modules."""

from typing import TypeVar

import numpy as np

ScalarOrArray = TypeVar("ScalarOrArray", float, np.ndarray)


def mackenzie(
    temperature: ScalarOrArray, salinity: ScalarOrArray, depth: ScalarOrArray
) -> ScalarOrArray:
    """Mackenzie (1981), 9 terms, °C, practical salinity, positive depth (m) -> m/s.

    Use within 2–30 °C, salinity 25–40, and 0–8000 m. The data API masks
    out-of-domain estimates. Deliberately no clamping for legacy simulations.

    https://resource.npl.co.uk/acoustics/techguides/soundseawater/underlying-phys.html
    """
    # Cubing an integer depth vector (especially int16 standard levels) can overflow.
    t, s, z = (
        value.astype(float, copy=False) if isinstance(value, np.ndarray) else float(value)
        for value in (temperature, salinity, depth)
    )
    return (
        1448.96
        + 4.591 * t
        - 0.05304 * t**2
        + 0.0002374 * t**3
        + 1.340 * (s - 35.0)
        + 0.01630 * z
        + 1.675e-7 * z**2
        - 0.01025 * t * (s - 35.0)
        - 7.139e-13 * t * z**3
    )


def estimated_speed(temperature: float, salinity: float, depth: float) -> float | None:
    """Return a rounded model estimate only inside its published domain."""
    if 2 <= temperature <= 30 and 25 <= salinity <= 40 and 0 <= depth <= 8000:
        return round(mackenzie(temperature, salinity, depth), 3)
    return None
