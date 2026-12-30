// OpenHoD online: the host's answer to a character it hasn't got (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §5.2;
// bug B-fork-guest-pick-no-answer).
//
// A guest's Character Select sends its pick (type 5 sub-op 2) and waits for the host's answer (sub-op 3: u16 3, u16
// result), reading no button until it comes. The game's results are 0 (taken) and 1 (another member has that character
// in that colour). The host's id sync (online/game/idsync_game.cpp) drops a pick it has no character for before the
// game's handler sees it, so it answers itself:
//   2  the host hasn't got the picked character: Character Select goes back to its list with a notice
//      (ports/char_select_update.inc, chars/select.h Refused);
//   3  the host hasn't got the character a joining guest plays (sub-op 4): the join pages wait for the seat reply
//      (sub-op 5: lobby +231), so the handler's port (8247CB18) gives them the game's own "not let in" (+231 and +232).
// A build without these takes 2 and 3 as 1 (its handler keeps any result but 0 as 1), so the protocol number stays.
//
// Header only, no SDK headers (unit-tested natively).
#pragma once

#include <cstdint>

namespace hod::net::pickanswer {

inline constexpr uint32_t kTaken = 0, kColourUsed = 1, kNoCharacter = 2, kJoinNoCharacter = 3;
inline constexpr uint32_t kBytes = 4;
// The lobby object: the answer is here, its result; the seat reply is here, the guest is not let in.
inline constexpr uint32_t kAnswered = 233, kResult = 234, kSeatReply = 231, kNotLetIn = 232;

// The host's answer to a type 5 message whose character it hasn't got (out: the answer's 4 bytes). False: nobody waits
// for an answer to this message (sub-ops 0 and 1).
inline bool Refuse(uint32_t type, const uint8_t* data, uint32_t len, uint8_t out[kBytes]) {
  if (type != 5 || !data || len < 2) return false;
  const uint32_t op = (uint32_t(data[0]) << 8) | data[1];
  if (op != 2 && op != 4) return false;
  out[0] = 0;
  out[1] = 3;
  out[2] = 0;
  out[3] = uint8_t(op == 2 ? kNoCharacter : kJoinNoCharacter);
  return true;
}

// 8247CB18's sub-op 3: the result byte the lobby keeps (the game keeps 0 or 1).
inline uint32_t Kept(uint32_t result) { return result == 0 ? kTaken : result == kNoCharacter ? kNoCharacter : kColourUsed; }

// ... and a refused join: true when the waiting page is told by this answer (false: not one, or it was told already).
inline bool RefuseJoin(uint8_t* base, uint32_t lobby, uint32_t result) {
  if (result != kJoinNoCharacter) return false;
  if (!lobby || base[lobby + kSeatReply]) return false;  // (seated, or told by an earlier answer)
  base[lobby + kNotLetIn] = 1;
  base[lobby + kSeatReply] = 1;
  return true;
}

// The player's notice for a refused join (chars/select_game.cpp sets it; null: none).
inline void (*g_join_notice)() = nullptr;
// What the handler's port calls after its stores.
inline void OnAnswer(uint8_t* base, uint32_t lobby, uint32_t result) {
  if (RefuseJoin(base, lobby, result) && g_join_notice) g_join_notice();
}

}  // namespace hod::net::pickanswer
