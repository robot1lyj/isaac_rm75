#!/usr/bin/env python3
"""ROS 2 adapter from RM75 JointTarget to a standard JTC trajectory topic."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from control.rm75_control_defaults import (  # noqa: E402
    DEFAULT_LOWER,
    DEFAULT_MAX_ACCELERATION,
    DEFAULT_MAX_VELOCITY,
    DEFAULT_UPPER,
    JOINT_NAMES,
)
from control.rm75_target_adapter_core import Rm75TargetAdapterCore  # noqa: E402


class Rm75TargetAdapterNode:
    """Middleware shell; all safety and trajectory semantics live in the core."""

    def __init__(self, rclpy, Node, JointState, JointTarget, JointTrajectory, JointTrajectoryPoint, Duration, SetBool, String):
        self._rclpy = rclpy
        self._JointState = JointState
        self._JointTarget = JointTarget
        self._JointTrajectory = JointTrajectory
        self._JointTrajectoryPoint = JointTrajectoryPoint
        self._Duration = Duration
        self._String = String
        self._node = Node("rm75_target_adapter")

        self._node.declare_parameter("state_topic", "/joint_states")
        self._node.declare_parameter("target_topic", "/rm75/joint_target_merged")
        self._node.declare_parameter(
            "trajectory_topic",
            "/rm75_joint_trajectory_controller/joint_trajectory",
        )
        self._node.declare_parameter("status_topic", "/rm75/target_adapter_status")
        # Match the formal controller_manager update rate (200 Hz) by default;
        # the value remains configurable for a slower hardware adapter.
        self._node.declare_parameter("control_period_s", 0.005)
        self._node.declare_parameter("trajectory_horizon_s", 0.02)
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
        from control.rm75_controller_core import JointLimit, Rm75ControllerConfig

        config = Rm75ControllerConfig(
            joint_names=names,
            limits={
                name: JointLimit(lower[index], upper[index], velocities[index], accelerations[index])
                for index, name in enumerate(names)
            },
            watchdog_timeout_s=float(self._node.get_parameter("watchdog_timeout_s").value),
            max_step_s=float(self._node.get_parameter("control_period_s").value),
        )
        self._core = Rm75TargetAdapterCore(config)
        self._state_topic = str(self._node.get_parameter("state_topic").value)
        self._target_topic = str(self._node.get_parameter("target_topic").value)
        self._trajectory_topic = str(self._node.get_parameter("trajectory_topic").value)
        self._control_period_s = float(self._node.get_parameter("control_period_s").value)
        self._trajectory_horizon_s = float(self._node.get_parameter("trajectory_horizon_s").value)
        if self._control_period_s <= 0.0 or self._trajectory_horizon_s <= 0.0:
            raise ValueError("control_period_s and trajectory_horizon_s must be positive")
        self._latest_state: dict[str, float] | None = None
        self._fault: str | None = None
        self._last_status: str | None = None
        self._last_status_time = -float("inf")

        self._state_sub = self._node.create_subscription(JointState, self._state_topic, self._on_state, 10)
        self._target_sub = self._node.create_subscription(JointTarget, self._target_topic, self._on_target, 10)
        self._trajectory_pub = self._node.create_publisher(JointTrajectory, self._trajectory_topic, 10)
        self._status_pub = self._node.create_publisher(
            String,
            str(self._node.get_parameter("status_topic").value),
            10,
        )
        self._timer = self._node.create_timer(self._control_period_s, self._on_timer)
        self._estop_srv = self._node.create_service(SetBool, "/rm75/controller/estop", self._on_estop)
        self._node.get_logger().info(
            f"RM75 target adapter ready: target={self._target_topic} trajectory={self._trajectory_topic}"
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
        try:
            if not self._core.initialized:
                self._core.initialize(self._latest_state, now=self._now())
            self._fault = None
        except (RuntimeError, ValueError) as error:
            self._fault = f"invalid_joint_state:{error}"

    def _on_target(self, message) -> None:
        positions = tuple(float(value) for value in message.position)
        if not positions:
            self._fault = "empty_joint_target"
            return
        names = tuple(str(value) for value in message.joint_names) or self._core.config.joint_names
        duration = getattr(message, "minimum_duration", None)
        minimum_duration_s = None
        if duration is not None:
            minimum_duration_s = float(duration.sec) + float(duration.nanosec) * 1e-9
        try:
            self._core.set_target(
                names,
                positions,
                now=self._now(),
                minimum_duration_s=minimum_duration_s,
            )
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
            point = self._core.step(
                self._latest_state,
                now=self._now(),
                time_from_start_s=self._trajectory_horizon_s,
            )
        except (RuntimeError, ValueError) as error:
            self._fault = f"adapter_step_failed:{error}"
            self._publish_status()
            return
        trajectory = self._JointTrajectory()
        trajectory.header.stamp = self._node.get_clock().now().to_msg()
        trajectory.joint_names = list(point.joint_names)
        trajectory_point = self._JointTrajectoryPoint()
        trajectory_point.positions = list(point.positions)
        trajectory_point.velocities = list(point.velocities)
        duration = self._Duration()
        duration.sec = int(point.time_from_start_s)
        duration.nanosec = int(round((point.time_from_start_s - duration.sec) * 1e9))
        if duration.nanosec >= 1_000_000_000:
            duration.sec += 1
            duration.nanosec -= 1_000_000_000
        trajectory_point.time_from_start = duration
        trajectory.points = [trajectory_point]
        self._trajectory_pub.publish(trajectory)
        self._publish_status(point)

    def _publish_status(self, point=None) -> None:
        now = self._now()
        if now - self._last_status_time < 0.10:
            return
        if point is None:
            payload = {
                "ready": False,
                "initialized": self._core.initialized,
                "fault": self._fault,
                "estopped": self._core.estopped,
            }
        else:
            payload = {
                "ready": True,
                "initialized": self._core.initialized,
                "estopped": self._core.estopped,
                "fault": self._fault,
                "trajectory_horizon_s": point.time_from_start_s,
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
    from builtin_interfaces.msg import Duration
    from rclpy.node import Node
    from rm75_control_msgs.msg import JointTarget
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String
    from std_srvs.srv import SetBool
    from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

    rclpy.init(args=args)
    node = Rm75TargetAdapterNode(
        rclpy,
        Node,
        JointState,
        JointTarget,
        JointTrajectory,
        JointTrajectoryPoint,
        Duration,
        SetBool,
        String,
    )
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
