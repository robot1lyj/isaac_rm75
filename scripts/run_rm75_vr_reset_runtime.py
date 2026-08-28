#!/usr/bin/env python3
"""Run the RM75 Isaac Lab environment as the sole VR collection writer.

It owns stage load, simulation play, fixed work-ready reset, synchronous 60 Hz
VR control, and the 20 Hz RecorderManager boundary.  The normal
Mink/trajectory control stack must not run at the same time.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sys
from threading import Lock, Thread
import time
import traceback


_ROS2_LIB = "/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/lib/"
_ROS2_PYTHON = "/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/rclpy"
os.environ.setdefault("ROS_DISTRO", "jazzy")
os.environ.setdefault("RMW_IMPLEMENTATION", "rmw_fastrtps_cpp")
os.environ.setdefault("ROS_LOCALHOST_ONLY", "1")
_environment_changed = False
_ld_library_path = os.environ.get("LD_LIBRARY_PATH", "")
if _ROS2_LIB not in _ld_library_path.split(":"):
    os.environ["LD_LIBRARY_PATH"] = (
        f"{_ROS2_LIB}:{_ld_library_path}" if _ld_library_path else _ROS2_LIB
    )
    _environment_changed = True
_python_path = os.environ.get("PYTHONPATH", "")
if _ROS2_PYTHON not in _python_path.split(":"):
    os.environ["PYTHONPATH"] = (
        f"{_ROS2_PYTHON}:{_python_path}" if _python_path else _ROS2_PYTHON
    )
    _environment_changed = True
if _environment_changed and os.environ.get("RM75_VR_RESET_REEXEC") != "1":
    os.environ["RM75_VR_RESET_REEXEC"] = "1"
    os.execv(sys.executable, [sys.executable, *sys.argv])

from isaacsim import SimulationApp


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"
DEFAULT_SCENE = (
    ROOT / "outputs/gui_assembly/RM75_scout_curling_scene_v003.usd"
)
FIXED_SEED = 20260826
VR_CONTROL_HZ = 60
STEP_PERIOD_S = 1.0 / VR_CONTROL_HZ
INPUT_TIMEOUT_S = 0.25
MAX_POSITION_ACTION_M = 0.08
MAX_ROTATION_ACTION_RAD = 0.30
MIN_EEF_Z_BASE_M = -0.055
VR_SERVO_MAX_LEAD_M = 0.08
VR_SERVO_MAX_ROTATION_LEAD_RAD = 0.30
STATUS_PERIOD_S = 0.20
IDLE_HOLD_STEPS = 10 * VR_CONTROL_HZ
NO_AUTO_RESET_STEPS = 35 * VR_CONTROL_HZ
RESET_SETTLE_STEPS = VR_CONTROL_HZ
IDLE_EEF_DRIFT_LIMIT_M = 5.0e-4
IDLE_JOINT_DRIFT_LIMIT_RAD = 2.0e-3
RESET_ERROR_LIMITS = {
    "eef_pos": 1.0e-5,
    "handle_pose": 1.0e-5,
    "joint_pos": 5.0e-4,
}
FORBIDDEN_WRITER_TOPICS = (
    "/rm75/joint_target",
    "/rm75/joint_target_merged",
    "/rm75_joint_trajectory_controller/joint_trajectory",
    "/joint_command",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=DEFAULT_SCENE)
    parser.add_argument("--mode", choices=("local", "headless"), default="local")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument(
        "--auto-reset-count",
        type=int,
        default=0,
        help="publish this many synthetic ROS B events, audit reset, then exit",
    )
    parser.add_argument(
        "--auto-record-steps",
        type=int,
        default=0,
        help="record this many synthetic 60 Hz steps, test A/B, then exit",
    )
    parser.add_argument(
        "--dataset-file",
        type=Path,
        default=None,
        help="new state-only HDF5 file; defaults to outputs/datasets/<timestamp>.hdf5",
    )
    args = parser.parse_args()
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if (
        args.width < 1
        or args.height < 1
        or args.auto_reset_count < 0
        or args.auto_record_steps < 0
    ):
        parser.error("dimensions and automatic gate counts must be non-negative")
    if args.auto_reset_count and args.auto_record_steps:
        parser.error("--auto-reset-count and --auto-record-steps are mutually exclusive")
    if (args.auto_reset_count or args.auto_record_steps) and args.mode != "headless":
        parser.error("automatic gates require --mode headless")
    return args


ARGS = parse_args()
RECORDER_ENABLED = ARGS.auto_reset_count == 0
if RECORDER_ENABLED:
    DATASET_PATH = ARGS.dataset_file or (
        ROOT
        / "outputs/datasets"
        / f"rm75_curling_state_{datetime.now().strftime('%Y%m%dT%H%M%S')}.hdf5"
    )
    DATASET_PATH = DATASET_PATH.resolve()
else:
    DATASET_PATH = None
os.environ["RM75_CURLING_SCENE_USD"] = str(ARGS.scene.resolve())
APP = SimulationApp(
    {
        "headless": ARGS.mode == "headless",
        "disable_viewport_updates": ARGS.mode == "headless",
        # Kit 5.1 can crash in delayed GUI callbacks during a slow shutdown.
        # The outer failure guard below preserves traceback/non-zero failures.
        "fast_shutdown": True,
        "width": ARGS.width,
        "height": ARGS.height,
    }
)


@dataclass(frozen=True)
class InputSnapshot:
    target_position: tuple[float, float, float] | None
    target_quaternion_xyzw: tuple[float, float, float, float] | None
    target_stamp: float | None
    grip_active: bool
    grip_sequence: int
    grip_stamp: float | None
    gripper_position: float
    gripper_sequence: int


class ResetAudit:
    def __init__(self) -> None:
        self.reference = None
        self.max_error = {"eef_pos": 0.0, "handle_pose": 0.0, "joint_pos": 0.0}
        self.count = 0

    def check(self, observation, robot, torch, *, strict: bool) -> dict[str, float]:
        current = {
            "eef_pos": observation["policy"]["eef_pos"].detach().clone(),
            "handle_pose": observation["datagen_info"]["curling_handle_pose"].detach().clone(),
            "joint_pos": robot.data.joint_pos.detach().clone(),
        }
        violations = {}
        if self.reference is None:
            self.reference = current
        else:
            for name, value in current.items():
                error = float(torch.max(torch.abs(value - self.reference[name])))
                self.max_error[name] = max(self.max_error[name], error)
                if error > RESET_ERROR_LIMITS[name]:
                    violations[name] = error
                    if strict:
                        raise RuntimeError(
                            f"fixed reset drifted: {name} error={error:.9g} "
                            f"limit={RESET_ERROR_LIMITS[name]:.9g}"
                        )
        self.count += 1
        return violations


def _normalize_xyzw(values: tuple[float, float, float, float]):
    norm = math.sqrt(sum(value * value for value in values))
    if not math.isfinite(norm) or norm < 1.0e-9:
        return None
    return tuple(value / norm for value in values)


def _clamp_vector(vector, limit, torch):
    norm = torch.linalg.vector_norm(vector, dim=-1, keepdim=True)
    factor = torch.clamp(limit / torch.clamp(norm, min=1.0e-12), max=1.0)
    return vector * factor


def main() -> int:
    if str(PACKAGE_ROOT) not in sys.path:
        sys.path.insert(0, str(PACKAGE_ROOT))

    import gymnasium as gym
    import torch
    from isaacsim.core.utils.extensions import enable_extension

    if not enable_extension("isaacsim.ros2.bridge"):
        raise RuntimeError("isaacsim.ros2.bridge could not be enabled")
    for _ in range(10):
        APP.update()

    import rclpy
    from geometry_msgs.msg import PoseStamped
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.node import Node
    from std_msgs.msg import Bool, Float64, String, UInt8

    from rm75_curling_mimic import (
        CollectionEvent,
        CollectionState,
        CollectionStateMachine,
        CONTRACT,
        GripRearmGate,
        IncrementalPoseServo,
        OperatorEventLatch,
        rotate_pose_action,
        target_pose_to_action,
    )
    import rm75_curling_mimic.tasks  # noqa: F401
    from rm75_curling_mimic.recorder import (
        Rm75CollectionRecorder,
        make_state_recorder_cfg,
    )
    from rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg import (
        Rm75CurlingHandleGraspMimicEnvCfg,
    )

    event_latch = OperatorEventLatch()

    class VrResetBridge(Node):
        def __init__(self) -> None:
            super().__init__("rm75_vr_reset_runtime")
            self._lock = Lock()
            self._target_position = None
            self._target_quaternion = None
            self._target_stamp = None
            self._grip_active = False
            self._grip_sequence = 0
            self._grip_stamp = None
            self._gripper_position = 0.85
            self._gripper_sequence = 0
            self.create_subscription(
                PoseStamped, "/isaac_vr/right_mapper_pose", self._on_target, 10
            )
            self.create_subscription(
                Bool, "/isaac_vr/right_grip_active", self._on_grip, 10
            )
            self.create_subscription(
                Float64,
                "/isaac_vr/right_gripper_position",
                self._on_gripper,
                10,
            )
            self.create_subscription(
                UInt8,
                "/isaac_vr/collection/commit_success",
                lambda message: event_latch.push_commit(message.data),
                10,
            )
            self.create_subscription(
                UInt8,
                "/isaac_vr/collection/abort",
                lambda message: event_latch.push_abort(message.data),
                10,
            )
            self.ee_pose_pub = self.create_publisher(PoseStamped, "/rm75/ee_pose", 10)
            self.status_pub = self.create_publisher(
                String, "/rm75/collection/status", 10
            )
            self.test_abort_pub = self.create_publisher(
                UInt8, "/isaac_vr/collection/abort", 10
            )
            self.test_commit_pub = self.create_publisher(
                UInt8, "/isaac_vr/collection/commit_success", 10
            )
            self.test_grip_pub = self.create_publisher(
                Bool, "/isaac_vr/right_grip_active", 10
            )

        def _on_target(self, message: PoseStamped) -> None:
            if message.header.frame_id not in ("", CONTRACT.action_frame):
                self.get_logger().warning(
                    f"ignoring mapped pose frame={message.header.frame_id!r}"
                )
                return
            position = (
                float(message.pose.position.x),
                float(message.pose.position.y),
                float(message.pose.position.z),
            )
            quaternion = _normalize_xyzw(
                (
                    float(message.pose.orientation.x),
                    float(message.pose.orientation.y),
                    float(message.pose.orientation.z),
                    float(message.pose.orientation.w),
                )
            )
            if quaternion is None or not all(math.isfinite(value) for value in position):
                self.get_logger().warning("ignoring non-finite mapped pose")
                return
            with self._lock:
                self._target_position = position
                self._target_quaternion = quaternion
                self._target_stamp = time.monotonic()

        def _on_grip(self, message: Bool) -> None:
            with self._lock:
                self._grip_active = bool(message.data)
                self._grip_sequence += 1
                self._grip_stamp = time.monotonic()

        def _on_gripper(self, message: Float64) -> None:
            value = float(message.data)
            if math.isfinite(value):
                with self._lock:
                    self._gripper_position = min(0.85, max(0.0, value))
                    self._gripper_sequence += 1

        def snapshot(self) -> InputSnapshot:
            with self._lock:
                return InputSnapshot(
                    target_position=self._target_position,
                    target_quaternion_xyzw=self._target_quaternion,
                    target_stamp=self._target_stamp,
                    grip_active=self._grip_active,
                    grip_sequence=self._grip_sequence,
                    grip_stamp=self._grip_stamp,
                    gripper_position=self._gripper_position,
                    gripper_sequence=self._gripper_sequence,
                )

        def publish_eef(self, observation) -> None:
            position = observation["policy"]["eef_pos"][0].tolist()
            quaternion_wxyz = observation["policy"]["eef_quat"][0].tolist()
            message = PoseStamped()
            message.header.stamp = self.get_clock().now().to_msg()
            message.header.frame_id = CONTRACT.action_frame
            message.pose.position.x = float(position[0])
            message.pose.position.y = float(position[1])
            message.pose.position.z = float(position[2])
            message.pose.orientation.w = float(quaternion_wxyz[0])
            message.pose.orientation.x = float(quaternion_wxyz[1])
            message.pose.orientation.y = float(quaternion_wxyz[2])
            message.pose.orientation.z = float(quaternion_wxyz[3])
            self.ee_pose_pub.publish(message)

        def publish_status(self, payload: dict) -> None:
            message = String()
            message.data = json.dumps(payload, sort_keys=True)
            self.status_pub.publish(message)

    def forbidden_writers(node: Node) -> dict[str, list[str]]:
        found = {}
        for topic in FORBIDDEN_WRITER_TOPICS:
            publishers = node.get_publishers_info_by_topic(topic)
            names = sorted(
                {f"{item.node_namespace}/{item.node_name}" for item in publishers}
            )
            if names:
                found[topic] = names
        return found

    def target_matrix(snapshot: InputSnapshot):
        x, y, z, w = snapshot.target_quaternion_xyzw
        quaternion_wxyz = torch.tensor(
            [[w, x, y, z]], dtype=torch.float32, device=env.device
        )
        from isaaclab.utils.math import matrix_from_quat

        matrix = torch.eye(4, dtype=torch.float32, device=env.device).unsqueeze(0)
        matrix[:, :3, :3] = matrix_from_quat(quaternion_wxyz)
        matrix[0, :3, 3] = torch.tensor(
            snapshot.target_position, dtype=torch.float32, device=env.device
        )
        return matrix

    def pose_target_action(target_pose, gripper_action):
        """Track one latched pose instead of following the gravity-shifted pose."""

        current = env.get_robot_eef_pose(CONTRACT.eef_name)
        command = target_pose_to_action(current, target_pose, gripper_action)
        from isaaclab.utils.math import matrix_from_quat

        root_rotation_w = matrix_from_quat(robot.data.root_quat_w)
        command = rotate_pose_action(
            command, root_rotation_w.transpose(-1, -2)
        )
        command[:, :3] = _clamp_vector(
            command[:, :3], MAX_POSITION_ACTION_M, torch
        )
        command[:, 3:6] = _clamp_vector(
            command[:, 3:6], MAX_ROTATION_ACTION_RAD, torch
        )
        return command

    def live_action(
        snapshot: InputSnapshot,
        motion_allowed: bool,
        gate,
        gripper_barrier: int,
        hold_target,
        servo,
        motion_was_allowed: bool,
    ):
        gripper_action = torch.ones((1, 1), device=env.device)
        if gate.armed and snapshot.gripper_sequence > gripper_barrier:
            gripper_action[:, 0] = (
                1.0 if snapshot.gripper_position > 0.425 else -1.0
            )
        target_fresh = (
            snapshot.target_stamp is not None
            and time.monotonic() - snapshot.target_stamp <= INPUT_TIMEOUT_S
        )
        if (
            motion_allowed
            and target_fresh
            and snapshot.target_position is not None
            and snapshot.target_quaternion_xyzw is not None
        ):
            input_pose = target_matrix(snapshot)
            current_pose = env.get_robot_eef_pose(CONTRACT.eef_name)
            if not motion_was_allowed or not servo.initialized:
                hold_target = servo.reanchor(input_pose, current_pose)
            else:
                hold_target = servo.update(input_pose, current_pose)
            # This is a task-floor guard, not a Cartesian work sphere.  The
            # handle remains reachable, while a long held Grip cannot command
            # the finger links through the ice plane indefinitely.
            hold_target[:, 2, 3].clamp_(min=MIN_EEF_Z_BASE_M)
        return pose_target_action(hold_target, gripper_action), hold_target

    if not rclpy.ok():
        rclpy.init(args=None)
    bridge = VrResetBridge()
    executor = SingleThreadedExecutor()
    executor.add_node(bridge)
    spin_thread = Thread(target=executor.spin, name="rm75-vr-reset-ros", daemon=True)
    spin_thread.start()

    cfg = Rm75CurlingHandleGraspMimicEnvCfg()
    cfg.scene.num_envs = 1
    cfg.sim.device = "cuda:0"
    # The task dataset remains 20 Hz, while live VR execution runs at the
    # 60 Hz physics rate. RecorderManager will retain every third step later.
    cfg.decimation = 1
    cfg.sim.render_interval = 4
    cfg.actions.arm_action.controller.ik_params = {"lambda_val": 0.05}
    cfg.actions.arm_action.posture_velocity_gain_s = 0.4
    cfg.actions.arm_action.posture_max_velocity_radps = 0.36
    cfg.actions.arm_action.posture_damping = 0.05
    cfg.actions.arm_action.position_damping = 0.02
    cfg.actions.arm_action.rotation_damping = 0.08
    cfg.actions.arm_action.position_error_gain_s = 6.0
    cfg.actions.arm_action.rotation_error_gain_s = 4.0
    cfg.actions.arm_action.max_linear_velocity_mps = 0.50
    cfg.actions.arm_action.max_angular_velocity_radps = 1.6
    cfg.actions.arm_action.rotation_priority_position_error_m = 0.08
    cfg.actions.arm_action.minimum_rotation_priority = 0.35
    cfg.actions.arm_action.joint_reference_max_tracking_error_rad = (
        0.018,
        0.018,
        0.014,
        0.014,
        0.0055,
        0.0055,
        0.0055,
    )
    cfg.actions.arm_action.control_dt_s = STEP_PERIOD_S
    cfg.actions.arm_action.joint_velocity_target_max_radps = (
        1.5,
        1.5,
        1.5,
        1.5,
        1.5,
        1.5,
        1.5,
    )
    cfg.actions.arm_action.joint_limit_margin_rad = 0.15
    cfg.actions.arm_action.joint_limit_avoidance_influence_rad = 0.20
    cfg.actions.arm_action.joint_limit_avoidance_max_velocity_radps = 0.12
    # Manual teleoperation has no automatic episode boundary. Only the
    # operator B event resets this reset-only runtime; transport loss holds.
    cfg.terminations.time_out = None
    cfg.terminations.stone_below_ground = None
    cfg.viewer.eye = (1.25, 1.10, 0.95)
    cfg.viewer.lookat = (0.42, 0.0, 0.28)
    cfg.viewer.resolution = (ARGS.width, ARGS.height)
    cfg.env_name = CONTRACT.env_id
    if RECORDER_ENABLED:
        cfg.recorders = make_state_recorder_cfg(DATASET_PATH)
    env = gym.make(CONTRACT.env_id, cfg=cfg, render_mode="human").unwrapped
    recorder = None
    if RECORDER_ENABLED:
        if VR_CONTROL_HZ % CONTRACT.action_hz:
            raise RuntimeError("VR control rate must be divisible by dataset action rate")
        recorder = Rm75CollectionRecorder(
            env,
            DATASET_PATH,
            seed=FIXED_SEED,
            stride=VR_CONTROL_HZ // CONTRACT.action_hz,
        )
    machine = CollectionStateMachine()
    gate = GripRearmGate()
    servo = IncrementalPoseServo(
        max_lead_m=VR_SERVO_MAX_LEAD_M,
        max_rotation_lead_rad=VR_SERVO_MAX_ROTATION_LEAD_RAD,
    )
    audit = ResetAudit()
    robot = env.scene["robot"]
    stone = env.scene["stone"]
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    articulation_path = "/World/envs/env_0/Task/RM75Mount/RM75"
    self_collision_values = []
    for prim in stage.Traverse():
        if not prim.GetPath().pathString.startswith(articulation_path):
            continue
        if prim.HasAttribute("physxArticulation:enabledSelfCollisions"):
            value = prim.GetAttribute(
                "physxArticulation:enabledSelfCollisions"
            ).Get()
            if value is not None:
                self_collision_values.append(bool(value))
    self_collisions_enabled = any(self_collision_values)
    reset_count = 0
    gripper_barrier = 0
    observation = None
    hold_target = None
    motion_was_allowed = False

    def perform_reset() -> None:
        nonlocal observation, reset_count, gripper_barrier, hold_target
        nonlocal motion_was_allowed
        if recorder is not None:
            recorder.prepare_reset()
        observation, _ = env.reset(seed=FIXED_SEED)
        servo.clear()
        motion_was_allowed = False
        hold_target = env.get_robot_eef_pose(CONTRACT.eef_name).detach().clone()
        open_gripper = torch.ones((1, 1), device=env.device)
        for _ in range(RESET_SETTLE_STEPS):
            observation, _, _, _, _ = env.step(
                pose_target_action(hold_target, open_gripper)
            )
        env.episode_length_buf.zero_()
        reset_violations = audit.check(
            observation,
            robot,
            torch,
            strict=ARGS.auto_reset_count > 0,
        )
        if reset_violations:
            print(
                "RM75_VR_RESET_AUDIT_WARNING "
                f"nonfatal=true errors={json.dumps(reset_violations, sort_keys=True)}",
                flush=True,
            )
        reset_count += 1
        event_latch.clear_pending()
        reset_snapshot = bridge.snapshot()
        gate.reset(last_sequence=reset_snapshot.grip_sequence)
        gripper_barrier = reset_snapshot.gripper_sequence
        machine.dispatch(CollectionEvent.RESET_COMPLETE)
        bridge.publish_eef(observation)
        print(
            "RM75_VR_RESET_COMPLETE "
            f"index={reset_count} state={machine.state.value} "
            f"grip_barrier={gate.barrier_sequence}",
            flush=True,
        )

    def wait_for_grip_sequence(previous: int, timeout_s: float = 2.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            snapshot = bridge.snapshot()
            if snapshot.grip_sequence > previous:
                return snapshot
            time.sleep(0.005)
        raise TimeoutError("synthetic Grip event was not received")

    def wait_for_operator_event(timeout_s: float = 2.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            pending = event_latch.pop()
            if pending is not None:
                return pending
            time.sleep(0.005)
        raise TimeoutError("synthetic operator event was not received")

    def set_recording_for_transition(transition) -> None:
        if recorder is None:
            return
        if transition.event is CollectionEvent.START:
            recorder.begin()
        elif transition.event is CollectionEvent.STOP:
            recorder.pause()

    def finalize_success():
        if recorder is None:
            raise RuntimeError("success export requested without RecorderManager")
        if machine.state is CollectionState.SAVE_ERROR:
            machine.dispatch(CollectionEvent.RETRY_EXPORT)
        else:
            machine.dispatch(CollectionEvent.COMMIT_SUCCESS)
        try:
            result = recorder.export_success()
        except Exception as exc:
            machine.dispatch(CollectionEvent.EXPORT_FAILED)
            print(
                "RM75_COLLECTION_EXPORT_FAILED "
                f"state={machine.state.value} error={type(exc).__name__}:{exc}",
                flush=True,
            )
            return None
        machine.dispatch(CollectionEvent.EXPORT_COMPLETE)
        print(
            "RM75_COLLECTION_EXPORT_OK "
            f"demo={result.episode.demo_name} "
            f"samples={result.episode.data.num_samples} "
            f"dataset={result.dataset_path}",
            flush=True,
        )
        perform_reset()
        return result

    try:
        expected_recorder_terms = 4 if RECORDER_ENABLED else 0
        if len(env.recorder_manager.active_terms) != expected_recorder_terms:
            raise RuntimeError(
                "unexpected RecorderManager terms: "
                f"{env.recorder_manager.active_terms}"
            )
        perform_reset()
        time.sleep(0.25)
        writers = forbidden_writers(bridge)
        if writers:
            raise RuntimeError(f"external articulation writers detected: {writers}")
        if not env.sim.is_playing():
            raise RuntimeError("Isaac Lab did not start the simulation timeline")

        if ARGS.auto_record_steps:
            transition = machine.dispatch(CollectionEvent.START)
            set_recording_for_transition(transition)
            open_gripper = torch.ones((1, 1), device=env.device)
            for _ in range(ARGS.auto_record_steps):
                observation, _, terminated, truncated, _ = env.step(
                    pose_target_action(hold_target, open_gripper)
                )
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError("automatic recorder gate terminated early")
            expected_samples = (
                ARGS.auto_record_steps + VR_CONTROL_HZ // CONTRACT.action_hz - 1
            ) // (VR_CONTROL_HZ // CONTRACT.action_hz)
            if recorder.sampled_steps != expected_samples:
                raise RuntimeError(
                    "20 Hz recorder stride mismatch: "
                    f"expected={expected_samples} actual={recorder.sampled_steps}"
                )

            commit = UInt8()
            commit.data = 1
            bridge.test_commit_pub.publish(commit)
            operator_event = wait_for_operator_event()
            if operator_event.event is not CollectionEvent.COMMIT_SUCCESS:
                raise RuntimeError("synthetic ROS A did not reach collection runtime")
            result = finalize_success()
            if result is None:
                raise RuntimeError("automatic success export failed")

            # A second attempt is deliberately discarded through the real ROS
            # B topic. It must not add another demo to the HDF5 file.
            transition = machine.dispatch(CollectionEvent.START)
            set_recording_for_transition(transition)
            for _ in range(3):
                env.step(pose_target_action(hold_target, open_gripper))
            abort = UInt8()
            abort.data = 1
            bridge.test_abort_pub.publish(abort)
            operator_event = wait_for_operator_event()
            if operator_event.event is not CollectionEvent.ABORT:
                raise RuntimeError("synthetic ROS B did not reach collection runtime")
            machine.dispatch(operator_event.event)
            perform_reset()

            import h5py

            with h5py.File(result.dataset_path, "r") as dataset:
                demo_names = sorted(dataset["data"].keys())
            if demo_names != [result.episode.demo_name]:
                raise RuntimeError(f"B discard changed dataset demos: {demo_names}")
            payload = {
                "control_hz": VR_CONTROL_HZ,
                "dataset_hz": CONTRACT.action_hz,
                "dataset": str(result.dataset_path),
                "demo": result.episode.demo_name,
                "samples": result.episode.data.num_samples,
                "operator_a_export": True,
                "operator_b_discard": True,
                "reopen_validation": True,
            }
            print(
                "RM75_COLLECTION_RUNTIME_OK " + json.dumps(payload, sort_keys=True),
                flush=True,
            )
            return 0

        if ARGS.auto_reset_count:
            idle_eef_reference = env.get_robot_eef_pose(CONTRACT.eef_name).clone()
            idle_joint_reference = robot.data.joint_pos.clone()
            idle_eef_max = 0.0
            idle_joint_max = 0.0
            idle_joint_max_by_index = torch.zeros_like(idle_joint_reference[0])
            open_gripper = torch.ones((1, 1), device=env.device)
            for _ in range(IDLE_HOLD_STEPS):
                observation, _, _, _, _ = env.step(
                    pose_target_action(hold_target, open_gripper)
                )
                idle_eef_max = max(
                    idle_eef_max,
                    float(
                        torch.linalg.vector_norm(
                            env.get_robot_eef_pose(CONTRACT.eef_name)[:, :3, 3]
                            - idle_eef_reference[:, :3, 3],
                            dim=-1,
                        ).max()
                    ),
                )
                idle_joint_max = max(
                    idle_joint_max,
                    float(torch.max(torch.abs(robot.data.joint_pos - idle_joint_reference))),
                )
                idle_joint_max_by_index = torch.maximum(
                    idle_joint_max_by_index,
                    torch.abs(robot.data.joint_pos - idle_joint_reference)[0],
                )
            idle_joint_errors = {
                name: float(error)
                for name, error in zip(robot.joint_names, idle_joint_max_by_index)
            }
            print(
                "RM75_VR_IDLE_HOLD_AUDIT "
                f"steps={IDLE_HOLD_STEPS} eef_max_m={idle_eef_max:.9g} "
                f"joint_max_rad={idle_joint_max:.9g} "
                f"joints={json.dumps(idle_joint_errors, sort_keys=True)}",
                flush=True,
            )
            if idle_eef_max > IDLE_EEF_DRIFT_LIMIT_M:
                raise RuntimeError(
                    f"idle EEF hold drifted: {idle_eef_max:.9g} m"
                )
            if idle_joint_max > IDLE_JOINT_DRIFT_LIMIT_RAD:
                raise RuntimeError(
                    f"idle joint hold drifted: {idle_joint_max:.9g} rad"
                )
            print(
                "RM75_VR_IDLE_HOLD_OK "
                f"steps={IDLE_HOLD_STEPS} eef_max_m={idle_eef_max:.9g} "
                f"joint_max_rad={idle_joint_max:.9g}",
                flush=True,
            )

            # Prove that a retained/pressed Grip cannot move after reset until a
            # newer release and re-press have both crossed the ROS boundary.
            before = bridge.snapshot().grip_sequence
            pressed = Bool()
            pressed.data = True
            bridge.test_grip_pub.publish(pressed)
            snapshot = wait_for_grip_sequence(before)
            if gate.observe(grip_active=True, sequence=snapshot.grip_sequence):
                raise RuntimeError("Grip gate accepted a press before post-reset release")
            released = Bool()
            released.data = False
            bridge.test_grip_pub.publish(released)
            snapshot = wait_for_grip_sequence(snapshot.grip_sequence)
            if gate.observe(grip_active=False, sequence=snapshot.grip_sequence):
                raise RuntimeError("Grip release unexpectedly allowed motion")
            bridge.test_grip_pub.publish(pressed)
            snapshot = wait_for_grip_sequence(snapshot.grip_sequence)
            if not gate.observe(grip_active=True, sequence=snapshot.grip_sequence):
                raise RuntimeError("Grip gate did not re-arm after release and re-press")

            # Prove that the arm can move downward, then hold that lower pose
            # for longer than the task config's former 30 s episode limit.
            machine.dispatch(CollectionEvent.START)
            before_down = env.get_robot_eef_pose(CONTRACT.eef_name).clone()
            downward_target = before_down.detach().clone()
            arm_action_term = env.action_manager.get_term("arm_action")
            downward_command_velocity_max = torch.zeros(
                len(arm_action_term._joint_ids), device=env.device
            )
            downward_measured_velocity_max = torch.zeros_like(
                downward_command_velocity_max
            )
            downward_tracking_error_max = torch.zeros_like(
                downward_command_velocity_max
            )
            for _ in range(10):
                downward_target[:, 2, 3] -= 0.005
                observation, _, terminated, truncated, _ = env.step(
                    pose_target_action(downward_target, open_gripper)
                )
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError("teleop environment terminated during downward audit")
                downward_command_velocity_max = torch.maximum(
                    downward_command_velocity_max,
                    torch.abs(arm_action_term.last_joint_vel_des[0]),
                )
                downward_measured_velocity_max = torch.maximum(
                    downward_measured_velocity_max,
                    torch.abs(
                        robot.data.joint_vel[0, arm_action_term._joint_ids]
                    ),
                )
                downward_tracking_error_max = torch.maximum(
                    downward_tracking_error_max,
                    torch.abs(
                        arm_action_term.last_joint_pos_des[0]
                        - robot.data.joint_pos[
                            0, arm_action_term._joint_ids
                        ]
                    ),
                )
            after_down = env.get_robot_eef_pose(CONTRACT.eef_name).clone()
            downward_motion = float(
                (before_down[:, 2, 3] - after_down[:, 2, 3]).max()
            )
            print(
                "RM75_VR_DOWNWARD_RESPONSE "
                f"steps=10 moved_m={downward_motion:.9g} "
                f"qdot_cmd_max={json.dumps(downward_command_velocity_max.tolist())} "
                f"qdot_actual_max={json.dumps(downward_measured_velocity_max.tolist())} "
                f"qref_error_max={json.dumps(downward_tracking_error_max.tolist())}",
                flush=True,
            )
            if downward_motion < 0.02:
                raise RuntimeError(
                    f"downward EEF audit failed: moved={downward_motion:.9g} m"
                )
            machine.dispatch(CollectionEvent.STOP)
            reset_before_hold = reset_count
            hold_target = after_down.detach().clone()
            for _ in range(20):
                observation, _, terminated, truncated, _ = env.step(
                    pose_target_action(hold_target, open_gripper)
                )
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError("teleop environment terminated while settling")
            lower_pose_reference = env.get_robot_eef_pose(CONTRACT.eef_name).clone()
            settled_downward_motion = float(
                (before_down[:, 2, 3] - lower_pose_reference[:, 2, 3]).max()
            )
            if settled_downward_motion < 0.02:
                raise RuntimeError(
                    "downward EEF pose did not survive settling: "
                    f"moved={settled_downward_motion:.9g} m"
                )
            lower_pose_max_drift = 0.0
            for _ in range(NO_AUTO_RESET_STEPS):
                observation, _, terminated, truncated, _ = env.step(
                    pose_target_action(hold_target, open_gripper)
                )
                if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                    raise RuntimeError("teleop environment has an automatic episode boundary")
                lower_pose_max_drift = max(
                    lower_pose_max_drift,
                    float(
                        torch.linalg.vector_norm(
                            env.get_robot_eef_pose(CONTRACT.eef_name)[:, :3, 3]
                            - lower_pose_reference[:, :3, 3],
                            dim=-1,
                        ).max()
                    ),
                )
            if reset_count != reset_before_hold:
                raise RuntimeError("teleop transport pause caused an automatic reset")
            if lower_pose_max_drift > IDLE_EEF_DRIFT_LIMIT_M:
                raise RuntimeError(
                    f"lower pose hold drifted: {lower_pose_max_drift:.9g} m"
                )
            print(
                "RM75_VR_NO_AUTO_RESET_OK "
                f"simulated_s={NO_AUTO_RESET_STEPS * STEP_PERIOD_S:.1f} "
                f"downward_m={settled_downward_motion:.9g} "
                f"hold_max_m={lower_pose_max_drift:.9g} "
                f"reset_count={reset_count} state={machine.state.value}",
                flush=True,
            )

            for sequence in range(1, ARGS.auto_reset_count + 1):
                move = torch.zeros((1, CONTRACT.action_dim), device=env.device)
                move[:, 0] = 0.01
                move[:, -1] = 1.0
                before_eef = env.get_robot_eef_pose(CONTRACT.eef_name).clone()
                for _ in range(3):
                    observation, _, _, _, _ = env.step(move)
                moved = float(
                    torch.linalg.vector_norm(
                        env.get_robot_eef_pose(CONTRACT.eef_name)[:, :3, 3]
                        - before_eef[:, :3, 3],
                        dim=-1,
                    ).max()
                )
                if moved < 1.0e-5:
                    raise RuntimeError("pre-reset IK action did not move the EEF")
                message = UInt8()
                # Re-use one value deliberately: a Quest/browser reconnect may
                # restart its diagnostic uint8 counter at a previous value.
                message.data = 1
                bridge.test_abort_pub.publish(message)
                deadline = time.monotonic() + 2.0
                operator_event = None
                while time.monotonic() < deadline:
                    operator_event = event_latch.pop()
                    if operator_event is not None:
                        break
                    time.sleep(0.005)
                if operator_event is None or operator_event.event is not CollectionEvent.ABORT:
                    raise RuntimeError("synthetic ROS B event did not reach reset runtime")
                machine.dispatch(operator_event.event)
                perform_reset()

            result = {
                "action_hz": CONTRACT.action_hz,
                "auto_play": env.sim.is_playing(),
                "fixed_seed": FIXED_SEED,
                "grip_rearm_gate": True,
                "automatic_reset": False,
                "downward_motion_m": settled_downward_motion,
                "no_auto_reset_simulated_s": NO_AUTO_RESET_STEPS * STEP_PERIOD_S,
                "idle_hold_steps": IDLE_HOLD_STEPS,
                "idle_hold_max_error": {
                    "eef_m": idle_eef_max,
                    "joint_rad": idle_joint_max,
                },
                "operator_b_resets": ARGS.auto_reset_count,
                "recorder_active_terms": len(env.recorder_manager.active_terms),
                "reset_audits": audit.count,
                "reset_max_error": audit.max_error,
                "scene": str(ARGS.scene),
                "sole_articulation_writer": True,
            }
            print(
                "RM75_VR_RESET_RUNTIME_OK " + json.dumps(result, sort_keys=True),
                flush=True,
            )
            return 0

        print(
            "RM75_VR_RESET_RUNTIME_READY "
            "auto_stage=true auto_play=true control_stack=false "
            f"dataset={DATASET_PATH} Quest=http://172.31.1.196:8080",
            flush=True,
        )
        next_tick = time.monotonic()
        next_writer_check = next_tick
        last_status = 0.0
        control_start = next_tick
        control_steps = 0
        while APP.is_running():
            now = time.monotonic()
            operator_event = event_latch.pop()
            if operator_event is not None:
                if operator_event.event is CollectionEvent.ABORT:
                    machine.dispatch(CollectionEvent.ABORT)
                    perform_reset()
                    next_tick = time.monotonic()
                    continue
                if machine.state in (
                    CollectionState.RECORDING,
                    CollectionState.PAUSED,
                    CollectionState.SAVE_ERROR,
                ):
                    result = finalize_success()
                    if result is not None:
                        next_tick = time.monotonic()
                    continue
                print(
                    "RM75_COLLECTION_COMMIT_IGNORED "
                    f"reason=no_active_episode state={machine.state.value}",
                    flush=True,
                )

            snapshot = bridge.snapshot()
            grip_fresh = (
                snapshot.grip_stamp is not None
                and now - snapshot.grip_stamp <= INPUT_TIMEOUT_S
            )
            motion_allowed = False
            if grip_fresh:
                motion_allowed = gate.observe(
                    grip_active=snapshot.grip_active,
                    sequence=snapshot.grip_sequence,
                )
            if motion_allowed and machine.state in (
                CollectionState.READY,
                CollectionState.PAUSED,
            ):
                transition = machine.dispatch(CollectionEvent.START)
                set_recording_for_transition(transition)
            elif (
                grip_fresh
                and not snapshot.grip_active
                and machine.state is CollectionState.RECORDING
            ):
                transition = machine.dispatch(CollectionEvent.STOP)
                set_recording_for_transition(transition)
            elif not grip_fresh and machine.state is CollectionState.RECORDING:
                transition = machine.dispatch(CollectionEvent.STOP)
                set_recording_for_transition(transition)
                print(
                    "RM75_VR_INPUT_STALE_HOLD state=paused reset=false",
                    flush=True,
                )

            action, hold_target = live_action(
                snapshot,
                motion_allowed,
                gate,
                gripper_barrier,
                hold_target,
                servo,
                motion_was_allowed,
            )
            motion_was_allowed = motion_allowed
            observation, _, terminated, truncated, _ = env.step(action)
            control_steps += 1
            bridge.publish_eef(observation)
            if bool(torch.any(terminated)) or bool(torch.any(truncated)):
                raise RuntimeError(
                    "unexpected termination in no-auto-reset teleoperation runtime"
                )

            if now >= next_writer_check:
                writers = forbidden_writers(bridge)
                if writers:
                    raise RuntimeError(
                        f"external articulation writers appeared during collection: {writers}"
                    )
                next_writer_check = now + 1.0
            if now - last_status >= STATUS_PERIOD_S:
                arm_joint_positions = {
                    name: float(robot.data.joint_pos[0, index])
                    for index, name in enumerate(robot.joint_names)
                    if name.startswith("joint") and name[5:].isdigit()
                }
                arm_action_term = env.action_manager.get_term("arm_action")
                arm_joint_targets = {
                    name: float(arm_action_term.last_joint_pos_des[0, index])
                    for index, name in enumerate(arm_action_term._joint_names)
                }
                arm_joint_velocity_targets = {
                    name: float(arm_action_term.last_joint_vel_des[0, index])
                    for index, name in enumerate(arm_action_term._joint_names)
                }
                arm_joint_efforts = {
                    name: float(robot.data.applied_torque[0, joint_id])
                    for name, joint_id in zip(
                        arm_action_term._joint_names, arm_action_term._joint_ids
                    )
                }
                arm_joint_velocities = {
                    name: float(robot.data.joint_vel[0, index])
                    for index, name in enumerate(robot.joint_names)
                    if name.startswith("joint") and name[5:].isdigit()
                }
                arm_contact = env.scene["arm_contact"]
                finger_contacts = {
                    "left": env.scene["left_finger_contact"],
                    "right": env.scene["right_finger_contact"],
                }
                arm_contact_forces = {
                    name: float(force)
                    for name, force in zip(
                        arm_contact.body_names,
                        torch.linalg.vector_norm(
                            arm_contact.data.net_forces_w[0], dim=-1
                        ),
                    )
                }
                jacobian_singular_values = torch.linalg.svdvals(
                    arm_action_term._compute_frame_jacobian()
                )[0]
                current_eef = env.get_robot_eef_pose(CONTRACT.eef_name)
                target_error_m = float(
                    torch.linalg.vector_norm(
                        hold_target[:, :3, 3]
                        - current_eef[:, :3, 3],
                        dim=-1,
                    ).max()
                )
                rotation_delta = (
                    current_eef[:, :3, :3].transpose(-1, -2)
                    @ hold_target[:, :3, :3]
                )
                rotation_error_rad = float(
                    torch.acos(
                        torch.clamp(
                            (
                                torch.diagonal(
                                    rotation_delta, dim1=-2, dim2=-1
                                ).sum(-1)
                                - 1.0
                            )
                            * 0.5,
                            min=-1.0,
                            max=1.0,
                        )
                    ).max()
                )
                bridge.publish_status(
                    {
                        "state": machine.state.value,
                        "reset_count": reset_count,
                        "grip_armed": gate.armed,
                        "grip_active": snapshot.grip_active if grip_fresh else False,
                        "sole_articulation_writer": True,
                        "recorder_enabled": recorder is not None,
                        "recorder_sampled_steps": recorder.sampled_steps,
                        "dataset_path": str(DATASET_PATH),
                        "automatic_reset": False,
                        "arm_joint_pos_rad": arm_joint_positions,
                        "arm_joint_target_rad": arm_joint_targets,
                        "arm_joint_velocity_target_radps": (
                            arm_joint_velocity_targets
                        ),
                        "arm_joint_effort_nm": arm_joint_efforts,
                        "arm_joint_velocity_radps": arm_joint_velocities,
                        "arm_contact_force_n": arm_contact_forces,
                        "finger_contact_force_n": {
                            side: float(
                                torch.linalg.vector_norm(sensor.data.net_forces_w[0])
                            )
                            for side, sensor in finger_contacts.items()
                        },
                        "stone_position_w_m": [
                            float(value) for value in stone.data.root_pos_w[0]
                        ],
                        "stone_linear_velocity_w_mps": [
                            float(value) for value in stone.data.root_lin_vel_w[0]
                        ],
                        "eef_target_error_m": target_error_m,
                        "eef_rotation_target_error_rad": rotation_error_rad,
                        "eef_position_base_m": [
                            float(value) for value in current_eef[0, :3, 3]
                        ],
                        "eef_target_position_base_m": [
                            float(value) for value in hold_target[0, :3, 3]
                        ],
                        "eef_raw_input_position_base_m": (
                            [float(value) for value in snapshot.target_position]
                            if snapshot.target_position is not None
                            else None
                        ),
                        "eef_target_mode": "incremental_bounded_lead",
                        "arm_control": "velocity_ik_integrated_reference",
                        "eef_floor_guard_z_base_m": MIN_EEF_Z_BASE_M,
                        "servo_max_lead_m": VR_SERVO_MAX_LEAD_M,
                        "servo_max_rotation_lead_rad": (
                            VR_SERVO_MAX_ROTATION_LEAD_RAD
                        ),
                        "servo_lead_clamps": servo.lead_clamp_count,
                        "servo_rotation_lead_clamps": (
                            servo.rotation_lead_clamp_count
                        ),
                        "self_collisions_enabled": self_collisions_enabled,
                        "control_steps": control_steps,
                        "control_effective_hz": control_steps
                        / max(time.monotonic() - control_start, 1.0e-9),
                        "jacobian_min_singular": float(
                            jacobian_singular_values.min()
                        ),
                        "rotation_task_priority": float(
                            arm_action_term.last_rotation_priority[0]
                        ),
                    }
                )
                last_status = now

            next_tick += STEP_PERIOD_S
            sleep_s = next_tick - time.monotonic()
            if sleep_s > 0.0:
                time.sleep(sleep_s)
            else:
                next_tick = time.monotonic()
        return 0
    finally:
        env.close()
        executor.shutdown(timeout_sec=1.0)
        bridge.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
        spin_thread.join(timeout=1.0)


try:
    _exit_code = main()
except BaseException:  # noqa: BLE001 - this is the process-level failure boundary.
    traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    # APP.close() can force a successful fast exit and hide this exception.
    os._exit(1)
if _exit_code:
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(_exit_code)
APP.close()
