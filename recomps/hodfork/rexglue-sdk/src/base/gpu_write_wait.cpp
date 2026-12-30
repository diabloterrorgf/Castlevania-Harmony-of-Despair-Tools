/**
 * @file        base/gpu_write_wait.cpp
 * @brief       A title thread sleeps until the graphics chip's thread writes to memory (OpenHoD fork).
 */

#include <atomic>
#include <condition_variable>
#include <mutex>

#include <rex/gpu/gpu_write_wait.h>

namespace rex::gpu {

namespace {

std::mutex g_mutex;
std::condition_variable g_written;
constinit std::atomic<u32> g_waiting{0};

}  // namespace

bool WaitForGpuWrite(bool (*done)(void* context), void* context,
                     const std::chrono::microseconds most) {
  if (done(context)) {
    return true;
  }
  std::unique_lock lock(g_mutex);
  // Counted before `done` is asked again: either this thread sees the write, or the writer sees the
  // count and takes the lock, which it gets only once this thread sleeps.
  g_waiting.fetch_add(1, std::memory_order_seq_cst);
  std::atomic_thread_fence(std::memory_order_seq_cst);
  const bool result = g_written.wait_for(lock, most, [&] { return done(context); });
  g_waiting.fetch_sub(1, std::memory_order_relaxed);
  return result;
}

void NoteGpuWrite() {
  std::atomic_thread_fence(std::memory_order_seq_cst);
  if (g_waiting.load(std::memory_order_relaxed) == 0) {
    return;
  }
  // Taken and given back: a thread between its look and its sleep holds the lock.
  { const std::lock_guard lock(g_mutex); }
  g_written.notify_all();
}

}  // namespace rex::gpu
