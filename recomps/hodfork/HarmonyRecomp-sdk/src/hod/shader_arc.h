// OpenHoD: the game's own shader set (data/arc/shader.arc) for the shader pre-compile.
//
// The SDK pre-compiles, at the game's start, the pipelines recorded on earlier runs and in the shipped seed
// (rex/gpu/shader_precompile.h, HoD Tools docs/research/OPENHOD_SHADER_PRECOMPILE.md). This reads the microcode those
// pipelines name from the game's shader archive, so a first start (with no shader storage yet) can build them before
// the game draws. Pure code here (no SDK): src/hod/tests/test_shader_arc.cpp runs it on a made-up archive.
//
// shader.arc (all big-endian): u32 magic 0x19751120, u32 version, u32 count, u32 0, then `count` 16-byte entries
// {u32 name offset, u32 data offset, u32 size, u32 stored size}; stored != size = a zlib stream (78 xx). Each .gsp
// ("GSPX") holds XDK shader blobs: u32 0x102A1101 (vertex) or 0x102A1100 (pixel), then the microcode's offset from
// the blob's start and its size in bytes, at +24 the offset of a record whose first two words are the size of the
// constants that come before the code there and the size of the code alone (what the game draws with, and what its hash
// is made of); the microcode is kept as it lies (guest byte order). Vertex shaders are changed by the game before it
// draws with them: shader_list.h.
#pragma once

#include <cstdint>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace hod::shader_arc {

inline constexpr uint32_t kArcMagic = 0x19751120;
inline constexpr uint32_t kVertexBlob = 0x102A1101;
inline constexpr uint32_t kPixelBlob = 0x102A1100;

struct Entry {
  std::string name;
  std::vector<uint8_t> data;  // unpacked
};

struct Shader {
  bool pixel = false;
  std::vector<uint32_t> ucode;  // the bytes as stored (big-endian words, not swapped)
};

// zlib stream (RFC 1950 header + DEFLATE + Adler-32) to `expected_size` bytes, or nothing when it is damaged or
// unpacks to another size.
std::optional<std::vector<uint8_t>> Inflate(std::span<const uint8_t> zlib_stream, size_t expected_size);

// The entries of an archive, or nothing when it is not one or an entry lies outside it or is damaged.
std::optional<std::vector<Entry>> ReadArc(std::span<const uint8_t> arc);

// The shaders of one .gsp: every vertex/pixel blob whose microcode lies inside the file (non-empty, whole words).
std::vector<Shader> ReadGsp(std::span<const uint8_t> gsp);

// All shaders of an archive's .gsp entries, duplicates (same kind and microcode) dropped. `log` gets one line per
// problem. Empty when the archive can't be read.
std::vector<Shader> ReadShaders(std::span<const uint8_t> arc, std::vector<std::string>* log = nullptr);

}  // namespace hod::shader_arc
