/**
 * @file        gpu/xenos/vulkan/fixed_pipelines.cpp
 * @brief       The driver's own pipelines, kept between starts (OpenHoD fork).
 */

#include <cstring>
#include <system_error>

#include <rex/gpu/start_progress.h>
#include <rex/logging/log_category.h>

#include "gpu/xenos/host/vulkan/vulkan_objects.h"
#include "gpu/xenos/vulkan/fixed_pipelines.h"

namespace rex::gpu::vulkan {

namespace {

using Clock = std::chrono::steady_clock;

u64 MicrosecondsSince(const Clock::time_point began) {
  return static_cast<u64>(
      std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - began).count());
}

}  // namespace

pipeline_store_file::Key MakePipelineStoreKey(const VulkanDevice& vulkan_device) {
  const auto& device_properties = vulkan_device.GetProperties();
  pipeline_store_file::Key key;
  key.build = pipeline_store_file::BuildHash(REXGLUE_BUILD_IDENTITY);
  key.vendor_id = device_properties.vendorID;
  key.device_id = device_properties.deviceID;
  key.driver_version = device_properties.driverVersion;
  static_assert(sizeof(key.cache_uuid) == sizeof(device_properties.pipelineCacheUUID));
  std::memcpy(key.cache_uuid.data(), device_properties.pipelineCacheUUID,
              sizeof(device_properties.pipelineCacheUUID));
  return key;
}

void FixedPipelines::Begin(const std::filesystem::path& cache_root, const bool distrust) {
  began_ = step_began_ = Clock::now();
  count_ = 0;
  slowest_us_ = 0;
  total_us_ = 0;
  if (!cache_root.empty()) {
    const std::filesystem::path path = cache_root / "shaders" / "local" / "fixed.vk.pcache";
    if (distrust) {
      std::error_code ec;
      std::filesystem::remove(path, ec);
    }
    const auto& dfn = vulkan_device_->GetFunctions();
    store_.Open({vulkan_device_->GetDevice(), dfn.vkCreatePipelineCache, dfn.vkDestroyPipelineCache,
                 dfn.vkGetPipelineCacheData},
                path, MakePipelineStoreKey(*vulkan_device_));
  }
  BeginStartProgress(store_.WasLoaded());
}

void FixedPipelines::SetLeft(const u32 left) {
  SetStartProgressTotal(count_.load(std::memory_order_relaxed) + left);
}

VkPipeline FixedPipelines::CreateCompute(const VkPipelineLayout layout, const u32* const code,
                                         const size_t code_size_bytes) {
  const Clock::time_point began = Clock::now();
  const VkPipeline pipeline = objects::CreateComputePipeline(
      vulkan_device_, layout, code, code_size_bytes, nullptr, "main", store_.Get());
  Count(began);
  return pipeline;
}

void FixedPipelines::Count(const Clock::time_point began) {
  const u64 took = MicrosecondsSince(began);
  total_us_.fetch_add(took, std::memory_order_relaxed);
  u64 slowest = slowest_us_.load(std::memory_order_relaxed);
  while (took > slowest &&
         !slowest_us_.compare_exchange_weak(slowest, took, std::memory_order_relaxed)) {}
  count_.fetch_add(1, std::memory_order_relaxed);
  AddStartProgress();
}

void FixedPipelines::EndStep(const std::string_view name) {
  REXGPU_INFO("Vulkan start: {} ready in {} milliseconds", name,
              MicrosecondsSince(step_began_) / 1000);
  step_began_ = Clock::now();
}

void FixedPipelines::Finish() {
  const bool stored = store_.WasLoaded();
  REXGPU_INFO(
      "Vulkan start: {} fixed pipelines in {} milliseconds ({}; {} milliseconds of driver time, "
      "the "
      "slowest {})",
      count_.load(), MicrosecondsSince(began_) / 1000,
      stored ? "from the file of an earlier start" : "compiled", total_us_.load() / 1000,
      slowest_us_.load() / 1000);
  // The driver does not say here which it compiled: the store compares its data with the file's.
  store_.Close();
  EndStartProgress();
}

}  // namespace rex::gpu::vulkan
