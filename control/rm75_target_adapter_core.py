"""Convert bounded RM75 targets into standard JointTrajectory points."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence

from .rm75_control_defaults import default_controller_config
from .rm75_controller_core import Rm75ControllerConfig, Rm75ControllerCore, Rm75ControllerOutput


@dataclass(frozen=True)
class Rm75TrajectoryPoint:
    """A complete, time-stamped trajectory point for the standard JTC topic."""

    joint_names: tuple[str, ...]
    positions: tuple[float, ...]
    velocities: tuple[float, ...]
    time_from_start_s: float

    def __post_init__(self) -> None:
        if len(self.joint_names) != len(self.positions) or len(self.positions) != len(self.velocities):
            raise ValueError("trajectory point fields must have equal lengths")
        duration = float(self.time_from_start_s)
        if not math.isfinite(duration) or duration <= 0.0:
            raise ValueError("time_from_start_s must be finite and positive")


class Rm75TargetAdapterCore:
    """Safety core shared by a ROS target adapter and offline tests.

    It deliberately emits a full-joint trajectory point on every control step.
    This satisfies the first JTC contract (`allow_partial_joints_goal=false`) and
    prevents a stale partial message from leaving an uncontrolled joint behind.
    """

    def __init__(self, config: Rm75ControllerConfig | None = None) -> None:
        self.controller = Rm75ControllerCore(config or default_controller_config())

    @property
    def config(self) -> Rm75ControllerConfig:
        return self.controller.config

    @property
    def initialized(self) -> bool:
        return self.controller.initialized

    @property
    def estopped(self) -> bool:
        return self.controller.estopped

    def initialize(self, measured: Mapping[str, float] | Sequence[float], *, now: float) -> None:
        """Seed the shaper as soon as the first valid state message arrives."""

        self.controller.initialize(measured, now)

    def set_target(
        self,
        joint_names: Iterable[str],
        positions: Sequence[float],
        *,
        now: float,
        minimum_duration_s: float | None = None,
    ) -> None:
        self.controller.set_target(
            joint_names,
            positions,
            now=now,
            minimum_duration_s=minimum_duration_s,
        )

    def request_estop(self) -> None:
        self.controller.request_estop()

    def clear_estop(self) -> None:
        self.controller.clear_estop()

    def step(
        self,
        measured: Mapping[str, float] | Sequence[float],
        *,
        now: float,
        time_from_start_s: float,
    ) -> Rm75TrajectoryPoint:
        output = self.controller.step(measured, now)
        return self.trajectory_from_output(output, time_from_start_s)

    def trajectory_from_output(
        self,
        output: Rm75ControllerOutput,
        time_from_start_s: float,
    ) -> Rm75TrajectoryPoint:
        return Rm75TrajectoryPoint(
            joint_names=output.joint_names,
            positions=output.positions,
            velocities=output.velocities,
            time_from_start_s=time_from_start_s,
        )
