#!/usr/bin/env python3
"""Select two maximally separated generated target positions for video evidence."""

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
    validate_manifest,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest-file", type=Path, required=True)
    parser.add_argument("--selection-file", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not args.manifest_file.is_file():
        parser.error(f"manifest does not exist: {args.manifest_file}")
    if args.selection_file.exists() and not args.resume:
        parser.error(f"refusing to overwrite selection: {args.selection_file}")
    return args


def _load_metadata(path: Path) -> dict[str, object]:
    return validate_manifest(
        path,
        stage="mimic_generation",
        expected_demos=None,
        require_official=True,
    )


def _validate_existing(path: Path, args: argparse.Namespace, metadata: dict[str, object]) -> dict[str, object]:
    selection = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(selection, dict), "video selection must be a JSON object")
    _require(selection.get("stage") == "mimic_video_selection", "wrong video selection stage")
    _require(selection.get("env_id") == ENV_ID, "video selection env_id is not RM75 Mimic")
    _require(Path(str(selection.get("manifest_file", ""))).name == args.manifest_file.name,
             "video selection references another manifest")
    indices = selection.get("indices")
    _require(isinstance(indices, list) and len(indices) == 2, "video selection must contain two indices")
    total = int(metadata["num_demos"])
    _require(len(set(int(index) for index in indices)) == 2, "video selection indices are not distinct")
    _require(all(0 <= int(index) < total for index in indices), "video selection index is out of range")
    return selection


def main() -> int:
    args = parse_args()
    try:
        metadata = _load_metadata(args.manifest_file)
        if args.selection_file.exists():
            selection = _validate_existing(args.selection_file, args, metadata)
            print("RM75_MIMIC_VIDEO_SELECTION_OK " + json.dumps(selection, sort_keys=True))
            return 0

        demos = metadata.get("demos")
        _require(isinstance(demos, list) and len(demos) >= 2, "at least two generated demos are required")

        def xy(index: int) -> tuple[float, float]:
            demo = demos[index]
            _require(isinstance(demo, dict), f"demo_{index} metadata is invalid")
            offset = demo.get("reset_offset")
            _require(isinstance(offset, dict), f"demo_{index} lacks reset_offset")
            return float(offset.get("x_m", 0.0)), float(offset.get("y_m", 0.0))

        pair = max(
            (
                (index_a, index_b)
                for index_a in range(len(demos))
                for index_b in range(index_a + 1, len(demos))
            ),
            key=lambda pair: (
                (xy(pair[0])[0] - xy(pair[1])[0]) ** 2
                + (xy(pair[0])[1] - xy(pair[1])[1]) ** 2,
                tuple(-value for value in pair),
            ),
        )
        demo_metadata = []
        for index in pair:
            demo = demos[index]
            assert isinstance(demo, dict)
            demo_metadata.append(
                {
                    "index": index,
                    "demo": demo.get("demo", f"demo_{index}"),
                    "target_reset_seed": demo.get("target_reset_seed"),
                    "reset_offset": demo.get("reset_offset"),
                }
            )
        distance = ((xy(pair[0])[0] - xy(pair[1])[0]) ** 2 +
                    (xy(pair[0])[1] - xy(pair[1])[1]) ** 2) ** 0.5
        selection = {
            "schema_version": 1,
            "stage": "mimic_video_selection",
            "env_id": ENV_ID,
            "manifest_file": str(args.manifest_file.resolve()),
            "indices": list(pair),
            "demos": demo_metadata,
            "target_xy_distance_m": distance,
            "camera": "scene_camera_global_view",
            "selection_rule": "farthest pair by target reset XY, lexicographic tie break",
        }
        args.selection_file.parent.mkdir(parents=True, exist_ok=True)
        args.selection_file.write_text(
            json.dumps(selection, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print("RM75_MIMIC_VIDEO_SELECTION_OK " + json.dumps(selection, sort_keys=True))
        return 0
    except (OSError, TypeError, ValueError, KeyError, json.JSONDecodeError, ValidationError) as exc:
        print(f"RM75_MIMIC_VIDEO_SELECTION_FAILURE {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
