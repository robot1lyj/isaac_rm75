"""Gated Isaac Lab 2.3.2 RecorderManager integration for VR collection.

This module is imported only inside an initialized Isaac Sim process.  The
pure collection state machine remains usable by host-side unit tests.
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
_STEP_INDEX = "_rm75_collection_recording_step"
_STRIDE = "_rm75_collection_recording_stride"


def _sample_this_step(env) -> bool:
    return bool(getattr(env, _ENABLED, False)) and (
        int(getattr(env, _STEP_INDEX, 0)) % int(getattr(env, _STRIDE, 1)) == 0
    )


class Rm75InitialStateRecorder(RecorderTerm):
    def record_post_reset(self, env_ids: Sequence[int] | None):
        def select(value):
            if isinstance(value, dict):
                return {key: select(child) for key, child in value.items()}
            return value[env_ids]

        return "initial_state", select(self._env.scene.get_state(is_relative=True))


class Rm75GatedActionsRecorder(RecorderTerm):
    def record_pre_step(self):
        if not _sample_this_step(self._env):
            return None, None
        return "actions", self._env.action_manager.action


class Rm75GatedPolicyObservationsRecorder(RecorderTerm):
    def record_pre_step(self):
        if not _sample_this_step(self._env):
            return None, None
        return "obs", self._env.obs_buf["policy"]


class Rm75GatedStatesRecorder(RecorderTerm):
    def record_post_step(self):
        enabled = bool(getattr(self._env, _ENABLED, False))
        sampled = _sample_this_step(self._env)
        if enabled:
            setattr(self._env, _STEP_INDEX, int(getattr(self._env, _STEP_INDEX, 0)) + 1)
        if not sampled:
            return None, None
        return "states", self._env.scene.get_state(is_relative=True)


@configclass
class Rm75InitialStateRecorderCfg(RecorderTermCfg):
    class_type: type[RecorderTerm] = Rm75InitialStateRecorder


@configclass
class Rm75GatedActionsRecorderCfg(RecorderTermCfg):
    class_type: type[RecorderTerm] = Rm75GatedActionsRecorder


@configclass
class Rm75GatedPolicyObservationsRecorderCfg(RecorderTermCfg):
    class_type: type[RecorderTerm] = Rm75GatedPolicyObservationsRecorder


@configclass
class Rm75GatedStatesRecorderCfg(RecorderTermCfg):
    class_type: type[RecorderTerm] = Rm75GatedStatesRecorder


@configclass
class Rm75StateRecorderManagerCfg(RecorderManagerBaseCfg):
    """State-only source demo recorder; images are added in a later gate."""

    record_initial_state = Rm75InitialStateRecorderCfg()
    record_pre_step_actions = Rm75GatedActionsRecorderCfg()
    record_pre_step_policy_observations = Rm75GatedPolicyObservationsRecorderCfg()
    record_post_step_states = Rm75GatedStatesRecorderCfg()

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
    dataset_path: Path
    episode: EpisodeHdf5Summary


class Rm75CollectionRecorder:
    """Small adapter keeping episode lifetime outside asynchronous ROS callbacks."""

    def __init__(self, env, dataset_path: Path, *, seed: int, stride: int = 3):
        if stride < 1:
            raise ValueError("recorder stride must be positive")
        self.env = env
        self.manager = env.recorder_manager
        if len(self.manager.active_terms) != 4:
            raise RuntimeError(
                f"expected four RM75 recorder terms, got {self.manager.active_terms}"
            )
        self.dataset_path = dataset_path.resolve()
        if self.dataset_path.suffix == "":
            self.dataset_path = self.dataset_path.with_suffix(".hdf5")
        self.seed = int(seed)
        self._pending_demo_name: str | None = None
        setattr(self.env, _ENABLED, False)
        setattr(self.env, _STEP_INDEX, 0)
        setattr(self.env, _STRIDE, int(stride))

    @property
    def sampled_steps(self) -> int:
        episode = self.manager.get_episode(0)
        actions = episode.data.get("actions", [])
        return len(actions)

    def begin(self) -> None:
        setattr(self.env, _ENABLED, True)

    def pause(self) -> None:
        setattr(self.env, _ENABLED, False)

    def prepare_reset(self) -> None:
        self.pause()
        setattr(self.env, _STEP_INDEX, 0)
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
