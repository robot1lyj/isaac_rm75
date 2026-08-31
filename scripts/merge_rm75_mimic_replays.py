#!/usr/bin/env python3
"""Combine isolated per-demo replay reports for one merged source dataset.

PhysX contact history is process-local in this scene.  The source generator
therefore records each source demo in its own Isaac Sim process, and this utility
combines the already-validated one-demo replay reports without synthesizing
any trajectory or changing their gate results.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


STATE_TOLERANCE = 0.01
VELOCITY_TOLERANCE = 0.02


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", required=True)
    parser.add_argument("--dataset-file", type=Path, required=True)
    parser.add_argument("--manifest-file", type=Path, required=True)
    parser.add_argument("--output-file", type=Path, required=True)
    parser.add_argument("--expected-demos", type=int, default=10)
    parser.add_argument(
        "--allow-failures",
        action="store_true",
        help="retain formal-failure reports for a fixed-size sample",
    )
    parser.add_argument(
        "--minimum-successes",
        type=int,
        help="minimum successful reports when --allow-failures is used",
    )
    parser.add_argument("--sample-seed", type=int)
    parser.add_argument("--sample-index", type=int, action="append")
    args = parser.parse_args()
    if args.expected_demos < 1:
        parser.error("--expected-demos must be positive")
    if len(args.input) != args.expected_demos:
        parser.error(
            f"--input must be supplied exactly {args.expected_demos} times"
        )
    if args.allow_failures and args.minimum_successes is None:
        parser.error("--minimum-successes is required with --allow-failures")
    if args.minimum_successes is not None and not 0 <= args.minimum_successes <= args.expected_demos:
        parser.error("--minimum-successes must be within the expected demo count")
    if args.sample_index is not None:
        if args.sample_seed is None:
            parser.error("--sample-seed is required with --sample-index")
        if len(args.sample_index) != args.expected_demos:
            parser.error("--sample-index count must equal --expected-demos")
    if args.output_file.exists():
        parser.error(f"refusing to overwrite replay report: {args.output_file}")
    return args


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _load_report(path: Path, *, allow_failures: bool) -> dict[str, object]:
    _require(path.is_file(), f"replay report does not exist: {path}")
    report = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(report, dict), f"replay report is not an object: {path}")
    _require(report.get("stage") == "mimic_replay", f"wrong replay stage: {path}")
    _require(int(report.get("num_demos", -1)) == 1, f"replay is not one-demo: {path}")
    demos = report.get("demos")
    _require(isinstance(demos, list) and len(demos) == 1, f"replay demo count is not one: {path}")
    demo = demos[0]
    _require(isinstance(demo, dict), f"replay demo is not an object: {path}")
    formal_success = bool(demo.get("formal_success"))
    _require(
        bool(report.get("all_formal_success")) == formal_success,
        f"replay success summary disagrees with demo: {path}",
    )
    if not formal_success:
        _require(allow_failures, f"replay demo failed: {path}")
        _require(
            bool(str(demo.get("failure_reason", "")).strip()),
            f"replay failure has no reason: {path}",
        )
    physical_success_only = bool(report.get("physical_success_only"))
    if physical_success_only:
        _require(bool(report.get("replay_from_reset")),
                 f"physical-success-only replay must start from reset: {path}")
        _require(bool(report.get("preserve_reset_object_state")),
                 f"physical-success-only replay must preserve reset object state: {path}")
        _require(bool(report.get("reencode_targets")),
                 f"physical-success-only replay must re-encode targets: {path}")
    else:
        _require(float(demo.get("max_state_error", 1.0)) <= STATE_TOLERANCE,
                 f"replay state error exceeds gate: {path}")
        _require(float(demo.get("max_velocity_error", 1.0)) <= VELOCITY_TOLERANCE,
                 f"replay velocity error exceeds gate: {path}")
    return report


def main() -> int:
    args = parse_args()
    try:
        input_paths = sorted(args.input, key=lambda value: value.name)
        reports = [
            _load_report(path, allow_failures=args.allow_failures)
            for path in input_paths
        ]
        demos: list[dict[str, object]] = []
        for index, report in enumerate(reports):
            demo = dict(report["demos"][0])  # type: ignore[index]
            demo["original_demo"] = demo.get("demo")
            demo["demo"] = f"demo_{index}"
            demo["isolated_replay_report"] = str(input_paths[index].resolve())
            demos.append(demo)
        first = reports[0]
        physical_success_only = bool(first.get("physical_success_only"))
        _require(
            all(bool(report.get("physical_success_only")) == physical_success_only for report in reports),
            "replay reports mix strict and physical-success-only modes",
        )
        successful_demos = sum(
            1 for demo in demos if bool(demo.get("formal_success"))
        )
        required_successes = (
            args.minimum_successes
            if args.minimum_successes is not None
            else args.expected_demos
        )
        _require(
            successful_demos >= required_successes,
            f"replay successes {successful_demos} below required "
            f"{required_successes}",
        )
        result = {
            "schema_version": 1,
            "stage": "mimic_replay",
            "env_id": first.get("env_id"),
            "scene": first.get("scene"),
            "dataset_file": str(args.dataset_file.resolve()),
            "manifest_file": str(args.manifest_file.resolve()),
            "num_demos": len(demos),
            "state_tolerance": STATE_TOLERANCE,
            "velocity_tolerance": VELOCITY_TOLERANCE,
            "warmup_settle_steps": first.get("warmup_settle_steps"),
            "replay_from_reset": bool(first.get("replay_from_reset")),
            "preserve_reset_object_state": bool(first.get("preserve_reset_object_state")),
            "restore_recorded_reset_state": bool(first.get("restore_recorded_reset_state")),
            "reencode_targets": bool(first.get("reencode_targets")),
            "physical_success_only": physical_success_only,
            "isolated_process_per_demo": True,
            "all_formal_success": successful_demos == len(demos),
            "successful_demos": successful_demos,
            "failed_demos": len(demos) - successful_demos,
            "minimum_successes": args.minimum_successes,
            "allow_failures": args.allow_failures,
            "demos": demos,
        }
        if args.sample_index is not None:
            result["sample"] = {
                "seed": args.sample_seed,
                "indices": args.sample_index,
            }
        args.output_file.parent.mkdir(parents=True, exist_ok=True)
        args.output_file.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(
            "RM75_MIMIC_REPLAY_MERGE_OK "
            + json.dumps(
                {
                    "dataset": str(args.dataset_file),
                    "result": str(args.output_file),
                    "demos": len(demos),
                },
                sort_keys=True,
            )
        )
        return 0
    except (OSError, TypeError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"RM75_MIMIC_REPLAY_MERGE_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
