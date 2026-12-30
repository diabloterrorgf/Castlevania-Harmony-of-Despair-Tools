/**
 * @file        apu/sdl3/sdl3_audio_driver.h
 * @brief       The SDL3 audio driver and the rexapu-sdl3 provider (private to the module)
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <memory>
#include <string>

#include <rex/apu/audio_driver.h>
#include <rex/driver_context.h>
#include <rex/driver_registration.h>
#include <rex/driver_module.h>

#include "apu/sdl3/output_switch.h"

namespace rex::apu::sdl3 {

/** Plays through one SDL3 audio stream, on the default playback device or the chosen one. */
class SDL3AudioDriver final : public IAudioDriver {
 public:
  SDL3AudioDriver();
  std::string_view GetName() const override;
  [[nodiscard]] Result<void> Initialize(IDriverContext& context) override;
  void Shutdown() override;

  [[nodiscard]] Result<u32> OpenDevice(u32 channels, AudioFill fill) override;
  void CloseDevice() override;
  bool IsDeviceLost() const override;
  bool Follow(u32 channels, AudioOutput& output) override;

 private:
  /** The setting's text: the device the player chose. */
  std::string GetWanted() const;

  IDriverContext* context_ = nullptr;
  std::unique_ptr<IPlayback> playback_;
  mutable OutputSwitch switch_;
};

/** The module that registers the SDL3 audio driver under the name "sdl3". */
class SDL3AudioProvider final : public Module, public IDriverModule {
 public:
  REX_MODULE_NAME("rexapu-sdl3")
  REX_SERVES(::rex::IDriverModule)

  [[nodiscard]] Result<void> Connect(IInterfaceFactory& factory) override;
  std::span<const DriverRegistration> GetDrivers() const override;
};

}  // namespace rex::apu::sdl3
