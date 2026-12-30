// openhod: hands the sprite shaders' patched copies to the SDK's shader substitute (spriteweight.h).
#include "spriteweight.h"

#include <rex/gpu/shader_substitute.h>
#include <rex/hash.h>

namespace hod::spriteweight {

namespace {
uint64_t Hash(std::span<const uint8_t> bytes) { return rex::HashXXH3(bytes); }

const rex::u32* Copy(rex::xenos::ShaderType type, const rex::u32* ucode, rex::u32 dword_count) {
  if (type != rex::xenos::ShaderType::kPixel) return nullptr;
  return Substitute(std::span<const uint32_t>(ucode, dword_count), Hash);
}
}  // namespace

void InstallShaderSubstitute() { rex::gpu::SetShaderSubstitute(Copy); }

}  // namespace hod::spriteweight
