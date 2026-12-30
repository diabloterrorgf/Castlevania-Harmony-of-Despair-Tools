/**
 * @file        base/start_progress.cpp
 * @brief       How far the graphics driver is before the title's first picture (OpenHoD fork).
 */

#include <atomic>

#include <rex/gpu/start_progress.h>

namespace rex::gpu {

namespace {

// Read many times a second by the host's own thread: no lock, and no picture of the four that has
// to fit together (one that is a moment old only draws a bar a little short).
constinit std::atomic<u32> g_done{0};
constinit std::atomic<u32> g_total{0};
constinit std::atomic<bool> g_stored{false};
constinit std::atomic<bool> g_finished{false};

}  // namespace

StartProgress GetStartProgress() {
  StartProgress progress;
  progress.finished = g_finished.load(std::memory_order_acquire);
  progress.done = g_done.load(std::memory_order_acquire);
  progress.total = g_total.load(std::memory_order_acquire);
  progress.stored = g_stored.load(std::memory_order_acquire);
  return progress;
}

void BeginStartProgress(const bool stored) {
  g_finished.store(false, std::memory_order_release);
  g_total.store(0, std::memory_order_release);
  g_done.store(0, std::memory_order_release);
  g_stored.store(stored, std::memory_order_release);
}

void SetStartProgressTotal(const u32 total) {
  g_total.store(total, std::memory_order_release);
}

u32 AddStartProgress() {
  return g_done.fetch_add(1, std::memory_order_acq_rel) + 1;
}

void EndStartProgress() {
  g_finished.store(true, std::memory_order_release);
}

}  // namespace rex::gpu
