#include "openarm_vr/incremental_pose_mapper.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <utility>

namespace openarm_vr {
namespace {

constexpr double kPi = 3.14159265358979323846;

double clamp_unit(double value) {
  return std::clamp(value, 0.0, 1.0);
}

}  // namespace

IncrementalPoseMapper::IncrementalPoseMapper(const Config& config)
    : config_(config),
      basis_quaternion_(rotation_from_rpy_deg(config.vr_to_world_rpy_deg)) {}

void IncrementalPoseMapper::reset() {
  tracking_active_ = false;
  filtered_position_.reset();
  filtered_orientation_.reset();
  filtered_time_.reset();
  step_limit_until_.reset();
  grip_released_time_.reset();
  last_gripper_position_.reset();
  last_gripper_command_time_.reset();
}

double IncrementalPoseMapper::map_trigger_to_gripper_position(
    double trigger, const Config& config) {
  const double trigger_unit = clamp_unit(trigger);
  const double open_snap =
      std::clamp(config.gripper_open_snap_trigger, 0.0, 1.0);
  const double close_snap =
      std::clamp(config.gripper_close_snap_trigger, open_snap, 1.0);

  if (trigger_unit <= open_snap) {
    return config.gripper_open_position;
  }
  if (trigger_unit >= close_snap ||
      std::abs(close_snap - open_snap) < 1.0e-9) {
    return config.gripper_closed_position;
  }

  const double alpha = (trigger_unit - open_snap) / (close_snap - open_snap);
  return config.gripper_open_position +
         (config.gripper_closed_position - config.gripper_open_position) *
             alpha;
}

bool IncrementalPoseMapper::needs_robot_anchor(
    const ControllerSample& sample) const {
  return sample.present && sample.grip_active && !tracking_active_;
}

PoseCommand IncrementalPoseMapper::update(
    const ControllerSample& sample,
    const std::optional<Eigen::Isometry3d>& current_robot_pose_world) {
  PoseCommand command;

  // VR 层: trigger -> gripper joint position. 闭合端需要 snap 到 0,
  // 避免手柄模拟扳机最大值略低于 1.0 时留下夹持缝隙.
  constexpr double kDeadband = 0.02;  // 2% deadband on [0,1] range

  const double trigger_unit = clamp_unit(sample.trigger);
  double desired_gripper_position =
      map_trigger_to_gripper_position(trigger_unit, config_);
  const double open_snap =
      std::clamp(config_.gripper_open_snap_trigger, 0.0, 1.0);
  const double close_snap =
      std::clamp(config_.gripper_close_snap_trigger, open_snap, 1.0);
  const bool endpoint_snap_active =
      trigger_unit <= open_snap || trigger_unit >= close_snap;
  const bool exact_closed_snap =
      trigger_unit >= close_snap &&
      std::abs(desired_gripper_position - config_.gripper_closed_position) <
          1.0e-9;

  // 堵转保护: 仅全开侧 (trigger<=open_snap) >3s 轻微回退 0.1%,
  // 防持续顶机械限位。闭合侧不做回退, 夹持物体时需要持续保持闭合.
  const auto now = std::chrono::steady_clock::now();
  if (trigger_unit <= open_snap) {
    if (stall_close_start_ == std::chrono::steady_clock::time_point{})
      stall_close_start_ = now;
    if (std::chrono::duration<double>(now - stall_close_start_).count() > 3.0)
      desired_gripper_position =
          config_.gripper_open_position * 0.999 +
          config_.gripper_closed_position * 0.001;
  } else {
    stall_close_start_ = {};
  }

  const auto previous_gripper_position = last_gripper_position_;
  const double gripper_delta =
      previous_gripper_position.has_value()
          ? std::abs(desired_gripper_position -
                     previous_gripper_position.value())
          : std::numeric_limits<double>::infinity();
  const bool position_change_requires_publish =
      !previous_gripper_position.has_value() || gripper_delta >= kDeadband ||
      (endpoint_snap_active && gripper_delta > 1.0e-6);
  bool rate_limit_allows_publish = true;
  if (position_change_requires_publish &&
      previous_gripper_position.has_value() &&
      last_gripper_command_time_.has_value() &&
      config_.gripper_command_min_interval_s > 0.0 &&
      gripper_delta < config_.gripper_command_immediate_delta &&
      !exact_closed_snap) {
    const double elapsed_s =
        std::chrono::duration<double>(now - last_gripper_command_time_.value())
            .count();
    rate_limit_allows_publish =
        elapsed_s >= config_.gripper_command_min_interval_s;
  }

  if (position_change_requires_publish && rate_limit_allows_publish) {
    command.publish_gripper = true;
    command.gripper_position = desired_gripper_position;
    last_gripper_position_ = desired_gripper_position;
    last_gripper_command_time_ = now;
  }

  if (!sample.present) {
    tracking_active_ = false;
    grip_released_time_.reset();
    return command;
  }

  // 握持释放: 不发夹爪指令 → 夹爪保持最后位置, 不会跳到 close
  // debounce 防止误触短暂松手导致追踪重置
  if (!sample.grip_active) {
    if (!tracking_active_) {
      grip_released_time_.reset();
      return command;
    }
    const auto now = std::chrono::steady_clock::now();
    if (!grip_released_time_.has_value()) {
      grip_released_time_ = now;
    }
    const double elapsed_s =
        std::chrono::duration<double>(now - grip_released_time_.value())
            .count();
    if (elapsed_s >= config_.grip_release_debounce_s) {
      tracking_active_ = false;
      grip_released_time_.reset();
    }
    return command;
  }

  grip_released_time_.reset();

  if (!tracking_active_) {
    if (!current_robot_pose_world.has_value()) {
      return command;
    }
    // ── 握持锚点: 记录手柄位姿 + 机器人末端位姿, 后续发相对增量 ──
    // 坐标系:
    //   controller  : VR 手柄坐标系 (右手, Y-up)
    //   basis       : controller → world 旋转 (vr_to_world_rpy_deg)
    //   anchor      : 锚点时刻机器人末端在 world 中的位姿 (tf2 lookup)
    //   ee          : 机器人末端坐标系
    //
    // 核心公式:
    //   T_ee(t) = T_anchor * dT_ee
    //   其中 dT_ee = C2E * R_rel * C2E^T (增量旋转, 在 ee 系表达)
    //        C2E   = R_anchor^T * R_basis * R_grip_0 (controller→ee 旋转映射)
    //        R_rel = R_grip_0^T * R_grip(t) (手柄自身旋转增量)
    //   等效: ee 系中的手柄旋转增量 → 叠加到锚点位姿
    tracking_active_ = true;
    reference_controller_position_ = sample.position;
    reference_controller_orientation_ = sample.orientation;
    anchor_robot_pose_ = current_robot_pose_world.value();
    reference_controller_rotation_ =
        to_eigen(reference_controller_orientation_).toRotationMatrix();
    // controller→ee 旋转映射: 手柄旋转 → world旋转 → ee系旋转
    const Eigen::Matrix3d controller_to_world_rotation =
        basis_quaternion_.toRotationMatrix() * reference_controller_rotation_;
    controller_to_ee_rotation_ =
        Eigen::Matrix3d(anchor_robot_pose_.linear()).transpose() *
        controller_to_world_rotation;

    command.publish_pose = true;
    command.position = to_pose(anchor_robot_pose_.translation());
    command.orientation = to_quaternion(
        Eigen::Quaterniond(anchor_robot_pose_.linear()).normalized());
    filtered_position_ = anchor_robot_pose_.translation();
    filtered_orientation_ =
        Eigen::Quaterniond(anchor_robot_pose_.linear()).normalized();
    filtered_time_ = std::chrono::steady_clock::now();
    step_limit_until_.reset();
    return command;
  }

  // ── 增量位姿: 手柄相对锚点的 delta → world 坐标系 ──
  // delta_world = basis * (delta_vr * translation_scale)
  //   delta_vr  : 手柄当前位姿 - 锚点位姿 (controller 系)
  //   basis     : controller → world 旋转
  //   scale     : 平移灵敏度 (默认 0.8)
  const Eigen::Vector3d reference_position =
      to_eigen(reference_controller_position_);
  const Eigen::Vector3d current_position = to_eigen(sample.position);
  const Eigen::Vector3d delta_vr = current_position - reference_position;
  const Eigen::Vector3d delta_world =
      basis_quaternion_ * delta_vr * config_.translation_scale;

  // ── 增量旋转: R_rel = R_grip_0^T * R_grip(t), 转换到 ee 系 ──
  // ee_relative = C2E * R_rel * C2E^T
  //   物理意义: "手柄自身的旋转" 映射为 "机器人末端自身的旋转"
  const Eigen::Matrix3d current_controller_rotation =
      to_eigen(sample.orientation).toRotationMatrix();
  const Eigen::Matrix3d controller_relative_local =
      reference_controller_rotation_.transpose() * current_controller_rotation;
  const Eigen::AngleAxisd controller_relative_axis_angle(
      controller_relative_local);
  const Eigen::Matrix3d scaled_controller_relative_local =
      Eigen::AngleAxisd(
          controller_relative_axis_angle.angle() * config_.rotation_scale,
          controller_relative_axis_angle.axis())
          .toRotationMatrix();
  const Eigen::Matrix3d ee_relative_rotation =
      controller_to_ee_rotation_ * scaled_controller_relative_local *
      controller_to_ee_rotation_.transpose();
  const Eigen::Quaterniond anchor_quaternion(anchor_robot_pose_.linear());
  const Eigen::Quaterniond target_quaternion =
      (anchor_quaternion * Eigen::Quaterniond(ee_relative_rotation)).normalized();

  const auto [smoothed_position, smoothed_orientation] = smooth_goal(
      anchor_robot_pose_.translation() + delta_world, target_quaternion);

  command.publish_pose = true;
  command.position = to_pose(smoothed_position);
  command.orientation = to_quaternion(smoothed_orientation);
  return command;
}

double IncrementalPoseMapper::ema_alpha(double dt_s, double tau_s) {
  if (tau_s <= 0.0) {
    return 1.0;
  }
  const double dt = std::clamp(dt_s, 1.0 / 240.0, 0.1);
  return std::clamp(dt / (tau_s + dt), 0.0, 1.0);
}

std::pair<Eigen::Vector3d, Eigen::Quaterniond> IncrementalPoseMapper::smooth_goal(
    const Eigen::Vector3d& raw_position,
    const Eigen::Quaterniond& raw_orientation) {
  const auto now = std::chrono::steady_clock::now();
  if (!filtered_position_.has_value() || !filtered_orientation_.has_value() ||
      !filtered_time_.has_value()) {
    filtered_position_ = raw_position;
    filtered_orientation_ = raw_orientation.normalized();
    filtered_time_ = now;
    return {raw_position, raw_orientation.normalized()};
  }

  const double dt_s =
      std::chrono::duration<double>(now - filtered_time_.value()).count();
  const double alpha_position =
      ema_alpha(dt_s, config_.position_smoothing_tau_s);
  const double alpha_rotation =
      ema_alpha(dt_s, config_.rotation_smoothing_tau_s);

  const Eigen::Vector3d previous_position = filtered_position_.value();
  const Eigen::Quaterniond previous_orientation =
      filtered_orientation_.value().normalized();
  Eigen::Vector3d filtered_position =
      previous_position + alpha_position * (raw_position - previous_position);
  Eigen::Quaterniond filtered_orientation =
      previous_orientation.slerp(alpha_rotation, raw_orientation.normalized())
          .normalized();

  if (config_.step_limit_min_gap_s > 0.0 &&
      dt_s >= config_.step_limit_min_gap_s) {
    step_limit_until_ =
        now + std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                  std::chrono::duration<double>(
                      std::max(config_.step_limit_recovery_s, dt_s)));
  }

  if (step_limit_until_.has_value() && step_limit_until_.value() <= now) {
    step_limit_until_.reset();
  }

  if (step_limit_until_.has_value()) {
    if (config_.position_step_limit_m > 0.0) {
      const Eigen::Vector3d delta = filtered_position - previous_position;
      const double distance = delta.norm();
      if (distance > config_.position_step_limit_m) {
        filtered_position =
            previous_position +
            delta * (config_.position_step_limit_m / distance);
      }
    }

    if (config_.rotation_step_limit_rad > 0.0) {
      const double angle =
          previous_orientation.angularDistance(filtered_orientation);
      if (angle > config_.rotation_step_limit_rad) {
        filtered_orientation =
            previous_orientation
                .slerp(config_.rotation_step_limit_rad / angle,
                       filtered_orientation)
                .normalized();
      }
    }
  }

  filtered_position_ = filtered_position;
  filtered_orientation_ = filtered_orientation;
  filtered_time_ = now;
  return {filtered_position, filtered_orientation};
}

Eigen::Matrix3d IncrementalPoseMapper::rotation_from_rpy_deg(
    const std::array<double, 3>& rpy_deg) {
  const auto roll = rpy_deg[0] * kPi / 180.0;
  const auto pitch = rpy_deg[1] * kPi / 180.0;
  const auto yaw = rpy_deg[2] * kPi / 180.0;
  return (Eigen::AngleAxisd(yaw, Eigen::Vector3d::UnitZ()) *
          Eigen::AngleAxisd(pitch, Eigen::Vector3d::UnitY()) *
          Eigen::AngleAxisd(roll, Eigen::Vector3d::UnitX()))
      .toRotationMatrix();
}

Eigen::Vector3d IncrementalPoseMapper::to_eigen(const ControllerPose& pose) {
  return Eigen::Vector3d(pose.x, pose.y, pose.z);
}

Eigen::Quaterniond IncrementalPoseMapper::to_eigen(
    const ControllerQuaternion& quat) {
  Eigen::Quaterniond quaternion(quat.w, quat.x, quat.y, quat.z);
  return quaternion.normalized();
}

ControllerPose IncrementalPoseMapper::to_pose(const Eigen::Vector3d& vector) {
  ControllerPose pose;
  pose.x = vector.x();
  pose.y = vector.y();
  pose.z = vector.z();
  return pose;
}

ControllerQuaternion IncrementalPoseMapper::to_quaternion(
    const Eigen::Quaterniond& quat) {
  const auto normalized = quat.normalized();
  ControllerQuaternion result;
  result.x = normalized.x();
  result.y = normalized.y();
  result.z = normalized.z();
  result.w = normalized.w();
  return result;
}

}  // namespace openarm_vr
