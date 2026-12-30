/**
 * @file        apu/sdl3/output_switch.h
 * @brief       HoD fork (OpenHoD, T-recomp-fork-sound-output-device): which output device plays, and
 *              the change from one to another while the mix plays on (private to the module)
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <chrono>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include <rex/apu/audio_driver.h>

namespace rex::apu::sdl3 {

/** What the switch needs of the sound library. SDL3 in the driver, made-up devices in the tests. */
class IPlayback {
 public:
  struct Listed {
    u32 handle = 0; /**< Never 0, and higher for a device that was found later. */
    std::string name;
  };
  struct Opened {
    void* stream = nullptr;
    u32 channels = 0;
  };

  virtual ~IPlayback() = default;

  /** The output devices there now, by handle; nothing when they can't be listed. */
  virtual std::optional<std::vector<Listed>> List() = 0;
  /** The system's own ids and names of them, in the order the library found them. Nothing where a
   * device has no id but its name. */
  virtual std::optional<std::vector<AudioDevice>> Endpoints() = 0;
  /** The name of a device that is not there, by its id; empty when it is unknown. */
  virtual std::string NameOf(const std::string& id) = 0;

  /** Opens a device (0: the system's default, followed when that changes) and starts it. */
  virtual Result<Opened> Open(u32 handle, u32 channels, AudioFill fill) = 0;
  /** Returns once its fill is not running and never runs again. */
  virtual void Close(void* stream) = 0;
  /** True when the stream has no device any more. */
  virtual bool IsDead(void* stream) = 0;
};

/** Called from one thread; the fills run on the library's own threads. */
class OutputSwitch {
 public:
  using Clock = std::chrono::steady_clock;

  /** Each way of a change: the old device goes silent, then the new one gets loud. */
  static constexpr u32 kFadeFrames = kAudioSampleRate / 100;
  /** How long a device that did not open is left alone. */
  static constexpr auto kRetry = std::chrono::seconds(5);

  explicit OutputSwitch(IPlayback& playback);
  ~OutputSwitch();

  Result<u32> Open(u32 channels, AudioFill fill, std::string_view wanted, Clock::time_point now);
  void Close();
  bool IsLost();
  /** IAudioDriver::Follow, with the setting's text. */
  bool Follow(u32 channels, std::string_view wanted, Clock::time_point now, AudioOutput& output);

 private:
  struct Voice;
  struct Entry {
    u32 handle = 0;
    std::string listed; /**< Its name as the library has it. */
    AudioDevice device;
    bool guessed = false; /**< No endpoint was found for it yet. */
  };

  void Refresh(Clock::time_point now);
  const Entry* Find(std::string_view wanted) const;
  bool IsListed(u32 handle) const;
  bool MayOpen(u32 handle, Clock::time_point now) const;
  void Want(std::string_view wanted);
  /** The device that should play now: 0 for the default. */
  u32 Target(Clock::time_point now) const;
  Result<std::unique_ptr<Voice>> Start(u32 handle, u32 channels, bool silent);
  bool Change(u32 handle, u32 channels, Clock::time_point now);
  void Tell();
  AudioOutput Describe();

  IPlayback& playback_;
  AudioFill fill_;
  std::unique_ptr<Voice> voice_;
  std::string wanted_;
  std::string told_; /**< The last log line. */
  std::vector<u32> handles_;
  bool have_list_ = false;
  Clock::time_point look_again_{};
  std::vector<Entry> entries_;
  std::map<std::string, std::string> names_; /**< Every device seen: id -> name. */
  std::map<u32, Clock::time_point> failed_;  /**< Did not open: not before this time again. */
  AudioOutput output_;
  bool output_given_ = false;
};

}  // namespace rex::apu::sdl3
