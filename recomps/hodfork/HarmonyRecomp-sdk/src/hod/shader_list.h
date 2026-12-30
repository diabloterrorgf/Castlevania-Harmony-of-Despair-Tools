// OpenHoD: the shipped list of the game's vertex shaders (<exe>\shader_seed\58410A7A.shaders.txt) for the pre-compile.
//
// The seed's pipeline descriptions name their shaders by the hash of the microcode the game draws with. For a pixel
// shader that is the code in shader.arc (shader_arc.h). A vertex shader is changed first: the game writes the vertex
// layout (format, stride, offset...) into its fetch instructions, so the hash is not that of the archive's code. The
// list says, per hash, which program of the player's own shader.arc the shader comes from and which layout to fill in,
// or where the player's own executable holds it. It ships no shader code, and a shader is used only when its hash is
// the one named: with other files (a mod's archive) its pipelines are skipped. Made by HoD Tools
// tools/recompfork/shader_seed.py. Pure code here (no SDK): src/hod/tests/test_shader_arc.cpp.
//
//   openhod-shader-list 1
//   arc HASH PROGRAM NUMBER dword:prefetch:swizzle:signed:integer:format:exponent:mini:stride:offset ...
//   exe HASH ADDRESS SIZE
// (hexadecimal but NUMBER, the how-manieth vertex shader of the program; `dword` is where the instruction starts)
#pragma once

#include <cstdint>
#include <functional>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include "shader_arc.h"

namespace hod::shader_arc {

// One vertex fetch instruction's layout: the bits to set in its 3 words (rex/xenos/ucode.h VertexFetchInstruction).
struct FetchLayout {
  uint32_t dword = 0;
  uint32_t words[3] = {};
};

struct ListedShader {
  uint64_t hash = 0;
  // From shader.arc: the program's name, which of its vertex shaders, the layouts.
  std::string program;
  uint32_t number = 0;
  std::vector<FetchLayout> layouts;
  // From the executable (program empty): guest address and size in bytes.
  uint32_t address = 0;
  uint32_t size = 0;
};

// The list's shaders, or nothing when it is of another version or a line is damaged (`error` says which).
std::optional<std::vector<ListedShader>> ReadList(std::string_view text, std::string* error);

// Sets the layouts in the microcode (big-endian words as stored). False, with `ucode` unchanged, when one does not
// name a vertex fetch instruction in it.
bool FillLayouts(std::span<const FetchLayout> layouts, std::vector<uint32_t>& ucode);

// `size` bytes of the executable at a guest address, or empty when they are not there.
using ReadExe = std::function<std::span<const uint8_t>(uint32_t address, uint32_t size)>;
// The SDK's hash of a shader's microcode (XXH3, 64 bit).
using HashCode = std::function<uint64_t(std::span<const uint8_t> bytes)>;

// The listed shaders whose code, put together from the archive's entries and the executable, has the listed hash.
std::vector<Shader> MakeListed(std::span<const ListedShader> list, std::span<const Entry> entries, const ReadExe& exe,
                               const HashCode& hash);

}  // namespace hod::shader_arc
