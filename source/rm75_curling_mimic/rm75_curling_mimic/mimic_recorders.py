"""Isaac Lab Mimic recorder terms used by the project bootstrap scripts.

The recorder layout intentionally follows Isaac Lab 2.3.2's official
``annotate_demos.py`` terms.  Only the RM75 controller-state term is
project-specific; it makes the stateful velocity-IK action replayable without
changing the canonical Mimic fields.
"""

from __future__ import annotations

from collections.abc import Sequence

from isaaclab.envs.mdp.recorders.recorders_cfg import ActionStateRecorderManagerCfg
from isaaclab.managers import RecorderTerm, RecorderTermCfg
from isaaclab.utils import configclass

from .recorder import get_rm75_controller_state


class PreStepDatagenInfoRecorder(RecorderTerm):
    """Record same-step object, EEF, and absolute target pose dictionaries.

    All three trees are sampled before ``env.step`` so Isaac Lab Mimic can
    transform the source action against the pose that produced that action.
    """

    def record_pre_step(self):
        eef_pose = {
            eef_name: self._env.get_robot_eef_pose(eef_name=eef_name)
            for eef_name in self._env.cfg.subtask_configs.keys()
        }
        return "obs/datagen_info", {
            "object_pose": self._env.get_object_poses(),
            "eef_pose": eef_pose,
            "target_eef_pose": self._env.action_to_target_eef_pose(
                self._env.action_manager.action
            ),
        }


@configclass
class PreStepDatagenInfoRecorderCfg(RecorderTermCfg):
    """Mimic 生成信息的 Recorder term 配置。"""

    class_type: type[RecorderTerm] = PreStepDatagenInfoRecorder


class PreStepSubtaskTermsRecorder(RecorderTerm):
    """Record the automatic final-subtask completion signal."""

    def record_pre_step(self):
        return "obs/datagen_info/subtask_term_signals", (
            self._env.get_subtask_term_signals()
        )


@configclass
class PreStepSubtaskTermsRecorderCfg(RecorderTermCfg):
    """子任务结束信号的 Recorder term 配置。"""

    class_type: type[RecorderTerm] = PreStepSubtaskTermsRecorder


class InitialControllerStateRecorder(RecorderTerm):
    """Persist the stateful seven-axis velocity-IK controller state."""

    def record_post_reset(self, env_ids: Sequence[int] | None):
        controller_state = get_rm75_controller_state(self._env)

        def select(value):
            if isinstance(value, dict):
                return {key: select(child) for key, child in value.items()}
            return value[env_ids]

        return "initial_controller_state", select(controller_state)


@configclass
class InitialControllerStateRecorderCfg(RecorderTermCfg):
    """控制器初始状态的 Recorder term 配置。"""

    class_type: type[RecorderTerm] = InitialControllerStateRecorder


@configclass
class Rm75MimicRecorderManagerCfg(ActionStateRecorderManagerCfg):
    """Official action/state recorders plus RM75 Mimic annotations."""

    record_pre_step_datagen_info = PreStepDatagenInfoRecorderCfg()
    record_pre_step_subtask_term_signals = PreStepSubtaskTermsRecorderCfg()
    record_initial_controller_state = InitialControllerStateRecorderCfg()


__all__ = ["Rm75MimicRecorderManagerCfg"]
