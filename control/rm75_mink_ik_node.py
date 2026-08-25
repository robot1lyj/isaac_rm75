#!/usr/bin/env python3
"""ROS 2 shell for the simulator-independent RM75 Mink runtime."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from control.rm75_control_defaults import DEFAULT_MAX_VELOCITY, JOINT_NAMES  # noqa: E402
from control.rm75_mink_ik import (  # noqa: E402
    ARM_JOINT_NAMES,
    DEFAULT_TOOL_OFFSET_XYZ,
    Rm75MinkConfig,
    Rm75MinkRuntime,
)


class Rm75MinkIkNode:
    """Latest-target ROS node; it never publishes Isaac compatibility commands."""

    def __init__(self, rclpy, Node, PoseStamped, JointState, JointTarget, String):
        self._rclpy = rclpy
        self._PoseStamped = PoseStamped
        self._JointTarget = JointTarget
        self._String = String
        self._node = Node("rm75_mink_ik")

        self._node.declare_parameter(
            "robot_urdf",
            "models/rm75_scout_planning/rm75_scout_planning.urdf",
        )
        self._node.declare_parameter("base_frame", "base_footprint")
        self._node.declare_parameter("ee_frame", "link7")
        self._node.declare_parameter("ee_frame_type", "body")
        self._node.declare_parameter("tool_offset_xyz", list(DEFAULT_TOOL_OFFSET_XYZ))
        self._node.declare_parameter("arm_joint_names", list(ARM_JOINT_NAMES))
        self._node.declare_parameter("gripper_joint_name", JOINT_NAMES[7])
        self._node.declare_parameter("joint_states_topic", "/joint_states")
        self._node.declare_parameter("ee_target_topic", "/isaac_vr/right_mapper_pose")
        self._node.declare_parameter("ee_pose_topic", "/rm75/ee_pose")
        self._node.declare_parameter("joint_target_topic", "/rm75/joint_target")
        self._node.declare_parameter("status_topic", "/rm75/mink_status")
        self._node.declare_parameter("solve_rate_hz", 90.0)
        self._node.declare_parameter("solver", "daqp")
        self._node.declare_parameter("damping", 1e-5)
        self._node.declare_parameter("position_cost", 1.0)
        self._node.declare_parameter("orientation_cost", 0.1)
        self._node.declare_parameter("posture_cost", 5e-3)
        self._node.declare_parameter("target_stale_timeout_s", 0.20)
        self._node.declare_parameter("seed_reset_timeout_s", 0.25)

        urdf_value = Path(str(self._node.get_parameter("robot_urdf").value))
        if not urdf_value.is_absolute():
            urdf_value = ROOT / urdf_value
        arm_names = tuple(str(value) for value in self._node.get_parameter("arm_joint_names").value)
        if arm_names != ARM_JOINT_NAMES:
            raise ValueError(f"RM75 Mink arm_joint_names must be {ARM_JOINT_NAMES!r}")
        max_velocities = {
            name: float(DEFAULT_MAX_VELOCITY[index])
            for index, name in enumerate(ARM_JOINT_NAMES)
        }
        config = Rm75MinkConfig(
            urdf_path=urdf_value,
            base_frame=str(self._node.get_parameter("base_frame").value),
            joint_names=arm_names,
            gripper_joint_name=str(self._node.get_parameter("gripper_joint_name").value),
            ee_frame=str(self._node.get_parameter("ee_frame").value),
            ee_frame_type=str(self._node.get_parameter("ee_frame_type").value),
            tool_offset_xyz=tuple(float(value) for value in self._node.get_parameter("tool_offset_xyz").value),
            dt=1.0 / float(self._node.get_parameter("solve_rate_hz").value),
            solver=str(self._node.get_parameter("solver").value),
            damping=float(self._node.get_parameter("damping").value),
            position_cost=float(self._node.get_parameter("position_cost").value),
            orientation_cost=float(self._node.get_parameter("orientation_cost").value),
            posture_cost=float(self._node.get_parameter("posture_cost").value),
            max_velocities=max_velocities,
        )
        self._runtime = Rm75MinkRuntime(config)
        self._base_frame = config.base_frame
        self._solve_period_s = config.dt
        self._target_stale_timeout_s = float(self._node.get_parameter("target_stale_timeout_s").value)
        self._seed_reset_timeout_s = float(self._node.get_parameter("seed_reset_timeout_s").value)
        if self._target_stale_timeout_s <= 0.0 or self._seed_reset_timeout_s < 0.0:
            raise ValueError("target_stale_timeout_s must be positive and seed_reset_timeout_s non-negative")

        self._latest_state: dict[str, float] | None = None
        self._latest_target = None
        self._latest_target_time = -float("inf")
        self._last_solve_time = -float("inf")
        self._fault: str | None = None
        self._last_status: str | None = None
        self._last_status_time = -float("inf")
        self._state_sub = self._node.create_subscription(
            JointState,
            str(self._node.get_parameter("joint_states_topic").value),
            self._on_joint_states,
            10,
        )
        self._target_sub = self._node.create_subscription(
            PoseStamped,
            str(self._node.get_parameter("ee_target_topic").value),
            self._on_target,
            10,
        )
        self._target_pub = self._node.create_publisher(
            JointTarget,
            str(self._node.get_parameter("joint_target_topic").value),
            10,
        )
        self._ee_pose_pub = self._node.create_publisher(
            PoseStamped,
            str(self._node.get_parameter("ee_pose_topic").value),
            10,
        )
        self._status_pub = self._node.create_publisher(
            String,
            str(self._node.get_parameter("status_topic").value),
            10,
        )
        self._timer = self._node.create_timer(self._solve_period_s, self._solve_latest_target)
        self._node.get_logger().info(
            f"RM75 Mink IK ready: ee={config.ee_frame} base={config.base_frame} "
            f"rate={1.0 / config.dt:.1f}Hz target={self._node.get_parameter('ee_target_topic').value}"
        )

    def _now(self) -> float:
        return time.monotonic()

    def _on_joint_states(self, message) -> None:
        if len(message.name) != len(message.position):
            self._fault = "joint_state_name_position_length_mismatch"
            return
        raw = {name: float(position) for name, position in zip(message.name, message.position)}
        if any(name not in raw for name in JOINT_NAMES):
            self._fault = "joint_state_missing_rm75_joint"
            return
        now = self._now()
        reset_seed = now - self._latest_target_time > self._seed_reset_timeout_s
        try:
            self._runtime.update_measured(raw, reset_seed=reset_seed)
            self._latest_state = {name: raw[name] for name in JOINT_NAMES}
            position, orientation = self._runtime.measured_tool_pose()
            pose = self._PoseStamped()
            pose.header.stamp = message.header.stamp
            pose.header.frame_id = self._base_frame
            pose.pose.position.x, pose.pose.position.y, pose.pose.position.z = position
            (
                pose.pose.orientation.x,
                pose.pose.orientation.y,
                pose.pose.orientation.z,
                pose.pose.orientation.w,
            ) = orientation
            self._ee_pose_pub.publish(pose)
            self._fault = None
        except (RuntimeError, ValueError) as error:
            self._fault = f"invalid_joint_state:{error}"

    def _on_target(self, message) -> None:
        frame = str(message.header.frame_id).lstrip("/")
        if frame and frame != self._base_frame:
            self._fault = f"unsupported_target_frame:{frame}"
            return
        self._latest_target = message
        self._latest_target_time = self._now()
        self._fault = None

    def _solve_latest_target(self) -> None:
        if self._latest_state is None or self._latest_target is None:
            self._publish_status("waiting_for_state_or_target")
            return
        now = self._now()
        if now - self._latest_target_time > self._target_stale_timeout_s:
            self._publish_status("target_stale")
            return
        if now - self._last_solve_time < self._solve_period_s * 0.5:
            return
        msg = self._latest_target
        try:
            solution = self._runtime.solve(
                (
                    msg.pose.position.x,
                    msg.pose.position.y,
                    msg.pose.position.z,
                ),
                (
                    msg.pose.orientation.x,
                    msg.pose.orientation.y,
                    msg.pose.orientation.z,
                    msg.pose.orientation.w,
                ),
            )
            target = self._JointTarget()
            target.header = msg.header
            target.joint_names = list(solution.joint_names)
            target.position = list(solution.positions)
            target.velocity = list(solution.velocities)
            target.minimum_duration.sec = int(self._solve_period_s)
            target.minimum_duration.nanosec = int(round((self._solve_period_s % 1.0) * 1e9))
            self._target_pub.publish(target)
            self._last_solve_time = now
            self._publish_status("ok", solution)
        except (RuntimeError, ValueError) as error:
            self._fault = f"mink_solve_failed:{error}"
            self._publish_status("fault")

    def _publish_status(self, state: str, solution=None) -> None:
        now = self._now()
        if now - self._last_status_time < 0.10 and state == self._last_status:
            return
        payload = {"state": state, "fault": self._fault}
        if solution is not None:
            payload.update(
                {
                    "position_error_m": solution.position_error_m,
                    "orientation_error_rad": solution.orientation_error_rad,
                }
            )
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
    from geometry_msgs.msg import PoseStamped
    from rclpy.node import Node
    from rm75_control_msgs.msg import JointTarget
    from sensor_msgs.msg import JointState
    from std_msgs.msg import String

    rclpy.init(args=args)
    node = Rm75MinkIkNode(rclpy, Node, PoseStamped, JointState, JointTarget, String)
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
