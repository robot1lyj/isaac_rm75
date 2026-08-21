#!/usr/bin/env python3
"""ROS 2 node for the RM75 Quest/WebXR direct VR input path.

The node owns only the input boundary.  It publishes a PoseStamped for the
existing RM75 Mink node and a gripper-only JointTarget for the later command
mux.  It never publishes Isaac's ``/joint_command`` topic.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import struct
import sys
import threading
import time
from typing import Callable, Optional

# When launched directly from the checkout (the normal FASIM development
# path), make the repository root available for the shared ``control`` package.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from control.rm75_vr_teleop_core import (
    ControllerPose,
    ControllerQuaternion,
    IncrementalPoseMapper,
    IncrementalPoseMapperConfig,
    LatestFrameBuffer,
    RobotPose,
    decode_vrp1_frame,
    websocket_accept_value,
)


_LOGGER = logging.getLogger("rm75_vr_teleop")


class DirectWebSocketInputServer:
    """Small dependency-free RFC 6455 binary WebSocket server.

    Quest sends masked binary frames.  Only complete, unfragmented frames are
    accepted; ping/pong and close are handled so browser disconnects do not
    leak a session.  The callback runs on the asyncio thread and must be
    non-blocking (the ROS node only puts bytes in a latest-only queue).
    """

    def __init__(
        self,
        host: str,
        port: int,
        frame_callback: Callable[[bytes], None],
        status_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.host = str(host)
        self.port = int(port)
        self._frame_callback = frame_callback
        self._status_callback = status_callback or (lambda _message: None)
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server: Optional[asyncio.AbstractServer] = None
        self._ready = threading.Event()
        self._stop_requested = threading.Event()
        self._startup_error: Optional[BaseException] = None
        self._session_count = 0
        self._session_lock = threading.Lock()

    @property
    def session_count(self) -> int:
        with self._session_lock:
            return self._session_count

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop_requested.clear()
        self._startup_error = None
        self._thread = threading.Thread(target=self._run, name="rm75-vr-websocket", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=3.0):
            raise RuntimeError(f"VR WebSocket server did not start on {self.host}:{self.port}")
        if self._startup_error is not None:
            error = self._startup_error
            self.stop()
            raise RuntimeError(f"VR WebSocket server failed on {self.host}:{self.port}: {error}") from error

    def stop(self) -> None:
        thread = self._thread
        loop = self._loop
        if thread is None or loop is None:
            return
        self._stop_requested.set()
        loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout=3.0)
        self._thread = None
        self._loop = None
        self._server = None

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            self._server = loop.run_until_complete(
                asyncio.start_server(self._handle_client, self.host, self.port, limit=4096)
            )
            self._ready.set()
            self._status_callback(f"websocket_listening:{self.host}:{self.port}")
            loop.run_forever()
        except Exception as error:  # pragma: no cover - OS/port dependent
            self._startup_error = error
            self._ready.set()
            self._status_callback(f"websocket_fault:{error}")
        finally:
            if self._server is not None:
                self._server.close()
                loop.run_until_complete(self._server.wait_closed())
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with self._session_lock:
            if self._session_count >= 4:
                writer.close()
                await writer.wait_closed()
                self._status_callback("websocket_rejected:session_limit")
                return
            self._session_count += 1
        self._status_callback(f"websocket_connected:sessions={self.session_count}")
        try:
            await self._handshake(reader, writer)
            while not self._stop_requested.is_set():
                opcode, payload = await self._read_frame(reader)
                if opcode == 0x8:  # close
                    break
                if opcode == 0x9:  # ping
                    await self._write_frame(writer, 0xA, payload)
                elif opcode == 0x2 and len(payload) == 84:
                    self._frame_callback(payload)
        except (asyncio.IncompleteReadError, ConnectionError, OSError, ValueError) as error:
            self._status_callback(f"websocket_closed:{error}")
        finally:
            with self._session_lock:
                self._session_count = max(0, self._session_count - 1)
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
            self._status_callback(f"websocket_disconnected:sessions={self.session_count}")

    @staticmethod
    async def _handshake(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = await reader.readuntil(b"\r\n\r\n")
        key = ""
        for line in request.decode("latin1").split("\r\n"):
            name, separator, value = line.partition(":")
            if separator and name.strip().lower() == "sec-websocket-key":
                key = value.strip()
                break
        if not key:
            raise ValueError("missing Sec-WebSocket-Key")
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {websocket_accept_value(key)}\r\n"
            "Server: rm75_vr_teleop\r\n\r\n"
        )
        writer.write(response.encode("ascii"))
        await writer.drain()

    @staticmethod
    async def _read_frame(reader: asyncio.StreamReader) -> tuple[int, bytes]:
        first, second = await reader.readexactly(2)
        if not first & 0x80:
            raise ValueError("fragmented WebSocket frames are not supported")
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        if not masked:
            raise ValueError("client WebSocket frame is not masked")
        payload_length = second & 0x7F
        if payload_length == 126:
            payload_length = struct.unpack(">H", await reader.readexactly(2))[0]
        elif payload_length == 127:
            payload_length = struct.unpack(">Q", await reader.readexactly(8))[0]
        if payload_length > 1024:
            raise ValueError(f"WebSocket payload too large: {payload_length}")
        mask = await reader.readexactly(4)
        payload = bytearray(await reader.readexactly(payload_length))
        for index in range(len(payload)):
            payload[index] ^= mask[index % 4]
        return opcode, bytes(payload)

    @staticmethod
    async def _write_frame(writer: asyncio.StreamWriter, opcode: int, payload: bytes) -> None:
        length = len(payload)
        if length < 126:
            header = bytes((0x80 | opcode, length))
        elif length <= 0xFFFF:
            header = bytes((0x80 | opcode, 126)) + struct.pack(">H", length)
        else:
            raise ValueError("WebSocket response is too large")
        writer.write(header + payload)
        await writer.drain()


@dataclass
class _LatestRobotPose:
    pose: Optional[RobotPose] = None
    frame_id: str = "base_footprint"
    received_monotonic: float = -float("inf")


class Rm75VrTeleopNode:
    """ROS shell connecting VR input to the neutral RM75 topics."""

    def __init__(self, rclpy, Node, PoseStamped, JointTarget, String) -> None:
        self._rclpy = rclpy
        self._PoseStamped = PoseStamped
        self._JointTarget = JointTarget
        self._String = String
        self._node = Node("rm75_vr_teleop")
        self._declare_parameters()

        mapper_config = IncrementalPoseMapperConfig(
            vr_to_world_rpy_deg=tuple(self._node.get_parameter("vr_to_world_rpy_deg").value),
            translation_scale=float(self._node.get_parameter("translation_scale").value),
            gripper_closed_position=float(self._node.get_parameter("gripper_closed_position").value),
            gripper_open_position=float(self._node.get_parameter("gripper_open_position").value),
            gripper_open_snap_trigger=float(self._node.get_parameter("gripper_open_snap_trigger").value),
            gripper_close_snap_trigger=float(self._node.get_parameter("gripper_close_snap_trigger").value),
            gripper_command_min_interval_s=float(self._node.get_parameter("gripper_command_min_interval_s").value),
            gripper_command_immediate_delta=float(self._node.get_parameter("gripper_command_immediate_delta").value),
            position_smoothing_tau_s=float(self._node.get_parameter("position_smoothing_tau_s").value),
            rotation_smoothing_tau_s=float(self._node.get_parameter("rotation_smoothing_tau_s").value),
            position_step_limit_m=float(self._node.get_parameter("position_step_limit_m").value),
            rotation_step_limit_rad=float(self._node.get_parameter("rotation_step_limit_deg").value) * 3.141592653589793 / 180.0,
            step_limit_min_gap_s=float(self._node.get_parameter("step_limit_min_gap_s").value),
            step_limit_recovery_s=float(self._node.get_parameter("step_limit_recovery_s").value),
            grip_release_debounce_s=float(self._node.get_parameter("grip_release_debounce_s").value),
        )
        self._mapper = IncrementalPoseMapper(mapper_config)
        self._frames = LatestFrameBuffer()
        self._side = str(self._node.get_parameter("controller_side").value).lower()
        if self._side not in {"left", "right"}:
            raise ValueError("controller_side must be left or right")
        self._base_frame = str(self._node.get_parameter("base_frame").value)
        if float(self._node.get_parameter("input_timeout_sec").value) <= 0.0:
            raise ValueError("input_timeout_sec must be positive")
        if float(self._node.get_parameter("ee_pose_timeout_sec").value) <= 0.0:
            raise ValueError("ee_pose_timeout_sec must be positive")
        direct_port = int(self._node.get_parameter("direct_websocket_port").value)
        if direct_port < 1 or direct_port > 65535:
            raise ValueError("direct_websocket_port must be in [1, 65535]")
        self._ee_pose = _LatestRobotPose(frame_id=self._base_frame)
        self._last_input_monotonic = -float("inf")
        self._last_client_ts_ms: Optional[int] = None
        self._invalid_packets = 0
        self._stale_latched = False
        self._last_status = "starting"

        self._pose_pub = self._node.create_publisher(
            PoseStamped,
            str(self._node.get_parameter("ee_target_topic").value),
            10,
        )
        self._gripper_pub = self._node.create_publisher(
            JointTarget,
            str(self._node.get_parameter("gripper_target_topic").value),
            10,
        )
        self._status_pub = self._node.create_publisher(
            String,
            str(self._node.get_parameter("status_topic").value),
            10,
        )
        self._ee_pose_sub = self._node.create_subscription(
            PoseStamped,
            str(self._node.get_parameter("ee_pose_topic").value),
            self._on_ee_pose,
            10,
        )
        process_hz = float(self._node.get_parameter("process_hz").value)
        if process_hz <= 0.0:
            raise ValueError("process_hz must be positive")
        self._timer = self._node.create_timer(1.0 / process_hz, self._process_frame)
        self._server = DirectWebSocketInputServer(
            str(self._node.get_parameter("direct_websocket_host").value),
            int(self._node.get_parameter("direct_websocket_port").value),
            self._on_websocket_payload,
            self._on_transport_status,
        )
        self._server.start()
        self._publish_status("ready")
        self._node.get_logger().info(
            "RM75 VR teleop ready: "
            f"side={self._side} websocket={self._node.get_parameter('direct_websocket_host').value}:"
            f"{self._node.get_parameter('direct_websocket_port').value} "
            f"ee_target={self._node.get_parameter('ee_target_topic').value}"
        )

    def destroy(self) -> None:
        self._server.stop()

    def _declare_parameters(self) -> None:
        declare = self._node.declare_parameter
        declare("controller_side", "right")
        declare("base_frame", "base_footprint")
        declare("ee_pose_topic", "/rm75/ee_pose")
        declare("ee_pose_timeout_sec", 0.25)
        declare("ee_target_topic", "/rm75/ee_target")
        declare("gripper_target_topic", "/rm75/gripper_target")
        declare("status_topic", "/rm75/vr_status")
        declare("gripper_joint_name", "gripper_joint")
        declare("process_hz", 90.0)
        declare("input_timeout_sec", 0.25)
        declare("vr_to_world_rpy_deg", [90.0, 0.0, -90.0])
        declare("translation_scale", 0.8)
        declare("gripper_closed_position", 0.0)
        declare("gripper_open_position", 0.85)
        declare("gripper_open_snap_trigger", 0.05)
        declare("gripper_close_snap_trigger", 0.50)
        declare("gripper_command_min_interval_s", 0.10)
        declare("gripper_command_immediate_delta", 0.25)
        declare("position_smoothing_tau_s", 0.012)
        declare("rotation_smoothing_tau_s", 0.018)
        declare("position_step_limit_m", 0.025)
        declare("rotation_step_limit_deg", 5.0)
        declare("step_limit_min_gap_s", 0.06)
        declare("step_limit_recovery_s", 0.06)
        declare("grip_release_debounce_s", 0.20)
        declare("direct_websocket_host", "0.0.0.0")
        declare("direct_websocket_port", 8443)

    def _on_transport_status(self, status: str) -> None:
        self._last_status = status

    def _on_websocket_payload(self, payload: bytes) -> None:
        try:
            frame = decode_vrp1_frame(payload)
        except ValueError:
            self._invalid_packets += 1
            return
        if self._frames.push(frame):
            self._last_input_monotonic = time.monotonic()

    def _on_ee_pose(self, message) -> None:
        frame_id = str(message.header.frame_id).lstrip("/") or self._base_frame
        if frame_id != self._base_frame:
            return
        self._ee_pose = _LatestRobotPose(
            pose=RobotPose(
                ControllerPose(
                    float(message.pose.position.x),
                    float(message.pose.position.y),
                    float(message.pose.position.z),
                ),
                ControllerQuaternion(
                    float(message.pose.orientation.x),
                    float(message.pose.orientation.y),
                    float(message.pose.orientation.z),
                    float(message.pose.orientation.w),
                ),
            ),
            frame_id=frame_id,
            received_monotonic=time.monotonic(),
        )

    def _process_frame(self) -> None:
        now = time.monotonic()
        timeout = float(self._node.get_parameter("input_timeout_sec").value)
        if now - self._last_input_monotonic > timeout:
            if not self._stale_latched:
                self._mapper.reset()
                self._stale_latched = True
                self._publish_status("input_stale")
            return
        frame = self._frames.pop()
        if frame is None:
            return
        self._stale_latched = False
        sample = frame.left if self._side == "left" else frame.right
        ee_pose_timeout = float(self._node.get_parameter("ee_pose_timeout_sec").value)
        current_pose = self._ee_pose.pose if now - self._ee_pose.received_monotonic <= ee_pose_timeout else None
        command = self._mapper.update(sample, current_pose, now=now)
        if command.publish_pose:
            message = self._PoseStamped()
            message.header.stamp = self._node.get_clock().now().to_msg()
            message.header.frame_id = self._base_frame
            message.pose.position.x = command.position.x
            message.pose.position.y = command.position.y
            message.pose.position.z = command.position.z
            message.pose.orientation.x = command.orientation.x
            message.pose.orientation.y = command.orientation.y
            message.pose.orientation.z = command.orientation.z
            message.pose.orientation.w = command.orientation.w
            self._pose_pub.publish(message)
        if command.publish_gripper:
            target = self._JointTarget()
            target.header.stamp = self._node.get_clock().now().to_msg()
            target.header.frame_id = self._base_frame
            target.joint_names = [str(self._node.get_parameter("gripper_joint_name").value)]
            target.position = [command.gripper_position]
            target.velocity = []
            target.acceleration = []
            minimum_duration = 1.0 / float(self._node.get_parameter("process_hz").value)
            target.minimum_duration.sec = int(minimum_duration)
            target.minimum_duration.nanosec = int(round((minimum_duration % 1.0) * 1e9))
            self._gripper_pub.publish(target)
        self._last_client_ts_ms = frame.client_ts_ms
        self._publish_status("tracking" if self._mapper.tracking_active else "grip_released")

    def _publish_status(self, state: str) -> None:
        payload = {
            "state": state,
            "controller_side": self._side,
            "tracking_active": self._mapper.tracking_active,
            "websocket_sessions": self._server.session_count if hasattr(self, "_server") else 0,
            "last_client_ts_ms": self._last_client_ts_ms,
            "invalid_packets": self._invalid_packets,
            "transport": self._last_status,
        }
        message = self._String()
        message.data = json.dumps(payload, sort_keys=True)
        self._status_pub.publish(message)


def main(args=None) -> None:
    import rclpy
    from geometry_msgs.msg import PoseStamped
    from rclpy.node import Node
    from rm75_control_msgs.msg import JointTarget
    from std_msgs.msg import String

    rclpy.init(args=args)
    node = Rm75VrTeleopNode(rclpy, Node, PoseStamped, JointTarget, String)
    try:
        rclpy.spin(node._node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy()
        node._node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
