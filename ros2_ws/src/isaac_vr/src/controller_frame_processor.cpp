#include "openarm_vr/controller_frame_processor.hpp"

#include <algorithm>
#include <cmath>

namespace openarm_vr {

ControllerFrameProcessor::ControllerFrameProcessor(const Config& config)
    : config_(config) {
  jitter_enabled_ = config_.jitter_buffer_ms > 0.0;
  if (!jitter_enabled_) {
    return;
  }

  // jitter buffer 只做很小的吸收窗口，不承担预测、补帧或历史重放职责。
  const double jitter_delay_sec =
      std::max(0.0, config_.jitter_buffer_ms / 1000.0);
  jitter_hold_sec_ = std::max(jitter_delay_sec * 4.0, 0.1);
  const auto target_frames = config_.process_hz > 0.0
                                 ? static_cast<std::size_t>(
                                       std::max(1.0, std::round(
                                                        config_.process_hz *
                                                        jitter_delay_sec)))
                                 : 1u;
  if (config_.jitter_buffer_max_frames == 0) {
    config_.jitter_buffer_max_frames = std::max<std::size_t>(4u, target_frames + 1u);
  }
  jitter_low_frames_ = target_frames > 0 ? target_frames - 1u : 0u;
  jitter_high_frames_ =
      std::max(config_.jitter_buffer_max_frames, target_frames);
}

void ControllerFrameProcessor::reset() {
  std::scoped_lock lock(mutex_);
  latest_frame_.reset();
  jitter_buffer_.clear();
  last_real_frame_.reset();
  last_recv_time_.reset();
  last_client_ts_ms_.reset();
}

void ControllerFrameProcessor::push_frame(
    const ControllerFrame& frame,
    TimePoint recv_time) {
  std::scoped_lock lock(mutex_);

  // DataChannel 允许乱序到达，所以先用 client_ts 丢掉旧帧，避免旧状态覆盖新状态。
  if (last_client_ts_ms_.has_value() &&
      frame.client_ts_ms < last_client_ts_ms_.value()) {
    return;
  }
  last_client_ts_ms_ = frame.client_ts_ms;

  if (!jitter_enabled_) {
    latest_frame_ = frame;
    return;
  }

  last_recv_time_ = recv_time;
  jitter_buffer_.push_back(BufferedFrame{recv_time, frame});
  while (config_.jitter_buffer_max_frames > 0 &&
         jitter_buffer_.size() > config_.jitter_buffer_max_frames) {
    jitter_buffer_.pop_front();
  }
}

std::optional<ControllerFrame> ControllerFrameProcessor::pop_ready_frame(
    TimePoint now) {
  std::scoped_lock lock(mutex_);
  return pop_ready_frame_locked(now);
}

std::optional<ControllerFrame> ControllerFrameProcessor::pop_ready_frame_locked(
    TimePoint now) {
  if (jitter_enabled_) {
    while (jitter_high_frames_ > 0 && jitter_buffer_.size() > jitter_high_frames_) {
      jitter_buffer_.pop_front();
    }

    if (last_real_frame_.has_value() && last_recv_time_.has_value()) {
      const auto silence =
          std::chrono::duration<double>(now - last_recv_time_.value()).count();
      if (silence > jitter_hold_sec_) {
        // 输入已经断流时，直接清空小缓冲，不把旧姿态继续拖到新的控制周期。
        jitter_buffer_.clear();
        last_real_frame_.reset();
        return std::nullopt;
      }
    }

    if (jitter_buffer_.size() > jitter_low_frames_) {
      auto frame = jitter_buffer_.front().frame;
      jitter_buffer_.pop_front();
      last_real_frame_ = frame;
      return frame;
    }
    return std::nullopt;
  }

  if (!latest_frame_.has_value()) {
    return std::nullopt;
  }
  auto frame = latest_frame_;
  latest_frame_.reset();
  last_real_frame_ = frame;
  return frame;
}

}  // namespace openarm_vr
