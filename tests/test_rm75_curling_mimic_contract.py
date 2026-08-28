import math
import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import (  # noqa: E402
    CONTRACT,
    GraspSuccessTracker,
    action_to_target_pose,
    actions_to_gripper_actions,
    target_pose_to_action,
)
from rm75_curling_mimic.action_codec import axis_angle_to_matrix  # noqa: E402


class CurlingMimicActionCodecTest(unittest.TestCase):
    def test_contract_freezes_single_relative_action(self):
        self.assertEqual(CONTRACT.action_dim, 7)
        self.assertEqual(CONTRACT.object_ref, "curling_handle")
        self.assertEqual(CONTRACT.subtask_name, "grasp_handle")
        self.assertEqual(CONTRACT.action_hz, 60)
        self.assertEqual(CONTRACT.decimation, 1)

    def test_relative_pose_round_trip(self):
        current = torch.eye(4, dtype=torch.float64).repeat(2, 1, 1)
        current[1, :3, :3] = axis_angle_to_matrix(
            torch.tensor([0.0, 0.0, 0.2], dtype=torch.float64)
        )
        target = current.clone()
        target[:, :3, 3] += torch.tensor([0.02, -0.01, 0.03])
        target[:, :3, :3] = (
            axis_angle_to_matrix(
                torch.tensor([[0.05, 0.0, 0.0], [0.0, -0.04, 0.0]], dtype=torch.float64)
            )
            @ current[:, :3, :3]
        )
        action = target_pose_to_action(current, target, torch.tensor([0.0, 1.0]))
        rebuilt = action_to_target_pose(current, action)
        torch.testing.assert_close(rebuilt, target, atol=1.0e-8, rtol=1.0e-8)

    def test_gripper_extraction_keeps_all_batch_and_time_axes(self):
        actions = torch.arange(2 * 4 * 7, dtype=torch.float32).reshape(2, 4, 7)
        extracted = actions_to_gripper_actions(actions)
        self.assertEqual(tuple(extracted.shape), (2, 4, 1))
        torch.testing.assert_close(extracted[..., 0], actions[..., -1])

    def test_pose_action_matches_official_noise_clamp_semantics(self):
        current = torch.eye(4)
        target = current.clone()
        target[0, 3] = 1.5
        unmodified = target_pose_to_action(current, target, 0.0)
        clamped = target_pose_to_action(current, target, 0.0, noise_scale=0.0)
        self.assertEqual(float(unmodified[0]), 1.5)
        self.assertEqual(float(clamped[0]), 1.0)


class CurlingMimicSuccessTest(unittest.TestCase):
    def setUp(self):
        self.tracker = GraspSuccessTracker(2)
        self.origin = torch.tensor([[0.0, 0.0, 0.0], [0.1, 0.2, 0.0]])
        self.tracker.reset(self.origin)

    def good_signals(self):
        return {
            "gripper_position": torch.tensor([0.05, 0.05]),
            "handle_in_grasp_region": torch.tensor([True, True]),
            "left_finger_contact": torch.tensor([True, True]),
            "right_finger_contact": torch.tensor([True, True]),
            "stone_position": self.origin.clone(),
            "stone_tilt_rad": torch.tensor([0.0, math.radians(2.0)]),
            "joint_limits_ok": torch.tensor([True, True]),
            "base_collision": torch.tensor([False, False]),
            "ground_collision": torch.tensor([False, False]),
        }

    def test_requires_ten_consecutive_steps(self):
        for _ in range(9):
            instantaneous, success = self.tracker.update(**self.good_signals())
            self.assertTrue(bool(torch.all(instantaneous)))
            self.assertFalse(bool(torch.any(success)))
        _, success = self.tracker.update(**self.good_signals())
        self.assertTrue(bool(torch.all(success)))

    def test_any_invalid_contact_resets_only_that_environment(self):
        for _ in range(5):
            self.tracker.update(**self.good_signals())
        bad = self.good_signals()
        bad["right_finger_contact"] = torch.tensor([False, True])
        instantaneous, _ = self.tracker.update(**bad)
        self.assertEqual(instantaneous.tolist(), [False, True])
        self.assertEqual(self.tracker.consecutive_steps.tolist(), [0, 6])

    def test_stone_motion_tilt_and_collision_are_failures(self):
        bad = self.good_signals()
        bad["stone_position"][0, 0] += 0.016
        bad["stone_tilt_rad"][1] = math.radians(5.1)
        instantaneous, _ = self.tracker.update(**bad)
        self.assertEqual(instantaneous.tolist(), [False, False])
        bad = self.good_signals()
        bad["base_collision"][0] = True
        bad["ground_collision"][1] = True
        instantaneous, _ = self.tracker.update(**bad)
        self.assertEqual(instantaneous.tolist(), [False, False])


if __name__ == "__main__":
    unittest.main()
