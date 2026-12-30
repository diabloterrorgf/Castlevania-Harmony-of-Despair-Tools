/**
 * @file        gpu/xenos/pipeline_storage.h
 * @brief       Pipeline description storage file helpers that need no device.
 *
 * @copyright   Copyright (c) 2026 Rien Gupta <rgupta9@scu.edu>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */
#pragma once

#include <filesystem>
#include <fstream>
#include <span>
#include <unordered_set>
#include <vector>

#include <rex/platform/file.h>
#include <rex/types.h>

namespace rex::gpu::pipeline_storage {

/**
 * Storage file version from the pipeline description and shader modification versions. Both only
 * increase, so a bump of either changes the sum; two 0xYYYYMMDD dates cannot wrap.
 */
constexpr u32 CombineVersions(u32 description_version, u32 modification_version) {
  return description_version + modification_version;
}

/**
 * Replaces the descriptions after the header of a storage file with the given ones, in order, and
 * leaves the file positioned at its end.
 */
template <typename StoredDescription>
void RewriteDescriptions(std::fstream& file, const std::filesystem::path& path, u64 header_size,
                         std::span<const StoredDescription> descriptions) {
  platform::ResetStorageFile(file, path, header_size);
  if (!descriptions.empty()) {
    platform::AppendStorageFile(file, descriptions.data(), descriptions.size_bytes());
  }
}

/**
 * Keeps the first of every description stored more than once, in order (OpenHoD fork).
 *
 * @return How many were removed.
 */
template <typename StoredDescription>
size_t RemoveRepeats(std::vector<StoredDescription>& descriptions) {
  std::unordered_set<u64> seen;
  return std::erase_if(descriptions, [&seen](const StoredDescription& stored) {
    return !seen.insert(stored.description_hash).second;
  });
}

}  // namespace rex::gpu::pipeline_storage
