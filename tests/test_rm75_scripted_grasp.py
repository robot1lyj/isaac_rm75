import math
import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import (  # noqa: E402
    ScriptedGraspConfig,
    ScriptedGraspPhase,
    ScriptedGraspPlan,
    derive_handle_eef_grasp,
)
from rm75_curling_mimic.action_codec import axis_angle_to_matrix  # noqa: E402


class ScriptedGraspPlanTest(unittest.TestCase):
    def test_plan_is_finite_and_respects_target_step_limits(self):
        current = torch.eye(4, dtype=torch.float64)
        current[:3, 3] = torch.tensor([0.43, 0.0, 0.46], dtype=torch.float64)
        handle = torch.eye(4, dtype=torch.float64)
        handle[:3, 3] = torch.tensor([0.578, 0.0, 0.0], dtype=torch.float64)
        transform = torch.eye(4, dtype=torch.float64)
        transform[:3, 3] = torch.tensor([0.0, 0.0, 0.08], dtype=torch.float64)
        plan = ScriptedGraspPlan(
            current_eef_pose=current,
            handle_pose=handle,
            handle_eef_grasp=transform,
        )
        self.assertLessEqual(plan.max_translation_step_m, 0.00250001)
        self.assertLessEqual(plan.max_rotation_step_rad, 0.02000001)
        self.assertGreaterEqual(
            plan.phase_counts()[ScriptedGraspPhase.CLOSE_GRIPPER.value], 30
        )
        self.assertLessEqual(plan.num_steps, 800)
        for target in plan.targets:
            self.assertTrue(bool(torch.all(torch.isfinite(target.pose))))

    def test_handle_relative_transform_tracks_object_yaw(self):
        current = torch.eye(4, dtype=torch.float64)
        current[:3, :3] = axis_angle_to_matrix(
            torch.tensor([0.0, 0.0, 0.2], dtype=torch.float64)
        )
        current[:3, 3] = torch.tensor([0.43, 0.0, 0.46], dtype=torch.float64)
        handle = torch.eye(4, dtype=torch.float64)
        handle[:3, :3] = axis_angle_to_matrix(
            torch.tensor([0.0, 0.0, -0.35], dtype=torch.float64)
        )
        handle[:3, 3] = torch.tensor([0.578, 0.02, 0.0], dtype=torch.float64)
        midpoint = torch.tensor([0.48, -0.02, 0.38], dtype=torch.float64)
        transform = derive_handle_eef_grasp(
            current_eef_pose=current,
            handle_pose=handle,
            finger_midpoint_position=midpoint,
        )
        rebuilt = handle @ transform
        expected_position = handle[:3, 3] - (midpoint - current[:3, 3])
        torch.testing.assert_close(rebuilt[:3, 3], expected_position)
        torch.testing.assert_close(rebuilt[:3, :3], current[:3, :3])

    def test_invalid_limits_and_close_duration_fail_closed(self):
        with self.assertRaises(ValueError):
            ScriptedGraspConfig(close_steps=29)
        current = torch.eye(4)
        handle = torch.eye(4)
        transform = torch.eye(4)
        transform[:3, :3] = axis_angle_to_matrix(torch.tensor([0.0, 0.0, math.pi]))
        with self.assertRaises(ValueError):
            ScriptedGraspPlan(
                current_eef_pose=current,
                handle_pose=handle,
                handle_eef_grasp=transform,
                config=ScriptedGraspConfig(max_episode_steps=20),
            )


if __name__ == "__main__":
    unittest.main()
