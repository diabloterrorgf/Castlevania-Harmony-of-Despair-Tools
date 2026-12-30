// openhod: the pictures a frame could not draw (T-recomp-fork-enemy-list-past-500). Drawing has no count of its own:
// the layers, the draw vectors and the command lists grow while there is guest memory. When there is none left a picture
// is left out, never half recorded, and counted here: one log line per stage when it starts and one with the totals when
// the stage ends. Header only, so each port's test builds without the others. All calls are thread-safe.
#pragma once

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <string>

#include "port_common.h"

namespace hod::leftout {

enum Why : uint32_t { kLayer, kVector, kLists, kScratch, kVertices, kWhyCount };
inline constexpr const char* kWhyText[kWhyCount] = {
    "no memory for the layer's list", "no memory for the draw vector", "no memory for another command list",
    "no memory for the sorted copy", "the frame's vertex buffers are full"};

inline std::atomic<uint32_t> g_now[kWhyCount]{};       // this frame's
inline std::atomic<uint32_t> g_frames{0}, g_worst{0};  // the stage's: frames that left some out, the most in one
inline std::atomic<uint64_t> g_total{0};

inline void Add(Why why, uint32_t pictures) { g_now[why].fetch_add(pictures, std::memory_order_relaxed); }

// The frame is recorded (the main thread, the workers idle): its count goes to the stage's. Returns it.
inline uint32_t FrameEnd() {
  uint32_t n = 0;
  std::string why;
  for (uint32_t i = 0; i < kWhyCount; i++) {
    const uint32_t k = g_now[i].exchange(0, std::memory_order_relaxed);
    if (k == 0) continue;
    n += k;
    if (g_frames.load(std::memory_order_relaxed) == 0)
      why += port::Fmt("%s%u: %s", why.empty() ? "" : "; ", k, kWhyText[i]);
  }
  if (n == 0) return 0;
  if (g_frames.fetch_add(1, std::memory_order_relaxed) == 0)
    PORT_LOG("openhod: drawing: %u pictures left out of a frame (%s)", n, why.c_str());
  g_worst.store(std::max(n, g_worst.load(std::memory_order_relaxed)), std::memory_order_relaxed);
  g_total.fetch_add(n, std::memory_order_relaxed);
  return n;
}

// The stage ends: its totals, when anything was left out
inline void StageEnd() {
  const uint32_t frames = g_frames.exchange(0, std::memory_order_relaxed);
  const uint32_t worst = g_worst.exchange(0, std::memory_order_relaxed);
  const uint64_t total = g_total.exchange(0, std::memory_order_relaxed);
  if (frames != 0)
    PORT_LOG("openhod: drawing: the stage left pictures out of %u frames, at most %u in one (%llu in all)", frames, worst,
             static_cast<unsigned long long>(total));
}

}  // namespace hod::leftout
