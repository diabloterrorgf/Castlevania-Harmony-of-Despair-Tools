/**
 * @file        gpu/xenos/vulkan/fixed_pipelines.h
 * @brief       The driver's own pipelines, which every start needs before the title's first picture
 *              (OpenHoD fork): texture loads, resolves, gamma, FXAA. They are kept in a file of
 * their own between starts, because a phone's driver keeps none itself (a Galaxy Z Fold4 compiled
 * them for 12 to 21 seconds at each start).
 */

#pragma once

#include <atomic>
#include <chrono>
#include <cstddef>
#include <filesystem>
#include <string_view>

#include "gpu/xenos/host/vulkan/vulkan_device.h"
#include "gpu/xenos/vulkan/pipeline_store.h"

namespace rex::gpu::vulkan {

/** What a kept pipeline depends on: this build, the card and its driver. */
pipeline_store_file::Key MakePipelineStoreKey(const VulkanDevice& vulkan_device);

/** Begin and Finish: one thread, nothing else uses it. Between them CreateCompute from any thread.
 */
class FixedPipelines {
 public:
  explicit FixedPipelines(const VulkanDevice* vulkan_device) : vulkan_device_(vulkan_device) {}

  /**
   * @param cache_root Where the shader storage is; empty: nothing is kept.
   * @param distrust Whether an earlier start with the file may have failed because of it.
   */
  void Begin(const std::filesystem::path& cache_root, bool distrust);
  /** How many are still to come, for the start's progress. */
  void SetLeft(u32 left);

  VkPipeline CreateCompute(VkPipelineLayout layout, const u32* code, size_t code_size_bytes);
  /** For a pipeline created elsewhere; call Count after it. */
  VkPipelineCache GetCache() const { return store_.Get(); }
  void Count(std::chrono::steady_clock::time_point began);

  /** Writes to the log how long the step that ends here took. */
  void EndStep(std::string_view name);
  /** Saves what is new and lets the file go. */
  void Finish();

 private:
  const VulkanDevice* vulkan_device_;
  PipelineStore store_;
  std::chrono::steady_clock::time_point began_{};
  std::chrono::steady_clock::time_point step_began_{};
  std::atomic<u32> count_{0};
  std::atomic<u64> slowest_us_{0};
  std::atomic<u64> total_us_{0};
};

}  // namespace rex::gpu::vulkan
