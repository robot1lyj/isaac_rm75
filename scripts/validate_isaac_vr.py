#!/usr/bin/env python3
"""Static gate for the pinned OpenArm-derived core and RM75 VR adapter."""

from __future__ import annotations

import hashlib
from pathlib import Path
import py_compile
import tempfile

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ros2_ws/src/isaac_vr"

PINNED_SOURCE_SHA256 = {
    "include/openarm_vr/binary_protocol.hpp": "f81e1e069c17789908c220ab512698c500429176ed83ae6b37de9a2730e32a33",
    "include/openarm_vr/button_sequence_observer.hpp": "73cea46ea09f8756684296bd98e8972b7b50cfb40e3b86abcf908675bf263061",
    "include/openarm_vr/controller_frame_processor.hpp": "35e76746b2d0b7f2259c93e68076cb031a25cc4df5f7019e0d8b451219d3b551",
    "include/openarm_vr/incremental_pose_mapper.hpp": "b5b823d104e9b0f39e2063af471da3e5360d766c0e3b5717d3309669c46be87c",
    "include/openarm_vr/websocket_server.hpp": "a8a5eaedbbee7d9b547fd35be8b3583848202b3824dd97b8f738522dbcff2c0a",
    "src/binary_protocol.cpp": "b227bb958c65bf7a9c085cc57bfefe579169459475ecb6f28e85996af6cdfc91",
    "src/controller_frame_processor.cpp": "69f3c0c29d0d8de302f8cee4a9eede0c9fd8d9621e1d681687f53d8394415275",
    "src/incremental_pose_mapper.cpp": "aed0ae6773a5d20db831fa6818e2d10a6db1656994732bfaf045df9671aeca41",
    "src/websocket_server.cpp": "aaf7559a4c5373e8d152513e61986571c05b1b72a5fb75f61b5844afeefcc99a",
    "test/test_openarm_vr_binary_protocol.cpp": "cfe3583a9f4b59a779f5f0b9666242bbe91a2abe4e78e22840c7c957142f7468",
    "test/test_openarm_vr_button_sequence.cpp": "4b8f01ba2659e3417f67f495519f75f47f17102d8fac9ef7992cc098f8885a46",
    "test/test_openarm_vr_frame_processor.cpp": "101a899f83af3907f6dcc995cd491341cbfd1f6f28059f9f5ce4b0324a8c256b",
    "test/test_openarm_vr_pose_mapper.cpp": "d2ed8f235ce57c0434dcbfefa6e3081bf60a0e14401d0a55621f498a4e39c93a",
    "web/binary_protocol.js": "21812a5c831dd10c490b7ff90258d5751806d50a7b917b1e377a006bdc161691",
    "web/controller_stream.js": "df9833e732f7fe422a113df194996ede51e0c2ec0b3b949b51c0347b4ca5977f",
    "web/index.html": "4621a8d2370b20385407e1c70997d72a72bdb65d9d214798c25149a4ffad4676",
    "web/interface.js": "03555d2e775627bdd9a9b5270206fd2b80eaca1f6002bb27e59a0bdeabc9f529",
    "web/styles.css": "889f84da4a328593b10eb42b1618757be663a112a89fbde77b339210e1ba0467",
    "web/vendor/aframe.min.js": "dca046a39e6b5f7e988167fd6101405a38d68804162e4c981f4706127c4b6071",
    "web/vr_bridge.js": "8f8f0ecf5427b5fb62644530460bb95525a910aaa3529f6f0e3f2ca6b6776fbb",
}


def require_tokens(path: Path, tokens: tuple[str, ...]) -> None:
    text = path.read_text(encoding="utf-8")
    for token in tokens:
        if token not in text:
            raise SystemExit(f"ISAAC_VR_INVALID missing token={token!r} file={path}")


def main() -> int:
    for relative, expected in PINNED_SOURCE_SHA256.items():
        path = PACKAGE / relative
        if not path.is_file():
            raise SystemExit(f"ISAAC_VR_INVALID missing pinned file={relative}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(
                f"ISAAC_VR_INVALID pinned source drift file={relative} sha256={actual}"
            )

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
    if float(config["translation_scale"]) != 1.0:
        raise SystemExit("ISAAC_VR_INVALID collection translation scale must be 1:1")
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
            "awaiting_grip_release_after_abort_",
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
    print(
        "ISAAC_VR_OK "
        f"pinned_files={len(PINNED_SOURCE_SHA256)} "
        f"mapped_pose={config['mapped_pose_topic']} websocket=8443 web=8080 "
        "episode_buttons=A-commit+B-reset scale=1:1 reset_only_runtime=enabled"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
