/**
 * @file        gpu/xenos/pipeline/shader/stored_ucode.h
 * @brief       Reads one shader's microcode from the shader storage file (OpenHoD fork)
 */

#pragma once

#include <fstream>
#include <vector>

#include <rex/platform/file.h>
#include <rex/types.h>

namespace rex::gpu {

/**
 * Reads the microcode that follows a stored shader's header.
 *
 * The header's hash covers the microcode only, so in a damaged file the count can be anything up to
 * 2^31 - 1: it is held against what is left of the file before memory is taken for it.
 *
 * @param file The storage file, right after the header.
 * @param bytes_left The bytes of the file after the header.
 * @param dword_count The header's count.
 * @return False when the file does not hold that much.
 */
inline bool ReadStoredUcode(std::fstream& file, u64 bytes_left, u32 dword_count,
                            std::vector<u32>& ucode) {
  const u64 byte_count = u64{dword_count} * sizeof(u32);
  if (byte_count > bytes_left) {
    return false;
  }
  ucode.resize(dword_count);
  return dword_count == 0 ||
         platform::ReadStorageFile(file, ucode.data(), static_cast<size_t>(byte_count)) ==
             byte_count;
}

}  // namespace rex::gpu
