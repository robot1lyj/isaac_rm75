#!/usr/bin/env python3
"""Merge independently recorded RM75 source episodes into one HDF5.

Each input file must contain one episode exported by the Isaac Lab
``RecorderManager``.  This utility only copies those already-recorded HDF5
groups; it never creates actions, states, or canonical pose arrays.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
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
    parser.add_argument("--output-file", type=Path, required=True)
    parser.add_argument("--manifest-file", type=Path, required=True)
    args = parser.parse_args()
    if len(args.input) < 1 or len(args.input) > 10:
        parser.error("--input must be supplied between 1 and 10 times")
    if args.output_file.suffix != ".hdf5":
        parser.error("--output-file must use the .hdf5 suffix")
    if args.output_file.exists() or args.manifest_file.exists():
        parser.error("refusing to overwrite merged source artifacts")
    return args


def _source_index(metadata: dict[str, object], fallback: int) -> int:
    demos = metadata.get("demos")
    if isinstance(demos, list) and len(demos) == 1 and isinstance(demos[0], dict):
        value = demos[0].get("source_index", fallback)
    else:
        value = fallback
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"source_index is not an integer: {value!r}") from exc


def main() -> int:
    args = parse_args()
    import h5py

    parts = sorted(args.input, key=lambda path: path.name)
    entries: list[tuple[int, Path, dict[str, object]]] = []
    try:
        for fallback, path in enumerate(parts):
            manifest_path = path.with_suffix(".json")
            validate_dataset(path, stage="source", expected_demos=1)
            metadata = validate_manifest(
                manifest_path,
                stage="scripted_source",
                expected_demos=1,
                require_pixels=True,
            )
            index = _source_index(metadata, fallback)
            _require(0 <= index < 10, f"source_index {index} is outside P4 [0, 10)")
            entries.append((index, path, metadata))

        entries.sort(key=lambda item: item[0])
        indices = [item[0] for item in entries]
        _require(indices == list(range(len(entries))), f"source indices are not contiguous: {indices}")
        _require(len(entries) == 10, f"ten-source merge requires 10 parts, got {len(entries)}")

        args.output_file.parent.mkdir(parents=True, exist_ok=True)
        with h5py.File(args.output_file, "w") as merged:
            with h5py.File(entries[0][1], "r") as first:
                first_data = first["data"]
                data = merged.create_group("data")
                for key, value in first_data.attrs.items():
                    data.attrs[key] = value
            for index, path, _ in entries:
                with h5py.File(path, "r") as part:
                    part_data = part["data"]
                    names = sorted(part_data.keys())
                    _require(names == ["demo_0"], f"{path} does not contain only demo_0")
                    part_data.copy("demo_0", data, name=f"demo_{index}")
            data.attrs["total"] = sum(
                int(data[name].attrs["num_samples"])
                for name in data.keys()
            )

        # Re-run the durable contract against the assembled file before the
        # manifest becomes resumable.
        summaries = validate_dataset(args.output_file, stage="source", expected_demos=10)
        first_metadata = entries[0][2]
        production_region = first_metadata.get("production_region")
        source_anchor_offsets = first_metadata.get("source_anchor_offsets")
        for _, _, metadata in entries[1:]:
            _require(
                metadata.get("production_region") == production_region,
                "source parts do not share one production region",
            )
            _require(
                metadata.get("source_anchor_offsets") == source_anchor_offsets,
                "source parts do not share one source-anchor set",
            )
        demos: list[dict[str, object]] = []
        offsets: list[dict[str, float]] = []
        total_attempts = 0
        for index, path, metadata in entries:
            source_demo = dict(metadata["demos"][0])  # type: ignore[index]
            source_demo["demo"] = f"demo_{index}"
            source_demo["source_dataset"] = str(path.resolve())
            demos.append(source_demo)
            offset = source_demo.get("reset_offset", {})
            if isinstance(offset, dict):
                offsets.append(
                    {
                        "x_m": float(offset.get("x_m", 0.0)),
                        "y_m": float(offset.get("y_m", 0.0)),
                        "yaw_rad": float(offset.get("yaw_rad", 0.0)),
                    }
                )
            total_attempts += int(metadata.get("attempts", 0))
        _require(total_attempts <= 30, f"ten-source merge uses {total_attempts} attempts (>30)")

        manifest = {
            "schema_version": 1,
            "stage": "scripted_source",
            "script_version": first_metadata.get("script_version", "rm75-scripted-grasp-v1"),
            "source_kind": "scripted",
            "provenance": "scripted_physical_success_isolated_processes",
            "env_id": ENV_ID,
            "scene": first_metadata.get("scene"),
            "dataset_file": str(args.output_file.resolve()),
            "seed": first_metadata.get("seed"),
            "num_demos": len(summaries),
            "start_index": 0,
            "attempts": total_attempts,
            "attempt_limit": first_metadata.get("attempt_limit", 30),
            "settle_steps": first_metadata.get("settle_steps"),
            "post_settle_object_reset": bool(first_metadata.get("post_settle_object_reset")),
            "object_randomization": first_metadata.get("object_randomization", False),
            "isolated_process_per_demo": True,
            "production_manifest": first_metadata.get("production_manifest"),
            "production_region": production_region,
            "source_anchor_offsets": source_anchor_offsets,
            "source_anchor_successes": first_metadata.get("source_anchor_successes"),
            "reset_sampling": "frozen_source_anchors"
            if production_region is not None
            else "legacy_sequence",
            "reset_object_offsets": offsets,
            "script_config": first_metadata.get("script_config", {}),
            "demos": demos,
        }
        args.manifest_file.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(
            "RM75_MIMIC_SOURCE_MERGE_OK "
            + json.dumps(
                {
                    "dataset": str(args.output_file),
                    "manifest": str(args.manifest_file),
                    "demos": len(summaries),
                    "attempts": total_attempts,
                },
                sort_keys=True,
            )
        )
        return 0
    except (ValidationError, OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"RM75_MIMIC_SOURCE_MERGE_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
