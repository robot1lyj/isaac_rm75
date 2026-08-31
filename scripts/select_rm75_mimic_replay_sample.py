#!/usr/bin/env python3
"""Select and persist a deterministic fixed-size RM75 Mimic replay sample."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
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
    parser.add_argument("--dataset-file", type=Path, required=True)
    parser.add_argument("--manifest-file", type=Path, required=True)
    parser.add_argument("--selection-file", type=Path, required=True)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not args.dataset_file.is_file():
        parser.error(f"dataset does not exist: {args.dataset_file}")
    if not args.manifest_file.is_file():
        parser.error(f"manifest does not exist: {args.manifest_file}")
    if args.count < 1:
        parser.error("--count must be positive")
    if args.seed < 0:
        parser.error("--seed must be non-negative")
    if args.selection_file.exists() and not args.resume:
        parser.error(f"refusing to overwrite selection: {args.selection_file}")
    return args


def _load_manifest(args: argparse.Namespace) -> dict[str, object]:
    metadata = validate_manifest(
        args.manifest_file,
        stage="mimic_generation",
        expected_demos=None,
        input_file=None,
        require_official=True,
        require_nonzero_offset=False,
    )
    dataset_summaries = validate_dataset(
        args.dataset_file,
        stage="generation",
        expected_demos=int(metadata["num_demos"]),
        require_datagen_info=True,
    )
    _require(len(dataset_summaries) == int(metadata["num_demos"]), "dataset/manifest count mismatch")
    return metadata


def _validate_existing(path: Path, args: argparse.Namespace, metadata: dict[str, object]) -> dict[str, object]:
    selection = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(selection, dict), "sample selection must be a JSON object")
    _require(selection.get("stage") == "mimic_replay_sample_selection", "wrong selection stage")
    _require(selection.get("env_id") == ENV_ID, "selection env_id is not RM75 Mimic")
    _require(Path(str(selection.get("dataset_file", ""))).name == args.dataset_file.name,
             "selection references another dataset")
    _require(int(selection.get("seed", -1)) == args.seed, "selection seed changed")
    indices = selection.get("indices")
    _require(isinstance(indices, list) and len(indices) == args.count, "selection count changed")
    _require(len(set(int(index) for index in indices)) == args.count, "selection indices are not unique")
    total = int(metadata["num_demos"])
    _require(all(0 <= int(index) < total for index in indices), "selection index is out of range")
    return selection


def main() -> int:
    args = parse_args()
    try:
        metadata = _load_manifest(args)
        if args.selection_file.exists():
            selection = _validate_existing(args.selection_file, args, metadata)
            print("RM75_MIMIC_SAMPLE_SELECTION_OK " + json.dumps(selection, sort_keys=True))
            return 0

        total = int(metadata["num_demos"])
        if args.count > total:
            raise ValidationError(f"sample count {args.count} exceeds dataset demos {total}")
        rng = random.Random(args.seed)
        indices = sorted(rng.sample(range(total), args.count))
        demos = metadata.get("demos")
        _require(isinstance(demos, list) and len(demos) == total, "manifest demos are incomplete")
        selected_demos: list[dict[str, object]] = []
        for index in indices:
            demo = demos[index]
            _require(isinstance(demo, dict), f"demo_{index} metadata is invalid")
            selected_demos.append(
                {
                    "index": index,
                    "demo": demo.get("demo", f"demo_{index}"),
                    "target_reset_seed": demo.get("target_reset_seed"),
                    "reset_offset": demo.get("reset_offset"),
                }
            )
        selection = {
            "schema_version": 1,
            "stage": "mimic_replay_sample_selection",
            "env_id": ENV_ID,
            "dataset_file": str(args.dataset_file.resolve()),
            "manifest_file": str(args.manifest_file.resolve()),
            "seed": args.seed,
            "count": args.count,
            "indices": indices,
            "demos": selected_demos,
            "selection_rule": "random.sample without replacement, then sorted for resumable order",
        }
        args.selection_file.parent.mkdir(parents=True, exist_ok=True)
        args.selection_file.write_text(
            json.dumps(selection, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print("RM75_MIMIC_SAMPLE_SELECTION_OK " + json.dumps(selection, sort_keys=True))
        return 0
    except (OSError, TypeError, ValueError, KeyError, json.JSONDecodeError, ValidationError) as exc:
        print(f"RM75_MIMIC_SAMPLE_SELECTION_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
