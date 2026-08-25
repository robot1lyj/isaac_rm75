#pragma once

#include <cstdint>
#include <optional>

#include "openarm_vr/binary_protocol.hpp"

namespace openarm_vr {

struct ButtonSequenceEvents {
  bool primary_pressed{false};
  bool secondary_pressed{false};
  std::uint8_t primary_sequence{0};
  std::uint8_t secondary_sequence{0};
};

// Observe persistent uint8 press-edge sequences carried by every latest VRP1
// frame.  The first sample only establishes a reconnect-safe baseline; a small
// positive modular advance (including 255 -> 0) represents one idempotent
// operator event, while a large backwards jump is treated as a browser reload.
class ButtonSequenceObserver {
 public:
  void reset() {
    last_primary_.reset();
    last_secondary_.reset();
  }

  ButtonSequenceEvents observe(const ControllerSample& sample) {
    ButtonSequenceEvents events{
        .primary_sequence = sample.primary_button_seq,
        .secondary_sequence = sample.secondary_button_seq,
    };
    if (!sample.present) {
      reset();
      return events;
    }
    if (last_primary_.has_value()) {
      events.primary_pressed = advanced(*last_primary_, sample.primary_button_seq);
    }
    if (last_secondary_.has_value()) {
      events.secondary_pressed = advanced(*last_secondary_, sample.secondary_button_seq);
    }
    last_primary_ = sample.primary_button_seq;
    last_secondary_ = sample.secondary_button_seq;
    return events;
  }

 private:
  static bool advanced(std::uint8_t previous, std::uint8_t current) {
    const auto delta = static_cast<std::uint8_t>(current - previous);
    // A real latest-only advance is small and positive.  A large modular jump
    // is a browser reload that restarted its sequence at zero, so establish a
    // new baseline without emitting a phantom operator action.
    return delta > 0u && delta <= 127u;
  }

  std::optional<std::uint8_t> last_primary_;
  std::optional<std::uint8_t> last_secondary_;
};

}  // namespace openarm_vr
