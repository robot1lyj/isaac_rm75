#!/usr/bin/env python3
"""Static gate for the byte-preserved OpenArm core and RM75 VR adapter."""

from __future__ import annotations

import hashlib
from pathlib import Path
import py_compile

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ros2_ws/src/isaac_vr"

UPSTREAM_SHA256 = {
    "include/openarm_vr/binary_protocol.hpp": "35006f0fc06beb9e23bf4b1a7551605d04cc34f8c3bcec9c75b4ee85f75cca4f",
    "include/openarm_vr/controller_frame_processor.hpp": "35e76746b2d0b7f2259c93e68076cb031a25cc4df5f7019e0d8b451219d3b551",
    "include/openarm_vr/incremental_pose_mapper.hpp": "b5b823d104e9b0f39e2063af471da3e5360d766c0e3b5717d3309669c46be87c",
    "include/openarm_vr/websocket_server.hpp": "a8a5eaedbbee7d9b547fd35be8b3583848202b3824dd97b8f738522dbcff2c0a",
    "src/binary_protocol.cpp": "ff83ce884b481e1953b98caa1538d4249e7b0e3f7877b3b5ea110b9a210800a5",
    "src/controller_frame_processor.cpp": "69f3c0c29d0d8de302f8cee4a9eede0c9fd8d9621e1d681687f53d8394415275",
    "src/incremental_pose_mapper.cpp": "aed0ae6773a5d20db831fa6818e2d10a6db1656994732bfaf045df9671aeca41",
    "src/websocket_server.cpp": "aaf7559a4c5373e8d152513e61986571c05b1b72a5fb75f61b5844afeefcc99a",
    "test/test_openarm_vr_binary_protocol.cpp": "b4f546b96bab101acab20bbcb134ab8fc417c3ceb1fb9ffe2d8303861da4e3f5",
    "test/test_openarm_vr_frame_processor.cpp": "101a899f83af3907f6dcc995cd491341cbfd1f6f28059f9f5ce4b0324a8c256b",
    "test/test_openarm_vr_pose_mapper.cpp": "d2ed8f235ce57c0434dcbfefa6e3081bf60a0e14401d0a55621f498a4e39c93a",
    "web/binary_protocol.js": "2ac91f24faf03f1d109b49db2c6f2101888a5f1c1067214170afb20b07be147e",
    "web/controller_stream.js": "7d178af869a51a135d3163c0e4c0e52e94fd33fd27641a2e410a0f47535dc3ba",
    "web/index.html": "e5f92b5848de0591b13b938fa000bb3f20ef732dd6a0280999598cdc0b3a4f59",
    "web/interface.js": "a2700981248dfbb30ee402f18d16d1b9f70dfc79f25659ec1e86e815f80834b2",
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
    for relative, expected in UPSTREAM_SHA256.items():
        path = PACKAGE / relative
        if not path.is_file():
            raise SystemExit(f"ISAAC_VR_INVALID missing upstream file={relative}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(
                f"ISAAC_VR_INVALID upstream drift file={relative} sha256={actual}"
            )

    config = yaml.safe_load(
        (PACKAGE / "config/isaac_vr.yaml").read_text(encoding="utf-8")
    )["isaac_vr_control_node"]["ros__parameters"]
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

    require_tokens(
        PACKAGE / "src/isaac_vr_control_node.cpp",
        (
            "openarm_vr::decode_vrp1_frame",
            "mapper_->needs_robot_anchor",
            "mapper_->update",
            "last_pipeline_latency_ms",
            "gripper_target_pub_->publish",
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
        ),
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
    py_compile.compile(str(PACKAGE / "launch/isaac_vr.launch.py"), doraise=True)
    print(
        "ISAAC_VR_OK "
        f"upstream_files={len(UPSTREAM_SHA256)} "
        f"mapped_pose={config['mapped_pose_topic']} websocket=8443 web=8080"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
