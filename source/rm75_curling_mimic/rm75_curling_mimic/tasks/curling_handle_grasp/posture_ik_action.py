"""Velocity-space IK with an integrated seven-axis drive reference."""

from __future__ import annotations

import math
from collections.abc import Sequence

import torch

from isaaclab.envs.mdp.actions.actions_cfg import (
    DifferentialInverseKinematicsActionCfg,
)
from isaaclab.envs.mdp.actions.task_space_actions import (
    DifferentialInverseKinematicsAction,
)
from isaaclab.utils import configclass
from isaaclab.utils.math import compute_pose_error, quat_from_matrix

from ...action_codec import (
    integrate_joint_velocity_reference,
    joint_limit_avoidance_velocity,
    nullspace_posture_velocity,
    position_priority_ik_velocity,
    project_joint_velocity_to_nullspace,
    task_space_velocity_command,
)


class PostureDifferentialInverseKinematicsAction(
    DifferentialInverseKinematicsAction
):
    """Track an EEF pose through bounded velocity IK and integrated q_ref."""

    cfg: "PostureDifferentialInverseKinematicsActionCfg"

    def __init__(self, cfg, env):
        for name, value in (
            ("position_error_gain_s", cfg.position_error_gain_s),
            ("rotation_error_gain_s", cfg.rotation_error_gain_s),
            ("max_linear_velocity_mps", cfg.max_linear_velocity_mps),
            ("max_angular_velocity_radps", cfg.max_angular_velocity_radps),
            ("posture_velocity_gain_s", cfg.posture_velocity_gain_s),
            ("posture_max_velocity_radps", cfg.posture_max_velocity_radps),
            (
                "joint_limit_avoidance_influence_rad",
                cfg.joint_limit_avoidance_influence_rad,
            ),
            (
                "joint_limit_avoidance_max_velocity_radps",
                cfg.joint_limit_avoidance_max_velocity_radps,
            ),
        ):
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and non-negative")
        if cfg.max_linear_velocity_mps <= 0.0:
            raise ValueError("max_linear_velocity_mps must be positive")
        if cfg.max_angular_velocity_radps <= 0.0:
            raise ValueError("max_angular_velocity_radps must be positive")
        if cfg.posture_max_velocity_radps <= 0.0:
            raise ValueError("posture_max_velocity_radps must be positive")
        if cfg.joint_limit_avoidance_influence_rad <= 0.0:
            raise ValueError("joint limit influence must be positive")
        if cfg.rotation_priority_position_error_m <= 0.0:
            raise ValueError(
                "rotation_priority_position_error_m must be positive"
            )
        if not 0.0 <= cfg.minimum_rotation_priority <= 1.0:
            raise ValueError("minimum_rotation_priority must be in [0, 1]")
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
        self._control_dt_s = float(env.sim.get_physics_dt())
        if not math.isclose(
            self._control_dt_s, cfg.control_dt_s, rel_tol=0.0, abs_tol=1.0e-9
        ):
            raise ValueError(
                "velocity IK control_dt_s must equal the physics timestep"
            )
        self._posture_target = self._asset.data.default_joint_pos[
            :, self._joint_ids
        ].clone()
        self._joint_position_reference = self._posture_target.clone()
        self._last_joint_pos_des = self._joint_position_reference.clone()
        self._last_joint_vel_des = torch.zeros_like(self._posture_target)
        self._previous_target_position = torch.zeros(
            (self.num_envs, 3),
            dtype=self._posture_target.dtype,
            device=self._posture_target.device,
        )
        self._previous_target_quaternion = torch.zeros(
            (self.num_envs, 4),
            dtype=self._posture_target.dtype,
            device=self._posture_target.device,
        )
        self._previous_target_quaternion[:, 0] = 1.0
        self._target_initialized = torch.zeros(
            self.num_envs,
            dtype=torch.bool,
            device=self._posture_target.device,
        )
        self._last_rotation_priority = torch.ones(
            self.num_envs,
            dtype=self._posture_target.dtype,
            device=self._posture_target.device,
        )
        integrate_joint_velocity_reference(
            self._joint_position_reference,
            self._joint_position_reference,
            torch.zeros_like(self._joint_position_reference),
            self._asset.data.soft_joint_pos_limits[:, self._joint_ids],
            control_dt_s=self._control_dt_s,
            max_velocity_radps=cfg.joint_velocity_target_max_radps,
            max_tracking_error_rad=cfg.joint_reference_max_tracking_error_rad,
            limit_margin_rad=cfg.joint_limit_margin_rad,
        )

    @property
    def last_joint_pos_des(self) -> torch.Tensor:
        """Latest integrated seven-axis drive position target."""

        return self._last_joint_pos_des

    @property
    def last_joint_vel_des(self) -> torch.Tensor:
        """Latest velocity-IK seven-axis drive velocity target."""

        return self._last_joint_vel_des

    @property
    def last_rotation_priority(self) -> torch.Tensor:
        """Latest smooth orientation-task priority used by velocity IK."""

        return self._last_rotation_priority

    def get_controller_state(self) -> dict[str, torch.Tensor]:
        """Return the state required to replay this stateful action term."""

        return {
            "joint_position_reference": (
                self._joint_position_reference.detach().clone()
            ),
            "posture_target": self._posture_target.detach().clone(),
            "previous_target_position": (
                self._previous_target_position.detach().clone()
            ),
            "previous_target_quaternion": (
                self._previous_target_quaternion.detach().clone()
            ),
            "target_initialized": self._target_initialized.detach().clone(),
        }

    def set_controller_state(self, state: dict[str, torch.Tensor]) -> None:
        """Restore state captured by :meth:`get_controller_state`."""

        self._joint_position_reference.copy_(state["joint_position_reference"])
        self._posture_target.copy_(state["posture_target"])
        self._previous_target_position.copy_(state["previous_target_position"])
        self._previous_target_quaternion.copy_(state["previous_target_quaternion"])
        self._target_initialized.copy_(state["target_initialized"].bool())
        self._last_joint_pos_des.copy_(self._joint_position_reference)
        self._last_joint_vel_des.zero_()

    def reanchor_to_measured_pose(self, eef_pose: torch.Tensor) -> None:
        """Re-anchor the stateful IK reference after a reset settle interval.

        Gravity and the implicit drives can move the arm a small amount while
        the task is settling.  Starting the scripted source from the settled
        measured joint/EEF state avoids asking the integrated reference to
        recover a stale reset-time posture.  This only changes controller
        bookkeeping; all subsequent motion still goes through ``env.step``.
        """

        pose = torch.as_tensor(
            eef_pose,
            dtype=self._joint_position_reference.dtype,
            device=self._joint_position_reference.device,
        )
        if pose.shape != (self.num_envs, 4, 4):
            raise ValueError(
                f"eef_pose must have shape ({self.num_envs}, 4, 4)"
            )
        if not bool(torch.all(torch.isfinite(pose))):
            raise ValueError("eef_pose must be finite")
        joint_position = self._asset.data.joint_pos[:, self._joint_ids]
        self._joint_position_reference.copy_(joint_position)
        self._last_joint_pos_des.copy_(joint_position)
        self._last_joint_vel_des.zero_()
        self._previous_target_position.copy_(pose[:, :3, 3])
        self._previous_target_quaternion.copy_(quat_from_matrix(pose[:, :3, :3]))
        self._target_initialized.fill_(True)

    def reset(self, env_ids: Sequence[int] | None = None) -> None:
        super().reset(env_ids)
        ids = slice(None) if env_ids is None else env_ids
        joint_position = self._asset.data.joint_pos[:, self._joint_ids]
        default_position = self._asset.data.default_joint_pos[:, self._joint_ids]
        self._posture_target[ids] = default_position[ids]
        self._joint_position_reference[ids] = default_position[ids]
        self._last_joint_pos_des[ids] = default_position[ids]
        self._last_joint_vel_des[ids] = 0.0
        self._previous_target_position[ids] = 0.0
        self._previous_target_quaternion[ids] = 0.0
        self._previous_target_quaternion[ids, 0] = 1.0
        self._target_initialized[ids] = False
        self._last_rotation_priority[ids] = 1.0

    def apply_actions(self) -> None:
        ee_pos_curr, ee_quat_curr = self._compute_frame_pose()
        joint_pos = self._asset.data.joint_pos[:, self._joint_ids]
        soft_limits = self._asset.data.soft_joint_pos_limits[:, self._joint_ids]
        jacobian = self._compute_frame_jacobian()
        target_position = self._ik_controller.ee_pos_des
        target_quaternion = self._ik_controller.ee_quat_des
        position_error, rotation_error = compute_pose_error(
            ee_pos_curr,
            ee_quat_curr,
            target_position,
            target_quaternion,
            rot_error_type="axis_angle",
        )
        target_position_delta, target_rotation_delta = compute_pose_error(
            self._previous_target_position,
            self._previous_target_quaternion,
            target_position,
            target_quaternion,
            rot_error_type="axis_angle",
        )
        initialized = self._target_initialized[:, None]
        target_position_delta = torch.where(
            initialized,
            target_position_delta,
            torch.zeros_like(target_position_delta),
        )
        target_rotation_delta = torch.where(
            initialized,
            target_rotation_delta,
            torch.zeros_like(target_rotation_delta),
        )
        linear_velocity, angular_velocity = task_space_velocity_command(
            position_error,
            rotation_error,
            target_position_delta,
            target_rotation_delta,
            control_dt_s=self._control_dt_s,
            position_error_gain_s=self.cfg.position_error_gain_s,
            rotation_error_gain_s=self.cfg.rotation_error_gain_s,
            max_linear_velocity_mps=self.cfg.max_linear_velocity_mps,
            max_angular_velocity_radps=self.cfg.max_angular_velocity_radps,
        )

        position_error_norm = torch.linalg.vector_norm(position_error, dim=-1)
        position_rotation_priority = torch.clamp(
            1.0
            - position_error_norm
            / self.cfg.rotation_priority_position_error_m,
            min=0.0,
            max=1.0,
        )
        position_rotation_priority = self.cfg.minimum_rotation_priority + (
            1.0 - self.cfg.minimum_rotation_priority
        ) * position_rotation_priority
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
        joint_reference_margin = torch.minimum(
            self._joint_position_reference - soft_limits[..., 0],
            soft_limits[..., 1] - self._joint_position_reference,
        ).amin(dim=-1)
        joint_limit_priority = torch.clamp(
            (
                joint_reference_margin - self.cfg.joint_limit_margin_rad
            )
            / self.cfg.joint_limit_avoidance_influence_rad,
            min=0.0,
            max=1.0,
        )
        # Position lag may reduce wrist authority, but only an actual
        # Jacobian singularity is allowed to turn the orientation task off.
        # Applying the floor after the singularity gate can force the arm
        # deeper into an infeasible wrist pose.
        rotation_priority = (
            position_rotation_priority
            * singularity_priority
            * joint_limit_priority
        )
        self._last_rotation_priority = rotation_priority.detach().clone()
        joint_velocity = position_priority_ik_velocity(
            jacobian,
            linear_velocity,
            angular_velocity,
            position_damping=self.cfg.position_damping,
            rotation_damping=self.cfg.rotation_damping,
            rotation_weight=rotation_priority,
        )
        posture_jacobian = jacobian.clone()
        posture_jacobian[:, 3:] *= rotation_priority[:, None, None]
        joint_velocity += nullspace_posture_velocity(
            posture_jacobian,
            self._joint_position_reference,
            self._posture_target,
            gain_s=self.cfg.posture_velocity_gain_s,
            max_velocity_radps=self.cfg.posture_max_velocity_radps,
            damping=self.cfg.posture_damping,
        )
        limit_avoidance_velocity = joint_limit_avoidance_velocity(
            self._joint_position_reference,
            soft_limits,
            limit_margin_rad=self.cfg.joint_limit_margin_rad,
            influence_distance_rad=(
                self.cfg.joint_limit_avoidance_influence_rad
            ),
            max_velocity_radps=(
                self.cfg.joint_limit_avoidance_max_velocity_radps
            ),
        )
        joint_velocity += project_joint_velocity_to_nullspace(
            posture_jacobian, limit_avoidance_velocity
        )
        joint_pos_des, joint_vel_des = integrate_joint_velocity_reference(
            self._joint_position_reference,
            joint_pos,
            joint_velocity,
            soft_limits,
            control_dt_s=self._control_dt_s,
            max_velocity_radps=self.cfg.joint_velocity_target_max_radps,
            max_tracking_error_rad=(
                self.cfg.joint_reference_max_tracking_error_rad
            ),
            limit_margin_rad=self.cfg.joint_limit_margin_rad,
        )
        valid_pose = (
            torch.linalg.vector_norm(ee_quat_curr, dim=-1, keepdim=True)
            > 1.0e-6
        )
        joint_pos_des = torch.where(
            valid_pose, joint_pos_des, self._joint_position_reference
        )
        joint_vel_des = torch.where(
            valid_pose, joint_vel_des, torch.zeros_like(joint_vel_des)
        )
        self._joint_position_reference = joint_pos_des.detach().clone()
        self._last_joint_pos_des = joint_pos_des.detach().clone()
        self._last_joint_vel_des = joint_vel_des.detach().clone()
        self._previous_target_position = torch.where(
            valid_pose, target_position, self._previous_target_position
        ).detach().clone()
        self._previous_target_quaternion = torch.where(
            valid_pose, target_quaternion, self._previous_target_quaternion
        ).detach().clone()
        self._target_initialized |= valid_pose.squeeze(-1)
        self._asset.set_joint_position_target(joint_pos_des, self._joint_ids)
        self._asset.set_joint_velocity_target(joint_vel_des, self._joint_ids)


@configclass
class PostureDifferentialInverseKinematicsActionCfg(
    DifferentialInverseKinematicsActionCfg
):
    """Configuration for RM75 velocity IK and integrated joint reference."""

    class_type: type = PostureDifferentialInverseKinematicsAction
    control_dt_s: float = 1.0 / 60.0
    position_error_gain_s: float = 6.0
    rotation_error_gain_s: float = 4.0
    max_linear_velocity_mps: float = 0.35
    max_angular_velocity_radps: float = 1.2
    posture_velocity_gain_s: float = 0.4
    posture_max_velocity_radps: float = 0.36
    posture_damping: float = 0.05
    joint_velocity_target_max_radps: float | tuple[float, ...] = 1.0
    joint_reference_max_tracking_error_rad: float | tuple[float, ...] = 0.03
    joint_limit_margin_rad: float = 0.03
    joint_limit_avoidance_influence_rad: float = 0.20
    joint_limit_avoidance_max_velocity_radps: float = 0.12
    position_damping: float = 0.02
    rotation_damping: float = 0.05
    rotation_priority_position_error_m: float = 0.04
    minimum_rotation_priority: float = 0.35
    rotation_min_jacobian_singular: float = 0.010
    rotation_singularity_blend_width: float = 0.040
