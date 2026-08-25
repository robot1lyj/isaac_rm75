"""Collection state machine and Isaac Lab 2.3.2 episode-data contract.

The state machine is deliberately independent of ROS 2 and Isaac Lab.  VR,
keyboard, or UI adapters only translate input into collection events; the
simulation process remains the single owner of reset, synchronous stepping,
RecorderManager export, and discard operations.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

import torch

from .contract import CONTRACT, CurlingMimicContract


class CollectionState(str, Enum):
    RESETTING = "resetting"
    READY = "ready"
    RECORDING = "recording"
    PAUSED = "paused"


class CollectionEvent(str, Enum):
    RESET_COMPLETE = "reset_complete"
    START = "start"
    STOP = "stop"
    RESET = "reset"
    SUCCESS = "success"
    FAILURE = "failure"
    TIMEOUT = "timeout"


class CollectionEffect(str, Enum):
    BEGIN_EPISODE = "begin_episode"
    PAUSE_EPISODE = "pause_episode"
    RESUME_EPISODE = "resume_episode"
    EXPORT_SUCCESS = "export_success"
    DISCARD_EPISODE = "discard_episode"
    RESET_ENVIRONMENT = "reset_environment"


@dataclass(frozen=True)
class CollectionTransition:
    previous: CollectionState
    current: CollectionState
    event: CollectionEvent
    effects: tuple[CollectionEffect, ...] = ()


class CollectionStateMachine:
    """Freeze episode boundaries while leaving side effects to the runtime.

    The runtime starts in ``RESETTING`` and must finish the work-ready reset
    before dispatching ``RESET_COMPLETE``.  A success is exported *before* the
    next reset; failed, timed-out, and operator-reset episodes are discarded.
    """

    def __init__(self) -> None:
        self.state = CollectionState.RESETTING
        self.attempted_episodes = 0
        self.exported_episodes = 0
        self.discarded_episodes = 0

    def dispatch(self, event: CollectionEvent | str) -> CollectionTransition:
        try:
            command = CollectionEvent(event)
        except ValueError as exc:
            raise ValueError(f"unknown collection event: {event}") from exc
        previous = self.state
        effects: tuple[CollectionEffect, ...]

        if command is CollectionEvent.RESET_COMPLETE:
            self._require(CollectionState.RESETTING, command)
            self.state = CollectionState.READY
            effects = ()
        elif command is CollectionEvent.START:
            if self.state is CollectionState.READY:
                self.state = CollectionState.RECORDING
                self.attempted_episodes += 1
                effects = (CollectionEffect.BEGIN_EPISODE,)
            elif self.state is CollectionState.PAUSED:
                self.state = CollectionState.RECORDING
                effects = (CollectionEffect.RESUME_EPISODE,)
            else:
                self._invalid(command)
        elif command is CollectionEvent.STOP:
            self._require(CollectionState.RECORDING, command)
            self.state = CollectionState.PAUSED
            effects = (CollectionEffect.PAUSE_EPISODE,)
        elif command is CollectionEvent.SUCCESS:
            self._require(CollectionState.RECORDING, command)
            self.state = CollectionState.RESETTING
            self.exported_episodes += 1
            effects = (
                CollectionEffect.EXPORT_SUCCESS,
                CollectionEffect.RESET_ENVIRONMENT,
            )
        elif command in (CollectionEvent.FAILURE, CollectionEvent.TIMEOUT):
            if self.state not in (CollectionState.RECORDING, CollectionState.PAUSED):
                self._invalid(command)
            self.state = CollectionState.RESETTING
            self.discarded_episodes += 1
            effects = (
                CollectionEffect.DISCARD_EPISODE,
                CollectionEffect.RESET_ENVIRONMENT,
            )
        elif command is CollectionEvent.RESET:
            if self.state is CollectionState.RESETTING:
                self._invalid(command)
            active = self.state in (CollectionState.RECORDING, CollectionState.PAUSED)
            self.state = CollectionState.RESETTING
            if active:
                self.discarded_episodes += 1
                effects = (
                    CollectionEffect.DISCARD_EPISODE,
                    CollectionEffect.RESET_ENVIRONMENT,
                )
            else:
                effects = (CollectionEffect.RESET_ENVIRONMENT,)
        else:  # pragma: no cover - exhaustive enum guard
            raise AssertionError(command)

        return CollectionTransition(previous, self.state, command, effects)

    def _require(self, required: CollectionState, event: CollectionEvent) -> None:
        if self.state is not required:
            self._invalid(event)

    def _invalid(self, event: CollectionEvent) -> None:
        raise RuntimeError(f"event {event.value} is invalid while {self.state.value}")


@dataclass(frozen=True)
class EpisodeDataSummary:
    num_samples: int
    has_datagen_info: bool
    has_images: bool


def _get(data: Mapping[str, Any], path: str) -> Any:
    value: Any = data
    for key in path.split("/"):
        if not isinstance(value, Mapping) or key not in value:
            raise ValueError(f"missing episode field: {path}")
        value = value[key]
    return value


def _episode_tensor(
    data: Mapping[str, Any],
    path: str,
    *,
    shape: tuple[int, ...],
    dtype: torch.dtype | None = None,
) -> torch.Tensor:
    value = torch.as_tensor(_get(data, path))
    if tuple(value.shape) != shape:
        raise ValueError(f"{path} must have shape {shape}, got {tuple(value.shape)}")
    if dtype is not None and value.dtype is not dtype:
        raise ValueError(f"{path} must have dtype {dtype}, got {value.dtype}")
    if value.dtype.is_floating_point and not bool(torch.all(torch.isfinite(value))):
        raise ValueError(f"{path} must be finite")
    return value


def validate_episode_data(
    data: Mapping[str, Any],
    *,
    require_datagen_info: bool = False,
    require_images: bool = False,
    contract: CurlingMimicContract = CONTRACT,
) -> EpisodeDataSummary:
    """Validate the nested payload stored below ``data/demo_N`` in HDF5.

    Raw source demonstrations require actions and policy state observations.
    Annotated Mimic input additionally requires Isaac Lab's canonical
    ``obs/datagen_info`` pose dictionaries.  RGB observations are an optional
    visuomotor extension and keep the two user-approved native resolutions.
    """

    actions = torch.as_tensor(_get(data, "actions"))
    if actions.ndim != 2 or actions.shape[1] != contract.action_dim:
        raise ValueError(
            f"actions must have shape (T, {contract.action_dim}), got {tuple(actions.shape)}"
        )
    if actions.shape[0] < 1:
        raise ValueError("episode must contain at least one action")
    if not actions.dtype.is_floating_point or not bool(torch.all(torch.isfinite(actions))):
        raise ValueError("actions must be finite floating-point values")
    steps = int(actions.shape[0])

    _episode_tensor(data, "obs/policy/eef_pos", shape=(steps, 3))
    eef_quat = _episode_tensor(data, "obs/policy/eef_quat", shape=(steps, 4))
    quat_norm = torch.linalg.vector_norm(eef_quat.float(), dim=-1)
    if not bool(torch.allclose(quat_norm, torch.ones_like(quat_norm), atol=1.0e-3)):
        raise ValueError("obs/policy/eef_quat must contain normalized wxyz quaternions")

    has_datagen_info = (
        isinstance(data.get("obs"), Mapping)
        and isinstance(data["obs"].get("datagen_info"), Mapping)
    )
    if require_datagen_info or has_datagen_info:
        _episode_tensor(
            data,
            f"obs/datagen_info/eef_pose/{contract.eef_name}",
            shape=(steps, 4, 4),
        )
        _episode_tensor(
            data,
            f"obs/datagen_info/object_pose/{contract.object_ref}",
            shape=(steps, 4, 4),
        )
        _episode_tensor(
            data,
            f"obs/datagen_info/target_eef_pose/{contract.eef_name}",
            shape=(steps, 4, 4),
        )

    policy = _get(data, "obs/policy")
    has_scene = isinstance(policy, Mapping) and "scene_rgb" in policy
    has_wrist = isinstance(policy, Mapping) and "wrist_rgb" in policy
    if has_scene != has_wrist:
        raise ValueError("scene_rgb and wrist_rgb must be recorded together")
    has_images = has_scene and has_wrist
    if require_images or has_images:
        _episode_tensor(
            data,
            "obs/policy/scene_rgb",
            shape=(steps, 720, 640, 3),
            dtype=torch.uint8,
        )
        _episode_tensor(
            data,
            "obs/policy/wrist_rgb",
            shape=(steps, 225, 225, 3),
            dtype=torch.uint8,
        )

    return EpisodeDataSummary(steps, has_datagen_info, has_images)
