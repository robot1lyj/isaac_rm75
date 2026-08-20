#!/usr/bin/env python3
"""Live ROS 2 smoke test for the v002 arm and OmniPicker articulations.

This test must run as the only Isaac Sim application.  It opens the composed
scene, starts playback, receives both joint-state topics, publishes small
position commands, and checks the resulting articulation state.  ROS 2 and
Isaac Sim deliberately share this one FASIM container.
"""

from __future__ import annotations

import argparse
from typing import Any

import numpy as np

from isaacsim import SimulationApp


def _parse_args() -> argparse.Namespace:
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


ARGS = _parse_args()
APP = SimulationApp({"headless": True, "disable_viewport_updates": True})


def _state_map(message: Any) -> dict[str, float]:
    names = list(message.name)
    positions = list(message.position)
    return {name: float(value) for name, value in zip(names, positions)}


def _step(
    app: SimulationApp,
    node: Any,
    *,
    count: int,
    arm_pub: Any | None = None,
    arm_msg: Any | None = None,
    gripper_pub: Any | None = None,
    gripper_msg: Any | None = None,
) -> None:
    for _ in range(count):
        if arm_pub is not None and arm_msg is not None:
            arm_msg.header.stamp = node.get_clock().now().to_msg()
            arm_pub.publish(arm_msg)
        if gripper_pub is not None and gripper_msg is not None:
            gripper_msg.header.stamp = node.get_clock().now().to_msg()
            gripper_pub.publish(gripper_msg)
        app.update()
        node.spin_once(timeout_sec=0.0)


class _RosNodeAdapter:
    """Keep the test independent of rclpy executor implementation details."""

    def __init__(self, rclpy: Any, node: Any) -> None:
        self._rclpy = rclpy
        self._node = node

    def __getattr__(self, name: str) -> Any:
        return getattr(self._node, name)

    def spin_once(self, timeout_sec: float) -> None:
        self._rclpy.spin_once(self._node, timeout_sec=timeout_sec)


try:
    import omni.timeline
    import omni.usd
    import omni.graph.core as og
    import rclpy
    from isaacsim.core.utils.extensions import enable_extension
    from isaacsim.core.prims import Articulation
    from sensor_msgs.msg import JointState

    if not enable_extension("isaacsim.ros2.bridge"):
        raise RuntimeError("isaacsim.ros2.bridge could not be enabled")
    for _ in range(10):
        APP.update()
    print("ROS2_BRIDGE_EXTENSION_ENABLED", flush=True)

    context = omni.usd.get_context()
    context.open_stage(ARGS.scene)
    for update_count in range(2000):
        APP.update()
        if update_count >= 5 and context.get_stage_loading_status()[2] == 0:
            break
    else:
        raise TimeoutError("v002 stage did not finish loading")

    stage = context.get_stage()
    stage.Load()
    required = (
        "/World/RM75Mount/RM75/root_joint",
        "/Graph/ROS_JointStates/PublisherJointState",
        "/GraphGripper/ROS_JointStates/PublisherJointState",
        "/World/CurlingStonePlacement/Stone/Collisions/HandleBar",
    )
    missing = [path for path in required if not stage.GetPrimAtPath(path).IsValid()]
    if missing:
        raise RuntimeError(f"v002 missing runtime prims: {missing}")

    # The bridge extension may be loaded after the USD stage.  Reloading the
    # two graphs once the node types are registered materializes all ROS 2
    # nodes (otherwise Kit keeps only the core OnPlaybackTick nodes).
    for graph_path in ("/Graph/ROS_JointStates", "/GraphGripper/ROS_JointStates"):
        graph = og.Controller.graph(graph_path)
        if not graph.is_valid():
            raise RuntimeError(f"invalid OmniGraph: {graph_path}")
        graph.reload_from_stage()
        print(
            "ROS2_GRAPH_NODES "
            f"{graph_path}="
            f"{[str(node) for node in graph.get_nodes()]}",
            flush=True,
        )
    for _ in range(20):
        APP.update()

    timeline = omni.timeline.get_timeline_interface()
    timeline.play()
    for _ in range(30):
        APP.update()

    arm = Articulation(
        prim_paths_expr="/World/RM75Mount/RM75", name="ros2_test_arm"
    )
    arm.initialize()
    arm_names = list(arm.dof_names)
    gripper_names = [
        name for name in arm_names if name not in {
            "joint1",
            "joint2",
            "joint3",
            "joint4",
            "joint5",
            "joint6",
            "joint7",
        }
    ]
    print(f"ROS2_ARM_DOF_NAMES {arm_names}", flush=True)
    print(f"ROS2_GRIPPER_DOF_NAMES {gripper_names}", flush=True)
    if len(arm_names) != 15:
        raise RuntimeError(f"expected 15 assembled DOFs, got {arm_names}")
    if "gripper_joint" not in gripper_names:
        raise RuntimeError(f"gripper_joint missing from {gripper_names}")

    if not rclpy.ok():
        print("ROS2_RCLPY_INIT_START", flush=True)
        rclpy.init(args=None)
        print("ROS2_RCLPY_INIT_DONE", flush=True)
    raw_node = rclpy.create_node("rm75_curling_ros2_smoke_test")
    print("ROS2_NODE_CREATED", flush=True)
    node = _RosNodeAdapter(rclpy, raw_node)
    arm_pub = node.create_publisher(JointState, "/joint_command", 10)
    gripper_pub = node.create_publisher(JointState, "/gripper/joint_command", 10)
    print("ROS2_PUBLISHERS_CREATED", flush=True)
    received: dict[str, Any] = {"arm": None, "gripper": None}

    def arm_callback(message: JointState) -> None:
        received["arm"] = message

    def gripper_callback(message: JointState) -> None:
        received["gripper"] = message

    node.create_subscription(JointState, "/joint_states", arm_callback, 10)
    node.create_subscription(
        JointState, "/gripper/joint_states", gripper_callback, 10
    )

    print("ROS2_WARMUP_START", flush=True)
    _step(APP, node, count=ARGS.warmup_frames)
    print("ROS2_WARMUP_DONE", flush=True)
    print(
        "ROS2_RECEIVED_STATUS "
        f"arm={received['arm'] is not None} "
        f"gripper={received['gripper'] is not None}",
        flush=True,
    )
    if received["arm"] is None or received["gripper"] is None:
        raise RuntimeError(
            "ROS2 state topics not received: "
            f"arm={received['arm'] is not None} "
            f"gripper={received['gripper'] is not None}"
        )

    arm_before = np.asarray(arm.get_joint_positions()[0], dtype=np.float64)
    gripper_indices = [arm_names.index(name) for name in gripper_names]
    gripper_before = arm_before[gripper_indices].copy()
    arm_target = arm_before.copy()
    arm_target[0] = np.clip(arm_target[0] + 0.08, -2.8, 2.8)
    gripper_index = gripper_names.index("gripper_joint")
    gripper_target = gripper_before.copy()
    gripper_target[gripper_index] = 0.30

    arm_msg = JointState()
    arm_msg.name = arm_names
    arm_msg.position = arm_target.tolist()
    _step(APP, node, count=ARGS.command_frames, arm_pub=arm_pub, arm_msg=arm_msg)

    arm_after = np.asarray(arm.get_joint_positions()[0], dtype=np.float64)
    arm_delta = float(abs(arm_after[0] - arm_before[0]))

    # The assembled gripper is part of the RM75 articulation.  Its dedicated
    # ROS 2 graph still accepts a name-filtered JointState command, so only the
    # gripper DOF is commanded here and the mimic joints follow in PhysX.
    gripper_msg = JointState()
    gripper_msg.name = ["gripper_joint"]
    gripper_msg.position = [gripper_target[gripper_index]]
    _step(
        APP,
        node,
        count=ARGS.command_frames,
        gripper_pub=gripper_pub,
        gripper_msg=gripper_msg,
    )

    gripper_after = np.asarray(arm.get_joint_positions()[0], dtype=np.float64)[
        gripper_indices
    ]
    gripper_delta = float(
        abs(gripper_after[gripper_index] - gripper_before[gripper_index])
    )
    print(
        "ROS2_ARM_RESULT "
        f"before={arm_before.tolist()} after={arm_after.tolist()} "
        f"commanded_joint1={arm_target[0]:.6f} delta={arm_delta:.6f}",
        flush=True,
    )
    print(
        "ROS2_GRIPPER_RESULT "
        f"before={gripper_before.tolist()} after={gripper_after.tolist()} "
        f"commanded_gripper_joint={gripper_target[gripper_index]:.6f} "
        f"delta={gripper_delta:.6f}",
        flush=True,
    )
    print(
        "ROS2_LAST_STATE "
        f"arm={_state_map(received['arm'])} "
        f"gripper={_state_map(received['gripper'])}",
        flush=True,
    )
    if arm_delta < 1e-3:
        raise RuntimeError(f"RM75 joint1 did not move through ROS 2: {arm_delta}")
    if gripper_delta < 1e-3:
        raise RuntimeError(
            f"OmniPicker gripper_joint did not move through ROS 2: {gripper_delta}"
        )
    print("ROS2_LIVE_TEST_OK", flush=True)

finally:
    try:
        if "raw_node" in locals():
            raw_node.destroy_node()
        if "rclpy" in locals() and rclpy.ok():
            rclpy.shutdown()
    finally:
        APP.close()
