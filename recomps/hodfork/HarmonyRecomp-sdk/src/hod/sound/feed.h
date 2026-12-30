// openhod: the sound feed (B-fork-sound-underruns, T-recomp-fork-sound-feed): the two threads that fill the sound queue come first, and
// the log says when the queue was empty.
//
// The SDK's Audio Worker (apu.cpp WorkerMain) calls the game's render callback (sub_8267DF08) once per 256-sample frame
// (5.33 ms); the callback waits for the game's own sound thread (entry sub_8267AAA8), which makes the frame, and submits
// it. apu.max_queued_frames (8) frames are queued ahead, 42.7 ms. The game asks for a raised priority for its sound
// thread, which the SDK ignores (runtime.ignore_thread_priorities), and the worker has none, so on a busy PC either came
// more than 42.7 ms late and the mixer played silence. Both raise themselves here (platform/threadpriority.h); the
// queue, and so the delay, stay. Each frame also takes the sound library's processing lock. Two functions other threads
// call take it too (sub_826700F8, which ends a voice, and sub_8265E958, which raises its caller itself on the console):
// while they run, their caller is raised, or a busy PC would let it sleep with the lock.
// HOD_SOUND_PRIORITY=0 raises nothing (to compare in a test). Off beside the HoD proxy and without title update 2.
#pragma once

#include <algorithm>
#include <cstdint>
#include <format>
#include <string>

namespace rex::apu {
class IAudioSystem;
}

namespace hod::sound {

inline constexpr int64_t kWindowUs = 30'000'000;   // (a log line every 30 s of a stage)
inline constexpr double kPeriodMs = 256 * 1000.0 / 48000;

// What the log says about a stretch of play. Not thread safe.
class FeedWatch {
 public:
  // One render callback: from when to when it ran (the time in it is the wait for the game's sound thread).
  void OnFrame(int64_t begin_us, int64_t end_us) {
    if (last_end_us_ >= 0) gap_us_ = std::max(gap_us_, begin_us - last_end_us_);
    wait_us_ = std::max(wait_us_, end_us - begin_us);
    last_end_us_ = end_us;
    ++frames_;
  }
  // Starts a stretch. underruns: the SDK's count of empty periods since the start of the game.
  void Start(uint64_t underruns, int64_t now_us) {
    underruns_ = underruns;
    start_us_ = now_us;
    gap_us_ = wait_us_ = 0;
    frames_ = 0;
  }
  bool Due(int64_t now_us) const { return now_us - start_us_ >= kWindowUs; }
  uint64_t Empty(uint64_t underruns) const { return underruns > underruns_ ? underruns - underruns_ : 0; }
  // The line of the stretch since the last Start or Take; the next one starts.
  std::string Take(const char* where, uint64_t underruns, int64_t now_us) {
    const uint64_t n = Empty(underruns);
    std::string line = std::format(
        "sound: {}, {:.1f} s: {} empty period(s) ({:.0f} ms of silence), {} frame(s), longest time between two frames {:.1f} ms, "
        "longest wait for the game's sound thread {:.1f} ms",
        where, (now_us - start_us_) / 1e6, n, n * kPeriodMs, frames_, gap_us_ / 1e3, wait_us_ / 1e3);
    Start(underruns, now_us);
    return line;
  }

 private:
  uint64_t underruns_ = 0, frames_ = 0;
  int64_t start_us_ = 0, last_end_us_ = -1, gap_us_ = 0, wait_us_ = 0;
};

// Once, after the audio system exists and before the game runs (feed_game.cpp).
void Arm(rex::apu::IAudioSystem* audio, bool title_update);

}  // namespace hod::sound
