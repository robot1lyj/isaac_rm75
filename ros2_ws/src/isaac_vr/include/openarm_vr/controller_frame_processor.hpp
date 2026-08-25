#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <mutex>
#include <optional>

#include "openarm_vr/binary_protocol.hpp"

namespace openarm_vr {

class ControllerFrameProcessor {
 public:
  using Clock = std::chrono::steady_clock;
  using TimePoint = Clock::time_point;

  struct Config {
    double process_hz{90.0};
    double jitter_buffer_ms{0.0};
    std::size_t jitter_buffer_max_frames{0};
  };

  explicit ControllerFrameProcessor(const Config& config);

  void reset();

  void push_frame(
      const ControllerFrame& frame,
      TimePoint recv_time = Clock::now());

  std::optional<ControllerFrame> pop_ready_frame(
      TimePoint now = Clock::now());

 private:
  struct BufferedFrame {
    TimePoint recv_time;
    ControllerFrame frame;
  };

  std::optional<ControllerFrame> pop_ready_frame_locked(TimePoint now);

  Config config_;
  bool jitter_enabled_{false};
  double jitter_hold_sec_{0.0};
  std::size_t jitter_low_frames_{0};
  std::size_t jitter_high_frames_{0};

  mutable std::mutex mutex_;
  std::optional<ControllerFrame> latest_frame_;
  std::deque<BufferedFrame> jitter_buffer_;
  std::optional<ControllerFrame> last_real_frame_;
  std::optional<TimePoint> last_recv_time_;
  std::optional<std::uint32_t> last_client_ts_ms_;
};

}  // namespace openarm_vr
