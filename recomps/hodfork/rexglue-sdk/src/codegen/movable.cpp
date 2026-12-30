#include "movable.h"

#include <algorithm>
#include <format>

#include <rex/memory.h>

#include "binary_view.h"

namespace rex::codegen {

namespace {

constexpr u32 kAddisOpcode = 15;
constexpr u32 kGranularity = 0x10000;
constexpr u32 kExportBaseOffset = 0x20; /**< The export table's word with image base >> 16. */

}  // namespace

bool IsOwnHighHalf(const BinaryView& binary, u32 immediate) {
  const u32 high = immediate & 0xFFFF;
  const u32 base = binary.GetBaseAddress();
  return high >= base >> 16 && high <= (base + binary.GetImageSize() + 0x8000) >> 16;
}

std::optional<std::vector<u32>> FindMovingHalves(const BinaryView& binary, std::string& error) {
  const u32 base = binary.GetBaseAddress();
  if (base % kGranularity) {
    error = std::format("the image base 0x{:08X} isn't a multiple of 0x10000", base);
    return std::nullopt;
  }
  std::vector<u32> halves;
  for (const SectionView& section : binary.GetSections()) {
    if (section.name == ".reloc" || section.name == ".XBLD") {
      continue;
    }
    for (u32 at = 0; at + 4 <= section.size; at += 4) {
      const u32 address = section.base_address + at;
      const u32 word = memory::load_and_swap<u32>(section.data + at);
      if (section.executable) {
        if (word >> 26 == kAddisOpcode && IsOwnHighHalf(binary, word)) {
          halves.push_back(address - base + 2);
        }
      } else if (word - base < binary.GetImageSize() && !binary.IsForeign(address)) {
        halves.push_back(address - base);
      }
    }
  }
  if (const u32 exports = binary.GetExportTableAddress()) {
    const u8* word = binary.Translate(exports + kExportBaseOffset);
    if (!word || memory::load_and_swap<u32>(word) != base >> 16) {
      error = std::format("the export table at 0x{:08X} doesn't name the image base", exports);
      return std::nullopt;
    }
    halves.push_back(exports + kExportBaseOffset - base + 2);
  }
  std::ranges::sort(halves);
  halves.erase(std::ranges::unique(halves).begin(), halves.end());
  return halves;
}

}  // namespace rex::codegen
