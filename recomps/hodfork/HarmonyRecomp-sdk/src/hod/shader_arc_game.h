// OpenHoD: the game's shader set and the shipped pipeline seed for the SDK's shader pre-compile (shader_arc.h).
#pragma once

#include <filesystem>

namespace rex::kernel {
class TitleRuntime;
}

namespace hod::shader_arc {

// At OnTitleLaunch, after the mods' file overlay is laid: reads game:\data\arc\shader.arc and adds its shaders and
// <exe>\shader_seed\58410A7A.<rtv|rov>.d3d12.xpso to the pre-compile (ignored by the SDK with gpu.precompile_shaders
// off). Never fails the launch: a missing or damaged archive is logged.
void AddToPrecompile(rex::kernel::TitleRuntime& title, const std::filesystem::path& exe_dir);

}  // namespace hod::shader_arc
