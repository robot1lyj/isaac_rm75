#!/usr/bin/env python3
"""Run Isaac Lab 2.3.2's official Mimic DataGenerator for RM75.

The project-specific part is limited to task registration, the fixed single
environment configuration, and reset-only object offsets.  Trajectory
selection, object-relative transformation, stitching, recording, and success
handling are provided by ``isaaclab_mimic.datagen.generation``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import sys
import traceback

from isaaclab.app import AppLauncher


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"
DEFAULT_SCENE = ROOT / "outputs/gui_assembly/RM75_scout_curling_scene_v003.usd"
DEFAULT_SOURCE = ROOT / "outputs/datasets/rm75_scripted_source_annotated.hdf5"

if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic.reset_profile import (  # noqa: E402
    production_region_bounds,
    sample_production_offsets,
    validate_production_region,
)


def parse_args() -> tuple[argparse.Namespace, AppLauncher]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-file", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument(
        "--source-manifest",
        type=Path,
        required=True,
        help="annotation manifest carrying the explicit source_kind provenance",
    )
    parser.add_argument("--output-file", type=Path, required=True)
    parser.add_argument("--scene", type=Path, default=DEFAULT_SCENE)
    parser.add_argument("--generation-num-trials", type=int, required=True)
    parser.add_argument("--object-seed", type=int, default=20260830)
    parser.add_argument(
        "--settle-steps",
        type=int,
        default=60,
        help="reset-boundary open-gripper physics settle before official generation",
    )
    parser.add_argument(
        "--fixed-reset-index",
        type=int,
        default=None,
        help=(
            "reuse one P4 reset-only sample for every official trial; useful when "
            "isolating reset/contact sensitivity (default: consume the ten-sample sequence)"
        ),
    )
    parser.add_argument(
        "--production-manifest",
        type=Path,
        default=None,
        help="D2A manifest whose frozen region supplies continuous Mimic target resets",
    )
    parser.add_argument(
        "--max-failures", type=int, default=25,
        help="fail closed if the official run reports more failures than this",
    )
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.input_file.is_file():
        parser.error(f"input dataset does not exist: {args.input_file}")
    if not args.source_manifest.is_file():
        parser.error(f"source manifest does not exist: {args.source_manifest}")
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if args.output_file.suffix != ".hdf5":
        parser.error("--output-file must use the .hdf5 suffix")
    if args.output_file.exists():
        parser.error(f"refusing to overwrite output dataset: {args.output_file}")
    if args.output_file.with_suffix(".json").exists():
        parser.error(
            f"refusing to overwrite output manifest: {args.output_file.with_suffix('.json')}"
        )
    if args.generation_num_trials < 1:
        parser.error("--generation-num-trials must be positive")
    if args.max_failures < 0:
        parser.error("--max-failures must be non-negative")
    if args.settle_steps < 0:
        parser.error("--settle-steps must be non-negative")
    if args.fixed_reset_index is not None and not 0 <= args.fixed_reset_index < 10:
        parser.error("--fixed-reset-index must be in [0, 9]")
    args.production_region = None
    if args.production_manifest is not None:
        if not args.production_manifest.is_file():
            parser.error(f"production manifest does not exist: {args.production_manifest}")
        try:
            production_manifest = json.loads(
                args.production_manifest.read_text(encoding="utf-8")
            )
            if not isinstance(production_manifest, dict):
                raise ValueError("production manifest must be a JSON object")
            if production_manifest.get("stage") != "d2a_reset_scan":
                raise ValueError("production manifest has the wrong stage")
            if production_manifest.get("status") != "completed":
                raise ValueError("production manifest is not completed")
            region = production_manifest.get("production_region")
            if not isinstance(region, dict):
                raise ValueError("production manifest lacks production_region")
            validate_production_region(region)
            production_region_bounds(region)
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            parser.error(f"invalid production manifest: {exc}")
        if args.fixed_reset_index is not None:
            parser.error("--fixed-reset-index is incompatible with --production-manifest")
        args.production_region = region
    os.environ["RM75_CURLING_SCENE_USD"] = str(args.scene.resolve())
    return args, AppLauncher(args)


ARGS, APP_LAUNCHER = parse_args()
SIMULATION_APP = APP_LAUNCHER.app


def reset_offset(index: int) -> tuple[float, float, float]:
    """Return a deterministic target reset inside the frozen production region."""

    if ARGS.production_region is not None:
        samples = sample_production_offsets(
            ARGS.production_region,
            seed=ARGS.object_seed,
            count=max(10, ARGS.generation_num_trials),
        )
        return samples[index % len(samples)]

    # Compatibility fallback for pre-D2B diagnostic artifacts.  Production
    # D2B runs always pass --production-manifest and use continuous sampling.
    samples = (
        (-0.010, -0.0075, 0.0),
        (-0.010, -0.0060, 0.0),
        (-0.010, -0.0050, 0.0),
        (-0.010, -0.0040, 0.0),
        (-0.010, -0.0025, 0.0),
        (-0.010, -0.0010, 0.0),
        (-0.010, 0.0000, 0.0),
        (-0.010, 0.0025, 0.0),
        (-0.010, -0.0090, 0.0),
        (-0.010, 0.0050, 0.0),
    )
    return samples[index % len(samples)]


def _validate_generated_file(path: Path, expected: int, validate_episode_hdf5):
    import h5py

    with h5py.File(path, "r") as dataset:
        names = sorted(dataset["data"].keys())
    expected_names = [f"demo_{index}" for index in range(expected)]
    if names != expected_names:
        raise RuntimeError(f"generated demo names are not contiguous: {names}")
    summaries = [
        validate_episode_hdf5(
            str(path), name, require_datagen_info=True
        )
        for name in names
    ]
    return summaries


def _ensure_generated_metadata(path: Path, seed: int) -> None:
    """Add reproducibility metadata without touching official payload arrays."""

    import h5py

    with h5py.File(path, "r+") as dataset:
        for index, name in enumerate(sorted(dataset["data"].keys())):
            episode = dataset["data"][name]
            if "seed" not in episode.attrs:
                episode.attrs["seed"] = int(seed + index)


def _infer_generated_reset_offsets(
    path: Path, reset_samples: list[tuple[float, float, float]]
) -> list[tuple[float, float, float]]:
    """Associate each official output demo with its reset-only sample.

    Isaac Lab's official generation loop may perform an additional reset before
    the first trial, and a failed trial can consume another reset sample.  The
    generated initial state is authoritative for replay, while the manifest
    records the nearest reset-only sample.  A short settle can move the stone
    by sub-millimetres before the initial state is captured, so the association
    allows a bounded 2 mm settle drift.  The fixed RM75 scene has a nominal
    stone X position of 0.55 m; only the approved XY/yaw reset offsets are
    matched here.
    """

    import h5py
    import numpy as np

    result: list[tuple[float, float, float]] = []
    with h5py.File(path, "r") as dataset:
        for name in sorted(dataset["data"].keys()):
            pose = np.asarray(
                dataset["data"][name]["initial_state"]["rigid_object"]["stone"][
                    "root_pose"
                ]
            ).reshape(-1, 7)[0]
            observed = np.asarray(
                (float(pose[0]) - 0.55, float(pose[1]), 2.0 * math.atan2(float(pose[6]), float(pose[3])))
            )
            candidates = []
            for candidate in reset_samples:
                delta_yaw = math.atan2(
                    math.sin(observed[2] - candidate[2]),
                    math.cos(observed[2] - candidate[2]),
                )
                delta = np.asarray(
                    (observed[0] - candidate[0], observed[1] - candidate[1], delta_yaw)
                )
                candidates.append((float(np.linalg.norm(delta)), candidate))
            distance, selected = min(candidates, key=lambda item: item[0])
            if distance > 2.0e-3:
                raise RuntimeError(
                    f"{name} initial stone pose does not match a legal reset sample: "
                    f"observed={observed.tolist()} nearest_error={distance:.9g}"
                )
            result.append(tuple(float(value) for value in selected))
    return result


def _selected_source_provenance(
    path: Path, selected_source_indices: dict[str, int]
) -> dict[str, object]:
    """Resolve official DataGenerator source indices to durable source poses.

    ``DataGenerator`` keeps the selected source index in its in-memory result,
    but Isaac Lab 2.3.2's default HDF5 recorder does not persist that field.
    The generated action/state payload is intentionally left untouched; this
    helper only reads the already-annotated source pool to make the selection
    auditable in the project manifest.
    """

    import h5py
    import numpy as np

    result: dict[str, object] = {
        "input_file": str(path.resolve()),
        "by_eef": {},
    }
    by_eef = result["by_eef"]
    assert isinstance(by_eef, dict)
    with h5py.File(path, "r") as dataset:
        names = sorted(dataset["data"].keys())
        for eef_name, source_index in sorted(selected_source_indices.items()):
            if not 0 <= source_index < len(names):
                raise RuntimeError(
                    f"official source index {source_index} is outside pool of {len(names)}"
                )
            source_demo = names[source_index]
            episode = dataset["data"][source_demo]

            def matrix(field: str) -> list[list[float]]:
                value = np.asarray(episode[field][0], dtype=np.float32)
                if value.shape != (4, 4):
                    raise RuntimeError(
                        f"source {source_demo} {field} has unexpected shape {value.shape}"
                    )
                return value.astype(float).tolist()

            by_eef[eef_name] = {
                "index": source_index,
                "demo": source_demo,
                "source_pose": {
                    "eef_pose": matrix("obs/datagen_info/eef_pose/rm75"),
                    "object_pose": matrix(
                        "obs/datagen_info/object_pose/curling_handle"
                    ),
                    "target_eef_pose": matrix(
                        "obs/datagen_info/target_eef_pose/rm75"
                    ),
                },
            }
    return result


def _target_pose_provenance(path: Path, demo_name: str) -> dict[str, object]:
    """Read the generated target pose without deriving or rewriting trajectory data."""

    import h5py
    import numpy as np

    with h5py.File(path, "r") as dataset:
        episode = dataset["data"][demo_name]
        root_pose = np.asarray(
            episode["initial_state/rigid_object/stone/root_pose"][0],
            dtype=np.float32,
        )
        target_pose = np.asarray(
            episode["obs/datagen_info/target_eef_pose/rm75"][0],
            dtype=np.float32,
        )
    if root_pose.shape != (7,) or target_pose.shape != (4, 4):
        raise RuntimeError(
            f"{demo_name} target pose has unexpected shapes: "
            f"stone={root_pose.shape}, eef={target_pose.shape}"
        )
    return {
        "stone_root_pose": root_pose.astype(float).tolist(),
        "target_eef_pose": target_pose.astype(float).tolist(),
    }


def main() -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if str(PACKAGE_ROOT) not in sys.path:
        sys.path.insert(0, str(PACKAGE_ROOT))

    import gymnasium as gym
    import numpy as np
    import torch
    from isaaclab.envs import ManagerBasedRLMimicEnv
    from isaaclab_mimic.datagen import generation as generation_api
    from isaaclab_mimic.datagen.generation import (
        env_loop,
        setup_async_generation,
        setup_env_config,
    )

    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic import CONTRACT, validate_episode_hdf5
    from rm75_curling_mimic.mimic_recorders import Rm75MimicRecorderManagerCfg
    from rm75_curling_mimic.recorder import get_rm75_controller_state
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        apply_vr_velocity_ik_profile,
        apply_scripted_source_ik_profile,
    )
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from validate_rm75_mimic_pipeline import (  # noqa: E402
        _require,
        validate_dataset,
        validate_manifest,
    )

    source_metadata = json.loads(
        ARGS.source_manifest.read_text(encoding="utf-8")
    )
    _require(isinstance(source_metadata, dict), "source manifest must be a JSON object")
    source_kind = source_metadata.get("source_kind")
    _require(source_kind in ("scripted", "vr_teleop"),
             f"unsupported source_kind: {source_kind!r}")
    input_summaries = validate_dataset(
        ARGS.input_file,
        stage="annotation",
        expected_demos=None,
        require_datagen_info=True,
    )
    validate_manifest(
        ARGS.source_manifest,
        stage="mimic_annotation",
        expected_demos=len(input_summaries),
        expected_source_kind=source_kind,
    )
    declared_output = Path(str(source_metadata.get("output_file", ""))).name
    _require(declared_output == ARGS.input_file.name,
             f"annotation manifest output_file {declared_output!r} != {ARGS.input_file.name!r}")

    output_dir = str(ARGS.output_file.parent.resolve())
    env_cfg, success_term = setup_env_config(
        env_name=CONTRACT.env_id,
        output_dir=output_dir,
        output_file_name=ARGS.output_file.stem,
        num_envs=1,
        device=str(ARGS.device),
        generation_num_trials=ARGS.generation_num_trials,
        recorder_cfg=Rm75MimicRecorderManagerCfg(),
    )
    env_cfg.env_name = CONTRACT.env_id
    env_cfg.scene.num_envs = 1
    env_cfg.sim.physx.enable_enhanced_determinism = True
    env_cfg.sim.physx.enable_external_forces_every_iteration = False
    env_cfg.sim.physx.min_velocity_iteration_count = 0
    env_cfg.sim.physx.enable_stabilization = False
    env_cfg.datagen_config.generation_num_trials = ARGS.generation_num_trials
    env_cfg.datagen_config.max_num_failures = ARGS.max_failures
    # Mimic's random pose/action noise is disabled for this physical gate so
    # failures measure object-relative transformation, not an unrequested
    # stochastic controller perturbation.
    for subtask_configs in env_cfg.subtask_configs.values():
        for subtask_cfg in subtask_configs:
            subtask_cfg.action_noise = 0.0
            subtask_cfg.apply_noise_during_interpolation = False
    if source_kind == "scripted":
        apply_scripted_source_ik_profile(
            env_cfg, control_dt_s=1.0 / CONTRACT.physics_hz
        )
    else:
        apply_vr_velocity_ik_profile(
            env_cfg, control_dt_s=1.0 / CONTRACT.physics_hz
        )

    env: ManagerBasedRLMimicEnv = gym.make(
        CONTRACT.env_id, cfg=env_cfg
    ).unwrapped
    if not isinstance(env, ManagerBasedRLMimicEnv):
        raise RuntimeError("RM75 task is not a ManagerBasedRLMimicEnv")

    # The event is called only by reset().  Add a reset-boundary settle around
    # the official reset callback so its first generated target starts from a
    # physically quiet, source-compatible frame.  DataGenerator remains the
    # sole owner of trajectory generation and all trajectory steps go through
    # its official env.step loop.
    reset_sample_count = max(10, ARGS.generation_num_trials)
    if ARGS.fixed_reset_index is None:
        reset_samples = [reset_offset(index) for index in range(reset_sample_count)]
    else:
        selected_reset = reset_offset(ARGS.fixed_reset_index)
        reset_samples = [selected_reset for _ in range(reset_sample_count)]
    env._rm75_reset_pose_sequence = reset_samples
    env._rm75_reset_pose_index = 0

    if ARGS.settle_steps:
        original_reset = env.reset
        settle_action = torch.zeros(
            (1, CONTRACT.action_dim), device=env.device
        )
        settle_action[:, -1] = 1.0
        env_ids = torch.tensor([0], dtype=torch.long, device=env.device)

        def reset_with_settle(*args, **kwargs):
            obs, extras = original_reset(*args, **kwargs)
            reset_controller_state = get_rm75_controller_state(env)
            for _ in range(ARGS.settle_steps):
                _, _, terminated, truncated, _ = env.step(settle_action)
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError("termination during Mimic reset settle")

            # The official post-reset recorder ran before this warmup. Reset
            # that in-memory episode so the generated HDF5 begins at the
            # settle boundary, while retaining the pre-settle controller
            # state needed for deterministic replay diagnostics.
            env.recorder_manager.reset(env_ids)
            env.recorder_manager.add_to_episodes(
                "reset_controller_state", reset_controller_state, env_ids
            )
            env.recorder_manager.add_to_episodes(
                "initial_state", env.scene.get_state(is_relative=True), env_ids
            )
            env.recorder_manager.add_to_episodes(
                "initial_controller_state", get_rm75_controller_state(env), env_ids
            )
            env.obs_buf = env.observation_manager.compute(update_history=True)
            return env.obs_buf, extras

        env.reset = reset_with_settle

    np.random.seed(env.cfg.datagen_config.seed)
    torch.manual_seed(env.cfg.datagen_config.seed)
    env.reset(seed=ARGS.object_seed)
    # The preflight reset above is only for initializing the official Mimic
    # stack.  Rewind the reset-only sequence so official demo_0 consumes the
    # first documented sample instead of silently starting at sample_1.
    env._rm75_reset_pose_index = 0
    info_pool = None
    data_gen_tasks = None
    attempt_records: list[dict[str, object]] = []
    original_data_generator = generation_api.DataGenerator

    class TracedDataGenerator(original_data_generator):
        """Trace official source selection while preserving the official loop."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._rm75_selected_source_indices: dict[str, int] = {}

        def generate_eef_subtask_trajectory(self, *args, **kwargs):
            trajectory = super().generate_eef_subtask_trajectory(*args, **kwargs)
            selected = kwargs.get("selected_src_demo_inds")
            if selected is None and len(args) >= 6:
                selected = args[5]
            if isinstance(selected, dict):
                self._rm75_selected_source_indices = {
                    str(name): int(index)
                    for name, index in selected.items()
                    if index is not None
                }
            return trajectory

        async def generate(self, *args, **kwargs):
            self._rm75_selected_source_indices = {}
            reset_index = int(getattr(env, "_rm75_reset_pose_index", 0))
            target_offset = reset_samples[reset_index % len(reset_samples)]
            try:
                result = await super().generate(*args, **kwargs)
            except asyncio.CancelledError:
                # env_loop stops after the requested success count and then
                # cancels the still-running worker.  Cancellation is control
                # flow, not a failed official generation attempt.
                raise
            except BaseException as exc:
                attempt_records.append(
                    {
                        "attempt": len(attempt_records) + 1,
                        "success": False,
                        "target_reset_offset": {
                            "x_m": float(target_offset[0]),
                            "y_m": float(target_offset[1]),
                            "yaw_rad": float(target_offset[2]),
                        },
                        "selected_source_indices": dict(
                            self._rm75_selected_source_indices
                        ),
                        "failure_reason": (
                            f"official DataGenerator raised {type(exc).__name__}: {exc}"
                        ),
                    }
                )
                raise
            success = bool(result.get("success", False))
            attempt_records.append(
                {
                    "attempt": len(attempt_records) + 1,
                    "success": success,
                    "target_reset_offset": {
                        "x_m": float(target_offset[0]),
                        "y_m": float(target_offset[1]),
                        "yaw_rad": float(target_offset[2]),
                    },
                    "selected_source_indices": dict(
                        self._rm75_selected_source_indices
                    ),
                    "failure_reason": (
                        None
                        if success
                        else "official DataGenerator returned success=False"
                    ),
                }
            )
            return result

    # setup_async_generation resolves DataGenerator from the official
    # generation module.  Only this class reference is replaced; the official
    # DataGenerator implementation and its env.step loop remain the base.
    generation_api.DataGenerator = TracedDataGenerator
    try:
        async_components = setup_async_generation(
            env=env,
            num_envs=1,
            input_file=str(ARGS.input_file),
            success_term=success_term,
            pause_subtask=False,
            motion_planners=None,
        )
        info_pool = async_components["info_pool"]
        data_gen_tasks = asyncio.ensure_future(
            asyncio.gather(*async_components["tasks"])
        )
        env_loop(
            env,
            async_components["reset_queue"],
            async_components["action_queue"],
            info_pool,
            async_components["event_loop"],
        )
    finally:
        if data_gen_tasks is not None:
            data_gen_tasks.cancel()
            try:
                async_components["event_loop"].run_until_complete(data_gen_tasks)
            except asyncio.CancelledError:
                pass
            except Exception as exc:  # pragma: no cover - runtime boundary
                print(f"official Mimic task cleanup: {exc}", file=sys.stderr)

    # env_loop closes the environment after its official success/guarantee
    # condition.  Validate the flushed file and report official counters.
    # Isaac Lab 2.3.2's DataGenerator writes success/num_samples but does not
    # persist the episode seed; add only that metadata so the project replay
    # gate can select the same deterministic reset.  Actions and states remain
    # byte-for-byte official DataGenerator output.
    _ensure_generated_metadata(ARGS.output_file, ARGS.object_seed)
    summaries = _validate_generated_file(
        ARGS.output_file, ARGS.generation_num_trials, validate_episode_hdf5
    )
    generated_reset_offsets = _infer_generated_reset_offsets(
        ARGS.output_file, reset_samples
    )
    successes = int(generation_api.num_success)
    failures = int(generation_api.num_failures)
    attempts = int(generation_api.num_attempts)
    if successes != ARGS.generation_num_trials:
        raise RuntimeError(
            f"official Mimic generated {successes} successes, expected "
            f"{ARGS.generation_num_trials}"
        )
    if failures > ARGS.max_failures:
        raise RuntimeError(
            f"official Mimic failures {failures} exceed {ARGS.max_failures}"
        )
    if attempts != successes + failures:
        raise RuntimeError(
            f"official generation counters disagree: {successes}+{failures}!={attempts}"
        )
    if len(attempt_records) != attempts:
        raise RuntimeError(
            f"official attempt trace disagrees: {len(attempt_records)}!={attempts}"
        )

    successful_attempts = [
        record for record in attempt_records if bool(record.get("success"))
    ]
    if len(successful_attempts) != len(summaries):
        raise RuntimeError(
            "official attempt trace does not contain one successful source selection "
            f"per exported demo: {len(successful_attempts)} != {len(summaries)}"
        )

    manifest = {
        "schema_version": 1,
        "stage": "mimic_generation",
        "source_kind": source_kind,
        "provenance": (
            "mimic_official_datagenerator_from_scripted_source"
            if source_kind == "scripted"
            else "mimic_official_datagenerator_from_vr_teleop_source"
        ),
        "source_provenance": source_metadata.get("provenance"),
        "env_id": CONTRACT.env_id,
        "scene": str(ARGS.scene.resolve()),
        "settle_steps": ARGS.settle_steps,
        "fixed_reset_index": ARGS.fixed_reset_index,
        "production_manifest": (
            str(ARGS.production_manifest.resolve())
            if ARGS.production_manifest is not None
            else None
        ),
        "production_region": ARGS.production_region,
        "target_reset_seed": ARGS.object_seed,
        "target_reset_sampling": (
            "uniform_continuous_xy_in_production_region"
            if ARGS.production_region is not None
            else "legacy_diagnostic_sequence"
        ),
        "input_file": str(ARGS.input_file.resolve()),
        "output_file": str(ARGS.output_file.resolve()),
        "num_demos": len(summaries),
        "num_envs": 1,
        "generation_num_trials": ARGS.generation_num_trials,
        "generation_guarantee": bool(env_cfg.datagen_config.generation_guarantee),
        "max_num_failures": ARGS.max_failures,
        "official_api": {
            "setup_env_config": "isaaclab_mimic.datagen.generation.setup_env_config",
            "setup_async_generation": "isaaclab_mimic.datagen.generation.setup_async_generation",
            "env_loop": "isaaclab_mimic.datagen.generation.env_loop",
            "data_generator": "isaaclab_mimic.datagen.data_generator.DataGenerator",
            "datagen_infos": info_pool.num_datagen_infos if info_pool else None,
        },
        "counters": {
            "successes": successes,
            "failures": failures,
            "attempts": attempts,
        },
        "reset_object_offsets": [
            {"x_m": x, "y_m": y, "yaw_rad": yaw}
            for x, y, yaw in generated_reset_offsets
        ],
        "source_pool": str(ARGS.input_file.resolve()),
        "source_manifest": str(ARGS.source_manifest.resolve()),
        "attempt_log": attempt_records,
        "demos": [],
    }
    for index, summary in enumerate(summaries):
        successful_attempt = successful_attempts[index]
        selected_source_indices = successful_attempt.get(
            "selected_source_indices", {}
        )
        if not isinstance(selected_source_indices, dict):
            raise RuntimeError(
                f"demo_{index} selected source indices are not an object"
            )
        selected_source = _selected_source_provenance(
            ARGS.input_file,
            {
                str(name): int(value)
                for name, value in selected_source_indices.items()
            },
        )
        failed_attempts = [
            record
            for record in attempt_records
            if not bool(record.get("success"))
        ]
        manifest["demos"].append(
            {
                "demo": f"demo_{index}",
                "num_samples": summary.data.num_samples,
                "success": summary.attributes.success,
                "target_reset_seed": ARGS.object_seed + index,
                "reset_offset": {
                    "x_m": generated_reset_offsets[index][0],
                    "y_m": generated_reset_offsets[index][1],
                    "yaw_rad": generated_reset_offsets[index][2],
                },
                "target_pose": _target_pose_provenance(
                    ARGS.output_file, f"demo_{index}"
                ),
                "selected_source": selected_source,
                "attempts": attempts,
                "successes": successes,
                "failures": failures,
                "failure_reasons": [
                    str(record["failure_reason"])
                    for record in failed_attempts
                    if record.get("failure_reason")
                ],
            }
        )
    manifest_path = ARGS.output_file.with_suffix(".json")
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        "RM75_MIMIC_GENERATE_OK "
        + json.dumps(
            {
                "dataset": str(ARGS.output_file),
                "manifest": str(manifest_path),
                "demos": len(summaries),
                "successes": successes,
                "failures": failures,
                "attempts": attempts,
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
    SIMULATION_APP.close()
