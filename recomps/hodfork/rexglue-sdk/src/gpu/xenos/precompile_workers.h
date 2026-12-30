/**
 * @file        gpu/xenos/precompile_workers.h
 * @brief       The shader pre-compile's threads and progress line (OpenHoD fork), without any
 *              graphics API.
 */

#pragma once

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <format>
#include <functional>
#include <iterator>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <rex/assert.h>
#include <rex/gpu/shader_precompile.h>
#include <rex/platform.h>
#include <rex/platform/sync.h>
#include <rex/platform/thread.h>
#include <rex/progress_board.h>
#include <rex/types.h>

namespace rex::gpu {

/** Threads that build queued items in order. Push, Hold and Stop: one owner thread. */
template <typename Item>
class PrecompileWorkers {
 public:
  explicit PrecompileWorkers(std::function<void(const Item&)> build) : build_(std::move(build)) {}
  ~PrecompileWorkers() { Stop(); }
  PrecompileWorkers(const PrecompileWorkers&) = delete;
  PrecompileWorkers& operator=(const PrecompileWorkers&) = delete;

  /** @param priority A rex::platform::ThreadPriority value, used on Windows. */
  void Push(std::vector<Item> items, u32 thread_count, [[maybe_unused]] i32 priority) {
    if (items.empty()) {
      return;
    }
    {
      std::lock_guard<std::mutex> lock(lock_);
      queue_.insert(queue_.end(), std::make_move_iterator(items.begin()),
                    std::make_move_iterator(items.end()));
    }
    while (threads_.size() < std::max<u32>(thread_count, 1)) {
      auto thread = rex::platform::Thread::Create({}, [this]() { Run(); });
      REX_ASSERT(thread != nullptr);
      thread->SetName("Shader Pre-compile");
#if REX_PLATFORM_WIN32
      // Elsewhere every priority, the lowest too, is a real-time one, ahead of the title's threads.
      thread->SetPriority(priority);
#endif
      threads_.push_back(std::move(thread));
    }
    work_cond_.notify_all();
  }

  /** Takes back everything not started and waits for the items being built. */
  std::vector<Item> Hold() {
    std::unique_lock<std::mutex> lock(lock_);
    std::vector<Item> held(std::make_move_iterator(queue_.begin()),
                           std::make_move_iterator(queue_.end()));
    queue_.clear();
    idle_cond_.wait(lock, [this] { return running_ == 0; });
    return held;
  }

  /** Drops what is not started and joins the threads. Push starts new ones. */
  void Stop() {
    {
      std::lock_guard<std::mutex> lock(lock_);
      queue_.clear();
      stop_ = true;
    }
    work_cond_.notify_all();
    for (auto& thread : threads_) {
      rex::platform::Wait(thread.get(), false);
    }
    threads_.clear();
    std::lock_guard<std::mutex> lock(lock_);
    stop_ = false;
  }

 private:
  void Run() {
    std::unique_lock<std::mutex> lock(lock_);
    for (;;) {
      work_cond_.wait(lock, [this] { return stop_ || !queue_.empty(); });
      if (stop_) {
        return;
      }
      Item item = std::move(queue_.front());
      queue_.pop_front();
      // Under the lock of the pop, so Hold never sees a taken item as not running.
      ++running_;
      lock.unlock();
      build_(item);
      lock.lock();
      if (--running_ == 0) {
        idle_cond_.notify_all();
      }
    }
  }

  std::function<void(const Item&)> build_;
  std::mutex lock_;
  std::condition_variable work_cond_;
  std::condition_variable idle_cond_;
  // Guarded by lock_.
  std::deque<Item> queue_;
  size_t running_ = 0;
  bool stop_ = false;
  // The owner's.
  std::vector<std::unique_ptr<rex::platform::Thread>> threads_;
};

/** Counts the pre-compiled pipelines and shows them on the progress board. Any thread. */
class PrecompileProgress {
 public:
  using Clock = std::chrono::steady_clock;
  static constexpr const char* kOverlayId = "shaders";

  struct Result {
    u32 total;
    u32 loaded;
    u64 milliseconds;
  };

  /** `count` more to build. A new run when the last one is finished. */
  void Add(u32 count, bool overlay, Clock::time_point now = Clock::now()) {
    if (!count) {
      return;
    }
    std::lock_guard<std::mutex> lock(lock_);
    if (done_ >= total_) {
      total_ = done_ = loaded_ = 0;
      start_ = now;
      eta_.Reset();
    }
    overlay_ = overlay;
    total_ += count;
    Show(now, true);
  }

  /**
   * `count` of them are done, `loaded` of those without compiling.
   *
   * @return The run's numbers when these were its last.
   */
  std::optional<Result> Done(u32 count, u32 loaded, Clock::time_point now = Clock::now()) {
    std::lock_guard<std::mutex> lock(lock_);
    if (!count || done_ >= total_) {
      return std::nullopt;
    }
    done_ = std::min(done_ + count, total_);
    loaded_ += loaded;
    if (done_ < total_) {
      Show(now, false);
      return std::nullopt;
    }
    if (overlay_) {
      ProgressBoard::Get().Finish(
          kOverlayId, std::format("{}shaders pre-compiled ({})", Prefix(), total_), 8.0, now);
    }
    return Result{total_, loaded_,
                  static_cast<u64>(
                      std::chrono::duration_cast<std::chrono::milliseconds>(now - start_).count())};
  }

  /** Forgets the run and takes its line away. */
  void Reset() {
    std::lock_guard<std::mutex> lock(lock_);
    total_ = done_ = loaded_ = 0;
    ProgressBoard::Get().Remove(kOverlayId);
  }

 private:
  static std::string Prefix() {
    const std::string label = GetPrecompileLabel();
    return label.empty() ? std::string() : label + ": ";
  }

  void Show(Clock::time_point now, bool force) {
    if (!overlay_ || (!force && now < next_show_)) {
      return;
    }
    next_show_ = now + std::chrono::milliseconds(100);
    const f32 fraction = static_cast<f32>(done_) / static_cast<f32>(total_);
    const std::string time_left = eta_.Update(done_, total_, now);
    ProgressBoard::Get().Set(kOverlayId,
                             std::format("{}pre-compiling shaders {}/{} - {}%{}", Prefix(), done_,
                                         total_, static_cast<u32>(fraction * 100.0f), time_left),
                             fraction);
  }

  std::mutex lock_;
  u32 total_ = 0;
  u32 done_ = 0;
  u32 loaded_ = 0;
  bool overlay_ = true;
  Clock::time_point start_{};
  Clock::time_point next_show_{};
  TimeLeftEstimator eta_;
};

}  // namespace rex::gpu
