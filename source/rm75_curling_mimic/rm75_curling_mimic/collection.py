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
import json
from threading import Lock
from typing import Any

import h5py
import torch

from .contract import CONTRACT, CurlingMimicContract


class CollectionState(str, Enum):
    """Quest 遥操作 episode 的生命周期状态。"""

    RESETTING = "resetting"
    READY = "ready"
    RECORDING = "recording"
    PAUSED = "paused"
    FINALIZING = "finalizing"
    SAVE_ERROR = "save_error"


class CollectionEvent(str, Enum):
    """由操作输入或 Recorder 结果触发的状态机事件。"""

    RESET_COMPLETE = "reset_complete"
    START = "start"
    STOP = "stop"
    RESET = "reset"
    COMMIT_SUCCESS = "commit_success"
    ABORT = "abort"
    TIMEOUT = "timeout"
    FAULT = "fault"
    EXPORT_COMPLETE = "export_complete"
    EXPORT_FAILED = "export_failed"
    RETRY_EXPORT = "retry_export"


class CollectionEffect(str, Enum):
    """状态转换后由仿真运行时执行的副作用。"""

    BEGIN_EPISODE = "begin_episode"
    PAUSE_EPISODE = "pause_episode"
    RESUME_EPISODE = "resume_episode"
    EXPORT_SUCCESS = "export_success"
    DISCARD_EPISODE = "discard_episode"
    RESET_ENVIRONMENT = "reset_environment"


@dataclass(frozen=True)
class CollectionTransition:
    """Pure state transition; the runtime executes ``effects`` separately."""

    previous: CollectionState
    current: CollectionState
    event: CollectionEvent
    effects: tuple[CollectionEffect, ...] = ()


@dataclass(frozen=True)
class OperatorEpisodeEvent:
    """One latched A/B decision consumed at a completed environment step."""

    event: CollectionEvent
    sequence: int


class OperatorEventLatch:
    """Bridge asynchronous ROS A/B events into one synchronous env-step event.

    Every ROS message is a new button edge.  Sequence values are diagnostic
    uint8 counters only: a browser or mapper restart may legitimately begin at
    the same value used by an earlier session.  If A and B arrive before the
    next environment step, abort wins so an operator can always prevent a bad
    demo from being exported.  The runtime calls ``pop()`` only at a completed
    ``env.step`` boundary.
    """

    def __init__(self) -> None:
        self._pending: OperatorEpisodeEvent | None = None
        self._lock = Lock()

    def push_commit(self, sequence: int) -> bool:
        value = self._sequence(sequence)
        with self._lock:
            if self._pending is None:
                self._pending = OperatorEpisodeEvent(CollectionEvent.COMMIT_SUCCESS, value)
            return True

    def push_abort(self, sequence: int) -> bool:
        value = self._sequence(sequence)
        with self._lock:
            self._pending = OperatorEpisodeEvent(CollectionEvent.ABORT, value)
            return True

    def pop(self) -> OperatorEpisodeEvent | None:
        with self._lock:
            pending = self._pending
            self._pending = None
            return pending

    def clear_pending(self) -> None:
        with self._lock:
            self._pending = None

    @staticmethod
    def _sequence(sequence: int) -> int:
        value = int(sequence)
        if not 0 <= value <= 255:
            raise ValueError("operator event sequence must be uint8")
        return value


class CollectionStateMachine:
    """Freeze episode boundaries while leaving side effects to the runtime.

    The runtime starts in ``RESETTING`` and must finish the work-ready reset
    before dispatching ``RESET_COMPLETE``.  Task metrics never conclude a
    demonstration: an operator ``COMMIT_SUCCESS`` enters ``FINALIZING`` and a
    reset is allowed only after ``EXPORT_COMPLETE``.  Abort, timeout, fault,
    and operator reset discard the active episode.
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
        elif command is CollectionEvent.COMMIT_SUCCESS:
            if self.state not in (CollectionState.RECORDING, CollectionState.PAUSED):
                self._invalid(command)
            self.state = CollectionState.FINALIZING
            effects = (CollectionEffect.EXPORT_SUCCESS,)
        elif command is CollectionEvent.EXPORT_COMPLETE:
            self._require(CollectionState.FINALIZING, command)
            self.state = CollectionState.RESETTING
            self.exported_episodes += 1
            effects = (CollectionEffect.RESET_ENVIRONMENT,)
        elif command is CollectionEvent.EXPORT_FAILED:
            self._require(CollectionState.FINALIZING, command)
            self.state = CollectionState.SAVE_ERROR
            effects = ()
        elif command is CollectionEvent.RETRY_EXPORT:
            self._require(CollectionState.SAVE_ERROR, command)
            self.state = CollectionState.FINALIZING
            effects = (CollectionEffect.EXPORT_SUCCESS,)
        elif command in (
            CollectionEvent.ABORT,
            CollectionEvent.TIMEOUT,
            CollectionEvent.FAULT,
        ):
            if self.state is CollectionState.READY and command is CollectionEvent.ABORT:
                self.state = CollectionState.RESETTING
                effects = (CollectionEffect.RESET_ENVIRONMENT,)
            elif self.state is CollectionState.SAVE_ERROR and command is CollectionEvent.ABORT:
                self.state = CollectionState.RESETTING
                self.discarded_episodes += 1
                effects = (
                    CollectionEffect.DISCARD_EPISODE,
                    CollectionEffect.RESET_ENVIRONMENT,
                )
            elif self.state not in (CollectionState.RECORDING, CollectionState.PAUSED):
                self._invalid(command)
            else:
                self.state = CollectionState.RESETTING
                self.discarded_episodes += 1
                effects = (
                    CollectionEffect.DISCARD_EPISODE,
                    CollectionEffect.RESET_ENVIRONMENT,
                )
        elif command is CollectionEvent.RESET:
            if self.state in (
                CollectionState.RESETTING,
                CollectionState.FINALIZING,
            ):
                self._invalid(command)
            active = self.state in (
                CollectionState.RECORDING,
                CollectionState.PAUSED,
                CollectionState.SAVE_ERROR,
            )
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
    """内存 EpisodeData 的样本数量与可选字段摘要。"""

    num_samples: int
    has_datagen_info: bool
    has_images: bool


@dataclass(frozen=True)
class EpisodeHdf5Attributes:
    """Official per-demo attributes emitted by Isaac Lab 2.3.2."""

    num_samples: int
    seed: int
    success: bool


@dataclass(frozen=True)
class EpisodeHdf5Summary:
    """Result of reopening and validating one exported source demo."""

    demo_name: str
    data: EpisodeDataSummary
    attributes: EpisodeHdf5Attributes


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


def _validate_tensor_tree(
    data: Mapping[str, Any],
    path: str,
    *,
    steps: int | None,
) -> None:
    value = _get(data, path)
    if not isinstance(value, Mapping) or not value:
        raise ValueError(f"{path} must be a non-empty mapping")

    def visit(node: Any, node_path: str) -> None:
        if isinstance(node, Mapping):
            if not node:
                raise ValueError(f"{node_path} must not be empty")
            for key, child in node.items():
                visit(child, f"{node_path}/{key}")
            return
        tensor = torch.as_tensor(node)
        if tensor.numel() < 1:
            raise ValueError(f"{node_path} must not be empty")
        if steps is not None and (tensor.ndim < 1 or tensor.shape[0] != steps):
            raise ValueError(f"{node_path} first dimension must equal T={steps}")
        if tensor.dtype.is_floating_point and not bool(torch.all(torch.isfinite(tensor))):
            raise ValueError(f"{node_path} must be finite")

    visit(value, path)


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

    _validate_tensor_tree(data, "initial_state", steps=None)
    _validate_tensor_tree(data, "states", steps=steps)
    if "processed_actions" in data:
        _episode_tensor(
            data,
            "processed_actions",
            shape=(steps, contract.action_dim),
        )

    _episode_tensor(data, "obs/eef_pos", shape=(steps, 3))
    eef_quat = _episode_tensor(data, "obs/eef_quat", shape=(steps, 4))
    quat_norm = torch.linalg.vector_norm(eef_quat.float(), dim=-1)
    if not bool(torch.allclose(quat_norm, torch.ones_like(quat_norm), atol=1.0e-3)):
        raise ValueError("obs/eef_quat must contain normalized wxyz quaternions")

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

    observations = _get(data, "obs")
    has_scene = isinstance(observations, Mapping) and "scene_rgb" in observations
    has_wrist = isinstance(observations, Mapping) and "wrist_rgb" in observations
    if has_scene != has_wrist:
        raise ValueError("scene_rgb and wrist_rgb must be recorded together")
    has_images = has_scene and has_wrist
    if require_images or has_images:
        _episode_tensor(
            data,
            "obs/scene_rgb",
            shape=(steps, 720, 640, 3),
            dtype=torch.uint8,
        )
        _episode_tensor(
            data,
            "obs/wrist_rgb",
            shape=(steps, 225, 225, 3),
            dtype=torch.uint8,
        )

    return EpisodeDataSummary(steps, has_datagen_info, has_images)


def validate_episode_hdf5_attributes(
    attributes: Mapping[str, Any],
    summary: EpisodeDataSummary,
) -> EpisodeHdf5Attributes:
    """Validate the official ``data/demo_N`` attributes after reopening HDF5.

    Isaac Lab 2.3.2 writes ``num_samples``, optional ``seed``, and optional
    ``success`` attributes.  This project requires all three for source
    demonstrations and exports only operator-committed successes.  Operator
    A/B sequence numbers and termination reasons stay in runtime audit logs so
    the canonical Mimic dataset schema remains unchanged.
    """

    for key in ("num_samples", "seed", "success"):
        if key not in attributes:
            raise ValueError(f"missing episode HDF5 attribute: {key}")
    try:
        raw_num_samples = attributes["num_samples"]
        num_samples = int(raw_num_samples)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("num_samples must be an integer") from exc
    if raw_num_samples != num_samples or num_samples != summary.num_samples:
        raise ValueError(
            f"num_samples attribute {num_samples} does not match actions {summary.num_samples}"
        )
    if isinstance(attributes["seed"], (bool, str, bytes)):
        raise ValueError("seed must be an integer")
    try:
        raw_seed = attributes["seed"]
        seed = int(raw_seed)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("seed must be an integer") from exc
    if raw_seed != seed:
        raise ValueError("seed must be an integer")
    if isinstance(attributes["success"], (str, bytes)):
        raise ValueError("success must be boolean")
    try:
        raw_success = attributes["success"]
        success_int = int(raw_success)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("success must be boolean") from exc
    if raw_success != success_int or success_int != 1:
        raise ValueError("source demonstration must be operator-committed success=true")
    return EpisodeHdf5Attributes(num_samples, seed, True)


def validate_episode_hdf5(
    dataset_path: str,
    demo_name: str,
    *,
    require_datagen_info: bool = False,
    require_images: bool = False,
    contract: CurlingMimicContract = CONTRACT,
) -> EpisodeHdf5Summary:
    """Reopen one Isaac Lab HDF5 demo and validate payload plus attributes."""

    def read_tree(group) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in group.items():
            result[key] = read_tree(value) if isinstance(value, h5py.Group) else value[()]
        return result

    with h5py.File(dataset_path, "r") as dataset:
        if "data" not in dataset:
            raise ValueError("dataset is missing root group: data")
        data_group = dataset["data"]
        try:
            env_args = json.loads(data_group.attrs["env_args"])
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("dataset env_args must be valid JSON") from exc
        if env_args.get("env_name") != contract.env_id:
            raise ValueError(
                f"dataset env_name must be {contract.env_id}, got {env_args.get('env_name')!r}"
            )
        if demo_name not in data_group:
            raise ValueError(f"dataset is missing episode: {demo_name}")
        demo = data_group[demo_name]
        payload = read_tree(demo)
        summary = validate_episode_data(
            payload,
            require_datagen_info=require_datagen_info,
            require_images=require_images,
            contract=contract,
        )
        attributes = validate_episode_hdf5_attributes(demo.attrs, summary)
        declared_total = int(data_group.attrs.get("total", -1))
        actual_total = sum(
            int(value.attrs.get("num_samples", 0))
            for value in data_group.values()
            if isinstance(value, h5py.Group)
        )
        if declared_total != actual_total:
            raise ValueError(
                f"dataset total attribute {declared_total} does not match demos {actual_total}"
            )
    return EpisodeHdf5Summary(demo_name, summary, attributes)
