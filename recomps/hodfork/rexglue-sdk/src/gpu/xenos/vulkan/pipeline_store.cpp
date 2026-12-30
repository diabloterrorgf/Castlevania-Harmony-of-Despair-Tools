/**
 * @file        gpu/xenos/vulkan/pipeline_store.cpp
 * @brief       The compiled pipelines kept on disk between starts (OpenHoD fork).
 */

#include "gpu/xenos/vulkan/pipeline_store.h"

#include <algorithm>
#include <fstream>
#include <span>
#include <system_error>
#include <utility>

#include <rex/hash.h>
#include <rex/logging/log_category.h>
#include <rex/string/text.h>

namespace rex::gpu::vulkan {

namespace {

std::vector<u8> ReadWholeFile(const std::filesystem::path& path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) {
    return {};
  }
  const auto size = in.tellg();
  if (size <= 0) {
    return {};
  }
  std::vector<u8> bytes(static_cast<size_t>(size));
  in.seekg(0);
  in.read(reinterpret_cast<char*>(bytes.data()), size);
  return in ? bytes : std::vector<u8>{};
}

VkPipelineCache CreateCache(const PipelineStoreDevice& device, std::span<const u8> data) {
  VkPipelineCacheCreateInfo create_info = {};
  create_info.sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO;
  create_info.initialDataSize = data.size();
  create_info.pInitialData = data.empty() ? nullptr : data.data();
  VkPipelineCache cache = VK_NULL_HANDLE;
  return device.create(device.device, &create_info, nullptr, &cache) == VK_SUCCESS ? cache
                                                                                   : VK_NULL_HANDLE;
}

}  // namespace

bool PipelineStore::Open(const PipelineStoreDevice& device, std::filesystem::path path,
                         const pipeline_store_file::Key& key) {
  Close();
  device_ = device;
  path_ = std::move(path);
  key_ = key;
  const std::vector<u8> file = ReadWholeFile(path_);
  if (!file.empty()) {
    std::span<const u8> data;
    const auto result = pipeline_store_file::Parse(file, key_, data);
    const char* refused = nullptr;
    if (result != pipeline_store_file::ParseResult::kOk) {
      refused = pipeline_store_file::Describe(result);
    } else {
      cache_ = CreateCache(device_, data);
      if (cache_ == VK_NULL_HANDLE) {
        refused = "the driver refused it";
      } else {
        file_data_hash_ = HashXXH3(data);
        REXGPU_INFO("Pipeline store {}: {} bytes loaded", string::PathToUTF8(path_), data.size());
      }
    }
    if (refused) {
      REXGPU_INFO("Pipeline store {}: {}, starting a new one", string::PathToUTF8(path_), refused);
    }
  } else {
    REXGPU_INFO("Pipeline store {}: none yet, starting a new one", string::PathToUTF8(path_));
  }
  if (cache_ == VK_NULL_HANDLE) {
    cache_ = CreateCache(device_, {});
    if (cache_ == VK_NULL_HANDLE) {
      REXGPU_WARN("Pipeline store: the driver made none, pipelines are built at each start");
      return false;
    }
  }
  last_save_ = Clock::now();
  return true;
}

void PipelineStore::Close() {
  if (cache_ != VK_NULL_HANDLE) {
    Save();
    REXGPU_INFO("Pipeline store: {} pipelines were in it, {} built this run", GetHits(),
                GetBuilt());
    device_.destroy(device_.device, cache_, nullptr);
    cache_ = VK_NULL_HANDLE;
  }
  file_data_hash_.reset();
  dirty_ = false;
  hits_ = 0;
  built_ = 0;
}

bool PipelineStore::NoteCreated(bool hit) {
  if (hit) {
    hits_.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  built_.fetch_add(1, std::memory_order_relaxed);
  return MarkDirty();
}

std::optional<PipelineStore::Clock::duration> PipelineStore::TimeUntilSave(
    Clock::time_point now) const {
  if (!IsOpen() || !dirty_.load(std::memory_order_acquire)) {
    return std::nullopt;
  }
  return std::max(last_save_ + kSaveInterval - now, Clock::duration::zero());
}

std::vector<u8> PipelineStore::GetData() const {
  // Other threads may add pipelines between the two calls: room to spare, and another try. What a
  // too small buffer got is still valid data.
  std::vector<u8> data;
  for (u32 attempt = 0; attempt < 4; ++attempt) {
    size_t size = 0;
    if (device_.get_data(device_.device, cache_, &size, nullptr) != VK_SUCCESS || !size) {
      return {};
    }
    size += attempt * (size / 4 + 65536);
    data.resize(size);
    const VkResult result = device_.get_data(device_.device, cache_, &size, data.data());
    if (result != VK_SUCCESS && result != VK_INCOMPLETE) {
      return {};
    }
    data.resize(std::min(size, data.size()));
    if (result == VK_SUCCESS) {
      break;
    }
  }
  return data;
}

void PipelineStore::Save() {
  if (!IsOpen()) {
    return;
  }
  last_save_ = Clock::now();
  // Before the data is read: a pipeline added meanwhile makes it dirty again.
  dirty_.store(false, std::memory_order_release);
  const std::vector<u8> data = GetData();
  if (data.empty()) {
    REXGPU_WARN("Pipeline store: the driver gave no data, not written");
    return;
  }
  const u64 data_hash = HashXXH3(std::span<const u8>(data));
  if (file_data_hash_ == data_hash) {
    return;
  }
  const std::vector<u8> file = pipeline_store_file::Make(key_, data);
  std::error_code ec;
  std::filesystem::create_directories(path_.parent_path(), ec);
  std::filesystem::path temp = path_;
  temp += ".tmp";
  bool written;
  {
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(file.data()),
              static_cast<std::streamsize>(file.size()));
    out.close();
    written = !out.fail();
  }
  if (written) {
    std::filesystem::rename(temp, path_, ec);
    written = !ec;
  }
  if (!written) {
    REXGPU_WARN("Pipeline store: could not write {}", string::PathToUTF8(path_));
    std::filesystem::remove(temp, ec);
    return;
  }
  file_data_hash_ = data_hash;
  REXGPU_INFO("Pipeline store written, {} bytes", data.size());
}

}  // namespace rex::gpu::vulkan
