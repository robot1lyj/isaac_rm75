import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import GripRearmGate  # noqa: E402
from rm75_curling_mimic.action_codec import (  # noqa: E402
    limit_joint_position_target,
    nullspace_posture_delta,
    position_priority_ik_delta,
    rotate_pose_action,
)


class GripRearmGateTest(unittest.TestCase):
    def test_reset_requires_a_new_release_then_a_new_press(self):
        gate = GripRearmGate()
        gate.reset(last_sequence=10)

        self.assertFalse(gate.observe(grip_active=False, sequence=10))
        self.assertFalse(gate.observe(grip_active=True, sequence=11))
        self.assertFalse(gate.armed)

        self.assertFalse(gate.observe(grip_active=False, sequence=12))
        self.assertTrue(gate.armed)
        self.assertTrue(gate.observe(grip_active=True, sequence=13))
        self.assertTrue(gate.observe(grip_active=True, sequence=14))

    def test_every_reset_disarms_and_moves_the_message_barrier(self):
        gate = GripRearmGate()
        gate.reset(last_sequence=1)
        gate.observe(grip_active=False, sequence=2)
        self.assertTrue(gate.observe(grip_active=True, sequence=3))

        gate.reset(last_sequence=3)
        self.assertFalse(gate.armed)
        self.assertFalse(gate.observe(grip_active=False, sequence=3))
        self.assertFalse(gate.observe(grip_active=True, sequence=4))

    def test_sequences_must_be_non_negative(self):
        gate = GripRearmGate()
        with self.assertRaises(ValueError):
            gate.reset(last_sequence=-1)
        gate.reset(last_sequence=0)
        with self.assertRaises(ValueError):
            gate.observe(grip_active=False, sequence=-1)


class PoseActionFrameTest(unittest.TestCase):
    def test_rotates_both_spatial_vectors_and_preserves_gripper(self):
        rotation = torch.diag(torch.tensor([1.0, -1.0, -1.0])).unsqueeze(0)
        action = torch.tensor([[0.1, 0.2, -0.3, 0.4, -0.5, 0.6, -1.0]])
        rotated = rotate_pose_action(action, rotation)
        self.assertTrue(
            torch.allclose(
                rotated,
                torch.tensor([[0.1, -0.2, 0.3, 0.4, 0.5, -0.6, -1.0]]),
            )
        )


class NullspacePostureTest(unittest.TestCase):
    def test_posture_step_does_not_disturb_six_dimensional_task(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :, :6] = torch.eye(6, dtype=torch.float64)
        current = torch.zeros((1, 7), dtype=torch.float64)
        target = torch.ones((1, 7), dtype=torch.float64)

        delta = nullspace_posture_delta(
            jacobian,
            current,
            target,
            gain=0.25,
            max_step_rad=0.02,
        )

        self.assertTrue(torch.allclose(delta[0, :6], torch.zeros(6, dtype=torch.float64)))
        self.assertAlmostEqual(float(delta[0, 6]), 0.02)
        self.assertLess(float(torch.max(torch.abs(jacobian @ delta.unsqueeze(-1)))), 1e-12)

    def test_invalid_posture_parameters_fail_closed(self):
        jacobian = torch.zeros((1, 6, 7))
        joints = torch.zeros((1, 7))
        with self.assertRaises(ValueError):
            nullspace_posture_delta(
                jacobian, joints, joints, gain=0.0, max_step_rad=0.02
            )


class JointPositionTargetLimiterTest(unittest.TestCase):
    def test_limits_step_joint_range_and_non_finite_candidate(self):
        current = torch.tensor([[0.0, 0.9, -0.2]])
        candidate = torch.tensor([[2.0, -2.0, float("nan")]])
        limits = torch.tensor(
            [[[-1.0, 1.0], [-1.0, 1.0], [-0.5, 0.5]]]
        )
        limited = limit_joint_position_target(
            candidate,
            current,
            limits,
            max_step_rad=0.08,
            limit_margin_rad=0.03,
        )
        self.assertTrue(torch.isfinite(limited).all())
        self.assertTrue(torch.all(torch.abs(limited - current) <= 0.080001))
        self.assertTrue(torch.all(limited <= limits[..., 1] - 0.03 + 1.0e-6))
        self.assertTrue(torch.all(limited >= limits[..., 0] + 0.03 - 1.0e-6))
        self.assertAlmostEqual(float(limited[0, 2]), -0.2, places=6)

    def test_supports_per_joint_step_limits(self):
        current = torch.zeros((1, 3))
        candidate = torch.ones((1, 3))
        limits = torch.tensor([[[-2.0, 2.0], [-2.0, 2.0], [-2.0, 2.0]]])
        limited = limit_joint_position_target(
            candidate,
            current,
            limits,
            max_step_rad=(0.01, 0.02, 0.03),
            limit_margin_rad=0.0,
        )
        self.assertTrue(
            torch.allclose(limited, torch.tensor([[0.01, 0.01, 0.01]]))
        )

    def test_rejects_wrong_per_joint_step_shape(self):
        with self.assertRaises(ValueError):
            limit_joint_position_target(
                torch.zeros((1, 3)),
                torch.zeros((1, 3)),
                torch.tensor([[[-1.0, 1.0], [-1.0, 1.0], [-1.0, 1.0]]]),
                max_step_rad=(0.01, 0.02),
                limit_margin_rad=0.0,
            )


class PositionPriorityIkTest(unittest.TestCase):
    def test_translation_is_not_disturbed_by_rotation_task(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :3, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, 3:6] = torch.eye(3, dtype=torch.float64)
        delta = position_priority_ik_delta(
            jacobian,
            torch.tensor([[0.01, -0.02, -0.03]], dtype=torch.float64),
            torch.tensor([[0.4, 0.3, -0.2]], dtype=torch.float64),
            position_damping=1.0e-4,
            rotation_damping=1.0e-4,
            max_position_step_m=0.1,
            max_rotation_step_rad=1.0,
        )
        translated = (jacobian[:, :3] @ delta.unsqueeze(-1)).squeeze(-1)
        self.assertTrue(
            torch.allclose(
                translated,
                torch.tensor([[0.01, -0.02, -0.03]], dtype=torch.float64),
                atol=1.0e-6,
            )
        )

    def test_singular_jacobian_remains_finite_and_step_bounded(self):
        delta = position_priority_ik_delta(
            torch.zeros((1, 6, 7)),
            torch.ones((1, 3)),
            torch.ones((1, 3)),
            position_damping=0.02,
            rotation_damping=0.05,
            max_position_step_m=0.012,
            max_rotation_step_rad=0.04,
        )
        self.assertTrue(torch.all(torch.isfinite(delta)))
        self.assertTrue(torch.allclose(delta, torch.zeros_like(delta)))

    def test_accepts_per_environment_rotation_step(self):
        jacobian = torch.zeros((2, 6, 7))
        jacobian[:, :6, :6] = torch.eye(6).expand(2, -1, -1)
        delta = position_priority_ik_delta(
            jacobian,
            torch.zeros((2, 3)),
            torch.ones((2, 3)),
            position_damping=0.02,
            rotation_damping=0.05,
            max_position_step_m=0.012,
            max_rotation_step_rad=torch.tensor([0.001, 0.01]),
        )
        rotation_motion = torch.linalg.vector_norm(delta[:, 3:6], dim=-1)
        self.assertLess(float(rotation_motion[0]), float(rotation_motion[1]))


if __name__ == "__main__":
    unittest.main()
