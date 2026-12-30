// OpenHoD online: what a game message from another PC must look like before the game reads it. The game believes every
// message; a changed client could write outside the game's tables, crash the others or put things into their saves. These
// limits hold only what honest play can never send, each read from the game's own sender and receiver (title update 2):
//
//   type 14 (gimmick event): u32 gimmick index | u32 code | u32 time | u32 bytes of arguments | the arguments.
//     The receiver 82377D00 compares the index with the list's length as a signed number, so a negative one reads outside
//     the list. The sender 82377978 always sends 16 + the arguments, 240 bytes of them at most (code 9: the 60 words an
//     event object holds before its count at +260).
//   type 14 code 10 (a chest's item): the third argument is the member who gets it (823A9B20 hands it to that player). Every PC
//     draws its own player's item itself (823A8F78), so one for this PC's own player never comes from another PC.
//   type 16 (an enemy respawns) and 7 (the stage's end): sent behind a test for the room's host only (82249EF8, 822C6C00,
//     82479998). Types 4 and 6 aren't here: chsync.h holds the first, and guests send the second too.
//   type 17 (a choice in the menu after a stage): i32 choice 0-8 | the sender's own member id (825AD338).
//   type 3 (enemy damage): a damage that is no number would stay in the enemy's HP for good. (0 and less do come in honest play,
//     with a hit flag: 8224DCE8.)
//   type 0/1, PASH: CastFits, for the parser's port (src/hod/net/ports_player.cpp).
//
// Not limited, because honest play can do it or nobody knows the most it does: high damage, many deaths at once (both are logged),
// a boss command from a PC that isn't known as its owner (the messages can overtake each other: desync_game.cpp), and what a
// player has equipped.
//
// Header only, pure; unit-tested by src/online/tests/test_netlimits.cpp.
#pragma once

#include <cstdint>

namespace online::game::netlimits {

struct Who {
  uint8_t sender = 0;       // the game's member ids
  int self = -1;            // -1: not known
  bool not_host = false;    // another member is the room's host, and is here
};

constexpr uint32_t kMaxGimmickArgs = 240;
constexpr float kHighDamage = 100000.f;  // logged; the largest honest hit isn't known
constexpr uint8_t kManyDeaths = 20;      // in one message; the game sends 25 at most

inline uint32_t Word(const uint8_t* p) {
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

// Whether only the host's word counts for this type (Who::not_host is looked at for these only).
constexpr bool HostOnly(uint32_t type) { return type == 7 || type == 16; }

// Why the game must not see this message; nullptr: it may.
inline const char* Refuse(uint32_t type, const uint8_t* data, uint32_t len, const Who& who) {
  if (HostOnly(type) && who.not_host) return "only the host sends it";
  if (!data) len = 0;  // (nothing there to read)
  if (type == 14) {
    if (len < 16) return "too short";
    if (Word(data) & 0x80000000u) return "a negative gimmick index";
    const uint32_t args = Word(data + 12);
    if (args > kMaxGimmickArgs || args > len - 16) return "more arguments than it has or an event holds";
    if (Word(data + 4) == 10) {
      if (args < 12) return "too short";
      if (who.self >= 0 && who.sender != who.self && data[27] == who.self) return "an item for this PC's player";
    }
  } else if (type == 17) {
    if (len < 5) return "too short";
    if (Word(data) > 8) return "no such choice";
    if (data[4] != who.sender) return "a choice in another player's name";
  }
  return nullptr;
}

// Type 3: each damage that is no number becomes 0, with no hit flag. Returns how many. *high: one past kHighDamage was there.
inline int CleanDamage(uint8_t* data, uint32_t len, bool* high) {
  int bad = 0;
  *high = false;
  if (!data || len < 1) return 0;
  for (uint32_t i = 0; i < data[0] && 1 + 7 * (i + 1) <= len; ++i) {
    uint8_t* r = data + 1 + 7 * i;
    const uint32_t bits = Word(r + 2) & 0x7FFFFFFFu;
    if (bits >= 0x7F800000u) {
      r[2] = r[3] = r[4] = r[5] = r[6] = 0;
      ++bad;
    } else if (!(r[2] & 0x80) && bits > 0x47C35000u) {  // (kHighDamage's bits: positive floats are in the order of their bits)
      *high = true;
    }
  }
  return bad;
}

}  // namespace online::game::netlimits
