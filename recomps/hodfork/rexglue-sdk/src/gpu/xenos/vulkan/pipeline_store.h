/**
 * @file        gpu/xenos/vulkan/pipeline_store.h
 * @brief       The compiled pipelines kept on disk between starts (OpenHoD fork): one
 *              VkPipelineCache and its file. With it a later start gets the pipelines from the
 *              driver's data instead of compiling them again.
 */

#pragma once

#include <atomic>
#include <chrono>
#include <filesystem>
#include <optional>
#include <vector>

#include <rex/types.h>
#include "gpu/xenos/host/vulkan/api.h"
#include "gpu/xenos/vulkan/pipeline_store_file.h"

namespace rex::gpu::vulkan {

/** The device and its functions the store calls. */
struct PipelineStoreDevice {
  VkDevice device = VK_NULL_HANDLE;
  PFN_vkCreatePipelineCache create = nullptr;
  PFN_vkDestroyPipelineCache destroy = nullptr;
  PFN_vkGetPipelineCacheData get_data = nullptr;
};

/**
 * Open and Close: no other thread uses the store. Between them any thread may create pipelines with
 * Get() (the driver syncs the cache) and call NoteCreated; one thread saves.
 */
class PipelineStore {
 public:
  using Clock = std::chrono::steady_clock;
  static constexpr std::chrono::seconds kSaveInterval{30};

  PipelineStore() = default;
  ~PipelineStore() { Close(); }
  PipelineStore(const PipelineStore&) = delete;
  PipelineStore& operator=(const PipelineStore&) = delete;

  /**
   * Opens the file, or starts empty when it is missing or another build, card or driver wrote it.
   *
   * @return False when the driver makes no cache: pipelines are then built as without a store.
   */
  bool Open(const PipelineStoreDevice& device, std::filesystem::path path,
            const pipeline_store_file::Key& key);
  /** Saves what is new and destroys the cache. */
  void Close();

  bool IsOpen() const { return cache_ != VK_NULL_HANDLE; }
  /** Opened with what an earlier start left; true too once this one has saved. */
  bool WasLoaded() const { return file_data_hash_.has_value(); }
  /** VK_NULL_HANDLE when not open. */
  VkPipelineCache Get() const { return cache_; }

  /**
   * A pipeline was created with Get().
   *
   * @param hit The driver said the cache had it.
   * @return True when the store just became dirty: the saving thread has to be woken.
   */
  bool NoteCreated(bool hit);
  /** Something else was, or is about to be, created with Get(). Returns as NoteCreated. */
  bool MarkDirty() { return !dirty_.exchange(true, std::memory_order_acq_rel); }

  /** How long until a dirty store should be saved (0: now); nothing when it is not dirty. */
  std::optional<Clock::duration> TimeUntilSave(Clock::time_point now = Clock::now()) const;
  /** Writes the file if the driver's data differs from what it holds. */
  void Save();

  u32 GetHits() const { return hits_.load(std::memory_order_relaxed); }
  u32 GetBuilt() const { return built_.load(std::memory_order_relaxed); }

 private:
  std::vector<u8> GetData() const;

  PipelineStoreDevice device_;
  VkPipelineCache cache_ = VK_NULL_HANDLE;
  std::filesystem::path path_;
  pipeline_store_file::Key key_;
  /** Of the data in the file; nothing while there is no usable file. */
  std::optional<u64> file_data_hash_;
  Clock::time_point last_save_{};
  std::atomic<bool> dirty_{false};
  std::atomic<u32> hits_{0};
  std::atomic<u32> built_{0};
};

}  // namespace rex::gpu::vulkan
