/**
 * @file        hid/xinput/xinput_input_driver.h
 * @brief       The XInput input driver and the rexhid-xinput provider (private, Windows only)
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <array>
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <span>
#include <string_view>
#include <thread>

#include <rex/hid/input_driver.h>
#include <rex/hid/pad.h>
#include <rex/platform/dynlib.h>
#include <rex/driver_context.h>
#include <rex/driver_registration.h>
#include <rex/driver_module.h>

#include <windows.h>
#include <xinput.h>

namespace rex::hid::xinput {

/**
 * Pads through XInput. Plug changes are polled every 500 ms, and state comes from XInputGetStateEx
 * so the guide button is reported. XInput has no events, so connected pads are also polled about
 * every millisecond and the buttons that went down in between are kept for TakeDevicePresses: a
 * tap shorter than the title's frame still reaches it (TakeDevicePresses), and so does a stick
 * flick (TakeDeviceExtremes).
 */
class XInputInputDriver final : public IInputDriver {
 public:
  std::string_view GetName() const override;
  [[nodiscard]] Result<void> Initialize(IDriverContext& context) override;
  void Shutdown() override;

  u64 GetDeviceRevision() const override;
  void EnumerateDevices(std::vector<PadDevice>& out) override;
  [[nodiscard]] Result<PadState> GetDeviceState(PadDeviceID id) override;
  [[nodiscard]] Result<PadCapabilities> GetDeviceCapabilities(PadDeviceID id) override;
  [[nodiscard]] Result<void> SetDeviceVibration(PadDeviceID id,
                                                const PadVibration& vibration) override;
  [[nodiscard]] u16 TakeDevicePresses(PadDeviceID id) override;
  [[nodiscard]] bool TakeDeviceExtremes(PadDeviceID id, PadState& out) override;

 private:
  void Poll();
  /** Reads a slot and records its new presses. False when the read failed. */
  bool ReadSlot(u32 slot, XINPUT_STATE& out);
  void PollStates(const std::stop_token& stop);

  platform::DynamicLibrary library_;
  decltype(&XInputGetCapabilities) get_capabilities_ = nullptr;
  decltype(&XInputGetState) get_state_ = nullptr;
  decltype(&XInputGetState) get_state_ex_ = nullptr;
  decltype(&XInputSetState) set_state_ = nullptr;
  std::array<std::atomic<bool>, 4> connected_{};
  std::atomic<u64> revision_{1};
  std::mutex wake_mutex_;
  std::condition_variable_any wake_;
  std::jthread plug_poll_;
  std::mutex state_mutex_;
  std::array<u16, 4> last_buttons_{};
  std::array<u16, 4> presses_{};
  std::array<PadState, 4> extremes_{};
  /**
   * HoD fork: hid.only_pad at Initialize (init-only). 1-4: the 1 ms poll reads only XInput slot
   * only_pad - 1, the pad that feeds the title; 0 reads every connected slot.
   */
  u32 only_pad_ = 0;
  std::jthread state_poll_;
};

class XInputInputProvider final : public Module, public IDriverModule {
 public:
  REX_MODULE_NAME("rexhid-xinput")
  REX_SERVES(::rex::IDriverModule)

  [[nodiscard]] Result<void> Connect(IInterfaceFactory& factory) override;
  std::span<const DriverRegistration> GetDrivers() const override;
};

}  // namespace rex::hid::xinput
