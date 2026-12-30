/**
 * @file        gpu/frame_picture.cpp
 * @brief       The title's own finished picture, on request (OpenHoD fork)
 */

#include <rex/gpu/frame_picture.h>

#include <atomic>
#include <cstddef>
#include <mutex>
#include <utility>

namespace rex::gpu {

namespace {

struct Requests {
  std::mutex mutex;
  std::vector<FramePictureCallback> pending;
  std::atomic<bool> any{false};
};

Requests& GetRequests() {
  static Requests requests;
  return requests;
}

}  // namespace

void RequestFramePicture(FramePictureCallback callback) {
  if (!callback) {
    return;
  }
  Requests& requests = GetRequests();
  std::lock_guard lock(requests.mutex);
  requests.pending.push_back(std::move(callback));
  requests.any.store(true, std::memory_order_release);
}

bool IsFramePictureRequested() {
  return GetRequests().any.load(std::memory_order_acquire);
}

void DeliverFramePicture(FramePicture picture) {
  Requests& requests = GetRequests();
  std::vector<FramePictureCallback> callbacks;
  {
    std::lock_guard lock(requests.mutex);
    callbacks = std::exchange(requests.pending, {});
    requests.any.store(false, std::memory_order_release);
  }
  // Outside the lock: a callback may ask for the next picture.
  for (size_t i = 0; i < callbacks.size(); ++i) {
    if (i + 1 == callbacks.size()) {
      callbacks[i](std::move(picture));
    } else {
      callbacks[i](picture);
    }
  }
}

}  // namespace rex::gpu
