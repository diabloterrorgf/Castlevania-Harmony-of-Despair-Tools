// openhod: guest memory, the game's handles and the running stage for levelrules (levelrules.h). Header-only, no
// runtime includes: the tests (src/hod/tests/test_levelrules.cpp) run it on a fake guest memory.
#pragma once

#include "../guestaddr.h"

#include <cstdint>
#include <cstring>

namespace hod::levelrules::mem {

inline uint32_t L32(uint8_t* b, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a))); }
inline uint16_t L16(uint8_t* b, uint32_t a) { return __builtin_bswap16(*reinterpret_cast<volatile uint16_t*>(::hod::GuestAt(b, a))); }
inline uint8_t L8(uint8_t* b, uint32_t a) { return *reinterpret_cast<volatile uint8_t*>(::hod::GuestAt(b, a)); }
inline float LF(uint8_t* b, uint32_t a) {
  const uint32_t v = L32(b, a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
inline void S32(uint8_t* b, uint32_t a, uint32_t v) { *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)) = __builtin_bswap32(v); }
inline void S8(uint8_t* b, uint32_t a, uint8_t v) { *reinterpret_cast<volatile uint8_t*>(::hod::GuestAt(b, a)) = v; }
// a guest pointer worth following (the game's null and low addresses are not)
inline bool Ptr(uint32_t a) { return a >= 0x10000; }

constexpr uint32_t kEntityManager = 0x8291D9F0;  // (handle table +0xAC .. +0xB0: 16-byte entries {handle, object})
// handle -> live object (0: stale or none), as the game resolves it
inline uint32_t EntityOf(uint8_t* b, uint32_t handle) {
  const uint32_t m = L32(b, kEntityManager);
  if (!Ptr(m) || !handle) return 0;
  const uint32_t table = L32(b, m + 0xAC), end = L32(b, m + 0xB0), off = (handle & 0xFFFF) << 4;
  if (!Ptr(table) || end < table || end - table > 65536 * 16 || end - table < 16 || off > end - table - 16) return 0;
  return L32(b, table + off) == handle ? L32(b, table + off + 4) : 0;
}

constexpr uint32_t kStageList = 0x8291D9C8;    // (the stage list manager: +12 the index into its list +0xCC/+0xD0)
constexpr uint32_t kGameData = 0x82933588;     // (+4036 the difficulty, 0 Normal 1 Hard; +0xFB8 the mode, 2 Survival)
inline int Difficulty(uint8_t* b) { return L8(b, kGameData + 4036); }
inline bool Survival(uint8_t* b) { return L32(b, kGameData + 0xFB8) == 2; }
// the running stage's chapter number (the stage list's running entry +0); false between stages
inline bool StageChapter(uint8_t* b, uint32_t* out) {
  const uint32_t mgr = L32(b, kStageList);
  if (!Ptr(mgr)) return false;
  const uint32_t idx = L32(b, mgr + 12), lo = L32(b, mgr + 0xCC), hi = L32(b, mgr + 0xD0);
  if (!Ptr(lo) || hi < lo || idx >= (hi - lo) / 4) return false;
  const uint32_t e = L32(b, lo + 4 * idx);
  if (!Ptr(e)) return false;
  *out = L32(b, e);
  return true;
}
// An enemy placement's x / y as the spawn sub_8224C478 gets them (r4 / r5), from the stage file's record words (the
// rows' x and y: boss_rules, boss_rooms bind): x >> 1 signed, y's low 14 bits sign-extended
inline int32_t PlacementX(uint32_t x) { return static_cast<int16_t>(static_cast<uint16_t>(x)) >> 1; }
inline int32_t PlacementY(uint32_t y) {
  uint32_t v = y & 0x3FFF;
  if (y & 0x2000) v |= 0xC000;
  return static_cast<int16_t>(static_cast<uint16_t>(v));
}
// The same placement in a row of a kind file (boss_rules, enemy_paths, boss_rooms): the record's words, which go on past
// its 16 bits for a level over 512 cells a side (HoD Tools OPENHOD_WIDE_PLACEMENTS.md §2, hodlib/stage.py x_px / y_px):
// an x past 16383 has 0x20000 added to its px << 1 | facing; a y past 8191 has px & 0x1FFF in bits 0-12, the solo / co-op bits where they always
// are, and px >> 13 from bit 16. A word within 16 bits means what it means in the record.
constexpr uint32_t kRowXMax = 0x3FFFF, kRowYMax = 0x7FFFF;
inline int32_t RowX(uint32_t x) { return x >> 16 ? static_cast<int32_t>((x >> 1) & 0xFFFF) : PlacementX(x); }
inline int32_t RowY(uint32_t y) {
  return y >> 16 ? static_cast<int32_t>((y & 0x1FFF) | (y >> 16) << 13) : PlacementY(y);
}
// A gimmick's x or y in a row: plain pixels, a negative one as its 16 bits, one past 32767 with 0x10000 added
constexpr uint32_t kRowGimmickMax = 0x1FFFF;
inline int32_t RowGimmick(uint32_t v) {
  return v >> 16 ? static_cast<int32_t>(v & 0xFFFF) : static_cast<int16_t>(static_cast<uint16_t>(v));
}

constexpr uint32_t kStageMgr = 0x8291D918;   // (+0x10 the map header: +4 width, +6 height in cells; +0x14 the cells)
// The room at a point: the map cell's high byte (as sub_823C3150 reads it; the room byte room_changed reports);
// -1 off the map or no stage
inline int RoomAt(uint8_t* b, float x, float y) {
  const uint32_t s = L32(b, kStageMgr);
  if (!Ptr(s) || !(x >= 0) || !(y >= 0) || x > 1e6f || y > 1e6f) return -1;
  const uint32_t hdr = L32(b, s + 0x10), l1 = L32(b, s + 0x14);
  if (!Ptr(hdr) || !Ptr(l1)) return -1;
  const uint32_t w = L16(b, hdr + 4), h = L16(b, hdr + 6), cx = static_cast<uint32_t>(x / 16), cy = static_cast<uint32_t>(y / 16);
  if (cx >= w || cy >= h) return -1;
  return L8(b, l1 + 2 * (cy * w + cx));
}

// Where an enemy stands: its position floats +88/+92, or its spawn point +80/+84 while both are still 0. The spawn
// leaves them 0; the enemy's first update (sub_82240CB0 > sub_82243508) copies the spawn point into them, and an
// enemy held frozen from its spawn gets there later. (Both 0 = not placed yet, as bosscopy.cpp copy_parked; a class
// with its own update needs no flag of the base's this way.) B-fork-rule-playernear-unset-pos
inline void EnemyPoint(uint8_t* b, uint32_t o, float* x, float* y) {
  *x = LF(b, o + 88), *y = LF(b, o + 92);
  if (*x == 0.0f && *y == 0.0f) *x = LF(b, o + 80), *y = LF(b, o + 84);
}

// An enemy is beaten: dying (+466) or defeated (+467). The Bone Pillar's placement is a controller of its skulls, enemies
// of their own; with the last one gone its update (sub_82329310) only sets +62504, and it stays (B-fork-pillar-never-beaten)
constexpr uint32_t kPillarVt = 0x821E4450, kPillarGone = 62504;
inline bool EnemyBeaten(uint8_t* b, uint32_t o) {
  return L8(b, o + 466) || L8(b, o + 467) || (L32(b, o) == kPillarVt && L8(b, o + kPillarGone));
}

// the running stage's name (the stage list's running entry +0x10), "" between stages
inline void StageName(uint8_t* b, char* out, size_t n) {
  out[0] = 0;
  const uint32_t mgr = L32(b, kStageList);
  if (!Ptr(mgr)) return;
  const uint32_t idx = L32(b, mgr + 12), lo = L32(b, mgr + 0xCC), hi = L32(b, mgr + 0xD0);
  if (!Ptr(lo) || hi < lo || idx >= (hi - lo) / 4) return;
  const uint32_t e = L32(b, lo + 4 * idx), s = Ptr(e) ? L32(b, e + 0x10) : 0;
  size_t i = 0;
  for (; Ptr(s) && i + 1 < n && L8(b, s + static_cast<uint32_t>(i)); i++) out[i] = static_cast<char>(L8(b, s + static_cast<uint32_t>(i)));
  out[i] = 0;
}

}  // namespace hod::levelrules::mem
