#!/usr/bin/env python3
"""Validate RM75 source -> Mimic artifacts without starting Isaac Sim.

This is the fail-closed, host-side half of the pipeline gate.  Isaac Sim
scripts already validate live physics and the official ``DataGenInfoPool``;
this checker validates the durable HDF5/JSON contract, provenance, reset-only
    envelope, and replay result files before a stage can be resumed or continued.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys
from typing import Any


ENV_ID = "Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0"
REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = REPO_ROOT / "source/rm75_curling_mimic"
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic.reset_profile import (  # noqa: E402
    production_region_bounds,
    production_source_anchor_offsets,
    validate_production_region,
)

CANONICAL_FIELDS = (
    "obs/datagen_info/eef_pose/rm75",
    "obs/datagen_info/object_pose/curling_handle",
    "obs/datagen_info/target_eef_pose/rm75",
)
STATE_PREFIXES = ("states", "initial_state")
RESET_LIMITS = (0.030, 0.030, math.radians(5.0))
SOURCE_KINDS = ("scripted", "vr_teleop")
SOURCE_STAGES = {
    "scripted": "scripted_source",
    "vr_teleop": "vr_teleop_source",
}


class ValidationError(RuntimeError):
    """An artifact is not safe to resume or release."""


def _minimum_unique_targets(expected_demos: int) -> int:
    """Return the declared target-coverage gate for the generated batch size."""

    if expected_demos >= 100:
        return 20
    if expected_demos >= 10:
        return 5
    return 1


def _host_artifact_path(value: str) -> Path:
    """Resolve a container-reported artifact path when validating on the host."""

    path = Path(value)
    if path.is_file():
        return path
    container_root = Path("/workspace/FaSim-Isaac")
    try:
        relative = path.relative_to(container_root)
    except ValueError:
        return path
    return REPO_ROOT / relative


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def _demo_index(name: str) -> int:
    """Return the numeric index from a canonical ``demo_<index>`` name."""

    match = re.fullmatch(r"demo_(\d+)", name)
    _require(match is not None, f"invalid demo name: {name!r}")
    return int(match.group(1))


def _json_attr(value: Any) -> dict[str, Any]:
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if isinstance(value, str):
        parsed = json.loads(value)
    else:
        parsed = value
    _require(isinstance(parsed, dict), "data.attrs.env_args must be a JSON object")
    return parsed


def _path_node(root: Any, path: str) -> Any | None:
    node = root
    for part in path.split("/"):
        if part not in node:
            return None
        node = node[part]
    return node


def _all_datasets(group: Any, prefix: str = "") -> list[tuple[str, Any]]:
    result: list[tuple[str, Any]] = []
    for name, node in group.items():
        path = f"{prefix}/{name}" if prefix else name
        if hasattr(node, "items"):
            result.extend(_all_datasets(node, path))
        else:
            result.append((path, node))
    return result


def _finite_dataset(dataset: Any, path: str) -> None:
    import numpy as np

    if np.issubdtype(dataset.dtype, np.number):
        values = dataset[...]
        _require(bool(np.isfinite(values).all()), f"{path} contains NaN/Inf")


def validate_dataset(
    path: Path,
    *,
    stage: str,
    expected_demos: int | None = None,
    require_datagen_info: bool = False,
) -> list[dict[str, Any]]:
    import h5py
    import numpy as np

    _require(path.is_file(), f"dataset does not exist: {path}")
    _require(path.suffix == ".hdf5", f"dataset must use .hdf5: {path}")
    summaries: list[dict[str, Any]] = []
    with h5py.File(path, "r") as dataset:
        _require("data" in dataset, "HDF5 is missing the data group")
        data = dataset["data"]
        env_args = _json_attr(data.attrs.get("env_args"))
        _require(env_args.get("env_name") == ENV_ID, "HDF5 env_name is not RM75 Mimic")
        names = sorted(data.keys(), key=_demo_index)
        _require(names == [f"demo_{i}" for i in range(len(names))],
                 f"demo names are not contiguous: {names}")
        if expected_demos is not None:
            _require(len(names) == expected_demos,
                     f"expected {expected_demos} demos, got {len(names)}")
        _require(bool(names), "dataset contains no demos")

        for name in names:
            episode = data[name]
            attrs = episode.attrs
            _require(bool(attrs.get("success", False)), f"{name} is not marked success")
            _require("num_samples" in attrs, f"{name} lacks num_samples")
            samples = int(attrs["num_samples"])
            _require(samples > 0, f"{name} has no samples")
            actions = _path_node(episode, "actions")
            _require(actions is not None and tuple(actions.shape) == (samples, 7),
                     f"{name} actions must have shape ({samples}, 7)")
            _require(bool(np.isfinite(actions[...]).all()), f"{name} actions are not finite")
            for prefix in STATE_PREFIXES:
                node = _path_node(episode, prefix)
                _require(node is not None, f"{name} lacks {prefix}")
                for field, value in _all_datasets(node, prefix):
                    _finite_dataset(value, f"{name}/{field}")
                    if prefix == "states":
                        _require(value.shape[0] == samples,
                                 f"{name}/{field} first dimension != num_samples")
                    else:
                        _require(value.shape[0] == 1,
                                 f"{name}/{field} initial dimension must be 1")
            if stage == "source":
                _require(_path_node(episode, "initial_controller_state") is not None,
                         f"{name} lacks initial_controller_state for replay")
                _require(_path_node(episode, "reset_controller_state") is not None,
                         f"{name} lacks reset_controller_state for replay")
            for path_name in ("obs/eef_pos", "obs/eef_quat"):
                value = _path_node(episode, path_name)
                _require(value is not None and value.shape[0] == samples,
                         f"{name}/{path_name} missing or length mismatch")
                _finite_dataset(value, f"{name}/{path_name}")
            if stage == "source":
                target = _path_node(episode, "target_eef_pose")
                _require(target is not None and tuple(target.shape) == (samples, 4, 4),
                         f"{name} lacks source target_eef_pose ({samples},4,4)")
                _finite_dataset(target, f"{name}/target_eef_pose")
            if require_datagen_info or stage in ("annotation", "generation"):
                for path_name in CANONICAL_FIELDS:
                    value = _path_node(episode, path_name)
                    _require(value is not None and tuple(value.shape) == (samples, 4, 4),
                             f"{name}/{path_name} must have shape ({samples},4,4)")
                    _finite_dataset(value, f"{name}/{path_name}")
            summaries.append({"demo": name, "num_samples": samples,
                              "seed": int(attrs.get("seed", -1)), "success": True})
    return summaries


def _offsets(metadata: dict[str, Any]) -> list[tuple[float, float, float]]:
    values = metadata.get("reset_object_offsets")
    if not isinstance(values, list):
        demos = metadata.get("demos", [])
        values = [
            demo.get("reset_offset")
            for demo in demos
            if isinstance(demo, dict) and isinstance(demo.get("reset_offset"), dict)
        ]
    result = []
    for index, value in enumerate(values):
        _require(isinstance(value, dict), f"reset offset {index} is not an object")
        _require(not any(key in value for key in ("z_m", "roll_rad", "pitch_rad")),
                 f"reset offset {index} attempts to change Z/roll/pitch")
        result.append((float(value.get("x_m", 0.0)), float(value.get("y_m", 0.0)),
                       float(value.get("yaw_rad", 0.0))))
    return result


def _validated_production_region(
    metadata: dict[str, Any],
) -> dict[str, Any] | None:
    region = metadata.get("production_region")
    if region is None:
        return None
    _require(isinstance(region, dict), "production_region is not an object")
    try:
        validate_production_region(region)
        production_region_bounds(region)
        production_source_anchor_offsets(region)
    except ValueError as exc:
        raise ValidationError(f"invalid production_region: {exc}") from exc
    return region


def source_stage_for_kind(source_kind: str) -> str:
    """Return the only accepted raw-source manifest stage for one provenance."""

    _require(source_kind in SOURCE_KINDS, f"unsupported source_kind: {source_kind!r}")
    return SOURCE_STAGES[source_kind]


def _source_stage_from_manifest(path: Path) -> str:
    """Read a source stage so CLI callers do not silently assume scripted data."""

    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"cannot read source manifest: {path}: {exc}") from exc
    _require(isinstance(metadata, dict), "source manifest must be a JSON object")
    stage = metadata.get("stage")
    _require(stage in SOURCE_STAGES.values(),
             f"manifest stage {stage!r} is not a supported source stage")
    return str(stage)


def _validate_vr_source_demos(
    metadata: dict[str, Any],
    *,
    expected_demos: int | None,
    dataset_summaries: list[dict[str, Any]] | None,
) -> None:
    """Validate the one-to-one VR demo/reset/seed hand-off contract."""

    _require(metadata.get("status") == "completed",
             "vr_teleop source manifest is not completed")
    dataset_file = metadata.get("dataset_file")
    _require(isinstance(dataset_file, str) and bool(dataset_file.strip()),
             "vr_teleop source manifest lacks dataset_file")
    demos = metadata.get("demos")
    _require(isinstance(demos, list), "vr_teleop source manifest lacks demos")
    if expected_demos is not None:
        _require(len(demos) == expected_demos,
                 f"vr_teleop source demos != {expected_demos}")
    if dataset_summaries is not None:
        _require(len(dataset_summaries) == len(demos),
                 "vr_teleop source manifest/dataset demo count mismatch")

    seen_names: set[str] = set()
    for index, demo in enumerate(demos):
        _require(isinstance(demo, dict),
                 f"vr_teleop source demo_{index} provenance is not an object")
        name = demo.get("demo")
        _require(name == f"demo_{index}",
                 f"vr_teleop source demos are not contiguous at demo_{index}")
        _require(name not in seen_names, f"duplicate VR source demo: {name}")
        seen_names.add(str(name))
        seed = demo.get("seed")
        _require(isinstance(seed, int) and not isinstance(seed, bool),
                 f"vr_teleop {name} lacks integer seed")
        sample = demo.get("reset_sample")
        _require(isinstance(sample, dict),
                 f"vr_teleop {name} lacks reset_sample")
        sample_seed = sample.get("seed")
        _require(isinstance(sample_seed, int) and not isinstance(sample_seed, bool),
                 f"vr_teleop {name} reset_sample lacks integer seed")
        _require(int(sample_seed) == int(seed),
                 f"vr_teleop {name} demo/reset seed mismatch")
        sample_index = sample.get("index")
        _require(isinstance(sample_index, int) and not isinstance(sample_index, bool)
                 and sample_index >= 0,
                 f"vr_teleop {name} reset_sample index is invalid")
        sample_offset = sample.get("offset")
        reset_offset = demo.get("reset_offset")
        _require(isinstance(sample_offset, dict) and isinstance(reset_offset, dict),
                 f"vr_teleop {name} lacks reset offset mapping")
        for field in ("x_m", "y_m", "yaw_rad"):
            try:
                sample_value = float(sample_offset.get(field, 0.0))
                reset_value = float(reset_offset.get(field, 0.0))
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"vr_teleop {name} reset offset field {field} is not numeric"
                ) from exc
            _require(math.isfinite(sample_value) and math.isfinite(reset_value),
                     f"vr_teleop {name} reset offset field {field} is not finite")
            _require(abs(sample_value - reset_value) <= 1.0e-9,
                     f"vr_teleop {name} reset sample/offset mismatch")
        if dataset_summaries is not None:
            summary = dataset_summaries[index]
            _require(summary.get("demo") == name,
                     f"vr_teleop {name} does not match HDF5 demo")
            _require(int(summary.get("seed", -1)) == int(seed),
                     f"vr_teleop {name} seed does not match HDF5")
            if "num_samples" in demo:
                _require(int(demo["num_samples"]) == int(summary["num_samples"]),
                         f"vr_teleop {name} sample count does not match HDF5")


def validate_manifest(
    path: Path,
    *,
    stage: str,
    expected_demos: int | None = None,
    input_file: Path | None = None,
    dataset_file: Path | None = None,
    require_official: bool = False,
    require_nonzero_offset: bool = False,
    require_pixels: bool = False,
    expected_source_kind: str | None = None,
    dataset_summaries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _require(path.is_file(), f"manifest does not exist: {path}")
    metadata = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(metadata, dict), "manifest must be a JSON object")
    _require(metadata.get("stage") == stage,
             f"manifest stage {metadata.get('stage')!r} != {stage!r}")
    _require(metadata.get("env_id") == ENV_ID, "manifest env_id is not RM75 Mimic")
    if dataset_file is not None:
        declared_dataset = Path(str(metadata.get("dataset_file", ""))).name
        _require(
            declared_dataset == dataset_file.name,
            f"manifest dataset_file {declared_dataset!r} != {dataset_file.name!r}",
        )
    source_kind = metadata.get("source_kind")
    # Provenance is a durable contract, never inferred from a filename/tag:
    # downstream stages must preserve the declared VR or scripted origin.
    _require(source_kind in SOURCE_KINDS,
             f"manifest source_kind is not explicit/accepted: {source_kind!r}")
    if expected_source_kind is not None:
        _require(expected_source_kind in SOURCE_KINDS,
                 f"unsupported expected source_kind: {expected_source_kind!r}")
        _require(source_kind == expected_source_kind,
                 f"manifest source_kind {source_kind!r} != {expected_source_kind!r}")
    stage_source_kind = {
        source_stage: kind for kind, source_stage in SOURCE_STAGES.items()
    }.get(stage)
    if stage_source_kind is not None:
        _require(source_kind == stage_source_kind,
                 f"{stage} requires source_kind={stage_source_kind}")
    provenance = str(metadata.get("provenance", "")).strip().lower()
    marker = "scripted" if source_kind == "scripted" else "vr_teleop"
    _require(marker in provenance,
             f"manifest provenance does not identify source_kind={source_kind}")
    if expected_demos is not None:
        _require(int(metadata.get("num_demos", -1)) == expected_demos,
                 f"manifest num_demos != {expected_demos}")
    offsets = _offsets(metadata)
    if expected_demos is not None and (stage != "mimic_annotation" or offsets):
        _require(len(offsets) == expected_demos,
                 f"manifest has {len(offsets)} reset offsets, expected {expected_demos}")
    if stage == "scripted_source":
        attempts = int(metadata.get("attempts", -1))
        minimum_attempts = expected_demos if expected_demos is not None else 1
        _require(
            attempts >= minimum_attempts,
            "source manifest attempts is missing or below the demo count",
        )
        if expected_demos == 10:
            _require(
                int(metadata.get("attempts", 31)) <= 30,
                "ten-source manifest exceeds the 30-attempt gate",
            )
    elif stage == "vr_teleop_source":
        _validate_vr_source_demos(
            metadata,
            expected_demos=expected_demos,
            dataset_summaries=dataset_summaries,
        )
    region = _validated_production_region(metadata)
    region_bounds = production_region_bounds(region) if region is not None else None
    source_anchors = (
        set(production_source_anchor_offsets(region)) if region is not None else set()
    )
    for index, (x, y, yaw) in enumerate(offsets):
        _require(abs(x) <= RESET_LIMITS[0] + 1e-9 and
                 abs(y) <= RESET_LIMITS[1] + 1e-9 and
                 abs(yaw) <= RESET_LIMITS[2] + 1e-9,
                 f"reset offset {index} is outside P4 envelope")
        if region_bounds is not None:
            x_min, y_min, x_max, y_max = region_bounds
            _require(
                x_min - 1e-9 <= x <= x_max + 1e-9
                and y_min - 1e-9 <= y <= y_max + 1e-9
                and abs(yaw) <= 1e-9,
                f"reset offset {index} is outside the frozen production region",
            )
    if region is not None and stage == "scripted_source":
        _require(
            bool(offsets) and all(offset in source_anchors for offset in offsets),
            "scripted source offsets must be frozen 3x3 source anchors",
        )
    if region is not None and stage == "mimic_generation":
        _require(
            metadata.get("fixed_reset_index") is None,
            "production-region Mimic generation must not use fixed_reset_index",
        )
        _require(
            metadata.get("target_reset_sampling")
            == "uniform_continuous_xy_in_production_region",
            "production-region Mimic generation must use continuous target sampling",
        )
        if expected_demos is not None and expected_demos >= 10:
            unique_targets = {
                (round(offset[0], 9), round(offset[1], 9)) for offset in offsets
            }
            _require(
                len(unique_targets) >= _minimum_unique_targets(expected_demos),
                f"production-region generated targets cover only {len(unique_targets)} XY positions; "
                f"expected {_minimum_unique_targets(expected_demos)}",
            )
    if require_nonzero_offset:
        _require(any(abs(value) > 1e-9 for offset in offsets for value in offset),
                 "generated manifest has no nonzero reset-only transform")
    if input_file is not None:
        declared = Path(str(metadata.get("input_file", ""))).name
        _require(declared == input_file.name,
                 f"manifest input_file {declared!r} != {input_file.name!r}")
    if require_official:
        official = metadata.get("official_api")
        _require(isinstance(official, dict), "manifest lacks official_api")
        required = ("setup_env_config", "setup_async_generation", "env_loop", "data_generator")
        _require(all(key in official for key in required),
                 "manifest official_api is incomplete")
        _require(bool(metadata.get("generation_guarantee")),
                 "generation_guarantee is not true")
        _require(int(metadata.get("num_envs", -1)) == 1, "generation must use one env")
        counters = metadata.get("counters", {})
        _require(isinstance(counters, dict), "generation manifest lacks counters")
        _require(int(counters.get("successes", -1)) == int(metadata.get("num_demos", -2)),
                 "generation success counter does not match num_demos")
        _require(int(counters.get("attempts", -1)) ==
                 int(counters.get("successes", -2)) + int(counters.get("failures", -3)),
                 "generation counters do not balance")
        if expected_demos is not None and expected_demos >= 100:
            _require(
                isinstance(metadata.get("source_pool"), str)
                and bool(metadata.get("source_pool")),
                "100-demo generation manifest lacks source_pool provenance",
            )
            seeds = metadata.get("target_reset_seeds")
            _require(
                isinstance(seeds, list) and len(seeds) == expected_demos,
                "100-demo generation manifest lacks one target seed per demo",
            )
            _require(
                len({int(seed) for seed in seeds}) == expected_demos,
                "100-demo target reset seeds are not independent",
            )
            demos = metadata.get("demos")
            _require(
                isinstance(demos, list) and len(demos) == expected_demos,
                "100-demo generation manifest lacks per-demo provenance",
            )
            for index, demo in enumerate(demos):
                _require(isinstance(demo, dict), f"demo_{index} provenance is not an object")
                selected_source = demo.get("selected_source")
                _require(
                    isinstance(selected_source, dict)
                    and isinstance(selected_source.get("by_eef"), dict)
                    and bool(selected_source["by_eef"]),
                    f"demo_{index} lacks selected source provenance",
                )
                for eef_name, source in selected_source["by_eef"].items():
                    _require(isinstance(eef_name, str), "selected source EEF name is invalid")
                    _require(isinstance(source, dict), f"demo_{index} selected source is invalid")
                    _require(
                        isinstance(source.get("demo"), str)
                        and isinstance(source.get("index"), int),
                        f"demo_{index} selected source lacks index/name",
                    )
                    source_pose = source.get("source_pose")
                    _require(
                        isinstance(source_pose, dict)
                        and all(
                            isinstance(source_pose.get(field), list)
                            and len(source_pose[field]) == 4
                            for field in ("eef_pose", "object_pose", "target_eef_pose")
                        ),
                        f"demo_{index} selected source lacks source poses",
                    )
                target_pose = demo.get("target_pose")
                _require(
                    isinstance(target_pose, dict)
                    and isinstance(target_pose.get("stone_root_pose"), list)
                    and len(target_pose["stone_root_pose"]) == 7
                    and isinstance(target_pose.get("target_eef_pose"), list)
                    and len(target_pose["target_eef_pose"]) == 4,
                    f"demo_{index} lacks target pose provenance",
                )
                _require(
                    isinstance(demo.get("target_reset_seed"), int),
                    f"demo_{index} lacks target_reset_seed",
                )
                attempt_log = demo.get("attempt_log")
                _require(
                    isinstance(attempt_log, list),
                    f"demo_{index} lacks attempt_log",
                )
                demo_attempts = int(demo.get("attempts", -1))
                demo_successes = int(demo.get("successes", -1))
                demo_failures = int(demo.get("failures", -1))
                _require(
                    len(attempt_log) == demo_attempts
                    and demo_attempts == demo_successes + demo_failures
                    and demo_successes == 1,
                    f"demo_{index} attempt counters do not balance",
                )
                _require(
                    isinstance(demo.get("failure_reasons"), list)
                    and len(demo["failure_reasons"]) == demo_failures
                    and all(str(reason).strip() for reason in demo["failure_reasons"]),
                    f"demo_{index} failure reasons are incomplete",
                )
    if require_pixels:
        demos = metadata.get("demos")
        _require(isinstance(demos, list) and demos, "manifest lacks pixel demo metadata")
        pixels = demos[0].get("pixels") if isinstance(demos[0], dict) else None
        _require(isinstance(pixels, dict), "manifest lacks demo_0 pixel metadata")
        for name, shape in (("global", [640, 720, 3]), ("scene", [640, 720, 3]),
                            ("wrist", [225, 225, 3])):
            info = pixels.get(name)
            _require(isinstance(info, dict), f"manifest lacks {name} pixel metadata")
            _require(info.get("shape") == shape, f"manifest {name} pixel shape mismatch")
            _require(float(info.get("std", 0.0)) >= 1.0, f"manifest {name} pixels are blank")
    return metadata


def validate_replay(
    path: Path,
    *,
    dataset: Path,
    expected_demos: int,
    state_tolerance: float = 0.01,
    velocity_tolerance: float = 0.02,
    require_pixels: bool = False,
    allow_physical_success_only: bool = False,
    allow_formal_failures: bool = False,
    minimum_successes: int | None = None,
) -> dict[str, Any]:
    _require(path.is_file(), f"replay result does not exist: {path}")
    result = json.loads(path.read_text(encoding="utf-8"))
    _require(result.get("stage") == "mimic_replay", "replay result has wrong stage")
    _require(int(result.get("num_demos", -1)) == expected_demos,
             f"replay num_demos != {expected_demos}")
    _require(Path(str(result.get("dataset_file", ""))).name == dataset.name,
             "replay result references another dataset")
    physical_success_only = bool(result.get("physical_success_only", False))
    if physical_success_only:
        _require(
            allow_physical_success_only,
            "physical-success-only replay is not allowed for this stage",
        )
        _require(
            bool(result.get("replay_from_reset")),
            "physical-success-only replay must start from reset",
        )
        _require(
            bool(result.get("preserve_reset_object_state")),
            "physical-success-only replay must preserve reset object state",
        )
        _require(
            bool(result.get("reencode_targets")),
            "physical-success-only replay must re-encode canonical targets",
        )
    else:
        _require(float(result.get("state_tolerance", state_tolerance)) <= state_tolerance + 1e-12,
                 "replay state tolerance is looser than the required gate")
        _require(float(result.get("velocity_tolerance", velocity_tolerance)) <= velocity_tolerance + 1e-12,
                 "replay velocity tolerance is looser than the required gate")
    demos = result.get("demos")
    _require(isinstance(demos, list) and len(demos) == expected_demos,
             "replay demo result count mismatch")
    successful_demos = sum(
        1 for demo in demos if isinstance(demo, dict) and bool(demo.get("formal_success"))
    )
    all_formal_success = bool(result.get("all_formal_success"))
    _require(
        all_formal_success == (successful_demos == expected_demos),
        "replay all_formal_success does not match per-demo results",
    )
    if not all_formal_success:
        _require(
            allow_formal_failures,
            "replay formal success is false",
        )
    if minimum_successes is not None:
        _require(
            successful_demos >= minimum_successes,
            f"replay successes {successful_demos} < minimum {minimum_successes}",
        )
    for index, demo in enumerate(demos):
        if expected_demos == 1:
            _require(
                isinstance(demo.get("demo"), str)
                and str(demo.get("demo")).startswith("demo_"),
                "single-demo replay name is invalid",
            )
        else:
            _require(demo.get("demo") == f"demo_{index}", "replay demos are not contiguous")
        formal_success = bool(demo.get("formal_success"))
        if not formal_success:
            _require(
                allow_formal_failures,
                f"demo_{index} replay failed success",
            )
            _require(
                bool(str(demo.get("failure_reason", "")).strip()),
                f"demo_{index} replay failure has no reason",
            )
            continue
        if not physical_success_only:
            _require(float(demo.get("max_state_error", math.inf)) <= state_tolerance,
                     f"demo_{index} state error exceeds gate")
            _require(float(demo.get("max_velocity_error", math.inf)) <= velocity_tolerance,
                     f"demo_{index} velocity error exceeds gate")
        if index == 0 and require_pixels:
            pixels = demo.get("pixels", {})
            for name in ("global", "scene", "wrist"):
                info = pixels.get(name)
                _require(isinstance(info, dict), f"demo_0 lacks {name} pixel evidence")
                declared_pixel_path = str(info.get("path", ""))
                pixel_path = _host_artifact_path(declared_pixel_path)
                _require(pixel_path.is_file(),
                         f"pixel evidence missing: {declared_pixel_path}")
                _require(float(info.get("std", 0.0)) >= 1.0,
                         f"{name} pixel evidence is blank")
    return result


def _validate_source_artifacts(
    dataset_file: Path,
    manifest_file: Path,
    *,
    expected_demos: int,
    expected_source_kind: str | None = None,
    require_pixels: bool = False,
) -> dict[str, Any]:
    summaries = validate_dataset(
        dataset_file,
        stage="source",
        expected_demos=expected_demos,
    )
    stage = _source_stage_from_manifest(manifest_file)
    return validate_manifest(
        manifest_file,
        stage=stage,
        expected_demos=expected_demos,
        expected_source_kind=expected_source_kind,
        dataset_summaries=summaries,
        dataset_file=dataset_file,
        require_pixels=require_pixels,
    )


def validate_all(args: argparse.Namespace) -> dict[str, Any]:
    if args.stage == "source":
        summaries = validate_dataset(
            args.dataset_file, stage="source", expected_demos=args.expected_demos
        )
        stage = _source_stage_from_manifest(args.manifest_file)
        metadata = validate_manifest(
            args.manifest_file,
            stage=stage,
            expected_demos=args.expected_demos,
            expected_source_kind=args.expected_source_kind,
            dataset_summaries=summaries,
            dataset_file=args.dataset_file,
        )
        return {"dataset": str(args.dataset_file), "demos": summaries, "manifest_stage": metadata["stage"]}
    if args.stage == "annotation":
        summaries = validate_dataset(args.dataset_file, stage="annotation", expected_demos=args.expected_demos, require_datagen_info=True)
        metadata = validate_manifest(args.manifest_file, stage="mimic_annotation", expected_demos=args.expected_demos, input_file=args.input_file, expected_source_kind=args.expected_source_kind)
        return {"dataset": str(args.dataset_file), "demos": summaries, "manifest_stage": metadata["stage"]}
    if args.stage == "generation":
        summaries = validate_dataset(args.dataset_file, stage="generation", expected_demos=args.expected_demos, require_datagen_info=True)
        metadata = validate_manifest(args.manifest_file, stage="mimic_generation", expected_demos=args.expected_demos, input_file=args.input_file, require_official=True, require_nonzero_offset=True, expected_source_kind=args.expected_source_kind)
        return {"dataset": str(args.dataset_file), "demos": summaries, "manifest_stage": metadata["stage"]}
    if args.stage == "replay":
        return validate_replay(
            args.replay_file,
            dataset=args.dataset_file,
            expected_demos=args.expected_demos,
            require_pixels=args.require_pixels,
            allow_physical_success_only=args.allow_physical_success_only,
            allow_formal_failures=args.allow_formal_failures,
            minimum_successes=args.minimum_successes,
        )

    _require(args.source_one_file is not None and args.source_one_manifest is not None, "all requires source-one artifacts")
    _require(args.source_one_replay is not None, "all requires source-one replay")
    _require(args.source_ten_file is not None and args.source_ten_manifest is not None, "all requires source-ten artifacts")
    _require(args.source_ten_replay is not None, "all requires source-ten replay")
    _require(args.annotated_file is not None and args.annotated_manifest is not None, "all requires annotation artifacts")
    _require(args.generated_one_file is not None and args.generated_one_manifest is not None and args.generated_one_replay is not None, "all requires generated-one artifacts")
    _require(args.generated_ten_file is not None and args.generated_ten_manifest is not None and args.generated_ten_replay is not None, "all requires generated-ten artifacts")
    source_one = _validate_source_artifacts(
        args.source_one_file,
        args.source_one_manifest,
        expected_demos=1,
        require_pixels=True,
    )
    validate_replay(args.source_one_replay, dataset=args.source_one_file, expected_demos=1)
    source_ten = _validate_source_artifacts(
        args.source_ten_file,
        args.source_ten_manifest,
        expected_demos=10,
        require_pixels=True,
    )
    _require(
        source_one["source_kind"] == source_ten["source_kind"],
        "source-one and source-ten use different source_kind values",
    )
    validate_replay(args.source_ten_replay, dataset=args.source_ten_file, expected_demos=10)
    validate_dataset(args.annotated_file, stage="annotation", expected_demos=10, require_datagen_info=True)
    validate_manifest(args.annotated_manifest, stage="mimic_annotation", expected_demos=10, input_file=args.source_ten_file, expected_source_kind=source_ten["source_kind"])
    validate_dataset(args.generated_one_file, stage="generation", expected_demos=1, require_datagen_info=True)
    validate_manifest(args.generated_one_manifest, stage="mimic_generation", expected_demos=1, input_file=args.annotated_file, require_official=True, require_nonzero_offset=True, expected_source_kind=source_ten["source_kind"])
    validate_replay(
        args.generated_one_replay,
        dataset=args.generated_one_file,
        expected_demos=1,
        require_pixels=True,
        allow_physical_success_only=True,
    )
    validate_dataset(args.generated_ten_file, stage="generation", expected_demos=10, require_datagen_info=True)
    validate_manifest(args.generated_ten_manifest, stage="mimic_generation", expected_demos=10, input_file=args.annotated_file, require_official=True, require_nonzero_offset=True, expected_source_kind=source_ten["source_kind"])
    validate_replay(
        args.generated_ten_replay,
        dataset=args.generated_ten_file,
        expected_demos=10,
        # generated-ten is the physical replay batch; the generated-one
        # replay above owns the required scene/wrist pixel check.  The 100-demo batch adds
        # dedicated multi-target video evidence instead of initializing ten
        # render products in a single acceptance manifest.
        require_pixels=False,
        allow_physical_success_only=True,
    )
    return {"source_one": 1, "source_ten": 10, "annotated": 10, "generated_one": 1, "generated_ten": 10,
            "source_one_replay": str(args.source_one_replay), "source_ten_replay": str(args.source_ten_replay),
            "generated_one_replay": str(args.generated_one_replay), "generated_ten_replay": str(args.generated_ten_replay)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("source", "annotation", "generation", "replay", "all"), required=True)
    parser.add_argument("--dataset-file", type=Path)
    parser.add_argument("--manifest-file", type=Path)
    parser.add_argument("--input-file", type=Path)
    parser.add_argument("--replay-file", type=Path)
    parser.add_argument("--require-pixels", action="store_true")
    parser.add_argument(
        "--allow-physical-success-only",
        action="store_true",
        help="allow the explicit generated-Mimic physical-success replay mode",
    )
    parser.add_argument(
        "--allow-formal-failures",
        action="store_true",
        help="accept recorded formal failures when validating a fixed replay sample",
    )
    parser.add_argument(
        "--minimum-successes",
        type=int,
        help="minimum successful demos when formal failures are explicitly allowed",
    )
    parser.add_argument("--expected-demos", type=int)
    parser.add_argument(
        "--expected-source-kind",
        choices=SOURCE_KINDS,
        help="require the manifest to carry this explicit source provenance",
    )
    parser.add_argument("--source-one-file", type=Path)
    parser.add_argument("--source-one-manifest", type=Path)
    parser.add_argument("--source-one-replay", type=Path)
    parser.add_argument("--source-ten-file", type=Path)
    parser.add_argument("--source-ten-manifest", type=Path)
    parser.add_argument("--source-ten-replay", type=Path)
    parser.add_argument("--annotated-file", type=Path)
    parser.add_argument("--annotated-manifest", type=Path)
    parser.add_argument("--generated-one-file", type=Path)
    parser.add_argument("--generated-one-manifest", type=Path)
    parser.add_argument("--generated-one-replay", type=Path)
    parser.add_argument("--generated-ten-file", type=Path)
    parser.add_argument("--generated-ten-manifest", type=Path)
    parser.add_argument("--generated-ten-replay", type=Path)
    args = parser.parse_args()
    if args.stage != "all":
        for name in ("dataset_file", "manifest_file", "expected_demos"):
            if getattr(args, name) is None:
                parser.error(f"--{name.replace('_', '-')} is required for {args.stage}")
        if args.stage == "generation" and args.input_file is None:
            parser.error("--input-file is required for generation")
        if args.stage == "replay" and args.replay_file is None:
            parser.error("--replay-file is required for replay")
    if args.expected_demos is not None and args.expected_demos < 1:
        parser.error("--expected-demos must be positive")
    if args.minimum_successes is not None and args.minimum_successes < 0:
        parser.error("--minimum-successes must be non-negative")
    return args


def main() -> int:
    args = parse_args()
    try:
        result = validate_all(args)
    except (ValidationError, OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"RM75_MIMIC_VALIDATE_FAILURE {exc}")
        return 1
    print("RM75_MIMIC_VALIDATE_OK " + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
