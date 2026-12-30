/**
 * @file        tests/unit/apu/sdl3_audio_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#define SDL_MAIN_HANDLED
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>

#include <rex/apu/audio_driver.h>
#include <rex/apu/audio_system.h>
#include <rex/logging/logger.h>
#include <rex/platform/process.h>
#include <rex/settings_registry.h>

#include "base/driver_context.h"
#include "base/module_group.h"
#include "base/module_registration.h"

namespace {

struct Fixture {
  Fixture() {
#if REX_PLATFORM_ANDROID
    SKIP("SDL needs the app's Java side on Android");
#endif
    rex::platform::SetEnvironmentValue("SDL_AUDIO_DRIVER", "dummy");
    REQUIRE(group.Load("rexapu-sdl3").has_value());
    REQUIRE(group.Connect().has_value());
  }

  std::unique_ptr<rex::apu::IAudioDriver> Create() {
    for (const rex::DriverRegistration* registration :
         rex::test::GetRegistrations(group, rex::DriverType::kAudio)) {
      if (registration->name == "sdl3") {
        std::unique_ptr<rex::IDriver> driver = registration->create();
        return std::unique_ptr<rex::apu::IAudioDriver>(
            static_cast<rex::apu::IAudioDriver*>(driver.release()));
      }
    }
    return nullptr;
  }

  rex::ModuleGroup group;
};

}  // namespace

REX_TEST_CASE_METHOD(Fixture, "sdl3 opens 2 or 6 channels", "[apu][sdl3]") {
  auto driver = Create();
  REQUIRE(driver);
  rex::AppDriverContext context(REX_SETTINGS(), REX_LOGGER());
  REQUIRE(driver->Initialize(context).has_value());
  std::atomic<int> pulls{0};
  std::atomic<bool> aligned{true};
  auto channels = driver->OpenDevice(6, [&](std::span<rex::f32> samples, rex::u32 count) {
    if (samples.empty() || samples.size() % count != 0) {
      aligned = false;
    }
    std::ranges::fill(samples, 0.0f);
    ++pulls;
  });
  REQUIRE(channels.has_value());
  CHECK((*channels == 2 || *channels == 6));
  const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(3);
  while (pulls < 5 && std::chrono::steady_clock::now() < end) {
    std::this_thread::sleep_for(std::chrono::milliseconds(5));
  }
  CHECK(pulls >= 5);
  CHECK(aligned);
  driver->CloseDevice();
  driver->Shutdown();
}

REX_TEST_CASE_METHOD(Fixture, "sdl3 does not lose a device that was asked for by name", "[apu][sdl3]") {
  auto driver = Create();
  REQUIRE(driver);
  rex::apu::AudioSettings settings;
  REQUIRE(REX_SETTINGS().Register(settings).has_value());
  rex::AppDriverContext context(REX_SETTINGS(), REX_LOGGER());
  REQUIRE(driver->Initialize(context).has_value());
  int count = 0;
  SDL_AudioDeviceID* ids = SDL_GetAudioPlaybackDevices(&count);
  REQUIRE(ids);
  REQUIRE(count > 0);
  const std::string name = SDL_GetAudioDeviceName(ids[0]);
  SDL_free(ids);
  for (const std::string& wanted : {name, std::string("no such device"), std::string()}) {
    CAPTURE(wanted);
    REQUIRE(REX_SETTINGS().SetText(rex::SettingLayer::kEnvironment, "apu.output_device", wanted).has_value());
    REQUIRE(driver->OpenDevice(2, [](std::span<rex::f32> samples, rex::u32) {
      std::ranges::fill(samples, 0.0f);
    }).has_value());
    CHECK_FALSE(driver->IsDeviceLost());
    driver->CloseDevice();
    CHECK_FALSE(driver->IsDeviceLost());
  }
  // The setting changes while it plays.
  REQUIRE(REX_SETTINGS().SetText("apu.output_device", "").has_value());
  std::atomic<int> pulls{0};
  REQUIRE(driver->OpenDevice(2, [&](std::span<rex::f32> samples, rex::u32) {
    std::ranges::fill(samples, 0.0f);
    ++pulls;
  }).has_value());
  rex::apu::AudioOutput output;
  CHECK(driver->Follow(2, output));
  CHECK(output.state == rex::apu::AudioOutput::State::kDefault);
  CHECK(output.devices.size() == static_cast<size_t>(count));
  REQUIRE(REX_SETTINGS().SetText("apu.output_device", name).has_value());
  CHECK(driver->Follow(2, output));
  CHECK(output.state == rex::apu::AudioOutput::State::kChosen);
  CHECK(output.chosen.name == name);
  const int before = pulls;
  const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(3);
  while (pulls < before + 5 && std::chrono::steady_clock::now() < end) {
    std::this_thread::sleep_for(std::chrono::milliseconds(5));
  }
  CHECK(pulls >= before + 5);
  REQUIRE(REX_SETTINGS().SetText("apu.output_device", "no such device").has_value());
  CHECK(driver->Follow(2, output));
  CHECK(output.state == rex::apu::AudioOutput::State::kMissing);
  CHECK_FALSE(driver->IsDeviceLost());
  driver->CloseDevice();
  driver->Shutdown();
  REX_SETTINGS().Unregister(settings);
}
