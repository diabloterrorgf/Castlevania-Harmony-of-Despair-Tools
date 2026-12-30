/**
 * @file        gpu/xenos/d3d12/pipeline_library.h
 * @brief       Built graphics pipelines kept on disk (OpenHoD fork: shader pre-compile)
 *
 * An ID3D12PipelineLibrary in the title's local shader storage
 * (<cache>/shaders/local/<title>.<rtv|rov>.d3d12.plib). Every graphics pipeline the cache builds is
 * loaded from it when it holds the pipeline under its name (pipeline_library_file.h), else built and
 * stored, so a later start loads instead of building. A library of another SDK build, driver or GPU
 * starts afresh.
 */

#pragma once

#include <atomic>
#include <chrono>
#include <filesystem>
#include <mutex>
#include <shared_mutex>
#include <string>
#include <vector>

#include <rex/types.h>
#include "gpu/xenos/host/d3d12/d3d12_provider.h"

namespace rex::gpu::d3d12 {

class PipelineLibrary {
 public:
  PipelineLibrary() = default;
  ~PipelineLibrary() { Close(); }
  PipelineLibrary(const PipelineLibrary&) = delete;
  PipelineLibrary& operator=(const PipelineLibrary&) = delete;

  /**
   * Opens the library file, or starts an empty library when it is missing or can't be used.
   *
   * @return False when no library can be kept (no ID3D12Device1 or the runtime refuses): pipelines
   *         are then built as without it.
   */
  bool Open(ID3D12Device* device, std::filesystem::path path, std::string identity);

  /** Writes the library when it changed and releases it. Nothing may load or store meanwhile. */
  void Close();

  bool IsOpen() const { return library_ != nullptr; }

  /**
   * Loads the pipeline `name`, or creates it with `desc` and stores it. Any thread; a name is used
   * by one thread at a time.
   *
   * @param loaded Set to true when it came from the library.
   * @return The pipeline, or null when creation failed.
   */
  ID3D12PipelineState* LoadOrCreate(const std::wstring& name,
                                    const D3D12_GRAPHICS_PIPELINE_STATE_DESC& desc, bool& loaded);

  /** Writes the library when pipelines were stored since the last write. Any thread. */
  void Save();

  /** Save, at most every `interval` (on the storage writer thread). */
  void SaveIfDue(std::chrono::seconds interval = std::chrono::seconds(30));

  u32 GetHits() const { return hits_.load(std::memory_order_relaxed); }
  u32 GetStores() const { return stores_.load(std::memory_order_relaxed); }

 private:
  ID3D12Device1* device1_ = nullptr;
  ID3D12PipelineLibrary* library_ = nullptr;
  std::vector<u8> blob_;  // the library reads it for its whole life
  std::filesystem::path path_;
  std::string identity_;
  std::shared_mutex lock_;  // shared: load and store (the library syncs them); unique: Serialize
  std::mutex save_mutex_;
  std::chrono::steady_clock::time_point last_save_{};
  std::atomic<u32> unsaved_{0};
  std::atomic<u32> hits_{0};
  std::atomic<u32> stores_{0};
  std::atomic<bool> stale_{false};  // a name was taken by a pipeline of another root signature
};

}  // namespace rex::gpu::d3d12
