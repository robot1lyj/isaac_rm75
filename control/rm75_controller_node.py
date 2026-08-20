#!/usr/bin/env python3
"""ROS 2 compatibility wrapper around :mod:`rm75_controller_core`.

This node is the first FASIM smoke-test adapter.  It deliberately uses
``sensor_msgs/msg/JointState`` for both the target input and the Isaac
``/joint_command`` compatibility output until ``rm75_control_msgs`` and a
formal ``ros2_control`` ControllerInterface are added.  The shaping behavior
is shared with that future controller through ``Rm75ControllerCore``.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from control.rm75_controller_core import (  # noqa: E402
    JointLimit,
    Rm75ControllerConfig,
    Rm75ControllerCore,
)


JOINT_NAMES = (
    "joint1",
    "joint2",
    "joint3",
    "joint4",
    "joint5",
    "joint6",
    "joint7",
    "gripper_joint",
)
DEFAULT_LOWER = (-3.1, -2.268, -3.1, -2.355, -3.1, -2.233, -6.28, 0.0)
DEFAULT_UPPER = (3.1, 2.268, 3.1, 2.355, 3.1, 2.233, 6.28, 1.0)
DEFAULT_MAX_VELOCITY = (3.14, 3.14, 3.92, 3.92, 3.92, 3.92, 3.92, 3.141592654)
# These are controller safety defaults, not RealMan torque/servo limits.  They
# are intentionally conservative until the real hardware adapter is identified.
DEFAULT_MAX_ACCELERATION = (6.0, 6.0, 8.0, 8.0, 8.0, 8.0, 8.0, 12.0)


class Rm75ControllerNode:
    """ROS 2 topic adapter for the bounded RM75 target core."""

    def __init__(self, rclpy, Node, JointState, SetBool, String) -> None:
        self._rclpy = rclpy
        self._JointState = JointState
        self._String = String
        self._node = Node("rm75_controller")

        self._node.declare_parameter("state_topic", "/joint_states")
        self._node.declare_parameter("target_topic", "/rm75/joint_target")
        self._node.declare_parameter("command_topic", "/joint_command")
        self._node.declare_parameter("status_topic", "/rm75/controller_status")
        self._node.declare_parameter("control_period_s", 0.01)
        self._node.declare_parameter("watchdog_timeout_s", 0.20)
        self._node.declare_parameter("joint_names", list(JOINT_NAMES))
        self._node.declare_parameter("lower_limits", list(DEFAULT_LOWER))
        self._node.declare_parameter("upper_limits", list(DEFAULT_UPPER))
        self._node.declare_parameter("max_velocities", list(DEFAULT_MAX_VELOCITY))
        self._node.declare_parameter("max_accelerations", list(DEFAULT_MAX_ACCELERATION))

        names = tuple(str(value) for value in self._node.get_parameter("joint_names").value)
        lower = tuple(float(value) for value in self._node.get_parameter("lower_limits").value)
        upper = tuple(float(value) for value in self._node.get_parameter("upper_limits").value)
        velocities = tuple(float(value) for value in self._node.get_parameter("max_velocities").value)
        accelerations = tuple(float(value) for value in self._node.get_parameter("max_accelerations").value)
        lengths = {len(names), len(lower), len(upper), len(velocities), len(accelerations)}
        if len(lengths) != 1:
            raise ValueError("joint_names and all limit arrays must have the same length")
        limits = {
            name: JointLimit(lower[index], upper[index], velocities[index], accelerations[index])
            for index, name in enumerate(names)
        }
        config = Rm75ControllerConfig(
            joint_names=names,
            limits=limits,
            watchdog_timeout_s=float(self._node.get_parameter("watchdog_timeout_s").value),
            max_step_s=float(self._node.get_parameter("control_period_s").value),
        )
        self._core = Rm75ControllerCore(config)
        self._state_topic = str(self._node.get_parameter("state_topic").value)
        self._command_topic = str(self._node.get_parameter("command_topic").value)
        self._latest_state: dict[str, float] | None = None
        self._fault: str | None = None
        self._last_status: str | None = None
        self._last_status_time = -float("inf")

        self._state_sub = self._node.create_subscription(
            JointState,
            self._state_topic,
            self._on_state,
            10,
        )
        self._target_sub = self._node.create_subscription(
            JointState,
            str(self._node.get_parameter("target_topic").value),
            self._on_target,
            10,
        )
        self._command_pub = self._node.create_publisher(JointState, self._command_topic, 10)
        self._status_pub = self._node.create_publisher(
            String,
            str(self._node.get_parameter("status_topic").value),
            10,
        )
        self._timer = self._node.create_timer(
            float(self._node.get_parameter("control_period_s").value),
            self._on_timer,
        )
        self._estop_srv = self._node.create_service(
            SetBool,
            "/rm75/controller/estop",
            self._on_estop,
        )
        self._node.get_logger().info(
            f"RM75 controller adapter ready: state={self._state_topic} command={self._command_topic} "
            f"joints={list(names)}"
        )

    def _now(self) -> float:
        return self._node.get_clock().now().nanoseconds * 1e-9

    def _on_state(self, message) -> None:
        if len(message.name) != len(message.position):
            self._fault = "joint_state_name_position_length_mismatch"
            return
        raw = dict(zip(message.name, message.position))
        names = self._core.config.joint_names
        if any(name not in raw for name in names):
            self._fault = "joint_state_missing_controlled_joint"
            return
        self._latest_state = {name: float(raw[name]) for name in names}
        self._fault = None

    def _on_target(self, message) -> None:
        if not message.position:
            self._fault = "empty_joint_target"
            return
        names = tuple(message.name) if message.name else self._core.config.joint_names
        try:
            self._core.set_target(names, message.position, now=self._now())
            self._fault = None
        except (RuntimeError, ValueError) as error:
            self._fault = f"invalid_joint_target:{error}"
            self._node.get_logger().warning(self._fault)

    def _on_estop(self, request, response):
        if request.data:
            self._core.request_estop()
            response.success = True
            response.message = "RM75 soft-estop latched"
        else:
            self._core.clear_estop()
            response.success = True
            response.message = "RM75 soft-estop cleared; a fresh target is required"
        return response

    def _on_timer(self) -> None:
        if self._latest_state is None or self._fault is not None:
            self._publish_status()
            return
        try:
            output = self._core.step(self._latest_state, self._now())
        except (RuntimeError, ValueError) as error:
            self._fault = f"controller_step_failed:{error}"
            self._publish_status()
            return
        command = self._JointState()
        command.header.stamp = self._node.get_clock().now().to_msg()
        command.name = list(output.joint_names)
        command.position = list(output.positions)
        command.velocity = list(output.velocities)
        self._command_pub.publish(command)
        self._publish_status(output)

    def _publish_status(self, output=None) -> None:
        now = self._now()
        if now - self._last_status_time < 0.10:
            return
        if output is None:
            payload = {
                "ready": False,
                "initialized": self._core.initialized,
                "fault": self._fault,
                "estopped": self._core.estopped,
            }
        else:
            payload = {
                "ready": True,
                "initialized": output.initialized,
                "timed_out": output.timed_out,
                "estopped": output.estopped,
                "target_clamped": output.target_clamped,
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
    from geometry_msgs.msg import PoseStamped  # noqa: F401  # bridge smoke import
    from rclpy.node import Node
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String
    from std_srvs.srv import SetBool

    del PoseStamped
    rclpy.init(args=args)
    node = Rm75ControllerNode(rclpy, Node, JointState, SetBool, String)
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
