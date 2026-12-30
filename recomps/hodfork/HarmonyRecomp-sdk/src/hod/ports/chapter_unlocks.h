// openhod: any number of chapters online (T-recomp-fork-limit-online-chapters, T-recomp-fork-nolimit-chapters step 4; HoD Tools
// docs/research/OPENHOD_LIMITS.md §4, OPENHOD_NOLIMIT_CHAPTERS.md section 5).
//
// Three 32- and 127-chapter limits stand between a lobby and a level (read in the TU2 code, §4.1):
// * the member unlock mask: a u64 per lobby member (record +16 of the lobby's 40-byte member records: the high word
//   = Hard, the low word = Normal, bit c-1 = chapter c), made by sub_822252D0 for chapters 1-32 and carried by the
//   game's type 5 messages, sub-ops 0, 1 and 4 (8 bytes at offset 5);
// * the lobby's per-chapter table: 32 pointers at lobby +72..+199, each to a {Normal, Hard} byte pair, filled by the
//   lobby inits (sub_8240A058, sub_8240B550), narrowed by every other member's mask (sub_8240CB68, sub_824073A0) and
//   read by A/B (sub_822251E0 / sub_82225238 with a table), the lobby's chapter stepping (sub_824073A0,
//   sub_8240B700) and the stage task's clear (sub_82479998 state 12);
// * the chapter's number in one byte with the Hard flag, in the room state (type 5 sub-op 0) and the stage start (type 4).
//
// The change keeps chapters 1-32 exactly as the game has them and adds every other one beside them:
// * the table's pairs above 32 live here (host memory), reached through Pair()/SetPair() in the ported readers and
//   writers; the lobby init ports call Fill() after their own 1-32 loop, and the member loops call Narrow();
// * what this PC has open is part of its chapter table (online/game/chsync.h), which the others have before a message that
//   counts on it: a game message holds 1,020 bytes. Each type 5 sub-op 0/1/4 message names the version of that table
//   (Send(), in place of the senders' call of the game's send sub_82441518). The receiver (online/game/unlocks.h) turns the
//   table into this PC's chapter numbers, keeps the result per member here (SetMember) and writes the message's stock 8
//   bytes anew for 1-32, so the game stores them in this PC's numbers;
// * the chapter's whole number follows the message (net/char_tail.h). The ports that read the byte call ChapterOfStart /
//   ChapterOfRoom.
// Fork-to-fork only: the online protocol version says every member sends this (online/mesh/mesh.h).
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>

#include <rex/ppc/context.h>

#include "../net/char_tail.h"

namespace hod::chapters::online {

// The stage list (the game's, filled by its chapter scan) has a stage of chapter `c`.
bool InStageList(uint8_t* base, uint32_t c);

inline constexpr uint32_t kStock = 32;     // the game's table and mask
inline constexpr uint32_t kGameState = 0x82933588;  // sub_82223348's object
inline constexpr uint32_t kModel = kGameState + 4120;  // the save model
inline constexpr uint32_t kLobbyOff = 19228;           // game state +19228: the lobby object
inline constexpr uint32_t kTableOff = 72;              // lobby +72: the 32 pair pointers
inline constexpr uint32_t kRoomRow = 200;              // lobby +200: the room's chapter as its place in the stage list
inline constexpr uint32_t kRecordMask = 16;            // member record +16: the u64 mask (+16 Hard, +20 Normal)
inline constexpr uint32_t kMsgMask = 5;                // type 5 sub-ops 0/1/4: the u64 mask's offset

// What a player has open, by chapter number.
struct Open {
  bool normal = false, hard = false;
  bool operator==(const Open&) const = default;
};
struct Unlock {
  std::map<uint32_t, Open> of;  // (a chapter that isn't here is closed)
  bool operator==(const Unlock&) const = default;
  Open At(uint32_t chapter) const {
    const auto it = of.find(chapter);
    return it == of.end() ? Open{} : it->second;
  }
  // Chapters 1-32 as the game's u64 (high word Hard, low word Normal).
  uint64_t ToStock() const;
  static Unlock FromStock(uint64_t v);
};

// The stock length of a type 5 message that carries a member mask: 14 for sub-op 0, 13 for 1 and 4; 0 for any other
// message (`data` = its first two bytes, the big-endian sub-op).
uint32_t MaskedLength(uint32_t type, const uint8_t* data, uint32_t len);

// This PC's unlocks as sub_822252D0 makes them, with an entry for every chapter in the stage list: 1-6 from the save's
// cleared bytes (model +14012 + (c-1)*2 + d); 7 and up: Normal, and Hard once chapter 6 is cleared on Normal (model +14022).
Unlock Compute(uint8_t* base);

// Asked by Send with what this PC has open now: the version of the chapter table that says so, sent to the others before
// it returns (online/game/chsync_game.cpp). Not set: 0.
void SetStateUnlocks(uint64_t (*state)(const Unlock& now));

// Member masks, in this PC's chapter numbers, by the game's member id. Any thread.
void SetMember(uint8_t id, const Unlock& u);
bool GetMember(uint8_t id, Unlock* out);
void ForgetMember(uint8_t id);
void ClearMembers();

// The lobby table's pair of chapter index i (c-1) at `table` (lobby +72): 0-31 the game's pair, 32 and up this file's
// when `table` is the lobby's, else 0 (no pair: "not allowed"). `which` 0 = Normal, 1 = Hard.
uint8_t Pair(uint8_t* base, uint32_t table, uint32_t index, uint32_t which);
void SetPair(uint8_t* base, uint32_t table, uint32_t index, uint32_t which, uint8_t v);

// Ports: after a lobby init's 1-32 loop (lobby object `lobby`): every other chapter's pair by the same rule (the stage list
// and gm+18142, as the game's loop reads them). The member masks stay (a member's arrives with its join, maybe first).
void Fill(uint8_t* base, uint32_t lobby);
// Ports: a member loop's body for one member record: each chapter the member hasn't got (Normal / Hard) is taken off
// the lobby's pairs. The member's mask from SetMember, else its record's stock u64 (1-32; none above).
void Narrow(uint8_t* base, uint32_t lobby, uint32_t record);
// Ports: in place of the game's send sub_82441518(r3 type, r4 data, r5 len, r6 dest): a type 5 member-mask message and a
// stage start (type 4) go out with what follows them (hod/net/char_tail.h; a copy on the guest stack), any other as it is.
// r3 is the send's result.
void Send(PPCContext& ctx, uint8_t* base);

// Ports: the chapter's number in a received stage start / room state (`msg` the message's start, `byte` its chapter byte).
uint32_t ChapterOfStart(uint8_t* base, uint32_t msg);
uint32_t ChapterOfRoom(uint8_t* base, uint32_t msg, uint32_t byte);

// The receive side (online/game/unlocks.cpp, the dispatch tap): what the sender has open, in this PC's numbers, written over
// the stock u64 of a member-mask message (offset 5, big-endian, the Hard word first). False: not such a message.
bool PutStockMask(uint32_t type, uint8_t* bytes, uint32_t len, const Unlock& ours);

// Tests.
void ResetForTest();

}  // namespace hod::chapters::online
