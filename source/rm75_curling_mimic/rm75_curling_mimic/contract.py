"""Framework-light contract for the phase-one curling handle grasp task."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import torch


@dataclass(frozen=True)
class CurlingMimicContract:
    env_id: str = "Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0"
    eef_name: str = "rm75"
    object_ref: str = "curling_handle"
    subtask_name: str = "grasp_handle"
    action_dim: int = 7
    action_frame: str = "base_footprint"
    physics_hz: int = 60
    action_hz: int = 60
    decimation: int = 1


CONTRACT = CurlingMimicContract()


@dataclass(frozen=True)
class GraspSuccessConfig:
    """Provisional engineering thresholds; live contact tests may recalibrate them."""

    gripper_closed_max_rad: float = 0.10
    max_horizontal_displacement_m: float = 0.015
    max_height_change_m: float = 0.010
    max_tilt_rad: float = 0.08726646259971647  # 5 degrees
    required_consecutive_steps: int = 10

    def __post_init__(self) -> None:
        values = (
            self.gripper_closed_max_rad,
            self.max_horizontal_displacement_m,
            self.max_height_change_m,
            self.max_tilt_rad,
        )
        if any(value < 0.0 for value in values):
            raise ValueError("success thresholds must be non-negative")
        if self.required_consecutive_steps < 1:
            raise ValueError("required_consecutive_steps must be positive")


class GraspSuccessTracker:
    """Vectorized consecutive-step success state independent of Isaac Lab managers."""

    def __init__(
        self,
        num_envs: int,
        *,
        device: str | torch.device = "cpu",
        config: GraspSuccessConfig | None = None,
    ) -> None:
        if num_envs < 1:
            raise ValueError("num_envs must be positive")
        self.config = config or GraspSuccessConfig()
        self.device = torch.device(device)
        self.initial_stone_position = torch.zeros(
            (num_envs, 3), dtype=torch.float32, device=self.device
        )
        self.consecutive_steps = torch.zeros(
            num_envs, dtype=torch.int64, device=self.device
        )
        self.initialized = torch.zeros(num_envs, dtype=torch.bool, device=self.device)

    @property
    def num_envs(self) -> int:
        return int(self.consecutive_steps.shape[0])

    def reset(
        self,
        stone_position: torch.Tensor,
        env_ids: Sequence[int] | torch.Tensor | None = None,
    ) -> None:
        position = torch.as_tensor(
            stone_position, dtype=torch.float32, device=self.device
        )
        if env_ids is None:
            if position.shape != (self.num_envs, 3):
                raise ValueError("stone_position must have shape (num_envs, 3)")
            self.initial_stone_position.copy_(position)
            self.consecutive_steps.zero_()
            self.initialized.fill_(True)
            return
        ids = torch.as_tensor(env_ids, dtype=torch.long, device=self.device)
        if position.shape != (ids.numel(), 3):
            raise ValueError("partial stone_position must have shape (len(env_ids), 3)")
        self.initial_stone_position[ids] = position
        self.consecutive_steps[ids] = 0
        self.initialized[ids] = True

    def update(
        self,
        *,
        gripper_position: torch.Tensor,
        handle_in_grasp_region: torch.Tensor,
        left_finger_contact: torch.Tensor,
        right_finger_contact: torch.Tensor,
        stone_position: torch.Tensor,
        stone_tilt_rad: torch.Tensor,
        joint_limits_ok: torch.Tensor,
        base_collision: torch.Tensor,
        ground_collision: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        if not bool(torch.all(self.initialized)):
            raise RuntimeError("reset must establish the initial stone pose first")
        position = torch.as_tensor(
            stone_position, dtype=torch.float32, device=self.device
        )
        if position.shape != (self.num_envs, 3):
            raise ValueError("stone_position must have shape (num_envs, 3)")

        def vector(value, *, dtype):
            tensor = torch.as_tensor(value, dtype=dtype, device=self.device)
            if tensor.shape != (self.num_envs,):
                raise ValueError("all scalar signals must have shape (num_envs,)")
            return tensor

        gripper = vector(gripper_position, dtype=torch.float32)
        tilt = vector(stone_tilt_rad, dtype=torch.float32).abs()
        in_region = vector(handle_in_grasp_region, dtype=torch.bool)
        left_contact = vector(left_finger_contact, dtype=torch.bool)
        right_contact = vector(right_finger_contact, dtype=torch.bool)
        limits_ok = vector(joint_limits_ok, dtype=torch.bool)
        base_hit = vector(base_collision, dtype=torch.bool)
        ground_hit = vector(ground_collision, dtype=torch.bool)

        displacement = position - self.initial_stone_position
        horizontal = torch.linalg.vector_norm(displacement[:, :2], dim=-1)
        height = displacement[:, 2].abs()
        instantaneous = (
            (gripper <= self.config.gripper_closed_max_rad)
            & in_region
            & left_contact
            & right_contact
            & (horizontal <= self.config.max_horizontal_displacement_m)
            & (height <= self.config.max_height_change_m)
            & (tilt <= self.config.max_tilt_rad)
            & limits_ok
            & ~base_hit
            & ~ground_hit
        )
        self.consecutive_steps = torch.where(
            instantaneous,
            self.consecutive_steps + 1,
            torch.zeros_like(self.consecutive_steps),
        )
        success = self.consecutive_steps >= self.config.required_consecutive_steps
        return instantaneous, success
