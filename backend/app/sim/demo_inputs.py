"""Shared controls for the INS and DVL simulation demos."""

from math import dist, isclose, isfinite
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Point = Annotated[list[float], Field(min_length=2, max_length=2)]
Bias = Annotated[list[float], Field(min_length=3, max_length=3)]
MAX_INTERVALS = 100_000


class _Inputs(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class _Trajectory(_Inputs):
    start: Point = Field(default_factory=lambda: [0.0, 0.0])
    end: Point | None = None
    speed: float = Field(default=2.0, gt=0)


class _IMUOverrides(_Inputs):
    accel_bias_init: Bias | None = None
    gyro_bias_init: Bias | None = None
    noise_factor: float = Field(default=1.0, ge=0)


class DemoInputs(_Inputs):
    """Flat UI controls and the legacy nested trajectory and IMU parameters."""

    dt: float = Field(default=0.1, gt=0)
    duration_s: float | None = Field(default=None, gt=0)
    gyro_noise_rad_s: float | None = Field(default=None, ge=0)
    accel_noise_m_s2: float | None = Field(default=None, ge=0)
    dvl_noise_ms: float | None = Field(default=None, ge=0)
    altitude_m: float = Field(default=50.0, ge=0)
    imu_grade: Literal["consumer", "tactical", "navigation"] = "tactical"
    seed: int | None = Field(default=None, ge=0)
    trajectory: _Trajectory = Field(default_factory=_Trajectory)
    imu_config: _IMUOverrides = Field(default_factory=_IMUOverrides)

    @classmethod
    def parse(cls, config: dict[str, Any], *, dvl: bool) -> "DemoInputs":
        data = dict(config)
        trajectory = data.get("trajectory", {})
        if isinstance(trajectory, dict):
            for field in ("dt", "duration_s"):
                if field in trajectory:
                    if field in data and data[field] != trajectory[field]:
                        raise ValueError(f"Conflicting {field} and trajectory.{field}")
                    data[field] = trajectory[field]
        for field in ("duration_s", "gyro_noise_rad_s", "accel_noise_m_s2", "dvl_noise_ms"):
            if field in data and data[field] is None:
                raise ValueError(f"{field} must be numeric")
        try:
            controls = cls.model_validate(data)
        except ValidationError as exc:
            error = exc.errors()[0]
            field = ".".join(map(str, error["loc"]))
            raise ValueError(f"{field} {error['msg']}") from exc

        if controls.duration_s is not None:
            if controls.trajectory.end is not None:
                raise ValueError("Specify either duration_s or trajectory.end")
            intervals = controls.duration_s / controls.dt
            if not isfinite(intervals) or not isclose(intervals, round(intervals), abs_tol=1e-9):
                raise ValueError("duration_s must be a whole number of dt intervals")
            intervals = round(intervals)
        elif dvl and controls.trajectory.end is None:
            # The original DVL scenario has seven 500 m tracks.
            per_track = 500.0 / controls.trajectory.speed / controls.dt
            if per_track < 1:
                raise ValueError("dt exceeds a DVL track duration")
            intervals = 7 * (int(per_track) + 1) - 1 if isfinite(per_track) else per_track
        else:
            path = controls.trajectory
            distance = dist(path.start, path.end or [1000.0, 0.0])
            intervals = distance / path.speed / controls.dt
        if not 1 <= intervals <= MAX_INTERVALS:
            raise ValueError(f"Choose a trajectory with 1 to {MAX_INTERVALS} time intervals")
        return controls
