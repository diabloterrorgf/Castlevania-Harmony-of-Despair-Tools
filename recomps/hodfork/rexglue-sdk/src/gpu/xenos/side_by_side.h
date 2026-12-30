/**
 * @file        gpu/xenos/side_by_side.h
 * @brief       Work on a list by several threads at once, the calling one among them (OpenHoD
 * fork).
 */

#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <string_view>
#include <system_error>
#include <thread>
#include <vector>

#include <rex/platform/thread.h>
#include <rex/types.h>

namespace rex::gpu {

/**
 * Calls `work(i)` once for each i below `count`, on up to `threads` threads, and returns when all
 * are done. With one thread, or when the system has none left, the calling thread does everything.
 */
template <typename Work>
void RunSideBySide(const size_t count, const u32 threads, const std::string_view name,
                   Work&& work) {
  std::atomic<size_t> next{0};
  const auto take = [&next, &work, count] {
    for (size_t i; (i = next.fetch_add(1, std::memory_order_relaxed)) < count;) {
      work(i);
    }
  };
  std::vector<std::jthread> others;
  const size_t wanted = std::min<size_t>(threads, count);
  others.reserve(wanted);
  for (size_t i = 1; i < wanted; ++i) {
    try {
      others.push_back(rex::platform::Spawn(name, [&take](const std::stop_token&) { take(); }));
    } catch (const std::system_error&) {
      break;
    }
  }
  take();
  others.clear();
}

}  // namespace rex::gpu
