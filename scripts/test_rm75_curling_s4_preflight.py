#!/usr/bin/env python3
"""Run deterministic reset/step/observation preflight on the v003 PhysX scene.

This is deliberately not a substitute for an installed Isaac Lab 2.3.2
``ManagerBasedRLMimicEnv``.  It proves that the exact v003 articulation and
curling stone can support the lifecycle that the future manager config wraps.
Only a zero delta pose action is accepted because this gate does not duplicate
the project's Mink/Isaac Lab differential IK implementation.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np
import torch

from isaacsim import SimulationApp


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--resets", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20260825)
    parser.add_argument("--warmup-frames", type=int, default=30)
    parser.add_argument("--settle-frames", type=int, default=3)
    return parser


ARGS = _parser().parse_args()
APP = SimulationApp({"headless": True, "disable_viewport_updates": True})

from isaacsim.core.api import World  # noqa: E402
from isaacsim.core.prims import Articulation, RigidPrim, XFormPrim  # noqa: E402
from isaacsim.core.utils.stage import open_stage  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import SynchronizedSingleEnvLifecycle  # noqa: E402


ARM_PATH = "/World/RM75Mount/RM75"
STONE_PATH = "/World/CurlingStonePlacement/Stone"
EEF_PATH = f"{ARM_PATH}/OmniPicker_physics_ready/gripper_base"
HANDLE_PATH = f"{STONE_PATH}/Collisions/HandleBar"


def _numpy(value) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.asarray(value, dtype=np.float64)


def main() -> int:
    if not ARGS.scene.is_file():
        raise FileNotFoundError(ARGS.scene)
    if ARGS.resets < 1 or ARGS.warmup_frames < 1 or ARGS.settle_frames < 1:
        raise ValueError("resets, warmup-frames, and settle-frames must be positive")
    if not open_stage(str(ARGS.scene.resolve())):
        raise RuntimeError(f"failed to open v003 stage: {ARGS.scene}")

    world = World(
        stage_units_in_meters=1.0,
        physics_dt=1.0 / 60.0,
        rendering_dt=1.0 / 20.0,
    )
    arm = world.scene.add(
        Articulation(prim_paths_expr=ARM_PATH, name="s4_preflight_arm")
    )
    stone = world.scene.add(
        RigidPrim(prim_paths_expr=STONE_PATH, name="s4_preflight_stone")
    )
    eef = world.scene.add(
        XFormPrim(prim_paths_expr=EEF_PATH, name="s4_preflight_eef")
    )
    handle = world.scene.add(
        XFormPrim(prim_paths_expr=HANDLE_PATH, name="s4_preflight_handle")
    )
    # A single reset initializes all tensor views against the same simulation
    # view.  Initializing each view separately invalidates earlier handles.
    world.reset()
    world.play()
    for _ in range(ARGS.warmup_frames):
        world.step(render=False)

    dof_names = list(arm.dof_names)
    if len(dof_names) != 15 or dof_names[:7] != [f"joint{i}" for i in range(1, 8)]:
        raise RuntimeError(f"unexpected v003 articulation DOFs: {dof_names}")
    baseline_joints = _numpy(arm.get_joint_positions()).copy()
    baseline_stone_pos, baseline_stone_quat = stone.get_world_poses(usd=False)
    baseline_stone_pos = _numpy(baseline_stone_pos).copy()
    baseline_stone_quat = _numpy(baseline_stone_quat).copy()
    zeros_joints = np.zeros_like(baseline_joints)
    zeros_spatial = np.zeros((1, 3), dtype=np.float32)

    def reset_scene(seed: int) -> None:
        np.random.default_rng(seed)  # freeze the future reset randomization entry
        arm.set_joint_positions(baseline_joints)
        arm.set_joint_velocities(zeros_joints)
        arm.set_joint_position_targets(baseline_joints)
        stone.set_world_poses(
            positions=baseline_stone_pos,
            orientations=baseline_stone_quat,
            usd=False,
        )
        stone.set_linear_velocities(zeros_spatial)
        stone.set_angular_velocities(zeros_spatial)
        for _ in range(ARGS.settle_frames):
            world.step(render=False)

    def apply_action(action: torch.Tensor) -> None:
        if not bool(torch.allclose(action, torch.zeros_like(action))):
            raise ValueError("S4 preflight accepts only a zero delta-pose action")
        arm.set_joint_position_targets(baseline_joints)

    def physics_step() -> None:
        world.step(render=False)

    def observe():
        eef_pos, eef_quat = eef.get_world_poses(usd=False)
        handle_pos, handle_quat = handle.get_world_poses(usd=False)
        eef_pos = torch.as_tensor(_numpy(eef_pos), dtype=torch.float32)
        eef_quat = torch.as_tensor(_numpy(eef_quat), dtype=torch.float32)
        handle_pose = torch.as_tensor(
            np.concatenate((_numpy(handle_pos), _numpy(handle_quat)), axis=-1),
            dtype=torch.float32,
        )
        return {
            "policy": {"eef_pos": eef_pos, "eef_quat": eef_quat},
            "datagen_info": {"curling_handle_pose": handle_pose},
            "subtask_terms": {"grasp_handle": torch.tensor([False])},
        }

    lifecycle = SynchronizedSingleEnvLifecycle(
        reset_scene=reset_scene,
        apply_action=apply_action,
        physics_step=physics_step,
        observe=observe,
    )
    reference = None
    max_eef_error = 0.0
    max_handle_error = 0.0
    max_joint_error = 0.0
    max_stone_error = 0.0
    zero_action = torch.zeros((1, 7), dtype=torch.float32)
    for _ in range(ARGS.resets):
        reset_observation, _ = lifecycle.reset(seed=ARGS.seed)
        observation = lifecycle.step(zero_action)
        current_vector = torch.cat(
            (
                observation["policy"]["eef_pos"].reshape(-1),
                observation["policy"]["eef_quat"].reshape(-1),
                observation["datagen_info"]["curling_handle_pose"].reshape(-1),
            )
        )
        if reference is None:
            reference = current_vector.clone()
        else:
            max_eef_error = max(
                max_eef_error,
                float(torch.max(torch.abs(current_vector[:7] - reference[:7]))),
            )
            max_handle_error = max(
                max_handle_error,
                float(torch.max(torch.abs(current_vector[7:] - reference[7:]))),
            )
        current_joints = _numpy(arm.get_joint_positions())
        stone_pos, _ = stone.get_world_poses(usd=False)
        max_joint_error = max(
            max_joint_error, float(np.max(np.abs(current_joints - baseline_joints)))
        )
        max_stone_error = max(
            max_stone_error,
            float(np.max(np.abs(_numpy(stone_pos) - baseline_stone_pos))),
        )
        if bool(reset_observation["subtask_terms"]["grasp_handle"][0]):
            raise RuntimeError("work_ready reset must not start in task success")

    if max_eef_error > 1.0e-3 or max_handle_error > 1.0e-4:
        raise RuntimeError(
            f"non-deterministic observation: eef={max_eef_error}, handle={max_handle_error}"
        )
    if max_joint_error > 1.0e-2 or max_stone_error > 1.0e-4:
        raise RuntimeError(
            f"reset drift: joints={max_joint_error}, stone={max_stone_error}"
        )
    expected_action_steps = ARGS.resets
    expected_physics_steps = ARGS.resets * lifecycle.contract.decimation
    if lifecycle.total_action_steps != expected_action_steps:
        raise RuntimeError(
            f"total action steps={lifecycle.total_action_steps}, expected={expected_action_steps}"
        )
    if lifecycle.total_physics_steps != expected_physics_steps:
        raise RuntimeError(
            f"total physics steps={lifecycle.total_physics_steps}, expected={expected_physics_steps}"
        )
    print(
        "RM75_S4_PREFLIGHT_OK "
        f"resets={lifecycle.total_resets} seed={ARGS.seed} "
        f"actions={lifecycle.total_action_steps} "
        f"physics_steps={lifecycle.total_physics_steps} "
        f"action_hz={lifecycle.contract.action_hz} "
        f"physics_hz={lifecycle.contract.physics_hz} "
        f"decimation={lifecycle.contract.decimation} "
        f"eef_max_error={max_eef_error:.8f} "
        f"handle_max_error={max_handle_error:.8f} "
        f"joint_max_error={max_joint_error:.8f} "
        f"stone_max_error={max_stone_error:.8f}",
        flush=True,
    )
    return 0


try:
    raise SystemExit(main())
finally:
    APP.close()
