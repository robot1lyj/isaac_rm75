"""Deterministic reset profiles shared by VR collection and Mimic runners.

Offsets are expressed relative to the curling stone's default root pose in the
world/env XY plane.  This module intentionally has no Isaac dependency so the
sampling contract can be tested on the host and reused by Isaac processes.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
import random
from typing import Iterable


class ResetMode(str, Enum):
    """Supported reset policies."""

    FIXED = "fixed"
    REACHABLE_XY = "reachable_xy"


D1_X_OFFSETS_M = (-0.010, -0.005, 0.0)
D1_Y_OFFSETS_M = (-0.008, -0.0015, 0.005)
DEFAULT_MAX_X_OFFSET_M = 0.030
DEFAULT_MAX_Y_OFFSET_M = 0.030
DEFAULT_MAX_YAW_RAD = 0.0


def _finite_float(value: object, *, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _offset_tuple(offset: Iterable[object], *, name: str) -> tuple[float, float, float]:
    values = tuple(offset)
    if len(values) != 3:
        raise ValueError(f"{name} must contain (x_m, y_m, yaw_rad)")
    return tuple(
        _finite_float(value, name=f"{name}[{index}]")
        for index, value in enumerate(values)
    )


def validate_reset_offset(
    offset: Iterable[object],
    *,
    max_x_offset_m: float = DEFAULT_MAX_X_OFFSET_M,
    max_y_offset_m: float = DEFAULT_MAX_Y_OFFSET_M,
    max_yaw_rad: float = DEFAULT_MAX_YAW_RAD,
    name: str = "reset offset",
) -> tuple[float, float, float]:
    """Normalize and bound one reset offset."""

    x_m, y_m, yaw_rad = _offset_tuple(offset, name=name)
    max_x = _finite_float(max_x_offset_m, name="max_x_offset_m")
    max_y = _finite_float(max_y_offset_m, name="max_y_offset_m")
    max_yaw = _finite_float(max_yaw_rad, name="max_yaw_rad")
    if min(max_x, max_y, max_yaw) < 0.0:
        raise ValueError("reset offset limits must be non-negative")
    if abs(x_m) > max_x or abs(y_m) > max_y or abs(yaw_rad) > max_yaw:
        raise ValueError(
            f"{name} is outside the reset profile bounds: "
            f"({x_m}, {y_m}, {yaw_rad})"
        )
    return x_m, y_m, yaw_rad


def quaternion_wxyz_from_yaw(yaw_rad: float) -> tuple[float, float, float, float]:
    """Return the wxyz quaternion used by the reset event for a yaw offset."""

    yaw = _finite_float(yaw_rad, name="yaw_rad")
    return (math.cos(yaw / 2.0), 0.0, 0.0, math.sin(yaw / 2.0))


@dataclass(frozen=True)
class ResetProfile:
    """A bounded, deterministic reset policy."""

    mode: ResetMode | str = ResetMode.FIXED
    x_offsets_m: tuple[float, ...] = D1_X_OFFSETS_M
    y_offsets_m: tuple[float, ...] = D1_Y_OFFSETS_M
    fixed_offset_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    max_x_offset_m: float = DEFAULT_MAX_X_OFFSET_M
    max_y_offset_m: float = DEFAULT_MAX_Y_OFFSET_M
    max_yaw_rad: float = DEFAULT_MAX_YAW_RAD

    def __post_init__(self) -> None:
        try:
            mode = ResetMode(self.mode)
        except ValueError as exc:
            raise ValueError(f"unsupported reset mode: {self.mode!r}") from exc
        object.__setattr__(self, "mode", mode)
        if not self.x_offsets_m or not self.y_offsets_m:
            raise ValueError("reachable_xy requires non-empty X and Y offsets")
        x_offsets = tuple(
            _finite_float(value, name=f"x_offsets_m[{index}]")
            for index, value in enumerate(self.x_offsets_m)
        )
        y_offsets = tuple(
            _finite_float(value, name=f"y_offsets_m[{index}]")
            for index, value in enumerate(self.y_offsets_m)
        )
        object.__setattr__(self, "x_offsets_m", x_offsets)
        object.__setattr__(self, "y_offsets_m", y_offsets)
        fixed_offset = validate_reset_offset(
            self.fixed_offset_m,
            max_x_offset_m=self.max_x_offset_m,
            max_y_offset_m=self.max_y_offset_m,
            max_yaw_rad=self.max_yaw_rad,
            name="fixed_offset_m",
        )
        object.__setattr__(self, "fixed_offset_m", fixed_offset)
        for index, x_m in enumerate(x_offsets):
            validate_reset_offset(
                (x_m, 0.0, 0.0),
                max_x_offset_m=self.max_x_offset_m,
                max_y_offset_m=self.max_y_offset_m,
                max_yaw_rad=self.max_yaw_rad,
                name=f"x_offsets_m[{index}]",
            )
        for index, y_m in enumerate(y_offsets):
            validate_reset_offset(
                (0.0, y_m, 0.0),
                max_x_offset_m=self.max_x_offset_m,
                max_y_offset_m=self.max_y_offset_m,
                max_yaw_rad=self.max_yaw_rad,
                name=f"y_offsets_m[{index}]",
            )
        for x_m in x_offsets:
            for y_m in y_offsets:
                validate_reset_offset(
                    (x_m, y_m, 0.0),
                    max_x_offset_m=self.max_x_offset_m,
                    max_y_offset_m=self.max_y_offset_m,
                    max_yaw_rad=self.max_yaw_rad,
                    name="reachable_xy candidate",
                )

    @classmethod
    def fixed(cls, *, offset_m: tuple[float, float, float] = (0.0, 0.0, 0.0)):
        """Return the fixed compatibility profile."""

        return cls(mode=ResetMode.FIXED, fixed_offset_m=offset_m)

    @classmethod
    def reachable_xy(
        cls,
        *,
        x_offsets_m: tuple[float, ...] = D1_X_OFFSETS_M,
        y_offsets_m: tuple[float, ...] = D1_Y_OFFSETS_M,
    ):
        """Return the D1 XY profile or a caller-declared bounded grid."""

        return cls(
            mode=ResetMode.REACHABLE_XY,
            x_offsets_m=x_offsets_m,
            y_offsets_m=y_offsets_m,
        )

    @property
    def candidates(self) -> tuple[tuple[float, float, float], ...]:
        if self.mode is ResetMode.FIXED:
            return (self.fixed_offset_m,)
        return tuple(
            (x_m, y_m, 0.0)
            for x_m in self.x_offsets_m
            for y_m in self.y_offsets_m
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode.value,
            "x_offsets_m": list(self.x_offsets_m),
            "y_offsets_m": list(self.y_offsets_m),
            "fixed_offset_m": list(self.fixed_offset_m),
            "bounds": {
                "max_x_offset_m": self.max_x_offset_m,
                "max_y_offset_m": self.max_y_offset_m,
                "max_yaw_rad": self.max_yaw_rad,
            },
        }


@dataclass(frozen=True)
class ResetSample:
    """One reset selected by a sampler."""

    index: int
    seed: int
    mode: ResetMode
    x_offset_m: float
    y_offset_m: float
    yaw_rad: float

    @property
    def offset(self) -> tuple[float, float, float]:
        return self.x_offset_m, self.y_offset_m, self.yaw_rad

    def to_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "seed": self.seed,
            "mode": self.mode.value,
            "offset": {
                "x_m": self.x_offset_m,
                "y_m": self.y_offset_m,
                "yaw_rad": self.yaw_rad,
            },
        }


class ResetSampler:
    """Select reset samples reproducibly without mutating scene state."""

    def __init__(
        self,
        profile: ResetProfile | None = None,
        *,
        mode: ResetMode | str = ResetMode.FIXED,
        seed: int = 20260826,
    ) -> None:
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("seed must be a non-negative integer")
        if profile is not None and ResetMode(mode) is not ResetMode.FIXED:
            raise ValueError("pass either profile or mode, not both")
        self.profile = profile or ResetProfile(mode=mode)
        self.seed = seed
        self._next_index = 0
        order = list(range(len(self.profile.candidates)))
        if self.profile.mode is ResetMode.REACHABLE_XY:
            random.Random(seed).shuffle(order)
        self._order = tuple(order)

    @property
    def next_index(self) -> int:
        return self._next_index

    def sample(self, index: int) -> ResetSample:
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError("reset index must be a non-negative integer")
        candidate_index = self._order[index % len(self._order)]
        x_m, y_m, yaw_rad = self.profile.candidates[candidate_index]
        return ResetSample(
            index=index,
            seed=self.seed if self.profile.mode is ResetMode.FIXED else self.seed + index,
            mode=self.profile.mode,
            x_offset_m=x_m,
            y_offset_m=y_m,
            yaw_rad=yaw_rad,
        )

    def next(self) -> ResetSample:
        sample = self.sample(self._next_index)
        self._next_index += 1
        return sample


def make_reset_profile(mode: ResetMode | str) -> ResetProfile:
    """Build the canonical profile for a runtime mode."""

    return ResetProfile(mode=mode)


__all__ = [
    "D1_X_OFFSETS_M",
    "D1_Y_OFFSETS_M",
    "DEFAULT_MAX_X_OFFSET_M",
    "DEFAULT_MAX_Y_OFFSET_M",
    "DEFAULT_MAX_YAW_RAD",
    "ResetMode",
    "ResetProfile",
    "ResetSample",
    "ResetSampler",
    "make_reset_profile",
    "quaternion_wxyz_from_yaw",
    "validate_reset_offset",
]
