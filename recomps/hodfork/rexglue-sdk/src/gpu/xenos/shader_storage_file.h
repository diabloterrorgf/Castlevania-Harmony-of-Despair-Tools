/**
 * @file        gpu/xenos/shader_storage_file.h
 * @brief       The header of the shader storage file both drivers share (OpenHoD fork)
 *
 * The file holds the title's microcode only, in the same layout for Direct3D 12 and Vulkan. Upstream
 * gave the Vulkan driver another version number once (0x20261017) without a change of the layout, and
 * each driver then emptied the file the other one had written.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <filesystem>
#include <fstream>

#include <rex/platform/file.h>
#include <rex/types.h>

namespace rex::gpu::shader_storage_file {

inline constexpr u32 kMagic = 0x48534558;  // 'XESH'
/** Written to new files: what the Direct3D 12 driver of every released build reads. */
inline constexpr u32 kVersion = 0x20201219;
/** What the Vulkan driver wrote before the drivers agreed on one. */
inline constexpr u32 kVersionVulkan = 0x20261017;

struct Header {
  u32 magic;
  be_u32 version;
};

/** Reads the header at the file's position. False for a file no driver wrote with this layout. */
inline bool ReadHeader(std::fstream& file) {
  Header header;
  return platform::ReadStorageFile(file, &header, sizeof(header)) == sizeof(header) &&
         header.magic == kMagic &&
         (header.version == kVersion || header.version == kVersionVulkan);
}

/** Empties the file and writes a new header, leaving the file positioned after it. */
inline void Start(std::fstream& file, const std::filesystem::path& path) {
  platform::ResetStorageFile(file, path, 0);
  Header header;
  header.magic = kMagic;
  header.version = kVersion;
  platform::AppendStorageFile(file, &header, sizeof(header));
}

}  // namespace rex::gpu::shader_storage_file
