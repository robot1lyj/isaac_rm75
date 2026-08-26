"""Manager terms for the RM75 curling-handle grasp environment."""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch

import isaaclab.utils.math as math_utils
from isaaclab.assets import Articulation, RigidObject
from isaaclab.managers import ManagerTermBase, SceneEntityCfg
from isaaclab.sensors import ContactSensor

from ...contract import GraspSuccessTracker

if TYPE_CHECKING:
    from isaaclab.envs import ManagerBasedRLEnv


BASE_FOOTPRINT_POS_IN_ENV = (0.0, 0.0, 0.1810304715818296)
HANDLE_POS_IN_STONE = (0.028, 0.0, 0.123)


def _base_footprint_pose(env: ManagerBasedRLEnv) -> tuple[torch.Tensor, torch.Tensor]:
    offset = torch.tensor(
        BASE_FOOTPRINT_POS_IN_ENV, dtype=torch.float32, device=env.device
    ).repeat(env.num_envs, 1)
    position = env.scene.env_origins + offset
    quaternion = torch.zeros((env.num_envs, 4), dtype=torch.float32, device=env.device)
    quaternion[:, 0] = 1.0
    return position, quaternion


def _eef_pose_in_base_footprint(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg,
) -> tuple[torch.Tensor, torch.Tensor]:
    robot: Articulation = env.scene[robot_cfg.name]
    if not isinstance(robot_cfg.body_ids, list) or len(robot_cfg.body_ids) != 1:
        raise RuntimeError("EEF observation requires exactly one resolved robot body")
    body_id = robot_cfg.body_ids[0]
    base_pos_w, base_quat_w = _base_footprint_pose(env)
    return math_utils.subtract_frame_transforms(
        base_pos_w,
        base_quat_w,
        robot.data.body_pos_w[:, body_id],
        robot.data.body_quat_w[:, body_id],
    )


def eef_pos_in_base_footprint(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg = SceneEntityCfg("robot", body_names="gripper_base"),
) -> torch.Tensor:
    """End-effector position in the fixed Scout ``base_footprint`` frame."""

    position, _ = _eef_pose_in_base_footprint(env, robot_cfg)
    return position


def eef_quat_in_base_footprint(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg = SceneEntityCfg("robot", body_names="gripper_base"),
) -> torch.Tensor:
    """End-effector quaternion (wxyz) in ``base_footprint``."""

    _, quaternion = _eef_pose_in_base_footprint(env, robot_cfg)
    return quaternion


def curling_handle_pose_in_base_footprint(
    env: ManagerBasedRLEnv,
    stone_cfg: SceneEntityCfg = SceneEntityCfg("stone"),
) -> torch.Tensor:
    """Return handle collision-frame pose as xyz+wxyz in ``base_footprint``."""

    stone: RigidObject = env.scene[stone_cfg.name]
    offset = torch.tensor(
        HANDLE_POS_IN_STONE, dtype=torch.float32, device=env.device
    ).repeat(env.num_envs, 1)
    handle_pos_w = stone.data.root_pos_w + math_utils.quat_apply(
        stone.data.root_quat_w, offset
    )
    base_pos_w, base_quat_w = _base_footprint_pose(env)
    handle_pos_b, handle_quat_b = math_utils.subtract_frame_transforms(
        base_pos_w,
        base_quat_w,
        handle_pos_w,
        stone.data.root_quat_w,
    )
    return torch.cat((handle_pos_b, handle_quat_b), dim=-1)


class GraspHandleQualityTerm(ManagerTermBase):
    """Contact-aware ten-step grasp quality signal used for offline auditing."""

    def __init__(self, cfg, env: ManagerBasedRLEnv):
        super().__init__(cfg, env)
        self.robot_cfg: SceneEntityCfg = cfg.params["robot_cfg"]
        self.stone_cfg: SceneEntityCfg = cfg.params["stone_cfg"]
        self.left_sensor_cfg: SceneEntityCfg = cfg.params["left_sensor_cfg"]
        self.right_sensor_cfg: SceneEntityCfg = cfg.params["right_sensor_cfg"]
        self.contact_force_threshold_n = float(
            cfg.params["contact_force_threshold_n"]
        )
        self.grasp_region_radius_m = float(cfg.params["grasp_region_radius_m"])
        self.robot: Articulation = env.scene[self.robot_cfg.name]
        self.stone: RigidObject = env.scene[self.stone_cfg.name]
        self.left_sensor: ContactSensor = env.scene[self.left_sensor_cfg.name]
        self.right_sensor: ContactSensor = env.scene[self.right_sensor_cfg.name]
        self.arm_joint_ids, _ = self.robot.find_joints(["joint[1-7]"])
        self.tracker = GraspSuccessTracker(env.num_envs, device=env.device)
        self.tracker.reset(self.stone.data.root_pos_w)

    def reset(self, env_ids=None) -> None:
        if env_ids is None:
            self.tracker.reset(self.stone.data.root_pos_w)
            return
        self.tracker.reset(self.stone.data.root_pos_w[env_ids], env_ids=env_ids)

    @staticmethod
    def _has_filtered_contact(
        sensor: ContactSensor,
        *,
        threshold_n: float,
        num_envs: int,
        device: str,
    ) -> torch.Tensor:
        forces = sensor.data.force_matrix_w
        if forces is None:
            return torch.zeros(num_envs, dtype=torch.bool, device=device)
        return torch.linalg.vector_norm(forces, dim=-1).reshape(num_envs, -1).amax(
            dim=-1
        ) >= threshold_n

    def __call__(
        self,
        env: ManagerBasedRLEnv,
        robot_cfg: SceneEntityCfg,
        stone_cfg: SceneEntityCfg,
        left_sensor_cfg: SceneEntityCfg,
        right_sensor_cfg: SceneEntityCfg,
        contact_force_threshold_n: float,
        grasp_region_radius_m: float,
    ) -> torch.Tensor:
        del robot_cfg, stone_cfg, left_sensor_cfg, right_sensor_cfg
        gripper_id = self.robot_cfg.joint_ids[0]
        gripper_position = self.robot.data.joint_pos[:, gripper_id]
        eef_position, _ = _eef_pose_in_base_footprint(env, self.robot_cfg)
        handle_pose = curling_handle_pose_in_base_footprint(env, self.stone_cfg)
        handle_in_region = (
            torch.linalg.vector_norm(handle_pose[:, :3] - eef_position, dim=-1)
            <= grasp_region_radius_m
        )
        left_contact = self._has_filtered_contact(
            self.left_sensor,
            threshold_n=contact_force_threshold_n,
            num_envs=env.num_envs,
            device=env.device,
        )
        right_contact = self._has_filtered_contact(
            self.right_sensor,
            threshold_n=contact_force_threshold_n,
            num_envs=env.num_envs,
            device=env.device,
        )
        local_up = torch.zeros((env.num_envs, 3), device=env.device)
        local_up[:, 2] = 1.0
        stone_up_w = math_utils.quat_apply(self.stone.data.root_quat_w, local_up)
        stone_tilt = torch.acos(torch.clamp(stone_up_w[:, 2], -1.0, 1.0))
        joint_position = self.robot.data.joint_pos[:, self.arm_joint_ids]
        limits = self.robot.data.soft_joint_pos_limits[:, self.arm_joint_ids]
        joint_limits_ok = torch.all(
            (joint_position >= limits[..., 0]) & (joint_position <= limits[..., 1]),
            dim=-1,
        )
        _, success = self.tracker.update(
            gripper_position=gripper_position,
            handle_in_grasp_region=handle_in_region,
            left_finger_contact=left_contact,
            right_finger_contact=right_contact,
            stone_position=self.stone.data.root_pos_w,
            stone_tilt_rad=stone_tilt,
            joint_limits_ok=joint_limits_ok,
            # Dedicated forbidden-contact sensors are the next live calibration gate.
            base_collision=torch.zeros_like(left_contact),
            ground_collision=torch.zeros_like(left_contact),
        )
        return success


def stone_below_ground(
    env: ManagerBasedRLEnv,
    minimum_height: float = -0.01,
    stone_cfg: SceneEntityCfg = SceneEntityCfg("stone"),
) -> torch.Tensor:
    """Terminate a corrupted episode if the stone root falls below the floor."""

    stone: RigidObject = env.scene[stone_cfg.name]
    return stone.data.root_pos_w[:, 2] < minimum_height
