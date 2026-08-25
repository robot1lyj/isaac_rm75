#include "openarm_vr/button_sequence_observer.hpp"

#include "gtest/gtest.h"

namespace {

openarm_vr::ControllerSample sample(std::uint8_t primary, std::uint8_t secondary) {
  openarm_vr::ControllerSample value;
  value.present = true;
  value.primary_button_seq = primary;
  value.secondary_button_seq = secondary;
  return value;
}

TEST(OpenArmVrButtonSequenceTest, FirstFrameOnlyEstablishesBaseline) {
  openarm_vr::ButtonSequenceObserver observer;
  const auto events = observer.observe(sample(9u, 4u));
  EXPECT_FALSE(events.primary_pressed);
  EXPECT_FALSE(events.secondary_pressed);
}

TEST(OpenArmVrButtonSequenceTest, EmitsOnceForEachSequenceChange) {
  openarm_vr::ButtonSequenceObserver observer;
  observer.observe(sample(0u, 0u));
  auto events = observer.observe(sample(1u, 0u));
  EXPECT_TRUE(events.primary_pressed);
  EXPECT_FALSE(events.secondary_pressed);
  events = observer.observe(sample(1u, 1u));
  EXPECT_FALSE(events.primary_pressed);
  EXPECT_TRUE(events.secondary_pressed);
  events = observer.observe(sample(1u, 1u));
  EXPECT_FALSE(events.primary_pressed);
  EXPECT_FALSE(events.secondary_pressed);
}

TEST(OpenArmVrButtonSequenceTest, WrapAndResetRemainReconnectSafe) {
  openarm_vr::ButtonSequenceObserver observer;
  observer.observe(sample(255u, 255u));
  auto events = observer.observe(sample(0u, 0u));
  EXPECT_TRUE(events.primary_pressed);
  EXPECT_TRUE(events.secondary_pressed);
  events = observer.observe(sample(17u, 23u));
  EXPECT_TRUE(events.primary_pressed);
  EXPECT_TRUE(events.secondary_pressed);
  events = observer.observe(sample(0u, 0u));
  EXPECT_FALSE(events.primary_pressed);
  EXPECT_FALSE(events.secondary_pressed);
  observer.reset();
  events = observer.observe(sample(17u, 23u));
  EXPECT_FALSE(events.primary_pressed);
  EXPECT_FALSE(events.secondary_pressed);
}

}  // namespace
