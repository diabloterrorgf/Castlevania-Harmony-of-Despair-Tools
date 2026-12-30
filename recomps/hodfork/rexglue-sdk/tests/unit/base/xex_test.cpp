/**
 * @file        tests/unit/base/xex_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

#include <rex/filesystem/xex.h>
#include <rex/kernel/types/xex.h>

#include "filesystem/lzx.h"
#include "filesystem/xex_image.h"
#include "overlap_cases.h"
#include "pe/pe_image.h"
#include "xex_builder.h"

namespace rex {

namespace {

using filesystem::XEXImage;
using test::BuildXEX;
using test::TestImage;
using test::XEXSpec;

std::vector<u8> DecodeAll(std::span<const u8> file, XEXImage& image) {
  std::vector<u8> out(image.GetImageSize(), 0xCC);
  REQUIRE(image.Decode(file, out));
  return out;
}

u32 GetBE32(std::span<const u8> data, size_t offset) {
  return (u32{data[offset]} << 24) | (u32{data[offset + 1]} << 16) | (u32{data[offset + 2]} << 8) |
         u32{data[offset + 3]};
}

void MoveOptHeader(std::vector<u8>& file, u32 key, u32 value) {
  const u32 count = GetBE32(file, 0x14);
  for (u32 i = 0; i < count; ++i) {
    const size_t entry = 0x18 + i * 8;
    if (GetBE32(file, entry) == key) {
      test::PutBE32(file, entry + 4, value);
      return;
    }
  }
  FAIL("optional header key not present");
}

/** Writes the digests of an image with 4 KB pages into the security info of a file. */
void PutImageDigests(std::vector<u8>& file, std::span<const u8> image) {
  const size_t security = GetBE32(file, 0x10);
  const u32 count = GetBE32(file, security + 0x180);
  size_t end = image.size();
  for (u32 i = count; i-- > 0;) {
    const size_t descriptor = security + 0x184 + i * 0x18;
    const size_t size = size_t{GetBE32(file, descriptor) >> 4} * 0x1000;
    std::vector<u8> covered(image.begin() + (end - size), image.begin() + end);
    covered.insert(covered.end(), file.begin() + descriptor, file.begin() + descriptor + 0x18);
    const auto digest = test::SHA1Of(covered);
    std::ranges::copy(digest, file.begin() + (i ? descriptor - 0x14 : security + 0x114));
    end -= size;
  }
  REQUIRE(end == 0);
}

}  // namespace

REX_TEST_CASE("XEX optional headers that end past the header are not returned", "[base][xex]") {
  XEXSpec spec;
  spec.image = TestImage(0x1000);
  spec.alternate_title_ids = {0x11111111, 0x22222222};
  auto file = BuildXEX(spec);
  const u32 header_size = GetBE32(file, 0x8);

  auto fixed = file;
  MoveOptHeader(fixed, kernel::kXEXHeaderExecutionInfo, header_size - 4);
  auto fixed_image = XEXImage::Parse(fixed);
  REQUIRE(fixed_image);
  CHECK_FALSE(
      fixed_image->GetOptHeader<kernel::XEXOptExecutionInfo>(kernel::kXEXHeaderExecutionInfo));

  auto variable = file;
  MoveOptHeader(variable, kernel::kXEXHeaderAlternateTitleIDs, header_size - 2);
  auto variable_image = XEXImage::Parse(variable);
  REQUIRE(variable_image);
  CHECK_FALSE(
      variable_image->GetOptHeader<kernel::XEXOptU32Words>(kernel::kXEXHeaderAlternateTitleIDs));

  auto long_length = file;
  MoveOptHeader(long_length, kernel::kXEXHeaderAlternateTitleIDs, header_size - 8);
  test::PutBE32(long_length, header_size - 8, 0x100);
  auto long_image = XEXImage::Parse(long_length);
  REQUIRE(long_image);
  CHECK_FALSE(
      long_image->GetOptHeader<kernel::XEXOptU32Words>(kernel::kXEXHeaderAlternateTitleIDs));
  CHECK(long_image->GetAlternateTitleIDs().empty());
}

REX_TEST_CASE("XEX header and optional headers parse", "[base][xex]") {
  XEXSpec spec;
  spec.image = TestImage(0x1000);
  spec.alternate_title_ids = {0x11111111, 0x22222222};
  const auto file = BuildXEX(spec);
  auto image = XEXImage::Parse(file);
  REQUIRE(image);
  CHECK(image->GetOptHeaderValue(kernel::kXEXHeaderEntryPoint) == 0x82000100u);
  const auto* exec =
      image->GetOptHeader<kernel::XEXOptExecutionInfo>(kernel::kXEXHeaderExecutionInfo);
  REQUIRE(exec);
  CHECK(static_cast<u32>(exec->title_id) == 0x4D5307E6u);
  CHECK(image->GetAlternateTitleIDs() == std::vector<u32>{0x11111111, 0x22222222});
  CHECK_FALSE(image->GetOptHeaderValue(kernel::kXEXHeaderDefaultStackSize));
  CHECK(image->GetSecurity().load_address == 0x82000000u);
  REQUIRE(image->GetSecurity().pages.size() == 1);
  CHECK(image->GetSecurity().pages[0].type == kernel::kXEXSectionCode);
  CHECK(image->GetSecurity().pages[0].page_count == 1u);
  CHECK_FALSE(image->IsPatch());
}

REX_TEST_CASE("XEX image size follows the 4 KB page flag", "[base][xex]") {
  XEXSpec spec;
  spec.image = TestImage(0x1000);
  auto small = XEXImage::Parse(BuildXEX(spec));
  REQUIRE(small);
  CHECK(small->GetImageSize() == 0x1000u);
  spec.page_size_4kb = false;
  auto large = XEXImage::Parse(BuildXEX(spec));
  REQUIRE(large);
  CHECK(large->GetImageSize() == 0x10000u);
}

REX_TEST_CASE("XEX decodes every compression and key", "[base][xex]") {
  const auto expected = TestImage(0x1000);
  for (const auto compression :
       {kernel::kXEXCompressionNone, kernel::kXEXCompressionBasic, kernel::kXEXCompressionNormal}) {
    for (const bool encrypted : {false, true}) {
      for (const auto key : {filesystem::XEXKey::kRetail, filesystem::XEXKey::kDevKit,
                             filesystem::XEXKey::kRetailXEX1, filesystem::XEXKey::kDevKitXEX1}) {
        XEXSpec spec;
        spec.compression = compression;
        spec.encrypted = encrypted;
        spec.key = key;
        spec.image = expected;
        const auto file = BuildXEX(spec);
        auto image = XEXImage::Parse(file);
        REQUIRE(image);
        const auto decoded = DecodeAll(file, *image);
        CHECK(decoded == expected);
        if (encrypted) {
          CHECK(image->GetKey() == key);
        }
      }
    }
  }
}

REX_TEST_CASE("XEX rejects bad input", "[base][xex]") {
  XEXSpec spec;
  spec.image = TestImage(0x1000);
  auto file = BuildXEX(spec);

  auto bad_magic = file;
  bad_magic[3] = 'Z';
  CHECK_FALSE(XEXImage::Parse(bad_magic));

  CHECK_FALSE(XEXImage::Parse(std::span(file).first(0x20)));

  spec.compression = kernel::kXEXCompressionNormal;
  auto compressed = BuildXEX(spec);
  compressed[compressed.size() - 100] ^= 0xFF;
  auto image = XEXImage::Parse(compressed);
  REQUIRE(image);
  std::vector<u8> out(image->GetImageSize());
  const auto result = image->Decode(compressed, out);
  REQUIRE_FALSE(result);
  CHECK(result.error().category == ErrorCategory::kCrypto);
}

REX_TEST_CASE("XEX delta patch applies to header and image", "[base][xex]") {
  XEXSpec base_spec;
  base_spec.image = TestImage(0x1000);
  const auto base_file = BuildXEX(base_spec);
  auto base = XEXImage::Parse(base_file);
  REQUIRE(base);
  auto decoded = DecodeAll(base_file, *base);

  XEXSpec patch_spec;
  patch_spec.module_flags = kernel::kXEXModulePatchDelta;
  patch_spec.compression = kernel::kXEXCompressionDelta;
  patch_spec.patch_descriptor = test::BuildPatchDescriptor(*base);
  patch_spec.patch_body = test::BuildPatchBody();
  const auto patch_file = BuildXEX(patch_spec);
  auto patch = XEXImage::Parse(patch_file);
  REQUIRE(patch);
  REQUIRE(patch->IsPatch());

  auto patched = base->ApplyHeaderDelta(*patch);
  REQUIRE(patched);
  CHECK((*patched)->GetHeaderBytes().size() == base->GetHeaderBytes().size());
  REQUIRE((*patched)->ApplyImageDelta(*patch, decoded));
  CHECK(std::memcmp(decoded.data() + 0x800, decoded.data(), 0x10) == 0);
  for (size_t i = 0x10; i < 0x20; ++i) {
    CHECK(decoded[i] == 0);
  }
}

REX_TEST_CASE("XEX header delta patch runs every entry of its list", "[base][xex]") {
  XEXSpec base_spec;
  base_spec.image = TestImage(0x1000);
  const auto base_file = BuildXEX(base_spec);
  auto base = XEXImage::Parse(base_file);
  REQUIRE(base);
  const auto base_header = base->GetHeaderBytes();
  const u32 base_size = static_cast<u32>(base_header.size());

  // A copy that changes nothing, then a copy of the first 16 header bytes past the base header,
  // then the empty entry that ends the list.
  auto descriptor = test::BuildPatchDescriptor(*base);
  descriptor.resize(0x4C + 3 * 12, 0);
  test::PutBE32(descriptor, 0x0, static_cast<u32>(descriptor.size()));
  test::PutBE32(descriptor, 0x30, base_size + 0x10);
  test::PutBE32(descriptor, 0x4C + 12, 0);
  test::PutBE32(descriptor, 0x4C + 16, base_size);
  test::PutBE16(descriptor, 0x4C + 20, 0x10);
  test::PutBE16(descriptor, 0x4C + 22, 1);

  XEXSpec patch_spec;
  patch_spec.module_flags = kernel::kXEXModulePatchDelta;
  patch_spec.compression = kernel::kXEXCompressionDelta;
  patch_spec.patch_descriptor = descriptor;
  patch_spec.patch_body = test::BuildPatchBody();
  const auto patch_file = BuildXEX(patch_spec);
  auto patch = XEXImage::Parse(patch_file);
  REQUIRE(patch);
  REQUIRE(patch->IsPatch());

  auto patched = base->ApplyHeaderDelta(*patch);
  REQUIRE(patched);
  const auto header = (*patched)->GetHeaderBytes();
  REQUIRE(header.size() == base_size + 0x10);
  CHECK(std::memcmp(header.data() + base_size, base_header.data(), 0x10) == 0);
}

REX_TEST_CASE("XEX delta steps copy overlapping ranges intact", "[base][xex]") {
  const std::vector<u8> before = test::OverlapPattern();
  for (const test::OverlapCase& c : test::kOverlapCases) {
    CAPTURE(c.from, c.to, c.size);
    std::vector<u8> step(12, 0);
    test::PutBE32(step, 0, c.from);
    test::PutBE32(step, 4, c.to);
    test::PutBE16(step, 8, static_cast<u16>(c.size));
    test::PutBE16(step, 10, 1);
    std::vector<u8> image = before;
    REQUIRE(filesystem::detail::LZXApplyDelta(step, 0x8000, image) == 0);
    const bool same = image == test::OverlapExpected(before, c);
    CHECK(same);
  }
}

REX_TEST_CASE("XEX patch keeps header and image bytes that move over themselves", "[base][xex]") {
  for (const test::OverlapCase& c : test::kOverlapCases) {
    CAPTURE(c.from, c.to, c.size);
    XEXSpec base_spec;
    base_spec.image = test::OverlapPattern(0x7000);
    std::copy_n(TestImage(0x10).begin(), 4, base_spec.image.begin());
    // Import names make a header with room for every case and bytes that differ
    const std::vector<u8> name = test::OverlapPattern();
    base_spec.imports.push_back({std::string(name.begin(), name.end()), {}, 0});
    const auto base_file = BuildXEX(base_spec);
    auto base = XEXImage::Parse(base_file);
    REQUIRE(base);
    const std::vector<u8> image_before = DecodeAll(base_file, *base);
    const auto bytes = base->GetHeaderBytes();
    const std::vector<u8> header_before(bytes.begin(), bytes.end());
    const u32 header_size = static_cast<u32>(header_before.size());
    REQUIRE(header_size > c.from + 0x80 + c.size);

    // The kept header bytes land past the security info, or the result could not be parsed. Here
    // the step runs from the import names on, so the security info after them stays as it is.
    const u32 shift = 0x80;
    auto descriptor = test::BuildPatchDescriptor(*base);
    test::PutBE32(descriptor, 0x34, c.from + shift);
    test::PutBE32(descriptor, 0x38, c.size);
    test::PutBE32(descriptor, 0x3C, c.to + shift);
    test::PutBE32(descriptor, 0x40, c.from);
    test::PutBE32(descriptor, 0x44, c.size);
    test::PutBE32(descriptor, 0x48, c.to);

    XEXSpec patch_spec;
    patch_spec.module_flags = kernel::kXEXModulePatchDelta;
    patch_spec.compression = kernel::kXEXCompressionDelta;
    patch_spec.patch_descriptor = descriptor;
    patch_spec.patch_body = test::BuildPatchBody(0x6F00, 0x6F80);
    const auto patch_file = BuildXEX(patch_spec);
    auto patch = XEXImage::Parse(patch_file);
    REQUIRE(patch);

    auto patched = base->ApplyHeaderDelta(*patch);
    REQUIRE(patched);
    const auto header = (*patched)->GetHeaderBytes();
    REQUIRE(header.size() == header_size);
    const bool same_header =
        std::vector<u8>(header.begin(), header.end()) ==
        test::OverlapExpected(header_before, {c.from + shift, c.to + shift, c.size});
    CHECK(same_header);

    std::vector<u8> image = image_before;
    REQUIRE((*patched)->ApplyImageDelta(*patch, image));
    const std::vector<u8> expected = test::OverlapExpected(image_before, c);
    const bool same_image =
        std::equal(expected.begin(), expected.begin() + c.to + c.size, image.begin());
    CHECK(same_image);
  }
}

REX_TEST_CASE("XEX patch result is checked against the digests of the patched header",
              "[base][xex]") {
  XEXSpec base_spec;
  base_spec.image = TestImage(0x3000);
  base_spec.page_runs = {1, 2};
  auto base_file = BuildXEX(base_spec);
  // The patch copies 0x10 bytes to 0x1800 and clears 0x10 bytes. Its header delta keeps the header
  // of the base, so the digests of the result are put there.
  std::vector<u8> result = base_spec.image;
  std::copy_n(result.begin(), 0x10, result.begin() + 0x1800);
  std::fill_n(result.begin() + 0x10, 0x10, u8{0});
  PutImageDigests(base_file, result);
  auto base = XEXImage::Parse(base_file);
  REQUIRE(base);
  const std::vector<u8> decoded = DecodeAll(base_file, *base);

  const auto apply = [&](const std::vector<u8>& descriptor, u32 copy_to, u32 zero_at) {
    XEXSpec patch_spec;
    patch_spec.module_flags = kernel::kXEXModulePatchDelta;
    patch_spec.compression = kernel::kXEXCompressionDelta;
    patch_spec.patch_descriptor = descriptor;
    patch_spec.patch_body = test::BuildPatchBody(copy_to, zero_at);
    auto patch = XEXImage::Parse(BuildXEX(patch_spec));
    REQUIRE(patch);
    auto patched = base->ApplyHeaderDelta(*patch);
    REQUIRE(patched);
    // Room past the patched image, as when the base image is the larger one
    std::vector<u8> image = decoded;
    image.resize(0x4000);
    return (*patched)->ApplyImageDelta(*patch, image);
  };

  auto descriptor = test::BuildPatchDescriptor(*base);
  CHECK(apply(descriptor, 0x1800, 0x10));

  const auto second_run = apply(descriptor, 0x1810, 0x10);
  REQUIRE_FALSE(second_run);
  CHECK(second_run.error().category == ErrorCategory::kCrypto);
  CHECK(second_run.error().message.find("offset 0x1000, size 0x2000") != std::string::npos);

  const auto first_run = apply(descriptor, 0x1800, 0x20);
  REQUIRE_FALSE(first_run);
  CHECK(first_run.error().message.find("offset 0x0, size 0x1000") != std::string::npos);

  // A patch made for another base has only logged a warning since before the check
  descriptor[0xC] ^= 0xFF;
  CHECK(apply(descriptor, 0x1810, 0x10));
}

REX_TEST_CASE("XEX keeps the section digest of its security header", "[base]") {
  XEXSpec spec;
  spec.image = TestImage(0x1000);
  for (size_t i = 0; i < spec.section_digest.size(); ++i) {
    spec.section_digest[i] = static_cast<u8>(i + 1);
  }
  auto image = XEXImage::Parse(BuildXEX(spec));
  REQUIRE(image);
  CHECK(image->GetSecurity().section_digest == spec.section_digest);
}

REX_TEST_CASE("XEX header delta patch gives the section digest of the updated headers", "[base]") {
  XEXSpec base_spec;
  base_spec.image = TestImage(0x1000);
  base_spec.section_digest.fill(0xAA);
  const auto base_file = BuildXEX(base_spec);
  auto base = XEXImage::Parse(base_file);
  REQUIRE(base);
  const u32 digest_offset =
      (static_cast<u32>(base_file[0x10]) << 24 | static_cast<u32>(base_file[0x11]) << 16 |
       static_cast<u32>(base_file[0x12]) << 8 | static_cast<u32>(base_file[0x13])) +
      0x114;

  std::array<u8, 0x14> updated{};
  for (size_t i = 0; i < updated.size(); ++i) {
    updated[i] = static_cast<u8>(0x40 + i);
  }

  // One entry that writes the new digest over the old one through a stored stream, then the
  // empty entry that ends the list.
  const auto stream = test::LZXStoredStream(updated);
  auto descriptor = test::BuildPatchDescriptor(*base);
  descriptor.resize(0x4C + 12, 0);
  test::PutBE32(descriptor, 0x4C, 0);
  test::PutBE32(descriptor, 0x4C + 4, digest_offset);
  test::PutBE16(descriptor, 0x4C + 8, static_cast<u16>(updated.size()));
  test::PutBE16(descriptor, 0x4C + 10, static_cast<u16>(stream.size()));
  descriptor.insert(descriptor.end(), stream.begin(), stream.end());
  descriptor.resize(descriptor.size() + 12, 0);
  test::PutBE32(descriptor, 0x0, static_cast<u32>(descriptor.size()));

  XEXSpec patch_spec;
  patch_spec.module_flags = kernel::kXEXModulePatchDelta;
  patch_spec.compression = kernel::kXEXCompressionDelta;
  patch_spec.patch_descriptor = descriptor;
  patch_spec.patch_body = test::BuildPatchBody();
  auto patch = XEXImage::Parse(BuildXEX(patch_spec));
  REQUIRE(patch);
  REQUIRE(patch->IsPatch());

  auto patched = base->ApplyHeaderDelta(*patch);
  REQUIRE(patched);
  CHECK((*patched)->GetSecurity().section_digest == updated);
  CHECK(base->GetSecurity().section_digest == base_spec.section_digest);
}

REX_TEST_CASE("PE headers parse from a decoded image", "[base][xex]") {
  std::vector<u8> image(0x2000, 0);
  auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(image.data());
  dos->e_magic = IMAGE_DOS_SIGNATURE;
  dos->e_cblp = 0x90;
  dos->e_lfanew = 0x80;
  auto* nt = reinterpret_cast<IMAGE_NT_HEADERS32*>(image.data() + 0x80);
  nt->Signature = IMAGE_NT_SIGNATURE;
  nt->FileHeader.Machine = IMAGE_FILE_MACHINE_POWERPCBE;
  nt->FileHeader.NumberOfSections = 1;
  nt->FileHeader.TimeDateStamp = 0x5F000000;
  nt->FileHeader.SizeOfOptionalHeader = IMAGE_SIZEOF_NT_OPTIONAL_HEADER;
  nt->FileHeader.Characteristics = IMAGE_FILE_32BIT_MACHINE;
  nt->OptionalHeader.Magic = IMAGE_NT_OPTIONAL_HDR32_MAGIC;
  nt->OptionalHeader.Subsystem = IMAGE_SUBSYSTEM_XBOX;
  nt->OptionalHeader.SizeOfHeaders = 0x1000;
  nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION].VirtualAddress = 0x1000;
  nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION].Size = 0x40;
  auto* section = reinterpret_cast<IMAGE_SECTION_HEADER*>(image.data() + 0x80 + 24 +
                                                          IMAGE_SIZEOF_NT_OPTIONAL_HEADER);
  std::memcpy(section->Name, ".text\0\0\0", 8);
  section->VirtualAddress = 0x1000;
  section->Misc.VirtualSize = 0x200;
  section->Characteristics = filesystem::kPESectionMemoryExecute;

  auto info = filesystem::ParsePE(image);
  REQUIRE(info);
  CHECK(info->time_date_stamp == 0x5F000000u);
  CHECK(info->exception_directory_rva == 0x1000u);
  CHECK(info->exception_directory_size == 0x40u);
  REQUIRE(info->sections.size() == 1);
  CHECK(std::string(info->sections[0].name) == ".text");
  CHECK(info->sections[0].address == 0x1000u);
  CHECK(info->header_size == 0x1000u);

  nt->OptionalHeader.SizeOfHeaders = 0x4000;
  info = filesystem::ParsePE(image);
  REQUIRE(info);
  CHECK(info->header_size == 0x1000u);

  nt->OptionalHeader.SizeOfHeaders = 0;
  CHECK_FALSE(filesystem::ParsePE(image));
  nt->OptionalHeader.SizeOfHeaders = 0x80;
  CHECK_FALSE(filesystem::ParsePE(image));
  nt->OptionalHeader.SizeOfHeaders = 0x1000;

  nt->FileHeader.Machine = 0x14C;
  CHECK_FALSE(filesystem::ParsePE(image));
}

}  // namespace rex
