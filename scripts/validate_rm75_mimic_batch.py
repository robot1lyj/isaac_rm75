#!/usr/bin/env python3
"""Validate the D2C generated batch, fixed replay sample, and video evidence."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from validate_rm75_mimic_pipeline import (  # noqa: E402
    ENV_ID,
    ValidationError,
    _host_artifact_path,
    _require,
    validate_dataset,
    validate_manifest,
    validate_replay,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-file", type=Path, required=True)
    parser.add_argument("--manifest-file", type=Path, required=True)
    parser.add_argument("--sample-file", type=Path, required=True)
    parser.add_argument("--sample-selection", type=Path, required=True)
    parser.add_argument("--video-selection", type=Path, required=True)
    parser.add_argument("--video-report-dir", type=Path, required=True)
    parser.add_argument("--video-dir", type=Path, required=True)
    parser.add_argument("--expected-demos", type=int, default=100)
    parser.add_argument("--sample-count", type=int, default=10)
    parser.add_argument("--minimum-successes", type=int, default=8)
    parser.add_argument(
        "--expected-source-kind",
        choices=("scripted", "vr_teleop"),
        help="require this source provenance in the generated manifest",
    )
    args = parser.parse_args()
    if args.expected_demos < 1 or args.sample_count < 1:
        parser.error("demo counts must be positive")
    if not 0 <= args.minimum_successes <= args.sample_count:
        parser.error("minimum successes must be within the sample count")
    return args


def _load_json(path: Path) -> dict[str, object]:
    _require(path.is_file(), f"JSON artifact does not exist: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(value, dict), f"JSON artifact is not an object: {path}")
    return value


def _validate_sample(
    args: argparse.Namespace,
    manifest: dict[str, object],
) -> dict[str, object]:
    selection = _load_json(args.sample_selection)
    _require(selection.get("stage") == "mimic_replay_sample_selection", "wrong sample selection stage")
    _require(selection.get("env_id") == ENV_ID, "sample selection env_id is not RM75 Mimic")
    _require(Path(str(selection.get("dataset_file", ""))).name == args.dataset_file.name,
             "sample selection references another dataset")
    indices = selection.get("indices")
    _require(isinstance(indices, list) and len(indices) == args.sample_count, "sample selection count mismatch")
    indices = [int(index) for index in indices]
    _require(len(set(indices)) == args.sample_count, "sample selection contains duplicate indices")
    _require(all(0 <= index < args.expected_demos for index in indices), "sample index is out of range")

    sample = validate_replay(
        args.sample_file,
        dataset=args.dataset_file,
        expected_demos=args.sample_count,
        allow_physical_success_only=True,
        allow_formal_failures=True,
        minimum_successes=args.minimum_successes,
    )
    sample_info = sample.get("sample")
    _require(isinstance(sample_info, dict), "sample replay lacks sample provenance")
    _require(int(sample_info.get("seed", -1)) == int(selection.get("seed", -2)),
             "sample replay seed disagrees with selection")
    _require([int(index) for index in sample_info.get("indices", [])] == indices,
             "sample replay indices disagree with selection")
    return {
        "indices": indices,
        "requested": args.sample_count,
        "successful": int(sample.get("successful_demos", 0)),
        "failed": int(sample.get("failed_demos", 0)),
        "seed": int(selection["seed"]),
    }


def _validate_videos(
    args: argparse.Namespace,
    manifest: dict[str, object],
) -> dict[str, object]:
    selection = _load_json(args.video_selection)
    _require(selection.get("stage") == "mimic_video_selection", "wrong video selection stage")
    _require(selection.get("env_id") == ENV_ID, "video selection env_id is not RM75 Mimic")
    indices = selection.get("indices")
    _require(isinstance(indices, list) and len(indices) == 2, "video selection must contain two demos")
    indices = [int(index) for index in indices]
    _require(indices[0] != indices[1], "video targets are not distinct")
    _require(all(0 <= index < args.expected_demos for index in indices), "video index is out of range")
    _require(selection.get("camera") == "scene_camera_global_view", "videos are not from the independent global scene camera")

    demos = manifest.get("demos")
    _require(isinstance(demos, list) and len(demos) == args.expected_demos, "generation manifest demos are incomplete")
    offsets = []
    for index in indices:
        demo = demos[index]
        _require(isinstance(demo, dict), f"demo_{index} metadata is invalid")
        offset = demo.get("reset_offset")
        _require(isinstance(offset, dict), f"demo_{index} lacks reset_offset")
        offsets.append((float(offset.get("x_m", 0.0)), float(offset.get("y_m", 0.0))))
    distance = math.hypot(offsets[0][0] - offsets[1][0], offsets[0][1] - offsets[1][1])
    _require(distance > 1e-6, "video target positions are effectively identical")

    reports = []
    for index in indices:
        report_path = args.video_report_dir / f"demo_{index}.json"
        video_path = args.video_dir / f"demo_{index}.mp4"
        report = validate_replay(
            report_path,
            dataset=args.dataset_file,
            expected_demos=1,
            allow_physical_success_only=True,
        )
        demo = report["demos"][0]
        _require(isinstance(demo, dict), f"video report demo_{index} is invalid")
        video = demo.get("video")
        _require(isinstance(video, dict), f"video report demo_{index} lacks video metadata")
        _require(video.get("camera") == "scene", f"video report demo_{index} is not a scene/global view")
        _require(int(video.get("frames", 0)) >= 2, f"video report demo_{index} has too few frames")
        reported_path = _host_artifact_path(str(video.get("path", "")))
        _require(reported_path == video_path, f"video report path mismatch for demo_{index}")
        _require(video_path.is_file() and video_path.stat().st_size > 0, f"video file is missing: {video_path}")
        reports.append({"demo": index, "frames": int(video["frames"]), "path": str(video_path)})
    return {"indices": indices, "target_xy_distance_m": distance, "videos": reports}


def main() -> int:
    args = parse_args()
    try:
        validate_dataset(
            args.dataset_file,
            stage="generation",
            expected_demos=args.expected_demos,
            require_datagen_info=True,
        )
        manifest = validate_manifest(
            args.manifest_file,
            stage="mimic_generation",
            expected_demos=args.expected_demos,
            input_file=None,
            require_official=True,
            require_nonzero_offset=False,
            expected_source_kind=args.expected_source_kind,
        )
        sample = _validate_sample(args, manifest)
        videos = _validate_videos(args, manifest)
        result = {
            "dataset": str(args.dataset_file),
            "demos": args.expected_demos,
            "sample": sample,
            "videos": videos,
        }
        print("RM75_MIMIC_BATCH_VALIDATE_OK " + json.dumps(result, sort_keys=True))
        return 0
    except (OSError, TypeError, ValueError, KeyError, json.JSONDecodeError, ValidationError) as exc:
        print(f"RM75_MIMIC_BATCH_VALIDATE_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
