#include "openarm_vr/incremental_pose_mapper.hpp"

#include <chrono>
#include <cmath>
#include <thread>

#include <Eigen/Geometry>

#include "gtest/gtest.h"

namespace {

constexpr double kPi = 3.14159265358979323846;

openarm_vr::ControllerSample make_sample(
    double x, double y, double z, bool grip_active, double trigger = 0.0) {
  openarm_vr::ControllerSample sample;
  sample.present = true;
  sample.grip_active = grip_active;
  sample.position.x = x;
  sample.position.y = y;
  sample.position.z = z;
  sample.orientation.w = 1.0;
  sample.trigger = trigger;
  return sample;
}

TEST(OpenArmVrPoseMapperTest, EmitsAnchorPoseOnGripEngage) {
  openarm_vr::IncrementalPoseMapper mapper(
      openarm_vr::IncrementalPoseMapper::Config{});

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  anchor.translation() << 0.4, -0.2, 0.6;

  const auto command =
      mapper.update(make_sample(0.0, 0.0, 0.0, true), anchor);
  EXPECT_TRUE(command.publish_pose);
  EXPECT_NEAR(command.position.x, 0.4, 1.0e-6);
  EXPECT_NEAR(command.position.y, -0.2, 1.0e-6);
  EXPECT_NEAR(command.position.z, 0.6, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, AppliesIncrementalTranslationAndGripperCommand) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.translation_scale = 2.0;
  openarm_vr::IncrementalPoseMapper mapper(config);

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  anchor.translation() << 1.0, 2.0, 3.0;

  mapper.update(make_sample(0.0, 0.0, 0.0, true, 0.0), anchor);
  const auto command =
      mapper.update(make_sample(0.1, -0.2, 0.3, true, 1.0), std::nullopt);

  EXPECT_TRUE(command.publish_pose);
  EXPECT_NEAR(command.position.x, 1.2, 1.0e-6);
  EXPECT_NEAR(command.position.y, 1.6, 1.0e-6);
  EXPECT_NEAR(command.position.z, 3.6, 1.0e-6);
  EXPECT_TRUE(command.publish_gripper);
  EXPECT_NEAR(command.gripper_position, 0.0, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, MapsTriggerToConfiguredClosedAndOpenGripper) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.gripper_closed_position = 0.0;
  config.gripper_open_position = 0.85;
  config.gripper_open_snap_trigger = 0.05;
  config.gripper_close_snap_trigger = 0.50;

  EXPECT_NEAR(openarm_vr::IncrementalPoseMapper::map_trigger_to_gripper_position(
                  0.0, config),
              0.85, 1.0e-6);
  EXPECT_NEAR(openarm_vr::IncrementalPoseMapper::map_trigger_to_gripper_position(
                  0.50, config),
              0.0, 1.0e-6);
  EXPECT_NEAR(openarm_vr::IncrementalPoseMapper::map_trigger_to_gripper_position(
                  1.0, config),
              0.0, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, DefaultTriggerHalfPressFullyClosesGripper) {
  openarm_vr::IncrementalPoseMapper::Config config;

  EXPECT_NEAR(openarm_vr::IncrementalPoseMapper::map_trigger_to_gripper_position(
                  0.49, config),
              0.0188889, 1.0e-6);
  EXPECT_NEAR(openarm_vr::IncrementalPoseMapper::map_trigger_to_gripper_position(
                  0.50, config),
              config.gripper_closed_position, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, ClosedSnapBypassesGripperDeadband) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.gripper_closed_position = 0.0;
  config.gripper_open_position = 0.85;
  config.gripper_open_snap_trigger = 0.05;
  config.gripper_close_snap_trigger = 0.90;
  openarm_vr::IncrementalPoseMapper mapper(config);

  mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.0), std::nullopt);
  const auto nearly_closed =
      mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.885), std::nullopt);
  ASSERT_TRUE(nearly_closed.publish_gripper);
  ASSERT_GT(nearly_closed.gripper_position, 0.0);
  ASSERT_LT(nearly_closed.gripper_position, 0.02);

  const auto closed =
      mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.90), std::nullopt);
  EXPECT_TRUE(closed.publish_gripper);
  EXPECT_NEAR(closed.gripper_position, 0.0, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, RateLimitsSmallGripperGoalChanges) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.gripper_closed_position = 0.0;
  config.gripper_open_position = 1.0;
  config.gripper_open_snap_trigger = 0.0;
  config.gripper_close_snap_trigger = 1.0;
  config.gripper_command_min_interval_s = 0.01;
  config.gripper_command_immediate_delta = 0.25;
  openarm_vr::IncrementalPoseMapper mapper(config);

  const auto first =
      mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.20), std::nullopt);
  ASSERT_TRUE(first.publish_gripper);
  EXPECT_NEAR(first.gripper_position, 0.80, 1.0e-6);

  const auto suppressed =
      mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.30), std::nullopt);
  EXPECT_FALSE(suppressed.publish_gripper);

  std::this_thread::sleep_for(std::chrono::milliseconds(12));
  const auto delayed =
      mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.30), std::nullopt);
  EXPECT_TRUE(delayed.publish_gripper);
  EXPECT_NEAR(delayed.gripper_position, 0.70, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, LargeGripperGoalChangeBypassesRateLimit) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.gripper_closed_position = 0.0;
  config.gripper_open_position = 1.0;
  config.gripper_open_snap_trigger = 0.0;
  config.gripper_close_snap_trigger = 1.0;
  config.gripper_command_min_interval_s = 1.0;
  config.gripper_command_immediate_delta = 0.25;
  openarm_vr::IncrementalPoseMapper mapper(config);

  ASSERT_TRUE(mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.10),
                            std::nullopt)
                  .publish_gripper);

  const auto command =
      mapper.update(make_sample(0.0, 0.0, 0.0, false, 0.80), std::nullopt);
  EXPECT_TRUE(command.publish_gripper);
  EXPECT_NEAR(command.gripper_position, 0.20, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, StopsPublishingPoseWhenGripReleased) {
  openarm_vr::IncrementalPoseMapper mapper(
      openarm_vr::IncrementalPoseMapper::Config{});

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  mapper.update(make_sample(0.0, 0.0, 0.0, true), anchor);
  const auto command =
      mapper.update(make_sample(0.1, 0.0, 0.0, false), std::nullopt);

  EXPECT_FALSE(command.publish_pose);
}

TEST(OpenArmVrPoseMapperTest, AppliesOrientationDeltaInAnchorFrame) {
  openarm_vr::IncrementalPoseMapper mapper(
      openarm_vr::IncrementalPoseMapper::Config{});

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  mapper.update(make_sample(0.0, 0.0, 0.0, true), anchor);

  auto rotated = make_sample(0.0, 0.0, 0.0, true);
  rotated.orientation.z = std::sin(kPi / 4.0);
  rotated.orientation.w = std::cos(kPi / 4.0);
  const auto command = mapper.update(rotated, std::nullopt);

  EXPECT_TRUE(command.publish_pose);
  EXPECT_NEAR(command.orientation.z, std::sin(kPi / 4.0), 1.0e-6);
  EXPECT_NEAR(command.orientation.w, std::cos(kPi / 4.0), 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, ScalesOrientationDelta) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.rotation_scale = 1.5;
  openarm_vr::IncrementalPoseMapper mapper(config);

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  mapper.update(make_sample(0.0, 0.0, 0.0, true), anchor);

  auto rotated = make_sample(0.0, 0.0, 0.0, true);
  rotated.orientation.z = std::sin(kPi / 6.0);
  rotated.orientation.w = std::cos(kPi / 6.0);
  const auto command = mapper.update(rotated, std::nullopt);

  EXPECT_TRUE(command.publish_pose);
  EXPECT_NEAR(command.orientation.z, std::sin(kPi / 4.0), 1.0e-6);
  EXPECT_NEAR(command.orientation.w, std::cos(kPi / 4.0), 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, AppliesOrinVrDefaultBasisTranslation) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.vr_to_world_rpy_deg = {90.0, 0.0, -90.0};
  openarm_vr::IncrementalPoseMapper mapper(config);

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  mapper.update(make_sample(0.0, 0.0, 0.0, true), anchor);
  const auto command =
      mapper.update(make_sample(1.0, 2.0, 3.0, true), std::nullopt);

  EXPECT_TRUE(command.publish_pose);
  EXPECT_NEAR(command.position.x, -3.0, 1.0e-6);
  EXPECT_NEAR(command.position.y, -1.0, 1.0e-6);
  EXPECT_NEAR(command.position.z, 2.0, 1.0e-6);
}

TEST(OpenArmVrPoseMapperTest, LimitsLargeInputStepAfterFrameGap) {
  openarm_vr::IncrementalPoseMapper::Config config;
  config.position_step_limit_m = 0.025;
  config.step_limit_min_gap_s = 0.001;
  config.step_limit_recovery_s = 0.02;
  openarm_vr::IncrementalPoseMapper mapper(config);

  Eigen::Isometry3d anchor = Eigen::Isometry3d::Identity();
  mapper.update(make_sample(0.0, 0.0, 0.0, true), anchor);
  std::this_thread::sleep_for(std::chrono::milliseconds(3));
  const auto command =
      mapper.update(make_sample(0.2, 0.0, 0.0, true), std::nullopt);

  EXPECT_TRUE(command.publish_pose);
  EXPECT_NEAR(command.position.x, 0.025, 1.0e-6);
  EXPECT_NEAR(command.position.y, 0.0, 1.0e-6);
  EXPECT_NEAR(command.position.z, 0.0, 1.0e-6);
}

}  // namespace
