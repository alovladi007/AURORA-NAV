"""One-way travel through a WOA23 climate column, positive depth down from 0 m."""

from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from .api import Data, Latitude, Longitude, Month, Period
from .atlas import NoCoverage
from .dataset import DEFAULT_PERIOD

router = APIRouter(prefix="/hydrography", tags=["Ocean climatology"])

# Deliberately wide sensitivity assumptions for unknown intervals. These are
# neither measured speeds nor statistical confidence limits. See acoustic-travel.md.
GAP_MIN_M_S = 1300.0
GAP_MAX_M_S = 1800.0

Reference = Annotated[
    float,
    Query(
        ge=GAP_MIN_M_S,
        le=GAP_MAX_M_S,
        allow_inf_nan=False,
        description="Uniform comparison speed, in m/s",
    ),
]
Endpoint = Annotated[
    int | None,
    Query(gt=0, le=5500, description="Stop at this WOA23 standard level, in m"),
]
Interval = Literal["surface", "resolved", "missing_pair", "outside_model"]


class TravelLevel(BaseModel):
    depth_m: int
    paired: bool
    sound_speed_m_s: float | None
    interval: Interval
    interval_ms: float | None
    unresolved_m: int
    one_way_ms: float | None
    min_time_ms: float
    max_time_ms: float
    uniform_time_ms: float
    effective_speed_m_s: float | None
    inferred_depth_m: float | None
    bias_m: float | None
    min_bias_m: float
    max_bias_m: float


class TravelProfile(BaseModel):
    period: str
    month: int
    requested_lat: float
    requested_lon: float
    lat: float
    lon: float
    distance_km: float
    source_url: str
    sha256: str
    method: str
    reference_m_s: float
    gap_min_speed_m_s: float
    gap_max_speed_m_s: float
    levels: list[TravelLevel]
    warnings: list[str]


def integrate(
    depths_m: Sequence[int],
    speeds_m_s: Mapping[int, float | None],
    reference_m_s: float,
) -> list[TravelLevel]:
    """Integrate slowness on the complete standard axis, including unpaired levels.

    The mapping holds one key per paired temperature/salinity level. A null
    value means the pair exists but cannot yield a valid Mackenzie estimate.
    A missing key means the pair itself is absent.
    """
    if len(depths_m) < 2 or depths_m[0] != 0 or 0 not in speeds_m_s:
        raise ValueError("A paired surface and at least one deeper standard level are required.")
    if not isfinite(reference_m_s) or reference_m_s <= 0:
        raise ValueError("The reference speed must be finite and positive.")

    resolved_s = 0.0
    unresolved_m = 0
    results: list[TravelLevel] = []
    for i, depth in enumerate(depths_m):
        speed = speeds_m_s.get(depth)
        if speed is not None and (not isfinite(speed) or speed <= 0):
            raise ValueError("A supplied sound speed must be finite and positive.")
        interval: Interval = "surface"
        duration: float | None = 0.0
        if i:
            top = depths_m[i - 1]
            thickness = depth - top
            if thickness <= 0:
                raise ValueError("Standard depths must increase strictly.")
            prior = speeds_m_s.get(top)
            if prior is None or speed is None:
                interval = (
                    "missing_pair"
                    if top not in speeds_m_s or depth not in speeds_m_s
                    else "outside_model"
                )
                unresolved_m += thickness
                duration = None
            else:
                # Exact integral when reciprocal speed varies linearly with depth.
                duration = thickness * (1.0 / prior + 1.0 / speed) / 2
                resolved_s += duration
                interval = "resolved"

        # Never bridge a gap. Deeper complete intervals contribute to both
        # bounds, but cannot restore a point estimate for the whole path.
        earliest = resolved_s + unresolved_m / GAP_MAX_M_S
        latest = resolved_s + unresolved_m / GAP_MIN_M_S
        elapsed = None if unresolved_m else resolved_s
        inferred = None if elapsed is None else reference_m_s * elapsed
        results.append(
            TravelLevel(
                depth_m=depth,
                paired=depth in speeds_m_s,
                sound_speed_m_s=speed,
                interval=interval,
                interval_ms=None if duration is None else 1000 * duration,
                unresolved_m=unresolved_m,
                one_way_ms=None if elapsed is None else 1000 * elapsed,
                min_time_ms=1000 * earliest,
                max_time_ms=1000 * latest,
                uniform_time_ms=1000 * depth / reference_m_s,
                effective_speed_m_s=depth / elapsed if elapsed else None,
                inferred_depth_m=inferred,
                bias_m=None if inferred is None else inferred - depth,
                min_bias_m=reference_m_s * earliest - depth,
                max_bias_m=reference_m_s * latest - depth,
            )
        )
    return results


@router.get("/travel", response_model=TravelProfile)
def travel(
    release: Data,
    lat: Latitude,
    lon: Longitude,
    month: Month = 0,
    period: Period = DEFAULT_PERIOD,
    reference_m_s: Reference = 1500.0,
    depth_m: Endpoint = None,
) -> TravelProfile:
    """Compare vertical one-way travel time with a uniform-speed interpretation.

    The last row describes the requested depth or the deepest paired level.
    Positive bias means the uniform-speed interpretation places it deeper.
    Missing intervals yield conditional bounds only.
    """
    field = release.load(period, month)
    column = field.profile(lat, lon)
    speeds = {level["depth_m"]: level["sound_speed_m_s"] for level in column["levels"]}
    if 0 not in speeds or len(speeds) < 2:
        raise NoCoverage("Travel time requires paired values at the surface and a deeper level.")
    deepest = max(speeds)
    if depth_m is not None and depth_m > deepest:
        raise NoCoverage(f"The deepest paired level is {deepest} m. No extrapolation is available.")
    end = field.column(depth_m if depth_m is not None else deepest)
    levels = integrate(field.depth[: end + 1].tolist(), speeds, reference_m_s)
    warnings = [
        *column["warnings"],
        "One-way model through a climate-normal column. Standard levels do not locate the seabed.",
    ]
    if levels[-1].unresolved_m:
        warnings.append(
            f"Unresolved intervals have no point estimate. Bounds assume speeds of "
            f"{GAP_MIN_M_S:g}–{GAP_MAX_M_S:g} m/s throughout those intervals."
        )
    return TravelProfile(
        period=period,
        month=month,
        requested_lat=lat,
        requested_lon=lon,
        lat=column["lat"],
        lon=column["lon"],
        distance_km=column["distance_km"],
        source_url=column["source_url"],
        sha256=column["sha256"],
        method="Mackenzie (1981) speeds, piecewise linear slowness, one way from 0 m",
        reference_m_s=reference_m_s,
        gap_min_speed_m_s=GAP_MIN_M_S,
        gap_max_speed_m_s=GAP_MAX_M_S,
        levels=levels,
        warnings=warnings,
    )
