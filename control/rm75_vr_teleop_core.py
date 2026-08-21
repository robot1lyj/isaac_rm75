"""Simulator-independent VRP1 decoding and RM75 teleoperation mapping.

The VR layer deliberately ends at ROS messages: it emits a tool pose for the
Mink node and a separate gripper target for the RM75 command path.  It does
not import Isaac Sim, a vendor SDK, or a ros2_control implementation.

The wire format is the 84-byte ``VRP1`` packet used by the Quest/WebXR page in
the real-robot repository.  Keeping this module free of ROS makes protocol,
anchor, trigger and stale-input behavior testable on a normal Python host.
"""

from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import math
import struct
import time
from typing import Iterable, Optional, Sequence


VRP1_PACKET_SIZE = 84
VRP1_MAGIC = 0x31505256


def _finite(value: float, field: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite")
    return value


@dataclass(frozen=True)
class ControllerPose:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def as_tuple(self) -> tuple[float, float, float]:
        return (float(self.x), float(self.y), float(self.z))


@dataclass(frozen=True)
class ControllerQuaternion:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    w: float = 1.0

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (float(self.x), float(self.y), float(self.z), float(self.w))


@dataclass(frozen=True)
class ControllerSample:
    present: bool = False
    position: ControllerPose = ControllerPose()
    orientation: ControllerQuaternion = ControllerQuaternion()
    trigger: float = 0.0
    grip_active: bool = False


@dataclass(frozen=True)
class ControllerFrame:
    client_ts_ms: int
    left: ControllerSample
    right: ControllerSample


@dataclass(frozen=True)
class RobotPose:
    position: ControllerPose
    orientation: ControllerQuaternion


@dataclass(frozen=True)
class PoseCommand:
    publish_pose: bool = False
    position: ControllerPose = ControllerPose()
    orientation: ControllerQuaternion = ControllerQuaternion()
    publish_gripper: bool = False
    gripper_position: float = 0.0


def _unpack_float(packet: bytes, offset: int) -> float:
    return float(struct.unpack_from("<f", packet, offset)[0])


def _parse_controller_block(packet: bytes, offset: int, present: bool) -> ControllerSample:
    if not present:
        return ControllerSample()
    position = ControllerPose(
        _unpack_float(packet, offset),
        _unpack_float(packet, offset + 4),
        _unpack_float(packet, offset + 8),
    )
    orientation = ControllerQuaternion(
        _unpack_float(packet, offset + 12),
        _unpack_float(packet, offset + 16),
        _unpack_float(packet, offset + 20),
        _unpack_float(packet, offset + 24),
    )
    values = (*position.as_tuple(), *orientation.as_tuple(), _unpack_float(packet, offset + 28))
    if not all(math.isfinite(value) for value in values):
        raise ValueError("VRP1 controller block contains a non-finite value")
    if sum(value * value for value in orientation.as_tuple()) <= 1.0e-12:
        raise ValueError("VRP1 controller quaternion is zero")
    return ControllerSample(
        present=True,
        position=position,
        orientation=orientation,
        trigger=max(0.0, min(1.0, values[-1])),
        grip_active=bool(packet[offset + 32]),
    )


def decode_vrp1_frame(packet: bytes | bytearray | memoryview) -> ControllerFrame:
    """Decode one production VRP1 packet.

    ``ValueError`` is raised for malformed packets so the transport layer can
    count and discard bad input without touching the ROS control path.
    """

    packet = bytes(packet)
    if len(packet) != VRP1_PACKET_SIZE:
        raise ValueError(f"VRP1 packet must be {VRP1_PACKET_SIZE} bytes, got {len(packet)}")
    magic, client_ts_ms = struct.unpack_from("<II", packet, 0)
    if magic != VRP1_MAGIC:
        raise ValueError(f"unexpected VRP1 magic 0x{magic:08x}")
    flags = packet[10]
    left_present = bool(flags & 0x01)
    right_present = bool(flags & 0x02)
    if not left_present and not right_present:
        raise ValueError("VRP1 packet has no controller")
    return ControllerFrame(
        client_ts_ms=int(client_ts_ms),
        left=_parse_controller_block(packet, 12, left_present),
        right=_parse_controller_block(packet, 48, right_present),
    )


class LatestFrameBuffer:
    """Latest-only input queue with monotonic client timestamp filtering."""

    def __init__(self) -> None:
        self._latest: Optional[ControllerFrame] = None
        self._last_client_ts_ms: Optional[int] = None

    def reset(self) -> None:
        self._latest = None
        self._last_client_ts_ms = None

    def push(self, frame: ControllerFrame) -> bool:
        if self._last_client_ts_ms is not None and frame.client_ts_ms < self._last_client_ts_ms:
            return False
        self._last_client_ts_ms = frame.client_ts_ms
        self._latest = frame
        return True

    def pop(self) -> Optional[ControllerFrame]:
        frame = self._latest
        self._latest = None
        return frame


Vector3 = tuple[float, float, float]
Matrix3 = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]
Quaternion = tuple[float, float, float, float]


def _v_add(a: Vector3, b: Vector3) -> Vector3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _v_sub(a: Vector3, b: Vector3) -> Vector3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_scale(a: Vector3, scale: float) -> Vector3:
    return (a[0] * scale, a[1] * scale, a[2] * scale)


def _v_norm(a: Vector3) -> float:
    return math.sqrt(sum(value * value for value in a))


def _m_mul(a: Matrix3, b: Matrix3) -> Matrix3:
    return tuple(
        tuple(sum(a[row][k] * b[k][column] for k in range(3)) for column in range(3))
        for row in range(3)
    )  # type: ignore[return-value]


def _m_transpose(a: Matrix3) -> Matrix3:
    return tuple(tuple(a[column][row] for column in range(3)) for row in range(3))  # type: ignore[return-value]


def _m_vec(a: Matrix3, v: Vector3) -> Vector3:
    return tuple(sum(a[row][k] * v[k] for k in range(3)) for row in range(3))  # type: ignore[return-value]


def _identity_matrix() -> Matrix3:
    return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _quat_normalize(q: Quaternion) -> Quaternion:
    norm = math.sqrt(sum(value * value for value in q))
    if norm <= 1.0e-12 or not math.isfinite(norm):
        raise ValueError("quaternion must have a finite non-zero norm")
    return tuple(value / norm for value in q)  # type: ignore[return-value]


def _quat_conjugate(q: Quaternion) -> Quaternion:
    return (-q[0], -q[1], -q[2], q[3])


def _quat_mul(a: Quaternion, b: Quaternion) -> Quaternion:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _quat_to_matrix(q: Quaternion) -> Matrix3:
    x, y, z, w = _quat_normalize(q)
    return (
        (1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)),
        (2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)),
        (2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)),
    )


def _matrix_to_quat(matrix: Matrix3) -> Quaternion:
    trace = matrix[0][0] + matrix[1][1] + matrix[2][2]
    if trace > 0.0:
        scale = math.sqrt(trace + 1.0) * 2.0
        q = (
            (matrix[2][1] - matrix[1][2]) / scale,
            (matrix[0][2] - matrix[2][0]) / scale,
            (matrix[1][0] - matrix[0][1]) / scale,
            0.25 * scale,
        )
    elif matrix[0][0] > matrix[1][1] and matrix[0][0] > matrix[2][2]:
        scale = math.sqrt(max(1.0e-12, 1.0 + matrix[0][0] - matrix[1][1] - matrix[2][2])) * 2.0
        q = (
            0.25 * scale,
            (matrix[0][1] + matrix[1][0]) / scale,
            (matrix[0][2] + matrix[2][0]) / scale,
            (matrix[2][1] - matrix[1][2]) / scale,
        )
    elif matrix[1][1] > matrix[2][2]:
        scale = math.sqrt(max(1.0e-12, 1.0 + matrix[1][1] - matrix[0][0] - matrix[2][2])) * 2.0
        q = (
            (matrix[0][1] + matrix[1][0]) / scale,
            0.25 * scale,
            (matrix[1][2] + matrix[2][1]) / scale,
            (matrix[0][2] - matrix[2][0]) / scale,
        )
    else:
        scale = math.sqrt(max(1.0e-12, 1.0 + matrix[2][2] - matrix[0][0] - matrix[1][1])) * 2.0
        q = (
            (matrix[0][2] + matrix[2][0]) / scale,
            (matrix[1][2] + matrix[2][1]) / scale,
            0.25 * scale,
            (matrix[1][0] - matrix[0][1]) / scale,
        )
    return _quat_normalize(q)


def _quat_slerp(a: Quaternion, b: Quaternion, alpha: float) -> Quaternion:
    a = _quat_normalize(a)
    b = _quat_normalize(b)
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0.0:
        b = tuple(-value for value in b)  # type: ignore[assignment]
        dot = -dot
    if dot > 0.9995:
        return _quat_normalize(tuple(x + alpha * (y - x) for x, y in zip(a, b)))  # type: ignore[return-value]
    theta = math.acos(max(-1.0, min(1.0, dot)))
    sine = math.sin(theta)
    if abs(sine) <= 1.0e-12:
        return a
    first = math.sin((1.0 - alpha) * theta) / sine
    second = math.sin(alpha * theta) / sine
    return _quat_normalize(tuple(first * x + second * y for x, y in zip(a, b)))  # type: ignore[return-value]


def _rotation_from_rpy_deg(rpy_deg: Sequence[float]) -> Matrix3:
    if len(rpy_deg) != 3:
        raise ValueError("vr_to_world_rpy_deg must contain three values")
    roll, pitch, yaw = (math.radians(float(value)) for value in rpy_deg)
    cx, sx = math.cos(roll), math.sin(roll)
    cy, sy = math.cos(pitch), math.sin(pitch)
    cz, sz = math.cos(yaw), math.sin(yaw)
    rx = ((1.0, 0.0, 0.0), (0.0, cx, -sx), (0.0, sx, cx))
    ry = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))
    rz = ((cz, -sz, 0.0), (sz, cz, 0.0), (0.0, 0.0, 1.0))
    return _m_mul(_m_mul(rz, ry), rx)


def _pose_to_matrix(pose: RobotPose) -> tuple[Matrix3, Vector3]:
    return _quat_to_matrix(pose.orientation.as_tuple()), pose.position.as_tuple()


def _matrix_pose(matrix: Matrix3, position: Vector3) -> RobotPose:
    quaternion = _matrix_to_quat(matrix)
    return RobotPose(ControllerPose(*position), ControllerQuaternion(*quaternion))


@dataclass(frozen=True)
class IncrementalPoseMapperConfig:
    """Single-arm VR mapping and safety parameters."""

    vr_to_world_rpy_deg: tuple[float, float, float] = (90.0, 0.0, -90.0)
    translation_scale: float = 0.8
    gripper_closed_position: float = 0.0
    gripper_open_position: float = 0.85
    gripper_open_snap_trigger: float = 0.05
    gripper_close_snap_trigger: float = 0.50
    gripper_command_min_interval_s: float = 0.10
    gripper_command_immediate_delta: float = 0.25
    position_smoothing_tau_s: float = 0.012
    rotation_smoothing_tau_s: float = 0.018
    position_step_limit_m: float = 0.025
    rotation_step_limit_rad: float = math.radians(5.0)
    step_limit_min_gap_s: float = 0.06
    step_limit_recovery_s: float = 0.06
    grip_release_debounce_s: float = 0.20

    def __post_init__(self) -> None:
        if self.translation_scale <= 0.0:
            raise ValueError("translation_scale must be positive")
        if not 0.0 <= self.gripper_open_snap_trigger <= self.gripper_close_snap_trigger <= 1.0:
            raise ValueError("gripper snap triggers must satisfy 0 <= open <= close <= 1")
        if self.gripper_open_position < self.gripper_closed_position:
            raise ValueError("gripper_open_position must be >= gripper_closed_position")
        for field in (
            "gripper_command_min_interval_s",
            "gripper_command_immediate_delta",
            "position_smoothing_tau_s",
            "rotation_smoothing_tau_s",
            "position_step_limit_m",
            "rotation_step_limit_rad",
            "step_limit_min_gap_s",
            "step_limit_recovery_s",
            "grip_release_debounce_s",
        ):
            if float(getattr(self, field)) < 0.0:
                raise ValueError(f"{field} must be non-negative")


class IncrementalPoseMapper:
    """Map a held VR controller to a robot-relative pose target.

    The first grip frame anchors the controller to the measured robot pose.
    Subsequent frames only apply controller deltas, which prevents a Quest
    origin jump from teleporting the arm.  Releasing grip (after debounce) or
    a stale input resets the anchor and stops publishing pose targets.
    """

    def __init__(self, config: IncrementalPoseMapperConfig | None = None) -> None:
        self.config = config or IncrementalPoseMapperConfig()
        self._basis = _rotation_from_rpy_deg(self.config.vr_to_world_rpy_deg)
        self.reset()

    def reset(self) -> None:
        self._tracking_active = False
        self._reference_position: Optional[Vector3] = None
        self._reference_rotation: Optional[Matrix3] = None
        self._anchor_pose: Optional[RobotPose] = None
        self._controller_to_ee: Optional[Matrix3] = None
        self._filtered_position: Optional[Vector3] = None
        self._filtered_orientation: Optional[Quaternion] = None
        self._filtered_time: Optional[float] = None
        self._step_limit_until: Optional[float] = None
        self._grip_released_time: Optional[float] = None
        self._last_gripper_position: Optional[float] = None
        self._last_gripper_command_time: Optional[float] = None

    @property
    def tracking_active(self) -> bool:
        return self._tracking_active

    @staticmethod
    def map_trigger_to_gripper_position(trigger: float, config: IncrementalPoseMapperConfig) -> float:
        trigger = max(0.0, min(1.0, _finite(trigger, "trigger")))
        if trigger <= config.gripper_open_snap_trigger:
            return config.gripper_open_position
        if trigger >= config.gripper_close_snap_trigger:
            return config.gripper_closed_position
        alpha = (trigger - config.gripper_open_snap_trigger) / (
            config.gripper_close_snap_trigger - config.gripper_open_snap_trigger
        )
        return config.gripper_open_position + (
            config.gripper_closed_position - config.gripper_open_position
        ) * alpha

    def needs_robot_anchor(self, sample: ControllerSample) -> bool:
        return sample.present and sample.grip_active and not self._tracking_active

    def update(
        self,
        sample: ControllerSample,
        current_robot_pose: Optional[RobotPose],
        *,
        now: Optional[float] = None,
    ) -> PoseCommand:
        now = time.monotonic() if now is None else _finite(now, "now")
        command = PoseCommand()
        if not sample.present:
            self.reset()
            return command

        desired_gripper = self.map_trigger_to_gripper_position(sample.trigger, self.config)
        previous = self._last_gripper_position
        delta = abs(desired_gripper - previous) if previous is not None else math.inf
        endpoint = sample.trigger <= self.config.gripper_open_snap_trigger or sample.trigger >= self.config.gripper_close_snap_trigger
        immediate_close = sample.trigger >= self.config.gripper_close_snap_trigger
        publish_gripper = previous is None or delta >= 0.02 or (endpoint and delta > 1.0e-6)
        if (
            publish_gripper
            and previous is not None
            and self._last_gripper_command_time is not None
            and delta < self.config.gripper_command_immediate_delta
            and not immediate_close
            and self.config.gripper_command_min_interval_s > 0.0
            and now - self._last_gripper_command_time < self.config.gripper_command_min_interval_s
        ):
            publish_gripper = False
        if publish_gripper:
            self._last_gripper_position = desired_gripper
            self._last_gripper_command_time = now
            command = PoseCommand(
                publish_gripper=True,
                gripper_position=desired_gripper,
            )

        if not sample.grip_active:
            if not self._tracking_active:
                self._grip_released_time = None
                return command
            if self._grip_released_time is None:
                self._grip_released_time = now
            if now - self._grip_released_time >= self.config.grip_release_debounce_s:
                self._tracking_active = False
                self._grip_released_time = None
            return command
        self._grip_released_time = None

        controller_rotation = _quat_to_matrix(sample.orientation.as_tuple())
        controller_position = sample.position.as_tuple()
        if not self._tracking_active:
            if current_robot_pose is None:
                return command
            anchor_rotation, anchor_position = _pose_to_matrix(current_robot_pose)
            self._tracking_active = True
            self._reference_position = controller_position
            self._reference_rotation = controller_rotation
            self._anchor_pose = current_robot_pose
            self._controller_to_ee = _m_mul(
                _m_transpose(anchor_rotation),
                _m_mul(self._basis, controller_rotation),
            )
            self._filtered_position = anchor_position
            self._filtered_orientation = _matrix_to_quat(anchor_rotation)
            self._filtered_time = now
            self._step_limit_until = None
            return PoseCommand(
                publish_pose=True,
                position=current_robot_pose.position,
                orientation=current_robot_pose.orientation,
                publish_gripper=command.publish_gripper,
                gripper_position=command.gripper_position,
            )

        assert self._reference_position is not None
        assert self._reference_rotation is not None
        assert self._anchor_pose is not None
        assert self._controller_to_ee is not None
        delta_world = _m_vec(
            self._basis,
            _v_scale(_v_sub(controller_position, self._reference_position), self.config.translation_scale),
        )
        anchor_rotation, anchor_position = _pose_to_matrix(self._anchor_pose)
        relative_controller = _m_mul(_m_transpose(self._reference_rotation), controller_rotation)
        relative_ee = _m_mul(
            _m_mul(self._controller_to_ee, relative_controller),
            _m_transpose(self._controller_to_ee),
        )
        target_rotation = _m_mul(anchor_rotation, relative_ee)
        raw_position = _v_add(anchor_position, delta_world)
        raw_orientation = _matrix_to_quat(target_rotation)
        position, orientation = self._smooth(raw_position, raw_orientation, now)
        target = _matrix_pose(_quat_to_matrix(orientation), position)
        return PoseCommand(
            publish_pose=True,
            position=target.position,
            orientation=target.orientation,
            publish_gripper=command.publish_gripper,
            gripper_position=command.gripper_position,
        )

    def _smooth(self, raw_position: Vector3, raw_orientation: Quaternion, now: float) -> tuple[Vector3, Quaternion]:
        if self._filtered_position is None or self._filtered_orientation is None or self._filtered_time is None:
            self._filtered_position = raw_position
            self._filtered_orientation = raw_orientation
            self._filtered_time = now
            return raw_position, raw_orientation
        dt = max(0.0, now - self._filtered_time)
        alpha_position = 1.0 if self.config.position_smoothing_tau_s <= 0.0 else dt / (self.config.position_smoothing_tau_s + dt)
        alpha_rotation = 1.0 if self.config.rotation_smoothing_tau_s <= 0.0 else dt / (self.config.rotation_smoothing_tau_s + dt)
        previous_position = self._filtered_position
        previous_orientation = self._filtered_orientation
        position = _v_add(previous_position, _v_scale(_v_sub(raw_position, previous_position), alpha_position))
        orientation = _quat_slerp(previous_orientation, raw_orientation, alpha_rotation)
        if self.config.step_limit_min_gap_s > 0.0 and dt >= self.config.step_limit_min_gap_s:
            self._step_limit_until = now + max(self.config.step_limit_recovery_s, dt)
        if self._step_limit_until is not None and self._step_limit_until <= now:
            self._step_limit_until = None
        if self._step_limit_until is not None:
            if self.config.position_step_limit_m > 0.0:
                delta = _v_sub(position, previous_position)
                distance = _v_norm(delta)
                if distance > self.config.position_step_limit_m:
                    position = _v_add(previous_position, _v_scale(delta, self.config.position_step_limit_m / distance))
            if self.config.rotation_step_limit_rad > 0.0:
                dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(previous_orientation, orientation))))
                angle = 2.0 * math.acos(abs(dot))
                if angle > self.config.rotation_step_limit_rad:
                    orientation = _quat_slerp(
                        previous_orientation,
                        orientation,
                        self.config.rotation_step_limit_rad / angle,
                    )
        self._filtered_position = position
        self._filtered_orientation = orientation
        self._filtered_time = now
        return position, orientation


def websocket_accept_value(key: str) -> str:
    """Return the RFC 6455 ``Sec-WebSocket-Accept`` value."""

    magic = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    return base64.b64encode(hashlib.sha1((key + magic).encode("ascii")).digest()).decode("ascii")
