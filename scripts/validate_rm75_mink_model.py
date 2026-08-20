#!/usr/bin/env python3
"""Validate the MuJoCo/Mink-facing RM75 planning model without Mink/ROS."""

from __future__ import annotations

from pathlib import Path
import sys

import mujoco

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from control.rm75_mink_ik import (
    ARM_JOINT_NAMES,
    DEFAULT_TOOL_OFFSET_XYZ,
    Rm75MinkConfig,
    pose_to_matrix,
    tool_target_to_ee_target,
)


def main() -> int:
    config = Rm75MinkConfig()
    model = mujoco.MjModel.from_xml_path(str(config.urdf_path))
    joint_ids = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name) for name in ARM_JOINT_NAMES]
    if any(joint_id < 0 for joint_id in joint_ids):
        raise SystemExit(f"RM75_MINK_MODEL_INVALID: missing joints {ARM_JOINT_NAMES}")
    ee_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, config.ee_frame)
    if ee_id < 0:
        raise SystemExit(f"RM75_MINK_MODEL_INVALID: missing body frame {config.ee_frame}")
    # MuJoCo's URDF importer folds the fixed Scout/base chain, so the ROS
    # semantic frame `base_footprint` is represented by the model root `world`.
    # Do not require the folded fixed-link name to survive as a MuJoCo body.
    root_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "world")
    if root_id != 0:
        raise SystemExit("RM75_MINK_MODEL_INVALID: expected MuJoCo root body `world`")
    gripper_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, config.gripper_joint_name)
    if gripper_id < 0:
        raise SystemExit(
            f"RM75_MINK_MODEL_INVALID: missing gripper joint {config.gripper_joint_name}"
        )
    if model.nq != 8 or model.nv != 8:
        raise SystemExit(f"RM75_MINK_MODEL_INVALID: expected 8 qpos/nv, got {model.nq}/{model.nv}")
    target = pose_to_matrix((1.0, 2.0, 3.0), (0.0, 0.0, 0.0, 1.0))
    ee_target = tool_target_to_ee_target(target, DEFAULT_TOOL_OFFSET_XYZ)
    if abs(ee_target[2, 3] - (3.0 - DEFAULT_TOOL_OFFSET_XYZ[2])) > 1e-12:
        raise SystemExit("RM75_MINK_MODEL_INVALID: tool offset transform is incorrect")
    print(
        "RM75_MINK_MODEL_OK",
        {
            "urdf": str(config.urdf_path.relative_to(ROOT)),
            "nq": int(model.nq),
            "nv": int(model.nv),
            "arm_joints": list(ARM_JOINT_NAMES),
            "base_frame": config.base_frame,
            "mujoco_root_body": "world",
            "ee_frame": config.ee_frame,
            "ee_body_id": int(ee_id),
            "gripper_joint": config.gripper_joint_name,
            "tool_offset_xyz": list(DEFAULT_TOOL_OFFSET_XYZ),
            "mink_runtime": "lazy_dependency_not_required_for_model_gate",
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
