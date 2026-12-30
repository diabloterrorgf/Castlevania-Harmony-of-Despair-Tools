/**
 * @file        gpu/shader_substitute.h
 * @brief       A title's own copy of a shader's microcode, translated in place of the game's (OpenHoD fork)
 *
 * Before the command processor hands a shader the game loads (IM_LOAD, IM_LOAD_IMMEDIATE) to the
 * pipeline cache, it asks the title's substitute, if one is set: given the shader's type and its
 * microcode (guest byte order, as the game wrote it), the substitute returns a copy of the same
 * size to translate instead, or null to translate the game's. The game's memory is not touched;
 * the copy's own hash keys its translation, so both can be in use. Set once, before the title
 * draws; the substitute runs on the command processor's thread and must be fast for the shaders
 * it leaves alone, and the copies it returns must stay valid for the process's life.
 * OpenHoD uses it for its sprite shaders' weights (HarmonyRecomp src/hod/ports/spriteweight.h).
 * Lives in rexbase (REX_API), which the title links, while the graphics module reads it.
 */

#pragma once

#include <rex/platform.h>
#include <rex/types.h>
#include <rex/xenos/state.h>

namespace rex::gpu {

using ShaderSubstitute = const u32* (*)(xenos::ShaderType type, const u32* ucode, u32 dword_count);

/** Sets (or, with null, clears) the title's substitute. */
REX_API void SetShaderSubstitute(ShaderSubstitute substitute);

/** The microcode to translate: the substitute's copy, or `ucode` itself. */
REX_API const u32* SubstituteShader(xenos::ShaderType type, const u32* ucode, u32 dword_count);

}  // namespace rex::gpu
