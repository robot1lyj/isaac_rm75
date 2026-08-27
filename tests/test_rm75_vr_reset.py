import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import GripRearmGate  # noqa: E402
from rm75_curling_mimic.action_codec import nullspace_posture_delta  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
