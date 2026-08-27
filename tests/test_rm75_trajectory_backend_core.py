from __future__ import annotations

import unittest

from control.rm75_trajectory_backend_core import (
    Rm75BackendTrajectoryPoint,
    Rm75TrajectoryBackendCore,
)


NAMES = ("joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "joint7", "gripper_joint")


class Rm75TrajectoryBackendCoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.core = Rm75TrajectoryBackendCore(joint_names=NAMES, trajectory_timeout_s=0.25)
        self.core.update_state(NAMES, [0.0] * len(NAMES))

    def _point(self, positions, duration=0.1):
        return Rm75BackendTrajectoryPoint(
            positions=tuple(positions),
            velocities=(0.0,) * len(NAMES),
            time_from_start_s=duration,
        )

    def test_interpolates_and_reaches_latest_point(self) -> None:
        self.core.accept_trajectory(NAMES, [self._point([0.2] + [0.0] * 7)], now=0.0)
        halfway = self.core.step(now=0.05)
        self.assertIsNotNone(halfway)
        self.assertAlmostEqual(halfway.positions[0], 0.1, places=6)
        final = self.core.step(now=0.1)
        self.assertAlmostEqual(final.positions[0], 0.2, places=6)
        self.assertFalse(final.active)

    def test_reorders_named_trajectory(self) -> None:
        reversed_names = tuple(reversed(NAMES))
        self.core.accept_trajectory(
            reversed_names,
            [self._point(list(reversed([0.1] + [0.0] * 7)))],
            now=0.0,
        )
        output = self.core.step(now=0.1)
        self.assertAlmostEqual(output.positions[0], 0.1, places=6)

    def test_timeout_holds_last_command_not_measured_state(self) -> None:
        self.core.accept_trajectory(NAMES, [self._point([0.2] + [0.0] * 7)], now=0.0)
        self.core.step(now=0.1)
        output = self.core.step(now=0.3)
        self.assertTrue(output.timed_out)
        self.assertTrue(output.holding)
        self.assertEqual(output.positions, (0.2,) + (0.0,) * (len(NAMES) - 1))

    def test_requires_state_before_trajectory(self) -> None:
        core = Rm75TrajectoryBackendCore(joint_names=NAMES)
        with self.assertRaises(RuntimeError):
            core.accept_trajectory(NAMES, [self._point([0.0] * len(NAMES))], now=0.0)

    def test_rejects_non_monotonic_points(self) -> None:
        points = [self._point([0.0] * len(NAMES), 0.1), self._point([0.1] * len(NAMES), 0.1)]
        with self.assertRaises(ValueError):
            self.core.accept_trajectory(NAMES, points, now=0.0)


if __name__ == "__main__":
    unittest.main()
