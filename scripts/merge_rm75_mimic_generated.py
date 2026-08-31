#!/usr/bin/env python3
"""Merge independently generated official RM75 Mimic episodes.

The Isaac Sim scene has process-local contact history.  The official
DataGenerator is therefore run once per output demo, and this utility only
copies those already-generated HDF5 groups into one durable multi-demo file.
It never synthesizes actions, states, or datagen information.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from validate_rm75_mimic_pipeline import (  # noqa: E402
    ENV_ID,
    ValidationError,
    _require,
    validate_dataset,
    validate_manifest,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", required=True)
    parser.add_argument("--source-file", type=Path, required=True)
    parser.add_argument("--output-file", type=Path, required=True)
    parser.add_argument("--manifest-file", type=Path, required=True)
    parser.add_argument(
        "--expected-demos",
        type=int,
        help="expected number of isolated generated demos (defaults to input count)",
    )
    args = parser.parse_args()
    if not args.input:
        parser.error("--input must be supplied at least once")
    if args.expected_demos is not None and args.expected_demos < 1:
        parser.error("--expected-demos must be positive")
    if args.expected_demos is not None and len(args.input) != args.expected_demos:
        parser.error(
            f"--input must be supplied exactly {args.expected_demos} times"
        )
    if args.output_file.exists() or args.manifest_file.exists():
        parser.error("refusing to overwrite merged generated artifacts")
    return args


def _single_demo_metadata(metadata: dict[str, object], path: Path) -> dict[str, object]:
    demos = metadata.get("demos")
    _require(isinstance(demos, list) and len(demos) == 1,
             f"generated manifest must contain one demo: {path}")
    demo = demos[0]
    _require(isinstance(demo, dict), f"generated demo is not an object: {path}")
    return demo


def _part_index(path: Path) -> int:
    match = re.fullmatch(r"demo_(\d+)", path.stem)
    if match is None:
        raise ValidationError(f"generated part must be named demo_<index>: {path.name}")
    return int(match.group(1))


def _minimum_unique_targets(expected_demos: int) -> int:
    if expected_demos >= 100:
        return 20
    if expected_demos >= 10:
        return 5
    return 1


def main() -> int:
    args = parse_args()
    import h5py

    try:
        expected_demos = args.expected_demos or len(args.input)
        parts = sorted(args.input, key=_part_index)
        entries: list[tuple[int, Path, dict[str, object]]] = []
        source_kind = None
        for fallback, path in enumerate(parts):
            _require(
                _part_index(path) == fallback,
                f"generated part names must be demo_0..demo_{expected_demos - 1}: {path.name}",
            )
            metadata = validate_manifest(
                path.with_suffix(".json"),
                stage="mimic_generation",
                expected_demos=1,
                input_file=args.source_file,
                require_official=True,
                require_nonzero_offset=True,
                expected_source_kind=source_kind,
            )
            if source_kind is None:
                source_kind = str(metadata["source_kind"])
            validate_dataset(
                path,
                stage="generation",
                expected_demos=1,
                require_datagen_info=True,
            )
            _single_demo_metadata(metadata, path)
            entries.append((fallback, path, metadata))

        indices = [item[0] for item in entries]
        _require(indices == list(range(expected_demos)),
                 f"generated part indices are not contiguous: {indices}")

        args.output_file.parent.mkdir(parents=True, exist_ok=True)
        with h5py.File(args.output_file, "w") as merged:
            with h5py.File(entries[0][1], "r") as first:
                data = merged.create_group("data")
                for key, value in first["data"].attrs.items():
                    data.attrs[key] = value
            for index, path, _ in entries:
                with h5py.File(path, "r") as part:
                    part_data = part["data"]
                    names = sorted(part_data.keys())
                    _require(names == ["demo_0"],
                             f"{path} does not contain only demo_0")
                    part_data.copy("demo_0", data, name=f"demo_{index}")
            data.attrs["total"] = sum(
                int(data[name].attrs["num_samples"])
                for name in data.keys()
            )

        summaries = validate_dataset(
            args.output_file,
            stage="generation",
            expected_demos=expected_demos,
            require_datagen_info=True,
        )
        first_metadata = entries[0][2]
        _require(source_kind is not None, "generated merge did not resolve source_kind")
        first_api = first_metadata.get("official_api", {})
        _require(isinstance(first_api, dict), "first generated manifest lacks official_api")
        production_region = first_metadata.get("production_region")
        for _, _, metadata in entries[1:]:
            _require(
                metadata.get("production_region") == production_region,
                "generated parts do not share one production region",
            )
        offsets: list[dict[str, float]] = []
        demos: list[dict[str, object]] = []
        attempts = successes = failures = 0
        fixed_indices = []
        for index, path, metadata in entries:
            demo = dict(_single_demo_metadata(metadata, path))
            demo["demo"] = f"demo_{index}"
            demo["generated_dataset"] = str(path.resolve())
            demo["isolated_generation_manifest"] = str(
                path.with_suffix(".json").resolve()
            )
            demo["target_reset_seed"] = metadata.get("target_reset_seed")
            for field in (
                "selected_source",
                "target_pose",
                "failure_reasons",
                "attempt_log",
            ):
                if field in metadata:
                    demo[field] = metadata[field]
            demos.append(demo)
            offset = demo.get("reset_offset", {})
            _require(isinstance(offset, dict),
                     f"generated demo lacks reset_offset: {path}")
            offsets.append({
                "x_m": float(offset.get("x_m", 0.0)),
                "y_m": float(offset.get("y_m", 0.0)),
                "yaw_rad": float(offset.get("yaw_rad", 0.0)),
            })
            counters = metadata.get("counters", {})
            _require(isinstance(counters, dict),
                     f"generated manifest lacks counters: {path}")
            attempts += int(counters.get("attempts", 0))
            successes += int(counters.get("successes", 0))
            failures += int(counters.get("failures", 0))
            fixed_indices.append(metadata.get("fixed_reset_index"))

        _require(
            successes == expected_demos,
            f"generated successes are not {expected_demos}: {successes}",
        )
        _require(attempts == successes + failures,
                 f"generated counters do not balance: {attempts} != {successes}+{failures}")
        _require(
            len(offsets) == expected_demos,
            f"generated offsets are incomplete: {len(offsets)}",
        )
        if production_region is not None:
            unique_targets = {
                (round(value["x_m"], 9), round(value["y_m"], 9))
                for value in offsets
            }
            _require(
                len(unique_targets) >= _minimum_unique_targets(expected_demos),
                f"generated targets cover only {len(unique_targets)} XY positions; "
                f"expected {_minimum_unique_targets(expected_demos)}",
            )
        fixed_index = fixed_indices[0] if all(
            value == fixed_indices[0] for value in fixed_indices
        ) else None
        manifest = {
            "schema_version": 1,
            "stage": "mimic_generation",
            "source_kind": source_kind,
            "provenance": (
                "mimic_official_datagenerator_from_scripted_source_isolated_processes"
                if source_kind == "scripted"
                else "mimic_official_datagenerator_from_vr_teleop_source_isolated_processes"
            ),
            "env_id": ENV_ID,
            "scene": first_metadata.get("scene"),
            "settle_steps": first_metadata.get("settle_steps"),
            "fixed_reset_index": fixed_index,
            "input_file": str(args.source_file.resolve()),
            "output_file": str(args.output_file.resolve()),
            "num_demos": len(summaries),
            "num_envs": 1,
            "generation_num_trials": expected_demos,
            "generation_guarantee": bool(first_metadata.get("generation_guarantee")),
            "max_num_failures": first_metadata.get("max_num_failures"),
            "official_api": first_api,
            "production_manifest": first_metadata.get("production_manifest"),
            "production_region": production_region,
            "target_reset_seed": first_metadata.get("target_reset_seed"),
            "target_reset_seeds": [
                metadata.get("target_reset_seed") for _, _, metadata in entries
            ],
            "target_reset_sampling": first_metadata.get("target_reset_sampling"),
            "source_pool": str(
                first_metadata.get("source_pool", args.source_file.resolve())
            ),
            "source_provenance": first_metadata.get("source_provenance"),
            "selected_source_provenance": all(
                isinstance(demo.get("selected_source"), dict)
                for demo in demos
            ),
            "target_pose_provenance": all(
                isinstance(demo.get("target_pose"), dict) for demo in demos
            ),
            "failure_reason_provenance": all(
                isinstance(demo.get("failure_reasons"), list) for demo in demos
            ),
            "counters": {
                "successes": successes,
                "failures": failures,
                "attempts": attempts,
            },
            "isolated_process_per_demo": True,
            "reset_object_offsets": offsets,
            "demos": demos,
        }
        args.manifest_file.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        validate_manifest(
            args.manifest_file,
            stage="mimic_generation",
            expected_demos=expected_demos,
            input_file=args.source_file,
            require_official=True,
            require_nonzero_offset=True,
            expected_source_kind=source_kind,
        )
        print(
            "RM75_MIMIC_GENERATED_MERGE_OK "
            + json.dumps(
                {
                    "dataset": str(args.output_file),
                    "manifest": str(args.manifest_file),
                    "demos": len(summaries),
                    "attempts": attempts,
                    "successes": successes,
                    "failures": failures,
                },
                sort_keys=True,
            )
        )
        return 0
    except (ValidationError, OSError, TypeError, ValueError, KeyError,
            json.JSONDecodeError) as exc:
        print(f"RM75_MIMIC_GENERATED_MERGE_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
