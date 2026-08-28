"""Differential IK action with deterministic 7-DOF posture regularization."""

from __future__ import annotations

from collections.abc import Sequence

import torch

from isaaclab.envs.mdp.actions.actions_cfg import (
    DifferentialInverseKinematicsActionCfg,
)
from isaaclab.envs.mdp.actions.task_space_actions import (
    DifferentialInverseKinematicsAction,
)
from isaaclab.utils import configclass
from isaaclab.utils.math import compute_pose_error

from ...action_codec import (
    joint_velocity_feedforward,
    limit_joint_position_target,
    nullspace_posture_delta,
    position_priority_ik_delta,
)


class PostureDifferentialInverseKinematicsAction(
    DifferentialInverseKinematicsAction
):
    """Keep the redundant joint posture near reset without disturbing EEF IK."""

    cfg: "PostureDifferentialInverseKinematicsActionCfg"

    def __init__(self, cfg, env):
        if not 0.0 <= cfg.min_rotation_step_rad <= cfg.max_rotation_step_rad:
            raise ValueError(
                "rotation step limits must satisfy 0 <= min <= max"
            )
        if cfg.rotation_priority_position_error_m <= 0.0:
            raise ValueError(
                "rotation_priority_position_error_m must be positive"
            )
        if (
            cfg.rotation_min_jacobian_singular < 0.0
            or cfg.rotation_singularity_blend_width <= 0.0
        ):
            raise ValueError(
                "rotation singularity threshold must be non-negative and "
                "blend width positive"
            )
        if cfg.posture_damping <= 0.0:
            raise ValueError("posture_damping must be positive")
        super().__init__(cfg, env)
        self._posture_target = self._asset.data.default_joint_pos[
            :, self._joint_ids
        ].clone()
        self._last_joint_pos_des = self._posture_target.clone()
        self._last_joint_vel_des = torch.zeros_like(self._posture_target)
        # Validate once and cache device tensors. Re-validating finite values
        # inside every physics step would force avoidable CUDA synchronization.
        joint_velocity_feedforward(
            self._posture_target,
            self._posture_target,
            control_dt_s=cfg.control_dt_s,
            gain=cfg.joint_velocity_feedforward_gain,
            max_velocity_radps=cfg.joint_velocity_target_max_radps,
        )
        self._joint_velocity_gain = torch.as_tensor(
            cfg.joint_velocity_feedforward_gain,
            dtype=self._posture_target.dtype,
            device=self._posture_target.device,
        )
        self._joint_velocity_limit = torch.as_tensor(
            cfg.joint_velocity_target_max_radps,
            dtype=self._posture_target.dtype,
            device=self._posture_target.device,
        )
        self._control_dt_s = float(cfg.control_dt_s)

    @property
    def last_joint_pos_des(self) -> torch.Tensor:
        """Latest seven-axis drive target for runtime diagnostics."""

        return self._last_joint_pos_des

    @property
    def last_joint_vel_des(self) -> torch.Tensor:
        """Latest seven-axis velocity feed-forward target for diagnostics."""

        return self._last_joint_vel_des

    def reset(self, env_ids: Sequence[int] | None = None) -> None:
        super().reset(env_ids)
        if env_ids is None:
            self._posture_target[:] = self._asset.data.default_joint_pos[
                :, self._joint_ids
            ]
        else:
            self._posture_target[env_ids] = self._asset.data.default_joint_pos[
                env_ids, self._joint_ids
            ]
        if env_ids is None:
            self._last_joint_vel_des.zero_()
        else:
            self._last_joint_vel_des[env_ids] = 0.0

    def apply_actions(self) -> None:
        ee_pos_curr, ee_quat_curr = self._compute_frame_pose()
        joint_pos = self._asset.data.joint_pos[:, self._joint_ids]
        if ee_quat_curr.norm() != 0:
            jacobian = self._compute_frame_jacobian()
            position_error, rotation_error = compute_pose_error(
                ee_pos_curr,
                ee_quat_curr,
                self._ik_controller.ee_pos_des,
                self._ik_controller.ee_quat_des,
                rot_error_type="axis_angle",
            )
            position_error_norm = torch.linalg.vector_norm(
                position_error, dim=-1
            )
            rotation_priority = torch.clamp(
                1.0
                - position_error_norm
                / self.cfg.rotation_priority_position_error_m,
                min=0.0,
                max=1.0,
            )
            jacobian_min_singular = torch.linalg.svdvals(jacobian).amin(dim=-1)
            singularity_priority = torch.clamp(
                (
                    jacobian_min_singular
                    - self.cfg.rotation_min_jacobian_singular
                )
                / self.cfg.rotation_singularity_blend_width,
                min=0.0,
                max=1.0,
            )
            rotation_priority *= singularity_priority
            rotation_step = self.cfg.min_rotation_step_rad + rotation_priority * (
                self.cfg.max_rotation_step_rad
                - self.cfg.min_rotation_step_rad
            )
            joint_pos_des = joint_pos + position_priority_ik_delta(
                jacobian,
                position_error,
                rotation_error,
                position_damping=self.cfg.position_damping,
                rotation_damping=self.cfg.rotation_damping,
                max_position_step_m=self.cfg.max_position_step_m,
                max_rotation_step_rad=rotation_step,
                rotation_weight=rotation_priority,
            )
            posture_jacobian = jacobian.clone()
            posture_jacobian[:, 3:] *= rotation_priority[:, None, None]
            joint_pos_des += nullspace_posture_delta(
                posture_jacobian,
                joint_pos,
                self._posture_target,
                gain=self.cfg.posture_gain,
                max_step_rad=self.cfg.posture_max_step_rad,
                damping=self.cfg.posture_damping,
            )
        else:
            joint_pos_des = self._posture_target.clone()
        joint_pos_des = limit_joint_position_target(
            joint_pos_des,
            joint_pos,
            self._asset.data.soft_joint_pos_limits[:, self._joint_ids],
            max_step_rad=self.cfg.joint_target_max_step_rad,
            limit_margin_rad=self.cfg.joint_limit_margin_rad,
        )
        joint_vel_des = torch.clamp(
            self._joint_velocity_gain
            * (joint_pos_des - joint_pos)
            / self._control_dt_s,
            min=-self._joint_velocity_limit,
            max=self._joint_velocity_limit,
        )
        self._last_joint_pos_des = joint_pos_des.detach().clone()
        self._last_joint_vel_des = joint_vel_des.detach().clone()
        self._asset.set_joint_position_target(joint_pos_des, self._joint_ids)
        self._asset.set_joint_velocity_target(joint_vel_des, self._joint_ids)


@configclass
class PostureDifferentialInverseKinematicsActionCfg(
    DifferentialInverseKinematicsActionCfg
):
    """Configuration for the RM75 posture-regularized D-IK action."""

    class_type: type = PostureDifferentialInverseKinematicsAction
    posture_gain: float = 0.5
    posture_max_step_rad: float = 0.02
    posture_damping: float = 0.05
    joint_target_max_step_rad: float | tuple[float, ...] = 0.08
    control_dt_s: float = 1.0 / 60.0
    joint_velocity_feedforward_gain: float | tuple[float, ...] = 0.0
    joint_velocity_target_max_radps: float | tuple[float, ...] = 1.0
    joint_limit_margin_rad: float = 0.03
    position_damping: float = 0.02
    rotation_damping: float = 0.05
    max_position_step_m: float = 0.012
    min_rotation_step_rad: float = 0.001
    max_rotation_step_rad: float = 0.01
    rotation_priority_position_error_m: float = 0.04
    rotation_min_jacobian_singular: float = 0.025
    rotation_singularity_blend_width: float = 0.035
