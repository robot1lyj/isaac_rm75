#include "openarm_vr/binary_protocol.hpp"

#include <cstdint>
#include <cstring>
#include <vector>

#include "gtest/gtest.h"

namespace {

constexpr std::uint32_t kMagicVrp1 = 0x31505256u;

template <typename T>
void write_little_endian(
    std::vector<std::uint8_t>& buffer,
    std::size_t offset,
    const T& value) {
  std::memcpy(buffer.data() + offset, &value, sizeof(T));
}

std::vector<std::uint8_t> make_valid_frame() {
  std::vector<std::uint8_t> buffer(84u, 0u);
  write_little_endian<std::uint32_t>(buffer, 0u, kMagicVrp1);
  write_little_endian<std::uint32_t>(buffer, 4u, 1234u);
  buffer[10] = 0x03u;

  write_little_endian<float>(buffer, 12u, 0.1f);
  write_little_endian<float>(buffer, 16u, 0.2f);
  write_little_endian<float>(buffer, 20u, 0.3f);
  write_little_endian<float>(buffer, 24u, 0.0f);
  write_little_endian<float>(buffer, 28u, 0.0f);
  write_little_endian<float>(buffer, 32u, 0.0f);
  write_little_endian<float>(buffer, 36u, 1.0f);
  write_little_endian<float>(buffer, 40u, 0.7f);
  buffer[44] = 1u;

  write_little_endian<float>(buffer, 48u, -0.1f);
  write_little_endian<float>(buffer, 52u, -0.2f);
  write_little_endian<float>(buffer, 56u, -0.3f);
  write_little_endian<float>(buffer, 60u, 0.5f);
  write_little_endian<float>(buffer, 64u, 0.0f);
  write_little_endian<float>(buffer, 68u, 0.0f);
  write_little_endian<float>(buffer, 72u, 0.8660254f);
  write_little_endian<float>(buffer, 76u, 0.25f);
  buffer[80] = 0u;
  buffer[81] = 7u;
  buffer[82] = 9u;
  return buffer;
}

TEST(OpenArmVrBinaryProtocolTest, DecodesValidVrp1Frame) {
  const auto frame = openarm_vr::decode_vrp1_frame(make_valid_frame());
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->client_ts_ms, 1234u);

  EXPECT_TRUE(frame->left.present);
  EXPECT_NEAR(frame->left.position.x, 0.1, 1.0e-6);
  EXPECT_NEAR(frame->left.position.y, 0.2, 1.0e-6);
  EXPECT_NEAR(frame->left.position.z, 0.3, 1.0e-6);
  EXPECT_NEAR(frame->left.orientation.w, 1.0, 1.0e-6);
  EXPECT_NEAR(frame->left.trigger, 0.7, 1.0e-6);
  EXPECT_TRUE(frame->left.grip_active);

  EXPECT_TRUE(frame->right.present);
  EXPECT_NEAR(frame->right.position.x, -0.1, 1.0e-6);
  EXPECT_NEAR(frame->right.orientation.x, 0.5, 1.0e-6);
  EXPECT_NEAR(frame->right.orientation.w, 0.8660254, 1.0e-6);
  EXPECT_FALSE(frame->right.grip_active);
  EXPECT_EQ(frame->right.primary_button_seq, 7u);
  EXPECT_EQ(frame->right.secondary_button_seq, 9u);
}

TEST(OpenArmVrBinaryProtocolTest, RejectsFramesWithoutHands) {
  auto frame = make_valid_frame();
  frame[10] = 0u;
  EXPECT_FALSE(openarm_vr::decode_vrp1_frame(frame).has_value());
}

TEST(OpenArmVrBinaryProtocolTest, RejectsFramesWithWrongMagic) {
  auto frame = make_valid_frame();
  write_little_endian<std::uint32_t>(frame, 0u, 0x12345678u);
  EXPECT_FALSE(openarm_vr::decode_vrp1_frame(frame).has_value());
}

}  // namespace
