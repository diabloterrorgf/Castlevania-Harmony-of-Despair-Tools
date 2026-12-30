/**
 * @file        gpu/shader_precompile.h
 * @brief       What the shader pre-compile builds at launch (OpenHoD fork)
 *
 * With gpu.precompile_shaders on, the graphics driver builds every pipeline it knows at the
 * title's start on background threads, with a progress line top-left: the pipelines recorded on
 * earlier runs, plus what a title adds here: its own shaders (from its data files) and seed files
 * of pipeline descriptions (the shader storage's .xpso format). Design:
 * HoD Tools docs/research/OPENHOD_SHADER_PRECOMPILE.md. The functions live in rexbase (REX_API), which
 * the title links, while the graphics module that reads them is loaded at run time.
 */

#pragma once

#include <filesystem>
#include <string>
#include <vector>

#include <rex/platform.h>
#include <rex/types.h>
#include <rex/utility.h>
#include <rex/xenos/state.h>

namespace rex::gpu {

/**
 * The Direct3D 12 pipeline description files (.xpso) this SDK reads, for tools that write or ship
 * seeds: the big-endian version after the 12-byte header's two magics, and the size of each record
 * after the header (u64 description hash and the description). A seed with another version is
 * skipped at start; its records do not convert in general (the shader modification and the
 * description take draw state the older version did not keep), so it is recorded again. The D3D12
 * pipeline cache checks both against its own types at compile time.
 */
inline constexpr u32 kD3D12PipelineSeedVersion = 0x404C241F;
inline constexpr u32 kD3D12PipelineSeedRecordSize = 76;

/**
 * The same for the Vulkan pipeline description files (.vk.xpso). Their second magic is 0 for a
 * recording with host render targets (fbo) and 1 for one with the fragment shader interlock (fsi).
 */
inline constexpr u32 kVulkanPipelineSeedVersion = 0x20261223;
inline constexpr u32 kVulkanPipelineSeedRecordSize = 68;

struct PrecompileShader {
  xenos::ShaderType type = xenos::ShaderType::kVertex;
  /** The microcode as it lies in guest memory (big-endian words, not swapped). */
  std::vector<u32> ucode;
};

struct PrecompileSource {
  std::string name; /**< For the log, e.g. "shader.arc". */
  std::vector<PrecompileShader> shaders;
  /** Pipeline description files (.xpso, as the storage writes them); missing files are skipped. */
  std::vector<std::filesystem::path> pipeline_seeds;
};

/**
 * Adds shaders and seeds to the pre-compile. Any thread, before or after the title's graphics
 * start: added after it, they are built at once. The sources are kept until the driver takes
 * them; with gpu.precompile_shaders off nothing takes them (they are only held in memory), so a
 * title that reads large data files for them may check that setting first.
 */
REX_API void AddPrecompileSource(PrecompileSource source);

/** Driver side: takes the sources added so far. */
REX_API std::vector<PrecompileSource> TakePrecompileSources();

/**
 * Driver side: `listener` runs (on the adding thread) after each AddPrecompileSource until the
 * guard is released; at most one listener.
 */
[[nodiscard]] REX_API ScopeGuard SetPrecompileListener(MoveOnlyFunction<void()> listener);

/** The name the progress line starts with, e.g. "OpenHoD" ("OpenHoD: pre-compiling shaders ..."). */
REX_API void SetPrecompileLabel(std::string label);
REX_API std::string GetPrecompileLabel();

/** The CPU threads gpu.precompile_threads names, out of `logical` (-2, -1, 0 or a count). */
REX_API u32 PrecompileThreadCount(i32 setting, u32 logical);

/** gpu.precompile_priority 0 (idle) to 5 (highest) as a rex::platform::ThreadPriority value. */
REX_API i32 PrecompileThreadPriority(i32 setting);

}  // namespace rex::gpu
