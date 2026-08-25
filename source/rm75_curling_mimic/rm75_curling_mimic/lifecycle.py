"""Framework-light reset/step lifecycle shared by the S4 environment.

Isaac Lab owns the concrete scene and managers.  This module freezes the part
that must remain identical in unit tests, the direct Isaac preflight, and the
future ``ManagerBasedRLMimicEnv`` integration: one action is applied once,
then exactly ``decimation`` physics steps run before one observation is read.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import torch

from .contract import CONTRACT, CurlingMimicContract


Observation = dict[str, dict[str, torch.Tensor]]


def _tensor(
    value: Any,
    *,
    shape: tuple[int, ...],
    name: str,
    dtype: torch.dtype,
) -> torch.Tensor:
    tensor = torch.as_tensor(value, dtype=dtype)
    if tuple(tensor.shape) != shape:
        raise ValueError(f"{name} must have shape {shape}, got {tuple(tensor.shape)}")
    if dtype != torch.bool and not bool(torch.all(torch.isfinite(tensor))):
        raise ValueError(f"{name} must be finite")
    return tensor


def validate_observation(
    observation: Mapping[str, Mapping[str, Any]], *, num_envs: int = 1
) -> Observation:
    """Validate and detach the four observations required by Mimic."""

    if num_envs < 1:
        raise ValueError("num_envs must be positive")
    try:
        eef_pos_value = observation["policy"]["eef_pos"]
        eef_quat_value = observation["policy"]["eef_quat"]
        handle_pose_value = observation["datagen_info"]["curling_handle_pose"]
        grasp_value = observation["subtask_terms"][CONTRACT.subtask_name]
    except KeyError as exc:
        raise ValueError(f"missing required observation key: {exc}") from exc

    eef_pos = _tensor(
        eef_pos_value,
        shape=(num_envs, 3),
        name="policy/eef_pos",
        dtype=torch.float32,
    )
    eef_quat = _tensor(
        eef_quat_value,
        shape=(num_envs, 4),
        name="policy/eef_quat",
        dtype=torch.float32,
    )
    handle_pose = _tensor(
        handle_pose_value,
        shape=(num_envs, 7),
        name="datagen_info/curling_handle_pose",
        dtype=torch.float32,
    )
    grasp = _tensor(
        grasp_value,
        shape=(num_envs,),
        name=f"subtask_terms/{CONTRACT.subtask_name}",
        dtype=torch.bool,
    )
    for name, quaternion in (
        ("policy/eef_quat", eef_quat),
        ("datagen_info/curling_handle_pose quaternion", handle_pose[:, 3:7]),
    ):
        norms = torch.linalg.vector_norm(quaternion, dim=-1)
        if not bool(torch.allclose(norms, torch.ones_like(norms), atol=1.0e-3)):
            raise ValueError(f"{name} must be normalized wxyz")

    return {
        "policy": {
            "eef_pos": eef_pos.detach().clone(),
            "eef_quat": eef_quat.detach().clone(),
        },
        "datagen_info": {
            "curling_handle_pose": handle_pose.detach().clone(),
        },
        "subtask_terms": {
            CONTRACT.subtask_name: grasp.detach().clone(),
        },
    }


class SynchronizedSingleEnvLifecycle:
    """Coordinate deterministic reset and synchronized single-environment steps."""

    def __init__(
        self,
        *,
        reset_scene: Callable[[int], None],
        apply_action: Callable[[torch.Tensor], None],
        physics_step: Callable[[], None],
        observe: Callable[[], Mapping[str, Mapping[str, Any]]],
        contract: CurlingMimicContract = CONTRACT,
    ) -> None:
        if contract.physics_hz <= 0 or contract.action_hz <= 0:
            raise ValueError("physics_hz and action_hz must be positive")
        if contract.physics_hz != contract.action_hz * contract.decimation:
            raise ValueError("physics_hz must equal action_hz * decimation")
        self.contract = contract
        self._reset_scene = reset_scene
        self._apply_action = apply_action
        self._physics_step = physics_step
        self._observe = observe
        self.total_resets = 0
        self.total_action_steps = 0
        self.total_physics_steps = 0
        self.action_steps = 0
        self.physics_steps = 0
        self.last_seed: int | None = None
        self._ready = False

    @property
    def physics_dt(self) -> float:
        return 1.0 / self.contract.physics_hz

    @property
    def step_dt(self) -> float:
        return 1.0 / self.contract.action_hz

    def reset(self, *, seed: int) -> tuple[Observation, dict[str, int]]:
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("seed must be a non-negative integer")
        self._reset_scene(seed)
        observation = validate_observation(self._observe(), num_envs=1)
        self.total_resets += 1
        self.action_steps = 0
        self.physics_steps = 0
        self.last_seed = seed
        self._ready = True
        return observation, {"seed": seed, "reset_index": self.total_resets}

    def step(self, action: Any) -> Observation:
        if not self._ready:
            raise RuntimeError("reset must be called before step")
        command = torch.as_tensor(action, dtype=torch.float32)
        expected_shape = (1, self.contract.action_dim)
        if tuple(command.shape) != expected_shape:
            raise ValueError(
                f"action must have shape {expected_shape}, got {tuple(command.shape)}"
            )
        if not bool(torch.all(torch.isfinite(command))):
            raise ValueError("action must be finite")
        self._apply_action(command.detach().clone())
        for _ in range(self.contract.decimation):
            self._physics_step()
            self.physics_steps += 1
            self.total_physics_steps += 1
        self.action_steps += 1
        self.total_action_steps += 1
        return validate_observation(self._observe(), num_envs=1)
