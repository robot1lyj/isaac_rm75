#!/usr/bin/env python3
"""Exercise downward motion, transport hold, and repeated B on a live runtime."""

from __future__ import annotations

import argparse
import copy
import json
import math
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from std_msgs.msg import Bool, String, UInt8


class LiveProbe(Node):
    """发布测试输入并采集末端位姿与运行状态的 ROS 2 探针。"""

    def __init__(self) -> None:
        super().__init__("rm75_vr_live_ros_probe")
        self.pose: PoseStamped | None = None
        self.status: dict | None = None
        self.create_subscription(PoseStamped, "/rm75/ee_pose", self._on_pose, 10)
        self.create_subscription(String, "/rm75/collection/status", self._on_status, 10)
        self.pose_pub = self.create_publisher(
            PoseStamped, "/isaac_vr/right_mapper_pose", 10
        )
        self.grip_pub = self.create_publisher(Bool, "/isaac_vr/right_grip_active", 10)
        self.abort_pub = self.create_publisher(UInt8, "/isaac_vr/collection/abort", 10)

    def _on_pose(self, message: PoseStamped) -> None:
        self.pose = message

    def _on_status(self, message: String) -> None:
        self.status = json.loads(message.data)


def spin_until(node: LiveProbe, predicate, timeout_s: float, reason: str) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.05)
        if predicate():
            return
    raise TimeoutError(reason)


def position(message: PoseStamped) -> tuple[float, float, float]:
    return (
        float(message.pose.position.x),
        float(message.pose.position.y),
        float(message.pose.position.z),
    )


def distance(left, right) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))


def publish_for(node: LiveProbe, *, pose, grip: bool, duration_s: float) -> None:
    grip_message = Bool(data=grip)
    deadline = time.monotonic() + duration_s
    while time.monotonic() < deadline:
        pose.header.stamp = node.get_clock().now().to_msg()
        node.pose_pub.publish(pose)
        node.grip_pub.publish(grip_message)
        rclpy.spin_once(node, timeout_sec=0.0)
        time.sleep(1.0 / 30.0)


def wait_reset_count(node: LiveProbe, expected: int) -> None:
    spin_until(
        node,
        lambda: node.status is not None
        and int(node.status.get("reset_count", -1)) >= expected,
        3.0,
        f"reset_count did not reach {expected}",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--down-m", type=float, default=0.03)
    parser.add_argument("--drive-s", type=float, default=2.0)
    parser.add_argument("--skip-reset", action="store_true")
    args = parser.parse_args()
    if not 0.01 <= args.down_m <= 0.20:
        parser.error("--down-m must be within [0.01, 0.20]")
    if not 0.5 <= args.drive_s <= 10.0:
        parser.error("--drive-s must be within [0.5, 10.0]")

    rclpy.init()
    node = LiveProbe()
    try:
        spin_until(
            node,
            lambda: node.pose is not None and node.status is not None,
            5.0,
            "runtime pose/status unavailable",
        )
        initial_pose = copy.deepcopy(node.pose)
        initial_position = position(initial_pose)
        initial_reset_count = int(node.status["reset_count"])
        target = copy.deepcopy(initial_pose)
        target.header.frame_id = "base_footprint"
        target.pose.position.z -= args.down_m

        publish_for(node, pose=target, grip=False, duration_s=0.35)
        publish_for(node, pose=target, grip=True, duration_s=args.drive_s)
        spin_until(node, lambda: node.pose is not None, 1.0, "EEF pose disappeared")
        time.sleep(0.6)
        rclpy.spin_once(node, timeout_sec=0.1)
        lower_position = position(node.pose)
        downward_m = initial_position[2] - lower_position[2]
        minimum_downward_m = max(0.01, args.down_m - 0.005)
        if downward_m < minimum_downward_m:
            raise RuntimeError(
                "live EEF did not reach the requested downward motion: "
                f"requested={args.down_m:.9g} m actual={downward_m:.9g} m "
                f"minimum={minimum_downward_m:.9g} m"
            )

        # Do not publish release: this deliberately exercises transport timeout.
        hold_deadline = time.monotonic() + 2.0
        while time.monotonic() < hold_deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
        held_position = position(node.pose)
        hold_drift_m = distance(lower_position, held_position)
        lower_joint_positions = dict(node.status.get("arm_joint_pos_rad", {}))
        lower_joint_targets = dict(node.status.get("arm_joint_target_rad", {}))
        lower_joint_efforts = dict(node.status.get("arm_joint_effort_nm", {}))
        arm_contact_forces = dict(node.status.get("arm_contact_force_n", {}))
        link4_contact_pairs = list(node.status.get("link4_contact_pairs", []))
        eef_target_error_m = float(node.status.get("eef_target_error_m", math.nan))
        jacobian_min_singular = float(
            node.status.get("jacobian_min_singular", math.nan)
        )
        if int(node.status["reset_count"]) != initial_reset_count:
            raise RuntimeError("VR transport timeout caused an automatic reset")
        if node.status.get("state") != "paused":
            raise RuntimeError(f"transport timeout state is {node.status.get('state')!r}")
        if hold_drift_m > 0.002:
            raise RuntimeError(f"live lower pose drifted: {hold_drift_m:.9g} m")

        if not args.skip_reset:
            abort = UInt8(data=1)
            node.abort_pub.publish(abort)
            wait_reset_count(node, initial_reset_count + 1)
            node.abort_pub.publish(abort)
            wait_reset_count(node, initial_reset_count + 2)

        result = {
            "automatic_reset": False,
            "requested_downward_m": args.down_m,
            "downward_m": downward_m,
            "eef_target_error_m": eef_target_error_m,
            "hold_drift_m": hold_drift_m,
            "lower_joint_pos_rad": lower_joint_positions,
            "lower_joint_target_rad": lower_joint_targets,
            "initial_position_m": initial_position,
            "lower_position_m": lower_position,
            "lower_joint_effort_nm": lower_joint_efforts,
            "arm_contact_force_n": arm_contact_forces,
            "link4_contact_pairs": link4_contact_pairs,
            "jacobian_min_singular": jacobian_min_singular,
            "repeated_b_sequence": 1,
            "reset_count_before": initial_reset_count,
            "reset_count_after": int(node.status["reset_count"]),
            "transport_timeout_state": "paused",
        }
        print("RM75_VR_LIVE_ROS_OK " + json.dumps(result, sort_keys=True))
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
