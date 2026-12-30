// OpenHoD: custom palettes, made by the player in the game (HoD Tools docs/research/OPENHOD_CUSTOM_PALETTES.md; rows
// T-recomp-fork-palette and -online). In the game a saved palette is a run-time look (looks.h).
//
// Two UUIDs: the palette's own (random, the same through every edit: the save and OHLK name it) and the content UUID (a hash
// of character, base and colors: file names, lobby messages and replays). An edit gives a new content UUID, so the game's
// cache, which goes by file name, never shows old colors.
//
// This file: the palette, the chunk OHPL, the network message and what other players sent. No cap on the number of palettes.
// No SDK headers: unit-tested natively (src/hod/tests/test_palette.cpp). Not locked: one owner (palette_game) guards them.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::palette {

using ids::Uuid;

struct Rgb {
  uint8_t r = 0, g = 0, b = 0;
  friend bool operator==(const Rgb&, const Rgb&) = default;
};
inline constexpr int kRowColors = 16;         // color 0 is transparent and never set
using Row = std::array<Rgb, kRowColors>;      // [0] unused
// (row, color 1-15) -> the color. Row 0 is the costume itself; row p what the body's frames name as palette p.
using Colors = std::map<std::pair<uint8_t, uint8_t>, Rgb>;

Colors FromRow(const Row& row);                     // the costume's 15 colors
void Over(const Colors& c, uint8_t row, Row* out);  // writes that row's set colors over *out

// The content UUID: version 8 (RFC 9562, "custom"), which no mod's look may use.
Uuid ContentUuid(const Uuid& character, uint8_t base, const Colors& colors);
bool IsContentUuid(const Uuid& u);

struct Palette {
  Uuid uuid, character;
  uint8_t base = 0;  // the game's color 0-7 that stands in for it
  std::string name;  // UTF-8, at most 255 bytes
  uint16_t made_rows = 0, made_colors = 0;  // the size of the character's palette when it was made
  Colors colors;
  std::vector<uint8_t> more;  // a newer build's fields, written back as they came
  Uuid Content() const { return ContentUuid(character, base, colors); }
};
bool Valid(const Palette& p);  // what Encode can write and Decode reads back

// ---- the saved palettes: chunk OHPL ----
// Version 1 for ever: a build that knows a chunk with a lower version refuses the whole save. New fields go at the end of an
// entry. u32 count, then per entry u32 length and: uuid, character, u8 base, u8 name length, name, u16 made_rows,
// u16 made_colors, u16 colors, {u8 row, u8 color, r, g, b}..., more. Big-endian.
inline constexpr uint16_t kChunkVersion = 1;
class Store {
 public:
  // In the order they were made.
  const std::vector<Palette>& All() const { return all_; }
  // Their content UUIDs in the same order, worked out once after each change (a SHA-1 each).
  const std::vector<Uuid>& Contents() const;
  std::vector<const Palette*> Of(const Uuid& character) const;
  const Palette* Find(const Uuid& palette) const;
  bool Put(Palette p);  // adds it, or replaces the one with its UUID. False: not valid, nothing changed
  bool Erase(const Uuid& palette);
  void Clear();
  bool Empty() const { return all_.empty() && raw_.empty() && tail_.empty(); }
  // "<word> N" with the lowest N from 1 that no palette of the character has.
  std::string FreeName(const Uuid& character, const std::string& word) const;

  std::vector<uint8_t> Encode() const;
  // Replaces the store. Nothing is ever lost: an entry that can't be read is kept as raw bytes, and so is whatever follows
  // the last whole entry (it goes back behind the entries, not as one). Returns how many such pieces there are.
  size_t Decode(const uint8_t* data, size_t size);

 private:
  std::vector<Palette> all_;
  mutable std::vector<Uuid> contents_;  // (Contents) valid while contents_known_
  mutable bool contents_known_ = false;
  std::vector<std::vector<uint8_t>> raw_;
  std::vector<uint8_t> tail_;
};

// ---- the network message ----
// u8 version 1, content UUID, character UUID, u8 base, u16 rows, then per row (ascending) u8 row, u16 mask (bit c = color c;
// never bit 0, never empty), {r, g, b} per set bit. Big-endian. One full row: 84 bytes.
inline constexpr uint8_t kWireVersion = 1;
inline constexpr size_t kWireHead = 1 + 16 + 16 + 1 + 2;
inline constexpr size_t kWireRowMax = 1 + 2 + 15 * 3;
inline constexpr size_t kWireMax = kWireHead + 256 * kWireRowMax;
struct Shared {  // a palette as others see it
  Uuid content, character;
  uint8_t base = 0;
  Colors colors;
};
std::vector<uint8_t> WriteWire(const Shared& s);  // content is computed here, s.content isn't read
// False: wrong version, length, row order, mask, base or hash; *why says which, *out is untouched.
bool ReadWire(const uint8_t* data, size_t size, Shared* out, const char** why = nullptr);

// What the other players sent, by a sender key the network layer vouches for. The two newest of each sender are kept.
class Received {
 public:
  enum class Take { Kept, Later, Bad };
  // `now_ms` only goes forward. Over kPerSecond a second, only the newest message waits (Later) and Tick takes it up.
  Take Put(uint64_t sender, const uint8_t* data, size_t size, uint64_t now_ms, const char** why = nullptr);
  // Takes up the waiting messages whose time has come. True: something new is there.
  bool Tick(uint64_t now_ms);
  const Shared* Find(uint64_t sender, const Uuid& content) const;
  const Shared* Find(const Uuid& content, uint64_t* sender = nullptr) const;  // from anyone; *sender: the first who sent it
  std::vector<Shared> All() const;
  bool Waiting() const;  // a message waits for Tick
  void Forget(uint64_t sender);
  void Clear() { senders_.clear(); }

  static constexpr uint32_t kPerSecond = 4;
  static constexpr size_t kKeep = 2;

 private:
  struct Sender {
    std::vector<Shared> kept;  // newest first
    std::vector<uint8_t> waiting;
    uint64_t window = 0;
    uint32_t used = 0;
  };
  static Take Accept(Sender& s, const uint8_t* data, size_t size, const char** why);
  static bool Room(Sender& s, uint64_t now_ms);
  std::map<uint64_t, Sender> senders_;
};

}  // namespace hod::chars::palette
