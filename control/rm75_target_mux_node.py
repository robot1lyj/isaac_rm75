#!/usr/bin/env python3
"""ROS 2 shell for the RM75 single-writer arm/gripper target mux."""

from __future__ import annotations

from pathlib import Path
import sys
import time

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from control.rm75_target_mux_core import Rm75TargetMuxCore  # noqa: E402


class Rm75TargetMuxNode:
    """Merge arm/gripper targets while keeping one downstream command writer."""

    def __init__(self, rclpy, Node, JointTarget):
        self._rclpy = rclpy
        self._JointTarget = JointTarget
        self._node = Node("rm75_target_mux")
        self._node.declare_parameter("arm_target_topic", "/rm75/joint_target")
        self._node.declare_parameter("gripper_target_topic", "/rm75/gripper_target")
        self._node.declare_parameter("merged_target_topic", "/rm75/joint_target_merged")
        self._node.declare_parameter("arm_timeout_sec", 0.25)
        self._node.declare_parameter("status_topic", "/rm75/target_mux_status")

        self._core = Rm75TargetMuxCore(
            arm_timeout_s=float(self._node.get_parameter("arm_timeout_sec").value)
        )
        self._pub = self._node.create_publisher(
            JointTarget,
            str(self._node.get_parameter("merged_target_topic").value),
            10,
        )
        self._arm_sub = self._node.create_subscription(
            JointTarget,
            str(self._node.get_parameter("arm_target_topic").value),
            self._on_target,
            10,
        )
        self._gripper_sub = self._node.create_subscription(
            JointTarget,
            str(self._node.get_parameter("gripper_target_topic").value),
            self._on_target,
            10,
        )
        self._node.get_logger().info(
            "RM75 target mux ready: "
            f"arm={self._node.get_parameter('arm_target_topic').value} "
            f"gripper={self._node.get_parameter('gripper_target_topic').value} "
            f"merged={self._node.get_parameter('merged_target_topic').value}"
        )

    def _on_target(self, message) -> None:
        try:
            duration = float(message.minimum_duration.sec) + float(message.minimum_duration.nanosec) / 1e9
            merged = self._core.update(
                message.joint_names,
                message.position,
                velocity=message.velocity,
                acceleration=message.acceleration,
                minimum_duration_s=duration,
                now=time.monotonic(),
            )
        except (TypeError, ValueError) as error:
            self._node.get_logger().warning(f"rejecting invalid RM75 target: {error}")
            return
        if merged is None:
            return
        output = self._JointTarget()
        output.header = message.header
        output.joint_names = list(merged.joint_names)
        output.position = list(merged.positions)
        output.velocity = list(merged.velocity)
        output.acceleration = list(merged.acceleration)
        output.minimum_duration.sec = int(merged.minimum_duration_s)
        output.minimum_duration.nanosec = int(round((merged.minimum_duration_s % 1.0) * 1e9))
        self._pub.publish(output)


def main(args=None) -> None:
    import rclpy
    from rclpy.node import Node
    from rm75_control_msgs.msg import JointTarget

    rclpy.init(args=args)
    node = Rm75TargetMuxNode(rclpy, Node, JointTarget)
    try:
        rclpy.spin(node._node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node._node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
