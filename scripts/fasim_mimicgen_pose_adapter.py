#!/usr/bin/env python3
"""Pose/action conversions shared by the future FaSim MimicGen interface."""

from __future__ import annotations

import argparse

import numpy as np


POSITION_SCALE_M = 0.05
ROTATION_SCALE_RAD = 0.25


def axis_angle_to_matrix(axis_angle: np.ndarray) -> np.ndarray:
    vector = np.asarray(axis_angle, dtype=np.float64)
    angle = float(np.linalg.norm(vector))
    if angle < 1e-12:
        return np.eye(3, dtype=np.float64)
    axis = vector / angle
    x, y, z = axis
    skew = np.array(((0.0, -z, y), (z, 0.0, -x), (-y, x, 0.0)))
    return np.eye(3) + np.sin(angle) * skew + (1.0 - np.cos(angle)) * (skew @ skew)


def matrix_to_axis_angle(rotation: np.ndarray) -> np.ndarray:
    matrix = np.asarray(rotation, dtype=np.float64)
    cosine = np.clip((np.trace(matrix) - 1.0) * 0.5, -1.0, 1.0)
    angle = float(np.arccos(cosine))
    if angle < 1e-12:
        return np.zeros(3, dtype=np.float64)
    vector = np.array(
        (
            matrix[2, 1] - matrix[1, 2],
            matrix[0, 2] - matrix[2, 0],
            matrix[1, 0] - matrix[0, 1],
        )
    )
    if abs(np.pi - angle) < 1e-5:
        eigenvalues, eigenvectors = np.linalg.eigh(matrix)
        axis = eigenvectors[:, int(np.argmax(eigenvalues))]
        return axis * angle
    return vector * (0.5 * angle / np.sin(angle))


class FaSimMimicGenPoseAdapter:
    """Implement the pose conversion methods required by an MG environment interface."""

    def __init__(
        self,
        position_scale_m: float = POSITION_SCALE_M,
        rotation_scale_rad: float = ROTATION_SCALE_RAD,
    ) -> None:
        self.position_scale_m = float(position_scale_m)
        self.rotation_scale_rad = float(rotation_scale_rad)

    def target_pose_to_action(
        self,
        current_pose: np.ndarray,
        target_pose: np.ndarray,
        gripper_action: float,
    ) -> np.ndarray:
        current = np.asarray(current_pose, dtype=np.float64)
        target = np.asarray(target_pose, dtype=np.float64)
        delta_position = np.clip(
            (target[:3, 3] - current[:3, 3]) / self.position_scale_m,
            -1.0,
            1.0,
        )
        delta_rotation = target[:3, :3] @ current[:3, :3].T
        rotation_action = np.clip(
            matrix_to_axis_angle(delta_rotation) / self.rotation_scale_rad,
            -1.0,
            1.0,
        )
        return np.concatenate(
            (delta_position, rotation_action, (float(gripper_action),))
        ).astype(np.float32)

    def action_to_target_pose(
        self,
        current_pose: np.ndarray,
        action: np.ndarray,
    ) -> np.ndarray:
        current = np.asarray(current_pose, dtype=np.float64)
        command = np.asarray(action, dtype=np.float64)
        if command.shape != (7,):
            raise ValueError(f"expected action shape (7,), got {command.shape}")
        target = np.eye(4, dtype=np.float64)
        target[:3, 3] = current[:3, 3] + command[:3] * self.position_scale_m
        delta_rotation = axis_angle_to_matrix(
            command[3:6] * self.rotation_scale_rad
        )
        target[:3, :3] = delta_rotation @ current[:3, :3]
        return target.astype(np.float32)

    @staticmethod
    def action_to_gripper_action(action: np.ndarray) -> np.ndarray:
        return np.asarray(action, dtype=np.float32)[-1:]


def self_test() -> None:
    adapter = FaSimMimicGenPoseAdapter()
    current = np.eye(4, dtype=np.float32)
    current[:3, 3] = (0.1, -0.2, 0.8)
    expected_action = np.array((0.4, -0.3, 0.2, 0.1, -0.2, 0.3, -1.0))
    target = adapter.action_to_target_pose(current, expected_action)
    reconstructed = adapter.target_pose_to_action(current, target, -1.0)
    if not np.allclose(reconstructed, expected_action, atol=1e-6):
        raise AssertionError(f"pose/action round trip failed: {reconstructed}")
    if not np.array_equal(adapter.action_to_gripper_action(expected_action), (-1.0,)):
        raise AssertionError("gripper extraction failed")
    print("FASIM_MIMICGEN_ADAPTER_SELF_TEST success=true")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if not args.self_test:
        parser.error("pass --self-test to run the standalone validation")
    self_test()


if __name__ == "__main__":
    main()
