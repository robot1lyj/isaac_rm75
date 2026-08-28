#pragma once

#include <array>
#include <chrono>
#include <optional>
#include <utility>

#include <Eigen/Geometry>

#include "openarm_vr/binary_protocol.hpp"

namespace openarm_vr {

struct PoseCommand {
  bool publish_pose{false};
  ControllerPose position{};
  ControllerQuaternion orientation{};
  bool publish_gripper{false};
  double gripper_position{0.0};
};

class IncrementalPoseMapper {
 public:
  struct Config {
    std::array<double, 3> vr_to_world_rpy_deg{0.0, 0.0, 0.0};
    double translation_scale{1.0};
    double rotation_scale{1.0};
    // Gripper joint range comes from gripper_calibration.yaml via bringup.
    double gripper_closed_position{0.0};
    double gripper_open_position{0.85};
    double gripper_open_snap_trigger{0.05};
    double gripper_close_snap_trigger{0.50};
    double gripper_command_min_interval_s{0.10};
    double gripper_command_immediate_delta{0.25};
    double position_smoothing_tau_s{0.0};
    double rotation_smoothing_tau_s{0.0};
    double position_step_limit_m{0.0};
    double rotation_step_limit_rad{0.0};
    double step_limit_min_gap_s{0.0};
    double step_limit_recovery_s{0.0};
    double grip_release_debounce_s{0.2};
  };

  explicit IncrementalPoseMapper(const Config& config);

  void reset();

  static double map_trigger_to_gripper_position(double trigger,
                                                const Config& config);

  bool needs_robot_anchor(const ControllerSample& sample) const;

  PoseCommand update(
      const ControllerSample& sample,
      const std::optional<Eigen::Isometry3d>& current_robot_pose_world);

 private:
  static Eigen::Matrix3d rotation_from_rpy_deg(
      const std::array<double, 3>& rpy_deg);

  static Eigen::Vector3d to_eigen(const ControllerPose& pose);

  static Eigen::Quaterniond to_eigen(const ControllerQuaternion& quat);

  static ControllerPose to_pose(const Eigen::Vector3d& vector);

  static ControllerQuaternion to_quaternion(const Eigen::Quaterniond& quat);

  static double ema_alpha(double dt_s, double tau_s);

  std::pair<Eigen::Vector3d, Eigen::Quaterniond> smooth_goal(
      const Eigen::Vector3d& raw_position,
      const Eigen::Quaterniond& raw_orientation);

  Config config_;
  Eigen::Quaterniond basis_quaternion_;

  bool tracking_active_{false};
  ControllerPose reference_controller_position_{};
  ControllerQuaternion reference_controller_orientation_{};
  Eigen::Isometry3d anchor_robot_pose_{Eigen::Isometry3d::Identity()};
  Eigen::Matrix3d reference_controller_rotation_{Eigen::Matrix3d::Identity()};
  Eigen::Matrix3d controller_to_ee_rotation_{Eigen::Matrix3d::Identity()};
  std::optional<Eigen::Vector3d> filtered_position_;
  std::optional<Eigen::Quaterniond> filtered_orientation_;
  std::optional<std::chrono::steady_clock::time_point> filtered_time_;
  std::optional<std::chrono::steady_clock::time_point> step_limit_until_;
  std::optional<std::chrono::steady_clock::time_point> grip_released_time_;
  std::optional<double> last_gripper_position_;
  std::optional<std::chrono::steady_clock::time_point>
      last_gripper_command_time_;
  std::chrono::steady_clock::time_point stall_close_start_{};
};

}  // namespace openarm_vr
