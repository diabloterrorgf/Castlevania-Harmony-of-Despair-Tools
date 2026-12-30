// openhod: placements anywhere in a level (T-recomp-fork-nolimit-level-size, B-fork-placement-range; HoD Tools
// docs/research/OPENHOD_WIDE_PLACEMENTS.md). The stage file keeps an enemy's y in 14 bits and an x in 16 with the facing
// in bit 0, so a placement below y 8191 or right of x 16383 stood elsewhere. A level over 512 cells a side carries a
// second table at the end of the same file, with 32-bit positions by record; everything else of a placement stays in
// the old record. Header-only: the tests run it on a fake guest memory.
//
// Stage file header: +0x28 'WPL1', +0x2C the table's offset (both 0 without one). The table, big-endian:
//   'WPL1', u32 bytes of it all, u32 players, pools, enemies, gimmicks,
//   players s32 x, y; pools s32 x1, y1, x2, y2; enemies s32 x, y; gimmicks s32 x, y     (pixels)
// The gimmicks' count is the table's alone (the file has none: the loader walks them by size), so the loader's walk asks
// by number and a record past the count keeps its own position.
#pragma once

#include <atomic>
#include <cstdint>

#include "../levelrules/lr_mem.h"

namespace hod::wideplace {

constexpr uint32_t kMagic = 0x57504C31;  // 'WPL1'
constexpr uint32_t kHeadMagic = 0x28, kHeadOffset = 0x2C, kTableHead = 24;

enum class Why { kNone, kOk, kOffset, kMagic, kCounts, kSize };
inline const char* Text(Why w) {
  switch (w) {
    case Why::kOffset: return "its offset is not behind the old list";
    case Why::kMagic: return "it is of another format";
    case Why::kCounts: return "its counts are not the old list's";
    case Why::kSize: return "its size is not what its counts give";
    default: return "";
  }
}

struct Table {
  uint32_t players = 0, pools = 0, enemies = 0, gimmicks = 0;  // (guest addresses of the four lists)
  uint32_t n_players = 0, n_pools = 0, n_enemies = 0, n_gimmicks = 0;
  bool on = false;
  Why why = Why::kNone;

  // the value `field` (0 x, 1 y; a pool: x1, y1, x2, y2) of record i, or the old record's own, as the game reads it
  int32_t Player(uint8_t* b, uint32_t i, uint32_t field, int32_t old) const { return At(b, players, n_players, 8, i, field, old); }
  int32_t Pool(uint8_t* b, uint32_t i, uint32_t field, int32_t old) const { return At(b, pools, n_pools, 16, i, field, old); }
  int32_t Enemy(uint8_t* b, uint32_t i, uint32_t field, int32_t old) const { return At(b, enemies, n_enemies, 8, i, field, old); }
  int32_t Gimmick(uint8_t* b, uint32_t i, uint32_t field, int32_t old) const { return At(b, gimmicks, n_gimmicks, 8, i, field, old); }

 private:
  int32_t At(uint8_t* b, uint32_t list, uint32_t n, uint32_t bytes, uint32_t i, uint32_t field, int32_t old) const {
    return on && i < n ? static_cast<int32_t>(levelrules::mem::L32(b, list + i * bytes + field * 4)) : old;
  }
};

// The table of the stage file at `set` (off without one, or with one that does not fit the file's old list)
inline Table TableOf(uint8_t* b, uint32_t set) {
  using levelrules::mem::L16;
  using levelrules::mem::L32;
  Table t;
  if (!levelrules::mem::Ptr(set) || L32(b, set + kHeadMagic) != kMagic) return t;
  const uint32_t off = L32(b, set + kHeadOffset);
  const uint64_t end = uint64_t(L32(b, set + 0x10)) + L32(b, set + 0x14);  // (the gimmicks' end: the old list's)
  if (off % 4 || off < end || off < 0x40 || off >= 0x10000000) return t.why = Why::kOffset, t;
  const uint32_t at = set + off;
  if (L32(b, at) != kMagic) return t.why = Why::kMagic, t;
  t.n_players = L32(b, at + 8), t.n_pools = L32(b, at + 12), t.n_enemies = L32(b, at + 16), t.n_gimmicks = L32(b, at + 20);
  if (t.n_players != L16(b, set + 24) || t.n_pools != L16(b, set + 26) || t.n_enemies != L16(b, set + 28))
    return t.why = Why::kCounts, t;
  if (kTableHead + 8ull * t.n_players + 16ull * t.n_pools + 8ull * t.n_enemies + 8ull * t.n_gimmicks != L32(b, at + 4))
    return t.why = Why::kSize, t;
  t.players = at + kTableHead;
  t.pools = t.players + 8 * t.n_players;
  t.enemies = t.pools + 16 * t.n_pools;
  t.gimmicks = t.enemies + 8 * t.n_enemies;
  t.on = true, t.why = Why::kOk;
  return t;
}

// The loader's walk (sub_82594D80, copy-port wp_stage_load.inc): the table, and the number of the gimmick record it is at
struct Load {
  Table t;
  uint32_t gimmick = ~0u;
  void Begin(uint8_t* b, uint32_t set) { t = TableOf(b, set), gimmick = ~0u; }
  void NextGimmick() { ++gimmick; }
};

// A player start (sub_8245C990, sub_82378650): the record both find by seat % count
struct Start {
  Table t;
  uint32_t i = 0;
  void Find(uint8_t* b, uint32_t set, uint32_t index) { t = TableOf(b, set), i = index; }
  int32_t X(uint8_t* b, int32_t old) const { return t.Player(b, i, 0, old); }
  int32_t Y(uint8_t* b, int32_t old) const { return t.Player(b, i, 1, old); }
};

// The running stage has a table. Set at every stage's load, before any of its gimmicks is made.
inline std::atomic<bool> g_wide{false};
// A magnet hook's or a moving floor's point, kept by the game as 16-bit halves: signed as ever, but unsigned in a wide
// stage (to x / y 65535, the game's u16 stage size; the builder lets no point of such a level be left of or above it)
inline int32_t Point(uint32_t half) {
  return g_wide.load(std::memory_order_relaxed) ? static_cast<int32_t>(half & 0xFFFF)
                                                : static_cast<int16_t>(static_cast<uint16_t>(half));
}

}  // namespace hod::wideplace
