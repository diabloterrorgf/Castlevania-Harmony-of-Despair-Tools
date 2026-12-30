/**
 * @file        progress_board.h
 * @brief       Progress lines of background work for the overlay (OpenHoD fork: shader pre-compile)
 *
 * A producer on any thread posts a line (text and an optional bar); the UI's native overlay draws
 * the lines top-left. Kept in base so any module can post without depending on the UI.
 */

#pragma once

#include <array>
#include <atomic>
#include <chrono>
#include <deque>
#include <mutex>
#include <string>
#include <string_view>
#include <vector>

#include <rex/platform.h>
#include <rex/types.h>

namespace rex {

struct ProgressLine {
  std::string id;
  std::string text;
  f32 fraction = -1.0f; /**< 0 to 1 draws a bar under the text; below 0 draws none. */
};

/** The progress lines shown over the game. Any thread. */
class REX_API ProgressBoard {
 public:
  using Clock = std::chrono::steady_clock;

  /** The board the overlay draws. */
  static ProgressBoard& Get();

  /** Sets or replaces the line `id` until Finish or Remove. fraction is clamped to 1. */
  void Set(std::string_view id, std::string text, f32 fraction);
  /** Replaces the line `id` with a final text, shown for `seconds` (no bar), then removed. */
  void Finish(std::string_view id, std::string text, f64 seconds, Clock::time_point now = Clock::now());
  void Remove(std::string_view id);
  void Clear();

  /** True while a line may show. Cheap: the overlay checks it every frame. */
  bool HasContent() const;

  /** The lines showing at `now`, in the order first set; finished lines past their time are dropped. */
  std::vector<ProgressLine> Snapshot(Clock::time_point now = Clock::now());

 private:
  struct Entry {
    ProgressLine line;
    bool finished = false;
    Clock::time_point until{};
  };
  Entry* Find(std::string_view id);  // with mutex_ held
  void Publish();                    // with mutex_ held

  mutable std::mutex mutex_;
  std::deque<Entry> entries_;
  std::atomic<bool> content_{false};
};

/**
 * Estimates the time left of a running job from how its progress moves, as the Nioh fix's overlay
 * does: samples once a second over the last `window_seconds`; an estimate appears once 6 samples
 * span 5 s and moved forward, and it is re-estimated only when the value moved past the last
 * estimate. Not thread safe: one owner.
 */
class REX_API TimeLeftEstimator {
 public:
  using Clock = std::chrono::steady_clock;

  explicit TimeLeftEstimator(f64 window_seconds = 30.0) : window_(window_seconds) {}

  /** Starts over (a new job or a new total). */
  void Reset();

  /**
   * Adds a sample (at most one a second counts) and returns the text " - about hh:mm:ss left", or
   * "" while there is no estimate or progress has reached total.
   */
  std::string Update(f64 progress, f64 total, Clock::time_point now = Clock::now());

 private:
  static constexpr size_t kSamples = 64;
  f64 window_;
  f64 total_ = -1.0;
  std::array<Clock::time_point, kSamples> time_{};
  std::array<f64, kSamples> value_{};
  size_t oldest_ = 0;
  size_t count_ = 0;
  Clock::time_point next_sample_{};
  f64 estimated_at_ = -1.0;
  Clock::time_point end_{};
  bool has_end_ = false;
  std::string text_;
};

}  // namespace rex
