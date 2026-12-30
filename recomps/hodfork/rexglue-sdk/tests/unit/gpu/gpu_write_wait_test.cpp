/**
 * @file        tests/unit/gpu/gpu_write_wait_test.cpp
 * @brief       A title thread sleeps until the graphics chip's thread writes (OpenHoD fork).
 */

#include "rex_test.h"

#include <atomic>
#include <chrono>
#include <thread>

#include <rex/gpu/gpu_write_wait.h>

namespace {

using rex::u32;
using std::chrono::milliseconds;
using std::chrono::steady_clock;

struct Counter {
  std::atomic<u32> value{0};
  u32 want = 0;
};

bool Reached(void* context) {
  const Counter& c = *static_cast<const Counter*>(context);
  return c.value.load(std::memory_order_acquire) >= c.want;
}

}  // namespace

REX_TEST_CASE("A wait for a write that is there already returns at once", "[gpu][gpu_write_wait]") {
  Counter c;
  CHECK(rex::gpu::WaitForGpuWrite(&Reached, &c, milliseconds(10000)));
}

REX_TEST_CASE("A wait nobody answers ends at its limit", "[gpu][gpu_write_wait]") {
  Counter c{.want = 1};
  const auto start = steady_clock::now();
  CHECK_FALSE(rex::gpu::WaitForGpuWrite(&Reached, &c, milliseconds(20)));
  CHECK(steady_clock::now() - start >= milliseconds(20));
}

REX_TEST_CASE("No write is missed, whatever the two threads' order", "[gpu][gpu_write_wait]") {
  // Each round's limit is so long that one missed write shows in the time.
  constexpr u32 kRounds = 20000;
  Counter c;
  std::atomic<u32> asked{0};
  std::thread writer([&] {
    for (u32 i = 1; i <= kRounds; ++i) {
      while (asked.load(std::memory_order_acquire) < i) {
        std::this_thread::yield();
      }
      for (volatile u32 spin = 0; spin < i % 64 * 16; spin = spin + 1) {
      }
      c.value.store(i, std::memory_order_release);
      rex::gpu::NoteGpuWrite();
    }
  });
  u32 late = 0;
  for (u32 i = 1; i <= kRounds; ++i) {
    c.want = i;
    asked.store(i, std::memory_order_release);
    const auto start = steady_clock::now();
    const bool there = rex::gpu::WaitForGpuWrite(&Reached, &c, milliseconds(5000));
    late += !there || steady_clock::now() - start > milliseconds(2500);
  }
  writer.join();
  CHECK(late == 0);
}
