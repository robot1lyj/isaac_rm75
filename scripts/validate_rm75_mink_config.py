#!/usr/bin/env python3
"""Validate the source YAML contract for the RM75 Mink adapter."""

from __future__ import annotations

from pathlib import Path
import sys

import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "ros2_ws/src/rm75_mink_ik/config/rm75_mink.yaml"
JOINTS = ["joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "joint7"]


def main() -> int:
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    params = data.get("rm75_mink_ik", {}).get("ros__parameters", {})
    if params.get("arm_joint_names") != JOINTS:
        raise SystemExit(f"RM75_MINK_CONFIG_INVALID: arm_joint_names must be {JOINTS!r}")
    if params.get("ee_frame") != "link7" or params.get("ee_frame_type") != "body":
        raise SystemExit("RM75_MINK_CONFIG_INVALID: ee frame must be link7/body")
    if params.get("base_frame") != "base_footprint":
        raise SystemExit("RM75_MINK_CONFIG_INVALID: base frame must be base_footprint")
    if params.get("gripper_joint_name") != "gripper_joint":
        raise SystemExit("RM75_MINK_CONFIG_INVALID: gripper joint contract changed")
    if params.get("tool_offset_xyz") != [0.0, 0.0, 0.0735]:
        raise SystemExit("RM75_MINK_CONFIG_INVALID: tool offset must remain the calibrated USD value")
    if float(params.get("solve_rate_hz", 0.0)) <= 0.0:
        raise SystemExit("RM75_MINK_CONFIG_INVALID: solve_rate_hz must be positive")
    for key in (
        "ee_target_topic",
        "ee_pose_topic",
        "joint_states_topic",
        "joint_target_topic",
        "collision_scene",
    ):
        if not params.get(key):
            raise SystemExit(f"RM75_MINK_CONFIG_INVALID: missing {key}")
    print(
        "RM75_MINK_CONFIG_OK",
        {
            "joints": JOINTS,
            "ee_frame": params["ee_frame"],
            "tool_offset_xyz": params["tool_offset_xyz"],
            "solve_rate_hz": params["solve_rate_hz"],
            "target_topic": params["joint_target_topic"],
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
