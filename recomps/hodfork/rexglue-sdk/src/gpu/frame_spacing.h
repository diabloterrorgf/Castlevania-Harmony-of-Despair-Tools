/**
 * @file        gpu/frame_spacing.h
 * @brief       How evenly the pictures come, for comparisons (OpenHoD fork): gpu.log_frame_times.
 */

#pragma once

#include <algorithm>
#include <array>
#include <chrono>
#include <optional>

#include <rex/types.h>

namespace rex::gpu {

/** The times between title frames, summed up in parts of kPart. One caller at a time. */
class FrameSpacing {
 public:
  using Clock = std::chrono::steady_clock;
  static constexpr auto kPart = std::chrono::seconds(10);
  /** Half a picture late, two, three and six pictures' time at 60 a second. */
  static constexpr std::array<f64, 4> kLongMs = {25.0, 33.4, 50.1, 100.1};

  struct Part {
    u32 frames = 0;       /**< Frames that came in this part. */
    f64 seconds = 0.0;
    f64 longest_ms = 0.0; /**< The longest time from one frame to the next. */
    std::array<u32, kLongMs.size()> longer{}; /**< Frames that took longer than kLongMs. */
  };

  /** Counts a frame. Returns the part when this frame ended it. */
  std::optional<Part> Count(Clock::time_point now) {
    if (!begun_) {
      begun_ = true, first_ = last_ = now, part_ = {};
      return std::nullopt;
    }
    const f64 ms = std::chrono::duration<f64, std::milli>(now - last_).count();
    last_ = now;
    ++part_.frames;
    part_.longest_ms = std::max(part_.longest_ms, ms);
    for (size_t i = 0; i < kLongMs.size(); ++i) {
      part_.longer[i] += ms > kLongMs[i];
    }
    if (now - first_ < kPart) {
      return std::nullopt;
    }
    Part done = part_;
    done.seconds = std::chrono::duration<f64>(now - first_).count();
    first_ = now, part_ = {};
    return done;
  }

  /** The next frame begins anew. */
  void Stop() { begun_ = false; }

 private:
  bool begun_ = false;
  Clock::time_point first_, last_;
  Part part_;
};

}  // namespace rex::gpu
