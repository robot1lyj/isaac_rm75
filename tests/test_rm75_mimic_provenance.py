import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_rm75_mimic_pipeline import (  # noqa: E402
    ENV_ID,
    ValidationError,
    source_stage_for_kind,
    validate_manifest,
)


def vr_manifest() -> dict[str, object]:
    reset_sample = {
        "index": 7,
        "seed": 20260837,
        "mode": "reachable_xy",
        "offset": {"x_m": -0.015, "y_m": -0.0075, "yaw_rad": 0.0},
    }
    return {
        "schema_version": 1,
        "stage": "vr_teleop_source",
        "source_kind": "vr_teleop",
        "provenance": "vr_teleop_operator_recorder",
        "env_id": ENV_ID,
        "status": "completed",
        "dataset_file": "fixture.hdf5",
        "num_demos": 1,
        "reset_object_offsets": [reset_sample["offset"]],
        "demos": [
            {
                "demo": "demo_0",
                "seed": reset_sample["seed"],
                "num_samples": 9,
                "reset_index": reset_sample["index"],
                "reset_offset": reset_sample["offset"],
                "reset_sample": reset_sample,
            }
        ],
    }


class Rm75MimicProvenanceTest(unittest.TestCase):
    def test_source_stage_is_explicit_per_kind(self):
        self.assertEqual(source_stage_for_kind("scripted"), "scripted_source")
        self.assertEqual(source_stage_for_kind("vr_teleop"), "vr_teleop_source")
        with self.assertRaises(ValidationError):
            source_stage_for_kind("runtime_reset_gate")

    def test_vr_manifest_fixture_validates_one_to_one_mapping(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps(vr_manifest()), encoding="utf-8")
            metadata = validate_manifest(
                path,
                stage="vr_teleop_source",
                expected_demos=1,
                expected_source_kind="vr_teleop",
                dataset_file=Path("fixture.hdf5"),
            )
            self.assertEqual(metadata["source_kind"], "vr_teleop")

    def test_runtime_reset_gate_cannot_enter_source_pipeline(self):
        metadata = vr_manifest()
        metadata["stage"] = "runtime_reset_gate"
        metadata["source_kind"] = "runtime_reset_gate"
        metadata["provenance"] = "synthetic_runtime_reset_gate"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps(metadata), encoding="utf-8")
            with self.assertRaises(ValidationError):
                validate_manifest(
                    path,
                    stage="vr_teleop_source",
                    expected_demos=1,
                    expected_source_kind="vr_teleop",
                )


if __name__ == "__main__":
    unittest.main()
