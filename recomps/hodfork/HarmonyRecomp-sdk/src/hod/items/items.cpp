// OpenHoD: the item-id codec (items.h).
#include "items.h"

namespace hod::items {

Decoded Decode(const uint32_t table[17], uint32_t id) {
  if (IsExt(id)) {
    const uint32_t t = ExtType(id);
    return {t, (table[t + 1] - table[t]) + ExtOffset(id), true};
  }
  if (id == 0) return {0, 0xFFFFFFFFu, false};  // sub_823C8BE8: id 0 -> -1 (the walks give type 0)
  for (uint32_t k = 0; k < kTypeCount; ++k) {
    if (id < table[k + 1]) return {k, id - table[k], false};
  }
  return {0, 0, false};  // past T[16]: the walk runs out (type 0) and sub_823C8BE8 returns 0
}

bool IdOf(const uint32_t table[17], uint32_t type, uint32_t index, uint32_t* id) {
  if (type >= kTypeCount) return false;
  const uint32_t range = table[type + 1] - table[type];
  if (index < range) {
    *id = table[type] + index;
    return true;
  }
  if (type < kExtFirstType || type > kExtLastType) return false;
  const uint32_t off = index - range;
  if (off > kExtMask) return false;
  *id = kExtBase + (type << kExtShift) + off;
  return true;
}

uint64_t BuildId(const uint32_t table[17], uint64_t base_word, uint64_t index) {
  const uint64_t stock = base_word + index;  // the game's add, bit for bit
  if ((base_word >> 32) != 0 || (index >> 32) != 0) return stock;
  for (uint32_t t = kExtFirstType; t <= kExtLastType; ++t) {
    if (table[t] != static_cast<uint32_t>(base_word)) continue;
    const uint32_t range = table[t + 1] - table[t];
    uint32_t id;
    if (index >= range && IdOf(table, t, static_cast<uint32_t>(index), &id)) return id;
    return stock;
  }
  return stock;
}

uint64_t IndexIn(const uint32_t table[17], uint64_t id, uint32_t kbase) {
  const uint64_t stock = id - kbase;  // the game's add of -base, bit for bit
  if ((id >> 32) != 0 || !IsExt(static_cast<uint32_t>(id))) return stock;
  const uint32_t t = ExtType(static_cast<uint32_t>(id));
  if (table[t] != kbase) return stock;
  return Decode(table, static_cast<uint32_t>(id)).index;
}

uint64_t NextInKind(const uint32_t table[17], uint64_t id) {
  const uint64_t next = id + 1;
  if ((id >> 32) != 0 || IsExt(static_cast<uint32_t>(id))) return next;
  for (uint32_t t = kExtFirstType; t <= kExtLastType; ++t) {
    if (next != table[t + 1] || id < table[t]) continue;
    uint32_t ext;
    if (IdOf(table, t, table[t + 1] - table[t], &ext)) return ext;
  }
  return next;
}

}  // namespace hod::items
