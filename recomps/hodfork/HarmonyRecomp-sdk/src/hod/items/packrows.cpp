// OpenHoD: the rows of dark magic, spirits and beasts in the packages' tables (packrows.h).
#include "packrows.h"

#include "../ports/port_common.h"

namespace hod::items::packrows {
namespace {

using port::L32;

// The base table's data, 0 while there is none.
uint32_t BaseData(uint8_t* base, uint32_t manager) {
  const uint32_t m = L32(base, manager);
  const uint32_t file = m ? L32(base, m + 4) : 0;
  return file && L32(base, kReady) ? L32(base, file + 16) : 0;
}

struct Entries {
  uint32_t at = 0, end = 0;
};
Entries PackageTables(uint8_t* base, uint32_t manager) {
  const uint32_t m = L32(base, manager);
  if (!m || !L32(base, kReady)) return {};
  return {L32(base, m + 16), L32(base, m + 20)};
}

// The first package table that covers `index` (its entry), or 0.
uint32_t EntryOf(uint8_t* base, uint32_t manager, uint32_t index) {
  const Entries e = PackageTables(base, manager);
  for (uint32_t at = e.at; at != e.end; at += kEntryBytes)
    if (L32(base, at + 44) && L32(base, at + 32) <= index && index <= L32(base, at + 36)) return at;
  return 0;
}

}  // namespace

uint32_t Row(uint8_t* base, uint32_t manager, uint32_t index) {
  const uint32_t data = BaseData(base, manager);
  if (data && index < L32(base, data + 8)) return data + index * kRowBytes + kRowsAt;
  const uint32_t entry = EntryOf(base, manager, index);
  const uint32_t rows = entry ? L32(base, L32(base, entry + 44) + 16) : 0;
  return rows ? rows + (index - L32(base, entry + 32)) * kRowBytes + kRowsAt : 0;
}

uint32_t Count(uint8_t* base, uint32_t manager) {
  const uint32_t data = BaseData(base, manager);
  uint32_t count = data ? L32(base, data + 8) : 0;
  const Entries e = PackageTables(base, manager);
  for (uint32_t at = e.at; at != e.end; at += kEntryBytes)
    if (L32(base, at + 44) && L32(base, at + 40) > count) count = L32(base, at + 40);
  return count;
}

int32_t Package(uint8_t* base, uint32_t manager, uint32_t index) {
  const uint32_t data = BaseData(base, manager);
  if (!data || index < L32(base, data + 8)) return 0;
  const uint32_t entry = EntryOf(base, manager, index);
  return entry ? static_cast<int32_t>(L32(base, entry)) : -1;
}

}  // namespace hod::items::packrows
