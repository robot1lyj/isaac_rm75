#!/usr/bin/env python3
"""Small static gate for the OpenArm-derived core and RM75 VR adapter."""

from __future__ import annotations

from pathlib import Path
import py_compile
import tempfile

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ros2_ws/src/isaac_vr"

REQUIRED_SOURCE_FILES = (
    "include/openarm_vr/binary_protocol.hpp",
    "include/openarm_vr/button_sequence_observer.hpp",
    "include/openarm_vr/controller_frame_processor.hpp",
    "include/openarm_vr/incremental_pose_mapper.hpp",
    "include/openarm_vr/websocket_server.hpp",
    "src/binary_protocol.cpp",
    "src/controller_frame_processor.cpp",
    "src/incremental_pose_mapper.cpp",
    "src/websocket_server.cpp",
    "web/binary_protocol.js",
    "web/controller_stream.js",
    "web/index.html",
    "web/interface.js",
    "web/vr_bridge.js",
)


def require_tokens(path: Path, tokens: tuple[str, ...]) -> None:
    text = path.read_text(encoding="utf-8")
    for token in tokens:
        if token not in text:
            raise SystemExit(f"ISAAC_VR_INVALID missing token={token!r} file={path}")


def main() -> int:
    for relative in REQUIRED_SOURCE_FILES:
        path = PACKAGE / relative
        if not path.is_file():
            raise SystemExit(f"ISAAC_VR_INVALID missing required file={relative}")

    config = yaml.safe_load(
        (PACKAGE / "config/isaac_vr.yaml").read_text(encoding="utf-8")
    )["isaac_vr_control_node"]["ros__parameters"]
    teleop_control = yaml.safe_load(
        (PACKAGE / "config/rm75_teleop_control.yaml").read_text(encoding="utf-8")
    )
    adapter = teleop_control["rm75_target_adapter"]["ros__parameters"]
    backend = teleop_control["rm75_trajectory_backend"]["ros__parameters"]
    mink = yaml.safe_load(
        (ROOT / "ros2_ws/src/rm75_mink_ik/config/rm75_mink.yaml").read_text(
            encoding="utf-8"
        )
    )["rm75_mink_ik"]["ros__parameters"]
    if config["base_frame"] != "base_footprint" or mink["base_frame"] != "base_footprint":
        raise SystemExit("ISAAC_VR_INVALID base frame mismatch")
    if config["mapped_pose_topic"] != mink["ee_target_topic"]:
        raise SystemExit("ISAAC_VR_INVALID mapper/Mink topic mismatch")
    if config["ee_pose_topic"] != mink["ee_pose_topic"]:
        raise SystemExit("ISAAC_VR_INVALID ee pose topic mismatch")
    if config["controller_side"] != "right":
        raise SystemExit("ISAAC_VR_INVALID phase one must use the right controller")
    if float(config["input_timeout_sec"]) > 0.25:
        raise SystemExit("ISAAC_VR_INVALID input timeout exceeds 0.25 s")
    if float(config["ee_pose_timeout_sec"]) > 0.25:
        raise SystemExit("ISAAC_VR_INVALID ee pose timeout exceeds 0.25 s")
    if int(config["direct_websocket_port"]) != 8443:
        raise SystemExit("ISAAC_VR_INVALID direct websocket port changed")
    if config["commit_success_topic"] != "/isaac_vr/collection/commit_success":
        raise SystemExit("ISAAC_VR_INVALID commit-success topic changed")
    if config["abort_episode_topic"] != "/isaac_vr/collection/abort":
        raise SystemExit("ISAAC_VR_INVALID abort topic changed")
    if config["gripper_position_topic"] != "/isaac_vr/right_gripper_position":
        raise SystemExit("ISAAC_VR_INVALID standard gripper position topic changed")
    if float(config["translation_scale"]) != 2.0:
        raise SystemExit("ISAAC_VR_INVALID collection translation scale must be 2.0")
    if float(config["rotation_scale"]) != 2.0:
        raise SystemExit("ISAAC_VR_INVALID collection rotation scale must be 2.0")
    if float(config["position_smoothing_tau_s"]) > 0.010:
        raise SystemExit("ISAAC_VR_INVALID position smoothing exceeds low-latency profile")
    if float(config["rotation_smoothing_tau_s"]) > 0.010:
        raise SystemExit("ISAAC_VR_INVALID rotation smoothing exceeds low-latency profile")
    if float(config["gripper_command_min_interval_s"]) > 0.05:
        raise SystemExit("ISAAC_VR_INVALID gripper command interval exceeds low-latency profile")
    accelerations = tuple(float(value) for value in adapter["max_accelerations"])
    if len(accelerations) != 8 or min(accelerations[:7]) < 20.0 or accelerations[7] < 40.0:
        raise SystemExit("ISAAC_VR_INVALID teleop acceleration profile is too slow")
    if float(adapter["trajectory_horizon_s"]) > 0.010:
        raise SystemExit("ISAAC_VR_INVALID teleop trajectory horizon exceeds 10 ms")
    if float(backend["control_period_s"]) != float(adapter["control_period_s"]):
        raise SystemExit("ISAAC_VR_INVALID adapter/backend control periods differ")

    require_tokens(
        PACKAGE / "web/controller_stream.js",
        (
            "PRIMARY_BUTTON_INDEX = 4",
            "SECONDARY_BUTTON_INDEX = 5",
            "primaryButtonSeq",
            "secondaryButtonSeq",
            "_updateEpisodeButtons",
            "viewerYawAlignment",
            "alignPoseToViewerForward",
            "进入 VR 时的头部前方 = 机器人 +X",
        ),
    )
    require_tokens(
        PACKAGE / "web/interface.js",
        (
            "window.location.hostname",
            "ws-direct://${DEFAULT_DIRECT_HOST}:${DEFAULT_DIRECT_PORT}",
        ),
    )
    require_tokens(
        PACKAGE / "web/binary_protocol.js",
        (
            "offset + 33",
            "offset + 34",
            "PACKET_SIZE = 84",
        ),
    )

    require_tokens(
        PACKAGE / "src/isaac_vr_control_node.cpp",
        (
            "openarm_vr::decode_vrp1_frame",
            "mapper_->needs_robot_anchor",
            "mapper_->update",
            "last_pipeline_latency_ms",
            "gripper_target_pub_->publish",
            "button_observer_.observe",
            "commit_success_pub_->publish",
            "abort_episode_pub_->publish",
            "gripper_position_pub_->publish",
            "raw_frame_pub_->publish",
            "awaiting_grip_release_after_abort_",
            "pending_session_id_",
            "active_control_session",
        ),
    )
    require_tokens(
        PACKAGE / "src/websocket_server.cpp",
        (
            "active_session_id_.exchange(session_id)",
            "active_session_id_.load() == session_id",
            "connection rejected: session limit reached",
        ),
    )
    require_tokens(
        PACKAGE / "launch/isaac_vr.launch.py",
        (
            'default_value="8080"',
            'default_value="8443"',
            'package="rm75_mink_ik"',
            'executable="rm75_target_mux_node"',
            'executable="rm75_target_adapter_node"',
            'executable="rm75_trajectory_backend_node"',
            "rm75_teleop_control.yaml",
            "launch_control_stack",
        ),
    )
    require_tokens(
        ROOT / "scripts/start_rm75_vr_reset_stack.sh",
        (
            "ISAAC_VR_LAUNCH_CONTROL_STACK=false",
            "start_isaac_vr_stack.sh",
        ),
    )
    require_tokens(
        ROOT / "scripts/vr_signal_tool.py",
        (
            "rm75-vrp1-jsonl",
            "VR_SIGNAL_RECORDING",
            "VR_SIGNAL_ANALYSIS",
            "VR_SIGNAL_REPLAYED",
            "/isaac_vr/debug/raw_frame",
        ),
    )
    require_tokens(
        ROOT / "scripts/run_vr_signal_tool.sh",
        ("outputs/ros2_overlay", "scripts/vr_signal_tool.py"),
    )
    require_tokens(
        ROOT / "scripts/start_isaac_vr_stack.sh",
        (
            "outputs/ros2_overlay",
            "/opt/rm75/ros2_ws/install/setup.bash",
        ),
    )
    require_tokens(
        ROOT / "scripts/run_rm75_vr_reset_runtime.py",
        (
            "RM75_VR_RESET_RUNTIME_READY",
            "RM75_VR_RESET_RUNTIME_OK",
            "FORBIDDEN_WRITER_TOPICS",
            "GripRearmGate",
            "env.sim.is_playing()",
            '"fast_shutdown": True',
            "except BaseException",
            "os._exit(1)",
            "RM75_VR_IDLE_HOLD_OK",
            "RM75_VR_NO_AUTO_RESET_OK",
            "cfg.terminations.time_out = None",
            "cfg.terminations.stone_below_ground = None",
            "RM75_VR_INPUT_STALE_HOLD state=paused reset=false",
            '"arm_joint_pos_rad": arm_joint_positions',
            '"arm_joint_target_rad": arm_joint_targets',
            '"arm_joint_effort_nm": arm_joint_efforts',
            '"arm_contact_force_n": arm_contact_forces',
            '"jacobian_min_singular"',
            "pose_target_action(hold_target",
            "RM75_VR_RESET_AUDIT_WARNING",
        ),
    )
    require_tokens(
        ROOT / "scripts/test_rm75_vr_live_ros.py",
        (
            "RM75_VR_LIVE_ROS_OK",
            'target.header.frame_id = "base_footprint"',
            'node.status.get("state") != "paused"',
            "node.abort_pub.publish(abort)",
            "minimum_downward_m = max(0.01, args.down_m - 0.005)",
        ),
    )
    require_tokens(
        ROOT / "scenes/rm75_curling_runtime.usda",
        (
            "RM75_scout_curling_scene_v003.usd",
            'over "collisions"',
            "active = false",
            'def Capsule "runtime_collision_proxy"',
            "double radius = 0.012",
        ),
    )
    require_tokens(
        ROOT / "scripts/run_rm75_vr_reset_runtime.sh",
        ("scenes/rm75_curling_runtime.usda",),
    )
    dockerfile = ROOT / "docker/Dockerfile.fasim-isaac-rm75"
    if dockerfile.is_file():
        require_tokens(
            dockerfile,
            (
                "ros2_ws/src",
                "ros2_ws/src/isaac_vr/package.xml",
                "ros2_ws/src/isaac_vr/src/isaac_vr_control_node.cpp",
            ),
        )
    with tempfile.TemporaryDirectory(prefix="isaac-vr-compile-") as directory:
        py_compile.compile(
            str(PACKAGE / "launch/isaac_vr.launch.py"),
            cfile=str(Path(directory) / "isaac_vr.launch.pyc"),
            doraise=True,
        )
        py_compile.compile(
            str(ROOT / "scripts/run_rm75_vr_reset_runtime.py"),
            cfile=str(Path(directory) / "run_rm75_vr_reset_runtime.pyc"),
            doraise=True,
        )
        py_compile.compile(
            str(ROOT / "scripts/test_rm75_vr_live_ros.py"),
            cfile=str(Path(directory) / "test_rm75_vr_live_ros.pyc"),
            doraise=True,
        )
        py_compile.compile(
            str(ROOT / "scripts/vr_signal_tool.py"),
            cfile=str(Path(directory) / "vr_signal_tool.pyc"),
            doraise=True,
        )
    print(
        "ISAAC_VR_OK "
        f"required_files={len(REQUIRED_SOURCE_FILES)} "
        f"mapped_pose={config['mapped_pose_topic']} websocket=8443 web=8080 "
        "episode_buttons=A-commit+B-reset translation_scale=2.0 "
        "rotation_scale=2.0 collection_runtime=enabled"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
