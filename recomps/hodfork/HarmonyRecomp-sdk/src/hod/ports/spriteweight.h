// openhod: the sprites' own smoothing takes its weights from the same place as its texels (B-fork-sprite-smoothing-column).
//
// The palette sprite shaders (data/shader/dchd_opd_*.gsp, eight pixel shaders) smooth by themselves: point reads of the
// page (tf0) at u / v and one texel on, weighted with frac(uv * size), size being the page's width and height (pixel
// constant c4.xy), computed by the shader as `mul M = r.xy, c4.xy` and then `frc W = M`. ReXGlue adds 1.5/1024 of a
// texel to every point read (its fetch translators' rounding offset, so that a coordinate that arrives a hair below a
// whole texel n reads n), but the weight is the shader's own arithmetic and gets nothing: where u * size lies less than
// 1.5/1024 below a whole texel, the read gives texel n and the weight is still about 1, and the pixel shows texel n + 1.
// The HUD's digits at internal resolution 1x land there: their quads are a little wider than whole pixels (measured on a
// GPU bench, HoD Tools work/hud_digits/max_findings.md), and the first whole texel of each digit cell shows its
// neighbour.
//
// The fix gives the shader the weight the GPU itself would use for that read: the `frc W = M` becomes a getWeights fetch
// of the same page at the same coordinate, offset by +0.5 texel. ReXGlue computes getWeights as
// frac(uv * size + offset + 1.5/1024 - 0.5), the same rounding offset as the read, so read and weight step together at
// the same place, on D3D12 and Vulkan alike; size is the page's own (its fetch constant). One instruction changes, in a
// copy of the microcode the SDK translates (rex/gpu/shader_substitute.h): the game's memory, its shader objects and its
// files stay as they are. `mul M` stays, so whatever else reads M sees the same value.
//
// Only the eight shaders, by the hash of their microcode as the game draws them (kSpriteShaders): a mod's own shader
// archive, or any other shader, is translated as it is. Only for point reads: the player's sprite filter "bilinear"
// (gpu.texture_filter) blends the page's reads, so they no longer step at a whole texel, and then the game's own shaders
// stay in use (as decided for the first fix, ffea884). A filter change takes effect at the shaders' next load, at most
// a frame later.
#pragma once

#include <cstdint>
#include <optional>
#include <span>
#include <string_view>
#include <vector>

namespace hod::spriteweight {

// XXH3-64 of the microcode bytes as the game draws them (guest byte order), the SDK's shader hash; from the game's
// data/arc/shader.arc (HoD Tools work/hud_digits/gw_patch.py lists them; test_spriteweight.cpp checks them with
// HOD_SHADER_ARC set).
struct SpriteShader {
  uint64_t hash;
  uint32_t dwords;  // the microcode's size, a cheap test before hashing
};
inline constexpr SpriteShader kSpriteShaders[] = {
#include "spriteweight_hashes.inc"
};

// The microcode (big-endian words as the game stores and draws it) with its sprite weight read through getWeights, or
// nothing when it is not a shader of this shape: exactly one ALU `mul M = rN.ab, c4.xy` (a temporary, constant 4, u from
// c4.x, v from c4.y, no scalar part) followed in the same exec by `frc W = M` (no scalar part), and a 2D texture fetch
// of rN at the same u / v whose fetch constant is the only one used that way.
std::optional<std::vector<uint32_t>> PatchUcode(std::span<const uint32_t> ucode);

void SetFilter(std::string_view texture_filter);  // the player's setting, at the launch and at each change; any thread

// The SDK's question for each pixel shader the game loads (rex/gpu/shader_substitute.h): the changed copy of one of the
// eight sprite shaders while the player's filter reads by points, else null. `hash` is the microcode's XXH3-64;
// called only for microcode of one of their sizes. Thread-safe; the returned copy lives as long as the process.
const uint32_t* Substitute(std::span<const uint32_t> ucode, uint64_t (*hash)(std::span<const uint8_t>));

// Sets Substitute as the SDK's shader substitute (spriteweight_game.cpp); once, at the launch, before the game draws.
void InstallShaderSubstitute();

}  // namespace hod::spriteweight
