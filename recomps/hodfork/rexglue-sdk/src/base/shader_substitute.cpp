/**
 * @file        gpu/shader_substitute.cpp
 * @brief       A title's own copy of a shader's microcode (OpenHoD fork)
 */

#include <rex/gpu/shader_substitute.h>

#include <atomic>

namespace rex::gpu {

namespace {
std::atomic<ShaderSubstitute> g_substitute{nullptr};
}  // namespace

void SetShaderSubstitute(ShaderSubstitute substitute) {
  g_substitute.store(substitute, std::memory_order_release);
}

const u32* SubstituteShader(xenos::ShaderType type, const u32* ucode, u32 dword_count) {
  const ShaderSubstitute substitute = g_substitute.load(std::memory_order_acquire);
  if (!substitute || !ucode || !dword_count) return ucode;
  const u32* copy = substitute(type, ucode, dword_count);
  return copy ? copy : ucode;
}

}  // namespace rex::gpu
