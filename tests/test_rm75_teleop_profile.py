#!/usr/bin/env python3
"""Regression tests for the VR-only low-latency controller profile."""

from __future__ import annotations

from pathlib import Path
import unittest

import yaml

from control.rm75_controller_core import JointLimit, Rm75ControllerConfig, Rm75ControllerCore


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "ros2_ws/src/isaac_vr/config/rm75_teleop_control.yaml"


class Rm75TeleopProfileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        data = yaml.safe_load(PROFILE.read_text(encoding="utf-8"))
        cls.adapter = data["rm75_target_adapter"]["ros__parameters"]
        cls.backend = data["rm75_trajectory_backend"]["ros__parameters"]

    def _time_to_reach_95_percent(self, acceleration: float, target: float) -> float:
        period = float(self.adapter["control_period_s"])
        core = Rm75ControllerCore(
            Rm75ControllerConfig(
                joint_names=("joint",),
                limits={
                    "joint": JointLimit(
                        lower=-2.0,
                        upper=2.0,
                        max_velocity=3.14,
                        max_acceleration=acceleration,
                    )
                },
                watchdog_timeout_s=float(self.adapter["watchdog_timeout_s"]),
                max_step_s=0.05,
            )
        )
        output = core.initialize((0.0,), now=0.0)
        for step in range(1, 401):
            now = step * period
            core.set_target(("joint",), (target,), now=now)
            output = core.step(output.positions, now=now)
            if abs(output.positions[0] - target) <= abs(target) * 0.05:
                return now
        self.fail("teleop profile did not settle within two seconds")

    def test_profile_keeps_one_control_period_and_short_horizon(self) -> None:
        self.assertEqual(
            float(self.adapter["control_period_s"]),
            float(self.backend["control_period_s"]),
        )
        self.assertLessEqual(float(self.adapter["trajectory_horizon_s"]), 0.010)

    def test_arm_half_radian_response_is_below_300_ms(self) -> None:
        acceleration = float(self.adapter["max_accelerations"][0])
        self.assertLess(self._time_to_reach_95_percent(acceleration, 0.5), 0.30)

    def test_gripper_full_stroke_response_is_below_350_ms(self) -> None:
        acceleration = float(self.adapter["max_accelerations"][-1])
        self.assertLess(self._time_to_reach_95_percent(acceleration, 0.85), 0.35)


if __name__ == "__main__":
    unittest.main()
