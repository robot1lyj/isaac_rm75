#!/usr/bin/env python3
"""FASIM compatibility backend for the RM75 JointTrajectory boundary.

This node is used only while the image lacks ``controller_manager``.  It
consumes the same ``JointTrajectory`` topic that the formal
``joint_trajectory_controller`` will consume and publishes the named
``sensor_msgs/msg/JointState`` command expected by Isaac's ROS 2 Action Graph.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from control.rm75_trajectory_backend_core import (  # noqa: E402
    Rm75BackendTrajectoryPoint,
    Rm75TrajectoryBackendCore,
)


class Rm75TrajectoryBackendNode:
    """ROS 2 shell around the pure trajectory backend core."""

    def __init__(self, rclpy, Node, JointState, JointTrajectory, String) -> None:
        del rclpy
        self._JointState = JointState
        self._String = String
        self._node = Node("rm75_trajectory_backend")
        self._node.declare_parameter("state_topic", "/joint_states")
        self._node.declare_parameter(
            "trajectory_topic",
            "/rm75_joint_trajectory_controller/joint_trajectory",
        )
        self._node.declare_parameter("command_topic", "/joint_command")
        self._node.declare_parameter("status_topic", "/rm75/trajectory_backend_status")
        self._node.declare_parameter("control_period_s", 0.005)
        self._node.declare_parameter("trajectory_timeout_s", 0.25)
        self._node.declare_parameter("joint_names", [
            "joint1", "joint2", "joint3", "joint4",
            "joint5", "joint6", "joint7", "gripper_joint",
        ])

        names = tuple(str(value) for value in self._node.get_parameter("joint_names").value)
        self._core = Rm75TrajectoryBackendCore(
            joint_names=names,
            trajectory_timeout_s=float(self._node.get_parameter("trajectory_timeout_s").value),
        )
        self._state_topic = str(self._node.get_parameter("state_topic").value)
        self._trajectory_topic = str(self._node.get_parameter("trajectory_topic").value)
        self._command_topic = str(self._node.get_parameter("command_topic").value)
        self._period_s = float(self._node.get_parameter("control_period_s").value)
        if self._period_s <= 0.0:
            raise ValueError("control_period_s must be positive")
        self._fault: str | None = None
        self._last_status: str | None = None
        self._last_status_time = -float("inf")
        self._published_command_count = 0

        self._state_sub = self._node.create_subscription(
            JointState, self._state_topic, self._on_state, 10
        )
        self._trajectory_sub = self._node.create_subscription(
            JointTrajectory, self._trajectory_topic, self._on_trajectory, 10
        )
        self._command_pub = self._node.create_publisher(JointState, self._command_topic, 10)
        self._status_pub = self._node.create_publisher(
            String,
            str(self._node.get_parameter("status_topic").value),
            10,
        )
        self._timer = self._node.create_timer(self._period_s, self._on_timer)
        self._node.get_logger().info(
            f"RM75 trajectory backend ready: trajectory={self._trajectory_topic} "
            f"command={self._command_topic} joints={list(names)}"
        )

    def _now(self) -> float:
        return self._node.get_clock().now().nanoseconds * 1e-9

    def _on_state(self, message) -> None:
        try:
            self._core.update_state(message.name, message.position)
            self._fault = None
        except (RuntimeError, ValueError) as error:
            self._fault = f"invalid_joint_state:{error}"

    def _on_trajectory(self, message) -> None:
        try:
            points = []
            for point in message.points:
                velocities = tuple(point.velocities) if point.velocities else (0.0,) * len(point.positions)
                duration = float(point.time_from_start.sec) + float(point.time_from_start.nanosec) * 1e-9
                points.append(
                    Rm75BackendTrajectoryPoint(
                        positions=tuple(point.positions),
                        velocities=velocities,
                        time_from_start_s=duration,
                    )
                )
            self._core.accept_trajectory(message.joint_names, points, now=self._now())
            self._fault = None
        except (RuntimeError, ValueError) as error:
            self._fault = f"invalid_trajectory:{error}"
            self._node.get_logger().warning(self._fault)

    def _on_timer(self) -> None:
        try:
            output = self._core.step(now=self._now())
        except (RuntimeError, ValueError) as error:
            self._fault = f"backend_step_failed:{error}"
            output = None
        if output is not None:
            command = self._JointState()
            command.header.stamp = self._node.get_clock().now().to_msg()
            command.name = list(output.joint_names)
            command.position = list(output.positions)
            command.velocity = list(output.velocities)
            self._command_pub.publish(command)
            self._published_command_count += 1
        self._publish_status(output)

    def _publish_status(self, output=None) -> None:
        now = self._now()
        if now - self._last_status_time < 0.10:
            return
        payload = {
            "ready": output is not None and self._fault is None,
            "initialized": self._core.initialized,
            "trajectory_received": self._core.trajectory_received,
            "active": bool(output.active) if output is not None else False,
            "holding": bool(output.holding) if output is not None else False,
            "timed_out": bool(output.timed_out) if output is not None else False,
            "fault": self._fault,
        }
        serialized = json.dumps(payload, sort_keys=True)
        if serialized == self._last_status:
            return
        message = self._String()
        message.data = serialized
        self._status_pub.publish(message)
        self._last_status = serialized
        self._last_status_time = now


def main(args=None) -> None:
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String
    from trajectory_msgs.msg import JointTrajectory

    rclpy.init(args=args)
    node = Rm75TrajectoryBackendNode(rclpy, Node, JointState, JointTrajectory, String)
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
