#!/usr/bin/env python3
"""Replay RM75 Mimic episodes through Isaac Lab and the physical gates.

The strict source gate compares recorded state/velocity; generated Mimic
replays may opt into the explicit formal physical-success gate only when they
start from reset, preserve the reset object state, and re-encode target poses.
Rendering and MP4 capture are evidence-only side effects and never add a
physics step or change the success decision.
"""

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
    parser.add_argument("--manifest-file", type=Path)
    parser.add_argument("--result-file", type=Path)
    parser.add_argument("--screenshot-dir", type=Path)
    parser.add_argument(
        "--video-file",
        type=Path,
        help="optionally record one replayed demo as a local MP4",
    )
    parser.add_argument(
        "--video-camera",
        choices=("scene", "wrist"),
        default="scene",
        help="camera stream written by --video-file",
    )
    parser.add_argument(
        "--video-fps",
        type=float,
        default=10.0,
        help="output video frame rate (physics remains at 60 Hz)",
    )
    parser.add_argument(
        "--demo-name",
        help="replay only one named demo from a multi-demo HDF5 (for isolated runs)",
    )
    parser.add_argument("--state-tolerance", type=float, default=0.01)
    parser.add_argument("--velocity-tolerance", type=float, default=0.02)
    parser.add_argument(
        "--warmup-settle-steps",
        type=int,
        default=None,
        help="reset-time physics warmup before restoring the recorded state",
    )
    parser.add_argument(
        "--replay-from-reset",
        action="store_true",
        help="replay from the deterministic reset/settle state instead of reset_to",
    )
    parser.add_argument(
        "--preserve-reset-object-state",
        action="store_true",
        help=(
            "keep the object pose produced by the reset/settle physics path; "
            "useful for generated episodes whose contact cache is part of the reset state"
        ),
    )
    parser.add_argument(
        "--restore-recorded-reset-state",
        action="store_true",
        help=(
            "restore the complete recorded initial state at the reset boundary "
            "before the first action; this remains outside the episode trajectory"
        ),
    )
    parser.add_argument(
        "--physical-success-only",
        action="store_true",
        help=(
            "for generated Mimic trajectories, require the formal physical "
            "success gate while reporting but not enforcing exact state replay"
        ),
    )
    parser.add_argument(
        "--record-failure",
        action="store_true",
        help=(
            "write a one-demo failure report and exit successfully when the "
            "formal physical gate is false; intended for fixed-size samples"
        ),
    )
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument(
        "--reencode-targets",
        action="store_true",
        help="re-encode stored absolute EEF targets from the live observation",
    )
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    if not args.dataset_file.is_file():
        parser.error(f"dataset does not exist: {args.dataset_file}")
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if args.manifest_file is not None and not args.manifest_file.is_file():
        parser.error(f"manifest does not exist: {args.manifest_file}")
    if args.result_file is None:
        args.result_file = args.dataset_file.with_suffix(".replay.json")
    if args.result_file.exists():
        parser.error(f"refusing to overwrite result file: {args.result_file}")
    if args.state_tolerance <= 0.0 or args.velocity_tolerance <= 0.0:
        parser.error("replay tolerances must be positive")
    if args.warmup_settle_steps is not None and args.warmup_settle_steps < 0:
        parser.error("--warmup-settle-steps must be non-negative")
    if args.record_failure and not args.physical_success_only:
        parser.error("--record-failure requires --physical-success-only")
    if args.video_file is not None:
        if args.demo_name is None:
            parser.error("--video-file requires --demo-name")
        if args.video_file.suffix.lower() != ".mp4":
            parser.error("--video-file must use the .mp4 suffix")
        if args.video_file.exists():
            parser.error(f"refusing to overwrite video: {args.video_file}")
        if not 0.0 < args.video_fps <= 60.0:
            parser.error("--video-fps must be in (0, 60]")
    if args.screenshot_dir is not None:
        for name in ("demo_0_scene.png", "demo_0_global.png", "demo_0_wrist.png"):
            if (args.screenshot_dir / name).exists():
                parser.error(
                    f"refusing to overwrite screenshot: {args.screenshot_dir / name}"
                )
    os.environ["RM75_CURLING_SCENE_USD"] = str(args.scene.resolve())
    return args


ARGS = parse_args()
APP = SimulationApp(
    {
        "headless": ARGS.headless or not bool(os.environ.get("DISPLAY")),
        "fast_shutdown": True,
        "width": 720,
        "height": 640,
    }
)


def compare_state(recorded, runtime, torch) -> tuple[float, float, dict[str, float]]:
    state_error = 0.0
    velocity_error = 0.0
    errors: dict[str, float] = {}
    for asset_type, assets in recorded.items():
        for asset_name, fields in assets.items():
            for field_name, expected in fields.items():
                actual = runtime[asset_type][asset_name][field_name]
                error = float(torch.max(torch.abs(expected - actual)))
                name = f"{asset_type}/{asset_name}/{field_name}"
                errors[name] = error
                if field_name.endswith("velocity"):
                    velocity_error = max(velocity_error, error)
                else:
                    state_error = max(state_error, error)
    return state_error, velocity_error, errors


def _reset_offset(value: object) -> tuple[float, float, float]:
    if not isinstance(value, dict):
        raise ValueError(f"reset offset must be an object, got {type(value).__name__}")
    return (
        float(value.get("x_m", 0.0)),
        float(value.get("y_m", 0.0)),
        float(value.get("yaw_rad", 0.0)),
    )


def load_reset_offsets(path: Path | None) -> dict[str, tuple[float, float, float]]:
    """Load reset offsets keyed by episode name.

    A multi-demo replay may select one episode with ``--demo-name``.  Mapping
    by the selected episode name is important here: using the selected list's
    local index would incorrectly apply ``demo_0``'s reset to every isolated
    replay.
    """

    if path is None:
        return {}
    metadata = json.loads(path.read_text(encoding="utf-8"))
    result: dict[str, tuple[float, float, float]] = {}
    demos = metadata.get("demos", [])
    if isinstance(demos, list):
        for index, demo in enumerate(demos):
            if isinstance(demo, dict) and isinstance(
                demo.get("reset_offset"), dict
            ):
                name = str(demo.get("demo", f"demo_{index}"))
                result[name] = _reset_offset(demo["reset_offset"])
    values = metadata.get("reset_object_offsets")
    if isinstance(values, list):
        for index, value in enumerate(values):
            name = f"demo_{index}"
            result.setdefault(name, _reset_offset(value))
    return result


def load_manifest(path: Path | None) -> dict[str, object]:
    if path is None:
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_target_eef_poses(episode, eef_name: str):
    """Load either the project source target stream or Mimic's canonical stream."""

    target_poses = episode.data.get("target_eef_pose")
    if target_poses is not None:
        return target_poses
    observations = episode.data.get("obs")
    if not isinstance(observations, dict):
        return None
    datagen_info = observations.get("datagen_info")
    if not isinstance(datagen_info, dict):
        return None
    canonical_targets = datagen_info.get("target_eef_pose")
    if not isinstance(canonical_targets, dict):
        return None
    return canonical_targets.get(eef_name)


CAMERA_SPECS = {
    "scene": {
        "prim_path": "/World/envs/env_0/Task/Sensors/scene_camera",
        "resolution": (720, 640),
    },
    "wrist": {
        "prim_path": (
            "/World/envs/env_0/Task/RM75Mount/RM75/link7/ee/ee_fb_405/"
            "camera_stand_d405/d405/wrist_cam/wrist_camera"
        ),
        "resolution": (225, 225),
    },
}


def _camera_rgb(camera, name: str, *, allow_empty: bool = False):
    import numpy as np

    rgba = camera.get_rgba()
    if rgba is None:
        if allow_empty:
            return None
        raise RuntimeError(f"camera returned no pixels: {camera.prim_path}")
    value = np.asarray(rgba)
    if value.size == 0:
        if allow_empty:
            return None
        raise RuntimeError(f"camera returned an empty frame: {camera.prim_path}")
    if value.dtype != np.uint8:
        value = np.clip(
            value * 255.0 if value.max() <= 1.0 else value, 0, 255
        ).astype(np.uint8)
    rgb = value[..., :3]
    width, height = CAMERA_SPECS[name]["resolution"]
    expected = (height, width, 3)
    if rgb.shape != expected:
        raise RuntimeError(f"{name} pixels={rgb.shape}, expected={expected}")
    if float(rgb.std()) < 1.0:
        raise RuntimeError(f"{name} image is effectively blank")
    return rgb


class ReplayVideoWriter:
    """Capture rendered camera frames without adding physics steps."""

    def __init__(self, path: Path, camera_name: str, requested_fps: float):
        import cv2
        from isaacsim.sensors.camera import Camera

        self._cv2 = cv2
        self.path = path
        self.camera_name = camera_name
        self.frame_interval = max(1, round(60.0 / requested_fps))
        self.fps = 60.0 / self.frame_interval
        spec = CAMERA_SPECS[camera_name]
        self.camera = Camera(
            prim_path=spec["prim_path"],
            name=f"rm75_mimic_video_{camera_name}",
            resolution=spec["resolution"],
            frequency=60,
        )
        self.camera.initialize()
        path.parent.mkdir(parents=True, exist_ok=True)
        writer = cv2.VideoWriter(
            str(path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            self.fps,
            spec["resolution"],
        )
        if not writer.isOpened():
            raise RuntimeError(f"failed to open MP4 writer: {path}")
        self._writer = writer
        self.frames = 0

    def capture(self, step: int, sim) -> None:
        if step % self.frame_interval:
            return
        rgb = None
        for _ in range(4):
            # Camera rendering refreshes Hydra/RTX only; unlike sim.step(), it
            # does not advance PhysX or insert an unrecorded trajectory step.
            sim.render()
            rgb = _camera_rgb(self.camera, self.camera_name, allow_empty=True)
            if rgb is not None:
                break
        if rgb is None:
            return
        self._writer.write(self._cv2.cvtColor(rgb, self._cv2.COLOR_RGB2BGR))
        self.frames += 1

    def close(self) -> dict[str, object]:
        self.abort()
        if self.frames < 2 or not self.path.is_file():
            raise RuntimeError(
                f"video capture produced too few frames: {self.frames}"
            )
        return {
            "path": str(self.path),
            "camera": self.camera_name,
            "frames": self.frames,
            "fps": self.fps,
            "duration_s": self.frames / self.fps,
        }

    def abort(self) -> None:
        if self._writer is not None:
            self._writer.release()
            self._writer = None


def capture_cameras(env, output_dir: Path, torch) -> dict[str, object]:
    import numpy as np
    from PIL import Image
    from isaacsim.sensors.camera import Camera

    cameras = {
        name: Camera(
            prim_path=spec["prim_path"],
            name=f"rm75_mimic_replay_{name}",
            resolution=spec["resolution"],
            frequency=20,
        )
        for name, spec in CAMERA_SPECS.items()
    }
    for camera in cameras.values():
        camera.initialize()
    output_dir.mkdir(parents=True, exist_ok=True)
    for _ in range(4):
        env.sim.step(render=True)
    result: dict[str, object] = {}
    for name, camera in cameras.items():
        rgb = None
        last_error: BaseException | None = None
        for _ in range(8):
            try:
                # Replicator annotators can need an extra render-only refresh
                # after a headless camera is initialized.  Keep retrying
                # without advancing PhysX so pixel evidence never changes the
                # replay trajectory.
                env.sim.render()
                rgb = _camera_rgb(camera, name)
                break
            except (RuntimeError, TypeError) as exc:
                last_error = exc
        if rgb is None:
            if last_error is not None:
                raise last_error
            raise RuntimeError(f"camera returned no pixels: {name}")
        path = output_dir / f"demo_0_{name}.png"
        Image.fromarray(rgb).save(path)
        result[name] = {
            "path": str(path),
            "shape": list(rgb.shape),
            "std": float(rgb.std()),
            "nonzero": int(np.count_nonzero(rgb)),
        }
        if name == "scene":
            global_path = output_dir / "demo_0_global.png"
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
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if str(PACKAGE_ROOT) not in sys.path:
        sys.path.insert(0, str(PACKAGE_ROOT))

    import gymnasium as gym
    import torch
    from isaaclab.utils.datasets import HDF5DatasetFileHandler

    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic import CONTRACT, validate_episode_hdf5
    from rm75_curling_mimic.recorder import (
        restore_rm75_stone_initial_state,
        set_rm75_controller_state,
    )
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        Rm75CurlingHandleGraspMimicEnvCfg,
        apply_vr_velocity_ik_profile,
        apply_scripted_source_ik_profile,
    )

    dataset = HDF5DatasetFileHandler()
    dataset.open(str(ARGS.dataset_file))
    names = list(dataset.get_episode_names())
    if not names:
        raise RuntimeError("dataset contains no episodes")
    if ARGS.demo_name is not None:
        if ARGS.demo_name not in names:
            raise RuntimeError(
                f"dataset does not contain requested demo {ARGS.demo_name}; available={names}"
            )
        names = [ARGS.demo_name]
    cfg = Rm75CurlingHandleGraspMimicEnvCfg()
    cfg.scene.num_envs = 1
    cfg.sim.device = ARGS.device
    cfg.sim.physx.enable_enhanced_determinism = True
    cfg.sim.physx.enable_external_forces_every_iteration = False
    cfg.sim.physx.min_velocity_iteration_count = 0
    cfg.sim.physx.enable_stabilization = False
    cfg.env_name = CONTRACT.env_id
    if not hasattr(cfg.terminations, "success"):
        raise RuntimeError("RM75 config is missing formal terminations.success")
    success_term = cfg.terminations.success
    # Replay owns the comparison/reporting boundary; disabling termination
    # prevents a transient task term from truncating the recorded action stream.
    cfg.terminations.success = None
    cfg.terminations.time_out = None
    cfg.terminations.stone_below_ground = None
    cfg.recorders = {}
    if ARGS.video_file is not None:
        # Rendering is refreshed every action step for evidence capture only;
        # no additional physics step is inserted into the replay trajectory.
        cfg.sim.render_interval = 1
        cfg.num_rerenders_on_reset = 4
    manifest = load_manifest(ARGS.manifest_file)
    source_kind = manifest.get("source_kind", "scripted")
    if source_kind == "scripted":
        apply_scripted_source_ik_profile(
            cfg, control_dt_s=1.0 / CONTRACT.physics_hz
        )
    elif source_kind == "vr_teleop":
        apply_vr_velocity_ik_profile(cfg, control_dt_s=1.0 / CONTRACT.physics_hz)
    else:
        raise RuntimeError(f"unsupported source_kind for replay: {source_kind!r}")
    env = gym.make(CONTRACT.env_id, cfg=cfg).unwrapped
    env_ids = torch.tensor([0], dtype=torch.long, device=env.device)
    reset_offsets = load_reset_offsets(ARGS.manifest_file)
    results: list[dict[str, object]] = []
    video_writer = (
        ReplayVideoWriter(ARGS.video_file, ARGS.video_camera, ARGS.video_fps)
        if ARGS.video_file is not None
        else None
    )
    if video_writer is not None:
        env.sim.set_render_mode(env.sim.RenderMode.PARTIAL_RENDERING)
        original_sim_step = env.sim.step

        def step_with_video_render(*args, **kwargs):
            kwargs["render"] = True
            return original_sim_step(*args, **kwargs)

        env.sim.step = step_with_video_render
    try:
        for index, name in enumerate(names):
            episode = dataset.load_episode(name, env.device)
            if episode is None:
                raise RuntimeError(f"failed to load episode {name}")
            summary = validate_episode_hdf5(str(ARGS.dataset_file), name)
            initial_state = episode.get_initial_state()
            controller_state = episode.data.get("initial_controller_state")
            reset_controller_state = episode.data.get("reset_controller_state")
            if initial_state is None or controller_state is None:
                raise RuntimeError(
                    f"{name} lacks initial_state or initial_controller_state"
                )
            target_poses = (
                load_target_eef_poses(episode, CONTRACT.eef_name)
                if ARGS.reencode_targets
                else None
            )
            if ARGS.reencode_targets and target_poses is None:
                raise RuntimeError(
                    f"{name} lacks source or canonical target_eef_pose stream"
                )
            if target_poses is not None:
                if tuple(target_poses.shape) != (
                    summary.data.num_samples,
                    4,
                    4,
                ):
                    raise RuntimeError(
                        f"{name} target_eef_pose has shape {tuple(target_poses.shape)}, "
                        f"expected {(summary.data.num_samples, 4, 4)}"
                    )
            actions = episode.data["actions"]
            reset_offset = reset_offsets.get(name)
            if reset_offset is not None:
                env._rm75_reset_pose_sequence = [reset_offset]
                env._rm75_reset_pose_index = 0

            env.reset(seed=int(episode.seed))
            if ARGS.replay_from_reset:
                if reset_controller_state is not None:
                    set_rm75_controller_state(env, reset_controller_state)
                settle_steps = (
                    ARGS.warmup_settle_steps
                    if ARGS.warmup_settle_steps is not None
                    else int(manifest.get("settle_steps", 60))
                )
            else:
                settle_steps = ARGS.warmup_settle_steps or 0
            if settle_steps:
                settle_action = torch.zeros(
                    (1, CONTRACT.action_dim), device=env.device
                )
                settle_action[:, -1] = 1.0
                for _ in range(settle_steps):
                    _, _, terminated, truncated, _ = env.step(settle_action)
                    if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                        raise RuntimeError(
                            f"{name} terminated during replay warmup"
                        )
            # In reset mode the reset-only pose/settle path establishes the
            # first frame; the saved controller state restores the stateful IK
            # bookkeeping before the first action.  Do not use reset_to here:
            # the verification must exercise the recorded action stream.
            if ARGS.replay_from_reset and not ARGS.preserve_reset_object_state:
                if ARGS.restore_recorded_reset_state:
                    env.reset_to(initial_state, env_ids, is_relative=True)
                else:
                    restore_rm75_stone_initial_state(env, initial_state)
            if not ARGS.replay_from_reset:
                env.reset_to(initial_state, env_ids, is_relative=True)
            set_rm75_controller_state(env, controller_state)
            # reset_to writes the object pose after env.reset has initialized
            # the tracker; reset its baseline to the actual replay initial state.
            env._rm75_grasp_quality_term.reset(env_ids)
            env.obs_buf = env.observation_manager.compute()
            initial_state_error, initial_velocity_error, initial_field_errors = compare_state(
                initial_state, env.scene.get_state(is_relative=True), torch
            )
            print(
                "RM75_MIMIC_REPLAY_INITIAL "
                + json.dumps(
                    {
                        "demo": name,
                        "state_error": initial_state_error,
                        "velocity_error": initial_velocity_error,
                        "field_errors": initial_field_errors,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            max_state_error = 0.0
            max_velocity_error = 0.0
            max_errors_by_field: dict[str, float] = {}
            instantaneous_history: list[bool] = []
            replayed_steps = 0
            divergence_reported = False
            for action in actions:
                replay_action = action
                if target_poses is not None:
                    # Raw actions are relative IK encodings. Re-encode the
                    # recorded absolute target from the current runtime EEF
                    # pose so a sub-millimetre passive-joint difference does
                    # not accumulate into a different physical trajectory.
                    replay_action = env.target_eef_pose_to_action(
                        {CONTRACT.eef_name: target_poses[replayed_steps]},
                        {
                            CONTRACT.eef_name: action[-1],
                        },
                        {CONTRACT.eef_name: 0.0},
                        env_id=0,
                    )
                _, _, terminated, truncated, _ = env.step(
                    replay_action.unsqueeze(0)
                )
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError(f"{name} terminated at step {replayed_steps}")
                recorded_state = episode.get_next_state()
                if recorded_state is None:
                    raise RuntimeError(f"{name} state missing at step {replayed_steps}")
                state_error, velocity_error, field_errors = compare_state(
                    recorded_state, env.scene.get_state(is_relative=True), torch
                )
                if replayed_steps < 3:
                    print(
                        "RM75_MIMIC_REPLAY_STEP "
                        + json.dumps(
                            {
                                "demo": name,
                                "step": replayed_steps,
                                "state_error": state_error,
                                "velocity_error": velocity_error,
                                "field_errors": field_errors,
                                "recorded_action": action.detach().cpu().tolist(),
                                "replay_action": replay_action.detach()
                                .cpu()
                                .tolist(),
                            },
                            sort_keys=True,
                        ),
                        flush=True,
                    )
                max_state_error = max(max_state_error, state_error)
                max_velocity_error = max(max_velocity_error, velocity_error)
                for field_name, error in field_errors.items():
                    max_errors_by_field[field_name] = max(
                        max_errors_by_field.get(field_name, 0.0), error
                    )
                instantaneous_history.append(
                    bool(env._rm75_grasp_quality_term.metrics()["instantaneous"][0])
                )
                if video_writer is not None:
                    video_writer.capture(replayed_steps, env.sim)
                if replayed_steps in (0, 1, 2, 49, 99, 149, 199, 249, 299, 349, 399, 449, 499, 549, 599, 649, 699) or (
                    state_error > 0.01 and not divergence_reported
                ):
                    arm_term = env.action_manager.get_term("arm_action")
                    print(
                        "RM75_MIMIC_REPLAY_TRACE "
                        + json.dumps(
                            {
                                "demo": name,
                                "step": replayed_steps,
                                "state_error": state_error,
                                "velocity_error": velocity_error,
                                "joint_position": env.scene["robot"].data.joint_pos[0, arm_term._joint_ids].detach().cpu().tolist(),
                                "joint_position_reference": arm_term._joint_position_reference[0].detach().cpu().tolist(),
                                "joint_position_target": arm_term.last_joint_pos_des[0].detach().cpu().tolist(),
                                "joint_velocity_target": arm_term.last_joint_vel_des[0].detach().cpu().tolist(),
                                "rotation_priority": float(arm_term.last_rotation_priority[0]),
                                "field_errors": field_errors,
                            },
                            sort_keys=True,
                        ),
                        flush=True,
                    )
                    divergence_reported |= state_error > 0.01
                replayed_steps += 1
            formal_success = bool(
                success_term.func(env, **success_term.params)[0].item()
            )
            if not formal_success:
                diagnostics = {
                    key: value[0].detach().cpu().tolist()
                    for key, value in env._rm75_grasp_quality_term.metrics().items()
                }
                last_false_step = max(
                    (
                        index
                        for index, value in enumerate(instantaneous_history)
                        if not value
                    ),
                    default=-1,
                )
                print(
                    "RM75_MIMIC_REPLAY_FAILURE "
                    + json.dumps(
                        {
                            "demo": name,
                            "metrics": diagnostics,
                            "max_state_error": max_state_error,
                            "max_velocity_error": max_velocity_error,
                            "field_errors": max_errors_by_field,
                            "last_false_step": last_false_step,
                            "tail_instantaneous": instantaneous_history[-30:],
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
                if ARGS.record_failure:
                    failure_result = {
                        "demo": name,
                        "seed": int(episode.seed),
                        "steps": replayed_steps,
                        "max_state_error": max_state_error,
                        "max_velocity_error": max_velocity_error,
                        "formal_success": False,
                        "failure_reason": "formal physical success term returned false",
                        "metrics": diagnostics,
                        "field_errors": max_errors_by_field,
                        "last_false_step": last_false_step,
                        "tail_instantaneous": instantaneous_history[-30:],
                    }
                    results.append(failure_result)
                    print(
                        "RM75_MIMIC_REPLAY_FAILURE_RECORDED "
                        + json.dumps(failure_result, sort_keys=True),
                        flush=True,
                    )
                    continue
                raise RuntimeError(f"{name} failed formal physical success")
            if replayed_steps != summary.data.num_samples:
                raise RuntimeError(
                    f"{name} replayed {replayed_steps}, expected {summary.data.num_samples}"
                )
            if not ARGS.physical_success_only and max_state_error > ARGS.state_tolerance:
                raise RuntimeError(
                    f"{name} state error {max_state_error:.9g} exceeds "
                    f"{ARGS.state_tolerance:.9g}: {json.dumps(max_errors_by_field, sort_keys=True)}"
                )
            if not ARGS.physical_success_only and max_velocity_error > ARGS.velocity_tolerance:
                raise RuntimeError(
                    f"{name} velocity error {max_velocity_error:.9g} exceeds "
                    f"{ARGS.velocity_tolerance:.9g}: {json.dumps(max_errors_by_field, sort_keys=True)}"
                )
            result = {
                "demo": name,
                "seed": int(episode.seed),
                "steps": replayed_steps,
                "max_state_error": max_state_error,
                "max_velocity_error": max_velocity_error,
                "formal_success": True,
            }
            if video_writer is not None:
                result["video"] = video_writer.close()
                video_writer = None
            if index == 0 and ARGS.screenshot_dir is not None:
                result["pixels"] = capture_cameras(env, ARGS.screenshot_dir, torch)
            results.append(result)
            print("RM75_MIMIC_REPLAY_EPISODE " + json.dumps(result, sort_keys=True), flush=True)
    finally:
        if video_writer is not None:
            video_writer.abort()
        env.close()
        dataset.close()

    manifest = {
        "schema_version": 1,
        "stage": "mimic_replay",
        "env_id": CONTRACT.env_id,
        "scene": str(ARGS.scene.resolve()),
        "dataset_file": str(ARGS.dataset_file.resolve()),
        "manifest_file": str(ARGS.manifest_file.resolve())
        if ARGS.manifest_file is not None
        else None,
        "num_demos": len(results),
        "state_tolerance": ARGS.state_tolerance,
        "velocity_tolerance": ARGS.velocity_tolerance,
        "warmup_settle_steps": ARGS.warmup_settle_steps,
        "replay_from_reset": ARGS.replay_from_reset,
        "preserve_reset_object_state": ARGS.preserve_reset_object_state,
        "restore_recorded_reset_state": ARGS.restore_recorded_reset_state,
        "physical_success_only": ARGS.physical_success_only,
        "record_failure": ARGS.record_failure,
        "reencode_targets": ARGS.reencode_targets,
        "all_formal_success": all(item["formal_success"] for item in results),
        "demos": results,
    }
    ARGS.result_file.parent.mkdir(parents=True, exist_ok=True)
    ARGS.result_file.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        "RM75_MIMIC_REPLAY_OK "
        + json.dumps(
            {
                "dataset": str(ARGS.dataset_file),
                "result": str(ARGS.result_file),
                "demos": len(results),
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return 0


try:
    raise SystemExit(main())
except SystemExit:
    raise
except BaseException:  # noqa: BLE001 - process-level failure boundary.
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(1)
finally:
    APP.close()
