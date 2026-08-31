import math
import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import (  # noqa: E402
    GripRearmGate,
    IncrementalPoseServo,
    D2_X_OFFSETS_M,
    D2_Y_OFFSETS_M,
    D2_SHRUNK_X_OFFSETS_M,
    D2_SHRUNK_Y_OFFSETS_M,
    ResetMode,
    ResetProfile,
    ResetSampler,
    central_anchor_offsets,
    freeze_production_region,
    make_production_reset_profile,
    sample_production_offsets,
    validate_production_region,
)
from rm75_curling_mimic.action_codec import (  # noqa: E402
    integrate_joint_velocity_reference,
    joint_limit_avoidance_velocity,
    joint_velocity_feedforward,
    limit_joint_position_target,
    nullspace_posture_delta,
    nullspace_posture_velocity,
    position_priority_ik_delta,
    position_priority_ik_velocity,
    project_joint_velocity_to_nullspace,
    rotate_pose_action,
    task_space_velocity_command,
)


class JointVelocityFeedforwardTest(unittest.TestCase):
    def test_tracks_position_step_and_clips_each_joint(self):
        current = torch.zeros((1, 3))
        target = torch.tensor([[0.01, -0.02, 0.001]])
        velocity = joint_velocity_feedforward(
            target,
            current,
            control_dt_s=0.01,
            gain=(1.0, 0.5, 2.0),
            max_velocity_radps=(0.4, 0.3, 0.5),
        )
        self.assertTrue(
            torch.allclose(velocity, torch.tensor([[0.4, -0.3, 0.2]]))
        )

    def test_zero_gain_keeps_stationary_default(self):
        velocity = joint_velocity_feedforward(
            torch.ones((2, 7)),
            torch.zeros((2, 7)),
            control_dt_s=1.0 / 60.0,
            gain=0.0,
            max_velocity_radps=1.0,
        )
        self.assertTrue(torch.equal(velocity, torch.zeros_like(velocity)))

    def test_rejects_invalid_timing_or_joint_shape(self):
        current = torch.zeros((1, 2))
        with self.assertRaises(ValueError):
            joint_velocity_feedforward(
                current,
                current,
                control_dt_s=0.0,
                gain=1.0,
                max_velocity_radps=1.0,
            )
        with self.assertRaises(ValueError):
            joint_velocity_feedforward(
                current,
                current,
                control_dt_s=0.01,
                gain=(1.0, 1.0, 1.0),
                max_velocity_radps=1.0,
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


class ResetSamplerTest(unittest.TestCase):
    def test_reachable_xy_is_reproducible_and_covers_each_d1_anchor(self):
        profile = ResetProfile.reachable_xy()
        first = ResetSampler(profile, seed=20260826)
        second = ResetSampler(profile, seed=20260826)
        first_samples = [first.next() for _ in range(9)]
        second_samples = [second.next() for _ in range(9)]

        self.assertEqual(
            [sample.to_dict() for sample in first_samples],
            [sample.to_dict() for sample in second_samples],
        )
        self.assertEqual({sample.offset for sample in first_samples}, set(profile.candidates))
        self.assertEqual(first_samples[0].mode, ResetMode.REACHABLE_XY)
        self.assertNotEqual(first_samples[0].offset, first_samples[1].offset)
        self.assertEqual(first.next_index, 9)

    def test_fixed_mode_preserves_compatibility_for_every_boundary(self):
        sampler = ResetSampler(ResetProfile.fixed(), seed=20260826)
        samples = [sampler.next() for _ in range(3)]

        self.assertEqual([sample.offset for sample in samples], [(0.0, 0.0, 0.0)] * 3)
        self.assertEqual([sample.seed for sample in samples], [20260826] * 3)
        self.assertTrue(all(sample.mode is ResetMode.FIXED for sample in samples))

    def test_profile_rejects_out_of_bounds_xy_and_yaw(self):
        with self.assertRaises(ValueError):
            ResetProfile.reachable_xy(x_offsets_m=(0.031,))
        with self.assertRaises(ValueError):
            ResetProfile.fixed(offset_m=(0.0, 0.0, 0.001))

        with self.assertRaises(ValueError):
            ResetSampler(mode="not-a-reset-mode")

    @staticmethod
    def _d2_shrunk_success_matrix():
        profile = ResetProfile.d2_shrunk_xy()
        failed = {
            (-0.015, 0.0075, 0.0),
            (-0.015, 0.015, 0.0),
            (-0.0075, 0.0075, 0.0),
            (-0.0075, 0.015, 0.0),
            (0.0, -0.015, 0.0),
            (0.0, 0.0075, 0.0),
            (0.0, 0.015, 0.0),
            (0.0075, 0.0075, 0.0),
            (0.0075, 0.015, 0.0),
            (0.015, 0.015, 0.0),
        }
        return profile, {offset: offset not in failed for offset in profile.candidates}

    def test_d2_profile_and_freeze_rule_selects_largest_region(self):
        profile = ResetProfile.d2_candidate_xy()
        self.assertEqual(profile.x_offsets_m, D2_X_OFFSETS_M)
        self.assertEqual(profile.y_offsets_m, D2_Y_OFFSETS_M)
        self.assertEqual(len(profile.candidates), 25)
        anchors = central_anchor_offsets(profile)
        self.assertEqual(len(anchors), 9)

        results = {offset: True for offset in profile.candidates}
        results[anchors[0]] = False
        region = freeze_production_region(profile, results)

        self.assertEqual(region["bounds_m"], [-0.03, -0.03, 0.03, 0.03])
        self.assertEqual(region["tested_points"], 25)
        self.assertEqual(region["tested_successes"], 24)
        self.assertEqual(region["tested_success_rate"], 24 / 25)
        self.assertEqual(region["source_anchor_successes"], 9)

    def test_d2_freeze_uses_continuous_region_not_fixed_center_gate(self):
        profile, results = self._d2_shrunk_success_matrix()
        self.assertEqual(profile.x_offsets_m, D2_SHRUNK_X_OFFSETS_M)
        self.assertEqual(profile.y_offsets_m, D2_SHRUNK_Y_OFFSETS_M)
        self.assertEqual(sum(results[offset] for offset in central_anchor_offsets(profile)), 6)

        region = freeze_production_region(profile, results)

        self.assertEqual(region["bounds_m"], [-0.015, -0.015, 0.015, 0.0])
        self.assertEqual(region["x_offsets_m"], [-0.015, -0.0075, 0.0, 0.0075, 0.015])
        self.assertEqual(region["y_offsets_m"], [-0.015, -0.0075, 0.0])
        self.assertEqual(region["tested_points"], 15)
        self.assertEqual(region["tested_successes"], 14)
        self.assertEqual(region["tested_success_rate"], 14 / 15)
        self.assertEqual(region["source_anchor_successes"], 9)
        self.assertEqual(region["source_anchor_total"], 9)
        self.assertEqual(
            region["source_anchor_x_offsets_m"], [-0.015, -0.0075, 0.015]
        )
        self.assertEqual(
            region["source_anchor_y_offsets_m"], [-0.015, -0.0075, 0.0]
        )
        self.assertEqual(
            region["source_anchor_offsets"],
            [
                [-0.015, -0.015, 0.0],
                [-0.015, -0.0075, 0.0],
                [-0.015, 0.0, 0.0],
                [-0.0075, -0.015, 0.0],
                [-0.0075, -0.0075, 0.0],
                [-0.0075, 0.0, 0.0],
                [0.015, -0.015, 0.0],
                [0.015, -0.0075, 0.0],
                [0.015, 0.0, 0.0],
            ],
        )

    def test_d2_freeze_rejects_rectangle_below_eight_of_nine(self):
        profile = ResetProfile.d2_candidate_xy()
        results = {offset: False for offset in profile.candidates}
        for offset in profile.candidates[:7]:
            results[offset] = True
        with self.assertRaisesRegex(ValueError, "8/9 success"):
            freeze_production_region(profile, results)

    def test_production_target_sampler_is_deterministic_and_inside_frozen_region(self):
        profile = ResetProfile.d2_shrunk_xy()
        region = freeze_production_region(
            profile, {offset: True for offset in profile.candidates}
        )
        validate_production_region(region)
        first = sample_production_offsets(region, seed=20260831, count=10)
        second = sample_production_offsets(region, seed=20260831, count=10)

        self.assertEqual(first, second)
        self.assertEqual(len(set(first)), 10)
        x_min, y_min, x_max, y_max = region["bounds_m"]
        self.assertTrue(
            all(
                x_min <= x <= x_max
                and y_min <= y <= y_max
                and yaw == 0.0
                for x, y, yaw in first
            )
        )

    def test_production_reset_profile_uses_the_frozen_3x3_source_anchors(self):
        profile = ResetProfile.d2_shrunk_xy()
        region = freeze_production_region(
            profile, {offset: True for offset in profile.candidates}
        )
        production_profile = make_production_reset_profile(region)
        expected = {
            tuple(offset) for offset in region["source_anchor_offsets"]
        }
        self.assertEqual(set(production_profile.candidates), expected)
        self.assertEqual(len(production_profile.candidates), 9)
        self.assertNotEqual(
            set(production_profile.candidates), set(profile.candidates)
        )


class IncrementalPoseServoTest(unittest.TestCase):
    @staticmethod
    def pose(position=(0.0, 0.0, 0.4), rotation=None):
        value = torch.eye(4).unsqueeze(0)
        value[0, :3, 3] = torch.tensor(position)
        if rotation is not None:
            value[0, :3, :3] = rotation
        return value

    @staticmethod
    def servo(max_lead=0.08):
        return IncrementalPoseServo(
            max_lead_m=max_lead,
            max_rotation_lead_rad=0.3,
        )

    def test_reanchors_each_grip_interval_at_measured_eef(self):
        servo = self.servo()
        first_input = self.pose((1.0, 2.0, 3.0))
        current = self.pose((0.43, 0.0, 0.46))
        anchored = servo.reanchor(first_input, current)
        self.assertTrue(torch.allclose(anchored, current))

        moved_input = self.pose((1.02, 1.99, 2.97))
        target = servo.update(moved_input, current)
        self.assertTrue(
            torch.allclose(
                target[0, :3, 3], torch.tensor([0.45, -0.01, 0.43]), atol=1e-6
            )
        )

        new_current = self.pose((0.40, 0.03, 0.31))
        target = servo.reanchor(moved_input, new_current)
        self.assertTrue(torch.allclose(target, new_current))

    def test_discards_translation_beyond_tracking_horizon(self):
        servo = self.servo(max_lead=0.08)
        current = self.pose((0.43, 0.0, 0.46))
        servo.reanchor(self.pose((0.0, 0.0, 0.0)), current)
        target = servo.update(self.pose((0.5, 0.0, 0.0)), current)
        lead = torch.linalg.vector_norm(
            target[0, :3, 3] - current[0, :3, 3]
        )
        self.assertAlmostEqual(float(lead), 0.08, places=6)
        self.assertEqual(servo.lead_clamp_count, 1)
        self.assertGreater(servo.dropped_translation_m, 0.4)

        # The next reverse increment acts from the bounded target, rather than
        # forcing the arm to catch the discarded 0.42 m first.
        previous_x = float(target[0, 0, 3])
        target = servo.update(self.pose((0.45, 0.0, 0.0)), current)
        self.assertLess(float(target[0, 0, 3]), previous_x - 0.045)

    def test_integrates_rotation_increment_without_cartesian_workspace(self):
        servo = self.servo(max_lead=2.0)
        current = self.pose((0.43, 0.0, 0.46))
        initial_input = self.pose()
        servo.reanchor(initial_input, current)
        angle = torch.tensor(0.2)
        rotation = torch.tensor(
            [
                [torch.cos(angle), -torch.sin(angle), 0.0],
                [torch.sin(angle), torch.cos(angle), 0.0],
                [0.0, 0.0, 1.0],
            ]
        )
        moved_input = self.pose((0.2, 0.0, 0.2), rotation)
        target = servo.update(moved_input, current)
        self.assertTrue(
            torch.allclose(
                target[0, :3, 3], torch.tensor([0.63, 0.0, 0.26]), atol=1e-6
            )
        )
        self.assertTrue(torch.allclose(target[0, :3, :3], rotation, atol=1e-6))

    def test_discards_rotation_beyond_tracking_horizon(self):
        servo = self.servo()
        current = self.pose()
        servo.reanchor(self.pose(), current)
        rotation = torch.diag(torch.tensor([-1.0, -1.0, 1.0]))
        target = servo.update(self.pose(rotation=rotation), current)
        relative = target[0, :3, :3] @ current[0, :3, :3].T
        angle = torch.acos(torch.clamp((torch.trace(relative) - 1.0) / 2.0, -1.0, 1.0))
        self.assertAlmostEqual(float(angle), 0.3, places=5)
        self.assertEqual(servo.rotation_lead_clamp_count, 1)
        self.assertGreater(servo.dropped_rotation_rad, 2.8)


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

    def test_position_only_nullspace_uses_extra_redundancy(self):
        jacobian = torch.zeros((1, 3, 7), dtype=torch.float64)
        jacobian[0, :, :3] = torch.eye(3, dtype=torch.float64)
        current = torch.zeros((1, 7), dtype=torch.float64)
        target = torch.ones((1, 7), dtype=torch.float64)
        delta = nullspace_posture_delta(
            jacobian,
            current,
            target,
            gain=0.25,
            max_step_rad=0.02,
            damping=1.0e-6,
        )
        self.assertTrue(torch.allclose(delta[0, :3], torch.zeros(3, dtype=torch.float64), atol=1e-10))
        self.assertTrue(torch.allclose(delta[0, 3:], torch.full((4,), 0.02, dtype=torch.float64)))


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

    def test_zero_rotation_weight_does_not_cancel_translation_rotation(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :3, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, 3:6] = torch.eye(3, dtype=torch.float64)
        delta = position_priority_ik_delta(
            jacobian,
            torch.tensor([[0.01, 0.0, 0.0]], dtype=torch.float64),
            torch.tensor([[0.4, 0.0, 0.0]], dtype=torch.float64),
            position_damping=1.0e-4,
            rotation_damping=1.0e-4,
            max_position_step_m=0.1,
            max_rotation_step_rad=0.1,
            rotation_weight=0.0,
        )
        self.assertTrue(torch.allclose(delta[0, 3:], torch.zeros(4, dtype=torch.float64)))
        self.assertAlmostEqual(float(delta[0, 0]), 0.01, places=6)

    def test_zero_rotation_step_is_a_valid_position_only_command(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :6, :6] = torch.eye(6, dtype=torch.float64)
        delta = position_priority_ik_delta(
            jacobian,
            torch.tensor([[0.01, -0.02, 0.0]], dtype=torch.float64),
            torch.tensor([[0.4, 0.3, -0.2]], dtype=torch.float64),
            position_damping=1.0e-4,
            rotation_damping=1.0e-4,
            max_position_step_m=0.1,
            max_rotation_step_rad=0.0,
            rotation_weight=0.0,
        )
        self.assertTrue(torch.allclose(delta[0, 3:], torch.zeros(4, dtype=torch.float64)))
        self.assertTrue(
            torch.allclose(
                delta[0, :3],
                torch.tensor([0.01, -0.02, 0.0], dtype=torch.float64),
                atol=1.0e-6,
            )
        )


class VelocityIkMathTest(unittest.TestCase):
    def test_task_twist_combines_feedforward_feedback_and_caps_norm(self):
        linear, angular = task_space_velocity_command(
            torch.tensor([[0.02, 0.0, 0.0]]),
            torch.tensor([[0.0, 0.1, 0.0]]),
            torch.tensor([[0.01, 0.0, 0.0]]),
            torch.zeros((1, 3)),
            control_dt_s=0.1,
            position_error_gain_s=5.0,
            rotation_error_gain_s=4.0,
            max_linear_velocity_mps=0.15,
            max_angular_velocity_radps=0.3,
        )
        self.assertTrue(torch.allclose(linear, torch.tensor([[0.15, 0.0, 0.0]])))
        self.assertTrue(torch.allclose(angular, torch.tensor([[0.0, 0.3, 0.0]])))

    def test_velocity_ik_preserves_translation_priority(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :3, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, 3:6] = torch.eye(3, dtype=torch.float64)
        velocity = position_priority_ik_velocity(
            jacobian,
            torch.tensor([[0.2, -0.1, 0.05]], dtype=torch.float64),
            torch.tensor([[0.5, 0.3, -0.2]], dtype=torch.float64),
            position_damping=1.0e-4,
            rotation_damping=1.0e-4,
        )
        translated = (jacobian[:, :3] @ velocity.unsqueeze(-1)).squeeze(-1)
        self.assertTrue(
            torch.allclose(
                translated,
                torch.tensor([[0.2, -0.1, 0.05]], dtype=torch.float64),
                atol=1.0e-6,
            )
        )

    def test_rotation_cannot_cancel_translation_with_runtime_damping(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :3, :3] = torch.diag(
            torch.tensor([0.20, 0.15, 0.10], dtype=torch.float64)
        )
        jacobian[0, 3:, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, 3:6] = torch.eye(3, dtype=torch.float64)
        velocity = position_priority_ik_velocity(
            jacobian,
            torch.tensor([[0.0, 0.0, -0.30]], dtype=torch.float64),
            torch.tensor([[1.0, -0.5, 0.7]], dtype=torch.float64),
            position_damping=0.015,
            rotation_damping=0.08,
        )
        translated = (jacobian[:, :3] @ velocity.unsqueeze(-1)).squeeze(-1)
        expected_primary = torch.tensor(
            [[0.0, 0.0, -0.30 * 0.10**2 / (0.10**2 + 0.015**2)]],
            dtype=torch.float64,
        )
        self.assertTrue(torch.allclose(translated, expected_primary, atol=1.0e-10))

    def test_rotation_weight_scales_secondary_velocity_continuously(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :3, :3] = torch.eye(3, dtype=torch.float64)
        jacobian[0, 3:, 3:6] = torch.eye(3, dtype=torch.float64)
        angular = torch.tensor([[0.4, -0.2, 0.1]], dtype=torch.float64)
        full = position_priority_ik_velocity(
            jacobian,
            torch.zeros((1, 3), dtype=torch.float64),
            angular,
            position_damping=1.0e-6,
            rotation_damping=1.0e-6,
            rotation_weight=1.0,
        )
        partial = position_priority_ik_velocity(
            jacobian,
            torch.zeros((1, 3), dtype=torch.float64),
            angular,
            position_damping=1.0e-6,
            rotation_damping=1.0e-6,
            rotation_weight=0.2,
        )
        disabled = position_priority_ik_velocity(
            jacobian,
            torch.zeros((1, 3), dtype=torch.float64),
            angular,
            position_damping=1.0e-6,
            rotation_damping=1.0e-6,
            rotation_weight=0.0,
        )
        self.assertTrue(torch.allclose(partial, full * 0.2, atol=1.0e-10))
        self.assertTrue(torch.allclose(disabled, torch.zeros_like(disabled)))

    def test_secondary_velocity_projection_is_task_invariant(self):
        torch.manual_seed(7)
        jacobian = torch.randn((2, 6, 7), dtype=torch.float64)
        candidate = torch.randn((2, 7), dtype=torch.float64)
        projected = project_joint_velocity_to_nullspace(jacobian, candidate)
        residual = jacobian @ projected.unsqueeze(-1)
        self.assertLess(float(torch.max(torch.abs(residual))), 1.0e-10)

    def test_posture_velocity_stays_in_task_nullspace(self):
        jacobian = torch.zeros((1, 6, 7), dtype=torch.float64)
        jacobian[0, :, :6] = torch.eye(6, dtype=torch.float64)
        velocity = nullspace_posture_velocity(
            jacobian,
            torch.zeros((1, 7), dtype=torch.float64),
            torch.ones((1, 7), dtype=torch.float64),
            gain_s=0.5,
            max_velocity_radps=0.2,
            damping=1.0e-6,
        )
        self.assertTrue(torch.allclose(velocity[0, :6], torch.zeros(6, dtype=torch.float64)))
        self.assertAlmostEqual(float(velocity[0, 6]), 0.2)

    def test_joint_limit_avoidance_points_inward(self):
        limits = torch.tensor([[[-1.0, 1.0], [-1.0, 1.0], [-1.0, 1.0]]])
        velocity = joint_limit_avoidance_velocity(
            torch.tensor([[-0.88, 0.0, 0.88]]),
            limits,
            limit_margin_rad=0.1,
            influence_distance_rad=0.2,
            max_velocity_radps=0.3,
        )
        self.assertGreater(float(velocity[0, 0]), 0.0)
        self.assertAlmostEqual(float(velocity[0, 1]), 0.0)
        self.assertLess(float(velocity[0, 2]), 0.0)

    def test_joint_reference_uses_one_scale_for_speed_and_tracking(self):
        limits = torch.tensor([[[-2.0, 2.0], [-2.0, 2.0]]])
        next_reference, limited = integrate_joint_velocity_reference(
            torch.zeros((1, 2)),
            torch.zeros((1, 2)),
            torch.tensor([[2.0, 1.0]]),
            limits,
            control_dt_s=0.1,
            max_velocity_radps=(1.0, 0.5),
            max_tracking_error_rad=(0.05, 0.05),
            limit_margin_rad=0.1,
        )
        self.assertTrue(torch.allclose(limited, torch.tensor([[0.5, 0.25]])))
        self.assertTrue(torch.allclose(next_reference, torch.tensor([[0.05, 0.025]])))
        self.assertAlmostEqual(float(limited[0, 0] / limited[0, 1]), 2.0)

    def test_non_finite_velocity_fails_closed(self):
        limits = torch.tensor([[[-1.0, 1.0], [-1.0, 1.0]]])
        next_reference, limited = integrate_joint_velocity_reference(
            torch.zeros((1, 2)),
            torch.zeros((1, 2)),
            torch.tensor([[float("nan"), float("inf")]]),
            limits,
            control_dt_s=1.0 / 60.0,
            max_velocity_radps=1.0,
            max_tracking_error_rad=0.05,
            limit_margin_rad=0.03,
        )
        self.assertTrue(torch.equal(limited, torch.zeros_like(limited)))
        self.assertTrue(torch.equal(next_reference, torch.zeros_like(next_reference)))


if __name__ == "__main__":
    unittest.main()
