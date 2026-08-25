#!/usr/bin/env python3
"""Static gate for the derived RM75 FASIM image definition."""

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "docker/Dockerfile.fasim-isaac-rm75"
REQUIREMENTS = ROOT / "docker/requirements.rm75-mink.txt"


def main() -> int:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    requirements = REQUIREMENTS.read_text(encoding="utf-8")
    required_docker_tokens = (
        "FROM ${BASE_IMAGE}",
        "ARG BASE_IMAGE=fasim-isaac:5.1.0",
        "ARG ROS_BUILDER_IMAGE=ros:jazzy-ros-base",
        "FROM ${ROS_BUILDER_IMAGE} AS rm75_ros_builder",
        "colcon build",
        "--install-base /rm75_overlay",
        "COPY --from=rm75_ros_builder /opt/ros/jazzy /opt/ros/jazzy",
        "COPY --from=rm75_ros_builder /rm75_overlay ${RM75_ROOT}/ros2_ws/install",
        "test -x ${RM75_ROOT}/ros2_ws/install/lib/isaac_vr/isaac_vr_control_node",
        "COPY --chown=ubuntu:ubuntu control ${RM75_ROOT}/control",
        "ros2_ws/src/isaac_vr/src/isaac_vr_control_node.cpp",
        "control/rm75_target_mux_core.py",
        "control/rm75_trajectory_backend_core.py",
        "control/rm75_trajectory_backend_node.py",
        "COPY --chown=ubuntu:ubuntu models/rm75_scout_planning ${RM75_ROOT}/models/rm75_scout_planning",
        "COPY --chown=ubuntu:ubuntu ros2_ws/src ${RM75_ROOT}/ros2_ws/src",
        "rm75_mink_ik/package.xml",
        "isaac_vr/package.xml",
        "isaac_vr/web/index.html",
        "rm75_control_msgs/msg/JointTarget.msg",
        "COPY docker/requirements.rm75-mink.txt /tmp/requirements.rm75-mink.txt",
        "COPY docker/wheelhouse /tmp/rm75_wheelhouse",
        "RM75_OFFLINE",
        "COPY --chown=ubuntu:ubuntu scripts/test_rm75_mink_runtime.py",
        "COPY --chown=ubuntu:ubuntu scripts/test_rm75_target_pipeline_v002.py",
        "COPY --chown=ubuntu:ubuntu scripts/validate_isaac_vr.py",
        "COPY --chown=ubuntu:ubuntu source/rm75_curling_mimic",
        "COPY --chown=ubuntu:ubuntu scripts/validate_rm75_curling_mimic.py",
        "${RM75_PYTHON} -m pip install",
        "import rm75_curling_mimic; assert rm75_curling_mimic.CONTRACT.action_dim == 7",
    )
    for token in required_docker_tokens:
        if token not in dockerfile:
            raise SystemExit(f"RM75_IMAGE_INVALID: missing Dockerfile token {token!r}")
    required_requirements = (
        "mujoco==3.3.6",
        "mink==1.1.0",
        "qpsolvers[daqp]==4.8.2",
        "daqp==0.7.2",
    )
    for token in required_requirements:
        if token not in requirements:
            raise SystemExit(f"RM75_IMAGE_INVALID: missing dependency pin {token!r}")
    for relative in (
        "control/rm75_mink_ik.py",
        "ros2_ws/src/isaac_vr/src/isaac_vr_control_node.cpp",
        "control/rm75_target_mux_node.py",
        "control/rm75_trajectory_backend_node.py",
        "models/rm75_scout_planning/rm75_scout_planning.urdf",
        "ros2_ws/src/rm75_control_msgs/msg/JointTarget.msg",
        "ros2_ws/src/rm75_mink_ik/package.xml",
        "ros2_ws/src/isaac_vr/package.xml",
        "ros2_ws/src/isaac_vr/web/index.html",
        "scripts/test_rm75_mink_runtime.py",
        "scripts/test_rm75_target_pipeline_v002.py",
        "scripts/validate_isaac_vr.py",
        "source/rm75_curling_mimic/rm75_curling_mimic/contract.py",
        "scripts/validate_rm75_curling_mimic.py",
    ):
        if not (ROOT / relative).is_file():
            raise SystemExit(f"RM75_IMAGE_INVALID: missing build-context file {relative}")
    print(
        "RM75_IMAGE_OK",
        {
            "base": "fasim-isaac:5.1.0",
            "derived_tag": "fasim-isaac:5.1.0-rm75",
            "mink": "1.1.0",
            "mujoco": "3.3.6",
            "ros_sources": ["rm75_control_msgs", "rm75_ros2_control", "rm75_mink_ik", "isaac_vr"],
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
