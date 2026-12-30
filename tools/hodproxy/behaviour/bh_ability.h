// bh_ability.h: equipment abilities a script grants (hod.modifier stat "ability.<name or id>", modifier stat 16 with the
// ability id as its source; spec "Equipment abilities"). Pure functions on the values features.h reads, so the offline
// tests reach them. Research: docs/research/EQUIPMENT_ABILITIES.md (static reading of HarmonyRecomp v0.6.0, TU2).
//   The game sums worn armour into a 220-byte ability record (8245ABE8 -> 8245DF78 -> 8245E2B0, one row each), then
//   8245AD10 applies the stats and 8245B008 copies the record into the status object (vt+332: memcpy to stat +360), where
//   every reader finds it: 82452ED0 / status vt+340 = stat[+404 + 4 id] (the record's +44 + 4 id), in the main image and
//   in every character module. features.h adds each grant to that record before 8245AD10 runs, by the same rule
//   8245E2B0 uses for a worn row of that id (ability_slot), so the grant stacks with what the player wears and every
//   reader of the total sees it.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

namespace bh {

static const int kAbilities = 44;         // ids 1-43 (8245E2B0 skips 0 and 44 or more)
static const int kAbilityRecord = 220;    // the ability record's bytes (vt+332's memcpy)
// No bound of its own on a total (user 2026-12-24; before: a count's was 6, a value's 127): every reader in the game takes the
// float, and OpenHoD sends it whole (net/loadout_wire.h). Only a pickup's counter answers in 32 bits that the game
// multiplies by 1000: far past the count that makes its chance certain (4), it is held.
static const double kAbilityCounterMost = 1000000;

enum AbilityRule : uint8_t {
  AR_NONE = 0,   // id 0 or 44+: not an ability
  AR_ADD,        // the value is added at `at`
  AR_COUNT,      // each worn row adds 1 whatever its value (10-14, 18: the rings, the Heart Brooch)
  AR_MAX,        // the highest value of the worn rows (1 run speed, 2 slide, 36 backdash)
  AR_MIN,        // the lowest (30 Heavy Armor's slowdown, negative)
  AR_DAYNIGHT,   // 24 Sunstone / 25 Moonstone: 8245ECE8 adds the value to the five stats by the clock
};
struct AbilitySlot {
  uint8_t rule;
  int8_t sign;   // the value the game counts: > 0, or < 0 (20-22, 27, 30); another is skipped
  uint16_t at;   // byte offset in the record
};
// How 8245E2B0 adds a worn row of ability `id` (from 8245EA94 on)
static AbilitySlot ability_slot(int id) {
  AbilitySlot s = {AR_NONE, 1, 0};
  if (id <= 0 || id >= kAbilities) return s;
  if ((id >= 20 && id <= 22) || id == 27 || id == 30) s.sign = -1;
  s.rule = AR_ADD;
  s.at = (uint16_t)(44 + 4 * id);
  switch (id) {
    case 7: s.at = 0; break;
    case 6: s.at = 4; break;
    case 9: s.at = 8; break;
    case 8: s.at = 12; break;
    case 1: s.rule = AR_MAX, s.at = 28; break;
    case 2: s.rule = AR_MAX, s.at = 36; break;
    case 30: s.rule = AR_MIN, s.at = 32; break;
    case 36: s.rule = AR_MAX, s.at = 40; break;
    case 24: case 25: s.rule = AR_DAYNIGHT, s.at = 0; break;
    case 10: case 11: case 12: case 13: case 14: case 18: s.rule = AR_COUNT; break;
    default: break;
  }
  return s;
}
// The names a script may use (ability.<name>; ability.<id> takes any id 1-43): the base game's armour with that id
struct AbilityName {
  const char* name;
  uint8_t id;
};
static const AbilityName kAbilityNames[] = {
    {"winged_boots", 1},     {"slick_boots", 2},     {"spiked_boots", 3},     {"combo_boots", 4},
    {"gambler_glasses", 5},  {"chaos_ring", 6},      {"healing_mail", 9},     {"soul_eater_ring", 10},
    {"gold_ring", 11},       {"master_ring", 12},    {"miser_ring", 13},      {"thief_ring", 14},
    {"astral_ring", 15},     {"astral_brooch", 17},  {"heart_brooch", 18},    {"hercules_ring", 19},
    {"fools_tablet", 20},    {"skull_ring", 21},     {"tough_ring", 23},      {"sunstone", 24},
    {"moonstone", 25},       {"staurolite", 26},     {"feather_gear", 27},    {"impervious_mail", 28},
    {"ancient_armor", 29},   {"heavy_armor", 30},    {"benten_raiment", 31},  {"spiked_mail", 32},
    {"brilliant_mail", 33},  {"fury_plate", 34},     {"cape_of_invisibility", 35}, {"moonwalkers", 36},
    {"blessed_ankh", 37},    {"dragon_helm", 41},    {"bloodstone", 42},      {"berserker_mail", 43},
};
// "ability.<name>" or "ability.<1-43>" -> the id, else 0 (not an ability stat), -1 (ability. but no such ability)
static int ability_parse(const char* s) {
  if (!s || strncmp(s, "ability.", 8)) return 0;
  const char* n = s + 8;
  if (*n >= '0' && *n <= '9') {
    int v = 0;
    for (const char* p = n; *p; p++) {
      if (*p < '0' || *p > '9' || v > 100) return -1;
      v = v * 10 + (*p - '0');
    }
    return v >= 1 && v < kAbilities && !(n[0] == '0') ? v : -1;
  }
  for (const AbilityName& a : kAbilityNames)
    if (!strcmp(n, a.name)) return a.id;
  return -1;
}
// A grant v of ability `id` into the record's float at `slot.at` (*cur, the sum so far): the new total, or false when
// the game would skip a worn row of that value (zero, NaN, the wrong sign) or the rule is AR_DAYNIGHT / AR_NONE (the
// caller calls 8245ECE8 itself for those). A count adds floor(v).
static bool ability_apply(const AbilitySlot& s, double v, float cur, float* out) {
  if (s.rule == AR_NONE || s.rule == AR_DAYNIGHT || !std::isfinite(v) || !std::isfinite(cur)) return false;
  if (s.sign > 0 ? !(v > 0) : !(v < 0)) return false;
  double r = cur;
  switch (s.rule) {
    case AR_COUNT: {
      double n = std::floor(v);
      if (n < 1) return false;
      r = cur + n;
      break;
    }
    case AR_ADD:
      r = cur + v;
      break;
    case AR_MAX:
      r = v > cur ? v : cur;
      break;
    case AR_MIN:
      r = v < cur ? v : cur;
      break;
    default:
      return false;
  }
  if ((float)r == cur) return false;
  *out = (float)r;
  return true;
}
// A day/night stone's grant: the value 8245ECE8 adds to the five stats (0 or less: none)
static bool ability_daynight_value(double v, double* out) {
  if (!std::isfinite(v) || !(v > 0)) return false;
  *out = v;
  return true;
}
// A counter function's answer (the chests' 823AAC68 / 823AAD18, capped at 2 by the game; the heart pickups' 82382AF8
// / 82382BA0, no cap) with a grant of count v added: floor(v) when v >= 1, then the game's cap (cap < 0: none,
// held at kAbilityCounterMost)
static uint32_t ability_count_answer(uint32_t game, double v, int cap) {
  if (!std::isfinite(v) || !(v >= 1)) return game;
  double n = std::floor(v);
  double top = cap >= 0 ? cap : kAbilityCounterMost;
  if ((double)game >= top) return game;
  double r = game + n;
  return (uint32_t)(r > top ? top : r);
}
// The grants' fingerprint (FNV-1a over the ids and values that apply): 0 when nothing is granted. features.h compares
// it with the one the last equipment sum used, and has the game sum again when it differs.
static uint64_t ability_signature(const double* v, uint64_t mask) {
  if (!mask) return 0;
  uint64_t h = 1469598103934665603ull;
  for (int id = 1; id < kAbilities; id++) {
    if (!(mask >> id & 1)) continue;
    double x = v[id];
    unsigned char bytes[9];
    bytes[0] = (unsigned char)id;
    memcpy(bytes + 1, &x, 8);
    for (unsigned char c : bytes) h = (h ^ c) * 1099511628211ull;
  }
  return h ? h : 1;
}

}  // namespace bh
