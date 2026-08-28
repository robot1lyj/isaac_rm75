"""Isaac Lab 2.3.2 Mimic adapter for the RM75 single-EEF grasp task."""

from __future__ import annotations

from collections.abc import Sequence

import torch

import isaaclab.utils.math as PoseUtils
from isaaclab.envs import ManagerBasedRLMimicEnv

from ...action_codec import actions_to_gripper_actions as extract_gripper
from ...action_codec import (
    action_to_target_pose,
    rotate_pose_action,
    target_pose_to_action,
)
from ...contract import CONTRACT


class Rm75CurlingHandleGraspMimicEnv(ManagerBasedRLMimicEnv):
    """Mimic methods layered on a manager-based RM75 curling environment config."""

    def get_robot_eef_pose(
        self, eef_name: str, env_ids: Sequence[int] | None = None
    ) -> torch.Tensor:
        if eef_name != CONTRACT.eef_name:
            raise KeyError(f"unsupported EEF {eef_name!r}")
        selection = slice(None) if env_ids is None else env_ids
        position = self.obs_buf["policy"]["eef_pos"][selection]
        quaternion = self.obs_buf["policy"]["eef_quat"][selection]
        return PoseUtils.make_pose(position, PoseUtils.matrix_from_quat(quaternion))

    def target_eef_pose_to_action(
        self,
        target_eef_pose_dict: dict,
        gripper_action_dict: dict,
        action_noise_dict: dict | None = None,
        env_id: int = 0,
    ) -> torch.Tensor:
        target = target_eef_pose_dict[CONTRACT.eef_name]
        gripper = gripper_action_dict[CONTRACT.eef_name]
        current = self.get_robot_eef_pose(CONTRACT.eef_name, env_ids=[env_id])[0]
        noise = None
        if action_noise_dict is not None:
            noise = action_noise_dict[CONTRACT.eef_name]
        action = target_pose_to_action(current, target, gripper, noise_scale=noise)
        root_rotation_w = PoseUtils.matrix_from_quat(
            self.scene["robot"].data.root_quat_w[env_id]
        )
        return rotate_pose_action(action, root_rotation_w.transpose(-1, -2))

    def action_to_target_eef_pose(
        self, action: torch.Tensor
    ) -> dict[str, torch.Tensor]:
        current = self.get_robot_eef_pose(CONTRACT.eef_name, env_ids=None)
        root_rotation_w = PoseUtils.matrix_from_quat(
            self.scene["robot"].data.root_quat_w
        )
        action_base = rotate_pose_action(action, root_rotation_w)
        return {CONTRACT.eef_name: action_to_target_pose(current, action_base)}

    def actions_to_gripper_actions(
        self, actions: torch.Tensor
    ) -> dict[str, torch.Tensor]:
        return {CONTRACT.eef_name: extract_gripper(actions)}

    def get_object_poses(
        self, env_ids: Sequence[int] | None = None
    ) -> dict[str, torch.Tensor]:
        selection = slice(None) if env_ids is None else env_ids
        pose = self.obs_buf["datagen_info"]["curling_handle_pose"][selection]
        position, quaternion = pose[..., :3], pose[..., 3:7]
        return {
            CONTRACT.object_ref: PoseUtils.make_pose(
                position, PoseUtils.matrix_from_quat(quaternion)
            )
        }

    def get_subtask_term_signals(
        self, env_ids: Sequence[int] | None = None
    ) -> dict[str, torch.Tensor]:
        selection = slice(None) if env_ids is None else env_ids
        return {
            CONTRACT.subtask_name: self.obs_buf["subtask_terms"][
                CONTRACT.subtask_name
            ][selection]
        }
