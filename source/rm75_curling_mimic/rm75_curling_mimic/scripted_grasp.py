"""Deterministic, state-only scripted grasp planning for the RM75 task.

The planner is Isaac-Lab independent.  The Isaac runtime supplies the current
EEF and handle poses, then executes the returned targets through the task's
official target-to-action adapter and ``env.step``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Iterable

import torch

from .action_codec import axis_angle_to_matrix, matrix_to_axis_angle
from .contract import CONTRACT


class ScriptedGraspPhase(str, Enum):
    """自动抓取轨迹的有限状态阶段。"""

    RESET_SETTLE = "RESET/SETTLE"
    OPEN_HOLD = "OPEN_HOLD"
    MOVE_TO_PREGRASP = "MOVE_TO_PREGRASP"
    APPROACH_HANDLE = "APPROACH_HANDLE"
    CLOSE_GRIPPER = "CLOSE_GRIPPER"
    STABLE_HOLD = "STABLE_HOLD"
    SUCCESS = "SUCCESS"
    DISCARD = "DISCARD"


@dataclass(frozen=True)
class ScriptedGraspConfig:
    """Frozen planner limits and phase durations at the 60 Hz control rate."""

    pregrasp_offset_m: float = 0.075
    lateral_route_offset_m: float = 0.0
    open_hold_steps: int = 5
    waypoint_hold_steps: int = 3
    close_steps: int = 30
    stable_hold_steps: int = 40
    max_translation_step_m: float = 0.0025
    max_rotation_step_rad: float = 0.02
    max_episode_steps: int = 1000
    open_gripper_action: float = 1.0
    close_gripper_action: float = -1.0

    def __post_init__(self) -> None:
        if self.pregrasp_offset_m <= 0.0:
            raise ValueError("pregrasp_offset_m must be positive")
        if not math.isfinite(self.lateral_route_offset_m):
            raise ValueError("lateral_route_offset_m must be finite")
        for name in (
            "open_hold_steps",
            "waypoint_hold_steps",
            "close_steps",
            "stable_hold_steps",
        ):
            if int(getattr(self, name)) < 1:
                raise ValueError(f"{name} must be positive")
        if self.close_steps < 30:
            raise ValueError("close_steps must be at least 30")
        if self.max_translation_step_m <= 0.0 or self.max_translation_step_m > 0.0025:
            raise ValueError("max_translation_step_m must be in (0, 0.0025]")
        if self.max_rotation_step_rad <= 0.0 or self.max_rotation_step_rad > 0.02:
            raise ValueError("max_rotation_step_rad must be in (0, 0.02]")
        if self.max_episode_steps < self.open_hold_steps + self.close_steps:
            raise ValueError("max_episode_steps is shorter than mandatory phases")
        for name in ("open_gripper_action", "close_gripper_action"):
            value = float(getattr(self, name))
            if not math.isfinite(value) or not -1.0 <= value <= 1.0:
                raise ValueError(f"{name} must be finite and in [-1, 1]")


@dataclass(frozen=True)
class ScriptedTarget:
    """单个控制步的阶段、末端目标位姿和夹爪动作。"""

    phase: ScriptedGraspPhase
    pose: torch.Tensor
    gripper_action: float


def _check_pose(pose: torch.Tensor, name: str) -> torch.Tensor:
    value = torch.as_tensor(pose)
    if value.shape != (4, 4):
        raise ValueError(f"{name} must have shape (4, 4)")
    if not bool(torch.all(torch.isfinite(value))):
        raise ValueError(f"{name} must be finite")
    if not bool(torch.allclose(value[3], torch.tensor([0.0, 0.0, 0.0, 1.0], dtype=value.dtype, device=value.device), atol=1.0e-6, rtol=0.0)):
        raise ValueError(f"{name} must be a homogeneous pose")
    rotation = value[:3, :3]
    if not bool(torch.allclose(rotation @ rotation.T, torch.eye(3, dtype=value.dtype, device=value.device), atol=1.0e-4, rtol=0.0)):
        raise ValueError(f"{name} rotation must be orthonormal")
    if float(torch.det(rotation)) <= 0.0:
        raise ValueError(f"{name} rotation must have positive determinant")
    return value


def _translation_pose(
    distance_m: float, *, dtype: torch.dtype, device: torch.device
) -> torch.Tensor:
    pose = torch.eye(4, dtype=dtype, device=device)
    pose[2, 3] = distance_m
    return pose


def derive_handle_eef_grasp(
    *,
    current_eef_pose: torch.Tensor,
    handle_pose: torch.Tensor,
    finger_midpoint_position: torch.Tensor,
    rotation_offset_axis_angle: torch.Tensor | None = None,
) -> torch.Tensor:
    """Calibrate the fixed handle-to-EEF transform from the live open gripper.

    The measured midpoint is the midpoint of the two distal picker-link
    origins in the same base frame as the EEF and handle poses.  Keeping that
    midpoint at the measured handle center gives a reproducible first
    candidate while retaining the measured EEF orientation.
    """

    eef = _check_pose(current_eef_pose, "current_eef_pose")
    handle = _check_pose(handle_pose, "handle_pose").to(
        dtype=eef.dtype, device=eef.device
    )
    midpoint = torch.as_tensor(
        finger_midpoint_position, dtype=eef.dtype, device=eef.device
    )
    if midpoint.shape != (3,) or not bool(torch.all(torch.isfinite(midpoint))):
        raise ValueError("finger_midpoint_position must be finite with shape (3,)")
    local_midpoint = eef[:3, :3].T @ (midpoint - eef[:3, 3])
    rotation_offset = torch.zeros(3, dtype=eef.dtype, device=eef.device)
    if rotation_offset_axis_angle is not None:
        rotation_offset = torch.as_tensor(
            rotation_offset_axis_angle, dtype=eef.dtype, device=eef.device
        )
        if rotation_offset.shape != (3,) or not bool(
            torch.all(torch.isfinite(rotation_offset))
        ):
            raise ValueError(
                "rotation_offset_axis_angle must be finite with shape (3,)"
            )
    grasp_eef = eef.clone()
    grasp_eef[:3, :3] = axis_angle_to_matrix(rotation_offset) @ eef[:3, :3]
    grasp_eef[:3, 3] = handle[:3, 3] - grasp_eef[:3, :3] @ local_midpoint
    return torch.linalg.inv(handle) @ grasp_eef


def interpolate_pose(
    start_pose: torch.Tensor,
    target_pose: torch.Tensor,
    *,
    max_translation_step_m: float = 0.0025,
    max_rotation_step_rad: float = 0.02,
) -> list[torch.Tensor]:
    """Linearly interpolate a pose while enforcing both per-target limits."""

    start = _check_pose(start_pose, "start_pose")
    target = _check_pose(target_pose, "target_pose").to(
        dtype=start.dtype, device=start.device
    )
    if max_translation_step_m <= 0.0 or max_rotation_step_rad <= 0.0:
        raise ValueError("pose interpolation limits must be positive")
    translation_distance = float(torch.linalg.vector_norm(target[:3, 3] - start[:3, 3]))
    rotation_vector = matrix_to_axis_angle(
        target[:3, :3] @ start[:3, :3].T
    )
    rotation_distance = float(torch.linalg.vector_norm(rotation_vector))
    # Leave a small numerical margin for the matrix-to-axis-angle round trip
    # so the emitted sequence remains strictly inside the public limits.
    # Keep a material margin for the matrix -> axis-angle round trip used by
    # the validator.  A one-ulp margin can reappear as a 2e-6 rad excess for
    # valid yaw-offset poses and would make the hard 0.02 rad limit flaky.
    translation_limit = max_translation_step_m * (1.0 - 1.0e-4)
    rotation_limit = max_rotation_step_rad * (1.0 - 1.0e-4)
    steps = max(
        1,
        math.ceil(translation_distance / translation_limit),
        math.ceil(rotation_distance / rotation_limit),
    )
    result: list[torch.Tensor] = []
    for index in range(1, steps + 1):
        fraction = index / steps
        pose = start.clone()
        pose[:3, 3] = torch.lerp(start[:3, 3], target[:3, 3], fraction)
        pose[:3, :3] = (
            axis_angle_to_matrix(rotation_vector * fraction) @ start[:3, :3]
        )
        result.append(pose)
    return result


def _pose_step_limits(
    previous: torch.Tensor, current: torch.Tensor
) -> tuple[float, float]:
    translation = float(torch.linalg.vector_norm(current[:3, 3] - previous[:3, 3]))
    rotation = float(
        torch.linalg.vector_norm(
            matrix_to_axis_angle(current[:3, :3] @ previous[:3, :3].T)
        )
    )
    return translation, rotation


class ScriptedGraspPlan:
    """Finite phase sequence generated from one measured handle pose."""

    def __init__(
        self,
        *,
        current_eef_pose: torch.Tensor,
        handle_pose: torch.Tensor,
        handle_eef_grasp: torch.Tensor,
        config: ScriptedGraspConfig | None = None,
    ) -> None:
        self.config = config or ScriptedGraspConfig()
        self.current_eef_pose = _check_pose(current_eef_pose, "current_eef_pose")
        self.handle_pose = _check_pose(handle_pose, "handle_pose")
        self.handle_eef_grasp = _check_pose(
            handle_eef_grasp, "handle_eef_grasp"
        ).to(dtype=self.handle_pose.dtype, device=self.handle_pose.device)
        self.grasp_pose = self.handle_pose @ self.handle_eef_grasp
        self.pregrasp_pose = (
            self.handle_pose
            @ _translation_pose(
                self.config.pregrasp_offset_m,
                dtype=self.handle_pose.dtype,
                device=self.handle_pose.device,
            )
            @ self.handle_eef_grasp
        )
        # A single long diagonal IK request can settle at a local solution in
        # this scene. Keep the route and vertical pre-grasp waypoints aligned
        # with the measured grasp orientation; this is the calibrated route
        # that reaches the physical handle in the current scene.
        self.route_pose = self.current_eef_pose.clone()
        self.route_pose[:3, :3] = self.pregrasp_pose[:3, :3]
        self.route_pose[0, 3] += self.config.lateral_route_offset_m
        self.vertical_pregrasp_pose = self.pregrasp_pose.clone()
        self.vertical_pregrasp_pose[:3, 3] = self.route_pose[:3, 3]
        self.vertical_pregrasp_pose[2, 3] = self.pregrasp_pose[2, 3]
        self.targets = self._build_targets()
        if len(self.targets) > self.config.max_episode_steps:
            raise ValueError(
                f"scripted plan has {len(self.targets)} steps, limit is "
                f"{self.config.max_episode_steps}"
            )
        self._validate_targets()

    def _hold(
        self, phase: ScriptedGraspPhase, pose: torch.Tensor, count: int, gripper: float
    ) -> list[ScriptedTarget]:
        return [ScriptedTarget(phase, pose.clone(), gripper) for _ in range(count)]

    def _move(
        self,
        phase: ScriptedGraspPhase,
        start: torch.Tensor,
        target: torch.Tensor,
        gripper: float,
    ) -> list[ScriptedTarget]:
        targets: list[ScriptedTarget] = []
        for pose in interpolate_pose(
            start,
            target,
            max_translation_step_m=self.config.max_translation_step_m,
            max_rotation_step_rad=self.config.max_rotation_step_rad,
        ):
            targets.extend(
                ScriptedTarget(phase, pose.clone(), gripper)
                for _ in range(self.config.waypoint_hold_steps)
            )
        return targets

    def _build_targets(self) -> list[ScriptedTarget]:
        config = self.config
        targets: list[ScriptedTarget] = []
        targets.extend(
            self._hold(
                ScriptedGraspPhase.OPEN_HOLD,
                self.current_eef_pose,
                config.open_hold_steps,
                config.open_gripper_action,
            )
        )
        targets.extend(
            self._move(
                ScriptedGraspPhase.MOVE_TO_PREGRASP,
                self.current_eef_pose,
                self.route_pose,
                config.open_gripper_action,
            )
        )
        targets.extend(
            self._move(
                ScriptedGraspPhase.MOVE_TO_PREGRASP,
                self.route_pose,
                self.vertical_pregrasp_pose,
                config.open_gripper_action,
            )
        )
        targets.extend(
            self._move(
                ScriptedGraspPhase.MOVE_TO_PREGRASP,
                self.vertical_pregrasp_pose,
                self.pregrasp_pose,
                config.open_gripper_action,
            )
        )
        targets.extend(
            self._move(
                ScriptedGraspPhase.APPROACH_HANDLE,
                self.pregrasp_pose,
                self.grasp_pose,
                config.open_gripper_action,
            )
        )
        # The EEF target is deliberately held fixed throughout closure.  The
        # only command that changes in this phase is the registered gripper
        # action, so contact cannot be hidden by a concurrent approach motion.
        targets.extend(
            self._hold(
                ScriptedGraspPhase.CLOSE_GRIPPER,
                self.grasp_pose,
                config.close_steps,
                config.close_gripper_action,
            )
        )
        targets.extend(
            self._hold(
                ScriptedGraspPhase.STABLE_HOLD,
                self.grasp_pose,
                config.stable_hold_steps,
                config.close_gripper_action,
            )
        )
        return targets

    def _validate_targets(self) -> None:
        if not self.targets:
            raise ValueError("scripted plan must contain targets")
        previous = self.current_eef_pose
        for target in self.targets:
            translation, rotation = _pose_step_limits(previous, target.pose)
            if translation > self.config.max_translation_step_m + 1.0e-6:
                raise ValueError(f"target translation step is {translation:.9g} m")
            if rotation > self.config.max_rotation_step_rad + 1.0e-6:
                raise ValueError(f"target rotation step is {rotation:.9g} rad")
            if not math.isfinite(target.gripper_action):
                raise ValueError("target gripper action must be finite")
            previous = target.pose
        phases = [target.phase for target in self.targets]
        if ScriptedGraspPhase.CLOSE_GRIPPER not in phases:
            raise ValueError("scripted plan must close the gripper")
        close_count = sum(
            phase is ScriptedGraspPhase.CLOSE_GRIPPER for phase in phases
        )
        if close_count < 30:
            raise ValueError("scripted plan must hold close for at least 30 steps")

    @property
    def num_steps(self) -> int:
        return len(self.targets)

    @property
    def max_translation_step_m(self) -> float:
        previous = self.current_eef_pose
        maximum = 0.0
        for target in self.targets:
            maximum = max(maximum, _pose_step_limits(previous, target.pose)[0])
            previous = target.pose
        return maximum

    @property
    def max_rotation_step_rad(self) -> float:
        previous = self.current_eef_pose
        maximum = 0.0
        for target in self.targets:
            maximum = max(maximum, _pose_step_limits(previous, target.pose)[1])
            previous = target.pose
        return maximum

    def phase_counts(self) -> dict[str, int]:
        return {
            phase.value: sum(target.phase is phase for target in self.targets)
            for phase in ScriptedGraspPhase
            if phase in {target.phase for target in self.targets}
        }

    def to_manifest(self) -> dict[str, object]:
        return {
            "eef_name": CONTRACT.eef_name,
            "object_ref": CONTRACT.object_ref,
            "action_frame": CONTRACT.action_frame,
            "physics_hz": CONTRACT.physics_hz,
            "phase_counts": self.phase_counts(),
            "num_steps": self.num_steps,
            "max_translation_step_m": self.max_translation_step_m,
            "max_rotation_step_rad": self.max_rotation_step_rad,
            "handle_pose": self.handle_pose.detach().cpu().tolist(),
            "handle_eef_grasp": self.handle_eef_grasp.detach().cpu().tolist(),
            "grasp_pose": self.grasp_pose.detach().cpu().tolist(),
            "pregrasp_pose": self.pregrasp_pose.detach().cpu().tolist(),
            "route_pose": self.route_pose.detach().cpu().tolist(),
            "vertical_pregrasp_pose": self.vertical_pregrasp_pose.detach()
            .cpu()
            .tolist(),
        }


def validate_target_sequence(targets: Iterable[ScriptedTarget]) -> tuple[float, float]:
    """Validate an externally supplied target sequence with the hard limits."""

    target_list = list(targets)
    if not target_list:
        raise ValueError("target sequence must not be empty")
    previous = target_list[0].pose
    max_translation = 0.0
    max_rotation = 0.0
    for target in target_list[1:]:
        translation, rotation = _pose_step_limits(previous, target.pose)
        max_translation = max(max_translation, translation)
        max_rotation = max(max_rotation, rotation)
        previous = target.pose
    return max_translation, max_rotation
