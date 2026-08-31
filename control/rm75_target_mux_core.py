"""Single-writer merge core for RM75 arm and gripper targets.

Mink publishes the seven arm joints while VR publishes a gripper-only target.
This core emits a gripper-only target immediately and merges the latest
gripper value into subsequent arm targets.  The downstream shaper tracks
freshness per joint, so a gripper update cannot refresh stale arm joints.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Sequence

from .rm75_control_defaults import JOINT_NAMES


ARM_JOINT_NAMES = JOINT_NAMES[:7]
GRIPPER_JOINT_NAME = JOINT_NAMES[7]


def _finite(value: float, field: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite")
    return value


@dataclass(frozen=True)
class Rm75MergedTarget:
    """合并后的具名关节目标及最小执行时长。"""

    joint_names: tuple[str, ...]
    positions: tuple[float, ...]
    velocity: tuple[float, ...]
    acceleration: tuple[float, ...]
    minimum_duration_s: float


class Rm75TargetMuxCore:
    """Cache a gripper target without allowing it to heartbeat the arm."""

    def __init__(self, *, arm_timeout_s: float = 0.25) -> None:
        if not math.isfinite(float(arm_timeout_s)) or float(arm_timeout_s) <= 0.0:
            raise ValueError("arm_timeout_s must be finite and positive")
        self.arm_timeout_s = float(arm_timeout_s)
        self._arm_positions: dict[str, float] = {}
        self._arm_velocity: dict[str, float] = {}
        self._arm_acceleration: dict[str, float] = {}
        self._arm_time: float | None = None
        self._arm_duration_s = 0.0
        self._gripper_position: float | None = None
        self._gripper_velocity: float | None = None
        self._gripper_acceleration: float | None = None
        self._gripper_duration_s = 0.0

    @property
    def arm_received(self) -> bool:
        return self._arm_time is not None

    def reset(self) -> None:
        self._arm_positions.clear()
        self._arm_velocity.clear()
        self._arm_acceleration.clear()
        self._arm_time = None
        self._gripper_position = None
        self._gripper_velocity = None
        self._gripper_acceleration = None
        self._arm_duration_s = 0.0
        self._gripper_duration_s = 0.0

    def update(
        self,
        joint_names: Iterable[str],
        positions: Sequence[float],
        *,
        velocity: Sequence[float] = (),
        acceleration: Sequence[float] = (),
        minimum_duration_s: float = 0.0,
        now: float,
    ) -> Rm75MergedTarget | None:
        """Cache one named target and return a merged output when appropriate.

        A message containing any arm joint is treated as the arm heartbeat.
        A gripper-only message is returned immediately so Trigger works even
        while Cartesian tracking is disengaged.
        """

        names = tuple(str(name) for name in joint_names)
        values = tuple(_finite(value, "position") for value in positions)
        if len(names) != len(values) or not names:
            raise ValueError("joint_names and positions must be non-empty and equal length")
        if len(set(names)) != len(names):
            raise ValueError("joint_names must be unique")
        unknown = sorted(set(names) - set(JOINT_NAMES))
        if unknown:
            raise ValueError(f"unknown RM75 joints: {unknown}")
        if velocity and len(velocity) != len(names):
            raise ValueError("velocity must be empty or match joint_names")
        if acceleration and len(acceleration) != len(names):
            raise ValueError("acceleration must be empty or match joint_names")
        duration = _finite(minimum_duration_s, "minimum_duration_s")
        if duration < 0.0:
            raise ValueError("minimum_duration_s must be non-negative")
        now = _finite(now, "now")
        velocity_values = tuple(_finite(value, "velocity") for value in velocity) if velocity else ()
        acceleration_values = tuple(_finite(value, "acceleration") for value in acceleration) if acceleration else ()

        arm_names = [name for name in names if name in ARM_JOINT_NAMES]
        if arm_names:
            for index, name in enumerate(names):
                if name not in ARM_JOINT_NAMES:
                    continue
                self._arm_positions[name] = values[index]
                if velocity_values:
                    self._arm_velocity[name] = velocity_values[index]
                if acceleration_values:
                    self._arm_acceleration[name] = acceleration_values[index]
            self._arm_time = now
            self._arm_duration_s = duration

        if GRIPPER_JOINT_NAME in names:
            index = names.index(GRIPPER_JOINT_NAME)
            self._gripper_position = values[index]
            self._gripper_velocity = velocity_values[index] if velocity_values else None
            self._gripper_acceleration = acceleration_values[index] if acceleration_values else None
            self._gripper_duration_s = duration

        if not arm_names:
            if GRIPPER_JOINT_NAME not in names:
                return None
            return Rm75MergedTarget(
                joint_names=(GRIPPER_JOINT_NAME,),
                positions=(self._gripper_position,),  # type: ignore[arg-type]
                velocity=(self._gripper_velocity or 0.0,),
                acceleration=(self._gripper_acceleration or 0.0,),
                minimum_duration_s=self._gripper_duration_s,
            )
        return self.merge(now=now)

    def merge(self, *, now: float) -> Rm75MergedTarget | None:
        """Return the cached target only while the arm heartbeat is fresh."""

        now = _finite(now, "now")
        if self._arm_time is None or now - self._arm_time > self.arm_timeout_s:
            return None
        names = tuple(name for name in ARM_JOINT_NAMES if name in self._arm_positions)
        if self._gripper_position is not None:
            names += (GRIPPER_JOINT_NAME,)
        if not names:
            return None
        velocity = tuple(
            self._arm_velocity.get(name, 0.0) if name in ARM_JOINT_NAMES else self._gripper_velocity or 0.0
            for name in names
        )
        acceleration = tuple(
            self._arm_acceleration.get(name, 0.0) if name in ARM_JOINT_NAMES else self._gripper_acceleration or 0.0
            for name in names
        )
        positions = tuple(
            self._arm_positions[name] if name in ARM_JOINT_NAMES else self._gripper_position
            for name in names
        )
        return Rm75MergedTarget(
            joint_names=names,
            positions=positions,  # type: ignore[arg-type]
            velocity=velocity,
            acceleration=acceleration,
            minimum_duration_s=max(self._arm_duration_s, self._gripper_duration_s),
        )
