// OpenHoD online: the character tail on the lobby's type 5 member messages (HoD Tools
// docs/research/OPENHOD_UUID_CONTENT.md §4c.2 "Online", row T-recomp-fork-chars-unlimited-online).
//
// Type 5 sub-ops 0, 1 and 4 state a member's character as a u8 at +2. A run id past a byte (§4c.1) does not fit, so
// every such message carries more after its stock bytes, and last the UUID of the look the sender wears (chars/looks.h; all
// zero: one of the game's 8 colors):
//   [stock 14 (sub-op 0) or 13 (1, 4)] [chapter u32 BE] [table version u64 BE] [character u32 BE] [look uuid 16]
// The chapter (hod/ports/chapter_unlocks.h; 0 in sub-ops 1 and 4) is the whole number of the room's chapter, whose stock byte
// at +13 has 7 bits for it. The table version names the sender's chapter table (online/game/chsync.h) that has its unlocks as
// they are now: the receiver keeps the message until it has that table.
// The sender's port (chapter_unlocks.cpp Send) writes all of it, the character from the wide value its sender kept for the
// packet's +2 byte (chars/current.h PutWideByte). The receiver (online/game/idsync_game.cpp) maps the u32 to this PC's run id,
// writes it back into the tail, the byte at +2 narrowed, and keeps the wide value for +2, which the ported receivers
// read (chars/wide_sites.py, the -online sites). Sub-op 2 (a pick) carries a u32 at +2 already: only the picked look's
// UUID follows its 10 stock bytes. Every one of these messages states its own sender, so nobody passes a look on
// (chars/looks_net.h, online/game/looksync.h).
// Type 4, a stage start: [stock 21] [chapter u32 BE], for its byte at +4.
// Fork-to-fork only: online/mesh/mesh.h's protocols 6, 15 and 25.
//
// Header only, no SDK headers (unit-tested natively).
#pragma once

#include <cstdint>

namespace hod::net::chartail {

inline constexpr uint32_t kBytes = 4;
inline constexpr uint32_t kChapterBytes = 4, kVersionBytes = 8;  // the chapter u32, then the table version u64
inline constexpr uint32_t kHeadBytes = kChapterBytes + kVersionBytes;
inline constexpr uint32_t kIdOffset = 2;          // the stock u8 at +2
inline constexpr uint32_t kLookBytes = 16;        // a look's raw UUID bytes
// All that follows the stock bytes of a sub-op 0/1/4 message: every length check uses this one.
inline constexpr uint32_t kTailBytes = kHeadBytes + kBytes + kLookBytes;
inline constexpr uint32_t kStartStock = 21, kStartBytes = kStartStock + kChapterBytes;  // type 4
inline constexpr uint32_t kPickStock = 10;        // sub-op 2: u16 sub-op, u32 character, u32 color
inline constexpr uint32_t kPickBytes = kPickStock + kLookBytes;

// The stock length of a sub-op 0/1/4 message (14, 13, 13); 0 for anything else.
inline uint32_t StockLength(uint32_t type, const uint8_t* data, uint32_t len) {
  if (type != 5 || !data || len < 2) return 0;
  const uint32_t op = (uint32_t(data[0]) << 8) | data[1];
  if (op == 0) return 14;
  if (op == 1 || op == 4) return 13;
  return 0;
}

// The character u32's offset in a received or sent message, or -1 (not such a message, or not exactly the fork's length).
inline int Offset(uint32_t type, const uint8_t* data, uint32_t len) {
  const uint32_t stock = StockLength(type, data, len);
  if (!stock || len != stock + kTailBytes) return -1;
  return int(stock + kHeadBytes);
}

// The look UUID's offset in a sub-op 0/1/4 message or a pick, or -1 (neither, or not exactly the fork's length).
inline int LookOffset(uint32_t type, const uint8_t* data, uint32_t len) {
  if (const int at = Offset(type, data, len); at >= 0) return at + int(kBytes);
  return type == 5 && data && len == kPickBytes && data[0] == 0 && data[1] == 2 ? int(kPickStock) : -1;
}

inline uint32_t Read(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
inline void Write(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v >> 24);
  p[1] = uint8_t(v >> 16);
  p[2] = uint8_t(v >> 8);
  p[3] = uint8_t(v);
}

inline uint64_t Read64(const uint8_t* p) { return uint64_t(Read(p)) << 32 | Read(p + 4); }
inline void Write64(uint8_t* p, uint64_t v) {
  Write(p, uint32_t(v >> 32));
  Write(p + 4, uint32_t(v));
}

// The chapter byte of a stage start (+4) and of a room state (+13): the number in 7 bits, Hard in bit 7. A number that does
// not fit is kWireWhole there (a chapter every PC takes for "read the u32"), and the u32 always has it whole.
inline constexpr uint8_t kWireWhole = 127, kWireHard = 0x80;
inline constexpr uint8_t WireChapter(uint32_t chapter) { return chapter < kWireWhole ? uint8_t(chapter) : kWireWhole; }
inline uint32_t WholeOf(uint8_t byte, const uint8_t* whole) {
  const uint8_t n = byte & uint8_t(~kWireHard);
  return n < kWireWhole ? n : Read(whole);
}

// Where the chapter is in a message: its byte and its u32. False: it carries none, or it has not the fork's length.
struct ChapterAt {
  uint32_t byte = 0, whole = 0;
};
inline bool FindChapter(uint32_t type, const uint8_t* data, uint32_t len, ChapterAt* out) {
  if (!data) return false;
  if (type == 4 && len == kStartBytes) return *out = {4, kStartStock}, true;
  if (type == 5 && len == 14 + kTailBytes && data[0] == 0 && data[1] == 0) return *out = {13, 14}, true;
  return false;
}
// The table version a sub-op 0/1/4 message names; 0: another message.
inline uint64_t TableVersion(uint32_t type, const uint8_t* data, uint32_t len) {
  const uint32_t stock = StockLength(type, data, len);
  return stock && len == stock + kTailBytes ? Read64(data + stock + kChapterBytes) : 0;
}

}  // namespace hod::net::chartail
