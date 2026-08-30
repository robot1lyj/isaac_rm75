#!/usr/bin/env python3
"""Generate deterministic scripted RM75 source demonstrations.

The trajectory is deliberately small: actual object and EEF poses are read
after the reset-only settle phase, targets are converted with the registered
Mimic environment, and every target is applied by ``env.step``.  No state is
written during the trajectory.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import sys
import traceback

from isaacsim import SimulationApp


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"
DEFAULT_SCENE = ROOT / "outputs/gui_assembly/RM75_scout_curling_scene_v003.usd"
DEFAULT_DATASET = ROOT / "outputs/datasets/rm75_mimic/source_scripted.hdf5"
DEFAULT_MANIFEST = ROOT / "outputs/datasets/rm75_mimic/source_scripted.json"
DEFAULT_SCREENSHOTS = ROOT / "outputs/screenshots/rm75_mimic"
SCRIPT_VERSION = "rm75-scripted-grasp-v1"
DEFAULT_GRASP_ROTATION_OFFSET_RAD = (0.5, 0.0, 0.0)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=DEFAULT_SCENE)
    parser.add_argument("--output-file", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--manifest-file", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--screenshot-dir", type=Path, default=DEFAULT_SCREENSHOTS)
    parser.add_argument("--num-demos", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20260830)
    parser.add_argument("--attempt-limit", type=int, default=30)
    parser.add_argument("--settle-steps", type=int, default=60)
    parser.add_argument("--object-randomization", action="store_true")
    parser.add_argument(
        "--grasp-rotation-offset-rad",
        type=float,
        nargs=3,
        default=DEFAULT_GRASP_ROTATION_OFFSET_RAD,
        metavar=("ROLL", "PITCH", "YAW"),
    )
    parser.add_argument(
        "--same-seed",
        action="store_true",
        help="reuse the supplied seed for every demo (calibration only)",
    )
    parser.add_argument("--capture-pixels", action="store_true")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if args.num_demos < 1 or args.num_demos > 10:
        parser.error("--num-demos must be in [1, 10]")
    if args.attempt_limit < args.num_demos or args.attempt_limit > 30:
        parser.error("--attempt-limit must be in [num_demos, 30]")
    if args.settle_steps < 1:
        parser.error("--settle-steps must be positive")
    if args.output_file.exists():
        parser.error(f"refusing to overwrite dataset: {args.output_file}")
    if args.manifest_file.exists():
        parser.error(f"refusing to overwrite manifest: {args.manifest_file}")
    return args


ARGS = parse_args()
os.environ["RM75_CURLING_SCENE_USD"] = str(ARGS.scene.resolve())
APP = SimulationApp(
    {
        "headless": ARGS.headless or not bool(os.environ.get("DISPLAY")),
        "fast_shutdown": True,
        "width": 720,
        "height": 640,
    }
)


def reset_offset(index: int, *, randomized: bool) -> tuple[float, float, float]:
    """Return deterministic P4 offsets; Z, roll, and pitch remain untouched."""

    if not randomized:
        return 0.0, 0.0, 0.0
    samples = (
        (-0.010, -0.015, -math.radians(5.0)),
        (-0.010, 0.000, 0.0),
        (-0.010, 0.015, math.radians(5.0)),
        (0.000, -0.015, math.radians(5.0)),
        (0.000, 0.000, -math.radians(5.0)),
        (0.000, 0.015, 0.0),
        (0.010, -0.015, 0.0),
        (0.010, 0.000, math.radians(5.0)),
        (0.010, 0.015, -math.radians(5.0)),
        (-0.005, 0.0075, math.radians(2.5)),
    )
    return samples[index % len(samples)]


def scalar_metrics(term) -> dict[str, object]:
    metrics = {}
    for name, value in term.metrics().items():
        item = value[0].detach().cpu()
        if item.dtype.is_floating_point:
            metrics[name] = float(item)
        elif item.dtype == item.bool().dtype:
            metrics[name] = bool(item)
        else:
            metrics[name] = int(item)
    return metrics


def capture_cameras(env, output_dir: Path, stem: str) -> dict[str, object]:
    """Read and save real RGB arrays from the scene and wrist cameras."""

    import numpy as np
    from PIL import Image
    from isaacsim.sensors.camera import Camera

    cameras = {
        "scene": Camera(
            prim_path="/World/envs/env_0/Task/Sensors/scene_camera",
            name=f"rm75_{stem}_scene",
            resolution=(720, 640),
            frequency=20,
        ),
        "wrist": Camera(
            prim_path=(
                "/World/envs/env_0/Task/RM75Mount/RM75/link7/ee/ee_fb_405/"
                "camera_stand_d405/d405/wrist_cam/wrist_camera"
            ),
            name=f"rm75_{stem}_wrist",
            resolution=(225, 225),
            frequency=20,
        ),
    }
    for camera in cameras.values():
        camera.initialize()
    output_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] = {}
    # Camera.initialize() creates the render product lazily in Isaac Sim 5.1;
    # a rendered simulation step is required before get_rgba() is populated.
    for _ in range(4):
        env.sim.step(render=True)
    for name, camera in cameras.items():
        rgba = camera.get_rgba()
        if rgba is None:
            raise RuntimeError(f"camera returned no pixels: {camera.prim_path}")
        value = np.asarray(rgba)
        if value.dtype != np.uint8:
            value = np.clip(
                value * 255.0 if value.max() <= 1.0 else value, 0, 255
            ).astype(np.uint8)
        rgb = value[..., :3]
        expected = (640, 720, 3) if name == "scene" else (225, 225, 3)
        if rgb.shape != expected:
            raise RuntimeError(
                f"{name} pixels={rgb.shape}, expected={expected}"
            )
        if float(rgb.std()) < 1.0:
            raise RuntimeError(f"{name} image is effectively blank")
        path = output_dir / f"{stem}_{name}.png"
        Image.fromarray(rgb).save(path)
        result[name] = {
            "path": str(path),
            "shape": list(rgb.shape),
            "std": float(rgb.std()),
            "nonzero": int(np.count_nonzero(rgb)),
        }
        if name == "scene":
            global_path = output_dir / f"{stem}_global.png"
            Image.fromarray(rgb).save(global_path)
            result["global"] = {
                "path": str(global_path),
                "shape": list(rgb.shape),
                "std": float(rgb.std()),
                "nonzero": int(np.count_nonzero(rgb)),
                "source": "scene_camera_global_view",
            }
    return result


def main() -> int:
    if str(PACKAGE_ROOT) not in sys.path:
        sys.path.insert(0, str(PACKAGE_ROOT))

    import gymnasium as gym
    import torch

    from rm75_curling_mimic import (
        CONTRACT,
        ScriptedGraspConfig,
        ScriptedGraspPlan,
        derive_handle_eef_grasp,
    )
    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic.recorder import (
        Rm75CollectionRecorder,
        make_state_recorder_cfg,
    )
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        Rm75CurlingHandleGraspMimicEnvCfg,
        apply_scripted_source_ik_profile,
    )
    from rm75_curling_mimic.tasks.curling_handle_grasp.mdp import (
        BASE_FOOTPRINT_POS_IN_ENV,
    )

    cfg = Rm75CurlingHandleGraspMimicEnvCfg()
    cfg.scene.num_envs = 1
    cfg.sim.device = "cuda:0"
    cfg.terminations.time_out = None
    cfg.terminations.stone_below_ground = None
    # A scripted source must preserve its final state for the RecorderManager;
    # the same formal function is evaluated manually below and by annotation.
    cfg.terminations.success = None
    cfg.recorders = make_state_recorder_cfg(ARGS.output_file)
    apply_scripted_source_ik_profile(
        cfg, control_dt_s=1.0 / CONTRACT.physics_hz
    )
    env = gym.make(CONTRACT.env_id, cfg=cfg).unwrapped
    recorder = Rm75CollectionRecorder(env, ARGS.output_file, seed=ARGS.seed)
    term = env._rm75_grasp_quality_term
    script_config = ScriptedGraspConfig()
    demos: list[dict[str, object]] = []
    attempts = 0
    try:
        for demo_index in range(ARGS.num_demos):
            demo_seed = ARGS.seed if ARGS.same_seed else ARGS.seed + demo_index
            reset_sample = reset_offset(
                demo_index, randomized=ARGS.object_randomization
            )
            exported = False
            last_failure = "not attempted"
            while attempts < ARGS.attempt_limit and not exported:
                attempts += 1
                print(
                    "RM75_SCRIPTED_ATTEMPT "
                    + json.dumps(
                        {
                            "demo_index": demo_index,
                            "attempt": attempts,
                            "seed": demo_seed,
                            "reset_offset": reset_sample,
                        }
                    ),
                    flush=True,
                )
                env._rm75_reset_pose_sequence = [reset_sample]
                env._rm75_reset_pose_index = 0
                env.reset(seed=demo_seed)
                settle_action = torch.zeros(
                    (1, CONTRACT.action_dim), device=env.device
                )
                settle_action[:, -1] = script_config.open_gripper_action
                for _ in range(ARGS.settle_steps):
                    _, _, terminated, truncated, _ = env.step(settle_action)
                    if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                        last_failure = "termination during reset settle"
                        break
                else:
                    object_pose = env.get_object_poses()[CONTRACT.object_ref][0]
                    current_eef = env.get_robot_eef_pose(CONTRACT.eef_name)[0]
                    arm_action_term = env.action_manager.get_term("arm_action")
                    arm_action_term.reanchor_to_measured_pose(
                        current_eef.unsqueeze(0)
                    )
                    robot = env.scene["robot"]
                    finger_ids, _ = robot.find_bodies(
                        ["narrow3_Link", "wide3_Link"]
                    )
                    finger_ids = torch.as_tensor(
                        finger_ids, dtype=torch.long, device=env.device
                    )
                    base_position = env.scene.env_origins[0] + torch.tensor(
                        BASE_FOOTPRINT_POS_IN_ENV,
                        dtype=torch.float32,
                        device=env.device,
                    )
                    finger_midpoint = (
                        robot.data.body_pos_w[0, finger_ids].mean(dim=0)
                        - base_position
                    )
                    handle_eef_grasp = derive_handle_eef_grasp(
                        current_eef_pose=current_eef,
                        handle_pose=object_pose,
                        finger_midpoint_position=finger_midpoint,
                        rotation_offset_axis_angle=torch.tensor(
                            ARGS.grasp_rotation_offset_rad,
                            dtype=current_eef.dtype,
                            device=current_eef.device,
                        ),
                    )
                    plan = ScriptedGraspPlan(
                        current_eef_pose=current_eef,
                        handle_pose=object_pose,
                        handle_eef_grasp=handle_eef_grasp,
                        config=script_config,
                    )
                    print(
                        "RM75_SCRIPTED_PLAN "
                        + json.dumps(
                            {
                                "demo_index": demo_index,
                                "steps": plan.num_steps,
                                "phases": plan.phase_counts(),
                                "max_translation_step_m": plan.max_translation_step_m,
                                "max_rotation_step_rad": plan.max_rotation_step_rad,
                            },
                            sort_keys=True,
                        ),
                        flush=True,
                    )
                    recorder.seed = demo_seed
                    recorder.begin_episode()
                    success_seen = False
                    success_step = None
                    failure_phase = None
                    for step_index, target in enumerate(plan.targets):
                        action = env.target_eef_pose_to_action(
                            {CONTRACT.eef_name: target.pose},
                            {CONTRACT.eef_name: target.gripper_action},
                            {CONTRACT.eef_name: 0.0},
                            env_id=0,
                        )
                        if action.shape != (CONTRACT.action_dim,):
                            raise RuntimeError(
                                f"unexpected scripted action shape: {tuple(action.shape)}"
                            )
                        _, _, terminated, truncated, _ = env.step(action.unsqueeze(0))
                        if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                            failure_phase = target.phase.value
                            last_failure = f"termination in {failure_phase}"
                            break
                        metrics = term.metrics()
                        if step_index == 0 or (step_index + 1) % 25 == 0:
                            actual_eef = env.get_robot_eef_pose(CONTRACT.eef_name)[0]
                            arm_term = env.action_manager.get_term("arm_action")
                            arm_joint_pos = env.scene["robot"].data.joint_pos[
                                0, arm_term._joint_ids
                            ]
                            print(
                                "RM75_SCRIPTED_PROGRESS "
                                + json.dumps(
                                    {
                                        "demo_index": demo_index,
                                        "attempt": attempts,
                                        "step": step_index + 1,
                                        "phase": target.phase.value,
                                        "handle_distance_m": float(
                                            metrics["handle_distance_m"][0]
                                        ),
                                        "actual_eef_position": actual_eef[:3, 3]
                                        .detach()
                                        .cpu()
                                        .tolist(),
                                        "target_eef_position": target.pose[:3, 3]
                                        .detach()
                                        .cpu()
                                        .tolist(),
                                        "gripper_position": float(
                                            metrics["gripper_position"][0]
                                        ),
                                        "left_force_n": float(
                                            metrics["left_contact_force_n"][0]
                                        ),
                                        "right_force_n": float(
                                            metrics["right_contact_force_n"][0]
                                        ),
                                        "instantaneous": bool(
                                            metrics["instantaneous"][0]
                                        ),
                                        "success": bool(metrics["success"][0]),
                                        "joint_pos": arm_joint_pos.detach()
                                        .cpu()
                                        .tolist(),
                                        "joint_pos_des": arm_term.last_joint_pos_des[
                                            0
                                        ]
                                        .detach()
                                        .cpu()
                                        .tolist(),
                                        "joint_vel_des": arm_term.last_joint_vel_des[
                                            0
                                        ]
                                        .detach()
                                        .cpu()
                                        .tolist(),
                                        "rotation_priority": float(
                                            arm_term.last_rotation_priority[0]
                                        ),
                                    },
                                    sort_keys=True,
                                ),
                                flush=True,
                            )
                        if bool(torch.any(metrics["ground_collision"])) or bool(
                            torch.any(metrics["scout_collision"])
                        ):
                            failure_phase = target.phase.value
                            last_failure = f"forbidden collision in {failure_phase}"
                            break
                        if bool(torch.any(metrics["success"])):
                            success_seen = True
                            success_step = step_index
                    final_metrics = scalar_metrics(term)
                    print(
                        "RM75_SCRIPTED_FINAL "
                        + json.dumps(
                            {
                                "demo_index": demo_index,
                                "attempt": attempts,
                                "metrics": final_metrics,
                                "eef_position": env.get_robot_eef_pose(
                                    CONTRACT.eef_name
                                )[0, :3, 3]
                                .detach()
                                .cpu()
                                .tolist(),
                            },
                            sort_keys=True,
                        ),
                        flush=True,
                    )
                    if success_seen and bool(final_metrics.get("success", False)):
                        result = recorder.export_success()
                        pixel_info = {}
                        if ARGS.capture_pixels or demo_index == 0:
                            pixel_info = capture_cameras(
                                env,
                                ARGS.screenshot_dir,
                                f"source_demo_{demo_index}",
                            )
                        demos.append(
                            {
                                "demo": result.episode.demo_name,
                                "seed": demo_seed,
                                "attempt": attempts,
                                "reset_offset": {
                                    "x_m": reset_sample[0],
                                    "y_m": reset_sample[1],
                                    "yaw_rad": reset_sample[2],
                                },
                                "success_step": success_step,
                                "final_metrics": final_metrics,
                                "plan": plan.to_manifest(),
                                "pixels": pixel_info,
                            }
                        )
                        exported = True
                    else:
                        if not last_failure.startswith("forbidden") and failure_phase:
                            last_failure = (
                                f"formal success not reached; last phase={failure_phase}"
                            )
                        recorder.prepare_reset()
                if not exported and attempts >= ARGS.attempt_limit:
                    break
            if not exported:
                raise RuntimeError(
                    f"failed to export demo_{demo_index} after {attempts} attempts: "
                    f"{last_failure}"
                )

        manifest = {
            "schema_version": 1,
            "stage": "scripted_source",
            "script_version": SCRIPT_VERSION,
            "source_kind": "scripted",
            "provenance": "scripted_physical_success",
            "env_id": CONTRACT.env_id,
            "scene": str(ARGS.scene.resolve()),
            "dataset_file": str(ARGS.output_file.resolve()),
            "seed": ARGS.seed,
            "num_demos": len(demos),
            "attempts": attempts,
            "attempt_limit": ARGS.attempt_limit,
            "object_randomization": ARGS.object_randomization,
            "script_config": asdict(script_config),
            "demos": demos,
        }
        ARGS.manifest_file.parent.mkdir(parents=True, exist_ok=True)
        ARGS.manifest_file.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(
            "RM75_SCRIPTED_SOURCE_OK "
            + json.dumps(
                {
                    "dataset": str(ARGS.output_file),
                    "manifest": str(ARGS.manifest_file),
                    "demos": len(demos),
                    "attempts": attempts,
                    "scene": str(ARGS.scene),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 0
    finally:
        env.close()


try:
    raise SystemExit(main())
except BaseException:  # noqa: BLE001 - process-level failure boundary.
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
finally:
    APP.close()
