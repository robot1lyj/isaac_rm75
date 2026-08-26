#!/usr/bin/env python3
"""Instantiate the registered RM75 Mimic manager environment and step it."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from isaacsim import SimulationApp


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--resets", type=int, default=100)
    parser.add_argument("--steps", type=int, default=2)
    return parser.parse_args()


ARGS = _args()
if not ARGS.scene.is_file():
    raise FileNotFoundError(ARGS.scene)
if ARGS.resets < 1 or ARGS.steps < 1:
    raise ValueError("--resets and --steps must be positive")

os.environ["RM75_CURLING_SCENE_USD"] = str(ARGS.scene.resolve())
APP = SimulationApp({"headless": True, "disable_viewport_updates": True})


def main() -> int:
    import gymnasium as gym
    import torch

    root = Path(__file__).resolve().parents[1]
    package_root = root / "source/rm75_curling_mimic"
    if str(package_root) not in sys.path:
        sys.path.insert(0, str(package_root))

    from rm75_curling_mimic import CONTRACT
    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        Rm75CurlingHandleGraspMimicEnvCfg,
    )

    spec = gym.spec(CONTRACT.env_id)
    if "Rm75CurlingHandleGraspMimicEnv" not in str(spec.entry_point):
        raise RuntimeError(f"unexpected Gym entry point: {spec.entry_point}")

    cfg = Rm75CurlingHandleGraspMimicEnvCfg()
    cfg.scene.num_envs = 1
    cfg.sim.device = "cuda:0"
    env = gym.make(CONTRACT.env_id, cfg=cfg).unwrapped
    try:
        observation, _ = env.reset(seed=20260826)
        robot = env.scene["robot"]
        reset_reference = {
            "eef_pos": observation["policy"]["eef_pos"].clone(),
            "handle_pose": observation["datagen_info"]["curling_handle_pose"].clone(),
            "joint_pos": robot.data.joint_pos.clone(),
        }
        reset_max_error = {name: 0.0 for name in reset_reference}
        for _ in range(1, ARGS.resets):
            observation, _ = env.reset(seed=20260826)
            current = {
                "eef_pos": observation["policy"]["eef_pos"],
                "handle_pose": observation["datagen_info"]["curling_handle_pose"],
                "joint_pos": robot.data.joint_pos,
            }
            for name, reference in reset_reference.items():
                reset_max_error[name] = max(
                    reset_max_error[name],
                    float(torch.max(torch.abs(current[name] - reference))),
                )

        action = torch.zeros((1, CONTRACT.action_dim), device=env.device)
        action[:, -1] = 1.0  # positive is the official binary "open" command
        for _ in range(ARGS.steps):
            observation, _, _, _, _ = env.step(action)

        expected = {
            "policy": {"eef_pos": (1, 3), "eef_quat": (1, 4)},
            "datagen_info": {"curling_handle_pose": (1, 7)},
            "subtask_terms": {"grasp_handle": (1,)},
        }
        for group, terms in expected.items():
            if group not in observation:
                raise RuntimeError(f"missing observation group: {group}")
            for name, shape in terms.items():
                value = observation[group].get(name)
                if value is None or tuple(value.shape) != shape:
                    actual = None if value is None else tuple(value.shape)
                    raise RuntimeError(
                        f"bad observation {group}/{name}: {actual}, expected {shape}"
                    )
                if not bool(torch.all(torch.isfinite(value))):
                    raise RuntimeError(f"non-finite observation {group}/{name}")

        if env.action_manager.total_action_dim != CONTRACT.action_dim:
            raise RuntimeError(
                f"action dim={env.action_manager.total_action_dim}, "
                f"expected={CONTRACT.action_dim}"
            )
        expected_arm_joints = [f"joint{index}" for index in range(1, 8)]
        if list(robot.joint_names[:7]) != expected_arm_joints:
            raise RuntimeError(f"unexpected arm joint order: {robot.joint_names}")
        if len(robot.joint_names) != 15 or "gripper_joint" not in robot.joint_names:
            raise RuntimeError(f"unexpected combined articulation: {robot.joint_names}")
        gripper_ids, _ = robot.find_joints("gripper_joint")
        gripper_position = float(robot.data.joint_pos[0, gripper_ids[0]])
        if gripper_position < 0.75:
            raise RuntimeError(
                f"work_ready reset did not open the gripper: {gripper_position}"
            )
        eef_pose = env.get_robot_eef_pose(CONTRACT.eef_name)
        object_pose = env.get_object_poses()[CONTRACT.object_ref]
        subtask_signal = env.get_subtask_term_signals()[CONTRACT.subtask_name]
        if tuple(eef_pose.shape) != (1, 4, 4):
            raise RuntimeError(f"unexpected EEF pose shape: {tuple(eef_pose.shape)}")
        if tuple(object_pose.shape) != (1, 4, 4):
            raise RuntimeError(f"unexpected object pose shape: {tuple(object_pose.shape)}")
        if tuple(subtask_signal.shape) != (1,):
            raise RuntimeError(
                f"unexpected subtask signal shape: {tuple(subtask_signal.shape)}"
            )
        if bool(subtask_signal[0]):
            raise RuntimeError("non-contact reset state unexpectedly reports success")

        contact_forces = {}
        for sensor_name in ("left_finger_contact", "right_finger_contact"):
            force_matrix = env.scene[sensor_name].data.force_matrix_w
            if force_matrix is None:
                raise RuntimeError(f"filtered contact matrix unavailable: {sensor_name}")
            if force_matrix.shape[0] != 1 or force_matrix.shape[-1] != 3:
                raise RuntimeError(
                    f"unexpected filtered contact shape for {sensor_name}: "
                    f"{tuple(force_matrix.shape)}"
                )
            contact_forces[sensor_name] = {
                "shape": list(force_matrix.shape),
                "max_norm_n": float(
                    torch.linalg.vector_norm(force_matrix, dim=-1).amax()
                ),
            }

        result = {
            "env_id": CONTRACT.env_id,
            "action_dim": env.action_manager.total_action_dim,
            "num_envs": env.num_envs,
            "physics_hz": CONTRACT.physics_hz,
            "action_hz": CONTRACT.action_hz,
            "resets": ARGS.resets,
            "reset_max_error": reset_max_error,
            "steps": ARGS.steps,
            "joint_count": len(robot.joint_names),
            "gripper_position": gripper_position,
            "eef_pos": observation["policy"]["eef_pos"][0].tolist(),
            "handle_pos": observation["datagen_info"]["curling_handle_pose"][0, :3].tolist(),
            "contact_signal": "finger_filtered_10_step",
            "contact_forces": contact_forces,
        }
        print("RM75_MANAGER_MIMIC_ENV_OK", json.dumps(result, sort_keys=True), flush=True)
        return 0
    finally:
        env.close()


try:
    raise SystemExit(main())
finally:
    APP.close()
