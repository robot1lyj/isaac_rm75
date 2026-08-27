"""Bounded trajectory-to-command core for the current Isaac Sim backend.

The formal path will use ``joint_trajectory_controller`` and a
``JointStateTopicSystem``.  The FASIM image does not ship
``controller_manager`` yet, so this small, dependency-free core provides the
same boundary for a single-point trajectory emitted by the RM75 target
adapter.  It is deliberately a backend adapter, not the long-term ROS 2
control implementation.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence

from .rm75_control_defaults import JOINT_NAMES


def _finite(value: float, field: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite")
    return value


@dataclass(frozen=True)
class Rm75BackendTrajectoryPoint:
    """One complete trajectory point in the backend's canonical joint order."""

    positions: tuple[float, ...]
    velocities: tuple[float, ...]
    time_from_start_s: float

    def __post_init__(self) -> None:
        if len(self.positions) != len(self.velocities):
            raise ValueError("positions and velocities must have equal lengths")
        duration = _finite(self.time_from_start_s, "time_from_start_s")
        if duration <= 0.0:
            raise ValueError("time_from_start_s must be positive")
        for value in self.positions:
            _finite(value, "position")
        for value in self.velocities:
            _finite(value, "velocity")


@dataclass(frozen=True)
class Rm75BackendOutput:
    """One command produced for Isaac's ``/joint_command`` topic."""

    joint_names: tuple[str, ...]
    positions: tuple[float, ...]
    velocities: tuple[float, ...]
    initialized: bool
    active: bool
    holding: bool
    timed_out: bool


class Rm75TrajectoryBackendCore:
    """Interpolate adapter trajectories and hold safely on timeout.

    A new trajectory replaces the previous one.  The interpolation starts at
    the last command emitted by this core, which makes the replacement
    continuous when the target adapter refreshes its short horizon.  Once a
    trajectory expires, the last emitted position is held with zero velocity;
    a later trajectory must be accepted explicitly.  Following the measured
    state during timeout would move the PhysX drive target along with gravity
    deflection and create joint drift.
    """

    def __init__(
        self,
        *,
        joint_names: Sequence[str] = JOINT_NAMES,
        trajectory_timeout_s: float = 0.25,
    ) -> None:
        names = tuple(str(name) for name in joint_names)
        if not names or len(set(names)) != len(names):
            raise ValueError("joint_names must be non-empty and unique")
        timeout = _finite(trajectory_timeout_s, "trajectory_timeout_s")
        if timeout <= 0.0:
            raise ValueError("trajectory_timeout_s must be positive")
        self.joint_names = names
        self.trajectory_timeout_s = timeout
        self._index = {name: index for index, name in enumerate(names)}
        self._measured: tuple[float, ...] | None = None
        self._command: list[float] | None = None
        self._trajectory: tuple[Rm75BackendTrajectoryPoint, ...] = ()
        self._trajectory_start: tuple[float, ...] | None = None
        self._accepted_time: float | None = None
        self._last_trajectory_time: float | None = None

    @property
    def initialized(self) -> bool:
        return self._measured is not None and self._command is not None

    @property
    def trajectory_received(self) -> bool:
        return self._last_trajectory_time is not None

    def reset(self) -> None:
        self._measured = None
        self._command = None
        self._trajectory = ()
        self._trajectory_start = None
        self._accepted_time = None
        self._last_trajectory_time = None

    def update_state(
        self,
        joint_names: Iterable[str],
        positions: Sequence[float],
    ) -> None:
        """Update the measured state, accepting extra state joints safely."""

        names = tuple(str(name) for name in joint_names)
        values = tuple(_finite(value, "position") for value in positions)
        if len(names) != len(values) or not names:
            raise ValueError("joint state names and positions must be non-empty and equal")
        if len(set(names)) != len(names):
            raise ValueError("joint state names must be unique")
        raw = dict(zip(names, values))
        missing = [name for name in self.joint_names if name not in raw]
        if missing:
            raise ValueError(f"joint state missing controlled joints: {missing}")
        self._measured = tuple(raw[name] for name in self.joint_names)
        if self._command is None:
            self._command = list(self._measured)

    def accept_trajectory(
        self,
        joint_names: Iterable[str],
        points: Sequence[Rm75BackendTrajectoryPoint],
        *,
        now: float,
    ) -> None:
        """Accept a named, monotonically timed trajectory.

        The ROS adapter emits one full-joint point, while accepting multiple
        points here keeps the backend boundary compatible with a standard JTC
        message and makes the replacement behavior explicit.
        """

        if self._command is None:
            raise RuntimeError("initialize from measured joint state before accepting a trajectory")
        names = tuple(str(name) for name in joint_names)
        if names != tuple(self.joint_names):
            if len(names) != len(self.joint_names) or set(names) != set(self.joint_names):
                raise ValueError("trajectory joint_names must contain exactly the controlled joints")
        if not points:
            raise ValueError("trajectory must contain at least one point")
        now = _finite(now, "now")
        reordered: list[Rm75BackendTrajectoryPoint] = []
        last_time = 0.0
        for point in points:
            if len(point.positions) != len(names) or len(point.velocities) != len(names):
                raise ValueError("trajectory point length does not match joint_names")
            duration = float(point.time_from_start_s)
            if duration <= last_time:
                raise ValueError("trajectory time_from_start_s must be strictly increasing")
            position_map = dict(zip(names, point.positions))
            velocity_map = dict(zip(names, point.velocities))
            reordered.append(
                Rm75BackendTrajectoryPoint(
                    positions=tuple(position_map[name] for name in self.joint_names),
                    velocities=tuple(velocity_map[name] for name in self.joint_names),
                    time_from_start_s=duration,
                )
            )
            last_time = duration
        self._trajectory = tuple(reordered)
        self._trajectory_start = tuple(self._command)
        self._accepted_time = now
        self._last_trajectory_time = now

    def step(self, *, now: float) -> Rm75BackendOutput | None:
        """Return one interpolated command or ``None`` before state startup."""

        now = _finite(now, "now")
        if self._measured is None or self._command is None:
            return None
        if self._last_trajectory_time is None or now - self._last_trajectory_time > self.trajectory_timeout_s:
            return self._output(active=False, holding=True, timed_out=True)
        if not self._trajectory or self._trajectory_start is None or self._accepted_time is None:
            return self._output(active=False, holding=True, timed_out=False)

        elapsed = max(0.0, now - self._accepted_time)
        previous_time = 0.0
        previous_position = self._trajectory_start
        point = self._trajectory[-1]
        for candidate in self._trajectory:
            if elapsed <= candidate.time_from_start_s:
                point = candidate
                break
            previous_time = candidate.time_from_start_s
            previous_position = candidate.positions
        segment_duration = point.time_from_start_s - previous_time
        alpha = 1.0 if segment_duration <= 0.0 else min(1.0, max(0.0, (elapsed - previous_time) / segment_duration))
        self._command = [
            start + (target - start) * alpha
            for start, target in zip(previous_position, point.positions)
        ]
        if alpha >= 1.0 and elapsed >= point.time_from_start_s:
            velocities = point.velocities
        else:
            velocities = tuple(
                (target - start) / segment_duration
                for start, target in zip(previous_position, point.positions)
            )
        return self._output(active=elapsed < self._trajectory[-1].time_from_start_s, holding=False, timed_out=False, velocities=velocities)

    def _output(
        self,
        *,
        active: bool,
        holding: bool,
        timed_out: bool,
        velocities: Sequence[float] | None = None,
    ) -> Rm75BackendOutput:
        assert self._command is not None
        return Rm75BackendOutput(
            joint_names=self.joint_names,
            positions=tuple(self._command),
            velocities=tuple(velocities or (0.0,) * len(self.joint_names)),
            initialized=self.initialized,
            active=active,
            holding=holding,
            timed_out=timed_out,
        )
