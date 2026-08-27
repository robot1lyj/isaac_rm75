import sys
from pathlib import Path
import unittest


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import GripRearmGate  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
