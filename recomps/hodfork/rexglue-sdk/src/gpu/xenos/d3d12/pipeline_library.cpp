/**
 * @file        gpu/xenos/d3d12/pipeline_library.cpp
 * @brief       Built graphics pipelines kept on disk (OpenHoD fork: shader pre-compile)
 */

#include "gpu/xenos/d3d12/pipeline_library.h"

#include <fstream>
#include <system_error>

#include <rex/logging/log_category.h>
#include <rex/string/text.h>
#include "gpu/xenos/d3d12/pipeline_library_file.h"

namespace rex::gpu::d3d12 {

namespace {

std::vector<u8> ReadWholeFile(const std::filesystem::path& path) {
  std::ifstream in(path, std::ios::binary);
  if (!in) {
    return {};
  }
  in.seekg(0, std::ios::end);
  const auto size = in.tellg();
  if (size <= 0) {
    return {};
  }
  std::vector<u8> bytes(static_cast<size_t>(size));
  in.seekg(0);
  in.read(reinterpret_cast<char*>(bytes.data()), size);
  return in ? bytes : std::vector<u8>{};
}

}  // namespace

bool PipelineLibrary::Open(ID3D12Device* device, std::filesystem::path path, std::string identity) {
  Close();
  if (!device || FAILED(device->QueryInterface(IID_PPV_ARGS(&device1_)))) {
    device1_ = nullptr;
    REXGPU_INFO("Pipeline library: the Direct3D 12 runtime has no ID3D12Device1, pipelines are built each start");
    return false;
  }
  path_ = std::move(path);
  identity_ = std::move(identity);
  const std::vector<u8> file = ReadWholeFile(path_);
  if (!file.empty()) {
    if (auto blob = pipeline_library_file::Parse(file, identity_)) {
      blob_.assign(blob->begin(), blob->end());
      const HRESULT result =
          device1_->CreatePipelineLibrary(blob_.data(), blob_.size(), IID_PPV_ARGS(&library_));
      if (FAILED(result)) {
        library_ = nullptr;
        blob_.clear();
        const char* why = result == D3D12_ERROR_DRIVER_VERSION_MISMATCH ? "the graphics driver changed"
                          : result == D3D12_ERROR_ADAPTER_NOT_FOUND    ? "the GPU changed"
                                                                       : "Direct3D refused it";
        REXGPU_INFO("Pipeline library {}: {}, starting a new one", string::PathToUTF8(path_), why);
      }
    } else {
      REXGPU_INFO("Pipeline library {}: written by another build or damaged, starting a new one",
                  string::PathToUTF8(path_));
    }
  }
  if (!library_) {
    if (FAILED(device1_->CreatePipelineLibrary(nullptr, 0, IID_PPV_ARGS(&library_)))) {
      library_ = nullptr;
      device1_->Release();
      device1_ = nullptr;
      REXGPU_WARN("Pipeline library: Direct3D could not create one, pipelines are built each start");
      return false;
    }
    // Written once there is something in it.
  }
  last_save_ = std::chrono::steady_clock::now();
  REXGPU_INFO("Pipeline library {} ({} bytes)", string::PathToUTF8(path_), blob_.size());
  return true;
}

void PipelineLibrary::Close() {
  if (library_) {
    if (stale_.load()) {
      // A pipeline name that no longer matches its pipeline keeps missing: start afresh next time.
      std::error_code ec;
      std::filesystem::remove(path_, ec);
      REXGPU_INFO("Pipeline library {}: out of date, removed (rebuilt at the next start)",
                  string::PathToUTF8(path_));
    } else {
      Save();
    }
    REXGPU_INFO("Pipeline library: {} pipelines loaded, {} built and stored this run", hits_.load(),
                stores_.load());
    library_->Release();
    library_ = nullptr;
  }
  if (device1_) {
    device1_->Release();
    device1_ = nullptr;
  }
  blob_.clear();
  unsaved_ = 0;
  hits_ = 0;
  stores_ = 0;
  stale_ = false;
}

ID3D12PipelineState* PipelineLibrary::LoadOrCreate(const std::wstring& name,
                                                   const D3D12_GRAPHICS_PIPELINE_STATE_DESC& desc,
                                                   bool& loaded) {
  loaded = false;
  ID3D12PipelineState* state = nullptr;
  {
    std::shared_lock lock(lock_);
    if (library_ && SUCCEEDED(library_->LoadGraphicsPipeline(name.c_str(), &desc, IID_PPV_ARGS(&state)))) {
      loaded = true;
      hits_.fetch_add(1, std::memory_order_relaxed);
      return state;
    }
  }
  state = nullptr;
  if (FAILED(device1_->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&state)))) {
    return nullptr;
  }
  std::shared_lock lock(lock_);
  if (library_) {
    const HRESULT stored = library_->StorePipeline(name.c_str(), state);
    if (SUCCEEDED(stored)) {
      stores_.fetch_add(1, std::memory_order_relaxed);
      unsaved_.fetch_add(1, std::memory_order_relaxed);
    } else if (stored == E_INVALIDARG && !stale_.exchange(true)) {
      REXGPU_INFO("Pipeline library: a stored pipeline no longer matches its name, the library is renewed at exit");
    }
  }
  return state;
}

void PipelineLibrary::Save() {
  std::lock_guard save_lock(save_mutex_);
  last_save_ = std::chrono::steady_clock::now();
  if (!library_ || stale_.load() || unsaved_.load() == 0) {
    return;
  }
  std::vector<u8> blob;
  {
    std::unique_lock lock(lock_);
    blob.resize(library_->GetSerializedSize());
    if (blob.empty() || FAILED(library_->Serialize(blob.data(), blob.size()))) {
      REXGPU_WARN("Pipeline library: Serialize failed, not written");
      return;
    }
    unsaved_ = 0;
  }
  const std::vector<u8> file = pipeline_library_file::Make(identity_, blob);
  std::error_code ec;
  std::filesystem::create_directories(path_.parent_path(), ec);
  std::filesystem::path temp = path_;
  temp += ".tmp";
  {
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(file.data()), static_cast<std::streamsize>(file.size()));
    if (!out) {
      REXGPU_WARN("Pipeline library: could not write {}", string::PathToUTF8(temp));
      std::filesystem::remove(temp, ec);
      return;
    }
  }
  std::filesystem::rename(temp, path_, ec);
  if (ec) {
    REXGPU_WARN("Pipeline library: could not replace {}: {}", string::PathToUTF8(path_), ec.message());
    std::filesystem::remove(temp, ec);
    return;
  }
  REXGPU_DEBUG("Pipeline library written, {} bytes", file.size());
}

void PipelineLibrary::SaveIfDue(std::chrono::seconds interval) {
  if (!library_ || unsaved_.load(std::memory_order_relaxed) == 0) {
    return;
  }
  {
    std::lock_guard save_lock(save_mutex_);
    if (std::chrono::steady_clock::now() - last_save_ < interval) {
      return;
    }
  }
  Save();
}

}  // namespace rex::gpu::d3d12
