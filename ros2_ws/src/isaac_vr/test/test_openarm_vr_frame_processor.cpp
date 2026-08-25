#include "openarm_vr/controller_frame_processor.hpp"

#include <chrono>

#include "gtest/gtest.h"

namespace {

openarm_vr::ControllerFrame make_frame(std::uint32_t client_ts_ms) {
  openarm_vr::ControllerFrame frame;
  frame.client_ts_ms = client_ts_ms;
  frame.left.present = true;
  frame.left.position.x = static_cast<double>(client_ts_ms);
  return frame;
}

TEST(OpenArmVrFrameProcessorTest, LatestOnlyKeepsNewestFrame) {
  openarm_vr::ControllerFrameProcessor processor(
      openarm_vr::ControllerFrameProcessor::Config{
          .process_hz = 90.0,
          .jitter_buffer_ms = 0.0,
          .jitter_buffer_max_frames = 0u,
      });

  processor.push_frame(make_frame(10u));
  processor.push_frame(make_frame(20u));

  const auto frame = processor.pop_ready_frame();
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->client_ts_ms, 20u);
  EXPECT_FALSE(processor.pop_ready_frame().has_value());
}

TEST(OpenArmVrFrameProcessorTest, DropsOutOfOrderFrames) {
  openarm_vr::ControllerFrameProcessor processor(
      openarm_vr::ControllerFrameProcessor::Config{
          .process_hz = 90.0,
          .jitter_buffer_ms = 0.0,
          .jitter_buffer_max_frames = 0u,
      });

  processor.push_frame(make_frame(20u));
  processor.push_frame(make_frame(10u));

  const auto frame = processor.pop_ready_frame();
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->client_ts_ms, 20u);
}

TEST(OpenArmVrFrameProcessorTest, JitterBufferRequiresSmallLead) {
  openarm_vr::ControllerFrameProcessor processor(
      openarm_vr::ControllerFrameProcessor::Config{
          .process_hz = 100.0,
          .jitter_buffer_ms = 20.0,
          .jitter_buffer_max_frames = 0u,
      });

  const auto now = openarm_vr::ControllerFrameProcessor::Clock::now();
  processor.push_frame(make_frame(1u), now);
  EXPECT_FALSE(processor.pop_ready_frame(now).has_value());

  processor.push_frame(make_frame(2u), now);
  const auto first_ready = processor.pop_ready_frame(now);
  ASSERT_TRUE(first_ready.has_value());
  EXPECT_EQ(first_ready->client_ts_ms, 1u);
}

}  // namespace
