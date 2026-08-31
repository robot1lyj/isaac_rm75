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
from collections.abc import Mapping
from itertools import combinations
from typing import Iterable


class ResetMode(str, Enum):
    """Supported reset policies."""

    FIXED = "fixed"
    REACHABLE_XY = "reachable_xy"


D1_X_OFFSETS_M = (-0.010, -0.005, 0.0)
D1_Y_OFFSETS_M = (-0.008, -0.0015, 0.005)
D2_X_OFFSETS_M = (-0.030, -0.015, 0.0, 0.015, 0.030)
D2_Y_OFFSETS_M = (-0.030, -0.015, 0.0, 0.015, 0.030)
D2_SHRUNK_X_OFFSETS_M = (-0.015, -0.0075, 0.0, 0.0075, 0.015)
D2_SHRUNK_Y_OFFSETS_M = (-0.015, -0.0075, 0.0, 0.0075, 0.015)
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

    @classmethod
    def d2_candidate_xy(cls):
        """Return the predeclared D2 5x5 scan profile."""

        return cls.reachable_xy(
            x_offsets_m=D2_X_OFFSETS_M,
            y_offsets_m=D2_Y_OFFSETS_M,
        )

    @classmethod
    def d2_shrunk_xy(cls):
        """Return the one allowed half-envelope D2 retry profile."""

        return cls.reachable_xy(
            x_offsets_m=D2_SHRUNK_X_OFFSETS_M,
            y_offsets_m=D2_SHRUNK_Y_OFFSETS_M,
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
    """Select reset samples reproducibly without mutating scene state.

    Reachable-XY candidates use one seeded permutation; ``sample(index)`` is
    therefore stable for resume/replay, while ``next()`` only advances this
    sampler's local cursor.  Returned offsets remain world/env XY deltas from
    the stone default pose, with yaw kept explicit even when frozen at zero.
    """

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


def central_anchor_offsets(
    profile: ResetProfile, *, count_per_axis: int = 3
) -> tuple[tuple[float, float, float], ...]:
    """Return the centered square anchor set for legacy diagnostics.

    This helper intentionally remains available so audits can demonstrate the
    old fixed-center behavior.  It is not a gate in
    :func:`freeze_production_region`.
    """

    if count_per_axis < 1 or count_per_axis % 2 == 0:
        raise ValueError("count_per_axis must be a positive odd integer")
    x_values = tuple(sorted(profile.x_offsets_m))
    y_values = tuple(sorted(profile.y_offsets_m))
    if len(x_values) < count_per_axis or len(y_values) < count_per_axis:
        raise ValueError("profile is too small for the requested anchor set")
    x_center = len(x_values) // 2
    y_center = len(y_values) // 2
    half = count_per_axis // 2
    x_anchor = x_values[x_center - half : x_center + half + 1]
    y_anchor = y_values[y_center - half : y_center + half + 1]
    return tuple(
        (x_m, y_m, 0.0) for x_m in x_anchor for y_m in y_anchor
    )


def select_source_anchors(
    x_offsets_m: Iterable[float],
    y_offsets_m: Iterable[float],
    success_by_offset: Mapping[tuple[float, float, float], bool],
    *,
    minimum_successes: int = 8,
    count_per_axis: int = 3,
) -> dict[str, object]:
    """Select deterministic boundary-covering source anchors.

    The returned 3x3 grid spans the selected rectangle bounds on both axes.
    Candidates are ranked by covered area, successful anchor count, and then
    lexicographic axis values.  The result is independent of mapping order.
    """

    x_values = tuple(sorted(float(value) for value in x_offsets_m))
    y_values = tuple(sorted(float(value) for value in y_offsets_m))
    if len(x_values) != len(set(x_values)) or len(y_values) != len(set(y_values)):
        raise ValueError("source anchor axes must contain unique measured values")
    if count_per_axis != 3:
        raise ValueError("source anchors must be a 3x3 grid")
    if len(x_values) < count_per_axis or len(y_values) < count_per_axis:
        raise ValueError("selected region is too small for a 3x3 source anchor grid")
    if not 0 <= minimum_successes <= count_per_axis * count_per_axis:
        raise ValueError("minimum_successes is outside the source anchor count")

    candidates: list[dict[str, object]] = []
    for x_anchor in combinations(x_values, count_per_axis):
        if x_anchor[0] != x_values[0] or x_anchor[-1] != x_values[-1]:
            continue
        for y_anchor in combinations(y_values, count_per_axis):
            if y_anchor[0] != y_values[0] or y_anchor[-1] != y_values[-1]:
                continue
            offsets = tuple(
                (x_m, y_m, 0.0) for x_m in x_anchor for y_m in y_anchor
            )
            successes = sum(bool(success_by_offset[offset]) for offset in offsets)
            candidates.append(
                {
                    "x_offsets_m": list(x_anchor),
                    "y_offsets_m": list(y_anchor),
                    "offsets": offsets,
                    "coverage_area_m2": (x_anchor[-1] - x_anchor[0])
                    * (y_anchor[-1] - y_anchor[0]),
                    "successes": successes,
                }
            )
    if not candidates:
        raise ValueError("selected region has no boundary-covering 3x3 source anchors")
    selected = sorted(
        candidates,
        key=lambda item: (
            -float(item["coverage_area_m2"]),
            -int(item["successes"]),
            tuple(float(value) for value in item["x_offsets_m"]),
            tuple(float(value) for value in item["y_offsets_m"]),
        ),
    )[0]
    if int(selected["successes"]) < minimum_successes:
        raise ValueError(
            "no boundary-covering 3x3 source anchors meet the success rule: "
            f"best has {selected['successes']}/{count_per_axis * count_per_axis}; "
            f"need {minimum_successes}"
        )
    offsets = selected["offsets"]
    assert isinstance(offsets, tuple)
    return {
        "source_anchor_offsets": [list(offset) for offset in offsets],
        "source_anchor_x_offsets_m": list(selected["x_offsets_m"]),
        "source_anchor_y_offsets_m": list(selected["y_offsets_m"]),
        "source_anchor_successes": int(selected["successes"]),
        "source_anchor_total": count_per_axis * count_per_axis,
        "source_anchor_coverage_area_m2": float(selected["coverage_area_m2"]),
        "source_anchor_selection_rule": (
            "maximum boundary coverage; then successes; then lexicographic axes"
        ),
    }


def validate_production_region(region: Mapping[str, object]) -> None:
    """Validate the frozen rectangle and its source-anchor contract."""

    if not isinstance(region, Mapping):
        raise ValueError("production region must be a mapping")
    try:
        bounds = tuple(
            _finite_float(value, name=f"bounds_m[{index}]")
            for index, value in enumerate(region["bounds_m"])  # type: ignore[index]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("production region bounds_m must contain four numbers") from exc
    if len(bounds) != 4:
        raise ValueError("production region bounds_m must contain four numbers")
    x_min, y_min, x_max, y_max = bounds
    if not x_min < x_max or not y_min < y_max:
        raise ValueError("production region bounds must have positive area")
    try:
        x_values = tuple(
            _finite_float(value, name=f"x_offsets_m[{index}]")
            for index, value in enumerate(region["x_offsets_m"])  # type: ignore[index]
        )
        y_values = tuple(
            _finite_float(value, name=f"y_offsets_m[{index}]")
            for index, value in enumerate(region["y_offsets_m"])  # type: ignore[index]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("production region must declare measured x/y offsets") from exc
    if (
        len(x_values) < 3
        or len(y_values) < 3
        or len(x_values) != len(set(x_values))
        or len(y_values) != len(set(y_values))
        or x_values != tuple(sorted(x_values))
        or y_values != tuple(sorted(y_values))
        or x_values[0] != x_min
        or x_values[-1] != x_max
        or y_values[0] != y_min
        or y_values[-1] != y_max
        or 0.0 not in x_values
        or 0.0 not in y_values
    ):
        raise ValueError("production region measured axes do not cover its bounds and default")
    try:
        tested_points = int(region["tested_points"])
        tested_successes = int(region["tested_successes"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("production region must declare tested point counts") from exc
    if tested_points < 1 or not 0 <= tested_successes <= tested_points:
        raise ValueError("production region tested point counts are invalid")
    if tested_successes * 9 < tested_points * 8:
        raise ValueError("production region success rate is below 8/9")

    try:
        anchors = tuple(
            _offset_tuple(offset, name=f"source_anchor_offsets[{index}]")
            for index, offset in enumerate(region["source_anchor_offsets"])  # type: ignore[index]
        )
        anchor_successes = int(region["source_anchor_successes"])
        anchor_total = int(region["source_anchor_total"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("production region must declare source anchors") from exc
    if (
        len(anchors) != 9
        or len(set(anchors)) != 9
        or anchor_total != 9
        or not 0 <= anchor_successes <= anchor_total
        or anchor_successes < 8
        or any(
            not x_min <= x_m <= x_max
            or not y_min <= y_m <= y_max
            or yaw_rad != 0.0
            for x_m, y_m, yaw_rad in anchors
        )
    ):
        raise ValueError("production region source anchors are invalid")


def production_region_bounds(
    region: Mapping[str, object],
) -> tuple[float, float, float, float]:
    """Return validated ``(x_min, y_min, x_max, y_max)`` bounds."""

    validate_production_region(region)
    values = tuple(
        _finite_float(value, name=f"bounds_m[{index}]")
        for index, value in enumerate(region["bounds_m"])  # type: ignore[index]
    )
    return values  # type: ignore[return-value]


def production_source_anchor_offsets(
    region: Mapping[str, object],
) -> tuple[tuple[float, float, float], ...]:
    """Return the validated 3x3 source anchors from a frozen region."""

    validate_production_region(region)
    return tuple(
        _offset_tuple(offset, name=f"source_anchor_offsets[{index}]")
        for index, offset in enumerate(region["source_anchor_offsets"])  # type: ignore[index]
    )


def make_production_reset_profile(
    region: Mapping[str, object],
) -> ResetProfile:
    """Build a reset profile from the frozen production source anchors.

    The measured production rectangle can contain more points than the
    boundary-covering source grid. VR source collection must use the same
    nine anchors as scripted source generation, so this helper derives the
    profile from ``source_anchor_offsets`` rather than the full measured axes.
    """

    anchors = production_source_anchor_offsets(region)
    x_offsets = tuple(sorted({offset[0] for offset in anchors}))
    y_offsets = tuple(sorted({offset[1] for offset in anchors}))
    expected = {
        (x_m, y_m, 0.0) for x_m in x_offsets for y_m in y_offsets
    }
    if len(x_offsets) != 3 or len(y_offsets) != 3 or set(anchors) != expected:
        raise ValueError("production source anchors must form a complete 3x3 grid")
    return ResetProfile.reachable_xy(
        x_offsets_m=x_offsets,
        y_offsets_m=y_offsets,
    )


def sample_production_offsets(
    region: Mapping[str, object], *, seed: int, count: int
) -> tuple[tuple[float, float, float], ...]:
    """Sample independent continuous XY targets inside the frozen region."""

    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("production target seed must be a non-negative integer")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("production target count must be positive")
    x_min, y_min, x_max, y_max = production_region_bounds(region)
    generator = random.Random(seed)
    return tuple(
        (generator.uniform(x_min, x_max), generator.uniform(y_min, y_max), 0.0)
        for _ in range(count)
    )


def freeze_production_region(
    profile: ResetProfile,
    success_by_offset: Mapping[tuple[float, float, float], bool],
    *,
    minimum_anchor_successes: int = 8,
    minimum_axis_points: int = 3,
) -> dict[str, object]:
    """Select the largest tested XY rectangle under the declared D2 rule.

    The rectangle must contain zero on both axes and at least three tested
    points per axis.  Every point inside the rectangle is counted and its
    success rate must be at least 8/9.  A boundary-covering 3x3 source anchor
    grid is selected after the rectangle, with at least eight successes.  Ties
    are resolved by area, success rate, successful point count, and then
    lexicographic bounds order.
    """

    if profile.mode is not ResetMode.REACHABLE_XY:
        raise ValueError("production region requires a reachable_xy profile")
    if minimum_axis_points < 3:
        raise ValueError("minimum_axis_points must be at least 3")
    if not 0 <= minimum_anchor_successes <= 9:
        raise ValueError("minimum_anchor_successes is outside the 3x3 anchor count")
    candidates = set(profile.candidates)
    normalized_results = {
        validate_reset_offset(offset, name="scan result offset"): bool(success)
        for offset, success in success_by_offset.items()
    }
    missing = candidates.difference(normalized_results)
    if missing:
        raise ValueError(f"scan results are missing offsets: {sorted(missing)}")

    x_values = tuple(sorted(profile.x_offsets_m))
    y_values = tuple(sorted(profile.y_offsets_m))
    if 0.0 not in x_values or 0.0 not in y_values:
        raise ValueError("scan profile must include the measured default (0, 0) grid line")
    rectangles: list[dict[str, object]] = []
    for x_start in range(len(x_values)):
        for x_end in range(x_start + minimum_axis_points - 1, len(x_values)):
            x_min, x_max = x_values[x_start], x_values[x_end]
            if not x_min <= 0.0 <= x_max:
                continue
            for y_start in range(len(y_values)):
                for y_end in range(y_start + minimum_axis_points - 1, len(y_values)):
                    y_min, y_max = y_values[y_start], y_values[y_end]
                    if not y_min <= 0.0 <= y_max:
                        continue
                    points = tuple(
                        (x_m, y_m, 0.0)
                        for x_m in x_values[x_start : x_end + 1]
                        for y_m in y_values[y_start : y_end + 1]
                    )
                    successes = sum(normalized_results[offset] for offset in points)
                    if successes * 9 < len(points) * 8:
                        continue
                    rectangles.append(
                        {
                            "x_offsets_m": list(x_values[x_start : x_end + 1]),
                            "y_offsets_m": list(y_values[y_start : y_end + 1]),
                            "bounds_m": [x_min, y_min, x_max, y_max],
                            "area_m2": (x_max - x_min) * (y_max - y_min),
                            "tested_points": len(points),
                            "tested_successes": successes,
                            "tested_failures": len(points) - successes,
                            "tested_success_rate": successes / len(points),
                        }
                    )
    if not rectangles:
        raise ValueError(
            "no zero-containing rectangle meets the contiguous-grid and 8/9 success rules"
        )
    selected = sorted(
        rectangles,
        key=lambda item: (
            -float(item["area_m2"]),
            -float(item["tested_success_rate"]),
            -int(item["tested_successes"]),
            tuple(float(value) for value in item["bounds_m"]),
        ),
    )[0]
    source_anchors = select_source_anchors(
        selected["x_offsets_m"],
        selected["y_offsets_m"],
        normalized_results,
        minimum_successes=minimum_anchor_successes,
    )
    return {
        **selected,
        **source_anchors,
        "minimum_anchor_successes": minimum_anchor_successes,
        "minimum_axis_points": minimum_axis_points,
        "minimum_success_rate": 8 / 9,
        "selection_rule": (
            "largest area; then success rate; then successes; then lexicographic bounds"
        ),
    }


def make_reset_profile(mode: ResetMode | str) -> ResetProfile:
    """Build the canonical profile for a runtime mode."""

    return ResetProfile(mode=mode)


__all__ = [
    "D1_X_OFFSETS_M",
    "D1_Y_OFFSETS_M",
    "D2_X_OFFSETS_M",
    "D2_Y_OFFSETS_M",
    "D2_SHRUNK_X_OFFSETS_M",
    "D2_SHRUNK_Y_OFFSETS_M",
    "DEFAULT_MAX_X_OFFSET_M",
    "DEFAULT_MAX_Y_OFFSET_M",
    "DEFAULT_MAX_YAW_RAD",
    "ResetMode",
    "ResetProfile",
    "ResetSample",
    "ResetSampler",
    "central_anchor_offsets",
    "freeze_production_region",
    "production_region_bounds",
    "production_source_anchor_offsets",
    "make_production_reset_profile",
    "sample_production_offsets",
    "select_source_anchors",
    "validate_production_region",
    "make_reset_profile",
    "quaternion_wxyz_from_yaw",
    "validate_reset_offset",
]
