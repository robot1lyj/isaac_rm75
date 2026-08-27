import unittest

from control.rm75_target_mux_core import Rm75TargetMuxCore


class Rm75TargetMuxCoreTest(unittest.TestCase):
    def test_gripper_is_published_immediately_and_cached_for_arm(self):
        mux = Rm75TargetMuxCore()
        gripper = mux.update(
            ["gripper_joint"],
            [0.7],
            minimum_duration_s=0.1,
            now=0.0,
        )
        self.assertEqual(gripper.joint_names, ("gripper_joint",))
        self.assertEqual(gripper.positions, (0.7,))
        merged = mux.update(
            ["joint1", "joint2"],
            [0.1, -0.2],
            velocity=[0.0, 0.0],
            acceleration=[0.0, 0.0],
            minimum_duration_s=0.02,
            now=0.01,
        )
        self.assertEqual(merged.joint_names, ("joint1", "joint2", "gripper_joint"))
        self.assertEqual(merged.positions, (0.1, -0.2, 0.7))
        self.assertAlmostEqual(merged.minimum_duration_s, 0.1)

    def test_gripper_update_does_not_refresh_arm_timeout(self):
        mux = Rm75TargetMuxCore(arm_timeout_s=0.2)
        mux.update(["joint1"], [0.1], now=0.0)
        mux.update(["gripper_joint"], [0.8], now=0.1)
        self.assertIsNone(mux.merge(now=0.25))
        gripper = mux.update(["gripper_joint"], [0.2], now=0.3)
        self.assertEqual(gripper.joint_names, ("gripper_joint",))

    def test_arm_target_after_gripper_change_publishes_latest_gripper(self):
        mux = Rm75TargetMuxCore()
        mux.update(["gripper_joint"], [0.8], now=0.0)
        first = mux.update(["joint7"], [0.3], now=0.01)
        self.assertEqual(first.positions, (0.3, 0.8))
        mux.update(["gripper_joint"], [0.1], now=0.02)
        second = mux.update(["joint7"], [0.4], now=0.03)
        self.assertEqual(second.positions, (0.4, 0.1))

    def test_rejects_unknown_and_mismatched_targets(self):
        mux = Rm75TargetMuxCore()
        with self.assertRaises(ValueError):
            mux.update(["bad_joint"], [0.0], now=0.0)
        with self.assertRaises(ValueError):
            mux.update(["joint1", "joint2"], [0.0], now=0.0)


if __name__ == "__main__":
    unittest.main()
