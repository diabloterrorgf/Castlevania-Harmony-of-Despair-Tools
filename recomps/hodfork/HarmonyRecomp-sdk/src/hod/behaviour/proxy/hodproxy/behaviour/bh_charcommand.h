// bh_charcommand.h: weapon skills and martial arts of other templates (T-charmods-mix-arts;
// docs/research/charhost/CAST_ROUTER_PLAN.md 8.2). The rows of a character's command groups, the game's own matcher of a
// typed input, and the choice between the character's own command and a group's. Plain C++: OpenHoD's port of the command
// step 82449A40 (src/hod/chars/commands_game.cpp) and the tests run it.
#pragma once
#include <cstdint>

namespace charcmd {

static const int kWeaponSkill = 9, kMartialArt = 10;   // (ctrl vtable entry 268's kinds)
static const int kMaxInput = 8;                        // tokens of a row, its closing 0 included
static const uint32_t kX = 0x20, kY = 0x40, kButtons = 0x70, kDirs = 0xF;
static const int kHandX = 5, kHandY = 6;               // (the hand codes entry 267 writes and 82451CB0 takes)

struct Row {
  uint8_t kind;               // kWeaponSkill or kMartialArt
  uint8_t to;                 // the host state the group's state got
  uint8_t art;                // kMartialArt: the art's index
  uint8_t input[kMaxInput];   // the last press first, ended by 0
  uint32_t skills;            // kWeaponSkill: 1 << skill
};
struct Match {
  int len;    // the row's tokens, 0: no match
  int hand;   // the attack button it ended on, as a hand code (0: none in the row)
};

// Entry 267's matcher, one row (the same code in all 12 modules; Jonathan rva 0x16600). hist: the input history, oldest
// first; swap: entry 162 says 1 (left and right change places).
inline Match match(const uint8_t* row, const uint32_t* hist, int count, bool swap) {
  Match m{0, 0};
  int k = 0;
  for (int pos = count - 1; pos >= 0 && row[0]; pos--) {
    uint32_t tok = row[k], h = hist[pos];
    if (swap) tok = tok & 1 ? (tok & ~1u) | 2 : tok & 2 ? (tok & ~3u) | 1 : tok;
    const uint32_t against = (tok & 1) << 1 | (tok & 2) >> 1 | (tok & 4) << 1 | (tok & 8) >> 1;
    const uint32_t tb = tok & kButtons, hb = h & kButtons, dir = tok & kDirs;
    if (tb && !(tb & hb)) break;
    if (dir && (h & kDirs) == against) break;
    if (tb && hb) m.hand = hb & kX ? kHandX : hb & kY ? kHandY : m.hand;
    if ((h & kDirs) == dir || !dir) {
      if (!row[++k]) return m.len = k, m;
    }
  }
  return m;
}

// Which command a typed input starts: the longest input, and of equal ones the character's own, then a martial art, then
// a weapon skill. own: the tokens of the character's own command (0: none it can do).
// may(i, match): whether the character can do row i now (the art owned and its MP there; the weapon in that hand has the
// skill); asked only for a row that would win. -> the row, -1: the character's own command or none.
template <class May>
inline int choose(const Row* rows, int n, const uint32_t* hist, int count, bool swap, int own, May may, Match* out) {
  int best = -1, len = own;
  for (int kind : {kMartialArt, kWeaponSkill})
    for (int i = 0; i < n; i++) {
      if (rows[i].kind != kind) continue;
      const Match m = match(rows[i].input, hist, count, swap);
      if (m.len > len && may(i, m)) best = i, len = m.len, *out = m;
    }
  return best;
}

}  // namespace charcmd
