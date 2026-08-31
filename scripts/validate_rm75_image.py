#!/usr/bin/env python3
"""Static gate for the derived RM75 FASIM image definition."""

from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "docker/Dockerfile.fasim-isaac-rm75"
REQUIREMENTS = ROOT / "docker/requirements.rm75-mink.txt"
ISAACLAB_CONSTRAINTS = ROOT / "docker/constraints.isaaclab-2.3.2.txt"


def main() -> int:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    requirements = REQUIREMENTS.read_text(encoding="utf-8")
    isaaclab_constraints = ISAACLAB_CONSTRAINTS.read_text(encoding="utf-8")
    required_docker_tokens = (
        "FROM ${BASE_IMAGE}",
        "ARG BASE_IMAGE=fasim-isaac:5.1.0",
        "ARG ROS_BUILDER_IMAGE=ros:jazzy-ros-base@sha256:2589a8fba5257307857890173c069852c2abf913a0be7970f172478baecb09e4",
        "ARG ISAACLAB_REPOSITORY=https://github.com/isaac-sim/IsaacLab.git",
        "ARG ISAACLAB_COMMIT=37ddf626871758333d6ed89cf64ad702aef127d0",
        "FROM ${ROS_BUILDER_IMAGE} AS rm75_ros_builder",
        "git -C /opt/IsaacLab fetch --depth 1 origin ${ISAACLAB_COMMIT}",
        "COPY --from=rm75_ros_builder /opt/IsaacLab ${ISAACLAB_ROOT}",
        "source/isaaclab_mimic[robomimic]",
        "flatdict==4.0.1",
        "fastapi==0.121.0",
        "starlette==0.49.1",
        "COPY docker/constraints.isaaclab-2.3.2.txt",
        "PIP_CONSTRAINT=/tmp/constraints.isaaclab-2.3.2.txt",
        "version('robomimic') == '0.4.0'",
        "colcon build",
        "--install-base /rm75_overlay",
        "COPY --from=rm75_ros_builder /opt/ros/jazzy /opt/ros/jazzy",
        "COPY --from=rm75_ros_builder /rm75_overlay ${RM75_ROOT}/ros2_ws/install",
        "libconsole-bridge1.0",
        "liblttng-ust1t64",
        "liborocos-kdl1.5",
        "libspdlog1.12",
        "libtinyxml2-10",
        "libyaml-0-2",
        "libyaml-cpp0.8",
        "python3-lark",
        "python3-psutil",
        "python3 -c \"import lark, psutil, rclpy\"",
        "ros2 launch --help",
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
        "COPY --chown=ubuntu:ubuntu scripts/test_rm75_target_pipeline.py",
        "COPY --chown=ubuntu:ubuntu scripts/validate_isaac_vr.py",
        "COPY --chown=ubuntu:ubuntu scripts/vr_signal_tool.py",
        "COPY --chown=ubuntu:ubuntu scripts/run_vr_signal_tool.sh",
        "COPY --chown=ubuntu:ubuntu source/rm75_curling_mimic",
        "COPY --chown=ubuntu:ubuntu assets ${RM75_ROOT}/assets",
        "COPY --chown=ubuntu:ubuntu robots ${RM75_ROOT}/robots",
        "COPY --chown=ubuntu:ubuntu scripts/validate_rm75_curling_mimic.py",
        "COPY --chown=ubuntu:ubuntu scripts/test_rm75_isaaclab_runtime.py",
        "COPY --chown=ubuntu:ubuntu scripts/test_rm75_curling_manager_env.py",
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
        "typing_extensions==4.16.0",
    )
    for token in required_requirements:
        if token not in requirements:
            raise SystemExit(f"RM75_IMAGE_INVALID: missing dependency pin {token!r}")
    required_isaaclab_constraints = (
        "fastapi==0.121.0",
        "starlette==0.49.1",
        "ml-dtypes==0.5.4",
        "pin==2.7.0",
        "cmeel-boost==1.83.0",
        "cmeel-urdfdom==3.1.1.1",
        "qpsolvers==4.8.2",
        "protobuf==7.35.1",
        "warp-lang==1.15.0",
    )
    for token in required_isaaclab_constraints:
        if token not in isaaclab_constraints:
            raise SystemExit(f"RM75_IMAGE_INVALID: missing Isaac Lab constraint {token!r}")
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
        "scripts/test_rm75_target_pipeline.py",
        "scripts/validate_isaac_vr.py",
        "scripts/vr_signal_tool.py",
        "scripts/run_vr_signal_tool.sh",
        "source/rm75_curling_mimic/rm75_curling_mimic/contract.py",
        "assets/rm75_curling/RM75_scout_curling_scene_v003.usd",
        "assets/rm75_curling/d2a_reset_scan.json",
        "robots/manipulators/Realman_RM75/configuration/Realman_RM75_base.usd",
        "robots/grippers/OmniPicker/configuration/OmniPicker_base.usd",
        "scripts/validate_rm75_curling_mimic.py",
        "scripts/test_rm75_isaaclab_runtime.py",
        "scripts/test_rm75_curling_manager_env.py",
    ):
        if not (ROOT / relative).is_file():
            raise SystemExit(f"RM75_IMAGE_INVALID: missing build-context file {relative}")
    print(
        "RM75_IMAGE_OK",
        {
            "base": "fasim-isaac:5.1.0",
            "derived_tag": "fasim-isaac:5.1.0-rm75-lab232",
            "mink": "1.1.0",
            "mujoco": "3.3.6",
            "isaaclab_commit": "37ddf626871758333d6ed89cf64ad702aef127d0",
            "robomimic": "0.4.0",
            "ros_sources": ["rm75_control_msgs", "rm75_ros2_control", "rm75_mink_ik", "isaac_vr"],
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
