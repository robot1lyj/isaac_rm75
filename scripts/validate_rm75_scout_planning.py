#!/usr/bin/env python3
"""Validate the first RM75 + fixed Scout planning model.

This is intentionally dependency-free: the current FASIM image does not ship
the full ROS 2 description toolchain, so the phase-A gate must also run on a
plain Python installation.  It checks the XML graph and the JSON collision
contract; it does not claim that the primitive geometry has been calibrated
against the final USD or the physical robot.
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "rm75_scout_planning"
URDF_PATH = MODEL_DIR / "rm75_scout_planning.urdf"
SCENE_PATH = MODEL_DIR / "planning_scene.json"

ARM_JOINTS = (
    "joint1",
    "joint2",
    "joint3",
    "joint4",
    "joint5",
    "joint6",
    "joint7",
)
EXPECTED_PARENT_CHILD = {
    "joint1": ("base_link", "link1"),
    "joint2": ("link1", "link2"),
    "joint3": ("link2", "link3"),
    "joint4": ("link3", "link4"),
    "joint5": ("link4", "link5"),
    "joint6": ("link5", "link6"),
    "joint7": ("link6", "link7"),
}
EXPECTED_AXIS = {
    "joint1": (0.0, -1.0, 0.0),
    "joint2": (0.0, 1.0, 0.0),
    "joint3": (0.0, -1.0, 0.0),
    "joint4": (0.0, 1.0, 0.0),
    "joint5": (0.0, -1.0, 0.0),
    "joint6": (0.0, 1.0, 0.0),
    "joint7": (0.0, 0.0, 1.0),
}
EXPECTED_ORIGIN_Z = {
    "joint1": 0.2405,
    "joint2": 0.0,
    "joint3": 0.256,
    "joint4": 0.0,
    "joint5": 0.21,
    "joint6": 0.0,
    "joint7": 0.115,
}
EXPECTED_RM75_FORWARD_X = 0.05


def _float_triplet(element: ET.Element | None, field: str) -> tuple[float, ...]:
    if element is None:
        raise AssertionError(f"missing {field}")
    raw = element.attrib.get("xyz")
    if raw is None:
        raise AssertionError(f"missing {field}.xyz")
    values = tuple(float(value) for value in raw.split())
    if len(values) != 3:
        raise AssertionError(f"{field}.xyz must have three values: {raw!r}")
    return values


def _assert_close(actual: float, expected: float, label: str, tol: float = 1e-7) -> None:
    if not math.isclose(actual, expected, abs_tol=tol):
        raise AssertionError(f"{label}={actual} expected {expected}")


def validate_urdf() -> dict[str, object]:
    root = ET.parse(URDF_PATH).getroot()
    if root.tag != "robot" or root.attrib.get("name") != "rm75_scout_planning":
        raise AssertionError("unexpected URDF root")

    links = {link.attrib["name"] for link in root.findall("link")}
    joints = {joint.attrib["name"]: joint for joint in root.findall("joint")}
    if "base_footprint" not in links or "tool0" not in links:
        raise AssertionError("base_footprint/tool0 are required")
    if set(ARM_JOINTS) - joints.keys():
        raise AssertionError(f"missing arm joints: {set(ARM_JOINTS) - joints.keys()}")

    child_links: set[str] = set()
    for joint in joints.values():
        child = joint.find("child")
        if child is None or "link" not in child.attrib:
            raise AssertionError(f"joint {joint.attrib.get('name')} has no child link")
        child_links.add(child.attrib["link"])
    for name, expected in EXPECTED_PARENT_CHILD.items():
        joint = joints[name]
        parent = joint.find("parent")
        child = joint.find("child")
        actual = (
            parent.attrib.get("link") if parent is not None else None,
            child.attrib.get("link") if child is not None else None,
        )
        if actual != expected:
            raise AssertionError(f"{name} parent/child={actual} expected {expected}")
        axis = _float_triplet(joint.find("axis"), f"{name}.axis")
        if axis != EXPECTED_AXIS[name]:
            raise AssertionError(f"{name}.axis={axis} expected {EXPECTED_AXIS[name]}")
        origin = _float_triplet(joint.find("origin"), f"{name}.origin")
        _assert_close(origin[2], EXPECTED_ORIGIN_Z[name], f"{name}.origin.z")
        limit = joint.find("limit")
        if limit is None:
            raise AssertionError(f"{name} has no limit")
        lower = float(limit.attrib["lower"])
        upper = float(limit.attrib["upper"])
        velocity = float(limit.attrib["velocity"])
        if lower >= upper or velocity <= 0.0:
            raise AssertionError(f"invalid {name} limit")

    roots = links - child_links
    if roots != {"base_footprint"}:
        raise AssertionError(f"URDF must have one root link, got {sorted(roots)}")
    if any(geometry.find("mesh") is not None for geometry in root.findall(".//geometry")):
        raise AssertionError("planning model must not depend on mesh geometry")
    collision_count = len(root.findall(".//collision"))
    if collision_count < 10:
        raise AssertionError(f"too few planning collision primitives: {collision_count}")
    mount_origin = _float_triplet(
        joints["scout_to_rm75_mount"].find("origin"),
        "scout_to_rm75_mount.origin",
    )
    _assert_close(
        mount_origin[0], EXPECTED_RM75_FORWARD_X, "scout_to_rm75_mount.origin.x"
    )
    _assert_close(mount_origin[1], 0.0, "scout_to_rm75_mount.origin.y")
    return {
        "links": len(links),
        "joints": len(joints),
        "arm_joints": list(ARM_JOINTS),
        "collision_primitives": collision_count,
    }


def validate_scene() -> dict[str, object]:
    scene = json.loads(SCENE_PATH.read_text(encoding="utf-8"))
    if scene.get("schema") != "rm75_scout_planning_scene/v1":
        raise AssertionError("unexpected planning scene schema")
    if scene.get("base_mode") != "fixed" or scene.get("world_frame") != "base_footprint":
        raise AssertionError("phase-A base contract is not fixed/base_footprint")
    if scene.get("command_joints") != [*ARM_JOINTS, "gripper_joint"]:
        raise AssertionError("command joint order is not RM75+gripper")
    calibration = scene.get("calibration", {})
    for key in (
        "scout_ground_offset_m",
        "scout_base_frame_height_m",
        "scout_base_top_height_m",
        "rm75_mount_offset_from_scout_base_m",
        "rm75_mount_forward_x_m",
        "link7_to_gripper_base_m",
    ):
        if not isinstance(calibration.get(key), (int, float)):
            raise AssertionError(f"missing numeric calibration: {key}")
    _assert_close(
        float(calibration["rm75_mount_forward_x_m"]),
        EXPECTED_RM75_FORWARD_X,
        "calibration.rm75_mount_forward_x_m",
    )
    primitives = scene.get("robot_collision_primitives", [])
    if len(primitives) < 5:
        raise AssertionError("base/camera collision primitives are incomplete")
    for primitive in primitives:
        size = primitive.get("size_m")
        if primitive.get("type") != "box" or not size or any(float(x) <= 0 for x in size):
            raise AssertionError(f"invalid collision primitive: {primitive}")
    environment = scene.get("environment_primitives", [])
    names = {primitive.get("name") for primitive in environment}
    if not {"ground", "curling_handle_bar", "curling_handle_hub"} <= names:
        raise AssertionError("ground and curling handle primitives are required")
    return {
        "schema": scene["schema"],
        "robot_collision_primitives": len(primitives),
        "environment_primitives": len(environment),
        "ignored_collision_pairs": len(scene.get("ignored_collision_pairs", [])),
        "calibration_status": calibration.get("status"),
    }


def main() -> int:
    urdf = validate_urdf()
    scene = validate_scene()
    print(f"RM75_SCOUT_PLANNING_URDF_OK {urdf}")
    print(f"RM75_SCOUT_PLANNING_SCENE_OK {scene}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
