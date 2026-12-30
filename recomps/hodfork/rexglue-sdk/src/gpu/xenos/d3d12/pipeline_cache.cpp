/**
 ******************************************************************************
 * Xenia : Xbox 360 Emulator Research Project                                 *
 ******************************************************************************
 * Copyright 2022 Ben Vanik. All rights reserved.                             *
 * Released under the BSD license - see LICENSE in the root for more details. *
 ******************************************************************************
 *
 * @modified    Tom Clay, 2026 - Adapted for ReXGlue runtime
 */

#ifndef XXH_INLINE_ALL
#define XXH_INLINE_ALL
#endif
#include <xxhash.h>

#include <algorithm>
#include <atomic>
#include <cinttypes>
#include <cmath>
#include <cstring>
#include <deque>
#include <fstream>
#include <mutex>
#include <span>
#include <thread>
#include <set>
#include <unordered_map>
#include <system_error>
#include <utility>
#include <vector>

#include <format>

#include <rex/assert.h>
#include <rex/chrono.h>
#include <rex/platform/perf.h>
#include <rex/progress_board.h>
#include <rex/version.h>
#include <rex/gpu/shader_precompile.h>
#include <rex/gpu/shader_substitute.h>
#include "gpu/xenos/d3d12/builtin_geometry_shader.h"
#include "gpu/xenos/d3d12/command_processor.h"
#include "gpu/xenos/d3d12/pipeline_cache.h"
#include "gpu/xenos/d3d12/pipeline_library_file.h"
#include "gpu/xenos/d3d12/render_target_cache.h"
#include "gpu/xenos/d3d12/tessellation.h"
#include "gpu/xenos/format/dxbc.h"
#include "gpu/xenos/pipeline_priority.h"
#include "gpu/xenos/pipeline_storage.h"
#include "gpu/xenos/shader_storage_file.h"
#include "gpu/xenos/pipeline/shader/dxbc_translator.h"
#include "gpu/xenos/pipeline/shader/stored_ucode.h"
#include <rex/xenos/register.h>
#include "gpu/xenos/draw_state.h"
#include <rex/xenos/format.h>
#include <rex/xenos/packet.h>
#include <rex/xenos/state.h>
#include <rex/hash.h>
#include <rex/logging/log_category.h>
#include <rex/platform/file.h>
#include <rex/math.h>
#include <rex/bit.h>
#include <rex/string/text.h>
#include <rex/platform/thread.h>
#include <rex/platform/sync.h>
#include <rex/types.h>
#include "gpu/xenos/host/d3d12/d3d12_objects.h"

namespace rex::gpu::d3d12 {

namespace shaders {
#include "../shaders/bytecode/d3d12_5_1/float24_round_ps.h"
#include "../shaders/bytecode/d3d12_5_1/float24_truncate_ps.h"
}  // namespace shaders

namespace {

/** Blend reading the pixel shader's o1 in place of one reading the source color or alpha. */
D3D12_BLEND GetDualSourceBlend(D3D12_BLEND blend) {
  switch (blend) {
    case D3D12_BLEND_SRC_COLOR:
      return D3D12_BLEND_SRC1_COLOR;
    case D3D12_BLEND_INV_SRC_COLOR:
      return D3D12_BLEND_INV_SRC1_COLOR;
    case D3D12_BLEND_SRC_ALPHA:
      return D3D12_BLEND_SRC1_ALPHA;
    case D3D12_BLEND_INV_SRC_ALPHA:
      return D3D12_BLEND_INV_SRC1_ALPHA;
    default:
      return blend;
  }
}

template <D3D12_PIPELINE_STATE_SUBOBJECT_TYPE Type, typename T>
struct alignas(void*) PipelineStreamSubobject {
  D3D12_PIPELINE_STATE_SUBOBJECT_TYPE type = Type;
  T value;
};

/** Creates the pipeline with other stencil masks for back faces (D3D12 options 14). */
HRESULT CreatePipelineWithBackStencilMasks(ID3D12Device* device,
                                           const D3D12_GRAPHICS_PIPELINE_STATE_DESC& desc,
                                           UINT8 back_read_mask, UINT8 back_write_mask,
                                           ID3D12PipelineState** state_out) {
  Microsoft::WRL::ComPtr<ID3D12Device2> device_2;
  const HRESULT query_result = device->QueryInterface(IID_PPV_ARGS(&device_2));
  if (FAILED(query_result)) {
    return query_result;
  }

  const D3D12_DEPTH_STENCIL_DESC& depth_stencil = desc.DepthStencilState;
  auto face = [&](const D3D12_DEPTH_STENCILOP_DESC& ops, UINT8 read_mask, UINT8 write_mask) {
    return D3D12_DEPTH_STENCILOP_DESC1{ops.StencilFailOp, ops.StencilDepthFailOp,
                                       ops.StencilPassOp, ops.StencilFunc,
                                       read_mask,         write_mask};
  };
  const D3D12_DEPTH_STENCIL_DESC2 depth_stencil_2 = {
      .DepthEnable = depth_stencil.DepthEnable,
      .DepthWriteMask = depth_stencil.DepthWriteMask,
      .DepthFunc = depth_stencil.DepthFunc,
      .StencilEnable = depth_stencil.StencilEnable,
      .FrontFace = face(depth_stencil.FrontFace, depth_stencil.StencilReadMask,
                        depth_stencil.StencilWriteMask),
      .BackFace = face(depth_stencil.BackFace, back_read_mask, back_write_mask),
      .DepthBoundsTestEnable = FALSE};

  D3D12_RT_FORMAT_ARRAY rt_formats = {};
  std::copy(std::begin(desc.RTVFormats), std::end(desc.RTVFormats), rt_formats.RTFormats);
  rt_formats.NumRenderTargets = desc.NumRenderTargets;

  struct {
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_ROOT_SIGNATURE,
                            ID3D12RootSignature*>
        root_signature;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_VS, D3D12_SHADER_BYTECODE> vs;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_PS, D3D12_SHADER_BYTECODE> ps;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DS, D3D12_SHADER_BYTECODE> ds;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_HS, D3D12_SHADER_BYTECODE> hs;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_GS, D3D12_SHADER_BYTECODE> gs;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_BLEND, D3D12_BLEND_DESC> blend;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_SAMPLE_MASK, UINT> sample_mask;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_RASTERIZER, D3D12_RASTERIZER_DESC>
        rasterizer;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL2,
                            D3D12_DEPTH_STENCIL_DESC2>
        depth_stencil;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_INPUT_LAYOUT,
                            D3D12_INPUT_LAYOUT_DESC>
        input_layout;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_IB_STRIP_CUT_VALUE,
                            D3D12_INDEX_BUFFER_STRIP_CUT_VALUE>
        ib_strip_cut_value;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_PRIMITIVE_TOPOLOGY,
                            D3D12_PRIMITIVE_TOPOLOGY_TYPE>
        primitive_topology_type;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_RENDER_TARGET_FORMATS,
                            D3D12_RT_FORMAT_ARRAY>
        rt_formats;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL_FORMAT, DXGI_FORMAT>
        dsv_format;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_SAMPLE_DESC, DXGI_SAMPLE_DESC>
        sample_desc;
    PipelineStreamSubobject<D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_FLAGS, D3D12_PIPELINE_STATE_FLAGS>
        flags;
  } stream;
  stream.root_signature.value = desc.pRootSignature;
  stream.vs.value = desc.VS;
  stream.ps.value = desc.PS;
  stream.ds.value = desc.DS;
  stream.hs.value = desc.HS;
  stream.gs.value = desc.GS;
  stream.blend.value = desc.BlendState;
  stream.sample_mask.value = desc.SampleMask;
  stream.rasterizer.value = desc.RasterizerState;
  stream.depth_stencil.value = depth_stencil_2;
  stream.input_layout.value = desc.InputLayout;
  stream.ib_strip_cut_value.value = desc.IBStripCutValue;
  stream.primitive_topology_type.value = desc.PrimitiveTopologyType;
  stream.rt_formats.value = rt_formats;
  stream.dsv_format.value = desc.DSVFormat;
  stream.sample_desc.value = desc.SampleDesc;
  stream.flags.value = desc.Flags;
  const D3D12_PIPELINE_STATE_STREAM_DESC stream_desc = {sizeof(stream), &stream};
  return device_2->CreatePipelineState(&stream_desc, IID_PPV_ARGS(state_out));
}

}  // namespace

DXBCOptions PipelineCache::GetDXBCOptions() const {
  const D3D12Settings& settings = command_processor_.GetD3D12Settings();
  DXBCOptions options;
  options.source_map = settings.dxbc_source_map.Get();
  options.use_switch = settings.dxbc_switch.Get();
  options.fuzzy_alpha_epsilon = settings.use_fuzzy_alpha_epsilon.Get();
  options.scaled_texture_offsets =
      command_processor_.GetXenosSettings().draw_resolution_scaled_texture_offsets.Get();
  options.exact_texture_fetch = command_processor_.GetXenosSettings().exact_texture_fetch.Get();
  return options;
}

PipelineCache::PipelineCache(D3D12CommandProcessor& command_processor,
                             const xenos::RegisterFile& register_file,
                             const D3D12RenderTargetCache& render_target_cache,
                             bool bindless_resources_used)
    : command_processor_(command_processor),
      register_file_(register_file),
      render_target_cache_(render_target_cache),
      bindless_resources_used_(bindless_resources_used) {
  const gpu::d3d12::D3D12Provider& provider = command_processor_.GetD3D12Provider();

  bool edram_rov_used =
      render_target_cache.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;

  shader_translator_ = std::make_unique<DXBCShaderTranslator>(
      command_processor_.GetXenosSettings(), GetDXBCOptions(), provider.GetAdapterVendorID(),
      bindless_resources_used_, edram_rov_used,
      !render_target_cache_.IsGammaRenderTargetAsUnorm16(),
      render_target_cache_.IsMSAA2xSupported(), render_target_cache_.GetDrawResolutionScaleX(),
      render_target_cache_.GetDrawResolutionScaleY(), provider.GetGraphicsAnalysis() != nullptr);

  if (edram_rov_used) {
    depth_only_pixel_shader_ = shader_translator_->CreateDepthOnlyPixelShader();
  }
}

void PipelineCache::AnalyzeShaderUCode(Shader& shader) {
  if (shader.IsUcodeAnalyzed()) {
    return;
  }
  shader.AnalyzeUcode(ucode_disasm_buffer_,
                      command_processor_.GetXenosSettings().dump_shaders.Get());
}

PipelineCache::~PipelineCache() {
  log::NoThrow(log::gpu, [this] { Shutdown(); });
}

bool PipelineCache::Initialize() {
  const gpu::d3d12::D3D12Provider& provider = command_processor_.GetD3D12Provider();

  dxbc_converter_ = nullptr;
  dxc_utils_ = nullptr;
  dxc_compiler_ = nullptr;
  if (command_processor_.GetD3D12Settings().dxbc_disasm_dxilconv.Get()) {
    if (FAILED(provider.DXBCConverterCreateInstance(CLSID_DxbcConverter,
                                                    IID_PPV_ARGS(&dxbc_converter_)))) {
      REXGPU_ERROR(
          "Failed to create DxbcConverter, converted DXIL disassembly for "
          "debugging will be unavailable");
    }
    if (FAILED(provider.DxcCreateInstance(CLSID_DxcUtils, IID_PPV_ARGS(&dxc_utils_)))) {
      REXGPU_ERROR(
          "Failed to create DxcUtils, converted DXIL disassembly for debugging "
          "will be unavailable");
    }
    if (FAILED(provider.DxcCreateInstance(CLSID_DxcCompiler, IID_PPV_ARGS(&dxc_compiler_)))) {
      REXGPU_ERROR(
          "Failed to create DxcCompiler, converted DXIL disassembly for "
          "debugging will be unavailable");
    }
  }

  u32 logical_processor_count = rex::platform::GetLogicalProcessorCount();
  if (!logical_processor_count) {
    logical_processor_count = 6;
  }
  // Needed even without creation threads, as loading from the storage may start them.
  creation_threads_busy_ = 0;
  creation_completion_event_ = rex::platform::Event::CreateManualResetEvent(true);
  REX_ASSERT(creation_completion_event_ != nullptr);
  creation_completion_set_event_ = false;
  creation_threads_shutdown_from_ = SIZE_MAX;
  if (command_processor_.GetD3D12Settings().pipeline_creation_threads.Get() != 0) {
    size_t creation_thread_count;
    if (command_processor_.GetD3D12Settings().pipeline_creation_threads.Get() < 0) {
      creation_thread_count = std::max(logical_processor_count * 3 / 4, static_cast<u32>(1));
    } else {
      creation_thread_count = std::min(
          static_cast<u32>(command_processor_.GetD3D12Settings().pipeline_creation_threads.Get()),
          logical_processor_count);
    }
    for (size_t i = 0; i < creation_thread_count; ++i) {
      std::unique_ptr<rex::platform::Thread> creation_thread =
          rex::platform::Thread::Create({}, [this, i]() { CreationThread(i); });
      REX_ASSERT(creation_thread != nullptr);
      creation_thread->SetName("D3D12 Pipelines");
      creation_threads_.push_back(std::move(creation_thread));
    }
  }
  return true;
}

void PipelineCache::Shutdown() {
  // Threads may be creating pipelines, so shut them down before destroying the pipelines.
  StopPrecompile();
  if (!creation_threads_.empty()) {
    {
      std::lock_guard<std::mutex> lock(creation_request_lock_);
      creation_threads_shutdown_from_ = 0;
    }
    creation_request_cond_.notify_all();
    for (auto& thread : creation_threads_) {
      rex::platform::Wait(thread.get(), false);
    }
    creation_threads_.clear();
  }
  creation_completion_event_.reset();

  ShutdownShaderStorage();
  // Nothing builds pipelines any more: write the library (OpenHoD fork).
  library_.Close();
  title_pipelines_seen_ = false;

  current_pipeline_ = nullptr;
  for (const auto& it : pipelines_) {
    ID3D12PipelineState* state = it.second->state.load(std::memory_order_acquire);
    if (state) {
      state->Release();
    }
  }
  pipelines_.clear();
  REX_PROFILE_PLOT("gpu/pipeline_cache/pipelines", 0);

  if (bindless_resources_used_) {
    bindless_sampler_layout_map_.clear();
    bindless_sampler_layouts_.clear();
  }
  texture_binding_layout_map_.clear();
  texture_binding_layouts_.clear();
  shaders_.clear();
  storage_.shader_index = 0;

  gpu::d3d12::objects::ReleaseAndNull(dxc_compiler_);
  gpu::d3d12::objects::ReleaseAndNull(dxc_utils_);
  gpu::d3d12::objects::ReleaseAndNull(dxbc_converter_);
}

void PipelineCache::InitializeShaderStorage(const std::filesystem::path& cache_root, u32 title_id,
                                            bool blocking) {
  ShutdownShaderStorage();

  auto shader_storage_root = cache_root / "shaders";
  // Shareable files can move between hosts, host PSO blobs belong in shaders/local/.
  auto shader_storage_shareable_root = shader_storage_root / "shareable";
  std::error_code storage_ec;
  if (!std::filesystem::exists(shader_storage_shareable_root, storage_ec) && !storage_ec) {
    if (!std::filesystem::create_directories(shader_storage_shareable_root, storage_ec) &&
        !storage_ec) {
      storage_ec = std::make_error_code(std::errc::io_error);
    }
  }
  if (storage_ec) {
    REXGPU_ERROR(
        "Failed to create the shareable shader storage directory, persistent "
        "shader storage will be disabled, path {}, {}",
        rex::string::PathToUTF8(shader_storage_shareable_root), storage_ec.message());
    return;
  }

  bool edram_rov_used =
      render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;
  const bool precompile = command_processor_.GetPrecompileConfig().enabled;

  // OpenHoD fork: with the pre-compile on, the pipelines built are kept in a pipeline library in
  // shaders/local/, so a later start loads them instead of building them again.
  if (precompile && !library_.IsOpen()) {
    library_.Open(command_processor_.GetD3D12Provider().GetDevice(),
                  shader_storage_root / "local" /
                      std::format("{:08X}.{}.d3d12.plib", title_id, edram_rov_used ? "rov" : "rtv"),
                  REXGLUE_BUILD_IDENTITY);
  }

  StorageLoad load;
  auto pipeline_storage_file_path =
      shader_storage_shareable_root /
      std::format("{:08X}.{}.d3d12.xpso", title_id, edram_rov_used ? "rov" : "rtv");
  storage_.pipeline_file_path = pipeline_storage_file_path;
  if (!platform::OpenStorageFile(storage_.pipeline_file, pipeline_storage_file_path)) {
    REXGPU_ERROR(
        "Failed to open the Direct3D 12 pipeline description storage file for "
        "writing, persistent shader storage will be disabled, path {}",
        rex::string::PathToUTF8(pipeline_storage_file_path));
    return;
  }
  storage_.pipeline_file_flush_needed = false;
  const PipelineStorageFileHeader pipeline_storage_file_header =
      GetPipelineStorageFileHeader(edram_rov_used);
  PipelineStorageFileHeader pipeline_storage_file_header_read;
  bool pipeline_storage_valid = false;
  if (platform::ReadStorageFile(storage_.pipeline_file, &pipeline_storage_file_header_read,
                                sizeof(pipeline_storage_file_header_read)) ==
          sizeof(pipeline_storage_file_header_read) &&
      pipeline_storage_file_header_read.magic == pipeline_storage_file_header.magic &&
      pipeline_storage_file_header_read.magic_api == pipeline_storage_file_header.magic_api &&
      pipeline_storage_file_header_read.version == pipeline_storage_file_header.version) {
    pipeline_storage_valid = true;
    const u64 pipeline_storage_file_size = platform::GetStorageFileSize(pipeline_storage_file_path);
    size_t pipeline_storage_description_count = static_cast<size_t>(
        pipeline_storage_file_size >= sizeof(pipeline_storage_file_header_read)
            ? (pipeline_storage_file_size - sizeof(pipeline_storage_file_header_read)) /
                  sizeof(PipelineStoredDescription)
            : 0);
    if (pipeline_storage_description_count) {
      load.pipelines.resize(pipeline_storage_description_count);
      load.pipelines.resize(
          platform::ReadStorageFile(storage_.pipeline_file, load.pipelines.data(),
                                    pipeline_storage_description_count *
                                        sizeof(PipelineStoredDescription)) /
          sizeof(PipelineStoredDescription));
      for (size_t i = 0; i < load.pipelines.size(); ++i) {
        if (XXH3_64bits(&load.pipelines[i].description, sizeof(load.pipelines[i].description)) !=
            load.pipelines[i].description_hash) {
          load.pipelines.resize(i);
          break;
        }
      }
    }
  }
  if (const size_t repeats = pipeline_storage::RemoveRepeats(load.pipelines)) {
    pipeline_storage::RewriteDescriptions(
        storage_.pipeline_file, storage_.pipeline_file_path, sizeof(pipeline_storage_file_header),
        std::span<const PipelineStoredDescription>(load.pipelines));
    REXGPU_INFO("Pipeline storage: {} repeated descriptions removed, {} kept", repeats,
                load.pipelines.size());
  }
  const size_t pipelines_in_storage_file = load.pipelines.size();

  auto shader_storage_file_path =
      shader_storage_shareable_root / std::format("{:08X}.xsh", title_id);
  storage_.shader_file_path = shader_storage_file_path;
  if (!platform::OpenStorageFile(storage_.shader_file, shader_storage_file_path)) {
    REXGPU_ERROR(
        "Failed to open the title shader storage file for writing, persistent "
        "shader storage will be disabled, path {}",
        rex::string::PathToUTF8(shader_storage_file_path));
    storage_.pipeline_file.close();
    return;
  }
  ++storage_.shader_index;
  storage_.shader_file_flush_needed = false;
  bool shader_storage_valid = false;
  u64 shader_storage_valid_bytes = 0;
  if (shader_storage_file::ReadHeader(storage_.shader_file)) {
    shader_storage_valid = true;
    shader_storage_valid_bytes = sizeof(shader_storage_file::Header);
    const u64 shader_storage_file_size = platform::GetStorageFileSize(shader_storage_file_path);
    ShaderStoredHeader shader_header;
    while (true) {
      if (platform::ReadStorageFile(storage_.shader_file, &shader_header, sizeof(shader_header)) !=
          sizeof(shader_header)) {
        break;
      }
      size_t ucode_byte_count = shader_header.ucode_dword_count * sizeof(u32);
      StoredShaderData& shader = load.shaders.emplace_back();
      shader.type = shader_header.type;
      shader.in_storage_file = true;
      const u64 ucode_offset = shader_storage_valid_bytes + sizeof(shader_header);
      if (!ReadStoredUcode(storage_.shader_file,
                           shader_storage_file_size - std::min(shader_storage_file_size, ucode_offset),
                           shader_header.ucode_dword_count, shader.ucode)) {
        load.shaders.pop_back();
        break;
      }
      shader.hash = XXH3_64bits(shader.ucode.data(), ucode_byte_count);
      if (shader_header.ucode_data_hash != shader.hash) {
        load.shaders.pop_back();
        break;
      }
      shader_storage_valid_bytes += sizeof(shader_header) + ucode_byte_count;
    }
  }
  const size_t shaders_in_storage_file = load.shaders.size();

  // The title's own shaders and pipeline seeds (gpu/shader_precompile.h).
  if (precompile) {
    AppendPrecompileSources(load, TakePrecompileSources(), edram_rov_used);
  }

  u64 load_start = rex::Clock::GetHostTickCount();
  std::vector<const Shader*> shaders_to_store = LoadStoredPipelines(load, blocking, false);
  REXGPU_INFO(
      "Shader storage: {} shaders ({} from the storage file) and {} pipeline descriptions "
      "({} from the storage file) loaded in {} milliseconds{}",
      load.shaders.size(), shaders_in_storage_file, load.pipelines.size(),
      pipelines_in_storage_file,
      (rex::Clock::GetHostTickCount() - load_start) * 1000 / rex::Clock::GetHostTickFrequency(),
      precompile ? ", pipelines building in the background" : "");

  if (shader_storage_valid) {
    platform::ResetStorageFile(storage_.shader_file, storage_.shader_file_path,
                               shader_storage_valid_bytes);
  } else {
    shader_storage_file::Start(storage_.shader_file, storage_.shader_file_path);
  }

  if (pipeline_storage_valid) {
    platform::ResetStorageFile(
        storage_.pipeline_file, storage_.pipeline_file_path,
        static_cast<u64>(sizeof(pipeline_storage_file_header) +
                         sizeof(PipelineStoredDescription) * pipelines_in_storage_file));
  } else {
    platform::ResetStorageFile(storage_.pipeline_file, storage_.pipeline_file_path, 0);
    platform::AppendStorageFile(storage_.pipeline_file, &pipeline_storage_file_header,
                                sizeof(pipeline_storage_file_header));
  }

  storage_.cache_root = cache_root;
  storage_.title_id = title_id;

  storage_.write_flush_shaders = false;
  storage_.write_flush_pipelines = false;
  storage_.write_save_library = false;
  storage_.write_thread_shutdown = false;
  storage_.write_thread = rex::platform::Thread::Create({}, [this]() { StorageWriteThread(); });
  REX_ASSERT(storage_.write_thread != nullptr);
  storage_.write_thread->SetName("D3D12 Storage writer");

  // The title's own shaders not in the storage file yet go into it, so the stock storage replay
  // (with the pre-compile off) has them too.
  QueueShadersForStorage(shaders_to_store);
}

void PipelineCache::OnPrecompileSourcesAdded() {
  if (!command_processor_.GetPrecompileConfig().enabled) {
    return;
  }
  std::vector<PrecompileSource> sources = TakePrecompileSources();
  if (sources.empty()) {
    return;
  }
  const bool edram_rov_used =
      render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;
  StorageLoad load;
  AppendPrecompileSources(load, std::move(sources), edram_rov_used);
  u64 load_start = rex::Clock::GetHostTickCount();
  // Once the title has drawn, the async creation threads may translate too: take turns with them.
  std::vector<const Shader*> shaders_to_store =
      LoadStoredPipelines(load, false, title_pipelines_seen_);
  REXGPU_INFO("Shader pre-compile: {} shaders and {} pipeline descriptions added in {} milliseconds",
              load.shaders.size(), load.pipelines.size(),
              (rex::Clock::GetHostTickCount() - load_start) * 1000 /
                  rex::Clock::GetHostTickFrequency());
  QueueShadersForStorage(shaders_to_store);
}

PipelineCache::PipelineStorageFileHeader PipelineCache::GetPipelineStorageFileHeader(
    bool edram_rov_used) {
  PipelineStorageFileHeader header;
  // 'XEPS'.
  header.magic = 0x53504558;
  // 'DXRO' or 'DXRT'.
  header.magic_api = edram_rov_used ? 0x4F525844 : 0x54525844;
  header.version = pipeline_storage::CombineVersions(
      PipelineDescription::kVersion, DXBCShaderTranslator::Modification::kVersion);
  // What tools that ship seeds read from rex/gpu/shader_precompile.h (OpenHoD fork).
  static_assert(pipeline_storage::CombineVersions(PipelineDescription::kVersion,
                                                  DXBCShaderTranslator::Modification::kVersion) ==
                    kD3D12PipelineSeedVersion,
                "update kD3D12PipelineSeedVersion in rex/gpu/shader_precompile.h");
  static_assert(sizeof(PipelineStoredDescription) == kD3D12PipelineSeedRecordSize,
                "update kD3D12PipelineSeedRecordSize in rex/gpu/shader_precompile.h");
  return header;
}

void PipelineCache::AppendPrecompileSources(StorageLoad& load,
                                            std::vector<PrecompileSource> sources,
                                            bool edram_rov_used) {
  const PipelineStorageFileHeader expected = GetPipelineStorageFileHeader(edram_rov_used);
  for (PrecompileSource& source : sources) {
    size_t shaders = 0;
    for (PrecompileShader& shader : source.shaders) {
      if (shader.ucode.empty()) {
        continue;
      }
      StoredShaderData& data = load.shaders.emplace_back();
      data.type = shader.type;
      data.hash = XXH3_64bits(shader.ucode.data(), shader.ucode.size() * sizeof(u32));
      data.ucode = std::move(shader.ucode);
      data.in_storage_file = false;
      ++shaders;
    }
    size_t pipelines = 0;
    for (const std::filesystem::path& seed : source.pipeline_seeds) {
      std::ifstream in(seed, std::ios::binary);
      if (!in) {
        continue;
      }
      PipelineStorageFileHeader header;
      if (!in.read(reinterpret_cast<char*>(&header), sizeof(header)) ||
          header.magic != expected.magic || header.magic_api != expected.magic_api ||
          header.version != expected.version) {
        REXGPU_INFO("Shader pre-compile: seed {} is for another storage version or render path, skipped",
                    rex::string::PathToUTF8(seed));
        continue;
      }
      PipelineStoredDescription description;
      while (in.read(reinterpret_cast<char*>(&description), sizeof(description))) {
        if (XXH3_64bits(&description.description, sizeof(description.description)) !=
            description.description_hash) {
          REXGPU_WARN("Shader pre-compile: seed {} is damaged after {} descriptions",
                      rex::string::PathToUTF8(seed), pipelines);
          break;
        }
        load.pipelines.push_back(description);
        ++pipelines;
      }
    }
    REXGPU_INFO("Shader pre-compile: {} gave {} shaders and {} pipeline descriptions", source.name,
                shaders, pipelines);
  }
  AppendSubstitutes(load);
}

void PipelineCache::AppendSubstitutes(StorageLoad& load) {
  // OpenHoD: the title draws with its substitutes' copies (rex/gpu/shader_substitute.h), not with the
  // shaders it gave or recorded: add the copies, and a twin of every pipeline that names a substituted
  // pixel shader, with the copy's hash, so the pipelines it will draw with are the ones built.
  std::unordered_map<u64, u64> substituted;
  std::set<u64> known;
  for (const StoredShaderData& data : load.shaders) {
    known.insert(data.hash);
  }
  const size_t shader_count = load.shaders.size();
  for (size_t i = 0; i < shader_count; ++i) {
    if (load.shaders[i].type != xenos::ShaderType::kPixel || load.shaders[i].ucode.empty()) {
      continue;
    }
    const u32* original = load.shaders[i].ucode.data();
    const u32 dword_count = static_cast<u32>(load.shaders[i].ucode.size());
    const u32* copy = SubstituteShader(xenos::ShaderType::kPixel, original, dword_count);
    if (copy == original) {
      continue;
    }
    const u64 copy_hash = XXH3_64bits(copy, dword_count * sizeof(u32));
    substituted.emplace(load.shaders[i].hash, copy_hash);
    if (known.insert(copy_hash).second) {
      StoredShaderData data;
      data.type = xenos::ShaderType::kPixel;
      data.hash = copy_hash;
      data.ucode.assign(copy, copy + dword_count);
      data.in_storage_file = false;
      load.shaders.push_back(std::move(data));  // (after the reads above: it may move the vector)
    }
  }
  if (substituted.empty()) {
    return;
  }
  std::set<u64> descriptions;
  for (const PipelineStoredDescription& stored : load.pipelines) {
    descriptions.insert(stored.description_hash);
  }
  size_t twins = 0;
  const size_t pipeline_count = load.pipelines.size();
  for (size_t i = 0; i < pipeline_count; ++i) {
    PipelineStoredDescription twin = load.pipelines[i];
    const auto it = substituted.find(twin.description.pixel_shader_hash);
    if (!twin.description.pixel_shader_hash || it == substituted.end()) {
      continue;
    }
    twin.description.pixel_shader_hash = it->second;
    twin.description_hash = XXH3_64bits(&twin.description, sizeof(twin.description));
    if (descriptions.insert(twin.description_hash).second) {
      load.pipelines.push_back(twin);
      ++twins;
    }
  }
  REXGPU_INFO("Shader pre-compile: {} substituted pixel shaders, {} pipeline descriptions for them",
              substituted.size(), twins);
}

std::vector<const Shader*> PipelineCache::LoadStoredPipelines(StorageLoad& load, bool blocking,
                                                              bool lock_translations) {
  const bool precompile = command_processor_.GetPrecompileConfig().enabled;
  bool edram_rov_used =
      render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;

  std::set<std::pair<u64, u64>> shader_translations_needed;
  for (const PipelineStoredDescription& stored : load.pipelines) {
    shader_translations_needed.emplace(stored.description.vertex_shader_hash,
                                       stored.description.vertex_shader_modification);
    if (stored.description.pixel_shader_hash) {
      shader_translations_needed.emplace(stored.description.pixel_shader_hash,
                                         stored.description.pixel_shader_modification);
    }
  }

  // Register the shaders and create the translations the pipelines need (this thread only: the
  // shader and translation maps are the processor thread's).
  std::vector<const Shader*> shaders_to_store;
  std::set<D3D12Shader*> shaders_seen;
  // One work item per shader, its translations done in order by one worker: two modifications of
  // one shader translated at once race on the shader's binding lists (as the stock storage load).
  std::vector<std::vector<D3D12Shader::D3D12Translation*>> shaders_to_translate;
  // Only shaders and translations made in this call are translated here and removed again on a
  // failure: one the title already has may be in flight on an async creation thread (a pending
  // pipeline points at it), so that one is left to the creation threads.
  std::set<D3D12Shader*> shaders_created;
  for (const StoredShaderData& data : load.shaders) {
    const bool shader_existed = shaders_.find(data.hash) != shaders_.end();
    D3D12Shader* shader = LoadShader(data.type, data.ucode.data(),
                                     static_cast<u32>(data.ucode.size()), data.hash);
    if (!shader_existed) {
      shaders_created.insert(shader);
    }
    if (data.in_storage_file) {
      if (shader->GetUcodeStorageIndex() == storage_.shader_index) {
        continue;  // A duplicate in the file.
      }
      shader->SetUcodeStorageIndex(storage_.shader_index);
    }
    if (!shaders_seen.insert(shader).second) {
      continue;
    }
    if (!data.in_storage_file) {
      shaders_to_store.push_back(shader);
    }
    if (!shader->IsUcodeAnalyzed()) {
      shader->AnalyzeUcode(ucode_disasm_buffer_,
                           command_processor_.GetXenosSettings().dump_shaders.Get());
    }
    std::vector<D3D12Shader::D3D12Translation*> shader_translations;
    for (auto it = shader_translations_needed.lower_bound(std::make_pair(data.hash, u64(0)));
         it != shader_translations_needed.end() && it->first == data.hash; ++it) {
      if (shader->GetTranslation(it->second)) {
        continue;  // The title's own (translated, failed or pending on a creation thread).
      }
      auto* translation =
          static_cast<D3D12Shader::D3D12Translation*>(shader->GetOrCreateTranslation(it->second));
      if (!translation->IsTranslated()) {
        shader_translations.push_back(translation);
      }
    }
    if (!shader_translations.empty()) {
      shaders_to_translate.push_back(std::move(shader_translations));
    }
  }

  // Translate on worker threads (this thread waits: shader analysis and the maps stay its own).
  if (!shaders_to_translate.empty()) {
    size_t logical_processor_count = rex::platform::GetLogicalProcessorCount();
    if (!logical_processor_count) {
      logical_processor_count = 6;
    }
    const size_t thread_count = std::max<size_t>(
        1, std::min(shaders_to_translate.size(), logical_processor_count - static_cast<size_t>(1)));
    std::atomic<size_t> next_shader{0};
    std::mutex failed_mutex;
    std::vector<D3D12Shader::D3D12Translation*> failed;
    auto translation_thread_function = [&]() {
      const gpu::d3d12::D3D12Provider& provider = command_processor_.GetD3D12Provider();
      DXBCShaderTranslator translator(
          command_processor_.GetXenosSettings(), GetDXBCOptions(), provider.GetAdapterVendorID(),
          bindless_resources_used_, edram_rov_used,
          !render_target_cache_.IsGammaRenderTargetAsUnorm16(),
          render_target_cache_.IsMSAA2xSupported(), render_target_cache_.GetDrawResolutionScaleX(),
          render_target_cache_.GetDrawResolutionScaleY(),
          provider.GetGraphicsAnalysis() != nullptr);
      IDxbcConverter* dxbc_converter = nullptr;
      IDxcUtils* dxc_utils = nullptr;
      IDxcCompiler* dxc_compiler = nullptr;
      if (command_processor_.GetD3D12Settings().dxbc_disasm_dxilconv.Get() && dxbc_converter_ &&
          dxc_utils_ && dxc_compiler_) {
        provider.DXBCConverterCreateInstance(CLSID_DxbcConverter, IID_PPV_ARGS(&dxbc_converter));
        provider.DxcCreateInstance(CLSID_DxcUtils, IID_PPV_ARGS(&dxc_utils));
        provider.DxcCreateInstance(CLSID_DxcCompiler, IID_PPV_ARGS(&dxc_compiler));
      }
      for (;;) {
        const size_t index = next_shader.fetch_add(1);
        if (index >= shaders_to_translate.size()) {
          break;
        }
        for (D3D12Shader::D3D12Translation* translation : shaders_to_translate[index]) {
          std::unique_lock<std::mutex> turn(translation_request_lock_, std::defer_lock);
          if (lock_translations) {
            turn.lock();
          }
          // Only new translations are removed on failure, so earlier failures are not retried.
          if (!translation->IsTranslated() &&
              !TranslateAnalyzedShader(translator, *translation, dxbc_converter, dxc_utils,
                                       dxc_compiler)) {
            std::lock_guard<std::mutex> lock(failed_mutex);
            failed.push_back(translation);
          }
        }
      }
      if (dxc_compiler) {
        dxc_compiler->Release();
      }
      if (dxc_utils) {
        dxc_utils->Release();
      }
      if (dxbc_converter) {
        dxbc_converter->Release();
      }
    };
    std::vector<std::unique_ptr<rex::platform::Thread>> translation_threads;
    for (size_t i = 0; i < thread_count; ++i) {
      auto thread = rex::platform::Thread::Create({}, translation_thread_function);
      REX_ASSERT(thread != nullptr);
      thread->SetName("Shader Translation");
      translation_threads.push_back(std::move(thread));
    }
    for (auto& thread : translation_threads) {
      rex::platform::Wait(thread.get(), false);
    }
    for (D3D12Shader::D3D12Translation* translation : failed) {
      D3D12Shader* shader = static_cast<D3D12Shader*>(&translation->GetShader());
      shader->DestroyTranslation(translation->GetModification());
      if (shader->GetTranslations().empty() && shaders_created.count(shader)) {
        std::erase(shaders_to_store, shader);
        shaders_.erase(shader->GetUcodeDataHash());
      }
    }
  }

  // The pipelines, not built yet.
  // With the dynamic depth bias the runtime key has no bias, so stored biased keys are loaded as
  // that key. Storage from a dynamic device has zero bias, so a device without it misses those.
  const bool normalize_depth_bias =
      !edram_rov_used && command_processor_.GetD3D12Provider().IsDynamicDepthBiasSupported();
  std::vector<Pipeline*> new_pipelines;
  for (const PipelineStoredDescription& pipeline_stored_description : load.pipelines) {
    PipelineDescription normalized_description{};
    u64 description_hash = pipeline_stored_description.description_hash;
    if (normalize_depth_bias) {
      std::memcpy(&normalized_description, &pipeline_stored_description.description,
                  sizeof(normalized_description));
      normalized_description.depth_bias = 0;
      normalized_description.depth_bias_slope_scaled = 0.0f;
      description_hash = XXH3_64bits(&normalized_description, sizeof(normalized_description));
    }
    const PipelineDescription& pipeline_description =
        normalize_depth_bias ? normalized_description : pipeline_stored_description.description;
    auto found_range = pipelines_.equal_range(description_hash);
    bool pipeline_found = false;
    for (auto it = found_range.first; it != found_range.second; ++it) {
      Pipeline* found_pipeline = it->second.get();
      if (found_pipeline->description.description == pipeline_description) {
        pipeline_found = true;
        break;
      }
    }
    if (pipeline_found) {
      continue;
    }

    PipelineRuntimeDescription pipeline_runtime_description;
    auto vertex_shader_it = shaders_.find(pipeline_description.vertex_shader_hash);
    if (vertex_shader_it == shaders_.end()) {
      continue;
    }
    D3D12Shader* vertex_shader = vertex_shader_it->second.get();
    pipeline_runtime_description.vertex_shader = static_cast<D3D12Shader::D3D12Translation*>(
        vertex_shader->GetTranslation(pipeline_description.vertex_shader_modification));
    if (!pipeline_runtime_description.vertex_shader ||
        !pipeline_runtime_description.vertex_shader->IsTranslated() ||
        !pipeline_runtime_description.vertex_shader->IsValid()) {
      continue;
    }
    D3D12Shader* pixel_shader;
    if (pipeline_description.pixel_shader_hash) {
      auto pixel_shader_it = shaders_.find(pipeline_description.pixel_shader_hash);
      if (pixel_shader_it == shaders_.end()) {
        continue;
      }
      pixel_shader = pixel_shader_it->second.get();
      pipeline_runtime_description.pixel_shader = static_cast<D3D12Shader::D3D12Translation*>(
          pixel_shader->GetTranslation(pipeline_description.pixel_shader_modification));
      if (!pipeline_runtime_description.pixel_shader ||
          !pipeline_runtime_description.pixel_shader->IsTranslated() ||
          !pipeline_runtime_description.pixel_shader->IsValid()) {
        continue;
      }
    } else {
      pixel_shader = nullptr;
      pipeline_runtime_description.pixel_shader = nullptr;
    }
    GeometryShaderKey pipeline_geometry_shader_key;
    pipeline_runtime_description.geometry_shader =
        GetGeometryShaderKey(
            pipeline_description.geometry_shader,
            DXBCShaderTranslator::Modification(pipeline_description.vertex_shader_modification),
            DXBCShaderTranslator::Modification(pipeline_description.pixel_shader_modification),
            pipeline_geometry_shader_key)
            ? &GetGeometryShader(pipeline_geometry_shader_key)
            : nullptr;
    pipeline_runtime_description.root_signature = command_processor_.GetRootSignature(
        vertex_shader, pixel_shader,
        Shader::IsHostVertexShaderTypeDomain(
            DXBCShaderTranslator::Modification(pipeline_description.vertex_shader_modification)
                .vertex.host_vertex_shader_type));
    if (!pipeline_runtime_description.root_signature) {
      continue;
    }
    std::memcpy(&pipeline_runtime_description.description, &pipeline_description,
                sizeof(pipeline_description));

    auto new_pipeline_owner = std::make_unique<Pipeline>();
    Pipeline* new_pipeline = new_pipeline_owner.get();
    std::memcpy(&new_pipeline->description, &pipeline_runtime_description,
                sizeof(pipeline_runtime_description));
    new_pipeline->root_signature.store(pipeline_runtime_description.root_signature,
                                       std::memory_order_release);
    u32 bound_rts = 0;
    for (u32 i = 0; i < xenos::kMaxColorRenderTargets; ++i) {
      if (pipeline_runtime_description.description.render_targets[i].used) {
        bound_rts |= static_cast<u32>(1) << i;
      }
    }
    u32 shader_writes_color_targets =
        pipeline_runtime_description.pixel_shader
            ? pipeline_runtime_description.pixel_shader->GetShader().GetWritesColorTargets()
            : 0;
    bool shader_writes_depth =
        pipeline_runtime_description.pixel_shader
            ? pipeline_runtime_description.pixel_shader->GetShader().IsDepthWritten()
            : pipeline_runtime_description.description.depth_write != 0;
    new_pipeline->priority = pipeline_priority::CalculatePipelinePriority(
        bound_rts, shader_writes_color_targets, shader_writes_depth);
    // A stored or seeded pipeline that fails is created once more from a draw's state.
    new_pipeline->failure.MarkFromStorage();
    pipelines_.emplace(description_hash, std::move(new_pipeline_owner));
    REX_PROFILE_PLOT("gpu/pipeline_cache/pipelines", pipelines_.size());
    new_pipelines.push_back(new_pipeline);
  }

  if (new_pipelines.empty()) {
    return shaders_to_store;
  }

  if (precompile) {
    // Built on the pre-compile threads while the title runs (a draw that needs one first takes it
    // over: ClaimPrecompiledPipeline).
    QueuePrecompile(std::move(new_pipelines));
    return shaders_to_store;
  }

  // The stock storage replay: built now, on the creation threads and this one.
  u64 pipeline_creation_start = rex::Clock::GetHostTickCount();
  size_t logical_processor_count = rex::platform::GetLogicalProcessorCount();
  if (!logical_processor_count) {
    logical_processor_count = 6;
  }
  size_t creation_thread_original_count = creation_threads_.size();
  size_t creation_thread_needed_count = std::max(
      std::min(new_pipelines.size(), logical_processor_count) - static_cast<size_t>(1),
      creation_thread_original_count);
  while (creation_threads_.size() < creation_thread_needed_count) {
    size_t creation_thread_index = creation_threads_.size();
    std::unique_ptr<rex::platform::Thread> creation_thread = rex::platform::Thread::Create(
        {}, [this, creation_thread_index]() { CreationThread(creation_thread_index); });
    REX_ASSERT(creation_thread != nullptr);
    creation_thread->SetName("D3D12 Pipelines");
    creation_threads_.push_back(std::move(creation_thread));
  }
  for (Pipeline* new_pipeline : new_pipelines) {
    if (!creation_threads_.empty()) {
      new_pipeline->creation.MarkQueued();
      {
        std::lock_guard<std::mutex> lock(creation_request_lock_);
        creation_queue_.push(new_pipeline);
      }
      creation_request_cond_.notify_one();
    } else {
      ID3D12PipelineState* state = CreateD3D12Pipeline(new_pipeline->description);
      if (!state) {
        new_pipeline->failure.MarkFailed();
      }
      new_pipeline->state.store(state, std::memory_order_release);
    }
  }
  if (!creation_threads_.empty()) {
    CreateQueuedPipelinesOnProcessorThread();
    if (creation_threads_.size() > creation_thread_original_count) {
      {
        std::lock_guard<std::mutex> lock(creation_request_lock_);
        creation_threads_shutdown_from_ = creation_thread_original_count;
        // The queue is empty after CreateQueuedPipelinesOnProcessorThread.
      }
      creation_request_cond_.notify_all();
      while (creation_threads_.size() > creation_thread_original_count) {
        rex::platform::Wait(creation_threads_.back().get(), false);
        creation_threads_.pop_back();
      }
      bool await_creation_completion_event;
      {
        std::lock_guard<std::mutex> lock(creation_request_lock_);
        creation_threads_shutdown_from_ = SIZE_MAX;
        await_creation_completion_event = blocking && creation_threads_busy_ != 0;
        if (await_creation_completion_event) {
          creation_completion_event_->Reset();
          creation_completion_set_event_ = true;
        }
      }
      if (await_creation_completion_event) {
        creation_request_cond_.notify_one();
        rex::platform::Wait(creation_completion_event_.get(), false);
      }
    }
  }
  REXGPU_INFO(
      "Created {} graphics pipelines (not including reading the "
      "descriptions) from the storage in {} milliseconds",
      new_pipelines.size(),
      (rex::Clock::GetHostTickCount() - pipeline_creation_start) * 1000 /
          rex::Clock::GetHostTickFrequency());
  return shaders_to_store;
}

void PipelineCache::QueueShadersForStorage(const std::vector<const Shader*>& shaders) {
  if (shaders.empty() || !storage_.shader_file.is_open() || !storage_.write_thread) {
    return;
  }
  {
    std::lock_guard<std::mutex> lock(storage_.write_request_lock);
    for (const Shader* shader : shaders) {
      if (shader->GetUcodeStorageIndex() == storage_.shader_index) {
        continue;
      }
      const_cast<Shader*>(shader)->SetUcodeStorageIndex(storage_.shader_index);
      storage_.write_shader_queue.push_back(shader);
    }
  }
  storage_.shader_file_flush_needed = true;
  storage_.write_request_cond.notify_all();
}

// ---------------------------------------------------------------- the pre-compile (OpenHoD fork)

void PipelineCache::QueuePrecompile(std::vector<Pipeline*> pipelines) {
  const CommandProcessor::PrecompileConfig& config = command_processor_.GetPrecompileConfig();
  {
    std::lock_guard<std::mutex> lock(precompile_lock_);
    if (precompile_shutdown_) {
      return;
    }
    if (precompile_total_ == precompile_done_) {
      // A new run (the first, or a batch added after the last one finished).
      precompile_total_ = 0;
      precompile_done_ = 0;
      precompile_loaded_ = 0;
      precompile_start_ = std::chrono::steady_clock::now();
      precompile_eta_.Reset();
    }
    for (Pipeline* pipeline : pipelines) {
      pipeline->precompile_counted.store(false, std::memory_order_relaxed);
      pipeline->precompile.store(true, std::memory_order_release);
      pipeline->creation.MarkQueued();
      precompile_queue_.push_back(pipeline);
    }
    precompile_total_ += static_cast<u32>(pipelines.size());
    while (precompile_threads_.size() < std::max<u32>(config.threads, 1)) {
      auto thread = rex::platform::Thread::Create({}, [this]() { PrecompileThread(); });
      REX_ASSERT(thread != nullptr);
      thread->SetName("Shader Pre-compile");
      thread->SetPriority(config.priority);
      precompile_threads_.push_back(std::move(thread));
    }
    UpdatePrecompileOverlay(true);
  }
  precompile_cond_.notify_all();
}

void PipelineCache::PrecompileThread() {
  for (;;) {
    Pipeline* pipeline;
    {
      std::unique_lock<std::mutex> lock(precompile_lock_);
      precompile_cond_.wait(lock, [this] { return precompile_shutdown_ || !precompile_queue_.empty(); });
      if (precompile_shutdown_) {
        return;
      }
      pipeline = precompile_queue_.front();
      precompile_queue_.pop_front();
    }
    // A draw that needed it first took it over (and counted it): ClaimPrecompiledPipeline.
    if (!pipeline->creation.TakeForWorker()) {
      continue;
    }
    bool loaded = false;
    CreateQueuedPipeline(pipeline, &loaded);
    FinishAsyncPipelineCreation(pipeline->creation, creation_request_lock_, creation_done_cond_);
    CountPrecompiledPipeline(pipeline, loaded);
    // A long first build keeps most of its work if the process is killed (at most every 30 s).
    library_.SaveIfDue();
  }
}

void PipelineCache::CountPrecompiledPipeline(Pipeline* pipeline, bool loaded) {
  if (pipeline->precompile.load(std::memory_order_acquire) &&
      !pipeline->precompile_counted.exchange(true, std::memory_order_acq_rel)) {
    PrecompileItemDone(loaded);
  }
}

void PipelineCache::PrecompileItemDone(bool loaded) {
  bool finished;
  {
    std::lock_guard<std::mutex> lock(precompile_lock_);
    ++precompile_done_;
    if (loaded) {
      ++precompile_loaded_;
    }
    finished = precompile_done_ >= precompile_total_;
    UpdatePrecompileOverlay(finished);
  }
  if (finished) {
    // The storage writer serializes and writes it: this may be the command thread (a draw claimed
    // the last pipeline), which must not wait for that.
    {
      std::lock_guard<std::mutex> lock(storage_.write_request_lock);
      storage_.write_save_library = true;
    }
    storage_.write_request_cond.notify_all();
  }
}

void PipelineCache::UpdatePrecompileOverlay(bool force) {
  // precompile_lock_ held.
  const auto now = std::chrono::steady_clock::now();
  const std::string label = GetPrecompileLabel();
  const std::string prefix = label.empty() ? std::string() : label + ": ";
  if (precompile_total_ != 0 && precompile_done_ >= precompile_total_) {
    const u64 ms = static_cast<u64>(
        std::chrono::duration_cast<std::chrono::milliseconds>(now - precompile_start_).count());
    REXGPU_INFO("Shader pre-compile: {} pipelines ready in {} milliseconds ({} loaded from the "
                "pipeline library)",
                precompile_total_, ms, precompile_loaded_);
    if (command_processor_.GetPrecompileConfig().overlay) {
      ProgressBoard::Get().Finish(kPrecompileOverlayId,
                                  std::format("{}shaders pre-compiled ({})", prefix, precompile_total_),
                                  8.0, now);
    }
    return;
  }
  if (!command_processor_.GetPrecompileConfig().overlay || (!force && now < precompile_overlay_next_)) {
    return;
  }
  precompile_overlay_next_ = now + std::chrono::milliseconds(100);
  const f32 fraction =
      precompile_total_ ? static_cast<f32>(precompile_done_) / static_cast<f32>(precompile_total_)
                        : 0.0f;
  const std::string time_left = precompile_eta_.Update(precompile_done_, precompile_total_, now);
  ProgressBoard::Get().Set(
      kPrecompileOverlayId,
      std::format("{}pre-compiling shaders {}/{} - {}%{}", prefix, precompile_done_,
                  precompile_total_, static_cast<u32>(fraction * 100.0f), time_left),
      fraction);
}

void PipelineCache::ClaimPrecompiledPipeline(Pipeline* pipeline, bool use_async) {
  if (!pipeline->precompile.load(std::memory_order_acquire) ||
      pipeline->precompile_counted.load(std::memory_order_acquire)) {
    return;
  }
  if (!use_async) {
    // The draw needs it now: built on this thread when still queued, else the draw waits for the
    // pre-compile thread that has it (upstream's AwaitPendingPipeline).
    AwaitPendingPipeline(pipeline);
    CountPrecompiledPipeline(pipeline, false);
    return;
  }
  // The title needs it soon: it leaves the pre-compile queue for the title's async creation threads
  // instead of waiting for its turn (a pre-compile thread that pops it later drops it).
  if (pipeline->creation.ClaimForDrawThread()) {
    pipeline->creation.MarkQueued();
    {
      std::lock_guard<std::mutex> lock(creation_request_lock_);
      creation_queue_.push(pipeline);
    }
    creation_request_cond_.notify_one();
    CountPrecompiledPipeline(pipeline, false);
  }
}

void PipelineCache::StopPrecompile() {
  {
    std::lock_guard<std::mutex> lock(precompile_lock_);
    precompile_shutdown_ = true;
    precompile_queue_.clear();
  }
  precompile_cond_.notify_all();
  for (auto& thread : precompile_threads_) {
    rex::platform::Wait(thread.get(), false);
  }
  precompile_threads_.clear();
  {
    // Ready for the next title. Pipelines left queued stay pending (AsyncPipelineCreation): a draw
    // builds them (ClaimPrecompiledPipeline), or they are destroyed with the cache.
    std::lock_guard<std::mutex> lock(precompile_lock_);
    precompile_shutdown_ = false;
    precompile_total_ = 0;
    precompile_done_ = 0;
    precompile_loaded_ = 0;
  }
  ProgressBoard::Get().Remove(kPrecompileOverlayId);
}

void PipelineCache::ShutdownShaderStorage() {
  storage_.Shutdown();
}

void PipelineCache::EndSubmission() {
  if (storage_.shader_file_flush_needed || storage_.pipeline_file_flush_needed) {
    {
      std::lock_guard<std::mutex> lock(storage_.write_request_lock);
      if (storage_.shader_file_flush_needed) {
        storage_.write_flush_shaders = true;
      }
      if (storage_.pipeline_file_flush_needed) {
        storage_.write_flush_pipelines = true;
      }
    }
    storage_.write_request_cond.notify_one();
    storage_.shader_file_flush_needed = false;
    storage_.pipeline_file_flush_needed = false;
  }
  if (!creation_threads_.empty() &&
      !command_processor_.GetXenosSettings().async_shader_compilation.Get()) {
    [[maybe_unused]] size_t created_count = CreateQueuedPipelinesOnProcessorThread();
    REX_PERF_ADD("pipelines_created_on_gpu_thread", static_cast<i64>(created_count));
    bool await_creation_completion_event;
    {
      std::lock_guard<std::mutex> lock(creation_request_lock_);
      // The queue is empty as the processor thread created the leftovers.
      await_creation_completion_event = creation_threads_busy_ != 0;
      if (await_creation_completion_event) {
        creation_completion_event_->Reset();
        creation_completion_set_event_ = true;
      }
    }
    if (await_creation_completion_event) {
      creation_request_cond_.notify_one();
      rex::platform::Wait(creation_completion_event_.get(), false);
    }
  }
}

bool PipelineCache::IsCreatingPipelines() {
  if (creation_threads_.empty()) {
    return false;
  }
  std::lock_guard<std::mutex> lock(creation_request_lock_);
  return !creation_queue_.empty() || creation_threads_busy_ != 0;
}

D3D12Shader* PipelineCache::LoadShader(xenos::ShaderType shader_type, const u32* host_address,
                                       u32 dword_count) {
  return LoadShader(shader_type, host_address, dword_count,
                    XXH3_64bits(host_address, dword_count * sizeof(u32)));
}

D3D12Shader* PipelineCache::LoadShader(xenos::ShaderType shader_type, const u32* host_address,
                                       u32 dword_count, u64 data_hash) {
  auto it = shaders_.find(data_hash);
  if (it != shaders_.end()) {
    return it->second.get();
  }
  // Failed translations stay tracked so they are not retried.
  auto shader = std::make_unique<D3D12Shader>(shader_type, data_hash, host_address, dword_count);
  D3D12Shader* raw = shader.get();
  shaders_.emplace(data_hash, std::move(shader));
  return raw;
}

DXBCShaderTranslator::Modification PipelineCache::GetCurrentVertexShaderModification(
    const Shader& shader, Shader::HostVertexShaderType host_vertex_shader_type,
    u32 interpolator_mask) const {
  REX_ASSERT(shader.GetType() == xenos::ShaderType::kVertex);
  REX_ASSERT(shader.IsUcodeAnalyzed());
  const auto& regs = register_file_;

  DXBCShaderTranslator::Modification modification(
      shader_translator_->GetDefaultVertexShaderModification(
          shader.GetDynamicAddressableRegisterCount(
              regs.Get<xenos::reg::SQ_PROGRAM_CNTL>().vs_num_reg),
          host_vertex_shader_type));

  modification.vertex.interpolator_mask = interpolator_mask;

  auto pa_cl_clip_cntl = regs.Get<xenos::reg::PA_CL_CLIP_CNTL>();
  u32 user_clip_planes = pa_cl_clip_cntl.clip_disable ? 0 : pa_cl_clip_cntl.ucp_ena;
  modification.vertex.user_clip_plane_count = rex::BitCount(user_clip_planes);
  modification.vertex.user_clip_plane_cull =
      static_cast<u32>(user_clip_planes && pa_cl_clip_cntl.ucp_cull_only_ena);
  modification.vertex.point_ps_ucp_mode = pa_cl_clip_cntl.ps_ucp_mode;
  modification.vertex.vertex_kill_and = static_cast<u32>(
      (shader.GetWritesPointSizeEdgeFlagKillVertex() & 0b100) && !pa_cl_clip_cntl.vtx_kill_or);

  modification.vertex.output_point_size = static_cast<u32>(
      (shader.GetWritesPointSizeEdgeFlagKillVertex() & 0b001) &&
      regs.Get<xenos::reg::VGT_DRAW_INITIATOR>().prim_type == xenos::PrimitiveType::kPointList);

  modification.vertex.gen_index_vtx =
      static_cast<u32>(draw_state::IsVertexGenIndexWritten(regs, host_vertex_shader_type));
  modification.vertex.persp_corr_dis =
      static_cast<u32>(draw_state::IsPerspectiveCorrectionDisabled(regs, interpolator_mask));

  return modification;
}

DXBCShaderTranslator::Modification PipelineCache::GetCurrentPixelShaderModification(
    const Shader& shader, u32 interpolator_mask, u32 param_gen_pos,
    xenos::reg::RB_DEPTHCONTROL normalized_depth_control) const {
  REX_ASSERT(shader.GetType() == xenos::ShaderType::kPixel);
  REX_ASSERT(shader.IsUcodeAnalyzed());
  const auto& regs = register_file_;

  DXBCShaderTranslator::Modification modification(
      shader_translator_->GetDefaultPixelShaderModification(
          shader.GetDynamicAddressableRegisterCount(
              regs.Get<xenos::reg::SQ_PROGRAM_CNTL>().ps_num_reg)));

  modification.pixel.interpolator_mask = interpolator_mask;
  modification.pixel.interpolators_centroid =
      interpolator_mask & ~xenos::GetInterpolatorSamplingPattern(
                              regs.Get<xenos::reg::RB_SURFACE_INFO>().msaa_samples,
                              regs.Get<xenos::reg::SQ_CONTEXT_MISC>().sc_sample_cntl,
                              regs.Get<xenos::reg::SQ_INTERPOLATOR_CNTL>().sampling_pattern);

  if (param_gen_pos < xenos::kMaxInterpolators) {
    modification.pixel.param_gen_enable = 1;
    modification.pixel.param_gen_interpolator = param_gen_pos;
    modification.pixel.param_gen_point = static_cast<u32>(
        regs.Get<xenos::reg::VGT_DRAW_INITIATOR>().prim_type == xenos::PrimitiveType::kPointList);
  } else {
    modification.pixel.param_gen_enable = 0;
    modification.pixel.param_gen_interpolator = 0;
    modification.pixel.param_gen_point = 0;
  }
  // The inputs are declared constant, without copies.
  modification.SetFlatInterpolators(
      draw_state::GetFlatInterpolators(regs, modification.pixel.interpolator_mask));

  if (render_target_cache_.GetPath() == RenderTargetCache::Path::kHostRenderTargets) {
    using DepthStencilMode = DXBCShaderTranslator::Modification::DepthStencilMode;
    if (render_target_cache_.IsDepthFloat24ConvertedInPixelShader() &&
        normalized_depth_control.z_enable &&
        regs.Get<xenos::reg::RB_DEPTH_INFO>().depth_format ==
            xenos::DepthRenderTargetFormat::kD24FS8) {
      modification.pixel.depth_stencil_mode = render_target_cache_.IsDepthFloat24Rounded()
                                                  ? DepthStencilMode::kFloat24Rounding
                                                  : DepthStencilMode::kFloat24Truncating;
    } else {
      if (shader.IsImplicitEarlyZWriteAllowed() &&
          (!shader.IsColorTargetWritten(0) ||
           !draw_state::IsCoverageAlphaDependent(regs.Get<xenos::reg::RB_COLORCONTROL>()))) {
        modification.pixel.depth_stencil_mode = DepthStencilMode::kEarlyHint;
      } else {
        modification.pixel.depth_stencil_mode = DepthStencilMode::kNoModifiers;
      }
    }
    // The command processor divides 16-bit fixed colors by 32 under the same condition.
    const bool fixed16_remapped = !render_target_cache_.IsFixed16TruncatedToMinus1To1();
    const draw_state::MinMaxSourceAlphaPremultiplyMasks premultiply =
        draw_state::GetMinMaxSourceAlphaPremultiplyMasks(
            regs, draw_state::GetNormalizedColorMask(regs, shader.GetWritesColorTargets()),
            fixed16_remapped, fixed16_remapped);
    modification.pixel_rtv.premultiply_color_by_source_alpha = premultiply.color;
    modification.pixel_rtv.premultiply_alpha_by_source_alpha = premultiply.alpha;
    modification.pixel_rtv.premultiply_source_alpha_fixed16_scaled = premultiply.fixed16_scaled;
    // Direct3D 12 has no MIN and MAX with a second source.
    const auto rt0_blend_control =
        regs.Get<xenos::reg::RB_BLENDCONTROL>(xenos::reg::RB_BLENDCONTROL::kRTRegisterIndices[0]);
    modification.pixel_rtv.rt0_dual_source_blend = static_cast<u32>(
        !draw_state::IsBlendMinMax(rt0_blend_control.color_comb_fcn) &&
        !draw_state::IsBlendMinMax(rt0_blend_control.alpha_comb_fcn) &&
        draw_state::IsRT0DualSourceBlendNeeded(regs, shader.GetWritesColorTargets(),
                                               fixed16_remapped, fixed16_remapped));
  } else if (render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock) {
    // The command processor computes the same mask after the modification.
    const draw_state::InterlockPixelShaderSpecialization specialization =
        draw_state::GetInterlockPixelShaderSpecialization(
            regs, normalized_depth_control,
            draw_state::GetNormalizedColorMask(regs, shader.GetWritesColorTargets()));
    modification.pixel.rov_depth_stencil_disabled =
        static_cast<u32>(specialization.depth_stencil_disabled);
    if (specialization.msaa_samples) {
      modification.SetROVMSAASamples(*specialization.msaa_samples);
    }
    for (u32 i = 0; i < DXBCShaderTranslator::Modification::kROVColorFormatRenderTargets; ++i) {
      if (specialization.color_formats[i]) {
        modification.SetROVColorFormat(i, *specialization.color_formats[i]);
      }
    }
    modification.pixel.rov_no_blend = static_cast<u32>(specialization.no_blend);
  }

  return modification;
}

bool PipelineCache::ConfigurePipeline(
    D3D12Shader::D3D12Translation* vertex_shader, D3D12Shader::D3D12Translation* pixel_shader,
    const PrimitiveProcessor::ProcessingResult& primitive_processing_result,
    xenos::reg::RB_DEPTHCONTROL normalized_depth_control, u32 normalized_color_mask,
    u32 bound_depth_and_color_render_target_bits,
    const u32* bound_depth_and_color_render_target_formats, void** pipeline_handle_out,
    ID3D12RootSignature** root_signature_out) {
  REX_PROFILE_SCOPE("gpu");

  REX_ASSERT(pipeline_handle_out != nullptr);
  REX_ASSERT(root_signature_out != nullptr);

  const XenosSettings& xenos_settings = command_processor_.GetXenosSettings();
  // The command processor analyzed the ucode of both shaders for their memexport use.
  bool async_allowed = draw_state::IsAsyncPipelineCreationAllowed(
      vertex_shader->GetShader(), pixel_shader ? &pixel_shader->GetShader() : nullptr);
  // A draw that cannot be skipped translates its shaders and creates its pipeline now.
  bool use_async = xenos_settings.async_shader_compilation.Get() && !creation_threads_.empty() &&
                   pixel_shader != nullptr && async_allowed;

  // Edge flags are not supported as polygon primitives are not.
  REX_ASSERT(register_file_.Get<xenos::reg::SQ_PROGRAM_CNTL>().vs_export_mode !=
                 xenos::VertexShaderExportMode::kPosition2VectorsEdge &&
             register_file_.Get<xenos::reg::SQ_PROGRAM_CNTL>().vs_export_mode !=
                 xenos::VertexShaderExportMode::kPosition2VectorsEdgeKill);
  // Ucode analysis runs on the main thread, translation may be deferred to background threads.
  if (!vertex_shader->GetShader().IsUcodeAnalyzed()) {
    vertex_shader->GetShader().AnalyzeUcode(
        ucode_disasm_buffer_, command_processor_.GetXenosSettings().dump_shaders.Get());
  }
  if (!vertex_shader->IsTranslated() && !use_async) {
    std::lock_guard<std::mutex> lock(translation_request_lock_);
    if (!vertex_shader->IsTranslated()) {
      if (!TranslateAnalyzedShader(*shader_translator_, *vertex_shader, dxbc_converter_, dxc_utils_,
                                   dxc_compiler_)) {
        REXGPU_FAIL(false, "Failed to translate the vertex shader!");
      }
      if (storage_.shader_file.is_open() &&
          vertex_shader->GetShader().GetUcodeStorageIndex() != storage_.shader_index) {
        vertex_shader->GetShader().SetUcodeStorageIndex(storage_.shader_index);
        REX_ASSERT(storage_.write_thread != nullptr);
        storage_.shader_file_flush_needed = true;
        {
          std::lock_guard<std::mutex> storage_lock(storage_.write_request_lock);
          storage_.write_shader_queue.push_back(&vertex_shader->GetShader());
        }
        storage_.write_request_cond.notify_all();
      }
    }
  }
  if (!use_async && !vertex_shader->IsValid()) {
    return false;
  }
  if (pixel_shader != nullptr) {
    if (!pixel_shader->IsTranslated() && !use_async) {
      std::lock_guard<std::mutex> lock(translation_request_lock_);
      if (!pixel_shader->IsTranslated()) {
        pixel_shader->GetShader().AnalyzeUcode(
            ucode_disasm_buffer_, command_processor_.GetXenosSettings().dump_shaders.Get());
        if (!TranslateAnalyzedShader(*shader_translator_, *pixel_shader, dxbc_converter_,
                                     dxc_utils_, dxc_compiler_)) {
          REXGPU_FAIL(false, "Failed to translate the pixel shader!");
        }
        if (storage_.shader_file.is_open() &&
            pixel_shader->GetShader().GetUcodeStorageIndex() != storage_.shader_index) {
          pixel_shader->GetShader().SetUcodeStorageIndex(storage_.shader_index);
          REX_ASSERT(storage_.write_thread != nullptr);
          storage_.shader_file_flush_needed = true;
          {
            std::lock_guard<std::mutex> storage_lock(storage_.write_request_lock);
            storage_.write_shader_queue.push_back(&pixel_shader->GetShader());
          }
          storage_.write_request_cond.notify_all();
        }
      }
    }
    if (pixel_shader->IsTranslated() && !pixel_shader->IsValid()) {
      return false;
    }
  }

  PipelineRuntimeDescription runtime_description;
  if (!GetCurrentStateDescription(
          vertex_shader, pixel_shader, primitive_processing_result, normalized_depth_control,
          normalized_color_mask, bound_depth_and_color_render_target_bits,
          bound_depth_and_color_render_target_formats, runtime_description, use_async)) {
    return false;
  }
  PipelineDescription& description = runtime_description.description;

  // A failed pipeline keeps its null state and its draws are skipped, except that a stored one is
  // created once more from the current state.
  Pipeline* rebuild_pipeline = nullptr;
  // A pipeline queued before must not skip a draw that needs it now.
  auto await_if_queued = [&](Pipeline& queued) {
    if (!async_allowed) {
      AwaitPendingPipeline(&queued);
    }
  };
  if (current_pipeline_ != nullptr && current_pipeline_->description.description == description) {
    await_if_queued(*current_pipeline_);
    if (!TakeFailedPipelineRebuild(*current_pipeline_)) {
      *pipeline_handle_out = current_pipeline_;
      *root_signature_out = current_pipeline_->root_signature.load(std::memory_order_acquire);
      return true;
    }
    rebuild_pipeline = current_pipeline_;
  }

  u64 hash = XXH3_64bits(&description, sizeof(description));
  if (!rebuild_pipeline) {
    auto found_range = pipelines_.equal_range(hash);
    for (auto it = found_range.first; it != found_range.second; ++it) {
      Pipeline* found_pipeline = it->second.get();
      if (found_pipeline->description.description == description) {
        REX_PERF_INC("pipeline_cache_hits");
        current_pipeline_ = found_pipeline;
        // A pipeline the pre-compile has not built yet: the draw takes it over (OpenHoD fork).
        ClaimPrecompiledPipeline(found_pipeline, use_async);
        await_if_queued(*found_pipeline);
        if (TakeFailedPipelineRebuild(*found_pipeline)) {
          rebuild_pipeline = found_pipeline;
          break;
        }
        *pipeline_handle_out = found_pipeline;
        *root_signature_out = found_pipeline->root_signature.load(std::memory_order_acquire);
        return true;
      }
    }
  }

  Pipeline* new_pipeline = rebuild_pipeline;
  if (new_pipeline) {
    REXGPU_WARN("Rebuilding a stored pipeline that failed to create (VS {:016X}, PS {:016X})",
                description.vertex_shader_hash, description.pixel_shader_hash);
  } else {
    REX_PERF_INC("pipeline_cache_misses");
    title_pipelines_seen_ = true;
    auto new_pipeline_owner = std::make_unique<Pipeline>();
    new_pipeline = new_pipeline_owner.get();
    pipelines_.emplace(hash, std::move(new_pipeline_owner));
    REX_PROFILE_PLOT("gpu/pipeline_cache/pipelines", pipelines_.size());
  }
  // Not pending and not queued, so no other thread reads the description while it is replaced.
  std::memcpy(&new_pipeline->description, &runtime_description, sizeof(runtime_description));
  new_pipeline->root_signature.store(runtime_description.root_signature, std::memory_order_release);

  if (use_async) {
    u32 bound_rts = pipeline_priority::GetBoundRTMaskFromNormalizedColorMask(normalized_color_mask);
    u32 shader_writes_color_targets =
        pixel_shader ? pixel_shader->GetShader().GetWritesColorTargets() : 0;
    bool shader_writes_depth = pixel_shader ? pixel_shader->GetShader().IsDepthWritten()
                                            : normalized_depth_control.z_write_enable != 0;
    new_pipeline->priority = pipeline_priority::CalculatePipelinePriority(
        bound_rts, shader_writes_color_targets, shader_writes_depth);
    new_pipeline->pending_vertex_shader = vertex_shader;
    new_pipeline->pending_pixel_shader = pixel_shader;
    new_pipeline->creation.MarkQueued();
    {
      std::lock_guard<std::mutex> lock(creation_request_lock_);
      creation_queue_.push(new_pipeline);
    }
    creation_request_cond_.notify_one();
  } else {
    ID3D12PipelineState* state = CreateD3D12Pipeline(runtime_description);
    if (state) {
      REX_PERF_INC("pipelines_created_on_gpu_thread");
    } else {
      new_pipeline->failure.MarkFailed();
    }
    new_pipeline->state.store(state, std::memory_order_release);
  }

  // A rebuilt pipeline is in the storage already.
  if (storage_.pipeline_file.is_open() && !rebuild_pipeline) {
    REX_ASSERT(storage_.write_thread != nullptr);
    storage_.pipeline_file_flush_needed = true;
    {
      std::lock_guard<std::mutex> lock(storage_.write_request_lock);
      storage_.write_pipeline_queue.emplace_back();
      PipelineStoredDescription& stored_description = storage_.write_pipeline_queue.back();
      stored_description.description_hash = hash;
      std::memcpy(&stored_description.description, &description, sizeof(description));
    }
    storage_.write_request_cond.notify_all();
  }

  current_pipeline_ = new_pipeline;
  *pipeline_handle_out = new_pipeline;
  *root_signature_out = new_pipeline->root_signature.load(std::memory_order_acquire);
  return true;
}

bool PipelineCache::TranslateAnalyzedShader(DXBCShaderTranslator& translator,
                                            D3D12Shader::D3D12Translation& translation,
                                            IDxbcConverter* dxbc_converter, IDxcUtils* dxc_utils,
                                            IDxcCompiler* dxc_compiler) {
  // Every return path must call MarkTranslated, or the shader is translated again on every draw.
  D3D12Shader& shader = static_cast<D3D12Shader&>(translation.GetShader());

  translator.SetOptions(GetDXBCOptions());
  if (!translator.TranslateAnalyzedShader(translation)) {
    translation.MarkTranslated();
    REXGPU_FAIL(false, "Shader {:016X} translation failed and the shader is marked as ignored",
                shader.GetUcodeDataHash());
  }

  const char* host_shader_type;
  if (shader.GetType() == xenos::ShaderType::kVertex) {
    DXBCShaderTranslator::Modification modification(translation.GetModification());
    switch (modification.vertex.host_vertex_shader_type) {
      case Shader::HostVertexShaderType::kLineDomainCPIndexed:
        host_shader_type = "control point indexed line domain";
        break;
      case Shader::HostVertexShaderType::kLineDomainPatchIndexed:
        host_shader_type = "patch indexed line domain";
        break;
      case Shader::HostVertexShaderType::kTriangleDomainCPIndexed:
        host_shader_type = "control point indexed triangle domain";
        break;
      case Shader::HostVertexShaderType::kTriangleDomainPatchIndexed:
        host_shader_type = "patch indexed triangle domain";
        break;
      case Shader::HostVertexShaderType::kQuadDomainCPIndexed:
        host_shader_type = "control point indexed quad domain";
        break;
      case Shader::HostVertexShaderType::kQuadDomainPatchIndexed:
        host_shader_type = "patch indexed quad domain";
        break;
      default:
        assert(modification.vertex.host_vertex_shader_type ==
               Shader::HostVertexShaderType::kVertex);
        host_shader_type = "vertex";
    }
  } else {
    host_shader_type = "pixel";
  }
  REXGPU_DEV("Generated {} shader ({}b) with hash {:016X}\n{}\n", host_shader_type,
             shader.GetUcodeDwordCount() * sizeof(u32), shader.GetUcodeDataHash(),
             shader.GetUcodeDisassembly().c_str());

  if (shader.EnterBindingLayoutUserUIDSetup()) {
    const std::vector<D3D12Shader::TextureBinding>& texture_bindings =
        shader.GetTextureBindingsAfterTranslation();
    size_t texture_binding_count = texture_bindings.size();
    const std::vector<D3D12Shader::SamplerBinding>& sampler_bindings =
        shader.GetSamplerBindingsAfterTranslation();
    size_t sampler_binding_count = sampler_bindings.size();
    REX_ASSERT(!(bindless_resources_used_ && texture_binding_count + sampler_binding_count >
                                                 D3D12_REQ_CONSTANT_BUFFER_ELEMENT_COUNT * 4));
    size_t texture_binding_layout_bytes = texture_binding_count * sizeof(*texture_bindings.data());
    u64 texture_binding_layout_hash = 0;
    if (texture_binding_count) {
      texture_binding_layout_hash =
          XXH3_64bits(texture_bindings.data(), texture_binding_layout_bytes);
    }
    size_t bindless_sampler_count = bindless_resources_used_ ? sampler_binding_count : 0;
    u64 bindless_sampler_layout_hash = 0;
    if (bindless_sampler_count) {
      XXH3_state_t hash_state;
      XXH3_64bits_reset(&hash_state);
      for (size_t i = 0; i < bindless_sampler_count; ++i) {
        XXH3_64bits_update(&hash_state, &sampler_bindings[i].bindless_descriptor_index,
                           sizeof(sampler_bindings[i].bindless_descriptor_index));
      }
      bindless_sampler_layout_hash = XXH3_64bits_digest(&hash_state);
    }
    size_t texture_binding_layout_uid = kLayoutUIDEmpty;
    // For bindful, only the sampler count must match for layouts to be compatible.
    static_assert(kLayoutUIDEmpty == 0,
                  "Empty layout UID is assumed to be 0 because for bindful samplers, the "
                  "UID is their count");
    size_t sampler_binding_layout_uid =
        bindless_resources_used_ ? kLayoutUIDEmpty : sampler_binding_count;
    if (texture_binding_count || bindless_sampler_count) {
      std::lock_guard<std::mutex> layouts_lock(layouts_mutex_);
      if (texture_binding_count) {
        auto found_range = texture_binding_layout_map_.equal_range(texture_binding_layout_hash);
        for (auto it = found_range.first; it != found_range.second; ++it) {
          if (it->second.vector_span_length == texture_binding_count &&
              !std::memcmp(texture_binding_layouts_.data() + it->second.vector_span_offset,
                           texture_bindings.data(), texture_binding_layout_bytes)) {
            texture_binding_layout_uid = it->second.uid;
            break;
          }
        }
        if (texture_binding_layout_uid == kLayoutUIDEmpty) {
          static_assert(kLayoutUIDEmpty == 0,
                        "Layout UID is size + 1 because it's assumed that 0 is the UID "
                        "for an empty layout");
          texture_binding_layout_uid = texture_binding_layout_map_.size() + 1;
          LayoutUID new_uid;
          new_uid.uid = texture_binding_layout_uid;
          new_uid.vector_span_offset = texture_binding_layouts_.size();
          new_uid.vector_span_length = texture_binding_count;
          texture_binding_layouts_.resize(new_uid.vector_span_offset + texture_binding_count);
          std::memcpy(texture_binding_layouts_.data() + new_uid.vector_span_offset,
                      texture_bindings.data(), texture_binding_layout_bytes);
          texture_binding_layout_map_.emplace(texture_binding_layout_hash, new_uid);
        }
      }
      if (bindless_sampler_count) {
        auto found_range = bindless_sampler_layout_map_.equal_range(bindless_sampler_layout_hash);
        for (auto it = found_range.first; it != found_range.second; ++it) {
          if (it->second.vector_span_length != bindless_sampler_count) {
            continue;
          }
          sampler_binding_layout_uid = it->second.uid;
          const u32* vector_bindless_sampler_layout =
              bindless_sampler_layouts_.data() + it->second.vector_span_offset;
          for (size_t i = 0; i < bindless_sampler_count; ++i) {
            if (vector_bindless_sampler_layout[i] !=
                sampler_bindings[i].bindless_descriptor_index) {
              sampler_binding_layout_uid = kLayoutUIDEmpty;
              break;
            }
          }
          if (sampler_binding_layout_uid != kLayoutUIDEmpty) {
            break;
          }
        }
        if (sampler_binding_layout_uid == kLayoutUIDEmpty) {
          sampler_binding_layout_uid = bindless_sampler_layout_map_.size() + 1;
          LayoutUID new_uid;
          static_assert(kLayoutUIDEmpty == 0,
                        "Layout UID is size + 1 because it's assumed that 0 is the UID "
                        "for an empty layout");
          new_uid.uid = sampler_binding_layout_uid;
          new_uid.vector_span_offset = bindless_sampler_layouts_.size();
          new_uid.vector_span_length = sampler_binding_count;
          bindless_sampler_layouts_.resize(new_uid.vector_span_offset + sampler_binding_count);
          u32* vector_bindless_sampler_layout =
              bindless_sampler_layouts_.data() + new_uid.vector_span_offset;
          for (size_t i = 0; i < bindless_sampler_count; ++i) {
            vector_bindless_sampler_layout[i] = sampler_bindings[i].bindless_descriptor_index;
          }
          bindless_sampler_layout_map_.emplace(bindless_sampler_layout_hash, new_uid);
        }
      }
    }
    shader.SetTextureBindingLayoutUserUID(texture_binding_layout_uid);
    shader.SetSamplerBindingLayoutUserUID(sampler_binding_layout_uid);
  }

  const gpu::d3d12::D3D12Provider& provider = command_processor_.GetD3D12Provider();
  if (command_processor_.GetD3D12Settings().dxbc_disasm_dxilconv.Get()) {
    translation.DisassembleDXBCAndDXIL(provider,
                                       command_processor_.GetD3D12Settings().dxbc_disasm.Get(),
                                       dxbc_converter, dxc_utils, dxc_compiler);
  } else {
    translation.DisassembleDXBCAndDXIL(provider,
                                       command_processor_.GetD3D12Settings().dxbc_disasm.Get());
  }

  if (const std::string dump_path = command_processor_.GetXenosSettings().dump_shaders.Get();
      !dump_path.empty()) {
    bool edram_rov_used =
        render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;
    translation.DumpTranslation(dump_path, (shader.GetType() == xenos::ShaderType::kPixel)
                                               ? (edram_rov_used ? "d3d12_rov" : "d3d12_rtv")
                                               : "d3d12");
  }

  translation.MarkTranslated();
  return translation.IsValid();
}

bool PipelineCache::GetCurrentStateDescription(
    D3D12Shader::D3D12Translation* vertex_shader, D3D12Shader::D3D12Translation* pixel_shader,
    const PrimitiveProcessor::ProcessingResult& primitive_processing_result,
    xenos::reg::RB_DEPTHCONTROL normalized_depth_control, u32 normalized_color_mask,
    u32 bound_depth_and_color_render_target_bits,
    const u32* bound_depth_and_color_render_target_formats,
    PipelineRuntimeDescription& runtime_description_out, bool for_placeholder) {
  // Translated shaders are required for the root signature unless for_placeholder defers them.
  REX_ASSERT(for_placeholder || (vertex_shader->IsTranslated() && vertex_shader->IsValid()));
  REX_ASSERT(for_placeholder || !pixel_shader ||
             (pixel_shader->IsTranslated() && pixel_shader->IsValid()));

  PipelineDescription& description_out = runtime_description_out.description;

  const auto& regs = register_file_;
  auto pa_su_sc_mode_cntl = regs.Get<xenos::reg::PA_SU_SC_MODE_CNTL>();

  // Unused fields must be zero for comparison and hashing.
  std::memset(&runtime_description_out, 0, sizeof(runtime_description_out));

  REX_ASSERT(DXBCShaderTranslator::Modification(vertex_shader->GetModification())
                 .vertex.host_vertex_shader_type ==
             primitive_processing_result.host_vertex_shader_type);
  bool tessellated = primitive_processing_result.IsTessellated();
  bool primitive_polygonal = draw_state::IsPrimitivePolygonal(regs);
  bool rasterization_enabled = draw_state::IsRasterizationDone(
      regs, primitive_polygonal, pixel_shader && pixel_shader->GetShader().GetMemExportEMWritten());
  // With rasterization off the caller omits the pixel shader so texture binding layouts match.
  if (!rasterization_enabled) {
    REX_ASSERT(pixel_shader == nullptr);
    if (pixel_shader) {
      return false;
    }
  }

  bool edram_rov_used =
      render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;

  runtime_description_out.root_signature = command_processor_.GetRootSignature(
      static_cast<const DXBCShader*>(&vertex_shader->GetShader()),
      (pixel_shader && !for_placeholder)
          ? static_cast<const DXBCShader*>(&pixel_shader->GetShader())
          : nullptr,
      tessellated);
  if (runtime_description_out.root_signature == nullptr) {
    return false;
  }

  runtime_description_out.vertex_shader = vertex_shader;
  description_out.vertex_shader_hash = vertex_shader->GetShader().GetUcodeDataHash();
  description_out.vertex_shader_modification = vertex_shader->GetModification();

  if (primitive_processing_result.host_primitive_reset_enabled) {
    description_out.strip_cut_index =
        primitive_processing_result.host_index_format == xenos::IndexFormat::kInt16
            ? PipelineStripCutIndex::kFFFF
            : PipelineStripCutIndex::kFFFFFFFF;
  } else {
    description_out.strip_cut_index = PipelineStripCutIndex::kNone;
  }

  if (tessellated) {
    description_out.primitive_topology_type_or_tessellation_mode =
        static_cast<u32>(primitive_processing_result.tessellation_mode);
  } else {
    switch (primitive_processing_result.host_primitive_type) {
      case xenos::PrimitiveType::kPointList:
        description_out.primitive_topology_type_or_tessellation_mode =
            std::to_underlying(PipelinePrimitiveTopologyType::kPoint);
        break;
      case xenos::PrimitiveType::kLineList:
      case xenos::PrimitiveType::kLineStrip:
      // Quads are emulated as line lists with adjacency.
      case xenos::PrimitiveType::kQuadList:
      case xenos::PrimitiveType::k2DLineStrip:
        description_out.primitive_topology_type_or_tessellation_mode =
            std::to_underlying(PipelinePrimitiveTopologyType::kLine);
        break;
      default:
        description_out.primitive_topology_type_or_tessellation_mode =
            std::to_underlying(PipelinePrimitiveTopologyType::kTriangle);
        break;
    }
    switch (primitive_processing_result.host_primitive_type) {
      case xenos::PrimitiveType::kPointList:
        description_out.geometry_shader = PipelineGeometryShader::kPointList;
        break;
      case xenos::PrimitiveType::kRectangleList:
        description_out.geometry_shader = PipelineGeometryShader::kRectangleList;
        break;
      case xenos::PrimitiveType::kQuadList:
        description_out.geometry_shader = PipelineGeometryShader::kQuadList;
        break;
      default:
        description_out.geometry_shader = PipelineGeometryShader::kNone;
        break;
    }
  }
  GeometryShaderKey geometry_shader_key;
  runtime_description_out.geometry_shader =
      GetGeometryShaderKey(
          description_out.geometry_shader,
          DXBCShaderTranslator::Modification(vertex_shader->GetModification()),
          DXBCShaderTranslator::Modification(pixel_shader ? pixel_shader->GetModification() : 0),
          geometry_shader_key)
          ? &GetGeometryShader(geometry_shader_key)
          : nullptr;

  // The rest is irrelevant with rasterization disabled, nothing is written or counted.
  if (!rasterization_enabled) {
    description_out.cull_mode = PipelineCullMode::kDisableRasterization;
    return true;
  }

  if (pixel_shader) {
    runtime_description_out.pixel_shader = pixel_shader;
    description_out.pixel_shader_hash = pixel_shader->GetShader().GetUcodeDataHash();
    description_out.pixel_shader_modification = pixel_shader->GetModification();
  }

  bool cull_front, cull_back;
  if (primitive_polygonal) {
    description_out.front_counter_clockwise = pa_su_sc_mode_cntl.face == 0;
    cull_front = pa_su_sc_mode_cntl.cull_front != 0;
    cull_back = pa_su_sc_mode_cntl.cull_back != 0;
    if (cull_front) {
      // Culling both faces is handled by disabling rasterization.
      REX_ASSERT(!cull_back);
      description_out.cull_mode = PipelineCullMode::kFront;
    } else if (cull_back) {
      description_out.cull_mode = PipelineCullMode::kBack;
    } else {
      description_out.cull_mode = PipelineCullMode::kNone;
    }
    if (!cull_front) {
      if (pa_su_sc_mode_cntl.polymode_front_ptype != xenos::PolygonType::kTriangles) {
        description_out.fill_mode_wireframe = 1;
      }
    }
    if (!cull_back) {
      if (pa_su_sc_mode_cntl.polymode_back_ptype != xenos::PolygonType::kTriangles) {
        description_out.fill_mode_wireframe = 1;
      }
    }
    if (pa_su_sc_mode_cntl.poly_mode != xenos::PolygonModeEnable::kDualMode) {
      description_out.fill_mode_wireframe = 0;
    }
  } else {
    cull_front = false;
    cull_back = false;
  }
  // With ROV the depth bias is applied in the pixel shader, as MSAA needs per sample depth. With
  // the dynamic depth bias, the command processor sets it and the key keeps zero.
  if (!edram_rov_used && !command_processor_.GetD3D12Provider().IsDynamicDepthBiasSupported()) {
    const draw_state::D3D10DepthBias depth_bias =
        draw_state::GetD3D10DepthBias(regs, primitive_polygonal);
    description_out.depth_bias = depth_bias.constant;
    description_out.depth_bias_slope_scaled = depth_bias.slope_scaled;
  }
  if (tessellated && command_processor_.GetD3D12Settings().tessellation_wireframe.Get()) {
    description_out.fill_mode_wireframe = 1;
  }
  description_out.depth_clip = !regs.Get<xenos::reg::PA_CL_CLIP_CNTL>().clip_disable;
  bool depth_stencil_bound_and_used = false;
  if (!edram_rov_used) {
    // No stencil, an always passing depth test and no depth writes mean depth is disabled.
    if (bound_depth_and_color_render_target_bits & 1) {
      if (normalized_depth_control.z_enable) {
        description_out.depth_func = normalized_depth_control.zfunc;
        description_out.depth_write = normalized_depth_control.z_write_enable;
      } else {
        description_out.depth_func = xenos::CompareFunction::kAlways;
      }
      if (normalized_depth_control.stencil_enable) {
        description_out.stencil_enable = 1;
        bool stencil_backface_enable =
            primitive_polygonal && normalized_depth_control.backface_enable;
        auto stencil_ref_mask =
            regs.Get<xenos::reg::RB_STENCILREFMASK>(xenos::Register::RB_STENCILREFMASK);
        auto stencil_ref_mask_back = stencil_ref_mask;
        if (stencil_backface_enable) {
          const auto back_face =
              regs.Get<xenos::reg::RB_STENCILREFMASK>(xenos::Register::RB_STENCILREFMASK_BF);
          // With only one face drawn, its masks go to both.
          if (cull_front) {
            stencil_ref_mask = back_face;
            stencil_ref_mask_back = back_face;
          } else if (!cull_back && command_processor_.GetD3D12Provider()
                                       .IsIndependentFrontAndBackStencilRefMaskSupported()) {
            stencil_ref_mask_back = back_face;
          }
        }
        description_out.stencil_read_mask = stencil_ref_mask.stencilmask;
        description_out.stencil_write_mask = stencil_ref_mask.stencilwritemask;
        description_out.stencil_back_read_mask = stencil_ref_mask_back.stencilmask;
        description_out.stencil_back_write_mask = stencil_ref_mask_back.stencilwritemask;
        description_out.stencil_front_fail_op = normalized_depth_control.stencilfail;
        description_out.stencil_front_depth_fail_op = normalized_depth_control.stencilzfail;
        description_out.stencil_front_pass_op = normalized_depth_control.stencilzpass;
        description_out.stencil_front_func = normalized_depth_control.stencilfunc;
        if (stencil_backface_enable) {
          description_out.stencil_back_fail_op = normalized_depth_control.stencilfail_bf;
          description_out.stencil_back_depth_fail_op = normalized_depth_control.stencilzfail_bf;
          description_out.stencil_back_pass_op = normalized_depth_control.stencilzpass_bf;
          description_out.stencil_back_func = normalized_depth_control.stencilfunc_bf;
        } else {
          description_out.stencil_back_fail_op = description_out.stencil_front_fail_op;
          description_out.stencil_back_depth_fail_op = description_out.stencil_front_depth_fail_op;
          description_out.stencil_back_pass_op = description_out.stencil_front_pass_op;
          description_out.stencil_back_func = description_out.stencil_front_func;
        }
      }
      // The format is set only when depth or stencil is used.
      if (description_out.depth_func != xenos::CompareFunction::kAlways ||
          description_out.depth_write || description_out.stencil_enable) {
        description_out.depth_format = static_cast<xenos::DepthRenderTargetFormat>(
            bound_depth_and_color_render_target_formats[0]);
        depth_stencil_bound_and_used = true;
      }
    } else {
      description_out.depth_func = xenos::CompareFunction::kAlways;
    }

    // 32 entries because of the 0x1F mask, unknown values map to 0.
    static const PipelineBlendFactor kBlendFactorMap[32] = {
        /*  0 */ PipelineBlendFactor::kZero,
        /*  1 */ PipelineBlendFactor::kOne,
        /*  2 */ PipelineBlendFactor::kZero,
        /*  3 */ PipelineBlendFactor::kZero,
        /*  4 */ PipelineBlendFactor::kSrcColor,
        /*  5 */ PipelineBlendFactor::kInvSrcColor,
        /*  6 */ PipelineBlendFactor::kSrcAlpha,
        /*  7 */ PipelineBlendFactor::kInvSrcAlpha,
        /*  8 */ PipelineBlendFactor::kDestColor,
        /*  9 */ PipelineBlendFactor::kInvDestColor,
        /* 10 */ PipelineBlendFactor::kDestAlpha,
        /* 11 */ PipelineBlendFactor::kInvDestAlpha,
        /* 12 */ PipelineBlendFactor::kBlendFactor,
        /* 13 */ PipelineBlendFactor::kInvBlendFactor,
        /* 14 */ PipelineBlendFactor::kAlphaFactor,
        /* 15 */ PipelineBlendFactor::kInvAlphaFactor,
        /* 16 */ PipelineBlendFactor::kSrcAlphaSat,
    };
    // Like kBlendFactorMap, with color modes changed to alpha modes.
    static const PipelineBlendFactor kBlendFactorAlphaMap[32] = {
        /*  0 */ PipelineBlendFactor::kZero,
        /*  1 */ PipelineBlendFactor::kOne,
        /*  2 */ PipelineBlendFactor::kZero,
        /*  3 */ PipelineBlendFactor::kZero,
        /*  4 */ PipelineBlendFactor::kSrcAlpha,
        /*  5 */ PipelineBlendFactor::kInvSrcAlpha,
        /*  6 */ PipelineBlendFactor::kSrcAlpha,
        /*  7 */ PipelineBlendFactor::kInvSrcAlpha,
        /*  8 */ PipelineBlendFactor::kDestAlpha,
        /*  9 */ PipelineBlendFactor::kInvDestAlpha,
        /* 10 */ PipelineBlendFactor::kDestAlpha,
        /* 11 */ PipelineBlendFactor::kInvDestAlpha,
        /* 12 */ PipelineBlendFactor::kBlendFactor,
        /* 13 */ PipelineBlendFactor::kInvBlendFactor,
        /* 14 */ PipelineBlendFactor::kBlendFactor,
        /* 15 */ PipelineBlendFactor::kInvBlendFactor,
        /* 16 */ PipelineBlendFactor::kSrcAlphaSat,
    };
    for (u32 i = 0; i < 4; ++i) {
      if (!(bound_depth_and_color_render_target_bits & (static_cast<u32>(1) << (1 + i)))) {
        continue;
      }
      PipelineRenderTarget& rt = description_out.render_targets[i];
      rt.used = 1;
      rt.format = static_cast<xenos::ColorRenderTargetFormat>(
          bound_depth_and_color_render_target_formats[1 + i]);
      rt.write_mask = (normalized_color_mask >> (i * 4)) & 0xF;
      if (rt.write_mask) {
        auto blendcontrol = regs.Get<xenos::reg::RB_BLENDCONTROL>(
            xenos::reg::RB_BLENDCONTROL::kRTRegisterIndices[i]);
        rt.src_blend = kBlendFactorMap[static_cast<u32>(blendcontrol.color_srcblend)];
        rt.dest_blend = kBlendFactorMap[static_cast<u32>(blendcontrol.color_destblend)];
        rt.blend_op = blendcontrol.color_comb_fcn;
        rt.src_blend_alpha = kBlendFactorAlphaMap[static_cast<u32>(blendcontrol.alpha_srcblend)];
        rt.dest_blend_alpha = kBlendFactorAlphaMap[static_cast<u32>(blendcontrol.alpha_destblend)];
        rt.blend_op_alpha = blendcontrol.alpha_comb_fcn;
      } else {
        rt.src_blend = PipelineBlendFactor::kOne;
        rt.dest_blend = PipelineBlendFactor::kZero;
        rt.blend_op = xenos::BlendOp::kAdd;
        rt.src_blend_alpha = PipelineBlendFactor::kOne;
        rt.dest_blend_alpha = PipelineBlendFactor::kZero;
        rt.blend_op_alpha = xenos::BlendOp::kAdd;
      }
    }
  }
  xenos::MSAASamples host_msaa_samples = regs.Get<xenos::reg::RB_SURFACE_INFO>().msaa_samples;
  if (edram_rov_used) {
    if (host_msaa_samples == xenos::MSAASamples::k2X) {
      // 2 is not supported in ForcedSampleCount on Nvidia.
      host_msaa_samples = xenos::MSAASamples::k4X;
    }
  } else {
    if (!(bound_depth_and_color_render_target_bits & ~static_cast<u32>(1)) &&
        !depth_stencil_bound_and_used) {
      // Direct3D 12 requires a sample count of 1 when no render targets are bound.
      host_msaa_samples = xenos::MSAASamples::k1X;
    }
  }
  description_out.host_msaa_samples = host_msaa_samples;

  return true;
}

bool PipelineCache::GetGeometryShaderKey(
    PipelineGeometryShader geometry_shader_type,
    DXBCShaderTranslator::Modification vertex_shader_modification,
    DXBCShaderTranslator::Modification pixel_shader_modification, GeometryShaderKey& key_out) {
  if (geometry_shader_type == PipelineGeometryShader::kNone) {
    return false;
  }
  REX_ASSERT(vertex_shader_modification.vertex.interpolator_mask ==
             pixel_shader_modification.pixel.interpolator_mask);
  GeometryShaderKey key;
  key.type = geometry_shader_type;
  key.interpolator_count = rex::BitCount(vertex_shader_modification.vertex.interpolator_mask);
  key.user_clip_plane_count = vertex_shader_modification.vertex.user_clip_plane_count;
  key.user_clip_plane_cull = vertex_shader_modification.vertex.user_clip_plane_cull;
  key.has_vertex_kill_and = vertex_shader_modification.vertex.vertex_kill_and;
  key.has_point_size = vertex_shader_modification.vertex.output_point_size;
  key.has_point_coordinates = pixel_shader_modification.pixel.param_gen_point;
  key.point_ps_ucp_mode = vertex_shader_modification.vertex.point_ps_ucp_mode;
  // The inputs of the pixel shader are packed.
  const u32 interpolators_flat = pixel_shader_modification.GetFlatInterpolators();
  u32 interpolators_remaining = pixel_shader_modification.pixel.interpolator_mask;
  u32 interpolator_index;
  for (u32 i = 0; rex::bit_scan_forward(interpolators_remaining, &interpolator_index); ++i) {
    interpolators_remaining &= ~(UINT32_C(1) << interpolator_index);
    key.interpolators_flat |= ((interpolators_flat >> interpolator_index) & 1) << i;
  }
  key_out = key;
  return true;
}

const std::vector<u32>& PipelineCache::GetGeometryShader(GeometryShaderKey key) {
  auto it = geometry_shaders_.find(key);
  if (it != geometry_shaders_.end()) {
    return it->second;
  }
  std::vector<u32> shader;
  BuildGeometryShader(key, shader);
  return geometry_shaders_.emplace(key, std::move(shader)).first->second;
}

ID3D12PipelineState* PipelineCache::CreateD3D12Pipeline(
    const PipelineRuntimeDescription& runtime_description, bool* loaded) {
  const PipelineDescription& description = runtime_description.description;
  if (loaded) {
    *loaded = false;
  }

  if (runtime_description.pixel_shader != nullptr) {
    REXGPU_DEBUG("Creating graphics pipeline with VS {:016X}, PS {:016X}",
                 runtime_description.vertex_shader->GetShader().GetUcodeDataHash(),
                 runtime_description.pixel_shader->GetShader().GetUcodeDataHash());
  } else {
    REXGPU_DEBUG("Creating graphics pipeline with VS {:016X}",
                 runtime_description.vertex_shader->GetShader().GetUcodeDataHash());
  }

  auto state_desc = objects::BuildGraphicsPipelineStateDesc();

  bool edram_rov_used =
      render_target_cache_.GetPath() == RenderTargetCache::Path::kPixelShaderInterlock;

  state_desc.pRootSignature = runtime_description.root_signature;

  switch (description.strip_cut_index) {
    case PipelineStripCutIndex::kFFFF:
      state_desc.IBStripCutValue = D3D12_INDEX_BUFFER_STRIP_CUT_VALUE_0xFFFF;
      break;
    case PipelineStripCutIndex::kFFFFFFFF:
      state_desc.IBStripCutValue = D3D12_INDEX_BUFFER_STRIP_CUT_VALUE_0xFFFFFFFF;
      break;
    default:
      state_desc.IBStripCutValue = D3D12_INDEX_BUFFER_STRIP_CUT_VALUE_DISABLED;
      break;
  }

  if (!runtime_description.vertex_shader->IsTranslated()) {
    REXGPU_ERROR("Vertex shader {:016X} not translated",
                 runtime_description.vertex_shader->GetShader().GetUcodeDataHash());
    REX_ASSERT_ALWAYS();
    return nullptr;
  }
  Shader::HostVertexShaderType host_vertex_shader_type =
      DXBCShaderTranslator::Modification(runtime_description.vertex_shader->GetModification())
          .vertex.host_vertex_shader_type;
  if (Shader::IsHostVertexShaderTypeDomain(host_vertex_shader_type)) {
    state_desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_PATCH;
    xenos::TessellationMode tessellation_mode = static_cast<xenos::TessellationMode>(
        description.primitive_topology_type_or_tessellation_mode);
    state_desc.VS = GetTessellationVertexShader(tessellation_mode);
    state_desc.HS = GetTessellationHullShader(tessellation_mode, host_vertex_shader_type);
    if (!state_desc.HS.pShaderBytecode) {
      REX_UNHANDLED_CASE(host_vertex_shader_type);
      return nullptr;
    }
    state_desc.DS.pShaderBytecode = runtime_description.vertex_shader->GetTranslatedBinary().data();
    state_desc.DS.BytecodeLength = runtime_description.vertex_shader->GetTranslatedBinary().size();
  } else {
    REX_ASSERT(host_vertex_shader_type == Shader::HostVertexShaderType::kVertex);
    if (host_vertex_shader_type != Shader::HostVertexShaderType::kVertex) {
      return nullptr;
    }
    state_desc.VS.pShaderBytecode = runtime_description.vertex_shader->GetTranslatedBinary().data();
    state_desc.VS.BytecodeLength = runtime_description.vertex_shader->GetTranslatedBinary().size();
    PipelinePrimitiveTopologyType primitive_topology_type =
        static_cast<PipelinePrimitiveTopologyType>(
            description.primitive_topology_type_or_tessellation_mode);
    switch (primitive_topology_type) {
      case PipelinePrimitiveTopologyType::kPoint:
        state_desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_POINT;
        break;
      case PipelinePrimitiveTopologyType::kLine:
        state_desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_LINE;
        break;
      case PipelinePrimitiveTopologyType::kTriangle:
        state_desc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        break;
      default:
        REX_UNHANDLED_CASE(primitive_topology_type);
        return nullptr;
    }
  }

  if (runtime_description.pixel_shader != nullptr) {
    if (!runtime_description.pixel_shader->IsTranslated()) {
      REXGPU_ERROR("Pixel shader {:016X} not translated",
                   runtime_description.pixel_shader->GetShader().GetUcodeDataHash());
      REX_ASSERT_ALWAYS();
      return nullptr;
    }
    state_desc.PS.pShaderBytecode = runtime_description.pixel_shader->GetTranslatedBinary().data();
    state_desc.PS.BytecodeLength = runtime_description.pixel_shader->GetTranslatedBinary().size();
  } else if (edram_rov_used) {
    state_desc.PS.pShaderBytecode = depth_only_pixel_shader_.data();
    state_desc.PS.BytecodeLength = depth_only_pixel_shader_.size();
  } else {
    if (render_target_cache_.IsDepthFloat24ConvertedInPixelShader() &&
        (description.depth_func != xenos::CompareFunction::kAlways || description.depth_write) &&
        description.depth_format == xenos::DepthRenderTargetFormat::kD24FS8) {
      if (render_target_cache_.IsDepthFloat24Rounded()) {
        state_desc.PS.pShaderBytecode = shaders::kFloat24RoundPS;
        state_desc.PS.BytecodeLength = sizeof(shaders::kFloat24RoundPS);
      } else {
        state_desc.PS.pShaderBytecode = shaders::kFloat24TruncatePS;
        state_desc.PS.BytecodeLength = sizeof(shaders::kFloat24TruncatePS);
      }
    }
  }

  if (runtime_description.geometry_shader != nullptr) {
    state_desc.GS.pShaderBytecode = runtime_description.geometry_shader->data();
    state_desc.GS.BytecodeLength = sizeof(*runtime_description.geometry_shader->data()) *
                                   runtime_description.geometry_shader->size();
  }

  state_desc.RasterizerState.FillMode =
      description.fill_mode_wireframe ? D3D12_FILL_MODE_WIREFRAME : D3D12_FILL_MODE_SOLID;
  switch (description.cull_mode) {
    case PipelineCullMode::kFront:
      state_desc.RasterizerState.CullMode = D3D12_CULL_MODE_FRONT;
      break;
    case PipelineCullMode::kBack:
      state_desc.RasterizerState.CullMode = D3D12_CULL_MODE_BACK;
      break;
    default:
      REX_ASSERT(description.cull_mode == PipelineCullMode::kNone ||
                 description.cull_mode == PipelineCullMode::kDisableRasterization);
      state_desc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
      break;
  }
  state_desc.RasterizerState.FrontCounterClockwise =
      description.front_counter_clockwise ? TRUE : FALSE;
  state_desc.RasterizerState.DepthBias = description.depth_bias;
  state_desc.RasterizerState.DepthBiasClamp = 0.0f;
  // Non square resolution scaling takes the larger scale, as too much bias beats Z fighting.
  state_desc.RasterizerState.SlopeScaledDepthBias =
      description.depth_bias_slope_scaled *
      static_cast<f32>(std::max(render_target_cache_.GetDrawResolutionScaleX(),
                                render_target_cache_.GetDrawResolutionScaleY()));
  state_desc.RasterizerState.DepthClipEnable = description.depth_clip ? TRUE : FALSE;
  if (!edram_rov_used && command_processor_.GetD3D12Provider().IsDynamicDepthBiasSupported()) {
    state_desc.Flags |= D3D12_PIPELINE_STATE_FLAG_DYNAMIC_DEPTH_BIAS;
  }
  u32 msaa_sample_count = static_cast<u32>(1) << static_cast<u32>(description.host_msaa_samples);
  if (edram_rov_used) {
    REX_ASSERT(msaa_sample_count == 1 || msaa_sample_count == 4);
    if (msaa_sample_count != 1 && msaa_sample_count != 4) {
      return nullptr;
    }
    state_desc.RasterizerState.ForcedSampleCount =
        static_cast<u32>(1) << static_cast<u32>(description.host_msaa_samples);
  }

  state_desc.SampleMask = UINT_MAX;
  if (edram_rov_used) {
    state_desc.SampleDesc.Count = 1;
  } else {
    REX_ASSERT(msaa_sample_count <= 4);
    if (msaa_sample_count > 4) {
      return nullptr;
    }
    if (msaa_sample_count == 2 && !render_target_cache_.IsMSAA2xSupported()) {
      state_desc.SampleMask = 0b1001;
      state_desc.SampleDesc.Count = 4;
    } else {
      state_desc.SampleDesc.Count = msaa_sample_count;
    }
  }

  if (!edram_rov_used) {
    if (description.depth_func != xenos::CompareFunction::kAlways || description.depth_write) {
      state_desc.DepthStencilState.DepthEnable = TRUE;
      state_desc.DepthStencilState.DepthWriteMask =
          description.depth_write ? D3D12_DEPTH_WRITE_MASK_ALL : D3D12_DEPTH_WRITE_MASK_ZERO;
      // Comparison functions map to the Direct3D 12 ones plus 1.
      state_desc.DepthStencilState.DepthFunc = static_cast<D3D12_COMPARISON_FUNC>(
          static_cast<u32>(D3D12_COMPARISON_FUNC_NEVER) + static_cast<u32>(description.depth_func));
    }
    if (description.stencil_enable) {
      state_desc.DepthStencilState.StencilEnable = TRUE;
      state_desc.DepthStencilState.StencilReadMask = description.stencil_read_mask;
      state_desc.DepthStencilState.StencilWriteMask = description.stencil_write_mask;
      // Stencil operations map to the Direct3D 12 ones plus 1.
      state_desc.DepthStencilState.FrontFace.StencilFailOp =
          static_cast<D3D12_STENCIL_OP>(static_cast<u32>(D3D12_STENCIL_OP_KEEP) +
                                        static_cast<u32>(description.stencil_front_fail_op));
      state_desc.DepthStencilState.FrontFace.StencilDepthFailOp =
          static_cast<D3D12_STENCIL_OP>(static_cast<u32>(D3D12_STENCIL_OP_KEEP) +
                                        static_cast<u32>(description.stencil_front_depth_fail_op));
      state_desc.DepthStencilState.FrontFace.StencilPassOp =
          static_cast<D3D12_STENCIL_OP>(static_cast<u32>(D3D12_STENCIL_OP_KEEP) +
                                        static_cast<u32>(description.stencil_front_pass_op));
      state_desc.DepthStencilState.FrontFace.StencilFunc =
          static_cast<D3D12_COMPARISON_FUNC>(static_cast<u32>(D3D12_COMPARISON_FUNC_NEVER) +
                                             static_cast<u32>(description.stencil_front_func));
      state_desc.DepthStencilState.BackFace.StencilFailOp =
          static_cast<D3D12_STENCIL_OP>(static_cast<u32>(D3D12_STENCIL_OP_KEEP) +
                                        static_cast<u32>(description.stencil_back_fail_op));
      state_desc.DepthStencilState.BackFace.StencilDepthFailOp =
          static_cast<D3D12_STENCIL_OP>(static_cast<u32>(D3D12_STENCIL_OP_KEEP) +
                                        static_cast<u32>(description.stencil_back_depth_fail_op));
      state_desc.DepthStencilState.BackFace.StencilPassOp =
          static_cast<D3D12_STENCIL_OP>(static_cast<u32>(D3D12_STENCIL_OP_KEEP) +
                                        static_cast<u32>(description.stencil_back_pass_op));
      state_desc.DepthStencilState.BackFace.StencilFunc =
          static_cast<D3D12_COMPARISON_FUNC>(static_cast<u32>(D3D12_COMPARISON_FUNC_NEVER) +
                                             static_cast<u32>(description.stencil_back_func));
    }
    if (state_desc.DepthStencilState.DepthEnable || state_desc.DepthStencilState.StencilEnable) {
      state_desc.DSVFormat =
          D3D12RenderTargetCache::GetDepthDSVDXGIFormat(description.depth_format);
    }

    state_desc.BlendState.IndependentBlendEnable = TRUE;
    const bool alpha_blend_factor_supported =
        command_processor_.GetD3D12Provider().IsAlphaBlendFactorSupported();
    static const D3D12_BLEND kBlendFactorMap[] = {
        D3D12_BLEND_ZERO,
        D3D12_BLEND_ONE,
        D3D12_BLEND_SRC_COLOR,
        D3D12_BLEND_INV_SRC_COLOR,
        D3D12_BLEND_SRC_ALPHA,
        D3D12_BLEND_INV_SRC_ALPHA,
        D3D12_BLEND_DEST_COLOR,
        D3D12_BLEND_INV_DEST_COLOR,
        D3D12_BLEND_DEST_ALPHA,
        D3D12_BLEND_INV_DEST_ALPHA,
        D3D12_BLEND_BLEND_FACTOR,
        D3D12_BLEND_INV_BLEND_FACTOR,
        D3D12_BLEND_SRC_ALPHA_SAT,
        alpha_blend_factor_supported ? D3D12_BLEND_ALPHA_FACTOR : D3D12_BLEND_BLEND_FACTOR,
        alpha_blend_factor_supported ? D3D12_BLEND_INV_ALPHA_FACTOR : D3D12_BLEND_INV_BLEND_FACTOR,
    };
    // 8 entries because 3 bits from the guest index the map directly.
    static const D3D12_BLEND_OP kBlendOpMap[] = {
        D3D12_BLEND_OP_ADD, D3D12_BLEND_OP_SUBTRACT,     D3D12_BLEND_OP_MIN,
        D3D12_BLEND_OP_MAX, D3D12_BLEND_OP_REV_SUBTRACT, D3D12_BLEND_OP_ADD,
        D3D12_BLEND_OP_ADD, D3D12_BLEND_OP_ADD};
    // RT0's source factors read the pixel shader's o1 when RT0 is the only bound target. With
    // others bound, o1 goes to RT1, which has no writes, and the factors stay unchanged.
    u32 bound_color_rts = 0;
    for (u32 i = 0; i < xenos::kMaxColorRenderTargets; ++i) {
      bound_color_rts |= static_cast<u32>(description.render_targets[i].used) << i;
    }
    const bool rt0_dual_source_blend =
        runtime_description.pixel_shader != nullptr &&
        description.cull_mode != PipelineCullMode::kDisableRasterization &&
        DXBCShaderTranslator::Modification(description.pixel_shader_modification)
            .pixel_rtv.rt0_dual_source_blend &&
        draw_state::IsRT0DualSourceBlendBindable(bound_color_rts);
    for (u32 i = 0; i < xenos::kMaxColorRenderTargets; ++i) {
      const PipelineRenderTarget& rt = description.render_targets[i];
      if (!rt.used) {
        // Null RTV descriptors are valid for DXGI_FORMAT_UNKNOWN slots.
        state_desc.RTVFormats[i] = DXGI_FORMAT_UNKNOWN;
        continue;
      }
      state_desc.NumRenderTargets = i + 1;
      state_desc.RTVFormats[i] = render_target_cache_.GetColorDrawDXGIFormat(rt.format);
      if (state_desc.RTVFormats[i] == DXGI_FORMAT_UNKNOWN) {
        REX_ASSERT_ALWAYS();
        return nullptr;
      }
      D3D12_RENDER_TARGET_BLEND_DESC& blend_desc = state_desc.BlendState.RenderTarget[i];
      if (rt.src_blend != PipelineBlendFactor::kOne ||
          rt.dest_blend != PipelineBlendFactor::kZero || rt.blend_op != xenos::BlendOp::kAdd ||
          rt.src_blend_alpha != PipelineBlendFactor::kOne ||
          rt.dest_blend_alpha != PipelineBlendFactor::kZero ||
          rt.blend_op_alpha != xenos::BlendOp::kAdd) {
        blend_desc.BlendEnable = TRUE;
        blend_desc.SrcBlend = kBlendFactorMap[static_cast<u32>(rt.src_blend)];
        blend_desc.DestBlend = kBlendFactorMap[static_cast<u32>(rt.dest_blend)];
        blend_desc.BlendOp = kBlendOpMap[static_cast<u32>(rt.blend_op)];
        blend_desc.SrcBlendAlpha = kBlendFactorMap[static_cast<u32>(rt.src_blend_alpha)];
        blend_desc.DestBlendAlpha = kBlendFactorMap[static_cast<u32>(rt.dest_blend_alpha)];
        blend_desc.BlendOpAlpha = kBlendOpMap[static_cast<u32>(rt.blend_op_alpha)];
        if (i == 0 && rt0_dual_source_blend) {
          for (D3D12_BLEND* blend : {&blend_desc.SrcBlend, &blend_desc.DestBlend,
                                     &blend_desc.SrcBlendAlpha, &blend_desc.DestBlendAlpha}) {
            *blend = GetDualSourceBlend(*blend);
          }
        }
      }
      blend_desc.RenderTargetWriteMask = rt.write_mask;
    }
  }

  // Rasterization is disabled the Direct3D way, with no pixel shader and no depth or stencil.
  if (description.cull_mode == PipelineCullMode::kDisableRasterization) {
    state_desc.PS.pShaderBytecode = nullptr;
    state_desc.PS.BytecodeLength = 0;
    state_desc.DepthStencilState.DepthEnable = FALSE;
    state_desc.DepthStencilState.StencilEnable = FALSE;
  }

  ID3D12PipelineState* state = nullptr;
  const bool separate_stencil_masks =
      state_desc.DepthStencilState.StencilEnable &&
      (description.stencil_back_read_mask != description.stencil_read_mask ||
       description.stencil_back_write_mask != description.stencil_write_mask);
  if (separate_stencil_masks) {
    // A pipeline state stream (DEPTH_STENCIL2), which the pipeline library does not keep.
    ID3D12Device* device = command_processor_.GetD3D12Provider().GetDevice();
    if (FAILED(CreatePipelineWithBackStencilMasks(
            device, state_desc, static_cast<UINT8>(description.stencil_back_read_mask),
            static_cast<UINT8>(description.stencil_back_write_mask), &state))) {
      state = nullptr;
    }
  } else if (library_.IsOpen()) {
    // OpenHoD fork: the pipeline library names a pipeline by its description and the exact
    // bytecode it is built from (pipeline_library_file.h).
    auto bytecode = [](const D3D12_SHADER_BYTECODE& code) {
      return std::span<const u8>(static_cast<const u8*>(code.pShaderBytecode),
                                 code.pShaderBytecode ? code.BytecodeLength : 0);
    };
    const std::span<const u8> bytecodes[] = {bytecode(state_desc.VS), bytecode(state_desc.PS),
                                             bytecode(state_desc.GS), bytecode(state_desc.HS),
                                             bytecode(state_desc.DS)};
    const std::wstring name = pipeline_library_file::Name(
        std::span<const u8>(reinterpret_cast<const u8*>(&description), sizeof(description)),
        bytecodes);
    bool from_library = false;
    state = library_.LoadOrCreate(name, state_desc, from_library);
    if (loaded) {
      *loaded = from_library;
    }
  } else {
    ID3D12Device* device = command_processor_.GetD3D12Provider().GetDevice();
    if (FAILED(device->CreateGraphicsPipelineState(&state_desc, IID_PPV_ARGS(&state)))) {
      state = nullptr;
    }
  }
  if (!state) {
    if (runtime_description.pixel_shader != nullptr) {
      REXGPU_ERROR("Failed to create graphics pipeline with VS {:016X}, PS {:016X}",
                   runtime_description.vertex_shader->GetShader().GetUcodeDataHash(),
                   runtime_description.pixel_shader->GetShader().GetUcodeDataHash());
    } else {
      REXGPU_ERROR("Failed to create graphics pipeline with VS {:016X}",
                   runtime_description.vertex_shader->GetShader().GetUcodeDataHash());
    }
    return nullptr;
  }
  std::u16string name;
  if (runtime_description.pixel_shader != nullptr) {
    name = rex::string::ToUTF16(std::format(
        "VS {:016X}, PS {:016X}", runtime_description.vertex_shader->GetShader().GetUcodeDataHash(),
        runtime_description.pixel_shader->GetShader().GetUcodeDataHash()));
  } else {
    name = rex::string::ToUTF16(std::format(
        "VS {:016X}", runtime_description.vertex_shader->GetShader().GetUcodeDataHash()));
  }
  state->SetName(reinterpret_cast<LPCWSTR>(name.c_str()));
  return state;
}

void PipelineCache::StorageWriteThread() {
  ShaderStoredHeader shader_header;
  // Zero the unused bits so nothing leaks into the file.
  std::memset(&shader_header, 0, sizeof(shader_header));

  std::vector<u32> ucode_guest_endian;
  ucode_guest_endian.reserve(0xFFFF);

  bool flush_shaders = false;
  bool flush_pipelines = false;
  bool save_library = false;

  while (true) {
    if (save_library) {
      save_library = false;
      library_.Save();
    }
    if (flush_shaders) {
      flush_shaders = false;
      REX_ASSERT(storage_.shader_file.is_open());
      storage_.shader_file.flush();
    }
    if (flush_pipelines) {
      flush_pipelines = false;
      REX_ASSERT(storage_.pipeline_file.is_open());
      storage_.pipeline_file.flush();
      // New pipelines were built: keep the library on disk too (at most every 30 s).
      library_.SaveIfDue();
    }

    const Shader* shader = nullptr;
    PipelineStoredDescription pipeline_description;
    bool write_pipeline = false;
    {
      std::unique_lock<std::mutex> lock(storage_.write_request_lock);
      if (storage_.write_thread_shutdown) {
        return;
      }
      if (!storage_.write_shader_queue.empty()) {
        shader = storage_.write_shader_queue.front();
        storage_.write_shader_queue.pop_front();
      } else if (storage_.write_flush_shaders) {
        storage_.write_flush_shaders = false;
        flush_shaders = true;
      }
      if (!storage_.write_pipeline_queue.empty()) {
        std::memcpy(&pipeline_description, &storage_.write_pipeline_queue.front(),
                    sizeof(pipeline_description));
        storage_.write_pipeline_queue.pop_front();
        write_pipeline = true;
      } else if (storage_.write_flush_pipelines) {
        storage_.write_flush_pipelines = false;
        flush_pipelines = true;
      }
      if (storage_.write_save_library) {
        storage_.write_save_library = false;
        save_library = true;
      }
      if (!shader && !write_pipeline && !flush_shaders && !flush_pipelines && !save_library) {
        storage_.write_request_cond.wait(lock);
        continue;
      }
    }

    if (shader) {
      shader_header.ucode_data_hash = shader->GetUcodeDataHash();
      shader_header.ucode_dword_count = shader->GetUcodeDwordCount();
      shader_header.type = shader->GetType();
      REX_ASSERT(storage_.shader_file.is_open());
      platform::AppendStorageFile(storage_.shader_file, &shader_header, sizeof(shader_header));
      if (shader_header.ucode_dword_count) {
        ucode_guest_endian.resize(shader_header.ucode_dword_count);
        // Swap back, as the hash is calculated over the guest endian ucode.
        memory::copy_and_swap(ucode_guest_endian.data(), shader->GetUcodeDwords(),
                              shader_header.ucode_dword_count);
        platform::AppendStorageFile(storage_.shader_file, ucode_guest_endian.data(),
                                    shader_header.ucode_dword_count * sizeof(u32));
      }
    }

    if (write_pipeline) {
      REX_ASSERT(storage_.pipeline_file.is_open());
      platform::AppendStorageFile(storage_.pipeline_file, &pipeline_description,
                                  sizeof(pipeline_description));
    }
  }
}

bool PipelineCache::PrepareRuntimeDescriptionForQueuedCreation(
    Pipeline* pipeline, PipelineRuntimeDescription& runtime_description) {
  REX_ASSERT(pipeline != nullptr);
  std::memcpy(&runtime_description, &pipeline->description, sizeof(runtime_description));
  runtime_description.root_signature = pipeline->root_signature.load(std::memory_order_acquire);

  auto translate_pending_shader = [this](D3D12Shader::D3D12Translation* translation,
                                         const char* shader_type) -> bool {
    if (!translation) {
      return true;
    }
    if (!translation->IsTranslated()) {
      std::lock_guard<std::mutex> lock(translation_request_lock_);
      if (!translation->IsTranslated()) {
        string::StringBuffer ucode_disasm_buffer;
        translation->GetShader().AnalyzeUcode(
            ucode_disasm_buffer, command_processor_.GetXenosSettings().dump_shaders.Get());
        if (!TranslateAnalyzedShader(*shader_translator_, *translation, dxbc_converter_, dxc_utils_,
                                     dxc_compiler_)) {
          REXGPU_FAIL(false, "Failed to translate queued {} shader", shader_type);
        }
        if (storage_.shader_file.is_open() &&
            translation->GetShader().GetUcodeStorageIndex() != storage_.shader_index) {
          translation->GetShader().SetUcodeStorageIndex(storage_.shader_index);
          REX_ASSERT(storage_.write_thread != nullptr);
          storage_.shader_file_flush_needed = true;
          {
            std::lock_guard<std::mutex> storage_lock(storage_.write_request_lock);
            storage_.write_shader_queue.push_back(&translation->GetShader());
          }
          storage_.write_request_cond.notify_all();
        }
      }
    }
    return translation->IsValid();
  };

  if (pipeline->pending_vertex_shader) {
    D3D12Shader::D3D12Translation* pending_vertex = pipeline->pending_vertex_shader;
    pipeline->pending_vertex_shader = nullptr;
    if (!translate_pending_shader(pending_vertex, "vertex")) {
      return false;
    }
  }

  if (pipeline->pending_pixel_shader) {
    D3D12Shader::D3D12Translation* pending_pixel = pipeline->pending_pixel_shader;
    pipeline->pending_pixel_shader = nullptr;
    if (!translate_pending_shader(pending_pixel, "pixel")) {
      return false;
    }
    bool tessellated = Shader::IsHostVertexShaderTypeDomain(
        DXBCShaderTranslator::Modification(runtime_description.vertex_shader->GetModification())
            .vertex.host_vertex_shader_type);
    ID3D12RootSignature* root_signature = command_processor_.GetRootSignature(
        static_cast<const DXBCShader*>(&runtime_description.vertex_shader->GetShader()),
        static_cast<const DXBCShader*>(&pending_pixel->GetShader()), tessellated);
    if (!root_signature) {
      return false;
    }
    runtime_description.root_signature = root_signature;
    pipeline->root_signature.store(root_signature, std::memory_order_release);
  }

  return true;
}

void PipelineCache::CreationThread(size_t thread_index) {
  while (true) {
    Pipeline* pipeline_to_create = nullptr;

    {
      std::unique_lock<std::mutex> lock(creation_request_lock_);
      if (thread_index >= creation_threads_shutdown_from_ || creation_queue_.empty()) {
        if (creation_completion_set_event_ && creation_threads_busy_ == 0) {
          creation_completion_set_event_ = false;
          creation_completion_event_->Set();
        }
        if (thread_index >= creation_threads_shutdown_from_) {
          return;
        }
        creation_request_cond_.wait(lock);
        continue;
      }
      // The busy count stays raised until creation completes so the event is not set early.
      pipeline_to_create = creation_queue_.top();
      creation_queue_.pop();
      // A draw that could not wait already created it.
      if (!pipeline_to_create->creation.TakeForWorker()) {
        continue;
      }
      ++creation_threads_busy_;
    }

    CreateQueuedPipeline(pipeline_to_create);

    {
      std::lock_guard<std::mutex> lock(creation_request_lock_);
      pipeline_to_create->creation.MarkDone();
      --creation_threads_busy_;
    }
    creation_done_cond_.notify_all();
  }
}

ID3D12PipelineState* PipelineCache::CreateQueuedPipeline(Pipeline* pipeline, bool* loaded) {
  PipelineRuntimeDescription runtime_description;
  ID3D12PipelineState* state = nullptr;
  if (loaded) {
    *loaded = false;
  }
  if (PrepareRuntimeDescriptionForQueuedCreation(pipeline, runtime_description)) {
    state = CreateD3D12Pipeline(runtime_description, loaded);
  }
  if (!state) {
    // Before the creation is marked done, so a draw seeing it done sees the failure.
    pipeline->failure.MarkFailed();
  }
  pipeline->state.store(state, std::memory_order_release);
  return state;
}

bool PipelineCache::TakeFailedPipelineRebuild(Pipeline& pipeline) {
  // Pending first: the failure is marked before the creation is marked done.
  bool pending = pipeline.creation.IsPending();
  bool created = pipeline.state.load(std::memory_order_acquire) != nullptr;
  return pipeline.failure.Resolve(pending, created) == FailedPipelineAction::kRebuild;
}

void PipelineCache::AwaitPendingPipeline(Pipeline* pipeline) {
  AwaitAsyncPipelineForDraw(pipeline->creation, creation_request_lock_, creation_done_cond_, [&]() {
    if (CreateQueuedPipeline(pipeline)) {
      REX_PERF_INC("pipelines_created_on_gpu_thread");
    }
  });
}

size_t PipelineCache::CreateQueuedPipelinesOnProcessorThread() {
  REX_ASSERT(!creation_threads_.empty());
  size_t created_count = 0;
  while (true) {
    Pipeline* pipeline_to_create;
    {
      std::lock_guard<std::mutex> lock(creation_request_lock_);
      if (creation_queue_.empty()) {
        break;
      }
      pipeline_to_create = creation_queue_.top();
      creation_queue_.pop();
      if (!pipeline_to_create->creation.TakeForWorker()) {
        continue;
      }
    }
    if (CreateQueuedPipeline(pipeline_to_create)) {
      ++created_count;
    }
    FinishAsyncPipelineCreation(pipeline_to_create->creation, creation_request_lock_,
                                creation_done_cond_);
  }
  return created_count;
}

}  // namespace rex::gpu::d3d12
