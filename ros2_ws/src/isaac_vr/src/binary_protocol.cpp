#include "openarm_vr/binary_protocol.hpp"

#include <algorithm>
#include <cstring>

namespace openarm_vr {
namespace {

constexpr std::uint32_t kMagicVrp1 = 0x31505256u;
constexpr std::size_t kPacketSize = 84;
constexpr std::size_t kHeaderSize = 12;
constexpr std::size_t kBlockSize = 36;
constexpr std::size_t kLeftOffset = kHeaderSize;
constexpr std::size_t kRightOffset = kHeaderSize + kBlockSize;

template <typename T>
T read_little_endian(std::span<const std::uint8_t> bytes, std::size_t offset) {
  T value{};
  std::memcpy(&value, bytes.data() + offset, sizeof(T));
  return value;
}

ControllerSample parse_block(
    std::span<const std::uint8_t> bytes,
    std::size_t offset,
    bool present) {
  ControllerSample sample;
  sample.present = present;
  if (!present) {
    return sample;
  }

  sample.position.x = static_cast<double>(read_little_endian<float>(bytes, offset + 0));
  sample.position.y = static_cast<double>(read_little_endian<float>(bytes, offset + 4));
  sample.position.z = static_cast<double>(read_little_endian<float>(bytes, offset + 8));
  sample.orientation.x = static_cast<double>(read_little_endian<float>(bytes, offset + 12));
  sample.orientation.y = static_cast<double>(read_little_endian<float>(bytes, offset + 16));
  sample.orientation.z = static_cast<double>(read_little_endian<float>(bytes, offset + 20));
  sample.orientation.w = static_cast<double>(read_little_endian<float>(bytes, offset + 24));
  sample.trigger = static_cast<double>(read_little_endian<float>(bytes, offset + 28));
  sample.grip_active = bytes[offset + 32] != 0;
  sample.primary_button_seq = bytes[offset + 33];
  sample.secondary_button_seq = bytes[offset + 34];
  return sample;
}

}  // namespace

std::optional<ControllerFrame> decode_vrp1_frame(
    std::span<const std::uint8_t> bytes) {
  if (bytes.size() != kPacketSize) {
    return std::nullopt;
  }

  // 这里先做固定长度和 magic 校验，确保 bridge 层只处理当前生产版 `VRP1 v1`。
  const auto magic = read_little_endian<std::uint32_t>(bytes, 0);
  if (magic != kMagicVrp1) {
    return std::nullopt;
  }

  const auto flags = bytes[10];
  const bool left_present = (flags & 0x01u) != 0u;
  const bool right_present = (flags & 0x02u) != 0u;
  if (!left_present && !right_present) {
    return std::nullopt;
  }

  ControllerFrame frame;
  frame.client_ts_ms = read_little_endian<std::uint32_t>(bytes, 4);
  frame.left = parse_block(bytes, kLeftOffset, left_present);
  frame.right = parse_block(bytes, kRightOffset, right_present);
  return frame;
}

}  // namespace openarm_vr
