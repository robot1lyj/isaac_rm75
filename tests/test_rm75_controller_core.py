#!/usr/bin/env python3
"""Unit tests for the dependency-free RM75 target shaper."""

from __future__ import annotations

import unittest

from control.rm75_controller_core import JointLimit, Rm75ControllerConfig, Rm75ControllerCore


JOINTS = ("joint1", "joint2")
LIMITS = {
    "joint1": JointLimit(-1.0, 1.0, max_velocity=1.0, max_acceleration=2.0),
    "joint2": JointLimit(-2.0, 2.0, max_velocity=2.0, max_acceleration=4.0),
}


def make_core() -> Rm75ControllerCore:
    return Rm75ControllerCore(
        Rm75ControllerConfig(
            joint_names=JOINTS,
            limits=LIMITS,
            watchdog_timeout_s=0.20,
            max_step_s=0.05,
        )
    )


class Rm75ControllerCoreTest(unittest.TestCase):
    def test_initializes_from_measured_state(self) -> None:
        core = make_core()
        output = core.initialize({"joint1": 0.1, "joint2": -0.2}, now=0.0)
        self.assertEqual(output.positions, (0.1, -0.2))
        self.assertEqual(output.target_positions, (0.1, -0.2))
        self.assertFalse(output.timed_out)

    def test_target_is_named_clamped_and_acceleration_limited(self) -> None:
        core = make_core()
        core.initialize((0.0, 0.0), now=0.0)
        core.set_target(("joint1", "joint2"), (2.0, -1.0), now=0.0)
        first = core.step((0.0, 0.0), now=0.05)
        second = core.step(first.positions, now=0.10)
        self.assertTrue(first.target_clamped)
        self.assertEqual(first.target_positions[0], 1.0)
        self.assertLessEqual(abs(first.velocities[0]), 0.1 + 1e-9)
        self.assertLessEqual(abs(second.velocities[0] - first.velocities[0]), 0.1 + 1e-9)
        self.assertGreater(second.positions[0], first.positions[0])

    def test_partial_target_holds_unspecified_joint(self) -> None:
        core = make_core()
        core.initialize((0.0, 0.0), now=0.0)
        core.set_target(("joint1",), (0.5,), now=0.0)
        output = core.step((0.0, 0.0), now=0.05)
        self.assertEqual(output.target_positions[1], 0.0)

    def test_watchdog_holds_last_command_instead_of_chasing_measurement(self) -> None:
        core = make_core()
        core.initialize((0.0, 0.0), now=0.0)
        core.set_target(JOINTS, (0.5, 0.5), now=0.0)
        moving = core.step((0.0, 0.0), now=0.05)
        stale = core.step((0.2, 0.1), now=0.25)
        self.assertTrue(stale.timed_out)
        self.assertEqual(stale.target_positions, moving.positions)
        self.assertEqual(stale.positions, moving.positions)
        self.assertEqual(stale.velocities, (0.0, 0.0))

    def test_partial_gripper_target_does_not_refresh_stale_arm(self) -> None:
        core = make_core()
        core.initialize((0.0, 0.0), now=0.0)
        core.set_target(("joint1",), (0.5,), now=0.0)
        moving = core.step((0.0, 0.0), now=0.05)
        core.set_target(("joint2",), (0.8,), now=0.21)
        output = core.step((0.2, 0.0), now=0.25)
        self.assertTrue(output.timed_out)
        self.assertEqual(output.positions[0], moving.positions[0])
        self.assertEqual(output.velocities[0], 0.0)
        self.assertGreater(output.positions[1], 0.0)

    def test_estop_holds_measured_and_clear_requires_new_target(self) -> None:
        core = make_core()
        core.initialize((0.0, 0.0), now=0.0)
        core.set_target(JOINTS, (0.5, 0.5), now=0.0)
        core.step((0.0, 0.0), now=0.05)
        core.request_estop()
        stopped = core.step((0.2, 0.3), now=0.10)
        self.assertTrue(stopped.estopped)
        self.assertEqual(stopped.positions, (0.2, 0.3))
        held = core.step((0.4, 0.5), now=0.12)
        self.assertEqual(held.positions, (0.2, 0.3))
        core.clear_estop()
        resumed = core.step((0.2, 0.3), now=0.15)
        self.assertTrue(resumed.timed_out)
        self.assertEqual(resumed.target_positions, (0.2, 0.3))

    def test_rejects_unknown_or_duplicate_target_names(self) -> None:
        core = make_core()
        core.initialize((0.0, 0.0), now=0.0)
        with self.assertRaises(ValueError):
            core.set_target(("unknown",), (0.0,), now=0.0)
        with self.assertRaises(ValueError):
            core.set_target(("joint1", "joint1"), (0.0, 0.0), now=0.0)


if __name__ == "__main__":
    unittest.main()
