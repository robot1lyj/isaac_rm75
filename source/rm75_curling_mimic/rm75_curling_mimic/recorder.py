"""Gated Isaac Lab 2.3.2 RecorderManager integration for VR collection.

This module is imported only inside an initialized Isaac Sim process.  The
pure collection state machine remains usable by host-side unit tests.  The
five active terms have a deliberate order: initial state after reset, actions
and policy observations before each step, target EEF pose before that same
step, and simulator state after it.  The order keeps every recorded action,
target, observation, and resulting state aligned at the same 60 Hz boundary.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import h5py
import torch

from isaaclab.managers import RecorderManagerBaseCfg, RecorderTerm, RecorderTermCfg
from isaaclab.managers.recorder_manager import DatasetExportMode
from isaaclab.utils import configclass

from .collection import EpisodeHdf5Summary, validate_episode_data, validate_episode_hdf5


_ENABLED = "_rm75_collection_recording_enabled"
_SCRIPTED_TARGET_POSE = "_rm75_scripted_target_eef_pose"
_GRIPPER_POSITION_TARGET = "gripper_joint_position_target"
_GRIPPER_VELOCITY_TARGET = "gripper_joint_velocity_target"
_STONE_NAME = "stone"


def get_rm75_controller_state(env) -> dict[str, torch.Tensor]:
    """Capture stateful IK plus the binary gripper's persistent drive state."""

    state = env.action_manager.get_term("arm_action").get_controller_state()
    state = {key: value.detach().clone() for key, value in state.items()}
    gripper_term = env.action_manager.get_term("gripper_action")
    robot = env.scene["robot"]
    gripper_ids = torch.as_tensor(
        gripper_term._joint_ids, dtype=torch.long, device=env.device
    )
    state[_GRIPPER_POSITION_TARGET] = robot.data.joint_pos_target[
        :, gripper_ids
    ].detach().clone()
    state[_GRIPPER_VELOCITY_TARGET] = robot.data.joint_vel_target[
        :, gripper_ids
    ].detach().clone()
    return state


def set_rm75_controller_state(env, state: dict[str, torch.Tensor]) -> None:
    """Restore the source controller state after ``env.reset_to``."""

    env.action_manager.get_term("arm_action").set_controller_state(state)
    gripper_ids = torch.as_tensor(
        env.action_manager.get_term("gripper_action")._joint_ids,
        dtype=torch.long,
        device=env.device,
    )
    robot = env.scene["robot"]
    if _GRIPPER_POSITION_TARGET in state:
        robot.set_joint_position_target(
            state[_GRIPPER_POSITION_TARGET], joint_ids=gripper_ids
        )
    if _GRIPPER_VELOCITY_TARGET in state:
        robot.set_joint_velocity_target(
            state[_GRIPPER_VELOCITY_TARGET], joint_ids=gripper_ids
        )


def restore_rm75_stone_initial_state(env, state: dict[str, object]) -> None:
    """Restore only the recorded stone frame at a reset boundary.

    The arm remains on the physical reset/settle path.  Restoring the dynamic
    stone's recorded pose and velocity avoids cross-process tabletop contact
    jitter without turning any in-episode trajectory step into a state write.
    """

    rigid_objects = state.get("rigid_object")
    if not isinstance(rigid_objects, dict) or _STONE_NAME not in rigid_objects:
        raise KeyError("initial state lacks rigid_object/stone")
    stone_state = rigid_objects[_STONE_NAME]
    if not isinstance(stone_state, dict):
        raise TypeError("rigid_object/stone initial state must be a mapping")
    if "root_pose" not in stone_state or "root_velocity" not in stone_state:
        raise KeyError("initial state lacks stone root pose or velocity")
    root_pose = torch.as_tensor(stone_state["root_pose"], device=env.device).clone()
    root_velocity = torch.as_tensor(
        stone_state["root_velocity"], device=env.device
    ).clone()
    if root_pose.ndim != 2 or root_pose.shape[-1] != 7:
        raise ValueError(f"stone root_pose must have shape (N, 7), got {root_pose.shape}")
    if root_velocity.ndim != 2 or root_velocity.shape[-1] != 6:
        raise ValueError(
            f"stone root_velocity must have shape (N, 6), got {root_velocity.shape}"
        )
    env_ids = torch.arange(root_pose.shape[0], dtype=torch.long, device=env.device)
    root_pose[:, :3] += env.scene.env_origins[env_ids]
    stone = env.scene[_STONE_NAME]
    stone.write_root_pose_to_sim(root_pose, env_ids=env_ids)
    stone.write_root_velocity_to_sim(root_velocity, env_ids=env_ids)


def set_rm75_recorder_target(env, target: torch.Tensor | None) -> None:
    """Set the absolute EEF target consumed by the next recorder pre-step."""

    if target is None:
        setattr(env, _SCRIPTED_TARGET_POSE, None)
        return
    setattr(env, _SCRIPTED_TARGET_POSE, target.detach().clone())


class Rm75InitialStateRecorder(RecorderTerm):
    """Capture the relative scene state that anchors reset/replay."""

    def record_post_reset(self, env_ids: Sequence[int] | None):
        def select(value):
            if isinstance(value, dict):
                return {key: select(child) for key, child in value.items()}
            return value[env_ids]

        return "initial_state", select(self._env.scene.get_state(is_relative=True))


class Rm75GatedActionsRecorder(RecorderTerm):
    """Write actions only while an operator-owned episode is recording."""

    def record_pre_step(self):
        if not bool(getattr(self._env, _ENABLED, False)):
            return None, None
        return "actions", self._env.action_manager.action


class Rm75GatedPolicyObservationsRecorder(RecorderTerm):
    """Write policy observations on the same pre-step gate as actions."""

    def record_pre_step(self):
        if not bool(getattr(self._env, _ENABLED, False)):
            return None, None
        return "obs", self._env.obs_buf["policy"]


class Rm75GatedStatesRecorder(RecorderTerm):
    """Write post-step simulator state only for the active episode."""

    def record_post_step(self):
        if not bool(getattr(self._env, _ENABLED, False)):
            return None, None
        return "states", self._env.scene.get_state(is_relative=True)


class Rm75GatedTargetEefPoseRecorder(RecorderTerm):
    """Record the absolute scripted target used to encode each relative action."""

    def record_pre_step(self):
        if not bool(getattr(self._env, _ENABLED, False)):
            return None, None
        target = getattr(self._env, _SCRIPTED_TARGET_POSE, None)
        if target is None:
            raise RuntimeError(
                "scripted target EEF pose must be set before every recorded step"
            )
        return "target_eef_pose", target


@configclass
class Rm75InitialStateRecorderCfg(RecorderTermCfg):
    """reset 后场景初始状态记录项配置。"""

    class_type: type[RecorderTerm] = Rm75InitialStateRecorder


@configclass
class Rm75GatedActionsRecorderCfg(RecorderTermCfg):
    """受 episode 状态门控的动作记录项配置。"""

    class_type: type[RecorderTerm] = Rm75GatedActionsRecorder


@configclass
class Rm75GatedPolicyObservationsRecorderCfg(RecorderTermCfg):
    """与动作同步的策略观测记录项配置。"""

    class_type: type[RecorderTerm] = Rm75GatedPolicyObservationsRecorder


@configclass
class Rm75GatedStatesRecorderCfg(RecorderTermCfg):
    """控制步完成后的仿真状态记录项配置。"""

    class_type: type[RecorderTerm] = Rm75GatedStatesRecorder


@configclass
class Rm75GatedTargetEefPoseRecorderCfg(RecorderTermCfg):
    """绝对末端目标位姿记录项配置。"""

    class_type: type[RecorderTerm] = Rm75GatedTargetEefPoseRecorder


@configclass
class Rm75StateRecorderManagerCfg(RecorderManagerBaseCfg):
    """State-only source demo recorder; images are added in a later gate."""

    record_initial_state = Rm75InitialStateRecorderCfg()
    record_pre_step_actions = Rm75GatedActionsRecorderCfg()
    record_pre_step_policy_observations = Rm75GatedPolicyObservationsRecorderCfg()
    record_post_step_states = Rm75GatedStatesRecorderCfg()
    record_pre_step_target_eef_pose = Rm75GatedTargetEefPoseRecorderCfg()

    dataset_export_mode = DatasetExportMode.EXPORT_SUCCEEDED_ONLY
    export_in_record_pre_reset = False
    export_in_close = False


def make_state_recorder_cfg(dataset_path: Path) -> Rm75StateRecorderManagerCfg:
    path = dataset_path.resolve()
    if path.suffix not in ("", ".hdf5"):
        raise ValueError("dataset path must use the .hdf5 suffix")
    if path.exists():
        raise FileExistsError(f"refusing to overwrite dataset: {path}")
    cfg = Rm75StateRecorderManagerCfg()
    cfg.dataset_export_dir_path = str(path.parent)
    cfg.dataset_filename = path.stem if path.suffix else path.name
    return cfg


@dataclass(frozen=True)
class RecorderExportResult:
    """写盘并重开校验成功后的数据集与 episode 摘要。"""

    dataset_path: Path
    episode: EpisodeHdf5Summary


class Rm75CollectionRecorder:
    """Own episode lifetime outside ROS callbacks and enforce the A/B boundary.

    ``begin_episode`` seeds all reset/controller state before enabling writes.
    ``export_success`` is the atomic A path: pause recording, mark
    ``success=true``, export, reopen, and validate before allowing reset.  Any
    export error restores the in-memory episode so the caller can retry or B
    abort without silently losing the buffered demonstration.
    """

    def __init__(self, env, dataset_path: Path, *, seed: int):
        self.env = env
        self.manager = env.recorder_manager
        if len(self.manager.active_terms) != 5:
            raise RuntimeError(
                f"expected five RM75 recorder terms, got {self.manager.active_terms}"
            )
        self.dataset_path = dataset_path.resolve()
        if self.dataset_path.suffix == "":
            self.dataset_path = self.dataset_path.with_suffix(".hdf5")
        self.seed = int(seed)
        self._pending_demo_name: str | None = None
        setattr(self.env, _ENABLED, False)

    @property
    def sampled_steps(self) -> int:
        episode = self.manager.get_episode(0)
        actions = episode.data.get("actions", [])
        return len(actions)

    def begin_episode(
        self, *, reset_controller_state: dict[str, torch.Tensor] | None = None
    ) -> None:
        self.manager.reset([0])
        self.manager.add_to_episodes(
            "initial_state", self.env.scene.get_state(is_relative=True), [0]
        )
        if reset_controller_state is not None:
            self.manager.add_to_episodes(
                "reset_controller_state", reset_controller_state, [0]
            )
        self.manager.add_to_episodes(
            "initial_controller_state",
            get_rm75_controller_state(self.env),
            [0],
        )
        self.resume()

    def resume(self) -> None:
        setattr(self.env, _ENABLED, True)

    def pause(self) -> None:
        setattr(self.env, _ENABLED, False)

    def prepare_reset(self) -> None:
        self.pause()
        self._pending_demo_name = None

    def _demo_names(self) -> set[str]:
        if not self.dataset_path.is_file():
            return set()
        with h5py.File(self.dataset_path, "r") as dataset:
            return set(dataset["data"].keys())

    def export_success(self) -> RecorderExportResult:
        """Export, flush, reopen, and validate; retain buffer on any failure."""

        self.pause()
        if self._pending_demo_name is not None:
            verified = validate_episode_hdf5(
                str(self.dataset_path), self._pending_demo_name
            )
            return RecorderExportResult(self.dataset_path, verified)

        # Follow Isaac Lab's official manual-success ordering. pre-reset may
        # populate custom terminal observations, but automatic export is off.
        self.manager.record_pre_reset([0], force_export_or_skip=False)
        episode = self.manager.get_episode(0)
        episode.seed = self.seed
        self.manager.set_success_to_episodes(
            [0], torch.ones((1, 1), dtype=torch.bool, device=self.env.device)
        )
        if not episode.data.get("actions"):
            raise ValueError("cannot export an episode without recorded actions")

        backup = copy.deepcopy(episode)
        validation_copy = copy.deepcopy(episode)
        validation_copy.pre_export()
        validate_episode_data(validation_copy.data)
        before = self._demo_names()
        try:
            self.manager.export_episodes([0])
            after = self._demo_names()
            created = sorted(after - before)
            if len(created) != 1:
                raise RuntimeError(f"expected one exported demo, found {created}")
            self._pending_demo_name = created[0]
            verified = validate_episode_hdf5(
                str(self.dataset_path), self._pending_demo_name
            )
        except Exception:
            # RecorderManager clears its in-memory episode before flushing.
            # Preserve a retry/discard choice in SAVE_ERROR.
            created = sorted(self._demo_names() - before)
            if len(created) == 1:
                self._pending_demo_name = created[0]
            self.manager._episodes[0] = backup
            raise
        return RecorderExportResult(self.dataset_path, verified)
