#!/usr/bin/env python3
"""Record, inspect, and safely replay accepted Quest VRP1 input frames."""

from __future__ import annotations

import argparse
import base64
import bisect
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import socket
import struct
import time


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = (ROOT / "outputs/vr_signals").resolve()
FORMAT_NAME = "rm75-vrp1-jsonl"
FORMAT_VERSION = 1
PACKET_SIZE = 84
MAGIC = 0x31505256
RIGHT_OFFSET = 48
LEFT_OFFSET = 12


@dataclass(frozen=True)
class RightSample:
    """从单个 VRP1 帧解码得到的右手控制器样本。"""

    client_ts_ms: int
    present: bool
    position: tuple[float, float, float]
    quaternion_xyzw: tuple[float, float, float, float]
    grip_active: bool


def _path_in_outputs(path: Path) -> Path:
    resolved = path.resolve()
    if resolved != OUTPUT_ROOT and OUTPUT_ROOT not in resolved.parents:
        raise ValueError(f"VR signal file must be under {OUTPUT_ROOT}: {resolved}")
    return resolved


def decode_right_sample(payload: bytes) -> RightSample:
    if len(payload) != PACKET_SIZE:
        raise ValueError(f"VRP1 frame must be {PACKET_SIZE} bytes")
    magic, client_ts_ms = struct.unpack_from("<II", payload, 0)
    if magic != MAGIC:
        raise ValueError("VRP1 magic mismatch")
    present = bool(payload[10] & 0x02)
    position = struct.unpack_from("<fff", payload, RIGHT_OFFSET)
    quaternion = struct.unpack_from("<ffff", payload, RIGHT_OFFSET + 12)
    return RightSample(
        client_ts_ms=client_ts_ms,
        present=present,
        position=tuple(float(value) for value in position),
        quaternion_xyzw=tuple(float(value) for value in quaternion),
        grip_active=bool(payload[RIGHT_OFFSET + 32]),
    )


def load_capture(path: Path) -> tuple[dict, list[tuple[int, bytes]]]:
    capture_path = _path_in_outputs(path)
    with capture_path.open("r", encoding="utf-8") as stream:
        try:
            header = json.loads(next(stream))
        except StopIteration as error:
            raise ValueError("empty VR signal capture") from error
        if header.get("format") != FORMAT_NAME or header.get("version") != FORMAT_VERSION:
            raise ValueError("unsupported VR signal capture format")
        frames = []
        for line_number, line in enumerate(stream, start=2):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type", "frame") != "frame":
                continue
            payload = base64.b64decode(record["frame_b64"], validate=True)
            decode_right_sample(payload)
            dt_ns = int(record["dt_ns"])
            if dt_ns < 0 or (frames and dt_ns < frames[-1][0]):
                raise ValueError(f"non-monotonic dt_ns at line {line_number}")
            frames.append((dt_ns, payload))
    if not frames:
        raise ValueError("VR signal capture contains no frames")
    return header, frames


def load_runtime_statuses(path: Path) -> list[tuple[int, dict]]:
    capture_path = _path_in_outputs(path)
    statuses = []
    with capture_path.open("r", encoding="utf-8") as stream:
        next(stream, None)
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") != "runtime_status":
                continue
            status = record.get("status")
            if isinstance(status, dict):
                statuses.append((int(record["dt_ns"]), status))
    return statuses


def load_pose_trace(
    path: Path, record_type: str
) -> list[tuple[int, tuple[float, float, float]]]:
    """Load one monotonic position trace recorded beside the raw VR frames."""

    capture_path = _path_in_outputs(path)
    trace = []
    with capture_path.open("r", encoding="utf-8") as stream:
        next(stream, None)
        for line_number, line in enumerate(stream, start=2):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") != record_type:
                continue
            position = record.get("position")
            if (
                not isinstance(position, list)
                or len(position) != 3
                or not all(isinstance(value, (int, float)) for value in position)
            ):
                raise ValueError(f"invalid {record_type} position at line {line_number}")
            dt_ns = int(record["dt_ns"])
            if dt_ns < 0 or (trace and dt_ns < trace[-1][0]):
                raise ValueError(f"non-monotonic {record_type} dt_ns at line {line_number}")
            value = tuple(float(item) for item in position)
            if not all(math.isfinite(item) for item in value):
                raise ValueError(f"non-finite {record_type} position at line {line_number}")
            trace.append((dt_ns, value))
    return trace


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = round((len(ordered) - 1) * percentile)
    return ordered[index]


def analyze_frames(frames: list[tuple[int, bytes]]) -> dict:
    samples = [(dt_ns, decode_right_sample(payload)) for dt_ns, payload in frames]
    receive_dt_ms = [
        (samples[index][0] - samples[index - 1][0]) / 1.0e6
        for index in range(1, len(samples))
    ]
    client_dt_ms = [
        float((samples[index][1].client_ts_ms - samples[index - 1][1].client_ts_ms) & 0xFFFFFFFF)
        for index in range(1, len(samples))
    ]
    position_steps_mm: dict[str, list[float]] = {"grip": [], "released": []}
    position_speed_mps: dict[str, list[float]] = {"grip": [], "released": []}
    rotation_steps_deg: dict[str, list[float]] = {"grip": [], "released": []}
    for (_, previous), (_, current) in zip(samples, samples[1:]):
        if not previous.present or not current.present:
            continue
        segment = "grip" if previous.grip_active and current.grip_active else "released"
        position_step_m = math.sqrt(
            sum(
                (right - left) ** 2
                for left, right in zip(previous.position, current.position)
            )
        )
        position_steps_mm[segment].append(1000.0 * position_step_m)
        sample_dt_ms = float(
            (current.client_ts_ms - previous.client_ts_ms) & 0xFFFFFFFF
        )
        if sample_dt_ms > 0.0:
            position_speed_mps[segment].append(
                position_step_m / (sample_dt_ms / 1000.0)
            )
        previous_norm = math.sqrt(sum(value * value for value in previous.quaternion_xyzw))
        current_norm = math.sqrt(sum(value * value for value in current.quaternion_xyzw))
        if previous_norm > 1.0e-9 and current_norm > 1.0e-9:
            dot = abs(
                sum(left * right for left, right in zip(previous.quaternion_xyzw, current.quaternion_xyzw))
                / (previous_norm * current_norm)
            )
            rotation_steps_deg[segment].append(
                math.degrees(2.0 * math.acos(min(1.0, max(-1.0, dot))))
            )

    def metrics(values: list[float]) -> dict:
        return {
            "count": len(values),
            "p50": _percentile(values, 0.50),
            "p95": _percentile(values, 0.95),
            "max": max(values) if values else None,
        }

    duration_s = (frames[-1][0] - frames[0][0]) / 1.0e9
    return {
        "frames": len(frames),
        "duration_s": duration_s,
        "effective_hz": (len(frames) - 1) / duration_s if duration_s > 0 else None,
        "receive_interval_ms": metrics(receive_dt_ms),
        "client_interval_ms": metrics(client_dt_ms),
        "receive_gaps_over_30ms": sum(value > 30.0 for value in receive_dt_ms),
        "client_gaps_over_30ms": sum(value > 30.0 for value in client_dt_ms),
        "right_present_frames": sum(sample.present for _, sample in samples),
        "grip_active_frames": sum(sample.grip_active for _, sample in samples),
        "position_step_mm": {
            segment: metrics(values) for segment, values in position_steps_mm.items()
        },
        "position_speed_mps": {
            segment: metrics(values) for segment, values in position_speed_mps.items()
        },
        "rotation_step_deg": {
            segment: metrics(values) for segment, values in rotation_steps_deg.items()
        },
        "starts_with_grip_pressed": samples[0][1].grip_active,
    }


def analyze_runtime_statuses(statuses: list[tuple[int, dict]]) -> dict:
    if not statuses:
        return {"samples": 0}

    def vectors(name: str) -> list[tuple[float, ...]]:
        result = []
        for _, status in statuses:
            value = status.get(name)
            if isinstance(value, list) and value and all(
                isinstance(item, (int, float)) for item in value
            ):
                result.append(tuple(float(item) for item in value))
        return result

    stone_positions = vectors("stone_position_w_m")
    stone_velocities = vectors("stone_linear_velocity_w_mps")
    eef_positions = vectors("eef_position_base_m")
    eef_targets = vectors("eef_target_position_base_m")
    first_position = stone_positions[0] if stone_positions else None
    displacements_mm = (
        [
            1000.0
            * math.sqrt(sum((value - initial) ** 2 for value, initial in zip(position, first_position)))
            for position in stone_positions
        ]
        if first_position is not None
        else []
    )
    speed_mps = [
        math.sqrt(sum(value * value for value in velocity)) for velocity in stone_velocities
    ]
    finger_forces = []
    arm_forces = []
    target_errors = []
    saturated_joint_counts = []
    joint_speed_samples = []
    joint_velocity_target_samples = []
    joint_effort_max = {}
    joint_speed_max = {}
    joint_limit_margin_min = {}
    joint_position_min = {}
    joint_position_max = {}
    jacobian_min_singular = []
    saturated_times_s = []
    singular_min_sample = None
    joint_speed_peak_sample = None
    effort_limits = {
        "joint1": 60.0,
        "joint2": 60.0,
        "joint3": 30.0,
        "joint4": 30.0,
        "joint5": 10.0,
        "joint6": 10.0,
        "joint7": 10.0,
    }
    position_limits = {
        "joint1": (-3.1, 3.1),
        "joint2": (-2.268, 2.268),
        "joint3": (-3.1, 3.1),
        "joint4": (-2.355, 2.355),
        "joint5": (-3.1, 3.1),
        "joint6": (-2.233, 2.233),
        "joint7": (-6.28, 6.28),
    }
    for dt_ns, status in statuses:
        finger = status.get("finger_contact_force_n")
        if isinstance(finger, dict):
            finger_forces.extend(
                float(value) for value in finger.values() if isinstance(value, (int, float))
            )
        arm = status.get("arm_contact_force_n")
        if isinstance(arm, dict):
            arm_forces.extend(
                float(value) for value in arm.values() if isinstance(value, (int, float))
            )
        target_error = status.get("eef_target_error_m")
        if isinstance(target_error, (int, float)):
            target_errors.append(float(target_error))
        efforts = status.get("arm_joint_effort_nm")
        if isinstance(efforts, dict):
            saturated_count = sum(
                    isinstance(efforts.get(name), (int, float))
                    and abs(float(efforts[name])) >= 0.99 * limit
                    for name, limit in effort_limits.items()
                )
            saturated_joint_counts.append(saturated_count)
            if saturated_count:
                saturated_times_s.append(dt_ns / 1.0e9)
            for name, value in efforts.items():
                if isinstance(value, (int, float)):
                    joint_effort_max[name] = max(
                        joint_effort_max.get(name, 0.0), abs(float(value))
                    )
        velocities = status.get("arm_joint_velocity_radps")
        if isinstance(velocities, dict):
            joint_speed_samples.extend(
                abs(float(value))
                for value in velocities.values()
                if isinstance(value, (int, float))
            )
            for name, value in velocities.items():
                if isinstance(value, (int, float)):
                    speed = abs(float(value))
                    joint_speed_max[name] = max(
                        joint_speed_max.get(name, 0.0), speed
                    )
                    if (
                        joint_speed_peak_sample is None
                        or speed > joint_speed_peak_sample[1]
                    ):
                        joint_speed_peak_sample = (dt_ns / 1.0e9, speed, name)
        velocity_targets = status.get("arm_joint_velocity_target_radps")
        if isinstance(velocity_targets, dict):
            joint_velocity_target_samples.extend(
                abs(float(value))
                for value in velocity_targets.values()
                if isinstance(value, (int, float))
            )
        positions = status.get("arm_joint_pos_rad")
        if isinstance(positions, dict):
            for name, value in positions.items():
                if name in position_limits and isinstance(value, (int, float)):
                    joint_position_min[name] = min(
                        joint_position_min.get(name, float("inf")), float(value)
                    )
                    joint_position_max[name] = max(
                        joint_position_max.get(name, -float("inf")), float(value)
                    )
                    lower, upper = position_limits[name]
                    margin = min(float(value) - lower, upper - float(value))
                    joint_limit_margin_min[name] = min(
                        joint_limit_margin_min.get(name, float("inf")), margin
                    )
        singular = status.get("jacobian_min_singular")
        if isinstance(singular, (int, float)):
            singular_value = float(singular)
            jacobian_min_singular.append(singular_value)
            if (
                singular_min_sample is None
                or singular_value < singular_min_sample[1]
            ):
                singular_min_sample = (dt_ns / 1.0e9, singular_value)

    def pose_step_metrics(values: list[tuple[float, ...]]) -> dict:
        steps_mm = [
            1000.0 * math.dist(previous, current)
            for previous, current in zip(values, values[1:])
        ]
        return {
            "p95_mm": _percentile(steps_mm, 0.95),
            "max_mm": max(steps_mm) if steps_mm else None,
        }

    def pose_speed_metrics(name: str) -> dict:
        speeds = []
        for (previous_ns, previous), (current_ns, current) in zip(
            statuses, statuses[1:]
        ):
            previous_value = previous.get(name)
            current_value = current.get(name)
            dt_s = (current_ns - previous_ns) / 1.0e9
            if (
                dt_s <= 0.0
                or not isinstance(previous_value, list)
                or not isinstance(current_value, list)
                or len(previous_value) != 3
                or len(current_value) != 3
            ):
                continue
            speeds.append(
                math.dist(
                    tuple(float(value) for value in previous_value),
                    tuple(float(value) for value in current_value),
                )
                / dt_s
            )
        return {
            "p50_mps": _percentile(speeds, 0.50),
            "p95_mps": _percentile(speeds, 0.95),
            "max_mps": max(speeds) if speeds else None,
        }

    follow_cosines = []
    for (_, previous), (_, current) in zip(statuses, statuses[1:]):
        if not previous.get("grip_active") or not current.get("grip_active"):
            continue
        previous_eef = previous.get("eef_position_base_m")
        current_eef = current.get("eef_position_base_m")
        previous_target = previous.get("eef_target_position_base_m")
        current_target = current.get("eef_target_position_base_m")
        if not all(
            isinstance(value, list) and len(value) == 3
            for value in (
                previous_eef,
                current_eef,
                previous_target,
                current_target,
            )
        ):
            continue
        actual_delta = tuple(
            float(b) - float(a) for a, b in zip(previous_eef, current_eef)
        )
        target_delta = tuple(
            float(b) - float(a)
            for a, b in zip(previous_target, current_target)
        )
        actual_norm = math.sqrt(sum(value * value for value in actual_delta))
        target_norm = math.sqrt(sum(value * value for value in target_delta))
        if actual_norm < 1.0e-5 or target_norm < 1.0e-5 or target_norm > 0.08:
            continue
        follow_cosines.append(
            sum(a * b for a, b in zip(actual_delta, target_delta))
            / (actual_norm * target_norm)
        )

    self_collision_values = {
        bool(status["self_collisions_enabled"])
        for _, status in statuses
        if isinstance(status.get("self_collisions_enabled"), bool)
    }
    control_hz_values = [
        float(status["control_effective_hz"])
        for _, status in statuses
        if isinstance(status.get("control_effective_hz"), (int, float))
    ]
    return {
        "samples": len(statuses),
        "stone_max_displacement_mm": max(displacements_mm) if displacements_mm else None,
        "stone_max_speed_mps": max(speed_mps) if speed_mps else None,
        "finger_contact_max_n": max(finger_forces) if finger_forces else None,
        "arm_contact_max_n": max(arm_forces) if arm_forces else None,
        "eef_target_error_max_mm": (
            1000.0 * max(target_errors) if target_errors else None
        ),
        "eef_actual_step": pose_step_metrics(eef_positions),
        "eef_target_step": pose_step_metrics(eef_targets),
        "eef_actual_speed": pose_speed_metrics("eef_position_base_m"),
        "eef_target_speed": pose_speed_metrics("eef_target_position_base_m"),
        "effort_saturated_samples": sum(value > 0 for value in saturated_joint_counts),
        "effort_saturation_time_range_s": (
            [min(saturated_times_s), max(saturated_times_s)]
            if saturated_times_s
            else None
        ),
        "max_saturated_joints": max(saturated_joint_counts) if saturated_joint_counts else None,
        "joint_speed_max_radps": max(joint_speed_samples) if joint_speed_samples else None,
        "joint_velocity_target_max_radps": (
            max(joint_velocity_target_samples)
            if joint_velocity_target_samples
            else None
        ),
        "joint_effort_max_nm": joint_effort_max,
        "joint_speed_max_by_name_radps": joint_speed_max,
        "joint_limit_margin_min_rad": joint_limit_margin_min,
        "joint_position_range_rad": {
            name: [joint_position_min[name], joint_position_max[name]]
            for name in sorted(joint_position_min)
        },
        "jacobian_min_singular": (
            min(jacobian_min_singular) if jacobian_min_singular else None
        ),
        "jacobian_min_sample": singular_min_sample,
        "joint_speed_peak_sample": joint_speed_peak_sample,
        "servo_lead_clamps": statuses[-1][1].get("servo_lead_clamps"),
        "servo_rotation_lead_clamps": statuses[-1][1].get(
            "servo_rotation_lead_clamps"
        ),
        "servo_dropped_translation_m": statuses[-1][1].get(
            "servo_dropped_translation_m"
        ),
        "servo_dropped_rotation_rad": statuses[-1][1].get(
            "servo_dropped_rotation_rad"
        ),
        "self_collisions_enabled": (
            next(iter(self_collision_values)) if len(self_collision_values) == 1 else None
        ),
        "control_effective_hz_last": (
            control_hz_values[-1] if control_hz_values else None
        ),
        "eef_follow_direction": {
            "samples": len(follow_cosines),
            "cosine_p50": _percentile(follow_cosines, 0.5),
            "positive_fraction": (
                sum(value > 0.0 for value in follow_cosines)
                / len(follow_cosines)
                if follow_cosines
                else None
            ),
        },
    }


def analyze_follow_latency(
    frames: list[tuple[int, bytes]],
    mapped_positions: list[tuple[int, tuple[float, float, float]]],
    eef_positions: list[tuple[int, tuple[float, float, float]]],
    *,
    max_lag_ms: int = 400,
    lag_step_ms: int = 10,
    window_ms: int = 1000,
) -> dict:
    """Estimate mapped-pose to EEF translation lag from synchronized traces.

    Both pose streams are differentiated at their native receive rate. For
    each candidate non-negative lag, actual EEF velocity at time ``t`` is
    compared with mapped velocity near ``t-lag``. Reporting one best lag per
    active one-second window avoids treating the old 5 Hz status topic as a
    millisecond timing source.
    """

    if max_lag_ms < 0 or lag_step_ms <= 0 or window_ms <= 0:
        raise ValueError("latency search parameters must be positive")
    if not frames or len(mapped_positions) < 2 or len(eef_positions) < 2:
        return {"samples": 0, "windows": 0}

    frame_times = [dt_ns for dt_ns, _ in frames]
    frame_grip = [decode_right_sample(payload).grip_active for _, payload in frames]

    def grip_active_at(dt_ns: int) -> bool:
        index = bisect.bisect_right(frame_times, dt_ns) - 1
        return index >= 0 and frame_grip[index]

    def velocities(trace):
        result = []
        for (left_t, left), (right_t, right) in zip(trace, trace[1:]):
            delta_s = (right_t - left_t) / 1.0e9
            if delta_s <= 0.0:
                continue
            midpoint = (left_t + right_t) // 2
            if not grip_active_at(midpoint):
                continue
            velocity = tuple((r - l) / delta_s for l, r in zip(left, right))
            if all(math.isfinite(value) for value in velocity):
                result.append((midpoint, velocity))
        return result

    mapped_velocity = velocities(mapped_positions)
    eef_velocity = velocities(eef_positions)
    if len(mapped_velocity) < 2 or len(eef_velocity) < 2:
        return {"samples": len(eef_velocity), "windows": 0}
    mapped_times = [dt_ns for dt_ns, _ in mapped_velocity]
    nearest_tolerance_ns = max(20_000_000, 2 * lag_step_ms * 1_000_000)

    def nearest_mapped(target_ns: int):
        index = bisect.bisect_left(mapped_times, target_ns)
        candidates = []
        if index < len(mapped_velocity):
            candidates.append(mapped_velocity[index])
        if index > 0:
            candidates.append(mapped_velocity[index - 1])
        if not candidates:
            return None
        nearest = min(candidates, key=lambda sample: abs(sample[0] - target_ns))
        return nearest[1] if abs(nearest[0] - target_ns) <= nearest_tolerance_ns else None

    lag_values_ms = list(range(0, max_lag_ms + 1, lag_step_ms))

    def score(samples, lag_ms: int):
        dot_sum = mapped_energy = actual_energy = 0.0
        count = 0
        lag_ns = lag_ms * 1_000_000
        for actual_t, actual in samples:
            mapped = nearest_mapped(actual_t - lag_ns)
            if mapped is None:
                continue
            mapped_norm_sq = sum(value * value for value in mapped)
            actual_norm_sq = sum(value * value for value in actual)
            if mapped_norm_sq < 1.0e-6 or actual_norm_sq < 1.0e-6:
                continue
            dot_sum += sum(left * right for left, right in zip(mapped, actual))
            mapped_energy += mapped_norm_sq
            actual_energy += actual_norm_sq
            count += 1
        denominator = math.sqrt(mapped_energy * actual_energy)
        return (dot_sum / denominator if denominator > 1.0e-12 else None, count)

    def best_lag(samples):
        candidates = []
        for lag_ms in lag_values_ms:
            value, count = score(samples, lag_ms)
            if value is not None and count >= 5:
                candidates.append((value, -lag_ms, count))
        if not candidates:
            return None
        value, negative_lag, count = max(candidates)
        return -negative_lag, value, count

    global_best = best_lag(eef_velocity)
    first_time = eef_velocity[0][0]
    windows = {}
    for sample in eef_velocity:
        index = (sample[0] - first_time) // (window_ms * 1_000_000)
        windows.setdefault(index, []).append(sample)
    window_best = [best_lag(samples) for samples in windows.values()]
    window_best = [value for value in window_best if value is not None]
    window_lags = [value[0] for value in window_best]
    return {
        "samples": len(eef_velocity),
        "windows": len(window_best),
        "best_lag_ms": global_best[0] if global_best else None,
        "best_cosine": global_best[1] if global_best else None,
        "best_lag_samples": global_best[2] if global_best else 0,
        "window_lag_p50_ms": _percentile(window_lags, 0.50),
        "window_lag_p95_ms": _percentile(window_lags, 0.95),
        "window_cosine_p50": _percentile(
            [value[1] for value in window_best], 0.50
        ),
    }


def record_capture(args: argparse.Namespace) -> int:
    import rclpy
    from geometry_msgs.msg import PoseStamped
    from rclpy.node import Node
    from std_msgs.msg import String, UInt8MultiArray

    output = _path_in_outputs(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    rclpy.init(args=None)
    node = Node("isaac_vr_signal_recorder")
    start_ns = None
    recording_deadline = None
    count = 0
    with output.open("w", encoding="utf-8") as stream:
        stream.write(
            json.dumps(
                {
                    "format": FORMAT_NAME,
                    "version": FORMAT_VERSION,
                    "topic": args.topic,
                    "runtime_status_topic": args.runtime_status_topic,
                    "mapped_pose_topic": args.mapped_pose_topic,
                    "eef_pose_topic": args.eef_pose_topic,
                    "created_utc": datetime.now(timezone.utc).isoformat(),
                },
                sort_keys=True,
            )
            + "\n"
        )

        def on_frame(message: UInt8MultiArray) -> None:
            nonlocal count, recording_deadline, start_ns
            payload = bytes(message.data)
            try:
                decode_right_sample(payload)
            except ValueError as error:
                node.get_logger().warning(f"dropping invalid VRP1 frame: {error}")
                return
            now_ns = time.monotonic_ns()
            if start_ns is None:
                start_ns = now_ns
                if args.duration > 0:
                    recording_deadline = time.monotonic() + args.duration
                print(
                    f"VR_SIGNAL_RECORDING duration_s={args.duration or 'until-Ctrl-C'}",
                    flush=True,
                )
            record = {
                "type": "frame",
                "dt_ns": now_ns - start_ns,
                "frame_b64": base64.b64encode(payload).decode("ascii"),
            }
            stream.write(json.dumps(record, separators=(",", ":")) + "\n")
            count += 1
            if count % 90 == 0:
                stream.flush()

        def on_runtime_status(message: String) -> None:
            if start_ns is None:
                return
            try:
                status = json.loads(message.data)
            except json.JSONDecodeError:
                return
            stream.write(
                json.dumps(
                    {
                        "type": "runtime_status",
                        "dt_ns": time.monotonic_ns() - start_ns,
                        "status": status,
                    },
                    separators=(",", ":"),
                )
                + "\n"
            )

        def pose_callback(record_type: str):
            def callback(message: PoseStamped) -> None:
                if start_ns is None:
                    return
                position = [
                    float(message.pose.position.x),
                    float(message.pose.position.y),
                    float(message.pose.position.z),
                ]
                if not all(math.isfinite(value) for value in position):
                    return
                stream.write(
                    json.dumps(
                        {
                            "type": record_type,
                            "dt_ns": time.monotonic_ns() - start_ns,
                            "position": position,
                        },
                        separators=(",", ":"),
                    )
                    + "\n"
                )

            return callback

        node.create_subscription(UInt8MultiArray, args.topic, on_frame, 50)
        node.create_subscription(String, args.runtime_status_topic, on_runtime_status, 10)
        node.create_subscription(
            PoseStamped,
            args.mapped_pose_topic,
            pose_callback("mapped_pose"),
            50,
        )
        node.create_subscription(
            PoseStamped,
            args.eef_pose_topic,
            pose_callback("eef_pose"),
            50,
        )
        wait_deadline = (
            time.monotonic() + args.wait_timeout if args.wait_timeout > 0 else None
        )
        print(
            f"VR_SIGNAL_WAITING output={output} wait_timeout_s="
            f"{args.wait_timeout or 'until-Ctrl-C'}",
            flush=True,
        )
        try:
            while rclpy.ok():
                now = time.monotonic()
                if start_ns is None and wait_deadline is not None and now >= wait_deadline:
                    break
                if recording_deadline is not None and now >= recording_deadline:
                    break
                rclpy.spin_once(node, timeout_sec=0.1)
        except KeyboardInterrupt:
            pass
        finally:
            stream.flush()
            node.destroy_node()
            rclpy.shutdown()
    if count == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError(
            f"no frames received on {args.topic} within {args.wait_timeout or 'unlimited'} s"
        )
    _, frames = load_capture(output)
    analysis = analyze_frames(frames)
    analysis["runtime"] = analyze_runtime_statuses(load_runtime_statuses(output))
    analysis["follow_latency"] = analyze_follow_latency(
        frames,
        load_pose_trace(output, "mapped_pose"),
        load_pose_trace(output, "eef_pose"),
    )
    print("VR_SIGNAL_RECORDED " + json.dumps(analysis, sort_keys=True))
    return 0


def _connect_websocket(host: str, port: int) -> socket.socket:
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    sock = socket.create_connection((host, port), timeout=3.0)
    request = (
        f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(request.encode("ascii"))
    response = sock.recv(4096)
    if b"101 Switching Protocols" not in response:
        sock.close()
        raise RuntimeError(f"websocket handshake failed: {response!r}")
    return sock


def _send_binary(sock: socket.socket, payload: bytes) -> None:
    if len(payload) >= 126:
        raise ValueError("debug replayer only supports short VRP1 frames")
    mask = os.urandom(4)
    masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
    sock.sendall(bytes((0x82, 0x80 | len(payload))) + mask + masked)


def _without_buttons(payload: bytes) -> bytes:
    safe = bytearray(payload)
    for offset in (LEFT_OFFSET, RIGHT_OFFSET):
        safe[offset + 33] = 0
        safe[offset + 34] = 0
    return bytes(safe)


def _release_frame(payload: bytes) -> bytes:
    safe = bytearray(_without_buttons(payload))
    safe[RIGHT_OFFSET + 28 : RIGHT_OFFSET + 32] = struct.pack("<f", 0.0)
    safe[RIGHT_OFFSET + 32] = 0
    return bytes(safe)


def replay_capture(args: argparse.Namespace) -> int:
    _, frames = load_capture(args.input)
    start_ns = int(args.start_s * 1.0e9)
    end_ns = start_ns + int(args.duration * 1.0e9) if args.duration > 0 else None
    frames = [
        (dt_ns, payload)
        for dt_ns, payload in frames
        if dt_ns >= start_ns and (end_ns is None or dt_ns < end_ns)
    ]
    if not frames:
        raise ValueError("selected replay interval contains no frames")
    sock = _connect_websocket(args.host, args.port)
    try:
        release = _release_frame(frames[0][1])
        for _ in range(5):
            _send_binary(sock, release)
            time.sleep(0.02)
        start = time.monotonic_ns()
        first_dt = frames[0][0]
        for dt_ns, original in frames:
            target = start + int((dt_ns - first_dt) / args.speed)
            while True:
                remaining = (target - time.monotonic_ns()) / 1.0e9
                if remaining <= 0:
                    break
                time.sleep(min(remaining, 0.005))
            payload = original if args.include_buttons else _without_buttons(original)
            _send_binary(sock, payload)
        for _ in range(5):
            _send_binary(sock, _release_frame(frames[-1][1]))
            time.sleep(0.02)
    finally:
        sock.close()
    print(
        "VR_SIGNAL_REPLAYED "
        + json.dumps(
            {
                "frames": len(frames),
                "host": args.host,
                "port": args.port,
                "speed": args.speed,
                "start_s": args.start_s,
                "duration_s": args.duration,
                "buttons_included": args.include_buttons,
            },
            sort_keys=True,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    record = subparsers.add_parser("record", help="record accepted raw VRP1 frames")
    record.add_argument("--output", type=Path, required=True)
    record.add_argument("--duration", type=float, default=20.0)
    record.add_argument("--wait-timeout", type=float, default=60.0)
    record.add_argument("--topic", default="/isaac_vr/debug/raw_frame")
    record.add_argument("--runtime-status-topic", default="/rm75/collection/status")
    record.add_argument("--mapped-pose-topic", default="/isaac_vr/right_mapper_pose")
    record.add_argument("--eef-pose-topic", default="/rm75/ee_pose")
    analyze = subparsers.add_parser("analyze", help="analyze timing and pose steps")
    analyze.add_argument("--input", type=Path, required=True)
    replay = subparsers.add_parser("replay", help="replay one capture over WebSocket")
    replay.add_argument("--input", type=Path, required=True)
    replay.add_argument("--host", default="127.0.0.1")
    replay.add_argument("--port", type=int, default=8443)
    replay.add_argument("--speed", type=float, default=1.0)
    replay.add_argument("--start-s", type=float, default=0.0)
    replay.add_argument("--duration", type=float, default=0.0)
    replay.add_argument("--include-buttons", action="store_true")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "duration", 1.0) < 0:
        parser.error("--duration must be non-negative")
    if getattr(args, "wait_timeout", 1.0) < 0:
        parser.error("--wait-timeout must be non-negative")
    if getattr(args, "speed", 1.0) <= 0:
        parser.error("--speed must be positive")
    if getattr(args, "start_s", 0.0) < 0 or getattr(args, "duration", 0.0) < 0:
        parser.error("--start-s and --duration must be non-negative")
    if args.command == "record":
        return record_capture(args)
    if args.command == "analyze":
        _, frames = load_capture(args.input)
        analysis = analyze_frames(frames)
        analysis["runtime"] = analyze_runtime_statuses(load_runtime_statuses(args.input))
        analysis["follow_latency"] = analyze_follow_latency(
            frames,
            load_pose_trace(args.input, "mapped_pose"),
            load_pose_trace(args.input, "eef_pose"),
        )
        print("VR_SIGNAL_ANALYSIS " + json.dumps(analysis, sort_keys=True))
        return 0
    return replay_capture(args)


if __name__ == "__main__":
    raise SystemExit(main())
