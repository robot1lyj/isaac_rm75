#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <span>

namespace openarm_vr {

struct ControllerPose {
  double x{0.0};
  double y{0.0};
  double z{0.0};
};

struct ControllerQuaternion {
  double x{0.0};
  double y{0.0};
  double z{0.0};
  double w{1.0};
};

struct ControllerSample {
  bool present{false};
  ControllerPose position{};
  ControllerQuaternion orientation{};
  double trigger{0.0};
  bool grip_active{false};
};

struct ControllerFrame {
  std::uint32_t client_ts_ms{0};
  ControllerSample left{};
  ControllerSample right{};
};

std::optional<ControllerFrame> decode_vrp1_frame(
    std::span<const std::uint8_t> bytes);

}  // namespace openarm_vr
