// OpenHoD: an SDK input driver whose pads come from a Feed: the software pads of a test start (driver.cpp) and the touch
// controls of a phone (../touchpad/touchpad.cpp).
#pragma once

#include <string>
#include <string_view>
#include <vector>

#include <rex/hid/input_driver.h>
#include <rex/hid/input_system.h>

#include "feed.h"

namespace hod::softpad {

inline rex::Error Gone() { return rex::Error(rex::ErrorCategory::kNotFound, "the pad is unplugged"); }

inline rex::hid::PadState ToSdk(const State& s) {
  rex::hid::PadState out;
  out.buttons = s.buttons;
  out.left_trigger = s.lt;
  out.right_trigger = s.rt;
  out.thumb_lx = s.lx;
  out.thumb_ly = s.ly;
  out.thumb_rx = s.rx;
  out.thumb_ry = s.ry;
  return out;
}

// numbered: a pad's id says its slot, so it keeps its number after a replug. Else the SDK gives it the next free one, and never
// takes it for a real pad on the same slot.
class FeedDriver : public rex::hid::IInputDriver {
 public:
  FeedDriver(Feed& feed, std::string_view name, std::string_view pad_name, bool numbered)
      : feed_(feed), name_(name), pad_name_(pad_name), numbered_(numbered) {}

  std::string_view GetName() const override { return name_; }

  rex::u64 GetDeviceRevision() const override { return feed_.Revision(); }

  void EnumerateDevices(std::vector<rex::hid::PadDevice>& out) override {
    out.clear();
    for (const uint32_t id : feed_.Ids()) {
      rex::hid::PadDevice pad;
      pad.id = rex::hid::PadDeviceID{id};
      pad.name = numbered_ ? std::string(pad_name_) + " " + std::to_string(id) : std::string(pad_name_);
      pad.info.type = rex::hid::PadType::kX360;
      // (a pad the SDK has a user for says its id as its slot, so it keeps its number after a replug)
      if (numbered_ && id <= rex::hid::IInputSystem::kMaxUsers) pad.identity.xinput_slot = static_cast<rex::i32>(id) - 1;
      out.push_back(std::move(pad));
    }
  }

  rex::Result<rex::hid::PadState> GetDeviceState(rex::hid::PadDeviceID id) override {
    State s;
    if (!feed_.Read(static_cast<uint32_t>(id.value), &s)) return std::unexpected(Gone());
    return ToSdk(s);
  }

  rex::Result<rex::hid::PadCapabilities> GetDeviceCapabilities(rex::hid::PadDeviceID id) override {
    State s;
    if (!feed_.Read(static_cast<uint32_t>(id.value), &s)) return std::unexpected(Gone());
    rex::hid::PadCapabilities c;
    c.supported = ToSdk({0xF7FF, 0xFF, 0xFF, -1, -1, -1, -1});   // (every button and axis at its full resolution)
    c.motors = {0xFFFF, 0xFFFF};
    return c;
  }

  rex::Result<void> SetDeviceVibration(rex::hid::PadDeviceID id, const rex::hid::PadVibration&) override {
    State s;
    if (!feed_.Read(static_cast<uint32_t>(id.value), &s)) return std::unexpected(Gone());
    return {};   // (it has no motors)
  }

  rex::u16 TakeDevicePresses(rex::hid::PadDeviceID id) override { return feed_.TakePresses(static_cast<uint32_t>(id.value)); }

  bool TakeDeviceExtremes(rex::hid::PadDeviceID id, rex::hid::PadState& out) override {
    State s;
    if (!feed_.TakeExtremes(static_cast<uint32_t>(id.value), &s)) return false;
    out = ToSdk(s);
    return true;
  }

 private:
  Feed& feed_;
  std::string_view name_, pad_name_;
  bool numbered_;
};

}  // namespace hod::softpad
