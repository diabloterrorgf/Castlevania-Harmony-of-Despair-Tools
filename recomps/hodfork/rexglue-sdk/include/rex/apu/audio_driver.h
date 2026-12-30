/**
 * @file        apu/audio_driver.h
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <span>
#include <string>
#include <vector>

#include <rex/driver.h>
#include <rex/memory/host.h>
#include <rex/result.h>
#include <rex/types.h>
#include <rex/utility.h>

namespace rex::apu {

/** The tag of audio emulation and the audio drivers. The audio provider names it "APU". */
inline constexpr memory::Tag kAPU{4};

/** A submitted frame holds 6 channels one after another, 256 samples each at 48 kHz. */
inline constexpr u32 kAudioFrameChannels = 6;
inline constexpr u32 kAudioChannelSamples = 256;
inline constexpr u32 kAudioSampleRate = 48000;
inline constexpr u32 kAudioFrameSamples = kAudioFrameChannels * kAudioChannelSamples;

/**
 * Fills the samples the device is about to play. The device calls it from its own thread.
 *
 * @param samples Interleaved 48 kHz f32 in host byte order, written in full.
 */
using AudioFill = MoveOnlyFunction<void(std::span<f32> samples, u32 channels)>;

/** HoD fork: an output device the player can choose (apu.output_device). */
struct AudioDevice {
  std::string id;   /**< The value for apu.output_device: a Windows endpoint id, elsewhere the name. */
  std::string name; /**< Unlike every other name of the list. */
  bool operator==(const AudioDevice&) const = default;
};

/** HoD fork: what plays now, and what the player could choose. */
struct AudioOutput {
  enum class State : u8 {
    kDefault, /**< The system's default device was asked for. */
    kChosen,  /**< The chosen device plays. */
    kMissing, /**< The chosen device is not there: the default one plays until it is back. */
    kFailed,  /**< The chosen device did not open: the default one plays, it is tried again. */
  };
  std::vector<AudioDevice> devices; /**< By name. Empty when the driver has no list. */
  AudioDevice chosen;               /**< The device asked for, there or not. Empty: the default. */
  State state = State::kDefault;
  u32 channels = 0; /**< The channel count that plays, 0 while no device is open. */
  bool operator==(const AudioOutput&) const = default;
};

/** An audio device that pulls samples through its AudioFill. The mix thread makes the calls. */
class IAudioDriver : public IDriver {
 public:
  /**
   * Opens the default output device and starts it playing.
   *
   * @param channels The channel count wanted, 6 or 2.
   * @param fill Called for every buffer the device needs. It stays valid until CloseDevice returns.
   * @return The channel count the device plays, 6 or 2, or an error when no device opens.
   */
  [[nodiscard]] virtual Result<u32> OpenDevice(u32 channels, AudioFill fill) = 0;

  /** Closes the device. Returns once no call to the fill is running and none starts again. */
  virtual void CloseDevice() = 0;

  virtual bool IsDeviceLost() const = 0;

  /**
   * HoD fork: goes over to the device that should play now when that is another one (the setting
   * changed, the chosen device went or came back). The mix plays on through the change: the fill
   * given to OpenDevice serves the new device. Called often, also while no device is open.
   *
   * @param channels The channel count wanted, 6 or 2.
   * @param output Written when it changed.
   * @return True when it changed.
   */
  virtual bool Follow(u32 channels, AudioOutput& output) {
    (void)channels;
    (void)output;
    return false;
  }
};

}  // namespace rex::apu
