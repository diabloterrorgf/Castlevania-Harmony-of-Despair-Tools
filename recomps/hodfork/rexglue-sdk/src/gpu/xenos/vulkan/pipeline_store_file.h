/**
 * @file        gpu/xenos/vulkan/pipeline_store_file.h
 * @brief       The file a VkPipelineCache is kept in between starts (OpenHoD fork): a header that
 *              names the build, card and driver that wrote it, then the driver's data. No Vulkan
 *              calls. The driver checks its own header too, but some crash on foreign data.
 */

#pragma once

#include <array>
#include <cstring>
#include <span>
#include <string_view>
#include <type_traits>
#include <vector>

#include <rex/hash.h>
#include <rex/types.h>

namespace rex::gpu::vulkan::pipeline_store_file {

/** Who wrote a file; every field has to match for its data to be used. */
struct Key {
  u64 build = 0; /**< BuildHash of the SDK build identity. */
  u32 vendor_id = 0;
  u32 device_id = 0;
  u32 driver_version = 0;
  std::array<u8, 16> cache_uuid{}; /**< VkPhysicalDeviceProperties::pipelineCacheUUID. */
};

inline u64 BuildHash(std::string_view identity) {
  return HashXXH3(
      std::span<const u8>(reinterpret_cast<const u8*>(identity.data()), identity.size()));
}

struct Header {
  u32 magic;
  u32 version;
  u64 build;
  u32 vendor_id;
  u32 device_id;
  u32 driver_version;
  u32 reserved;
  std::array<u8, 16> cache_uuid;
  u64 data_size;
  u64 data_hash;
};
static_assert(sizeof(Header) == 64 && std::has_unique_object_representations_v<Header>);

inline constexpr u32 kMagic = 0x5356484F;  // "OHVS" little-endian
inline constexpr u32 kVersion = 1;

enum class ParseResult : u8 {
  kOk,
  kNotAStore,
  kOtherBuild,
  kOtherDevice,
  kOtherDriver,
  kDamaged,
};

inline const char* Describe(ParseResult result) {
  switch (result) {
    case ParseResult::kOk:
      return "usable";
    case ParseResult::kNotAStore:
      return "not a pipeline store of this version";
    case ParseResult::kOtherBuild:
      return "written by another build";
    case ParseResult::kOtherDevice:
      return "the graphics card changed";
    case ParseResult::kOtherDriver:
      return "the graphics driver changed";
    case ParseResult::kDamaged:
      return "cut or damaged";
  }
  return "unknown";
}

inline std::vector<u8> Make(const Key& key, std::span<const u8> data) {
  Header header = {};
  header.magic = kMagic;
  header.version = kVersion;
  header.build = key.build;
  header.vendor_id = key.vendor_id;
  header.device_id = key.device_id;
  header.driver_version = key.driver_version;
  header.cache_uuid = key.cache_uuid;
  header.data_size = data.size();
  header.data_hash = HashXXH3(data);
  std::vector<u8> file(sizeof(header) + data.size());
  std::memcpy(file.data(), &header, sizeof(header));
  if (!data.empty()) {
    std::memcpy(file.data() + sizeof(header), data.data(), data.size());
  }
  return file;
}

/** @param data_out The driver's data inside `file`, set only for kOk. */
inline ParseResult Parse(std::span<const u8> file, const Key& key, std::span<const u8>& data_out) {
  Header header;
  if (file.size() < sizeof(header)) {
    return ParseResult::kNotAStore;
  }
  std::memcpy(&header, file.data(), sizeof(header));
  if (header.magic != kMagic || header.version != kVersion) {
    return ParseResult::kNotAStore;
  }
  if (header.build != key.build) {
    return ParseResult::kOtherBuild;
  }
  if (header.vendor_id != key.vendor_id || header.device_id != key.device_id) {
    return ParseResult::kOtherDevice;
  }
  if (header.driver_version != key.driver_version || header.cache_uuid != key.cache_uuid) {
    return ParseResult::kOtherDriver;
  }
  const std::span<const u8> data = file.subspan(sizeof(header));
  if (header.data_size != data.size() || header.data_hash != HashXXH3(data)) {
    return ParseResult::kDamaged;
  }
  data_out = data;
  return ParseResult::kOk;
}

}  // namespace rex::gpu::vulkan::pipeline_store_file
