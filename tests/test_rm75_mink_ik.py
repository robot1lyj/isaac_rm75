import unittest

import numpy as np

from control.rm75_mink_ik import (
    ARM_JOINT_NAMES,
    Rm75MinkConfig,
    matrix_to_pose,
    pose_to_matrix,
    tool_target_to_ee_target,
)


class Rm75MinkContractTest(unittest.TestCase):
    def test_pose_normalizes_quaternion(self):
        matrix = pose_to_matrix((1.0, 2.0, 3.0), (0.0, 0.0, 0.0, 2.0))
        np.testing.assert_allclose(matrix[:3, :3], np.eye(3))
        np.testing.assert_allclose(matrix[:3, 3], (1.0, 2.0, 3.0))

    def test_tool_offset_is_removed_in_tool_frame(self):
        tool = pose_to_matrix((1.0, 2.0, 3.0), (0.0, 0.0, 0.0, 1.0))
        ee = tool_target_to_ee_target(tool)
        np.testing.assert_allclose(ee[:3, 3], (1.0, 2.0, 2.9265))

    def test_pose_matrix_round_trip(self):
        source = pose_to_matrix(
            (0.25, -0.5, 1.2),
            (0.2, -0.3, 0.1, 0.9),
        )
        position, quaternion = matrix_to_pose(source)
        reconstructed = pose_to_matrix(position, quaternion)
        np.testing.assert_allclose(reconstructed, source, atol=1e-9)

    def test_config_freezes_arm_joint_order(self):
        config = Rm75MinkConfig()
        self.assertEqual(config.joint_names, ARM_JOINT_NAMES)
        self.assertEqual(config.base_frame, "base_footprint")
        self.assertEqual(config.ee_frame, "link7")
        self.assertEqual(config.gripper_joint_name, "gripper_joint")

    def test_invalid_quaternion_is_rejected(self):
        with self.assertRaises(ValueError):
            pose_to_matrix((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
