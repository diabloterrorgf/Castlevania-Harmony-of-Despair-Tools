// openhod: replays by UUID (src/hod/play/replay_ids.h), offline on a byte image of the replay header and stream:
// - the OHRP codec: round trip, no chunk, bad chunks (version, sum, trailing bytes, counts), the room cap (partial,
//   required numbers kept);
// - the look's trailer OHRL: round trip, kept by chunk writes, damaged, newer, an older build's full room;
// - the stream walk: skip bits, the 0x10 / 0x20 / 0x40 / 0x80 words, a frame cut short;
// - Collect: official numbers skipped, required vs optional, numbers with no UUID left out;
// - Resolve: identity, renumbered, missing;
// - ApplyProfile: the character and chapter in H and P, equipped ids, the inventory moved (a swap between two mod
//   ids, a dropped item, to and from extension ids), kill counts moved (dropped when missing or past record 255);
// - ApplyStream;
// - a stock header (nothing non-official) left byte for byte;
// - mod characters by run id (0x120 and up): collected wide, saved as the byte 0x20 with the character by UUID in the
//   chunk, loaded in another run (other run ids, the byte raw from the file, another replay's character kept for the
//   buffer before) and given this run's id; not installed: refused; a seat's old replay; no character here: refused.
#include "gen_harness.h"

#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../chars/current.h"
#include "../chars/palette.h"
#include "../play/replay_ids.h"
#include "../ports/port_common.h"

using namespace hod;
using namespace hod::replayids;

namespace {

#define CHECK(...) EXPECT((__VA_ARGS__), "%s", #__VA_ARGS__)

u8* g_base = nullptr;
constexpr u32 kH = 0x71000000;           // the header (the record buffer)
constexpr u32 kS = kH + kHeaderArea;     // the stream
constexpr u32 kP = kH + kProfile;

Uuid U(Kind k, u32 tag) {
  Uuid u;
  u.b[0] = 0xA0 | u8(k);
  port::Put32(u.b + 4, tag);
  u.b[15] = 0x5A;
  return u;
}

// A run's numbering: (kind, number) <-> UUID tag; official numbers: characters 1-11 and 16, chapters below 33, items
// below 2000, enemy records below 100.
struct Run {
  std::map<std::pair<Kind, u32>, u32> tag_of;  // (kind, number) -> tag
  void Add(Kind k, u32 n, u32 tag) { tag_of[{k, n}] = tag; }
  Resolver R() const {
    Resolver r;
    r.official = [](Kind k, u32 n) {
      switch (k) {
        case Kind::Character: return (n >= 1 && n <= 11) || n == 16;
        case Kind::Chapter: return n < 33;
        case Kind::Item: return n < 2000;
        case Kind::Enemy: return n < 100;
        default: return false;
      }
    };
    r.uuid_of = [this](Kind k, u32 n, Uuid* out) {
      auto it = tag_of.find({k, n});
      if (it == tag_of.end()) return false;
      *out = U(k, it->second);
      return true;
    };
    r.index_of = [this](Kind k, const Uuid& u, u32* out) {
      for (const auto& [key, tag] : tag_of)
        if (key.first == k && U(k, tag) == u) {
          *out = key.second;
          return true;
        }
      return false;
    };
    r.table_hash = 0x1122334455667788ull;
    return r;
  }
};

void Clear() { std::memset(g_base + kH, 0, 0x20000); }

Entry E(Kind k, u8 flags, u32 n, u32 tag) {
  Entry e;
  e.kind = k;
  e.flags = flags;
  e.number = n;
  e.uuid = U(k, tag);
  return e;
}

bool SameEntry(const Entry& a, const Entry& b) {
  return a.kind == b.kind && a.flags == b.flags && a.number == b.number && a.uuid == b.uuid;
}

// ---- the codec

void TestCodec() {
  Chunk c;
  c.table_hash = 0xDEADBEEF01234567ull;
  c.numbers = {E(Kind::Character, kRequired, 12, 1), E(Kind::Item, kRequired, 2001, 2), E(Kind::Enemy, 0, 150, 3)};
  c.inv = {{U(Kind::Item, 9), 3}};
  c.mastery = {{U(Kind::Item, 10), 777}};
  const auto bytes = Encode(c);
  CHECK(bytes.size() == kHeadBytes + 8 + 12 + 3 * kEntryBytes + kInvBytes + kMasteryBytes);
  Chunk back;
  std::string why;
  CHECK(Decode(bytes.data(), bytes.size(), &back, &why) == Read::kOk);
  CHECK(back.flags == 0 && back.table_hash == c.table_hash && back.numbers.size() == 3);
  for (size_t i = 0; i < 3 && i < back.numbers.size(); ++i) CHECK(SameEntry(back.numbers[i], c.numbers[i]));
  CHECK(back.inv.size() == 1 && back.inv[0].item == c.inv[0].item && back.inv[0].byte == 3);
  CHECK(back.mastery.size() == 1 && back.mastery[0].item == c.mastery[0].item && back.mastery[0].points == 777);

  // in the header: WriteAt / ReadAt, the rest of the room zeroed
  Clear();
  std::memset(g_base + kH + kChunkAt, 0xCC, kChunkRoom);
  WriteAt(g_base, kH, bytes);
  CHECK(std::memcmp(g_base + kH + kChunkAt, bytes.data(), bytes.size()) == 0);
  CHECK(g_base[kH + kChunkAt + bytes.size()] == 0 && g_base[kH + kHeaderArea - 1] == 0);
  CHECK(g_base[kH + kHeaderArea] == 0);  // nothing past the header area
  CHECK(ReadAt(g_base, kH, &back, &why) == Read::kOk && back.numbers.size() == 3);
  WriteAt(g_base, kH, {});
  CHECK(ReadAt(g_base, kH, &back, &why) == Read::kNone);

  // bad chunks
  auto bad = [&](std::vector<u8> b) { return Decode(b.data(), b.size(), nullptr, &why) == Read::kBad; };
  {
    auto b = bytes;
    port::Put16(b.data() + 4, 2);
    CHECK(bad(b));
  }
  {
    auto b = bytes;
    b[kHeadBytes + 20] ^= 1;  // a payload byte: the sum
    CHECK(bad(b));
  }
  {
    auto b = bytes;
    port::Put32(b.data() + 8, u32(b.size()));  // the length past the room
    CHECK(bad(b));
  }
  auto resum = [](std::vector<u8>& b) {
    u32 h = 2166136261u;
    for (size_t i = kHeadBytes; i < b.size(); ++i) h = (h ^ b[i]) * 16777619u;
    port::Put32(b.data() + 8, u32(b.size() - kHeadBytes));
    port::Put32(b.data() + 12, h);
  };
  {
    auto b = bytes;
    b.push_back(0);  // trailing bytes (sum and length right)
    resum(b);
    CHECK(bad(b));
    CHECK(why == "trailing bytes");
  }
  {
    auto b = bytes;
    port::Put32(b.data() + kHeadBytes + 8, 1000);  // the numbers count
    resum(b);
    CHECK(bad(b));
  }
  {
    auto b = bytes;
    b[kHeadBytes + 12] = 0x40;  // an unknown kind
    resum(b);
    CHECK(bad(b));
  }

  // the room cap: optional numbers, then the extension inventory and mastery dropped; required numbers kept
  Chunk big;
  for (u32 i = 0; i < 4; ++i) big.numbers.push_back(E(Kind::Item, kRequired, 2000 + i, 100 + i));
  for (u32 i = 0; i < 50; ++i) big.numbers.push_back(E(Kind::Enemy, 0, 100 + i, 200 + i));
  for (u32 i = 0; i < 20; ++i) big.inv.push_back({U(Kind::Item, 300 + i), 1});
  const size_t room = kHeadBytes + 8 + 12 + 10 * kEntryBytes;
  const auto capped = Encode(big, room);
  CHECK(capped.size() <= room);
  CHECK(Decode(capped.data(), capped.size(), &back, &why) == Read::kOk);
  CHECK(back.flags & kPartial);
  CHECK(back.numbers.size() == 10 && back.inv.empty());
  for (u32 i = 0; i < 4 && i < back.numbers.size(); ++i) CHECK(back.numbers[i].flags & kRequired);
  // the default room holds this one whole
  const auto whole = Encode(big);
  CHECK(Decode(whole.data(), whole.size(), &back, &why) == Read::kOk && !(back.flags & kPartial));
  CHECK(back.numbers.size() == 54 && back.inv.size() == 20);
}

// ---- the look's trailer

void TestLook() {
  CHECK(kLookTrailerAt + kLookTrailerBytes == kHeaderArea && kChunkAt + kChunkRoom == kLookTrailerAt);
  const Uuid look = U(Kind::Item, 0x1234);
  const u8* t = g_base + kH + kLookTrailerAt;
  Uuid got;
  auto zero = [&] {
    for (u32 i = 0; i < kLookTrailerBytes; ++i)
      if (t[i]) return false;
    return true;
  };
  Clear();
  CHECK(!ReadLook(g_base, kH, &got));
  WriteLook(g_base, kH, look);
  CHECK(std::memcmp(t, "OHRL\0\1\0\0", 8) == 0 && std::memcmp(t + 8, look.b, 16) == 0);
  CHECK(ReadLook(g_base, kH, &got) && got == look);
  CHECK(g_base[kH + kLookTrailerAt - 1] == 0 && g_base[kH + kHeaderArea] == 0);
  // the chunk written again (a save, a playback), also one that fills its room: the trailer stays
  Chunk big;
  for (u32 i = 0; i < 2000; ++i) big.numbers.push_back(E(Kind::Item, 0, 2000 + i, 100 + i));
  const auto full = Encode(big);
  CHECK(full.size() <= kChunkRoom && full.size() + kEntryBytes > kChunkRoom);
  WriteAt(g_base, kH, full);
  CHECK(ReadLook(g_base, kH, &got) && got == look);
  Chunk back;
  std::string why;
  CHECK(ReadAt(g_base, kH, &back, &why) == Read::kOk && (back.flags & kPartial) && back.numbers.size() > 500);
  WriteAt(g_base, kH, {});
  CHECK(ReadLook(g_base, kH, &got) && got == look && ReadAt(g_base, kH, &back, &why) == Read::kNone);
  // a file holds the whole header area: the trailer is in it as in memory
  std::memcpy(g_base + kH + 0x10000, g_base + kH, kHeaderArea);
  CHECK(ReadLook(g_base, kH + 0x10000, &got) && got == look);
  // damaged, or of a newer version: no look; the newer one is left alone by a write
  for (u32 i : {0u, 5u, 8u, 23u, 27u}) {
    g_base[kH + kLookTrailerAt + i] ^= 1;
    CHECK(!ReadLook(g_base, kH, &got));
    g_base[kH + kLookTrailerAt + i] ^= 1;
  }
  port::Put16(g_base + kH + kLookTrailerAt + 4, 2);
  u32 h = 2166136261u;
  for (u32 i = 0; i < 24; ++i) h = (h ^ t[i]) * 16777619u;
  port::Put32(g_base + kH + kLookTrailerAt + 24, h);
  CHECK(!ReadLook(g_base, kH, &got));
  WriteAt(g_base, kH, {});
  CHECK(t[0] == 'O' && t[5] == 2);
  // no look: no trailer, the bytes as the game has them
  WriteLook(g_base, kH, Uuid{});
  CHECK(zero() && !ReadLook(g_base, kH, &got));
  // an older build's chunk reaches into the trailer's place: read whole, no look; written again it ends before it
  const auto old = Encode(big, kChunkReadRoom);
  CHECK(old.size() > kChunkRoom && old.size() <= kChunkReadRoom);
  std::memcpy(g_base + kH + kChunkAt, old.data(), old.size());
  CHECK(!ReadLook(g_base, kH, &got));
  CHECK(ReadAt(g_base, kH, &back, &why) == Read::kOk && back.numbers.size() > 600 - 40);
  WriteAt(g_base, kH, Encode(back));
  CHECK(zero() && ReadAt(g_base, kH, &back, &why) == Read::kOk);
}

// ---- a custom palette's colors (OHRC)

void TestColors() {
  namespace pal = hod::chars::palette;
  Clear();
  std::vector<u8> got;
  CHECK(!ReadColors(g_base, kH, &got) && ChunkRoom(g_base, kH) == kChunkRoom);  // an old replay: none
  pal::Shared s;
  s.character = U(Kind::Character, 7), s.base = 4;
  for (int r = 0; r < 2; ++r)
    for (int c = 1; c < 16; ++c) s.colors[{u8(r), u8(c)}] = {u8(c * 9), u8(r), 200};
  const std::vector<u8> wire = pal::WriteWire(s);
  const Uuid content = pal::ContentUuid(s.character, s.base, s.colors);
  // the record start: the look, the colors, then the chunk into the room left
  WriteLook(g_base, kH, content);
  CHECK(WriteColors(g_base, kH, wire));
  const u32 block = u32(wire.size()) + kColorsTail;
  CHECK(ChunkRoom(g_base, kH) == kChunkRoom - block);
  const u8* end = g_base + kH + kLookTrailerAt;
  CHECK(std::memcmp(end - 4, "OHRC", 4) == 0 && port::Get32(end - 8) == wire.size());
  CHECK(ReadColors(g_base, kH, &got) && got == wire);
  pal::Shared back;
  CHECK(pal::ReadWire(got.data(), got.size(), &back) && back.content == content);
  Uuid look;
  CHECK(ReadLook(g_base, kH, &look) && look == content);
  // the save writes the chunk again, one as big as its room: block and trailer stay
  Chunk big;
  for (u32 i = 0; i < 2000; ++i) big.numbers.push_back(E(Kind::Item, 0, 2000 + i, 100 + i));
  big.numbers.insert(big.numbers.begin(), E(Kind::Character, kRequired, 0x120, 5));
  const auto bytes = Encode(big, ChunkRoom(g_base, kH));
  CHECK(bytes.size() <= kChunkRoom - block && bytes.size() + kEntryBytes > kChunkRoom - block);
  WriteAt(g_base, kH, bytes);
  Chunk c;
  std::string why;
  CHECK(ReadAt(g_base, kH, &c, &why) == Read::kOk && (c.flags & kPartial) && SameEntry(c.numbers[0], big.numbers[0]));
  CHECK(ReadColors(g_base, kH, &got) && got == wire && ReadLook(g_base, kH, &look) && look == content);
  // an empty chunk: the room is zeroed up to the block only
  WriteAt(g_base, kH, {});
  CHECK(ReadColors(g_base, kH, &got) && got == wire && ReadAt(g_base, kH, &c, &why) == Read::kNone);
  // a file holds the whole header area: the block is in it as in memory
  std::memcpy(g_base + kH + 0x10000, g_base + kH, kHeaderArea);
  CHECK(ReadColors(g_base, kH + 0x10000, &got) && got == wire);
  // damaged: no colors (the replay plays in its base color), and the whole room is the chunk's again
  for (u32 at : {1u, 5u, 9u}) {
    g_base[kH + kLookTrailerAt - at] ^= 0x40;
    CHECK(!ReadColors(g_base, kH, &got) && ChunkRoom(g_base, kH) == kChunkRoom);
    g_base[kH + kLookTrailerAt - at] ^= 0x40;
  }
  g_base[kH + kLookTrailerAt - block] ^= 1;  // (the payload's first byte: the sum)
  CHECK(!ReadColors(g_base, kH, &got));
  g_base[kH + kLookTrailerAt - block] ^= 1;
  CHECK(ReadColors(g_base, kH, &got));
  // an older build's save zeroes the whole room: no block, the look stays
  std::memset(g_base + kH + kChunkAt, 0, kChunkRoom);
  CHECK(!ReadColors(g_base, kH, &got) && ReadLook(g_base, kH, &look));
  // a chunk that reaches into a new block's place is cleared by WriteColors (the caller writes it again)
  WriteAt(g_base, kH, Encode(big));
  CHECK(WriteColors(g_base, kH, wire) && ReadColors(g_base, kH, &got) && got == wire &&
        ReadAt(g_base, kH, &c, &why) == Read::kNone);
  WriteAt(g_base, kH, Encode(big, ChunkRoom(g_base, kH)));
  CHECK(ReadAt(g_base, kH, &c, &why) == Read::kOk && ReadColors(g_base, kH, &got) && got == wire);
  // the largest palette there is (256 rows) fits; more than the room doesn't, and changes nothing
  pal::Shared all = s;
  for (int r = 0; r < 256; ++r)
    for (int k = 1; k < 16; ++k) all.colors[{u8(r), u8(k)}] = {u8(r), u8(k), 1};
  const auto most = pal::WriteWire(all);
  CHECK(most.size() == pal::kWireMax && WriteColors(g_base, kH, most) && ReadColors(g_base, kH, &got) && got == most);
  CHECK(ChunkRoom(g_base, kH) >= kHeadBytes + 20 + kEntryBytes);  // (the character's entry still fits beside it)
  CHECK(!WriteColors(g_base, kH, std::vector<u8>(kChunkRoom, 1)) && ReadColors(g_base, kH, &got) && got == most);
  // none: the block goes, the room is whole again
  CHECK(WriteColors(g_base, kH, {}) && !ReadColors(g_base, kH, &got) && ChunkRoom(g_base, kH) == kChunkRoom);
  for (u32 i = kChunkAt; i < kLookTrailerAt; ++i)
    if (g_base[kH + i]) {
      CHECK(!"a byte of the block was left");
      break;
    }
}

// ---- the stream

// Writes words at kS + 4*i; returns the next index.
u32 W(u32 i, u32 v) {
  port::S32(g_base, kS + 4 * i, v);
  return i + 1;
}

// Frame 1: every input word, a state word, an equipment block; frame 2: every input word skipped, options, buttons,
// an equipment block; frame 3: a pause event (no words); frame 4: an equipment flag with the block cut short.
u32 BuildStream(u32* block1, u32* block2, const u32 ids1[15], const u32 ids2[15]) {
  u32 i = 0;
  i = W(i, kFState | kFEquip);
  i = W(i, 0x3F800000);
  for (u32 k = 0; k < kInputWords; ++k) i = W(i, 0x1000 + k);
  i = W(i, 0x55);
  *block1 = kS + 4 * i;
  for (u32 s = 0; s < 15; ++s) i = W(i, ids1[s]);
  i = W(i, 7);  // the slot-14 quantity
  u32 skip = 0;
  for (u32 k = 0; k < kInputWords; ++k) skip |= 0x100u << k;
  i = W(i, skip | kFOptions | kFButtons | kFEquip);
  i = W(i, 0x3F800000);
  i = W(i, 0x66);
  i = W(i, 1);
  i = W(i, 2);
  i = W(i, 3);
  *block2 = kS + 4 * i;
  for (u32 s = 0; s < 15; ++s) i = W(i, ids2[s]);
  i = W(i, 9);
  i = W(i, skip | 1);  // a pause event (every input word unchanged)
  i = W(i, 0x3F800000);
  i = W(i, skip | kFEquip);  // cut: 5 words of its block
  i = W(i, 0x3F800000);
  for (u32 s = 0; s < 5; ++s) i = W(i, 2001);
  return 4 * i;
}

// The room through a reader as the game API's (model_game.cpp: no read of more than 0x1000 bytes); one read of the whole
// room was refused, so replay.state never had a chunk (run fork_uuid_replays_20261221-002317).
void TestReadRoom() {
  std::vector<u8> mem(kHeaderArea);
  for (size_t k = 0; k < mem.size(); k++) mem[k] = u8(k * 7 + (k >> 8));
  const uint32_t header = 0x40001230;
  uint32_t lost = 0;
  auto read = [&](uint32_t addr, void* out, uint32_t n) {
    if (!n || n > 0x1000 || addr < header || addr + n > header + kHeaderArea) return false;
    if (lost && addr <= lost && lost < addr + n) return false;
    std::memcpy(out, mem.data() + (addr - header), n);
    return true;
  };
  const std::vector<uint8_t> room = ReadRoom(read, header);
  CHECK(room.size() == kChunkReadRoom && !std::memcmp(room.data(), mem.data() + kChunkAt, kChunkReadRoom));
  lost = header + kHeaderArea - 1;   // (the last byte can't be read: no room, not a cut one)
  CHECK(ReadRoom(read, header).empty());
}

void TestStream() {
  Clear();
  u32 ids1[15] = {}, ids2[15] = {};
  ids1[0] = 2001;
  ids1[3] = 5;
  ids2[1] = 2002;
  u32 b1 = 0, b2 = 0;
  const u32 len = BuildStream(&b1, &b2, ids1, ids2);
  std::vector<u32> seen;
  const u32 frames = WalkEquipBlocks(g_base, kS, len, [&](u32 a) { seen.push_back(a); });
  CHECK(seen.size() == 2 && seen[0] == b1 && seen[1] == b2);
  CHECK(frames == 3);
  // a length that ends inside block 2: only block 1
  seen.clear();
  WalkEquipBlocks(g_base, kS, b2 - kS + 8, [&](u32 a) { seen.push_back(a); });
  CHECK(seen.size() == 1);
  // zero length
  CHECK(WalkEquipBlocks(g_base, kS, 0, [&](u32) { CHECK(false); }) == 0);
}

// ---- collect, resolve, apply

// The recording run: character 12, chapter 40, items 2001-2004 (2002 has no UUID), extension items 9000 / 9001,
// enemy records 150 / 160 / 170.
Run Recording() {
  Run r;
  r.Add(Kind::Character, 12, 1);
  r.Add(Kind::Chapter, 40, 2);
  r.Add(Kind::Item, 2001, 11);
  r.Add(Kind::Item, 2003, 13);
  r.Add(Kind::Item, 2004, 14);
  r.Add(Kind::Item, 2005, 15);
  r.Add(Kind::Item, 9000, 20);
  r.Add(Kind::Item, 9001, 21);
  r.Add(Kind::Item, 9002, 22);
  r.Add(Kind::Enemy, 150, 31);
  r.Add(Kind::Enemy, 160, 32);
  r.Add(Kind::Enemy, 170, 33);
  return r;
}

void BuildProfile() {
  Clear();
  port::S32(g_base, kH + kHCharacter, 12);
  port::S32(g_base, kH + kHChapter, 40);
  port::S8(g_base, kP + kPCharacter, 12);
  port::S8(g_base, kP + kPChapter, 40);
  port::S32(g_base, kP + kPEquip + 0, 5);      // official
  port::S32(g_base, kP + kPEquip + 4, 2001);   // mod
  port::S32(g_base, kP + kPEquip + 8, 2002);   // mod, no UUID
  port::S8(g_base, kP + kPInventory + 5, 1);
  port::S8(g_base, kP + kPInventory + 2001, 2);
  port::S8(g_base, kP + kPInventory + 2003, 3);
  port::S8(g_base, kP + kPInventory + 2004, 4);
  port::S8(g_base, kP + kPInventory + 2005, 5);
  port::S32(g_base, kP + kPKills + 4 * 50, 500);   // official enemy
  port::S32(g_base, kP + kPKills + 4 * 150, 15);
  port::S32(g_base, kP + kPKills + 4 * 160, 16);
  port::S32(g_base, kP + kPKills + 4 * 170, 17);
}

void TestCollect() {
  BuildProfile();
  const Run rec = Recording();
  u32 ids1[15] = {}, ids2[15] = {};
  ids1[0] = 2001;
  ids1[1] = 5;
  ids2[2] = 2004;  // in the stream only (and the inventory: required wins)
  u32 b1 = 0, b2 = 0;
  const u32 len = BuildStream(&b1, &b2, ids1, ids2);
  std::vector<std::string> unnamed;
  const Chunk c = Collect(g_base, kH, kS, len, rec.R(), {{9000, 6}, {9001, 0}, {9100, 1}}, {{9002, 40}, {9001, 0}},
                          &unnamed);
  CHECK(c.table_hash == 0x1122334455667788ull);
  std::map<std::pair<Kind, u32>, u8> got;
  bool required_first = true, seen_optional = false;
  for (const Entry& e : c.numbers) {
    got[{e.kind, e.number}] = e.flags;
    if (!(e.flags & kRequired)) seen_optional = true;
    else if (seen_optional) required_first = false;
    Uuid u;
    CHECK(rec.R().uuid_of(e.kind, e.number, &u) && u == e.uuid);
  }
  CHECK(required_first);
  CHECK(got.size() == 9);
  CHECK(got[{Kind::Character, 12}] == kRequired && got[{Kind::Chapter, 40}] == kRequired);
  CHECK(got[{Kind::Item, 2001}] == kRequired && got[{Kind::Item, 2004}] == kRequired);
  CHECK(got.count({Kind::Item, 2003}) && got[{Kind::Item, 2003}] == 0);
  CHECK(got.count({Kind::Item, 2005}) && got[{Kind::Item, 2005}] == 0);
  CHECK(got.count({Kind::Enemy, 150}) && got[{Kind::Enemy, 150}] == 0);
  CHECK(!got.count({Kind::Item, 5}) && !got.count({Kind::Enemy, 50}) && !got.count({Kind::Item, 2002}));
  // 2002 (equipped, no UUID) and extension 9100 (no UUID) are unnamed; zero bytes / points are skipped
  CHECK(unnamed.size() == 2);
  CHECK(c.inv.size() == 1 && c.inv[0].item == U(Kind::Item, 20) && c.inv[0].byte == 6);
  CHECK(c.mastery.size() == 1 && c.mastery[0].item == U(Kind::Item, 22) && c.mastery[0].points == 40);

  // resolve against the same run: the identity
  const Map same = Resolve(c, rec.R());
  CHECK(same.identity && same.missing_required.empty() && same.missing_optional.empty());
}

void TestApply() {
  BuildProfile();
  const Run rec = Recording();
  u32 ids1[15] = {}, ids2[15] = {};
  ids1[0] = 2001;
  ids1[1] = 5;
  ids2[2] = 2004;
  ids2[3] = 2003;
  u32 b1 = 0, b2 = 0;
  const u32 len = BuildStream(&b1, &b2, ids1, ids2);
  const Chunk c = Collect(g_base, kH, kS, len, rec.R(), {{9000, 6}, {9001, 7}}, {{9002, 40}}, nullptr);

  // this run: character 13, chapter 41; 2001 <-> 2003 swapped; 2004 is an extension id now (9500); 2005 not installed;
  // extension 9000 is a stock-range id now (2500), 9001 stays an extension (9600), 9002 (mastery) is 2600; enemy
  // 150 -> 155, 160 past the stock array (300), 170 not installed
  Run now;
  now.Add(Kind::Character, 13, 1);
  now.Add(Kind::Chapter, 41, 2);
  now.Add(Kind::Item, 2003, 11);
  now.Add(Kind::Item, 2001, 13);
  now.Add(Kind::Item, 9500, 14);
  now.Add(Kind::Item, 2500, 20);
  now.Add(Kind::Item, 9600, 21);
  now.Add(Kind::Item, 2600, 22);
  now.Add(Kind::Enemy, 155, 31);
  now.Add(Kind::Enemy, 300, 32);
  const Map m = Resolve(c, now.R());
  CHECK(!m.identity);
  CHECK(m.missing_required.empty());
  CHECK(m.missing_optional.size() == 2);  // item 2005, enemy 170
  CHECK(DescribeMissing(m.missing_optional) == "an item, an enemy");

  std::vector<std::pair<u32, u8>> to_ext;
  std::vector<std::pair<u32, u32>> mastery;
  ApplyProfile(g_base, kH, c, m, now.R(), &to_ext, &mastery);
  CHECK(port::L32(g_base, kH + kHCharacter) == 13 && port::L8(g_base, kP + kPCharacter) == 13);
  CHECK(port::L32(g_base, kH + kHChapter) == 41 && port::L8(g_base, kP + kPChapter) == 41);
  CHECK(port::L32(g_base, kP + kPEquip + 0) == 5);
  CHECK(port::L32(g_base, kP + kPEquip + 4) == 2003);
  CHECK(port::L32(g_base, kP + kPEquip + 8) == 2002);  // no UUID: left
  // the inventory: the swap, the official byte left, 2004 -> extension, 2005 dropped, 9000 -> 2500
  CHECK(port::L8(g_base, kP + kPInventory + 5) == 1);
  CHECK(port::L8(g_base, kP + kPInventory + 2003) == 2);
  CHECK(port::L8(g_base, kP + kPInventory + 2001) == 3);
  CHECK(port::L8(g_base, kP + kPInventory + 2004) == 0);
  CHECK(port::L8(g_base, kP + kPInventory + 2005) == 0);
  CHECK(port::L8(g_base, kP + kPInventory + 2500) == 6);
  std::set<std::pair<u32, u8>> ext(to_ext.begin(), to_ext.end());
  CHECK(ext == (std::set<std::pair<u32, u8>>{{9500, 4}, {9600, 7}}));
  CHECK(mastery.size() == 1 && mastery[0] == (std::pair<u32, u32>{2600, 40}));
  // the kills: official left, 150 -> 155, 160 (now 300) and 170 (missing) dropped
  CHECK(port::L32(g_base, kP + kPKills + 4 * 50) == 500);
  CHECK(port::L32(g_base, kP + kPKills + 4 * 150) == 0 && port::L32(g_base, kP + kPKills + 4 * 155) == 15);
  CHECK(port::L32(g_base, kP + kPKills + 4 * 160) == 0 && port::L32(g_base, kP + kPKills + 4 * 170) == 0);

  // the stream
  const u32 n = ApplyStream(g_base, kS, len, m);
  CHECK(n == 3);  // 2001 -> 2003, 2004 -> 9500, 2003 -> 2001
  CHECK(port::L32(g_base, b1) == 2003 && port::L32(g_base, b1 + 4) == 5);
  CHECK(port::L32(g_base, b2 + 8) == 9500 && port::L32(g_base, b2 + 12) == 2001);
  CHECK(port::L32(g_base, b1 + 60) == 7);  // the quantity word left
  // the cut frame's words are not touched
  CHECK(port::L32(g_base, kS + len - 4) == 2001);

  // a required entry missing: the character
  Run gone = now;
  gone.tag_of.erase({Kind::Character, 13});
  const Map g = Resolve(c, gone.R());
  CHECK(g.missing_required.size() == 1 && g.missing_required[0].kind == Kind::Character);
  CHECK(DescribeMissing(g.missing_required) == "its character");
}

// One enemy in two packages has two records with one UUID: each kill count stays at its own record (index_of alone would
// send both to the first).
void TestSameEnemy() {
  Clear();
  Run run;
  run.Add(Kind::Enemy, 236, 50);
  run.Add(Kind::Enemy, 246, 50);
  port::S32(g_base, kP + kPKills + 4 * 236, 9);
  port::S32(g_base, kP + kPKills + 4 * 246, 9);
  const Chunk c = Collect(g_base, kH, kS, 0, run.R(), {}, {}, nullptr);
  const Map m = Resolve(c, run.R());
  EXPECT(c.numbers.size() == 2 && m.identity && m.missing_optional.empty(), "the same run: nothing moves");
  std::vector<std::pair<u32, u8>> ext;
  ApplyProfile(g_base, kH, c, m, run.R(), &ext, nullptr);
  EXPECT(port::L32(g_base, kP + kPKills + 4 * 236) == 9 && port::L32(g_base, kP + kPKills + 4 * 246) == 9, "both counts kept");
}

void TestStock() {
  BuildProfile();
  // only official numbers: no chunk
  port::S8(g_base, kP + kPCharacter, 3);
  port::S8(g_base, kP + kPChapter, 5);
  port::S32(g_base, kP + kPEquip + 4, 7);
  port::S32(g_base, kP + kPEquip + 8, 0);
  for (u32 id = 2000; id < 2010; ++id) port::S8(g_base, kP + kPInventory + id, 0);
  for (u32 r = 100; r < 256; ++r) port::S32(g_base, kP + kPKills + 4 * r, 0);
  std::vector<u8> before(g_base + kH, g_base + kH + kHeaderArea);
  const Chunk c = Collect(g_base, kH, kS, 0, Recording().R(), {}, {}, nullptr);
  CHECK(c.Empty());
  WriteAt(g_base, kH, {});
  CHECK(std::memcmp(before.data(), g_base + kH, kHeaderArea) == 0);
  Chunk back;
  CHECK(ReadAt(g_base, kH, &back, nullptr) == Read::kNone);
}

// The game's character table with these ids (chars/current.h Known).
constexpr u32 kTableObj = 0x82800000, kRecords = 0x82801000;
void Table(std::initializer_list<u32> ids) {
  port::S32(g_base, chars::kTableGlobal, kTableObj);
  port::S32(g_base, kTableObj + chars::kBegin, kRecords);
  u32 at = kRecords;
  for (u32 id : ids) {
    port::S32(g_base, at, id);
    at += chars::kRecBytes;
  }
  port::S32(g_base, kTableObj + chars::kEnd, at);
}

// A mod that is off keeps its numbers for the save, so index_of still finds them: what the replay needs is asked for again.
void TestNotLoaded() {
  BuildProfile();
  const Run run = Recording();
  Chunk c;
  c.numbers = {E(Kind::Chapter, kRequired, 40, 2), E(Kind::Item, kRequired, 2001, 11), E(Kind::Item, 0, 2003, 13)};
  Resolver r = run.R();
  CHECK(Resolve(c, r).missing_required.empty());
  std::set<std::pair<Kind, u32>> off = {{Kind::Item, 2001}, {Kind::Item, 2003}};
  r.loaded = [&](Kind k, u32 n) { return !off.count({k, n}); };
  Map m = Resolve(c, r);
  CHECK(!m.identity && m.missing_required.size() == 1 && m.missing_required[0].number == 2001);
  CHECK(m.missing_optional.empty());  // (an owned item only: its byte stays)
  Run moved = run;  // (the same item under another number)
  moved.tag_of.erase({Kind::Item, 2001});
  moved.Add(Kind::Item, 2050, 11);
  off = {{Kind::Item, 2050}, {Kind::Chapter, 40}};
  Resolver r2 = moved.R();
  r2.loaded = r.loaded;
  m = Resolve(c, r2);
  CHECK(m.missing_required.size() == 2 && DescribeMissing(m.missing_required) == "its chapter, an item");
  // a replay with no chunk, of a mod's chapter
  const Chunk none;
  port::S8(g_base, kP + kPChapter, 40);
  CHECK(!ChapterPlayable(g_base, kH, none, r));
  CHECK(ChapterPlayable(g_base, kH, c, r));  // (named: Resolve says)
  off.clear();
  CHECK(ChapterPlayable(g_base, kH, none, r));
  off = {{Kind::Chapter, 5}};
  port::S8(g_base, kP + kPChapter, 5);
  CHECK(ChapterPlayable(g_base, kH, none, r));  // an official one is the game's business
  // past 255: the header's word has the number, the profile's byte is 1 (an official chapter's)
  const u32 was = port::L32(g_base, kH + kHChapter);
  port::S32(g_base, kH + kHChapter, 700);
  port::S8(g_base, kP + kPChapter, 1);
  CHECK(ChapterPlayable(g_base, kH, none, r));
  off = {{Kind::Chapter, 700}};
  CHECK(!ChapterPlayable(g_base, kH, none, r));
  port::S32(g_base, kH + kHChapter, was);
  // an old replay whose hero wears a mod's item that is gone
  const u32 worn = kP + kPEquip, had = port::L32(g_base, worn);
  port::S32(g_base, worn, 2077);
  port::S32(g_base, worn + 4, 2077);
  off = {{Kind::Item, 2077}};
  const auto gone = EquipGone(g_base, kH, none, r);
  CHECK(gone.size() == 1 && gone[0].kind == Kind::Item && gone[0].number == 2077 && (gone[0].flags & kRequired));
  Chunk names;
  names.numbers = {E(Kind::Item, kRequired, 2077, 11)};
  CHECK(EquipGone(g_base, kH, names, r).empty());  // (named: Resolve says)
  off.clear();
  CHECK(EquipGone(g_base, kH, none, r).empty());
  port::S32(g_base, worn, had);
  port::S32(g_base, worn + 4, 0);
}

// B-fork-replay-list-refuses-removed-level: the list locks a row for a missing official DLC only.
void TestListStatus() {
  const auto official = [](u32 package) { return package == 1 || package == 11 || package == 32; };
  const auto status = [&](u32 s, u32 recorded, u32 here) { return ListStatus(s, recorded, here, official); };
  const u32 julius = 1u << 10, level = 1u << 4, other = 1u << 30;
  CHECK(status(kListNoPackage, julius | level | other, julius) == kListPlayable);  // two levels removed
  CHECK(status(kListNoPackage, julius | level, 0) == kListNoPackage);              // the DLC is missing too
  CHECK(status(kListNoPackage, 0x80000001u, 1) == kListNoPackage);                 // (package 32)
  CHECK(status(kListNoPackage, level, other) == kListPlayable);                    // another one came since
  for (u32 s : {0u, 1u, 3u, 4u}) CHECK(status(s, level, 0) == s);                  // bad, old: the game's verdict stays
}

// The items in the extra slot groups at the recording's start.
void TestGroupItems() {
  BuildProfile();
  const Run rec = Recording();
  std::vector<u32> ids = {77};
  Chunk c = Collect(g_base, kH, kS, 0, rec.R(), {}, {}, nullptr);
  CHECK(!GroupItems(c, rec.R(), &ids) && ids.empty());  // an older build's: it doesn't say
  const size_t before = c.numbers.size();
  SetGroupItems(&c, {}, rec.R());
  CHECK(c.numbers.size() == before && GroupItems(c, rec.R(), &ids) && ids.empty());
  SetGroupItems(&c, {2003, 2003, 2001}, rec.R());  // two of one item count twice
  CHECK(c.numbers.size() == before + 3);
  bool seen_optional = false, required_first = true;
  for (const Entry& e : c.numbers) {
    if (!(e.flags & kRequired)) seen_optional = true;
    else if (seen_optional) required_first = false;
  }
  CHECK(required_first);
  Chunk back;
  std::string why;
  const std::vector<u8> bytes = Encode(c);
  CHECK(Decode(bytes.data(), bytes.size(), &back, &why) == Read::kOk);
  CHECK(GroupItems(back, rec.R(), &ids) && ids == (std::vector<u32>{2003, 2003, 2001}));
  // in another run they have its numbers, and the inventory's bytes move once, by their own entries
  Run now = rec;
  now.tag_of.erase({Kind::Item, 2003});
  now.Add(Kind::Item, 2060, 13);
  CHECK(GroupItems(back, now.R(), &ids) && ids == (std::vector<u32>{2060, 2060, 2001}));
  const u8 byte = port::L8(g_base, kP + kPInventory + 2003);
  CHECK(byte != 0);
  std::vector<std::pair<u32, u8>> ext;
  ApplyProfile(g_base, kH, back, Resolve(back, now.R()), now.R(), &ext, nullptr);
  CHECK(port::L8(g_base, kP + kPInventory + 2060) == byte && port::L8(g_base, kP + kPInventory + 2003) == 0);
  // the mod of one is off: the replay needs it
  Resolver r = rec.R();
  r.loaded = [](Kind k, u32 n) { return k != Kind::Item || n != 2003; };
  CHECK(Resolve(back, r).missing_required.size() >= 2);
}

void TestRunIds() {
  constexpr u32 kFileBuf = kH + 0x10000, kByte = kP + kPCharacter;
  chars::ResetCurrent();
  // recording: the character with run id 0x220 (its low byte is 0x120's too); sub_82477D00's port writes the byte wide
  Run rec;
  rec.Add(Kind::Character, 0x120, 1);
  rec.Add(Kind::Character, 0x220, 2);
  Clear();
  Table({1, 2, 16, 0x120, 0x220});
  chars::PutWideByte(g_base, kByte, 0x220, chars::Narrow::kId);
  port::S32(g_base, kH + kHCharacter, 0x220);
  port::S8(g_base, kP + kPChapter, 5);
  CHECK(port::L8(g_base, kByte) == 0x20);
  Chunk c = Collect(g_base, kH, kS, 0, rec.R(), {}, {}, nullptr);
  CHECK(c.numbers.size() == 1 && c.numbers[0].number == 0x220 && c.numbers[0].uuid == U(Kind::Character, 2));
  CHECK(RecordedCharacter(g_base, kH, c) == 0x220);
  // (in memory, the same run: the identity, the character unchanged)
  {
    const Map same = Resolve(c, rec.R());
    CHECK(same.identity);
    ApplyProfile(g_base, kH, c, same, rec.R(), nullptr, nullptr);
    CHECK(chars::GetWideByte(g_base, kByte) == 0x220);
  }
  // the file: the header area's bytes, the chunk with them
  WriteAt(g_base, kH, Encode(c));
  std::memcpy(g_base + kFileBuf, g_base + kH, kHeaderArea);

  // another run: other mods installed, another order: UUID 2 is 0x121 now, and 0x220 is someone else
  Run now;
  now.Add(Kind::Character, 0x120, 9);
  now.Add(Kind::Character, 0x121, 2);
  now.Add(Kind::Character, 0x220, 8);
  Table({1, 2, 16, 0x120, 0x121, 0x220});
  chars::PutWideByte(g_base, kByte, 0x120, chars::Narrow::kId);  // (the replay played before, in the same buffer)
  Chunk back;
  std::string why;
  CHECK(ReadAt(g_base, kFileBuf, &back, &why) == Read::kOk);
  Map m = Resolve(back, now.R());
  CHECK(m.missing_required.empty() && CharacterPlayable(g_base, kFileBuf, back, now.R(), &m));
  std::memcpy(g_base + kH, g_base + kFileBuf, kHeaderArea);  // (sub_82478AE8)
  chars::ForgetWideByte(kByte);
  ApplyProfile(g_base, kH, back, m, now.R(), nullptr, nullptr);
  CHECK(chars::GetWideByte(g_base, kByte) == 0x121 && port::L8(g_base, kByte) == 0x20);
  CHECK(port::L32(g_base, kH + kHCharacter) == 0x121);
  // saved again from here, it names the same character
  c = Collect(g_base, kH, kS, 0, now.R(), {}, {}, nullptr);
  CHECK(c.numbers.size() == 1 && c.numbers[0].number == 0x121 && c.numbers[0].uuid == U(Kind::Character, 2));

  // not installed here: the load is refused
  Run without;
  without.Add(Kind::Character, 0x220, 8);
  m = Resolve(back, without.R());
  CHECK(m.missing_required.size() == 1 && m.missing_required[0].kind == Kind::Character);

  // a replay of the fork's first phase (the character at 12-15, named by its chunk): as any other
  port::S8(g_base, kFileBuf + kProfile + kPCharacter, 14);
  Chunk old;
  old.numbers = {E(Kind::Character, kRequired, 14, 2)};
  m = Resolve(old, now.R());
  CHECK(CharacterPlayable(g_base, kFileBuf, old, now.R(), &m) && m.missing_required.empty());
  CHECK((m.to[{Kind::Character, 14}]) == 0x121);
  // one with no chunk (a seat's number only): a record with that id; else the character made for the seat; else none
  const Chunk none;
  Resolver r = now.R();
  Map e;
  CHECK(!CharacterPlayable(g_base, kFileBuf, none, r, &e) && e.to.empty());
  r.of_seat = [](u32 seat, u32* run) { return seat == 14 ? (*run = 0x121, true) : false; };
  CHECK(CharacterPlayable(g_base, kFileBuf, none, r, &e) && (e.to[{Kind::Character, 14}]) == 0x121 && !e.identity);
  port::S8(g_base, kByte, 14);
  chars::ForgetWideByte(kByte);
  ApplyProfile(g_base, kH, none, e, r, nullptr, nullptr);
  CHECK(chars::GetWideByte(g_base, kByte) == 0x121);
  Table({1, 2, 14, 16});
  e = Map{};
  CHECK(CharacterPlayable(g_base, kFileBuf, none, r, &e) && e.to.empty());  // (a record no package declares)
  // a byte that names nobody (0x20 with no entry, 0, 17, 0xFF), or a chunk naming another character: refused
  for (u32 b : {0x20u, 0u, 17u, 0xFFu}) {
    port::S8(g_base, kFileBuf + kProfile + kPCharacter, u8(b));
    CHECK(!CharacterPlayable(g_base, kFileBuf, none, r, &e));
    CHECK(!CharacterPlayable(g_base, kFileBuf, old, r, &e));
  }
  // an official one needs no chunk
  port::S8(g_base, kFileBuf + kProfile + kPCharacter, 3);
  CHECK(CharacterPlayable(g_base, kFileBuf, none, r, &e) && e.to.empty());
  chars::ResetCurrent();
}

void TestPast255() {
  BuildProfile();
  // a level past 255: the byte 1, the header's word whole; read back whole, also from a file (nothing kept for its bytes)
  Map past;
  past.to[{Kind::Chapter, 40}] = 700;
  port::S32(g_base, kH + kHChapter, 40), port::S8(g_base, kP + kPChapter, 40);
  std::vector<std::pair<u32, u8>> x;
  std::vector<std::pair<u32, u32>> y;
  ApplyProfile(g_base, kH, Chunk{}, past, Resolver{}, &x, &y);
  CHECK(port::L32(g_base, kH + kHChapter) == 700 && port::L8(g_base, kP + kPChapter) == 1);
  CHECK(RecordedChapter(g_base, kH) == 700);
  // the next replay in the same buffer is of chapter 1, whose byte is what 700 left: it is chapter 1
  port::S32(g_base, kH + kHChapter, 1);
  CHECK(port::L8(g_base, kP + kPChapter) == 1);
  ForgetProfile(kH);
  CHECK(RecordedChapter(g_base, kH) == 1 && hod::chars::GetWideByte(g_base, kP + kPChapter) == 1);
  port::S32(g_base, kH + kHChapter, 700);
  CHECK(RecordedChapter(g_base, kH) == 700);
  port::S32(g_base, kH + kHChapter, 41), port::S8(g_base, kP + kPChapter, 41);
  CHECK(RecordedChapter(g_base, kH) == 41);
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(kH, 0x20000);
  mem.Map(0x82800000, 0x200000);  // (the character table)
  TestCodec();
  TestPast255();
  TestReadRoom();
  TestLook();
  TestColors();
  TestStream();
  TestCollect();
  TestApply();
  TestStock();
  TestSameEnemy();
  TestNotLoaded();
  TestListStatus();
  TestGroupItems();
  TestRunIds();
  if (g_fail) {
    std::printf("test_replay_ids: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_replay_ids: PASS\n");
  return 0;
}
