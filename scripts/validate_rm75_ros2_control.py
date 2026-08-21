#!/usr/bin/env python3
"""Static source gate for the RM75 ros2_control bringup contract.

This validator intentionally does not import ROS 2.  The Isaac Sim image used by
the first smoke tests has the bridge runtime but not colcon/controller_manager,
so source-level checks must remain runnable on the host.
"""

from __future__ import annotations

from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ros2_ws/src/rm75_ros2_control"
CMAKE_PATH = PACKAGE / "CMakeLists.txt"
JOINTS = ["joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "joint7", "gripper_joint"]


def _fail(message: str) -> None:
    raise SystemExit(f"RM75_ROS2_CONTROL_INVALID: {message}")


def main() -> int:
    config_path = PACKAGE / "config/rm75_controllers.yaml"
    xacro_path = PACKAGE / "description/rm75_ros2_control.xacro"
    package_path = PACKAGE / "package.xml"
    for path in (config_path, xacro_path, package_path, CMAKE_PATH):
        if not path.is_file():
            _fail(f"missing {path}")

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    manager = config.get("controller_manager", {}).get("ros__parameters", {})
    if manager.get("update_rate") != 200:
        _fail("controller_manager.update_rate must be 200")
    controllers = manager
    if controllers.get("joint_state_broadcaster", {}).get("type") != "joint_state_broadcaster/JointStateBroadcaster":
        _fail("joint_state_broadcaster plugin is missing or incorrect")
    controller_name = "rm75_joint_trajectory_controller"
    if controllers.get(controller_name, {}).get("type") != "joint_trajectory_controller/JointTrajectoryController":
        _fail("RM75 trajectory controller plugin is missing or incorrect")
    controller = config.get(controller_name, {}).get("ros__parameters", {})
    if controller.get("joints") != JOINTS:
        _fail(f"controller joints must be {JOINTS!r}")
    if controller.get("command_interfaces") != ["position"]:
        _fail("the first backend must expose position command only")
    if controller.get("state_interfaces") != ["position", "velocity"]:
        _fail("controller must read position and velocity state")
    if controller.get("allow_partial_joints_goal") is not False:
        _fail("partial goals must be disabled until the target adapter is complete")
    if float(controller.get("cmd_timeout", 0.0)) <= 0.0:
        _fail("JTC cmd_timeout must be positive")

    root = ET.fromstring(xacro_path.read_text(encoding="utf-8"))
    macros = [element for element in root if element.tag.endswith("macro")]
    if not macros:
        _fail("ros2_control xacro macro is missing")
    macro_text = ET.tostring(macros[0], encoding="unicode")
    required = (
        "joint_state_topic_hardware_interface/JointStateTopicSystem",
        "joint_commands_topic",
        "/joint_command",
        "joint_states_topic",
        "/joint_states",
        "sum_wrapped_joint_states",
    )
    for token in required:
        if token not in macro_text:
            _fail(f"xacro hardware contract is missing {token!r}")
    for joint in JOINTS:
        if f'name="{joint}"' not in macro_text:
            _fail(f"xacro does not expose {joint}")

    package_xml = ET.parse(package_path).getroot()
    package_name = package_xml.findtext("name")
    if package_name != "rm75_ros2_control":
        _fail(f"unexpected package name {package_name!r}")
    dependencies = {element.text for element in package_xml if element.tag == "exec_depend"}
    for dependency in (
        "controller_manager",
        "joint_state_broadcaster",
        "joint_state_topic_hardware_interface",
        "joint_trajectory_controller",
    ):
        if dependency not in dependencies:
            _fail(f"package.xml is missing exec_depend {dependency}")

    cmake_text = CMAKE_PATH.read_text(encoding="utf-8")
    for token in (
        "rm75_trajectory_backend_node.py",
        "rm75_target_adapter_node.py",
        "rm75_target_mux_node.py",
        "DESTINATION lib/${PROJECT_NAME}/control",
    ):
        if token not in cmake_text:
            _fail(f"CMakeLists.txt is missing install token {token!r}")

    print(
        "RM75_ROS2_CONTROL_OK",
        {
            "joints": JOINTS,
            "update_rate": manager["update_rate"],
            "command_interfaces": controller["command_interfaces"],
            "state_interfaces": controller["state_interfaces"],
            "hardware_plugin": "joint_state_topic_hardware_interface/JointStateTopicSystem",
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
