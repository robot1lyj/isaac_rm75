#!/usr/bin/env python3
"""Annotate RM75 source demos with Isaac Lab 2.3.2 Mimic fields.

This is a thin project bootstrap around Isaac Lab's official recorder and
``DataGenInfoPool`` contracts.  It replays every source action through
``env.step`` and lets the official ``ActionStateRecorderManagerCfg`` write the
annotated HDF5; it does not construct canonical pose arrays offline.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import traceback

from isaaclab.app import AppLauncher


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"


def parse_args() -> tuple[argparse.Namespace, AppLauncher]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-file", type=Path, required=True)
    parser.add_argument("--output-file", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument(
        "--settle-steps",
        type=int,
        default=60,
        help="reset-time settle steps used by the scripted source",
    )
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.input_file.is_file():
        parser.error(f"input dataset does not exist: {args.input_file}")
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if args.output_file.suffix != ".hdf5":
        parser.error("--output-file must use the .hdf5 suffix")
    if args.output_file.exists():
        parser.error(f"refusing to overwrite output dataset: {args.output_file}")
    if not args.source_manifest.is_file():
        parser.error(f"source manifest does not exist: {args.source_manifest}")
    if args.settle_steps < 0:
        parser.error("--settle-steps must be non-negative")
    os.environ["RM75_CURLING_SCENE_USD"] = str(args.scene.resolve())
    return args, AppLauncher(args)


ARGS, APP_LAUNCHER = parse_args()
SIMULATION_APP = APP_LAUNCHER.app


def _as_bool(value, torch) -> bool:
    return bool(torch.as_tensor(value).bool().any().item())


def _signal_is_true(episode_data, torch) -> bool:
    try:
        signals = episode_data["obs"]["datagen_info"]["subtask_term_signals"]
    except KeyError as exc:
        raise RuntimeError("annotator did not record subtask_term_signals") from exc
    return any(_as_bool(value, torch) for value in signals.values())


def _load_source_metadata() -> dict[str, object]:
    metadata = json.loads(ARGS.source_manifest.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise RuntimeError("source manifest must be a JSON object")
    return metadata


def _reset_offset(metadata: dict[str, object], index: int) -> tuple[float, float, float]:
    demos = metadata.get("demos", [])
    if not isinstance(demos, list) or index >= len(demos):
        return 0.0, 0.0, 0.0
    demo = demos[index]
    if not isinstance(demo, dict):
        return 0.0, 0.0, 0.0
    value = demo.get("reset_offset", {})
    if not isinstance(value, dict):
        return 0.0, 0.0, 0.0
    return (
        float(value.get("x_m", 0.0)),
        float(value.get("y_m", 0.0)),
        float(value.get("yaw_rad", 0.0)),
    )


def main() -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if str(PACKAGE_ROOT) not in sys.path:
        sys.path.insert(0, str(PACKAGE_ROOT))

    import gymnasium as gym
    import torch
    from isaaclab.envs import ManagerBasedRLMimicEnv
    from isaaclab.managers import DatasetExportMode
    from isaaclab.utils.datasets import HDF5DatasetFileHandler
    from isaaclab_mimic.datagen.datagen_info_pool import DataGenInfoPool

    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic import CONTRACT, validate_episode_hdf5
    from rm75_curling_mimic.mimic_recorders import Rm75MimicRecorderManagerCfg
    from rm75_curling_mimic.recorder import (
        restore_rm75_stone_initial_state,
        set_rm75_controller_state,
    )
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        Rm75CurlingHandleGraspMimicEnvCfg,
        apply_vr_velocity_ik_profile,
        apply_scripted_source_ik_profile,
    )
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from validate_rm75_mimic_pipeline import (  # noqa: E402
        _require,
        source_stage_for_kind,
        validate_dataset,
        validate_manifest,
    )

    source_handler = HDF5DatasetFileHandler()
    source_handler.open(str(ARGS.input_file))
    episode_names = list(source_handler.get_episode_names())
    if not episode_names:
        raise RuntimeError("source dataset contains no episodes")
    source_metadata = _load_source_metadata()
    source_kind = source_metadata.get("source_kind")
    _require(isinstance(source_kind, str), "source manifest lacks source_kind")
    source_summaries = validate_dataset(
        ARGS.input_file,
        stage="source",
        expected_demos=len(episode_names),
    )
    validate_manifest(
        ARGS.source_manifest,
        stage=source_stage_for_kind(source_kind),
        expected_demos=len(episode_names),
        expected_source_kind=source_kind,
        dataset_file=ARGS.input_file,
        dataset_summaries=source_summaries,
    )

    cfg = Rm75CurlingHandleGraspMimicEnvCfg()
    cfg.scene.num_envs = 1
    cfg.sim.device = str(ARGS.device)
    cfg.sim.physx.enable_enhanced_determinism = True
    cfg.sim.physx.enable_external_forces_every_iteration = False
    cfg.sim.physx.min_velocity_iteration_count = 0
    cfg.sim.physx.enable_stabilization = False
    cfg.env_name = CONTRACT.env_id
    if not hasattr(cfg.terminations, "success"):
        raise RuntimeError("RM75 config is missing formal terminations.success")
    success_term = cfg.terminations.success
    cfg.terminations.success = None
    cfg.terminations = None
    cfg.recorders = Rm75MimicRecorderManagerCfg()
    cfg.recorders.dataset_export_dir_path = str(ARGS.output_file.parent.resolve())
    cfg.recorders.dataset_filename = ARGS.output_file.stem
    cfg.recorders.dataset_export_mode = DatasetExportMode.EXPORT_SUCCEEDED_ONLY
    cfg.recorders.export_in_record_pre_reset = False
    cfg.recorders.export_in_close = False
    if source_kind == "scripted":
        apply_scripted_source_ik_profile(
            cfg, control_dt_s=1.0 / CONTRACT.physics_hz
        )
    elif source_kind == "vr_teleop":
        apply_vr_velocity_ik_profile(cfg, control_dt_s=1.0 / CONTRACT.physics_hz)
    else:
        raise RuntimeError(f"unsupported source_kind: {source_kind!r}")

    env: ManagerBasedRLMimicEnv = gym.make(
        CONTRACT.env_id, cfg=cfg
    ).unwrapped
    if not isinstance(env, ManagerBasedRLMimicEnv):
        raise RuntimeError("RM75 task is not a ManagerBasedRLMimicEnv")
    env_ids = torch.tensor([0], dtype=torch.long, device=env.device)
    annotated_demos: list[dict[str, object]] = []
    try:
        for demo_index, episode_name in enumerate(episode_names):
            source_episode = source_handler.load_episode(episode_name, env.device)
            if source_episode is None:
                raise RuntimeError(f"failed to load source episode {episode_name}")
            source_summary = validate_episode_hdf5(
                str(ARGS.input_file), episode_name
            )
            initial_state = source_episode.get_initial_state()
            controller_state = source_episode.data.get("initial_controller_state")
            actions = source_episode.data.get("actions")
            target_poses = source_episode.data.get("target_eef_pose")
            if (
                initial_state is None
                or controller_state is None
                or actions is None
                or target_poses is None
            ):
                raise RuntimeError(
                    f"{episode_name} lacks initial_state, controller state, actions, or target poses"
                )

            # Reproduce the source reset-time settle before opening the official
            # episode recorder.  This preserves the PhysX history that makes
            # the contact transition deterministic across processes.
            env._rm75_reset_pose_sequence = [_reset_offset(source_metadata, demo_index)]
            env._rm75_reset_pose_index = 0
            env.reset(seed=int(source_episode.seed))
            reset_controller_state = source_episode.data.get("reset_controller_state")
            if reset_controller_state is not None:
                set_rm75_controller_state(env, reset_controller_state)
            settle_action = torch.zeros((1, CONTRACT.action_dim), device=env.device)
            settle_action[:, -1] = 1.0
            for _ in range(ARGS.settle_steps):
                _, _, terminated, truncated, _ = env.step(settle_action)
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError(
                        f"{episode_name} terminated during annotation warmup"
                    )
            # Reset/settle is still executed for the documented reset-only
            # object placement. Restore only the source stone frame at that
            # reset boundary; the arm stays on its physical settle path.
            restore_rm75_stone_initial_state(env, initial_state)
            env.recorder_manager.reset(env_ids)
            set_rm75_controller_state(env, controller_state)
            # The recorded initial state may contain a legal P4 object offset;
            # establish the physical displacement baseline after settle.
            env._rm75_grasp_quality_term.reset(env_ids)
            env.obs_buf = env.observation_manager.compute()
            env.recorder_manager.add_to_episodes(
                "initial_state", initial_state, env_ids
            )
            env.recorder_manager.add_to_episodes(
                "initial_controller_state", controller_state, env_ids
            )

            for step_index, action in enumerate(actions):
                replay_action = env.target_eef_pose_to_action(
                    {CONTRACT.eef_name: target_poses[step_index]},
                    {CONTRACT.eef_name: action[-1]},
                    {CONTRACT.eef_name: 0.0},
                    env_id=0,
                )
                _, _, terminated, truncated, _ = env.step(
                    replay_action.unsqueeze(0)
                )
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError(
                        f"{episode_name} terminated during annotation at step {step_index}"
                    )

            formal_success = success_term.func(env, **success_term.params)[0]
            current_episode = env.recorder_manager.get_episode(0)
            if not bool(formal_success.item()):
                diagnostics = {
                    key: value[0].detach().cpu().tolist()
                    for key, value in env._rm75_grasp_quality_term.metrics().items()
                }
                print(
                    "RM75_MIMIC_ANNOTATE_FAILURE "
                    + json.dumps(
                        {"demo": episode_name, "metrics": diagnostics}, sort_keys=True
                    ),
                    flush=True,
                )
                raise RuntimeError(
                    f"{episode_name} failed formal success during annotation replay"
                )
            if not _signal_is_true(current_episode.data, torch):
                raise RuntimeError(
                    f"{episode_name} has no true automatic subtask completion signal"
                )
            current_episode.seed = int(source_episode.seed)
            env.recorder_manager.set_success_to_episodes(
                env_ids, torch.ones((1, 1), dtype=torch.bool, device=env.device)
            )
            env.recorder_manager.export_episodes(env_ids, demo_ids=[demo_index])
            annotated_summary = validate_episode_hdf5(
                str(ARGS.output_file),
                f"demo_{demo_index}",
                require_datagen_info=True,
            )
            annotated_demos.append(
                {
                    "source_demo": episode_name,
                    "annotated_demo": f"demo_{demo_index}",
                    "seed": int(source_episode.seed),
                    "num_samples": source_summary.data.num_samples,
                    "canonical_fields": {
                        "eef_pose": [
                            source_summary.data.num_samples,
                            4,
                            4,
                        ],
                        "object_pose": [
                            source_summary.data.num_samples,
                            4,
                            4,
                        ],
                        "target_eef_pose": [
                            source_summary.data.num_samples,
                            4,
                            4,
                        ],
                    },
                    "validated_samples": annotated_summary.data.num_samples,
                }
            )
            print(
                "RM75_MIMIC_ANNOTATED_EPISODE "
                + json.dumps(annotated_demos[-1], sort_keys=True),
                flush=True,
            )

        # Reopen the completed file before accepting it, then exercise the
        # official DataGenInfoPool contract against all annotated demos.
        reopened = HDF5DatasetFileHandler()
        reopened.open(str(ARGS.output_file))
        reopened_names = list(reopened.get_episode_names())
        reopened.close()
        if reopened_names != [f"demo_{index}" for index in range(len(episode_names))]:
            raise RuntimeError(
                f"annotated demo names are not contiguous: {reopened_names}"
            )
        info_pool = DataGenInfoPool(env, cfg, env.device)
        info_pool.load_from_dataset_file(str(ARGS.output_file))
        if info_pool.num_datagen_infos != len(episode_names):
            raise RuntimeError(
                "DataGenInfoPool loaded "
                f"{info_pool.num_datagen_infos} of {len(episode_names)} demos"
            )

        manifest = {
            "schema_version": 1,
            "stage": "mimic_annotation",
            "source_kind": source_kind,
            "provenance": f"{source_kind}_official_annotation_from_source",
            "source_provenance": source_metadata.get("provenance"),
            "env_id": CONTRACT.env_id,
            "scene": str(ARGS.scene.resolve()),
            "settle_steps": ARGS.settle_steps,
            "input_file": str(ARGS.input_file.resolve()),
            "output_file": str(ARGS.output_file.resolve()),
            "source_manifest": str(ARGS.source_manifest.resolve()),
            "num_demos": len(annotated_demos),
            "official_api": {
                "recorder": "ActionStateRecorderManagerCfg",
                "datagen_info_pool": "DataGenInfoPool",
                "auto": True,
            },
            "production_manifest": source_metadata.get("production_manifest"),
            "production_region": source_metadata.get("production_region"),
            "source_anchor_offsets": source_metadata.get("source_anchor_offsets", []),
            "source_anchor_successes": source_metadata.get("source_anchor_successes"),
            "reset_sampling": source_metadata.get("reset_sampling"),
            "reset_object_offsets": [
                demo["reset_offset"]
                for demo in source_metadata.get("demos", [])
                if isinstance(demo, dict) and isinstance(demo.get("reset_offset"), dict)
            ],
            "demos": annotated_demos,
        }
        manifest_path = ARGS.output_file.with_suffix(".json")
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(
            "RM75_MIMIC_ANNOTATE_OK "
            + json.dumps(
                {
                    "dataset": str(ARGS.output_file),
                    "manifest": str(manifest_path),
                    "demos": len(annotated_demos),
                    "datagen_infos": info_pool.num_datagen_infos,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 0
    finally:
        env.close()
        source_handler.close()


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
    SIMULATION_APP.close()
