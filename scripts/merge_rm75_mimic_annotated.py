#!/usr/bin/env python3
"""Merge one-demo official annotation outputs into the ten-demo input set."""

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
    parser.add_argument("--source-file", type=Path, required=True)
    parser.add_argument("--output-file", type=Path, required=True)
    parser.add_argument("--manifest-file", type=Path, required=True)
    args = parser.parse_args()
    if len(args.input) != 10:
        parser.error("--input must be supplied exactly 10 times")
    if args.output_file.exists() or args.manifest_file.exists():
        parser.error("refusing to overwrite merged annotation artifacts")
    return args


def main() -> int:
    args = parse_args()
    import h5py

    try:
        parts = sorted(args.input, key=lambda path: path.name)
        entries: list[tuple[int, Path, dict[str, object]]] = []
        source_kind = None
        for fallback, path in enumerate(parts):
            _require(path.stem == f"demo_{fallback}",
                     f"annotation part names must be demo_0..demo_9: {path.name}")
            metadata = validate_manifest(
                path.with_suffix(".json"),
                stage="mimic_annotation",
                expected_demos=1,
                expected_source_kind=source_kind,
            )
            if source_kind is None:
                source_kind = str(metadata["source_kind"])
            validate_dataset(
                path,
                stage="annotation",
                expected_demos=1,
                require_datagen_info=True,
            )
            demos = metadata.get("demos")
            _require(isinstance(demos, list) and len(demos) == 1,
                     f"annotation manifest must contain one demo: {path}")
            source_demo = demos[0]
            _require(isinstance(source_demo, dict), f"annotation demo is not an object: {path}")
            entries.append((fallback, path, metadata))

        entries.sort(key=lambda item: item[0])
        indices = [item[0] for item in entries]
        _require(indices == list(range(10)), f"annotation source indices are not contiguous: {indices}")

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
                    _require(names == ["demo_0"], f"{path} does not contain only demo_0")
                    part_data.copy("demo_0", data, name=f"demo_{index}")
            data.attrs["total"] = sum(
                int(data[name].attrs["num_samples"])
                for name in data.keys()
            )

        summaries = validate_dataset(
            args.output_file,
            stage="annotation",
            expected_demos=10,
            require_datagen_info=True,
        )
        first_metadata = entries[0][2]
        _require(source_kind is not None, "annotation merge did not resolve source_kind")
        production_region = first_metadata.get("production_region")
        source_anchor_offsets = first_metadata.get("source_anchor_offsets")
        for _, _, metadata in entries[1:]:
            _require(
                metadata.get("production_region") == production_region,
                "annotation parts do not share one production region",
            )
            _require(
                metadata.get("source_anchor_offsets") == source_anchor_offsets,
                "annotation parts do not share one source-anchor set",
            )
        demos: list[dict[str, object]] = []
        offsets: list[dict[str, float]] = []
        for index, _, metadata in entries:
            item = dict(metadata["demos"][0])  # type: ignore[index]
            item["source_demo"] = f"demo_{index}"
            item["annotated_demo"] = f"demo_{index}"
            item["isolated_annotation_manifest"] = str(
                parts[index].with_suffix(".json").resolve()
            )
            demos.append(item)
            source_offsets = metadata.get("reset_object_offsets")
            if isinstance(source_offsets, list) and source_offsets:
                offset = source_offsets[0]
                if isinstance(offset, dict):
                    offsets.append({
                        "x_m": float(offset.get("x_m", 0.0)),
                        "y_m": float(offset.get("y_m", 0.0)),
                        "yaw_rad": float(offset.get("yaw_rad", 0.0)),
                    })

        _require(len(offsets) == 10, f"annotation offsets are incomplete: {len(offsets)}")
        manifest = {
            "schema_version": 1,
            "stage": "mimic_annotation",
            "source_kind": source_kind,
            "provenance": (
                "scripted_physical_success_isolated_processes_official_annotation"
                if source_kind == "scripted"
                else "vr_teleop_recorder_official_annotation"
            ),
            "env_id": ENV_ID,
            "scene": first_metadata.get("scene"),
            "settle_steps": first_metadata.get("settle_steps"),
            "input_file": str(args.source_file.resolve()),
            "output_file": str(args.output_file.resolve()),
            "num_demos": len(summaries),
            "isolated_process_per_demo": True,
            "official_api": first_metadata.get("official_api", {}),
            "source_provenance": first_metadata.get("source_provenance"),
            "source_manifests": [
                str(path.with_suffix(".json").resolve()) for path in parts
            ],
            "production_manifest": first_metadata.get("production_manifest"),
            "production_region": production_region,
            "source_anchor_offsets": source_anchor_offsets,
            "source_anchor_successes": first_metadata.get("source_anchor_successes"),
            "reset_sampling": first_metadata.get("reset_sampling"),
            "reset_object_offsets": offsets,
            "demos": demos,
        }
        args.manifest_file.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        validate_manifest(
            args.manifest_file,
            stage="mimic_annotation",
            expected_demos=10,
            input_file=args.source_file,
            expected_source_kind=source_kind,
        )
        print(
            "RM75_MIMIC_ANNOTATION_MERGE_OK "
            + json.dumps(
                {
                    "dataset": str(args.output_file),
                    "manifest": str(args.manifest_file),
                    "demos": len(summaries),
                },
                sort_keys=True,
            )
        )
        return 0
    except (ValidationError, OSError, TypeError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"RM75_MIMIC_ANNOTATION_MERGE_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
