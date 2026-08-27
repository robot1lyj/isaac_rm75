"""Pure-Python RM75 target shaping core.

The ROS 2 control controller and both hardware adapters will call this small
state machine.  It deliberately has no ROS, Isaac Sim or vendor dependency so
that limits, smoothness, stale-command handling and soft-estop behavior can be
tested on the host and reused by simulation and real hardware.

This is a position-target shaper, not a torque/PID implementation.  Isaac's
PhysX drive or the RealMan servo loop remains the actuator-side inner loop.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence


def _finite(value: float, field: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite, got {value!r}")
    return value


@dataclass(frozen=True)
class JointLimit:
    """Safety limits for one controlled joint."""

    lower: float
    upper: float
    max_velocity: float
    max_acceleration: float

    def __post_init__(self) -> None:
        lower = _finite(self.lower, "lower")
        upper = _finite(self.upper, "upper")
        velocity = _finite(self.max_velocity, "max_velocity")
        acceleration = _finite(self.max_acceleration, "max_acceleration")
        if lower >= upper:
            raise ValueError(f"lower must be below upper: {lower}, {upper}")
        if velocity <= 0.0 or acceleration <= 0.0:
            raise ValueError("max_velocity and max_acceleration must be positive")


@dataclass(frozen=True)
class Rm75ControllerConfig:
    """Controller configuration independent of ROS 2 message types."""

    joint_names: tuple[str, ...]
    limits: Mapping[str, JointLimit]
    watchdog_timeout_s: float = 0.20
    max_step_s: float = 0.05
    allow_partial_targets: bool = True

    def __post_init__(self) -> None:
        names = tuple(self.joint_names)
        if not names or len(set(names)) != len(names):
            raise ValueError("joint_names must be non-empty and unique")
        if set(self.limits) != set(names):
            missing = sorted(set(names) - set(self.limits))
            extra = sorted(set(self.limits) - set(names))
            raise ValueError(f"limits do not match joints; missing={missing}, extra={extra}")
        timeout = _finite(self.watchdog_timeout_s, "watchdog_timeout_s")
        max_step = _finite(self.max_step_s, "max_step_s")
        if timeout <= 0.0 or max_step <= 0.0:
            raise ValueError("watchdog_timeout_s and max_step_s must be positive")


@dataclass(frozen=True)
class Rm75ControllerOutput:
    """One fixed-period output from :class:`Rm75ControllerCore`."""

    joint_names: tuple[str, ...]
    positions: tuple[float, ...]
    velocities: tuple[float, ...]
    target_positions: tuple[float, ...]
    initialized: bool
    timed_out: bool
    estopped: bool
    target_clamped: bool

    def as_mapping(self) -> dict[str, float]:
        return dict(zip(self.joint_names, self.positions))


class Rm75ControllerCore:
    """Bounded target generator for an RM75 arm and gripper.

    ``step`` is deterministic for a supplied timestamp and measured position.
    A new target changes the desired position; the returned command is advanced
    only by the configured velocity/acceleration limits.  The class is safe to
    call before the first measurement: it returns no motion until initialized.
    """

    def __init__(self, config: Rm75ControllerConfig) -> None:
        self.config = config
        self._index = {name: index for index, name in enumerate(config.joint_names)}
        self._command: list[float] | None = None
        self._velocity = [0.0] * len(config.joint_names)
        self._target: list[float] | None = None
        # Freshness is per joint.  A gripper-only update must never keep an old
        # arm target alive, and an arm update must not keep a stale gripper
        # moving.  This also lets every stale joint hold its last commanded
        # position instead of chasing a drifting measurement.
        self._last_target_times: list[float | None] = [None] * len(config.joint_names)
        self._last_step_time: float | None = None
        self._estopped = False
        self._estop_capture_pending = False
        self._timed_out = False
        self._target_clamped = False
        self._target_speed_scale = 1.0

    @property
    def initialized(self) -> bool:
        return self._command is not None and self._target is not None

    @property
    def estopped(self) -> bool:
        return self._estopped

    def initialize(self, measured: Mapping[str, float] | Sequence[float], now: float) -> Rm75ControllerOutput:
        """Seed command and target from the first measured state."""

        values = self._coerce_state(measured, "measured")
        now = _finite(now, "now")
        self._command = values.copy()
        self._target = values.copy()
        self._velocity = [0.0] * len(values)
        self._last_step_time = now
        self._last_target_times = [now] * len(values)
        self._timed_out = False
        return self._output()

    def set_target(
        self,
        joint_names: Iterable[str],
        positions: Sequence[float],
        *,
        now: float,
        minimum_duration_s: float | None = None,
    ) -> None:
        """Accept a named target, clamping it to the configured joint limits.

        Partial targets are allowed by default and leave unspecified joints at
        their previous target.  ``minimum_duration_s`` slows the velocity cap
        when a longer transition was explicitly requested; it never bypasses
        acceleration or joint limits.
        """

        if not self.initialized:
            raise RuntimeError("initialize from measured state before accepting a target")
        names = tuple(joint_names)
        if len(names) != len(positions):
            raise ValueError(f"joint_names and positions length mismatch: {len(names)} != {len(positions)}")
        if len(set(names)) != len(names):
            raise ValueError("target joint_names must be unique")
        unknown = sorted(set(names) - set(self._index))
        if unknown:
            raise ValueError(f"unknown target joints: {unknown}")
        if not self.config.allow_partial_targets and set(names) != set(self._index):
            raise ValueError("a complete target is required by this controller")
        now = _finite(now, "now")
        if minimum_duration_s is None:
            minimum_duration = 0.0
        else:
            minimum_duration = _finite(minimum_duration_s, "minimum_duration_s")
            if minimum_duration < 0.0:
                raise ValueError("minimum_duration_s must be non-negative")

        assert self._target is not None
        proposed = self._target.copy()
        clamped = False
        for name, raw_position in zip(names, positions):
            position = _finite(raw_position, f"target[{name}]")
            limit = self.config.limits[name]
            bounded = min(limit.upper, max(limit.lower, position))
            clamped |= bounded != position
            proposed[self._index[name]] = bounded
            self._last_target_times[self._index[name]] = now

        nominal_time = 0.0
        for index, name in enumerate(self.config.joint_names):
            distance = abs(proposed[index] - self._command[index])
            nominal_time = max(nominal_time, distance / self.config.limits[name].max_velocity)
        if minimum_duration > 0.0 and nominal_time > 1e-12:
            self._target_speed_scale = min(1.0, nominal_time / minimum_duration)
        else:
            self._target_speed_scale = 1.0
        self._target = proposed
        self._timed_out = False
        self._target_clamped = clamped

    def request_estop(self) -> None:
        """Latch soft-estop; the next output holds measured position."""

        self._estopped = True
        self._estop_capture_pending = True

    def clear_estop(self) -> None:
        """Clear the latch; a fresh target is still required by the ROS wrapper."""

        self._estopped = False
        self._estop_capture_pending = False
        self._last_target_times = [None] * len(self.config.joint_names)
        if self._command is not None:
            self._target = self._command.copy()
        self._velocity = [0.0] * len(self.config.joint_names)
        self._timed_out = True

    def step(self, measured: Mapping[str, float] | Sequence[float], now: float) -> Rm75ControllerOutput:
        """Advance one control period and return bounded position/velocity targets."""

        values = self._coerce_state(measured, "measured")
        now = _finite(now, "now")
        if not self.initialized:
            return self.initialize(values, now)
        assert self._command is not None and self._target is not None
        if self._last_step_time is None:
            self._last_step_time = now
        dt = now - self._last_step_time
        if dt < 0.0:
            raise ValueError(f"time moved backwards: {now} < {self._last_step_time}")
        dt = min(dt, self.config.max_step_s)
        self._last_step_time = now

        if self._estopped:
            # Capture the measured pose once when the e-stop is requested.
            # Following every subsequent measurement would continuously move
            # the position target under gravity/contact and create drift.
            if self._estop_capture_pending:
                self._command = values.copy()
                self._target = values.copy()
                self._velocity = [0.0] * len(values)
                self._estop_capture_pending = False
            self._timed_out = False
            return self._output()

        stale = [
            stamp is None or now - stamp > self.config.watchdog_timeout_s
            for stamp in self._last_target_times
        ]
        self._timed_out = any(stale)
        for index, is_stale in enumerate(stale):
            if is_stale:
                # Hold the last command.  The PhysX position drive then
                # rejects disturbances instead of ratcheting its target along
                # with the measured deflection.
                self._target[index] = self._command[index]
                self._velocity[index] = 0.0

        if dt > 0.0:
            for index, name in enumerate(self.config.joint_names):
                if stale[index]:
                    continue
                limit = self.config.limits[name]
                error = self._target[index] - self._command[index]
                if abs(error) < 1e-12:
                    desired_velocity = 0.0
                else:
                    max_velocity = limit.max_velocity * self._target_speed_scale
                    braking_velocity = math.sqrt(2.0 * limit.max_acceleration * abs(error))
                    speed = min(max_velocity, braking_velocity)
                    desired_velocity = math.copysign(speed, error)
                max_delta_velocity = limit.max_acceleration * dt
                delta_velocity = max(-max_delta_velocity, min(max_delta_velocity, desired_velocity - self._velocity[index]))
                self._velocity[index] += delta_velocity
                next_position = self._command[index] + self._velocity[index] * dt
                if next_position < limit.lower:
                    next_position = limit.lower
                    self._velocity[index] = 0.0
                elif next_position > limit.upper:
                    next_position = limit.upper
                    self._velocity[index] = 0.0
                self._command[index] = next_position
        return self._output()

    def _coerce_state(self, state: Mapping[str, float] | Sequence[float], field: str) -> list[float]:
        if isinstance(state, Mapping):
            missing = [name for name in self.config.joint_names if name not in state]
            extra = [name for name in state if name not in self._index]
            if missing or extra:
                raise ValueError(f"{field} names mismatch; missing={missing}, extra={extra}")
            values = [_finite(state[name], f"{field}[{name}]") for name in self.config.joint_names]
        else:
            if len(state) != len(self.config.joint_names):
                raise ValueError(f"{field} length mismatch: {len(state)} != {len(self.config.joint_names)}")
            values = [_finite(value, f"{field}[{index}]") for index, value in enumerate(state)]
        for index, name in enumerate(self.config.joint_names):
            limit = self.config.limits[name]
            if values[index] < limit.lower or values[index] > limit.upper:
                raise ValueError(f"{field}[{name}]={values[index]} is outside [{limit.lower}, {limit.upper}]")
        return values

    def _output(self) -> Rm75ControllerOutput:
        assert self._command is not None and self._target is not None
        return Rm75ControllerOutput(
            joint_names=self.config.joint_names,
            positions=tuple(self._command),
            velocities=tuple(self._velocity),
            target_positions=tuple(self._target),
            initialized=self.initialized,
            timed_out=self._timed_out,
            estopped=self._estopped,
            target_clamped=self._target_clamped,
        )
