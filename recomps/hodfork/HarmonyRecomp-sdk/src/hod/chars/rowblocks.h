// OpenHoD: a character's 9 save rows in a block of its own (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4c.2
// "Rows", row T-recomp-fork-chars-unlimited-rows).
//
// The save model keeps 9 rows per character id 1-16 (rows.h kFields: c = id - 1). A run id past 16 (from 0x120 up,
// §4c.1) has no stock rows: it gets one block of 290 bytes in guest memory, laid out as the 9 rows of one id in
// kFields order (equip 60, play time 4, two counters 4 + 4, menu positions 15, the initialised flag 1, mastery 200,
// the slot-14 quantity 1, the colour 1), never moved while the run id lives.
//
// Every game function that reads or writes a row with an index derived from a character id is copy-ported
// (chars/wide_sites.py ROW_SITES): the address the stock code computed goes through RowEA, which turns it back into
// (id, field, offset in the row) and answers the block's address for an id that has one; any other address (ids 1-16,
// an id with no block) is the stock address. With official characters every port behaves as the original
// (src/hod/tests/test_chars_wide.cpp).
//
// The blocks are given by the table's owner (SetRowBlock: the roster, T-recomp-fork-chars-unlimited-table, which
// allocates them from the runtime's system heap at the build: table_build.h); rows.cpp reads and writes them as the stock rows (OHCR fill/keep).
// Header only, no SDK headers.
#pragma once

#include <atomic>
#include <cstdint>
#include <map>
#include <mutex>

#include "current.h"

namespace hod::chars {

inline constexpr uint32_t kSaveModel = kGameData + 4120;  // the save model (0x829345A0)
inline constexpr uint32_t kRowBlockBytes = 290;

// The 9 fields, as rows.h kFields, with their place inside a block.
enum RowField : uint8_t { kRowEquip, kRowPlay, kRowCnt1, kRowCnt2, kRowMenu, kRowInit, kRowMastery, kRowQty, kRowColour };
struct RowFieldAt {
  uint32_t model_off;  // id 1's field, off the save model
  uint32_t bytes;      // per id
  uint32_t block_off;  // inside a block
};
inline constexpr RowFieldAt kRowFieldAt[9] = {{0x0028, 60, 0},   {0x2478, 4, 60},    {0x24B8, 4, 64},
                                              {0x24F8, 4, 68},   {0x2538, 15, 72},   {0x2628, 1, 87},
                                              {0x2638, 200, 88}, {0x32B8, 1, 288},   {0x32C9, 1, 289}};
static_assert(kRowFieldAt[8].block_off + kRowFieldAt[8].bytes == kRowBlockBytes, "a block is 290 bytes");

namespace rowblock_detail {
inline std::mutex g_mu;
inline std::map<uint32_t, uint32_t> g_blocks;  // run id -> the block's guest address
inline std::atomic<uint32_t> g_count{0};       // how many blocks (a fast "none" for RowEA)
inline std::atomic<uint32_t> g_remaps{0};      // tests: how many accesses went to a block
inline std::atomic<uint32_t> g_calls{0};       // tests: how many accesses went through RowEA
}  // namespace rowblock_detail

// The block of run id `id` (0: none). Ids 1-16 never have one.
inline void SetRowBlock(uint32_t id, uint32_t guest) {
  using namespace rowblock_detail;
  if (id <= 16) return;
  std::lock_guard lock(g_mu);
  if (guest)
    g_blocks[id] = guest;
  else
    g_blocks.erase(id);
  g_count = uint32_t(g_blocks.size());
}
inline void ClearRowBlocks() {
  using namespace rowblock_detail;
  std::lock_guard lock(g_mu);
  g_blocks.clear();
  g_count = 0;
}
inline uint32_t RowBlock(uint32_t id) {
  using namespace rowblock_detail;
  if (id <= 16 || !g_count.load(std::memory_order_relaxed)) return 0;
  std::lock_guard lock(g_mu);
  const auto it = g_blocks.find(id);
  return it == g_blocks.end() ? 0 : it->second;
}
// Every (run id, block) now.
inline std::map<uint32_t, uint32_t> RowBlocks() {
  using namespace rowblock_detail;
  std::lock_guard lock(g_mu);
  return g_blocks;
}

// A row access's address as the stock code computed it (save model + field + c * bytes + offset in the row) -> where
// the row really is: the stock address for ids 1-16 and for an id with no block, else the block's.
inline uint32_t RowEA(uint8_t* base, uint32_t ea, RowField f) {
  (void)base;
  using namespace rowblock_detail;
  g_calls.fetch_add(1, std::memory_order_relaxed);
  const RowFieldAt& at = kRowFieldAt[f];
  const uint32_t d = ea - (kSaveModel + at.model_off);
  if (d < 16 * at.bytes) return ea;  // ids 1-16 (an address below the field wraps to a huge d: no id, below)
  const uint32_t c = d / at.bytes;
  if (c >= 0xFFFFFFFFu) return ea;
  const uint32_t blk = RowBlock(c + 1);
  if (!blk) return ea;
  g_remaps.fetch_add(1, std::memory_order_relaxed);
  return blk + at.block_off + d % at.bytes;
}

inline uint32_t RowRemaps() { return rowblock_detail::g_remaps.load(); }
inline uint32_t RowCalls() { return rowblock_detail::g_calls.load(); }
inline void ResetRowCounters() {
  rowblock_detail::g_remaps = 0;
  rowblock_detail::g_calls = 0;
}

}  // namespace hod::chars
