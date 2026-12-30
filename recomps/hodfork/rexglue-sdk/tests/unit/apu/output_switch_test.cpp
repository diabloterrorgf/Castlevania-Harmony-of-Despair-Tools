/**
 * @file        tests/unit/apu/output_switch_test.cpp
 * @brief       HoD fork: the chosen output device, with made-up devices that come, go and fail
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "apu/sdl3/output_switch.h"

namespace {

using rex::apu::AudioDevice;
using rex::apu::AudioFill;
using rex::apu::AudioOutput;
using rex::apu::sdl3::IPlayback;
using rex::apu::sdl3::OutputSwitch;
using State = AudioOutput::State;
using Clock = OutputSwitch::Clock;
using rex::f32;
using rex::u32;

constexpr u32 kChunk = 192;  // frames a device asks for at once, less than a fade

/** Output devices in memory. An open one asks for sound on a thread of its own, also after it was
 * unplugged, as SDL's do. */
class MadeUp final : public IPlayback {
 public:
  struct Stream {
    u32 handle = 0;
    u32 channels = 0;
    AudioFill fill;
    std::atomic<bool> stop{false};
    std::thread thread;
  };

  std::vector<Listed> listed;
  std::vector<AudioDevice> endpoints;
  bool has_ids = true;
  std::map<std::string, std::string> known;
  std::map<u32, u32> stereo;       // handle -> 1: it plays 2 channels
  std::map<u32, bool> refuses;     // handle -> it does not open
  std::map<u32, bool> mute;        // handle -> it opens and never asks for sound
  std::chrono::milliseconds slow{0};
  int opens = 0;
  int open_now = 0;
  int endpoint_calls = 0;

  std::mutex heard_mutex;
  std::map<u32, std::vector<f32>> heard;  // handle -> the first channel

  std::optional<std::vector<Listed>> List() override { return listed; }
  std::optional<std::vector<AudioDevice>> Endpoints() override {
    ++endpoint_calls;
    return has_ids ? std::optional(endpoints) : std::nullopt;
  }
  std::string NameOf(const std::string& id) override { return known[id]; }

  rex::Result<Opened> Open(u32 handle, u32 channels, AudioFill fill) override {
    ++opens;
    std::this_thread::sleep_for(slow);
    if (refuses[handle]) {
      return rex::Err<Opened>(rex::ErrorCategory::kPlatform, "refused");
    }
    auto stream = std::make_unique<Stream>();
    stream->handle = handle;
    stream->channels = stereo[handle] ? 2 : channels;
    stream->fill = std::move(fill);
    if (!mute[handle]) {
      stream->thread = std::thread([this, raw = stream.get()] {
        std::vector<f32> samples(size_t{kChunk} * raw->channels);
        while (!raw->stop) {
          raw->fill(samples, raw->channels);
          {
            std::lock_guard lock(heard_mutex);
            auto& out = heard[raw->handle];
            for (u32 i = 0; i < kChunk; ++i) {
              out.push_back(samples[size_t{i} * raw->channels]);
            }
          }
          std::this_thread::sleep_for(std::chrono::milliseconds(1));
        }
      });
    }
    ++open_now;
    const u32 plays = stream->channels;
    return Opened{stream.release(), plays};
  }
  void Close(void* stream) override {
    std::unique_ptr<Stream> owned(static_cast<Stream*>(stream));
    owned->stop = true;
    if (owned->thread.joinable()) {
      owned->thread.join();
    }
    --open_now;
  }
  bool IsDead(void*) override { return false; }

  std::vector<f32> Heard(u32 handle) {
    std::lock_guard lock(heard_mutex);
    return heard[handle];
  }
  void Forget() {
    std::lock_guard lock(heard_mutex);
    heard.clear();
  }
};

/** The mix: ones. Notes the longest time nobody asked and whether two devices ever asked at once. */
struct Mix {
  std::atomic<int> inside{0};
  std::atomic<bool> twice{false};
  std::atomic<long long> longest_us{0};
  std::atomic<long long> last_us{0};

  static long long Now() {
    return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now().time_since_epoch())
        .count();
  }
  AudioFill Fill() {
    return [this](std::span<f32> samples, u32) {
      if (inside.fetch_add(1) != 0) {
        twice = true;
      }
      const long long now = Now();
      if (const long long last = last_us.exchange(now); last && now - last > longest_us) {
        longest_us = now - last;
      }
      std::ranges::fill(samples, 1.0f);
      inside.fetch_sub(1);
    };
  }
};

struct Fixture {
  MadeUp devices;
  Mix mix;
  OutputSwitch out{devices};
  AudioOutput now;
  Clock::time_point time = Clock::now();

  Fixture() {
    devices.listed = {{7, "Speakers"}, {11, "Headphones"}};
    devices.endpoints = {{"{s}", "Speakers"}, {"{h}", "Headphones"}};
  }
  void Open(std::string_view wanted) { REQUIRE(out.Open(6, mix.Fill(), wanted, time)); }
  bool Follow(std::string_view wanted) { return out.Follow(6, wanted, time, now); }
  /** Until this device plays the mix at full level. */
  void Play(u32 handle) {
    const auto end = Clock::now() + std::chrono::seconds(5);
    while (Clock::now() < end) {
      const std::vector<f32> heard = devices.Heard(handle);
      if (heard.size() > 1000 && heard.back() == 1.0f) {
        return;
      }
      std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    FAIL("device " << handle << " does not play");
  }
  void Unplug(u32 handle, std::string_view id) {
    std::erase_if(devices.listed, [&](const auto& one) { return one.handle == handle; });
    std::erase_if(devices.endpoints, [&](const auto& one) { return one.id == id; });
  }
};

/** Zeros, then a way up without a step, then ones. */
bool RisesOnce(const std::vector<f32>& samples) {
  if (samples.empty() || samples.front() != 0.0f || samples.back() != 1.0f) {
    return false;
  }
  for (size_t i = 1; i < samples.size(); ++i) {
    const f32 step = samples[i] - samples[i - 1];
    if (step < 0.0f || step > 0.01f) {
      return false;
    }
  }
  return true;
}

bool FallsOnce(std::vector<f32> samples) {
  std::ranges::reverse(samples);
  return RisesOnce(samples);
}

}  // namespace

REX_TEST_CASE_METHOD(Fixture, "a change of the output device plays on without a stop or a step", "[apu][output]") {
  devices.slow = std::chrono::milliseconds(500);
  Open("");
  CHECK(Follow(""));
  CHECK(now.state == State::kDefault);
  CHECK(now.channels == 6);
  REQUIRE(now.devices.size() == 2);
  CHECK(now.devices[0] == AudioDevice{"{h}", "Headphones"});
  CHECK(now.devices[1] == AudioDevice{"{s}", "Speakers"});
  CHECK_FALSE(Follow(""));
  Play(0);

  CHECK(Follow("{h}"));
  CHECK(now.state == State::kChosen);
  CHECK(now.chosen == AudioDevice{"{h}", "Headphones"});
  Play(11);
  CHECK(devices.open_now == 1);
  CHECK(FallsOnce(devices.Heard(0)));
  CHECK(RisesOnce(devices.Heard(11)));
  CHECK_FALSE(mix.twice);
  CHECK(mix.longest_us < 300'000);  // (opening it took 500 ms: the old one played meanwhile)

  devices.Forget();
  devices.stereo[7] = 1;
  CHECK(Follow("{S}"));  // (an id in other letters is the same)
  CHECK(now.channels == 2);
  Play(7);
  CHECK(FallsOnce(devices.Heard(11)));
  CHECK(RisesOnce(devices.Heard(7)));

  CHECK(Follow("default"));
  CHECK(now.state == State::kDefault);
  CHECK(now.chosen == AudioDevice{});
  CHECK_FALSE(mix.twice);
}

REX_TEST_CASE_METHOD(Fixture, "an unplugged output device: the default one plays until it is back", "[apu][output]") {
  Open("{h}");
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kChosen);
  Play(11);
  Unplug(11, "{h}");
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kMissing);
  CHECK(now.chosen == AudioDevice{"{h}", "Headphones"});
  CHECK(now.devices.size() == 1);
  CHECK(now.channels == 6);
  CHECK_FALSE(out.IsLost());
  Play(0);
  CHECK(RisesOnce(devices.Heard(0)));
  const int opens = devices.opens;
  for (int i = 0; i < 50; ++i) {
    CHECK_FALSE(Follow("{h}"));
  }
  CHECK(devices.opens == opens);

  devices.listed.push_back({15, "Headphones"});  // (back: a new handle, the same id)
  devices.endpoints.push_back({"{h}", "Headphones"});
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kChosen);
  Play(15);
  CHECK(RisesOnce(devices.Heard(15)));
  CHECK_FALSE(mix.twice);
  CHECK(mix.longest_us < 300'000);
}

REX_TEST_CASE_METHOD(Fixture, "an output device that is not there at the start", "[apu][output]") {
  devices.known["{gone}"] = "Old headset";
  Open("{gone}");
  CHECK(Follow("{gone}"));
  CHECK(now.state == State::kMissing);
  CHECK(now.chosen == AudioDevice{"{gone}", "Old headset"});
  CHECK(now.devices.size() == 2);
  CHECK(devices.opens == 1);
  CHECK(Follow("{never seen}"));
  CHECK(now.chosen == AudioDevice{"{never seen}", ""});
}

REX_TEST_CASE_METHOD(Fixture, "two output devices with one name are told apart", "[apu][output]") {
  devices.listed = {{3, "TV"}, {4, "TV"}, {5, "Speakers"}};
  devices.endpoints = {{"{b}", "TV"}, {"{a}", "TV"}, {"{s}", "Speakers"}};
  Open("{a}");
  CHECK(Follow("{a}"));
  CHECK(now.devices == std::vector<AudioDevice>{{"{s}", "Speakers"}, {"{a}", "TV"}, {"{b}", "TV (2)"}});
  Play(4);  // (the second one the library found)
  CHECK(devices.Heard(3).empty());

  // The other one goes and comes back: the one that stayed is still itself.
  Unplug(3, "{b}");
  CHECK(Follow("{a}"));
  CHECK(now.state == State::kChosen);
  devices.listed.push_back({9, "TV"});
  devices.endpoints.insert(devices.endpoints.begin(), {"{b}", "TV"});
  CHECK(Follow("{a}"));
  CHECK(now.state == State::kChosen);
  CHECK(devices.opens == 1);
  devices.Forget();
  CHECK(Follow("{b}"));
  Play(9);
}

REX_TEST_CASE_METHOD(Fixture, "output devices without ids are known by their names", "[apu][output]") {
  devices.has_ids = false;
  devices.listed = {{3, "TV"}, {4, "TV"}};
  Open("TV (2)");
  CHECK(Follow("TV (2)"));
  CHECK(now.state == State::kChosen);
  CHECK(now.devices == std::vector<AudioDevice>{{"TV", "TV"}, {"TV (2)", "TV (2)"}});
  Play(4);
  const int calls = devices.endpoint_calls;
  time += std::chrono::seconds(10);
  CHECK_FALSE(Follow("TV (2)"));
  CHECK(devices.endpoint_calls == calls);

  // The first one goes: the chosen one stays itself. A new one of that name doesn't take its place.
  Unplug(3, "");
  CHECK(Follow("TV (2)"));
  devices.listed.push_back({8, "TV"});
  devices.listed.push_back({9, "TV"});
  CHECK(Follow("TV (2)"));
  CHECK(now.state == State::kChosen);
  CHECK(now.devices ==
        std::vector<AudioDevice>{{"TV", "TV"}, {"TV (2)", "TV (2)"}, {"TV (3)", "TV (3)"}});
  CHECK(devices.opens == 1);
}

REX_TEST_CASE_METHOD(Fixture, "a second device with the chosen one's name", "[apu][output]") {
  devices.has_ids = false;
  devices.listed = {{3, "Headset"}};
  Open("Headset");
  CHECK(Follow("Headset"));
  devices.listed.push_back({6, "Headset"});
  CHECK(Follow("Headset"));
  CHECK(now.chosen.id == "Headset");
  CHECK(now.devices ==
        std::vector<AudioDevice>{{"Headset", "Headset"}, {"Headset (2)", "Headset (2)"}});
  CHECK(devices.opens == 1);  // (the first one plays on)

  // The chosen one goes: the other one is not it.
  Unplug(3, "");
  CHECK(Follow("Headset"));
  CHECK(now.state == State::kMissing);
  CHECK(now.chosen == AudioDevice{"Headset", "Headset"});
  CHECK(now.devices == std::vector<AudioDevice>{{"Headset (2)", "Headset (2)"}});
  Play(0);
}

REX_TEST_CASE_METHOD(Fixture, "an output device that asks for no sound at the start", "[apu][output]") {
  devices.mute[11] = true;
  Open("{h}");
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kFailed);
  CHECK(devices.open_now == 1);
  Play(0);
}

REX_TEST_CASE_METHOD(Fixture, "the endpoints can't be read once", "[apu][output]") {
  const auto all = std::exchange(devices.endpoints, {});
  Open("{h}");
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kMissing);
  devices.endpoints = all;
  time += std::chrono::seconds(2);
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kChosen);
}

REX_TEST_CASE_METHOD(Fixture, "an output device whose endpoint is found later", "[apu][output]") {
  devices.endpoints = {{"{s}", "Speakers"}};
  Open("{h}");
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kMissing);
  devices.endpoints.push_back({"{h}", "Headphones"});
  CHECK_FALSE(Follow("{h}"));
  time += std::chrono::seconds(2);
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kChosen);
}

REX_TEST_CASE_METHOD(Fixture, "an output device that does not open is tried again, not all the time", "[apu][output]") {
  devices.refuses[11] = true;
  Open("{h}");
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kFailed);
  CHECK(now.chosen.name == "Headphones");
  const int opens = devices.opens;
  time += std::chrono::seconds(4);
  CHECK_FALSE(Follow("{h}"));
  CHECK(devices.opens == opens);
  time += std::chrono::seconds(2);
  CHECK_FALSE(Follow("{h}"));
  CHECK(devices.opens == opens + 1);
  Play(0);

  devices.refuses[11] = false;
  CHECK(Follow(""));
  CHECK(Follow("{h}"));  // (chosen again: at once)
  CHECK(now.state == State::kChosen);

  // From one chosen device to one that does not open: the default one plays.
  devices.refuses[7] = true;
  CHECK(Follow("{s}"));
  CHECK(now.state == State::kFailed);
  CHECK(devices.open_now == 1);
  Play(0);

  // One that opens and never asks for sound.
  devices.refuses[7] = false;
  devices.mute[7] = true;
  time += std::chrono::seconds(6);
  Follow("{s}");
  CHECK(now.state == State::kFailed);
  Play(0);
  CHECK(devices.open_now == 1);
}

REX_TEST_CASE_METHOD(Fixture, "no output device at all", "[apu][output]") {
  Open("{h}");
  CHECK(Follow("{h}"));
  devices.listed.clear();
  devices.endpoints.clear();
  devices.refuses[0] = true;
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kMissing);
  CHECK(out.IsLost());  // (the audio system closes it and mixes on its own clock)
  out.Close();
  CHECK_FALSE(out.IsLost());
  CHECK_FALSE(out.Open(6, mix.Fill(), "{h}", time));
  CHECK(Follow("{h}"));
  CHECK(now.channels == 0);
  devices.refuses[0] = false;
  devices.listed = {{20, "Headphones"}};
  devices.endpoints = {{"{h}", "Headphones"}};
  CHECK(out.Open(6, mix.Fill(), "{h}", time));
  CHECK(Follow("{h}"));
  CHECK(now.state == State::kChosen);
}
