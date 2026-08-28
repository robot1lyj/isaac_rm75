import base64
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vr_signal_tool as tool  # noqa: E402


def make_frame(timestamp: int, x: float, *, grip: bool) -> bytes:
    payload = bytearray(tool.PACKET_SIZE)
    struct.pack_into("<IIHBB", payload, 0, tool.MAGIC, timestamp, 0, 2, 0)
    struct.pack_into(
        "<ffffffff",
        payload,
        tool.RIGHT_OFFSET,
        x,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.5,
    )
    payload[tool.RIGHT_OFFSET + 32] = int(grip)
    payload[tool.RIGHT_OFFSET + 33] = 7
    payload[tool.RIGHT_OFFSET + 34] = 9
    return bytes(payload)


class VrSignalToolTest(unittest.TestCase):
    def test_decode_and_analysis_report_raw_steps(self):
        frames = [
            (0, make_frame(100, 0.000, grip=False)),
            (10_000_000, make_frame(110, 0.001, grip=True)),
            (20_000_000, make_frame(120, 0.003, grip=True)),
        ]
        sample = tool.decode_right_sample(frames[-1][1])
        self.assertEqual(sample.client_ts_ms, 120)
        self.assertTrue(sample.grip_active)
        analysis = tool.analyze_frames(frames)
        self.assertEqual(analysis["frames"], 3)
        self.assertAlmostEqual(analysis["effective_hz"], 100.0)
        self.assertAlmostEqual(analysis["position_step_mm"]["grip"]["max"], 2.0)
        self.assertAlmostEqual(
            analysis["position_speed_mps"]["grip"]["max"], 0.2
        )

    def test_runtime_analysis_reports_actual_eef_speed(self):
        runtime = tool.analyze_runtime_statuses(
            [
                (
                    0,
                    {
                        "eef_position_base_m": [0.0, 0.0, 0.0],
                        "eef_target_position_base_m": [0.0, 0.0, 0.0],
                    },
                ),
                (
                    200_000_000,
                    {
                        "eef_position_base_m": [0.02, 0.0, 0.0],
                        "eef_target_position_base_m": [0.04, 0.0, 0.0],
                        "arm_joint_velocity_target_radps": {"joint1": 0.25},
                    },
                ),
            ]
        )
        self.assertAlmostEqual(runtime["eef_actual_speed"]["max_mps"], 0.1)
        self.assertAlmostEqual(runtime["eef_target_speed"]["max_mps"], 0.2)
        self.assertAlmostEqual(runtime["joint_velocity_target_max_radps"], 0.25)

    def test_capture_round_trip_and_default_button_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            previous_root = tool.OUTPUT_ROOT
            tool.OUTPUT_ROOT = Path(directory).resolve()
            try:
                path = tool.OUTPUT_ROOT / "sample.jsonl"
                payload = make_frame(42, 0.1, grip=True)
                path.write_text(
                    json.dumps({"format": tool.FORMAT_NAME, "version": 1})
                    + "\n"
                    + json.dumps(
                        {
                            "type": "frame",
                            "dt_ns": 0,
                            "frame_b64": base64.b64encode(payload).decode("ascii"),
                        }
                    )
                    + "\n"
                    + json.dumps(
                        {
                            "type": "runtime_status",
                            "dt_ns": 1,
                            "status": {
                                "stone_position_w_m": [0.55, 0.0, 0.0575],
                                "stone_linear_velocity_w_mps": [0.1, 0.0, 0.0],
                                "finger_contact_force_n": {"left": 2.0, "right": 3.0},
                                "eef_target_error_m": 0.001,
                            },
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                _, frames = tool.load_capture(path)
                self.assertEqual(frames[0][1], payload)
                filtered = tool._without_buttons(payload)
                self.assertEqual(filtered[tool.RIGHT_OFFSET + 33], 0)
                self.assertEqual(filtered[tool.RIGHT_OFFSET + 34], 0)
                released = tool._release_frame(payload)
                self.assertEqual(released[tool.RIGHT_OFFSET + 32], 0)
                runtime = tool.analyze_runtime_statuses(tool.load_runtime_statuses(path))
                self.assertEqual(runtime["samples"], 1)
                self.assertAlmostEqual(runtime["stone_max_speed_mps"], 0.1)
                self.assertAlmostEqual(runtime["finger_contact_max_n"], 3.0)
            finally:
                tool.OUTPUT_ROOT = previous_root


if __name__ == "__main__":
    unittest.main()
