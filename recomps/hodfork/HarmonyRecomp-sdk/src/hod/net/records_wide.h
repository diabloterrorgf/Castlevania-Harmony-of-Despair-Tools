// openhod: values of the player records wider than the game's fields. The first two (T-recomp-fork-records-soul-wide and
// T-recomp-fork-padm-wide-spot, online protocol 14) live in bits of the game's own records that the game never
// uses, so a record keeps its size (several callers allocate it themselves) and one whose values fit the game's fields
// is byte for byte the game's.
//
//   PAMA (type 0): the guardian soul's index, u8 at +72 (255 = none; the game cuts player+2696 with stb). An index of
//     255 or more is kept at +32 as (index + 1) << 1, above the one flag bit the game has there, with 255 at +72.
//   PADM (type 2): the hit effect's and the number's points, four whole-pixel s16 at +12, +14, +16, +18 (the game cuts
//     the f32 of player+2892, +2896, +2912, +2916). The rest of each, (value - its s16) >> 16, is an s13: the first
//     three in the low bits of the word at +28 (which the game neither writes nor reads; 10 bits each) and, for their
//     top 3 bits and all of the fourth, in the low 22 bits of the flag word at +24 (the game has bits 23-31 there).
//     So each is a 29-bit number: -268,435,456 to 268,402,687 px, past what the s32 tenths of every other position on
//     the wire reach (netpos.h, +-214,748,364 px).
//
// The others (B-fork-online-hp-over-655, online protocol 26) have no room in the record, so they are kept beside it, by its
// guest address (Side), from the writer to the send and from the parser through the queue to the replay:
//   PAMA: the player's most HP and MP, base and bonus (the game sends neither: a copy has what this PC works out itself).
//   PADM: the damage (+8) and the HP the one who hit gets back (+10); PARC: the healing's HP and MP (+12, +14); PAUI: the
//     same (+4, +6). The game cuts all six to s16; its own values are s32, and so are these. Kept only when one doesn't fit.
// An address used again is no matter: the writer, the parser and the queue's copy each set or drop what is beside their record, and an
// amount counts only while it agrees with the record's own s16.
//
// Writers: the hook of sub_82461F50 (ports_records.cpp) after the game's own. Readers: the port of the replay
// sub_824626F0 (items/gen_items_walks.py) the queue sub_824638F8 (ports_records.cpp) and the record sender and parser (ports_player.cpp).
#pragma once

#include <cmath>
#include <cstdint>
#include <mutex>
#include <unordered_map>

#include "history.h"

namespace hod::net::wide {

// ---- the guardian soul of a PAMA record
inline constexpr uint32_t kSoulNone = 0xFFFFFFFFu;     // (player+2696 is -1 without one)
inline constexpr uint32_t kSoulMax = 0x7FFFFFFEu;      // the highest index the 31 bits hold
inline constexpr uint32_t kPamaFlag = 32, kPamaSoul = 72;

inline uint32_t Soul(uint8_t* base, uint32_t rec) {
  const uint32_t high = guest::L32(base, rec + kPamaFlag) >> 1;
  if (high != 0) return high - 1;
  const uint8_t low = guest::L8(base, rec + kPamaSoul);
  return low == 255 ? kSoulNone : low;
}
inline void SetSoul(uint8_t* base, uint32_t rec, uint32_t soul) {
  const uint32_t flag = guest::L32(base, rec + kPamaFlag) & 1u;
  const bool wide = soul >= 255 && soul <= kSoulMax;
  guest::S32(base, rec + kPamaFlag, flag | (wide ? (soul + 1) << 1 : 0u));
  guest::S8(base, rec + kPamaSoul, soul < 255 ? static_cast<uint8_t>(soul) : 255);
}

// ---- the four coordinates of a PADM record (i = 0-3: effect x, effect y, number x, number y)
inline constexpr uint32_t kPadmSpot = 12, kPadmFlags = 24, kPadmSpare = 28;
inline constexpr int32_t kSpotMin = -4096 * 65536, kSpotMax = 4095 * 65536 + 32767;

inline int32_t Spot(uint8_t* base, uint32_t rec, int i) {
  const int32_t low = static_cast<int16_t>(guest::L16(base, rec + kPadmSpot + 2 * i));
  const uint32_t flags = guest::L32(base, rec + kPadmFlags), spare = guest::L32(base, rec + kPadmSpare);
  const uint32_t u = i < 3 ? (spare >> (10 * i) & 0x3FFu) | (flags >> (3 * i) & 7u) << 10 : flags >> 9 & 0x1FFFu;
  const int32_t high = static_cast<int32_t>(u << 19) >> 19;  // (s13)
  return low + high * 65536;
}
inline void SetSpot(uint8_t* base, uint32_t rec, int i, int32_t v) {
  v = v < kSpotMin ? kSpotMin : v > kSpotMax ? kSpotMax : v;
  const int32_t low = static_cast<int16_t>(static_cast<uint16_t>(v));
  const uint32_t u = static_cast<uint32_t>((v - low) / 65536) & 0x1FFFu;
  uint32_t flags = guest::L32(base, rec + kPadmFlags), spare = guest::L32(base, rec + kPadmSpare);
  if (i < 3) {
    spare = (spare & ~(0x3FFu << (10 * i))) | (u & 0x3FFu) << (10 * i);
    flags = (flags & ~(7u << (3 * i))) | (u >> 10) << (3 * i);
  } else {
    flags = (flags & ~(0x1FFFu << 9)) | u << 9;
  }
  guest::S16(base, rec + kPadmSpot + 2 * i, static_cast<uint16_t>(low));
  guest::S32(base, rec + kPadmFlags, flags);
  guest::S32(base, rec + kPadmSpare, spare);
}

// ---- beside a record
struct Most {
  float hp = 0.f, mp = 0.f, hp_bonus = 0.f, mp_bonus = 0.f;  // the player's stats +16, +20, +28, +32
};
struct Side {
  bool has_most = false, has_amounts = false;
  Most most;                  // PAMA
  int32_t amount[2] = {0, 0};  // PADM, PARC, PAUI
};
namespace side_detail {
inline std::mutex g_mu;
inline std::unordered_map<uint32_t, Side> g_by_record;
}  // namespace side_detail
inline void SetSide(uint32_t rec, const Side& s) {
  std::lock_guard lock(side_detail::g_mu);
  if (s.has_most || s.has_amounts) side_detail::g_by_record[rec] = s;
  else side_detail::g_by_record.erase(rec);
}
inline bool GetSide(uint32_t rec, Side* out) {
  std::lock_guard lock(side_detail::g_mu);
  const auto it = side_detail::g_by_record.find(rec);
  if (it == side_detail::g_by_record.end()) return false;
  *out = it->second;
  return true;
}
inline void DropSide(uint32_t rec) { SetSide(rec, {}); }
// `to` is a copy of the record `from` now (at an address another record may have had).
inline void CopySide(uint32_t from, uint32_t to) {
  Side s;
  GetSide(from, &s);
  SetSide(to, s);
}
inline void ClearSides() {
  std::lock_guard lock(side_detail::g_mu);
  side_detail::g_by_record.clear();
}

// The two amounts of a PADM, PARC or PAUI record; `at` is the first one's s16 (the second follows it).
inline constexpr uint32_t kPadmAmounts = 8, kParcAmounts = 12, kPauiAmounts = 4;
inline constexpr uint32_t AmountsAt(uint32_t type) { return type == 2 ? kPadmAmounts : type == 4 ? kParcAmounts : kPauiAmounts; }
inline int32_t Amount(uint8_t* base, uint32_t rec, uint32_t at, int i) {
  const int16_t cut = static_cast<int16_t>(guest::L16(base, rec + at + 2 * i));
  Side s;
  if (!GetSide(rec, &s) || !s.has_amounts || static_cast<int16_t>(s.amount[i]) != cut) return cut;
  return s.amount[i];
}
inline void SetAmounts(uint32_t rec, int32_t a, int32_t b) {
  Side s;
  s.has_amounts = a != static_cast<int16_t>(a) || b != static_cast<int16_t>(b);
  s.amount[0] = a, s.amount[1] = b;
  SetSide(rec, s);
}

// The most HP and MP of a player object (its ctrl's stats). False: it has none, or no most HP.
inline constexpr uint32_t kCtrlAt = 2340, kStatsAt = 88, kMostAt[4] = {16, 20, 28, 32};
inline uint32_t StatsOf(uint8_t* base, uint32_t player) {
  const uint32_t ctrl = player ? guest::L32(base, player + kCtrlAt) : 0;
  return ctrl ? guest::L32(base, ctrl + kStatsAt) : 0;
}
inline bool Valid(const Most& m) {
  return std::isfinite(m.hp) && std::isfinite(m.mp) && std::isfinite(m.hp_bonus) && std::isfinite(m.mp_bonus) &&
         m.hp + m.hp_bonus > 0.f && m.mp + m.mp_bonus >= 0.f;
}
inline bool ReadMost(uint8_t* base, uint32_t player, Most* out) {
  const uint32_t stats = StatsOf(base, player);
  if (!stats) return false;
  *out = {guest::LF(base, stats + kMostAt[0]), guest::LF(base, stats + kMostAt[1]), guest::LF(base, stats + kMostAt[2]),
          guest::LF(base, stats + kMostAt[3])};
  return Valid(*out);
}
// The replay of a PAMA on a copy, before its HP and MP are set (the game cuts those to the copy's most).
inline void PutMost(uint8_t* base, uint32_t player, uint32_t rec) {
  Side s;
  if (!GetSide(rec, &s) || !s.has_most) return;
  const uint32_t stats = StatsOf(base, player);
  if (!stats) return;
  const float v[4] = {s.most.hp, s.most.mp, s.most.hp_bonus, s.most.mp_bonus};
  for (int i = 0; i < 4; ++i) guest::SF(base, stats + kMostAt[i], v[i]);
}

}  // namespace hod::net::wide
