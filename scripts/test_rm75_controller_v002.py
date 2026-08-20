#!/usr/bin/env python3
"""Exercise the ROS 2 controller adapter against the v002 Isaac scene.

This is a single-process Isaac + rclpy smoke test.  The test publishes only a
small ``/rm75/joint_target`` message; the controller node must turn it into a
bounded ``/joint_command`` message and the v002 Action Graph/PhysX articulation
must report the motion back on ``/joint_states``.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

import numpy as np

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
    raw_controller = None
    raw_test_node = None
    rclpy = None
    try:
        import omni.graph.core as og
        import omni.timeline
        import omni.usd
        from isaacsim.core.prims import Articulation
        from isaacsim.core.utils.extensions import enable_extension
        import rclpy
        from rclpy.node import Node
        from sensor_msgs.msg import JointState
        from std_msgs.msg import String
        from std_srvs.srv import SetBool

        from control.rm75_controller_node import Rm75ControllerNode

        if not enable_extension("isaacsim.ros2.bridge"):
            raise RuntimeError("isaacsim.ros2.bridge could not be enabled")
        for _ in range(10):
            app.update()
        print("RM75_CONTROLLER_BRIDGE_ENABLED", flush=True)

        context = omni.usd.get_context()
        context.open_stage(args.scene)
        for update_count in range(2000):
            app.update()
            if update_count >= 5 and context.get_stage_loading_status()[2] == 0:
                break
        else:
            raise TimeoutError("v002 stage did not finish loading")
        stage = context.get_stage()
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
        arm = Articulation(prim_paths_expr="/World/RM75Mount/RM75", name="controller_test_arm")
        arm.initialize()
        dof_names = list(arm.dof_names)
        if len(dof_names) != 15 or "gripper_joint" not in dof_names:
            raise RuntimeError(f"unexpected v002 DOFs: {dof_names}")

        if not rclpy.ok():
            rclpy.init(args=None)
        raw_controller = Rm75ControllerNode(rclpy, Node, JointState, SetBool, String)
        raw_test_node = rclpy.create_node("rm75_controller_v002_smoke_test")
        target_pub = raw_test_node.create_publisher(JointState, "/rm75/joint_target", 10)
        received: dict[str, Any] = {"state": None}

        def state_callback(message: JointState) -> None:
            received["state"] = message

        raw_test_node.create_subscription(JointState, "/joint_states", state_callback, 10)

        def spin_frame() -> None:
            app.update()
            rclpy.spin_once(raw_controller._node, timeout_sec=0.0)
            rclpy.spin_once(raw_test_node, timeout_sec=0.0)

        for _ in range(args.warmup_frames):
            spin_frame()
        if received["state"] is None:
            raise RuntimeError("/joint_states was not received")
        state_map = dict(zip(received["state"].name, received["state"].position))
        controlled_names = list(raw_controller._core.config.joint_names)
        if any(name not in state_map for name in controlled_names):
            raise RuntimeError(f"controlled state names missing: {controlled_names} vs {state_map}")
        before = np.asarray([state_map[name] for name in controlled_names], dtype=np.float64)
        target = before.copy()
        target[0] = np.clip(target[0] + 0.08, -2.8, 2.8)
        target[-1] = 0.30
        target_message = JointState()
        target_message.name = controlled_names
        target_message.position = target.tolist()

        for _ in range(args.command_frames):
            target_message.header.stamp = raw_test_node.get_clock().now().to_msg()
            target_pub.publish(target_message)
            spin_frame()
        if received["state"] is None:
            raise RuntimeError("state disappeared after command")
        state_map = dict(zip(received["state"].name, received["state"].position))
        after = np.asarray([state_map[name] for name in controlled_names], dtype=np.float64)
        arm_delta = float(abs(after[0] - before[0]))
        gripper_delta = float(abs(after[-1] - before[-1]))
        print(f"RM75_CONTROLLER_RESULT before={before.tolist()} after={after.tolist()}", flush=True)
        print(
            f"RM75_CONTROLLER_DELTAS joint1={arm_delta:.6f} gripper={gripper_delta:.6f}",
            flush=True,
        )
        if arm_delta < 1e-3 or gripper_delta < 1e-3:
            raise RuntimeError(
                f"controller target did not move v002 articulation: arm={arm_delta}, gripper={gripper_delta}"
            )
        print("RM75_CONTROLLER_V002_SMOKE_OK", flush=True)
        return 0
    finally:
        if raw_test_node is not None:
            raw_test_node.destroy_node()
        if raw_controller is not None:
            raw_controller._node.destroy_node()
        if rclpy is not None and rclpy.ok():
            rclpy.shutdown()
        app.close()


if __name__ == "__main__":
    raise SystemExit(main())
