#!/usr/bin/env python3
"""Smoke-test the JointTrajectory-to-Isaac backend on the v002 scene.

This is the first stage-E compatibility gate.  It runs Isaac Sim, the internal
ROS 2 bridge, and ``rm75_trajectory_backend_node`` in one process.  A standard
``JointTrajectory`` is sent to the backend; the backend must publish the
named ``/joint_command`` that drives the existing v002 Action Graph and the
15-DOF RM75 articulation must report movement for both an arm joint and the
gripper joint.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Any

import numpy as np

# Isaac Sim 5.1's internal ROS 2 bridge documents these values for the
# fallback Jazzy libraries.  Set them before importing SimulationApp so a
# direct ``--entrypoint /isaac-sim/python.sh`` smoke has the same environment
# as the GUI launcher.
_ROS2_LIB = "/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/lib"
_ROS2_PYTHON = "/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/rclpy"
os.environ.setdefault("ROS_DISTRO", "jazzy")
os.environ.setdefault("RMW_IMPLEMENTATION", "rmw_fastrtps_cpp")
_ld_library_path = os.environ.get("LD_LIBRARY_PATH", "")
if _ROS2_LIB not in _ld_library_path.split(":"):
    os.environ["LD_LIBRARY_PATH"] = f"{_ROS2_LIB}:{_ld_library_path}" if _ld_library_path else _ROS2_LIB
_python_path = os.environ.get("PYTHONPATH", "")
if _ROS2_PYTHON not in _python_path.split(":"):
    os.environ["PYTHONPATH"] = f"{_ROS2_PYTHON}:{_python_path}" if _python_path else _ROS2_PYTHON

from isaacsim import SimulationApp


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "scene",
        nargs="?",
        default="/workspace/FaSim-Isaac/outputs/gui_assembly/"
        "RM75_scout_curling_scene_v002.usd",
    )
    parser.add_argument("--warmup-frames", type=int, default=120)
    parser.add_argument("--command-frames", type=int, default=240)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    app = SimulationApp({"headless": True, "disable_viewport_updates": True})
    backend = None
    test_node = None
    rclpy = None
    try:
        import omni.graph.core as og
        import omni.timeline
        import omni.usd
        from isaacsim.core.prims import Articulation
        from isaacsim.core.utils.extensions import enable_extension

        from control.rm75_control_defaults import JOINT_NAMES
        from control.rm75_trajectory_backend_node import Rm75TrajectoryBackendNode

        if not enable_extension("isaacsim.ros2.bridge"):
            raise RuntimeError("isaacsim.ros2.bridge could not be enabled")
        for _ in range(10):
            app.update()
        print("RM75_TARGET_PIPELINE_BRIDGE_ENABLED", flush=True)

        # The Isaac Sim Python environment only exposes rclpy and generated
        # ROS messages after the ROS 2 bridge extension is enabled.
        import rclpy
        from rclpy.executors import SingleThreadedExecutor
        from builtin_interfaces.msg import Duration
        from rclpy.node import Node
        from sensor_msgs.msg import JointState
        from std_msgs.msg import String
        from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

        context = omni.usd.get_context()
        context.open_stage(args.scene)
        for update_count in range(2000):
            app.update()
            stage = context.get_stage()
            if (
                update_count >= 5
                and stage is not None
                and context.get_stage_loading_status()[2] == 0
            ):
                break
        else:
            raise TimeoutError("v002 stage did not finish loading")
        stage = context.get_stage()
        if stage is None:
            raise RuntimeError("v002 stage was not attached after asynchronous load")
        print("RM75_TARGET_PIPELINE_STAGE_LOADED", flush=True)
        required = (
            "/World/RM75Mount/RM75/root_joint",
            "/Graph/ROS_JointStates/PublisherJointState",
            "/Graph/ROS_JointStates/SubscriberJointState",
        )
        missing = [path for path in required if not stage.GetPrimAtPath(path).IsValid()]
        if missing:
            raise RuntimeError(f"v002 missing runtime prims: {missing}")
        graph = og.Controller.graph("/Graph/ROS_JointStates")
        graph.reload_from_stage()
        for _ in range(20):
            app.update()

        timeline = omni.timeline.get_timeline_interface()
        timeline.play()
        # PhysX attaches the loaded stage asynchronously on the first play
        # ticks.  Initialize the articulation only after those ticks; doing
        # it immediately can race the physics-scene attachment in headless
        # Kit and report ``No USD stage attached``.
        for _ in range(30):
            app.update()
        arm = Articulation(prim_paths_expr="/World/RM75Mount/RM75", name="target_pipeline_arm")
        arm.initialize()
        dof_names = list(arm.dof_names)
        print(f"RM75_TARGET_PIPELINE_ARM_DOFS {dof_names}", flush=True)
        if len(dof_names) != 15 or "gripper_joint" not in dof_names:
            raise RuntimeError(f"unexpected v002 DOFs: {dof_names}")

        if not rclpy.ok():
            rclpy.init(args=None)
        backend = Rm75TrajectoryBackendNode(rclpy, Node, JointState, JointTrajectory, String)
        test_node = rclpy.create_node("rm75_target_pipeline_v002_smoke_test")
        executor = SingleThreadedExecutor()
        executor.add_node(backend._node)
        executor.add_node(test_node)
        target_pub = test_node.create_publisher(
            JointTrajectory,
            "/rm75_joint_trajectory_controller/joint_trajectory",
            10,
        )
        received: dict[str, Any] = {"state": None, "command": None, "trajectory": None}

        def state_callback(message: JointState) -> None:
            received["state"] = message

        test_node.create_subscription(JointState, "/joint_states", state_callback, 10)

        def command_callback(message: JointState) -> None:
            received["command"] = message

        test_node.create_subscription(JointState, "/joint_command", command_callback, 10)

        def trajectory_callback(message: JointTrajectory) -> None:
            received["trajectory"] = message

        test_node.create_subscription(
            JointTrajectory,
            "/rm75_joint_trajectory_controller/joint_trajectory",
            trajectory_callback,
            10,
        )

        def endpoint_summary(endpoints: list[Any]) -> list[tuple[str, str, str, str]]:
            return [
                (
                    endpoint.node_name,
                    endpoint.node_namespace,
                    endpoint.topic_type,
                    str(endpoint.qos_profile),
                )
                for endpoint in endpoints
            ]

        print(
            "RM75_TARGET_PIPELINE_ENDPOINTS "
            f"trajectory_pub={endpoint_summary(test_node.get_publishers_info_by_topic('/rm75_joint_trajectory_controller/joint_trajectory'))} "
            f"trajectory_backend_sub={endpoint_summary(backend._node.get_subscriptions_info_by_topic('/rm75_joint_trajectory_controller/joint_trajectory'))} "
            f"command_backend_pub={endpoint_summary(backend._node.get_publishers_info_by_topic('/joint_command'))} "
            f"command_test_sub={endpoint_summary(test_node.get_subscriptions_info_by_topic('/joint_command'))} "
            f"command_match_count={backend._command_pub.get_subscription_count()}",
            flush=True,
        )

        def spin_frame() -> None:
            app.update()
            executor.spin_once(timeout_sec=0.0)

        for _ in range(args.warmup_frames):
            spin_frame()
        if received["state"] is None or not backend._core.initialized:
            raise RuntimeError("backend did not receive a valid /joint_states stream")

        before = np.asarray(arm.get_joint_positions()[0], dtype=np.float64)
        target = np.asarray([before[dof_names.index(name)] for name in JOINT_NAMES], dtype=np.float64)
        target[0] = np.clip(target[0] + 0.08, -2.8, 2.8)
        target[-1] = 0.30
        trajectory = JointTrajectory()
        trajectory.joint_names = list(JOINT_NAMES)
        point = JointTrajectoryPoint()
        point.positions = target.tolist()
        point.velocities = [0.0] * len(JOINT_NAMES)
        duration = Duration()
        duration.sec = 0
        duration.nanosec = 100_000_000
        point.time_from_start = duration
        trajectory.points = [point]

        for _ in range(args.command_frames):
            trajectory.header.stamp = test_node.get_clock().now().to_msg()
            target_pub.publish(trajectory)
            spin_frame()

        # Send one known-good JointState from the test node to distinguish a
        # subscriber/executor problem from a backend publisher problem.
        probe_pub = test_node.create_publisher(JointState, "/joint_command", 10)
        probe = JointState()
        probe.name = list(JOINT_NAMES)
        probe.position = target.tolist()
        for _ in range(20):
            probe_pub.publish(probe)
            spin_frame()

        command_message = received["command"]
        print(
            "RM75_TARGET_PIPELINE_BACKEND "
            f"trajectory_received={backend._core.trajectory_received} "
            f"published_commands={backend._published_command_count} "
            f"command_received={command_message is not None} "
            f"trajectory_echo={received['trajectory'] is not None} "
            f"command_names={list(command_message.name) if command_message else []}",
            flush=True,
        )
        if not backend._core.trajectory_received or command_message is None:
            raise RuntimeError("trajectory backend did not publish a command on /joint_command")

        after = np.asarray(arm.get_joint_positions()[0], dtype=np.float64)
        arm_delta = float(abs(after[dof_names.index("joint1")] - before[dof_names.index("joint1")]))
        gripper_delta = float(
            abs(after[dof_names.index("gripper_joint")] - before[dof_names.index("gripper_joint")])
        )
        print(
            f"RM75_TARGET_PIPELINE_RESULT before={before.tolist()} after={after.tolist()} "
            f"joint1_delta={arm_delta:.6f} gripper_delta={gripper_delta:.6f}",
            flush=True,
        )
        if arm_delta < 1e-3 or gripper_delta < 1e-3:
            raise RuntimeError(
                f"trajectory backend did not move v002 articulation: arm={arm_delta}, gripper={gripper_delta}"
            )
        print("RM75_TARGET_PIPELINE_V002_SMOKE_OK", flush=True)
        return 0
    finally:
        if test_node is not None:
            test_node.destroy_node()
        if backend is not None:
            backend._node.destroy_node()
        if rclpy is not None and rclpy.ok():
            rclpy.shutdown()
        app.close()


if __name__ == "__main__":
    raise SystemExit(main())
