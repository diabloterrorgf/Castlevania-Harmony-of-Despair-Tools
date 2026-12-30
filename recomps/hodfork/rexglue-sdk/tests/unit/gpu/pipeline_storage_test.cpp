/**
 * @file        tests/unit/gpu/pipeline_storage_test.cpp
 * @brief       Pipeline description storage file helpers.
 *
 * @copyright   Copyright (c) 2026 Rien Gupta <rgupta9@scu.edu>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"
#include "temp_folder.h"

#include <array>
#include <fstream>
#include <span>
#include <vector>

#include <rex/platform/file.h>
#include <rex/types.h>

#include "gpu/xenos/pipeline/shader/spirv_translator.h"
#include "gpu/xenos/pipeline_storage.h"
#include "gpu/xenos/shader_storage_file.h"

namespace {

constexpr std::array<u32, 3> kHeader = {0x53504558, 1, 14};

/** Writes the header and the descriptions to a new storage file. */
void WriteStorage(std::fstream& file, const std::filesystem::path& path,
                  std::span<const u64> descriptions) {
  REQUIRE(rex::platform::OpenStorageFile(file, path));
  rex::platform::AppendStorageFile(file, kHeader.data(), sizeof(kHeader));
  rex::platform::AppendStorageFile(file, descriptions.data(), descriptions.size_bytes());
}

}  // namespace

REX_TEST_CASE("Rewriting pipeline storage keeps the header and the given descriptions in order",
              "[gpu]") {
  rex::test::TempFolder folder;
  const auto path = folder.path / "pipelines.xpso";
  std::fstream file;
  constexpr std::array<u64, 4> kStored = {10, 11, 12, 13};
  WriteStorage(file, path, kStored);
  // Kept at load after skipping the first and the third.
  constexpr std::array<u64, 2> kKept = {11, 13};
  rex::gpu::pipeline_storage::RewriteDescriptions(file, path, sizeof(kHeader),
                                                  std::span<const u64>(kKept));
  constexpr u64 kAppended = 14;
  rex::platform::AppendStorageFile(file, &kAppended, sizeof(kAppended));
  file.flush();
  REQUIRE(rex::platform::GetStorageFileSize(path) == sizeof(kHeader) + 3 * sizeof(u64));
  file.seekg(0);
  std::array<u32, 3> header{};
  REQUIRE(rex::platform::ReadStorageFile(file, header.data(), sizeof(header)) == sizeof(header));
  CHECK(header == kHeader);
  std::array<u64, 3> descriptions{};
  REQUIRE(rex::platform::ReadStorageFile(file, descriptions.data(), sizeof(descriptions)) ==
          sizeof(descriptions));
  CHECK(descriptions == std::array<u64, 3>{11, 13, 14});
}

REX_TEST_CASE("Rewriting pipeline storage with no descriptions leaves only the header", "[gpu]") {
  rex::test::TempFolder folder;
  const auto path = folder.path / "pipelines.xpso";
  std::fstream file;
  constexpr std::array<u64, 2> kStored = {10, 11};
  WriteStorage(file, path, kStored);
  rex::gpu::pipeline_storage::RewriteDescriptions(file, path, sizeof(kHeader),
                                                  std::span<const u64>());
  file.flush();
  CHECK(rex::platform::GetStorageFileSize(path) == sizeof(kHeader));
}

REX_TEST_CASE("A shader modification bump changes the pipeline storage version", "[gpu]") {
  using rex::gpu::pipeline_storage::CombineVersions;
  CHECK(CombineVersions(0x20261208, 15) != CombineVersions(0x20261208, 14));
  constexpr u32 kModification = rex::gpu::SPIRVShaderTranslator::Modification::kVersion;
  CHECK(CombineVersions(0x20261208, kModification + 1) !=
        CombineVersions(0x20261208, kModification));
}

REX_TEST_CASE("A description bump up to the modification date changes the pipeline storage version",
              "[gpu]") {
  using rex::gpu::pipeline_storage::CombineVersions;
  CHECK(CombineVersions(0x20261208, 0x20261208) != CombineVersions(0x20261207, 0x20261208));
}

REX_TEST_CASE("A modification bump up to the description date changes the pipeline storage version",
              "[gpu]") {
  using rex::gpu::pipeline_storage::CombineVersions;
  CHECK(CombineVersions(0x20261207, 0x20261207) != CombineVersions(0x20261207, 0x20261127));
}

REX_TEST_CASE("Two dated pipeline storage versions do not wrap", "[gpu]") {
  constexpr u32 kVersion = rex::gpu::pipeline_storage::CombineVersions(0x20261207, 0x20261208);
  CHECK(kVersion == 0x404C240F);
  CHECK(kVersion > 0x20261207);
  CHECK(kVersion > 0x20261208);
}

// OpenHoD fork (B-fork-vulkan-shader-store-driver-change): each driver emptied the file of the other one.
REX_TEST_CASE("Both drivers read the shader storage file of either, and no other", "[gpu]") {
  namespace shader_file = rex::gpu::shader_storage_file;
  rex::test::TempFolder folder;
  const auto path = folder.path / "title.xsh";
  // As the Direct3D 12 and the Vulkan driver of the released builds wrote it, big endian.
  constexpr std::array<u8, 8> kDirect3D12 = {'X', 'E', 'S', 'H', 0x20, 0x20, 0x12, 0x19};
  constexpr std::array<u8, 8> kVulkan = {'X', 'E', 'S', 'H', 0x20, 0x26, 0x10, 0x17};
  const auto reads = [&](std::span<const u8> bytes) {
    std::fstream file;
    REQUIRE(rex::platform::OpenStorageFile(file, path));
    rex::platform::ResetStorageFile(file, path, 0);
    rex::platform::AppendStorageFile(file, bytes.data(), bytes.size());
    file.flush();
    file.seekg(0);
    return shader_file::ReadHeader(file);
  };
  CHECK(reads(kDirect3D12));
  CHECK(reads(kVulkan));
  CHECK_FALSE(reads(std::array<u8, 8>{'X', 'E', 'S', 'H', 0x20, 0x26, 0x10, 0x18}));
  CHECK_FALSE(reads(std::array<u8, 8>{'X', 'E', 'P', 'S', 0x20, 0x20, 0x12, 0x19}));
  CHECK_FALSE(reads(std::span(kDirect3D12).first(7)));
  CHECK_FALSE(reads({}));

  // A refused file is started anew, in the version that older builds read too.
  std::fstream file;
  REQUIRE(rex::platform::OpenStorageFile(file, path));
  shader_file::Start(file, path);
  file.flush();
  REQUIRE(rex::platform::GetStorageFileSize(path) == kDirect3D12.size());
  file.seekg(0);
  std::array<u8, 8> header{};
  REQUIRE(rex::platform::ReadStorageFile(file, header.data(), header.size()) == header.size());
  CHECK(header == kDirect3D12);
}

REX_TEST_CASE("Repeated pipeline descriptions are read once, in order", "[gpu]") {
  struct Stored {
    u64 description_hash;
    u32 value;
  };
  std::vector<Stored> stored = {{7, 1}, {5, 2}, {7, 3}, {9, 4}, {5, 5}, {7, 6}};
  CHECK(rex::gpu::pipeline_storage::RemoveRepeats(stored) == 3);
  REQUIRE(stored.size() == 3);
  CHECK((stored[0].value == 1 && stored[1].value == 2 && stored[2].value == 4));
  CHECK(rex::gpu::pipeline_storage::RemoveRepeats(stored) == 0);
}
