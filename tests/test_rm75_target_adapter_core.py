import unittest

from control.rm75_target_adapter_core import Rm75TargetAdapterCore


class Rm75TargetAdapterCoreTest(unittest.TestCase):
    def setUp(self):
        self.adapter = Rm75TargetAdapterCore()
        self.names = self.adapter.config.joint_names
        self.zero = {name: 0.0 for name in self.names}

    def test_emits_complete_jtc_point(self):
        point = self.adapter.step(self.zero, now=0.0, time_from_start_s=0.02)
        self.assertEqual(point.joint_names, self.names)
        self.assertEqual(point.positions, (0.0,) * len(self.names))
        self.assertEqual(point.velocities, (0.0,) * len(self.names))
        self.assertEqual(point.time_from_start_s, 0.02)

    def test_target_is_smoothed_before_jtc(self):
        self.adapter.step(self.zero, now=0.0, time_from_start_s=0.02)
        self.adapter.set_target(("joint1",), (1.0,), now=0.001)
        point = self.adapter.step(self.zero, now=0.011, time_from_start_s=0.02)
        self.assertGreater(point.positions[0], 0.0)
        self.assertLess(point.positions[0], 1.0)
        self.assertEqual(point.positions[1:], (0.0,) * (len(self.names) - 1))

    def test_explicit_state_initialization_allows_target_before_timer(self):
        self.adapter.initialize(self.zero, now=0.0)
        self.adapter.set_target(("joint1",), (0.3,), now=0.001)
        point = self.adapter.step(self.zero, now=0.011, time_from_start_s=0.02)
        self.assertGreater(point.positions[0], 0.0)

    def test_estop_emits_measured_hold_point(self):
        measured = dict(self.zero)
        measured["joint3"] = 0.2
        self.adapter.step(measured, now=0.0, time_from_start_s=0.02)
        self.adapter.set_target(("joint3",), (0.8,), now=0.001)
        self.adapter.request_estop()
        point = self.adapter.step(measured, now=0.011, time_from_start_s=0.02)
        self.assertEqual(point.positions[2], 0.2)
        self.assertEqual(point.velocities[2], 0.0)
        self.assertTrue(self.adapter.estopped)

    def test_minimum_duration_is_forwarded_to_shaper(self):
        self.adapter.step(self.zero, now=0.0, time_from_start_s=0.02)
        self.adapter.set_target(("joint1",), (1.0,), now=0.001, minimum_duration_s=2.0)
        point = self.adapter.step(self.zero, now=0.011, time_from_start_s=0.02)
        self.assertGreater(point.positions[0], 0.0)
        self.assertLess(point.velocities[0], 0.2)


if __name__ == "__main__":
    unittest.main()
