/**
 * @file        gpu/xenos/d3d12/pipeline_library_file.h
 * @brief       The pipeline library's file and pipeline names (OpenHoD fork: shader pre-compile)
 *
 * No Direct3D here, so the unit tests run it. The file is a header and the blob
 * ID3D12PipelineLibrary::Serialize wrote:
 *   u32 magic 'OHPL', u32 version, char identity[64] (the SDK build identity, zero padded),
 *   u64 blob size, u64 blob hash (XXH3), then the blob.
 * A file of another build, version or with a broken blob is refused; the caller starts a fresh
 * library then. The driver and adapter check is Direct3D's own (CreatePipelineLibrary refuses a
 * blob of another driver or GPU).
 */

#pragma once

#include <algorithm>
#include <cstring>
#include <format>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include <rex/hash.h>
#include <rex/types.h>

namespace rex::gpu::d3d12::pipeline_library_file {

inline constexpr u32 kMagic = 0x4C50484F;  // "OHPL" little-endian
inline constexpr u32 kVersion = 1;
inline constexpr size_t kIdentityBytes = 64;
inline constexpr size_t kHeaderBytes = 4 + 4 + kIdentityBytes + 8 + 8;

namespace detail {
inline void Put(std::vector<u8>& out, const void* data, size_t size) {
  const auto* bytes = static_cast<const u8*>(data);
  out.insert(out.end(), bytes, bytes + size);
}
template <typename T>
T Get(std::span<const u8> in, size_t offset) {
  T value;
  std::memcpy(&value, in.data() + offset, sizeof(T));
  return value;
}
}  // namespace detail

/** The file for a serialized library blob. */
inline std::vector<u8> Make(std::string_view identity, std::span<const u8> blob) {
  std::vector<u8> out;
  out.reserve(kHeaderBytes + blob.size());
  detail::Put(out, &kMagic, 4);
  detail::Put(out, &kVersion, 4);
  char id[kIdentityBytes] = {};
  std::memcpy(id, identity.data(), std::min(identity.size(), kIdentityBytes));
  detail::Put(out, id, kIdentityBytes);
  const u64 size = blob.size();
  const u64 hash = HashXXH3(blob);
  detail::Put(out, &size, 8);
  detail::Put(out, &hash, 8);
  out.insert(out.end(), blob.begin(), blob.end());
  return out;
}

/** The blob of a file this build wrote, or nothing (another build or version, cut, or damaged). */
inline std::optional<std::span<const u8>> Parse(std::span<const u8> file, std::string_view identity) {
  if (file.size() < kHeaderBytes || detail::Get<u32>(file, 0) != kMagic ||
      detail::Get<u32>(file, 4) != kVersion) {
    return std::nullopt;
  }
  char id[kIdentityBytes] = {};
  std::memcpy(id, identity.data(), std::min(identity.size(), kIdentityBytes));
  if (std::memcmp(file.data() + 8, id, kIdentityBytes) != 0) {
    return std::nullopt;
  }
  const u64 size = detail::Get<u64>(file, 8 + kIdentityBytes);
  const u64 hash = detail::Get<u64>(file, 16 + kIdentityBytes);
  if (size != file.size() - kHeaderBytes) {
    return std::nullopt;
  }
  const std::span<const u8> blob = file.subspan(kHeaderBytes);
  if (HashXXH3(blob) != hash) {
    return std::nullopt;
  }
  return blob;
}

/**
 * A pipeline's name in the library: the hash of its packed description (state, formats, shader
 * hashes and modifications) and the hash of every shader bytecode it is built from, so a pipeline
 * of a changed translator or SDK gets another name and is built anew.
 */
inline std::wstring Name(std::span<const u8> description, std::span<const std::span<const u8>> bytecodes) {
  std::vector<u8> bytecode_hashes;
  for (const auto& bytecode : bytecodes) {
    const u64 size = bytecode.size();
    const u64 hash = bytecode.empty() ? 0 : HashXXH3(bytecode);
    detail::Put(bytecode_hashes, &size, 8);
    detail::Put(bytecode_hashes, &hash, 8);
  }
  const std::string text = std::format("{:016X}{:016X}", HashXXH3(description),
                                       HashXXH3(std::span<const u8>(bytecode_hashes)));
  return std::wstring(text.begin(), text.end());
}

}  // namespace rex::gpu::d3d12::pipeline_library_file
