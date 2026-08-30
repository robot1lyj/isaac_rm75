#!/usr/bin/env python3
"""Replay one RM75 state-only source demo with Isaac Lab 2.3.2."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import traceback

from isaacsim import SimulationApp


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-file", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--episode", default="demo_0")
    parser.add_argument("--state-tolerance", type=float, default=0.01)
    parser.add_argument("--velocity-tolerance", type=float, default=0.02)
    args = parser.parse_args()
    if not args.dataset_file.is_file():
        parser.error(f"dataset does not exist: {args.dataset_file}")
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if args.state_tolerance <= 0.0 or args.velocity_tolerance <= 0.0:
        parser.error("replay tolerances must be positive")
    return args


ARGS = parse_args()
os.environ["RM75_CURLING_SCENE_USD"] = str(ARGS.scene.resolve())
APP = SimulationApp(
    {
        "headless": True,
        "disable_viewport_updates": True,
        "fast_shutdown": True,
    }
)


def compare_state(recorded, runtime, torch) -> tuple[float, dict[str, float]]:
    errors: dict[str, float] = {}
    for asset_type, assets in recorded.items():
        for asset_name, fields in assets.items():
            for field_name, expected in fields.items():
                actual = runtime[asset_type][asset_name][field_name]
                error = float(torch.max(torch.abs(expected - actual)))
                errors[f"{asset_type}/{asset_name}/{field_name}"] = error
    return max(errors.values(), default=0.0), errors


def main() -> int:
    if str(PACKAGE_ROOT) not in sys.path:
        sys.path.insert(0, str(PACKAGE_ROOT))

    import gymnasium as gym
    import torch
    from isaaclab.utils.datasets import HDF5DatasetFileHandler

    from rm75_curling_mimic import CONTRACT, validate_episode_hdf5
    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        Rm75CurlingHandleGraspMimicEnvCfg,
        apply_vr_velocity_ik_profile,
    )

    validated = validate_episode_hdf5(str(ARGS.dataset_file), ARGS.episode)
    dataset = HDF5DatasetFileHandler()
    dataset.open(str(ARGS.dataset_file))
    episode = dataset.load_episode(ARGS.episode, "cuda:0")
    if episode is None:
        raise RuntimeError(f"failed to load episode: {ARGS.episode}")

    cfg = Rm75CurlingHandleGraspMimicEnvCfg()
    cfg.scene.num_envs = 1
    cfg.sim.device = "cuda:0"
    cfg.env_name = CONTRACT.env_id
    cfg.recorders = {}
    cfg.terminations.time_out = None
    cfg.terminations.stone_below_ground = None
    cfg.terminations.success = None
    cfg.decimation = CONTRACT.decimation
    cfg.sim.render_interval = CONTRACT.decimation
    apply_vr_velocity_ik_profile(cfg, control_dt_s=1.0 / CONTRACT.physics_hz)
    env = gym.make(CONTRACT.env_id, cfg=cfg).unwrapped
    try:
        env.reset(seed=int(episode.seed))
        env.reset_to(
            episode.get_initial_state(),
            torch.tensor([0], dtype=torch.long, device=env.device),
            is_relative=True,
        )
        controller_state = episode.data.get("initial_controller_state")
        if controller_state is None:
            raise RuntimeError("dataset is missing initial_controller_state")
        env.action_manager.get_term("arm_action").set_controller_state(controller_state)
        max_state_error = 0.0
        max_velocity_error = 0.0
        max_errors_by_field: dict[str, float] = {}
        replayed_steps = 0
        while True:
            action = episode.get_next_action()
            if action is None:
                break
            _, _, terminated, truncated, _ = env.step(action.unsqueeze(0))
            if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                raise RuntimeError(f"environment terminated at replay step {replayed_steps}")
            recorded_state = episode.get_next_state()
            if recorded_state is None:
                raise RuntimeError(f"dataset state missing at replay step {replayed_steps}")
            _, field_errors = compare_state(
                recorded_state, env.scene.get_state(is_relative=True), torch
            )
            max_state_error = max(
                max_state_error,
                max(
                    (
                        value
                        for name, value in field_errors.items()
                        if not name.endswith("velocity")
                    ),
                    default=0.0,
                ),
            )
            max_velocity_error = max(
                max_velocity_error,
                max(
                    (
                        value
                        for name, value in field_errors.items()
                        if name.endswith("velocity")
                    ),
                    default=0.0,
                ),
            )
            for name, value in field_errors.items():
                max_errors_by_field[name] = max(max_errors_by_field.get(name, 0.0), value)
            replayed_steps += 1

        if replayed_steps != validated.data.num_samples:
            raise RuntimeError(
                f"replayed {replayed_steps} steps, expected {validated.data.num_samples}"
            )
        if max_state_error > ARGS.state_tolerance:
            raise RuntimeError(
                f"replay state error {max_state_error:.9g} exceeds "
                f"{ARGS.state_tolerance:.9g}: "
                f"{json.dumps(max_errors_by_field, sort_keys=True)}"
            )
        if max_velocity_error > ARGS.velocity_tolerance:
            raise RuntimeError(
                f"replay velocity error {max_velocity_error:.9g} exceeds "
                f"{ARGS.velocity_tolerance:.9g}: "
                f"{json.dumps(max_errors_by_field, sort_keys=True)}"
            )
        result = {
            "dataset": str(ARGS.dataset_file),
            "episode": ARGS.episode,
            "steps": replayed_steps,
            "physics_hz": CONTRACT.physics_hz,
            "action_hz": CONTRACT.action_hz,
            "decimation": CONTRACT.decimation,
            "max_state_error": max_state_error,
            "max_velocity_error": max_velocity_error,
            "state_tolerance": ARGS.state_tolerance,
            "velocity_tolerance": ARGS.velocity_tolerance,
        }
        print("RM75_COLLECTION_REPLAY_OK " + json.dumps(result, sort_keys=True), flush=True)
        return 0
    finally:
        env.close()
        dataset.close()


try:
    _exit_code = main()
except BaseException:  # noqa: BLE001 - process-level failure boundary.
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
if _exit_code:
    os._exit(_exit_code)
APP.close()
