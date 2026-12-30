// openhod: a character's save rows by UUID, offline (src/hod/chars/rows.h, rows_save.h; OPENHOD_UUID_CONTENT.md §4.5,
// §4c.2; rows T-recomp-fork-uuid-char-rows, T-recomp-fork-chars-unlimited-table).
//
// Rows(id) gives the stock rows' addresses (ids 1-16 only); OHCR's codec round-trips (a newer entry kept raw; short,
// overrunning and miscounted entries refused); the rows follow the character across run ids (kept when it leaves the
// table, filled when it comes, the block cleared between); a non-official equipped item and its mastery are kept by item
// UUID and come back at this run's numbers, one not installed stays with the character and is written back; an
// extension id with no UUID is dropped; a save with no OHCR lends its stock rows 12-15 to their seats only; 300
// characters round-trip through a save write and a load, the never-played ones are not written.
// Whole files (the ported write's and load's steps on a fake file): an old save with a character on a seat, read before
// the table is built; a mod character removed and installed again; what a stock game finds in the file; a save of the
// fork's phase 1; a seat no package declares yet; the selected character by UUID, never a run id in the stock block.
// A second launch in the same process (the SDK's "Restart"): new guest memory, nothing kept from the first but the run ids.
#include "gen_harness.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <vector>

#include "../chars/chars.h"
#include "../chars/rowblocks.h"
#include "../chars/rows.h"
#include "../chars/rows_save.h"
#include "../chars/select.h"
#include "../chars/table_build.h"
#include "../ids/registry.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"

using namespace hod;
namespace ch = hod::chars;
namespace rw = hod::chars::rows;
namespace sm = hod::savemeta;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

u8* g_base = nullptr;
constexpr u32 kModel = ch::kGameData + 4120;

Uuid U(u32 n, u8 kind = 0xC4) {
  Uuid u;
  u.b[0] = kind;
  u.b[1] = u8(n >> 16);  // (the first 4 bytes are a character's name tag: one each)
  u.b[2] = u8(n >> 8);
  u.b[3] = u8(n);
  u.b[12] = u8(n >> 24);
  u.b[13] = u8(n >> 16);
  u.b[14] = u8(n >> 8);
  u.b[15] = u8(n);
  return u;
}
Uuid Item(u32 n) { return U(n, 0x17); }

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }
u32 Get32(u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(g_base + a)); }

// A fake item numbering: official items below 1000; mod items 5000+n <-> Item(n) for installed n; ext ids 0x10000+.
std::map<u32, Uuid> g_items;  // installed mod item id -> UUID
std::map<std::pair<u32, u32>, u32> g_mastery;  // (ch, id) -> points

u32 M(u32 c, u32 id) {
  auto it = g_mastery.find({c, id});
  return it == g_mastery.end() ? 0 : it->second;
}

rw::Hooks FakeHooks() {
  rw::Hooks h;
  h.item_uuid = [](u32 id, Uuid* out) {
    auto it = g_items.find(id);
    if (it == g_items.end()) return false;
    *out = it->second;
    return true;
  };
  h.item_id = [](const Uuid& u, u32* id) {
    for (const auto& [n, v] : g_items)
      if (v == u) {
        *id = n;
        return true;
      }
    return false;
  };
  h.drop_number = [](u32 id) { return id >= 0x10000; };
  h.mastery_of = [](u32, u32 c) {
    std::vector<std::pair<u32, u32>> out;
    for (const auto& [k, p] : g_mastery)
      if (k.first == c && p) out.push_back({k.second, p});
    return out;
  };
  h.mastery_set = [](u32, u32 c, u32 id, u32 p) {
    if (p)
      g_mastery[{c, id}] = p;
    else
      g_mastery.erase({c, id});
  };
  return h;
}

// A row pattern for character `n` (290 bytes), with no item words (equipment zero).
std::vector<u8> Pattern(u32 n) {
  std::vector<u8> r(rw::kRowBytes);
  for (u32 k = 0; k < rw::kRowBytes; ++k) r[k] = u8(n * 13 + k * 3 + 1);
  std::memset(r.data(), 0, 60);
  return r;
}
std::vector<u8> RowsOf(u32 id) {
  std::vector<u8> r(rw::kRowBytes);
  rw::Read(g_base, kModel, id, r.data());
  return r;
}
void SetRows(u32 id, const std::vector<u8>& r) { rw::Write(g_base, kModel, id, r.data()); }
bool Zero(u32 id) {
  const auto r = RowsOf(id);
  return std::all_of(r.begin(), r.end(), [](u8 b) { return b == 0; });
}
u32 EquipAt(u32 id, u32 slot) { return ch::RowEA(g_base, kModel + 0x28 + (id - 1) * 60 + slot * 4, ch::kRowEquip); }
u32 Equip(u32 id, u32 slot) { return Get32(EquipAt(id, slot)); }
void SetEquip(u32 id, u32 slot, u32 v) { Put32(EquipAt(id, slot), v); }
u32 PlayAt(u32 id) { return ch::RowEA(g_base, kModel + 0x2478 + (id - 1) * 4, ch::kRowPlay); }

// Run ids with a zeroed block each (the game side gives them: chars_game.cpp).
constexpr u32 kBlocks = 0x70100000, kStride = 320, kMaxBlocks = 400;
void Blocks(u32 n) {
  ch::ClearRowBlocks();
  std::memset(g_base + kBlocks, 0, kMaxBlocks * kStride);
  for (u32 i = 0; i < n; ++i) ch::SetRowBlock(ch::RunIdAt(i), kBlocks + i * kStride);
}
constexpr u32 R0 = ch::RunIdAt(0), R1 = ch::RunIdAt(1), R2 = ch::RunIdAt(2);

void TestRowsAddresses() {
  u32 a[9];
  CHECK(rw::Rows(1, a) && a[0] == 0x28 && a[6] == 0x2638 && a[8] == 0x32C9);
  CHECK(rw::Rows(12, a) && a[0] == 0x28 + 11 * 60 && a[1] == 0x2478 + 44 && a[4] == 0x2538 + 165 &&
        a[6] == 0x2638 + 11 * 200 && a[8] == 0x32C8 + 12);
  CHECK(rw::Rows(16, a));
  CHECK(!rw::Rows(0, a) && !rw::Rows(17, a));
  u32 sum = 0;
  for (const auto& f : rw::kFields) sum += f.bytes;
  CHECK(sum == rw::kRowBytes);
  CHECK(rw::kMasteryAt == 88);
}

void TestCodec() {
  std::map<Uuid, rw::Entry> m;
  rw::Entry a;
  a.rows = Pattern(1);
  a.equips = {{3, Item(7)}, {14, Item(9)}};
  a.mastery = {{Item(7), 500}};
  m[U(1)] = a;
  rw::Entry raw;
  raw.raw_version = 9;
  raw.raw = {1, 2, 3};
  m[U(2)] = raw;
  m[U(3)].rows = Pattern(3);
  const auto bytes = rw::Encode(m);
  std::map<Uuid, rw::Entry> back;
  std::string why;
  CHECK(rw::Decode(bytes.data(), bytes.size(), &back, &why));
  CHECK(back.size() == 3);
  CHECK(back[U(1)].rows == a.rows && back[U(1)].equips == a.equips && back[U(1)].mastery == a.mastery);
  CHECK(back[U(2)].raw_version == 9 && back[U(2)].raw == raw.raw);
  CHECK(back[U(3)].rows == Pattern(3) && back[U(3)].equips.empty());
  CHECK(rw::Encode(back) == bytes);
  // refused: a short header, an entry past the chunk, a miscounted mastery list, version 0
  CHECK(!rw::Decode(bytes.data(), 10, &back, &why));
  CHECK(!rw::Decode(bytes.data(), bytes.size() - 1, &back, &why));
  auto bad = bytes;
  bad[22 + rw::kRowBytes] = 200;  // (the first entry's equip count: past its length)
  CHECK(!rw::Decode(bad.data(), bad.size(), &back, &why));
  auto v0 = bytes;
  v0[16] = v0[17] = 0;
  CHECK(!rw::Decode(v0.data(), v0.size(), &back, &why));
  // the same character twice: the first kept
  std::map<Uuid, rw::Entry> one;
  one[U(5)].rows = Pattern(5);
  auto twice = rw::Encode(one);
  one[U(5)].rows = Pattern(6);
  const auto second = rw::Encode(one);
  twice.insert(twice.end(), second.begin(), second.end());
  CHECK(rw::Decode(twice.data(), twice.size(), &back, &why) && back.size() == 1 && back[U(5)].rows == Pattern(5));
}

void TestFollowsRunIds() {
  std::memset(g_base + kModel, 0, 0x3B00);
  Blocks(3);
  g_items = {{5007, Item(7)}, {5009, Item(9)}};
  g_mastery.clear();
  rw::Store s;
  s.SetHooks(FakeHooks());
  s.Reset(false);
  rw::Entry a;
  a.rows = Pattern(1);
  a.equips = {{2, Item(7)}, {5, Item(8)}};  // (item 8 not installed)
  a.mastery = {{Item(9), 1234}, {Item(8), 77}};
  std::map<Uuid, rw::Entry> file;
  file[U(1)] = a;
  s.Put(file);
  // A at the first run id: its rows, item 7 at this run's number 5007, item 8 kept aside, mastery of 9 in the store
  s.Sync(g_base, kModel, {{R0, U(1)}}, nullptr);
  auto want = Pattern(1);
  std::vector<u8> got = RowsOf(R0);
  CHECK(Equip(R0, 2) == 5007 && Equip(R0, 5) == 0);
  SetEquip(R0, 2, 0);
  CHECK(RowsOf(R0) == want);
  SetEquip(R0, 2, 5007);
  CHECK(M(R0, 5009) == 1234 && !g_mastery.count(std::make_pair(R0, 5008u)));
  Uuid at;
  CHECK(s.At(R0, &at) && at == U(1));
  // the game plays: equips an official item in slot 0 and a mod item 9 in slot 6, an extension id with no UUID in slot
  // 7, adds mastery
  SetEquip(R0, 0, 42);
  SetEquip(R0, 6, 5009);
  SetEquip(R0, 7, 0x10005);
  g_mastery[std::make_pair(R0, 5007u)] = 10;
  Put32(PlayAt(R0), 3600);  // (play time)
  // A moves to another run id, B takes its place (no rows stored: zeros)
  s.Sync(g_base, kModel, {{R0, U(2)}, {R1, U(1)}}, nullptr);
  CHECK(Zero(R0));
  CHECK(!g_mastery.count(std::make_pair(R0, 5009u)) && !g_mastery.count(std::make_pair(R0, 5007u)));
  CHECK(Equip(R1, 0) == 42 && Equip(R1, 2) == 5007 && Equip(R1, 6) == 5009 && Equip(R1, 7) == 0 && Equip(R1, 5) == 0);
  CHECK(Get32(PlayAt(R1)) == 3600);
  CHECK(M(R1, 5009) == 1234 && M(R1, 5007) == 10);
  // A unloaded: kept (item 8 and its mastery still with it), its block cleared
  s.Sync(g_base, kModel, {{R0, U(2)}}, nullptr);
  CHECK(Zero(R1) && g_mastery.size() == 0);
  rw::Entry e;
  CHECK(s.Get(U(1), &e));
  auto has_eq = [&](u8 slot, const Uuid& u) {
    return std::find(e.equips.begin(), e.equips.end(), std::make_pair(slot, u)) != e.equips.end();
  };
  CHECK(has_eq(2, Item(7)) && has_eq(6, Item(9)) && has_eq(5, Item(8)) && e.equips.size() == 3);
  CHECK(e.mastery.size() == 3);
  CHECK(Get32(PlayAt(R1)) == 0);
  // item 8 installed now (as 5008): A comes back at a third run id with it
  g_items[5008] = Item(8);
  s.Sync(g_base, kModel, {{R0, U(2)}, {R2, U(1)}}, nullptr);
  CHECK(Equip(R2, 5) == 5008 && Equip(R2, 0) == 42 && M(R2, 5008) == 77);
}

// An equipped mod item whose mod is off: the bare hand the game gives an empty hand does not replace it, an item chosen
// does, and TakePending hands it over once.
void TestKeptEquips() {
  std::memset(g_base + kModel, 0, 0x3B00);
  Blocks(2);
  g_items = {};
  g_mastery.clear();
  rw::Store s;
  s.SetHooks(FakeHooks());
  s.Reset(false);
  rw::Entry a;
  a.rows = Pattern(1);
  a.equips = {{0, Item(7)}, {1, Item(8)}, {8, Item(9)}};
  s.Put({{U(1), a}});
  CHECK(s.TakePending(U(1), 8).IsNil());  // (not filled yet: the entry holds everything)
  s.Sync(g_base, kModel, {{R0, U(1)}}, nullptr);
  CHECK(Equip(R0, 0) == 0 && Equip(R0, 1) == 0);
  SetEquip(R0, 0, rw::kBareHand);  // a stage starts
  SetEquip(R0, 1, 42);             // the player picks a shield
  std::map<Uuid, rw::Entry> out;
  std::string why;
  std::vector<u8> chunk = s.WriteChunk(g_base, kModel);
  CHECK(rw::Decode(chunk.data(), chunk.size(), &out, &why) && out[U(1)].equips.size() == 2);
  CHECK(Equip(R0, 0) == rw::kBareHand);  // (a save changes nothing live)
  // the next run, the mod on
  g_items = {{5007, Item(7)}, {5008, Item(8)}, {5009, Item(9)}};
  Blocks(2);
  s.Reset(false);
  s.Put(out);
  s.Sync(g_base, kModel, {{R0, U(1)}}, nullptr);
  CHECK(Equip(R0, 0) == 5007 && Equip(R0, 1) == 42 && Equip(R0, 8) == 5009);
  // taken off by the player with the mod on: the bare hand stays
  SetEquip(R0, 0, rw::kBareHand);
  chunk = s.WriteChunk(g_base, kModel);
  out.clear();
  CHECK(rw::Decode(chunk.data(), chunk.size(), &out, &why) && out[U(1)].equips.size() == 1);
  // off again: slot 8's item is handed over once
  g_items = {};
  Blocks(2);
  s.Reset(false);
  s.Put(out);
  s.Sync(g_base, kModel, {{R0, U(1)}}, nullptr);
  CHECK(s.TakePending(U(2), 8).IsNil() && s.TakePending(U(1), 9).IsNil());
  CHECK(s.TakePending(U(1), 8) == Item(9) && s.TakePending(U(1), 8).IsNil());
}

// The seats of a save with no OHCR: stock row 12-15 goes to the character whose def id is that id, once; any other
// character starts from zeros; a seat whose character is not installed keeps its rows until it is.
void TestLegacySeats() {
  std::memset(g_base + kModel, 0, 0x3B00);
  Blocks(3);
  g_items = {{5007, Item(7)}};
  g_mastery.clear();
  SetRows(12, Pattern(12));
  SetRows(13, Pattern(13));
  SetEquip(13, 2, 208);  // (a mod item, by the number of the run that wrote the file: item 7)
  SetEquip(13, 3, 99);   // (an official item)
  auto hooks = FakeHooks();
  hooks.file_item_uuid = [](u32 id, Uuid* out) {
    *out = Item(7);
    return id == 208;
  };
  const std::vector<u8> stock(g_base + kModel, g_base + kModel + 0x3B00);
  rw::Store s;
  s.SetHooks(hooks);
  s.Reset(true);
  const auto def_of = [](const Uuid& u, u32* d) {
    *d = u == U(1) ? 12 : u == U(2) ? 14 : u == U(3) ? 13 : 32;
    return true;
  };
  s.Sync(g_base, kModel, {}, def_of);  // (the load, before the table is built: no character yet)
  s.Sync(g_base, kModel, {{R0, U(1)}, {R1, U(2)}}, def_of);
  CHECK(RowsOf(R0) == Pattern(12));  // (its seat)
  CHECK(Zero(R1));                   // (seat 14: nothing there)
  CHECK(std::memcmp(stock.data(), g_base + kModel, stock.size()) == 0);  // (copied: the stock rows as they were)
  CHECK(!s.Has(rw::SeatUuid(12)) && s.Has(rw::SeatUuid(13)));
  // written: U(1), and seat 13 for a character that is not installed; not U(2), which was never played
  const auto chunk = s.WriteChunk(g_base, kModel);
  std::map<Uuid, rw::Entry> file;
  std::string why;
  CHECK(rw::Decode(chunk.data(), chunk.size(), &file, &why));
  CHECK(file.size() == 2 && file.count(U(1)) && file.count(rw::SeatUuid(13)));
  // a later run: the file has an OHCR, the stock row 13 is someone else's by now; seat 13's character is installed
  std::memset(g_base + kModel, 0xEE, 0x3B00);
  Blocks(3);
  rw::Store r;
  r.SetHooks(hooks);
  r.Reset(false);
  r.Put(file);
  r.Sync(g_base, kModel, {{R0, U(3)}, {R2, U(1)}}, def_of);
  CHECK(RowsOf(R2) == Pattern(12));
  CHECK(Equip(R0, 2) == 5007 && Equip(R0, 3) == 99);
  SetEquip(R0, 2, 0);
  SetEquip(R0, 3, 0);
  CHECK(RowsOf(R0) == Pattern(13));
  CHECK(!r.Has(rw::SeatUuid(13)));
  // with OHCR the stock rows 12-15 are nobody's: a seat with no entry starts from zeros
  rw::Store z;
  z.SetHooks(hooks);
  z.Reset(false);
  z.Sync(g_base, kModel, {{R0, U(1)}}, def_of);
  CHECK(Zero(R0));
  // a character that has an entry keeps it, whatever the seat holds
  std::memset(g_base + kModel, 0, 0x3B00);
  SetRows(12, Pattern(12));
  rw::Store k;
  k.SetHooks(hooks);
  k.Reset(true);
  std::map<Uuid, rw::Entry> own;
  own[U(1)].rows = Pattern(40);
  k.Put(own);
  Blocks(1);
  k.Sync(g_base, kModel, {{R0, U(1)}}, def_of);
  CHECK(RowsOf(R0) == Pattern(40) && k.Has(rw::SeatUuid(12)));
  // only seats, with stock numbers only: the stock block holds them already, no chunk
  rw::Store q;
  q.SetHooks(hooks);
  q.Reset(true);
  q.Sync(g_base, kModel, {}, def_of);
  CHECK(q.Size() == 1 && q.WriteChunk(g_base, kModel).empty());
  SetEquip(12, 2, 208);  // (a mod item in it: its number means nothing to the next run, so the chunk)
  q.Reset(true);
  CHECK(!q.WriteChunk(g_base, kModel).empty());
}

// A character with no block (the heap had none): never touched, its entry written back as the file had it.
void TestNoBlock() {
  std::memset(g_base + kModel, 0, 0x3B00);
  Blocks(1);
  g_items.clear();
  g_mastery.clear();
  rw::Store s;
  s.SetHooks(FakeHooks());
  s.Reset(false);
  std::map<Uuid, rw::Entry> file;
  file[U(2)].rows = Pattern(2);
  s.Put(file);
  s.Sync(g_base, kModel, {{R0, U(1)}, {R1, U(2)}}, nullptr);
  Uuid at;
  CHECK(s.At(R0, &at) && !s.At(R1, &at));
  std::string why;
  const auto chunk = s.WriteChunk(g_base, kModel);
  CHECK(rw::Decode(chunk.data(), chunk.size(), &file, &why) && file.size() == 1 && file[U(2)].rows == Pattern(2));
}

// Run ids past 16 with blocks of their own (rowblocks.h, OPENHOD_UUID_CONTENT.md §4c.2 "Rows"): RowEA sends a stock
// address of such an id to its block, leaves ids 1-16 and ids with no block alone; 300 characters, all loaded at once,
// each in its own block, written to OHCR and read back into fresh blocks; the stock rows untouched.
void TestBlocks() {
  std::memset(g_base + kModel, 0, 0x3B00);
  ch::ClearRowBlocks();
  // RowEA, every field
  ch::SetRowBlock(0x120, kBlocks);
  for (u32 f = 0; f < 9; ++f) {
    const auto& at = ch::kRowFieldAt[f];
    const auto F = static_cast<ch::RowField>(f);
    for (u32 id : {1u, 12u, 16u}) {
      const u32 ea = kModel + at.model_off + (id - 1) * at.bytes + at.bytes - 1;
      CHECK(ch::RowEA(g_base, ea, F) == ea);
    }
    const u32 inner = at.bytes > 1 ? at.bytes / 2 : 0;
    CHECK(ch::RowEA(g_base, kModel + at.model_off + 0x11F * at.bytes + inner, F) == kBlocks + at.block_off + inner);
    const u32 none = kModel + at.model_off + 0x120 * at.bytes + inner;  // (id 0x121: no block)
    CHECK(ch::RowEA(g_base, none, F) == none);
    CHECK(ch::RowEA(g_base, kModel + at.model_off - 4, F) == kModel + at.model_off - 4);  // (below the field)
  }
  ch::ClearRowBlocks();
  CHECK(ch::RowEA(g_base, kModel + 0x28 + 0x11F * 60, ch::kRowEquip) == kModel + 0x28 + 0x11F * 60);
  // 300 characters
  constexpr u32 kN = 300;
  Blocks(kN);
  g_items.clear();
  g_mastery.clear();
  rw::Store s;
  s.SetHooks(FakeHooks());
  s.Reset(false);
  std::vector<std::pair<u32, Uuid>> loaded;
  for (u32 i = 0; i < kN; ++i) loaded.push_back({ch::RunIdAt(i), U(1000 + i)});
  s.Sync(g_base, kModel, loaded, nullptr);
  for (u32 i = 0; i < kN; ++i) {
    CHECK(Zero(ch::RunIdAt(i)));
    SetRows(ch::RunIdAt(i), Pattern(1000 + i));
  }
  for (u32 i = 0; i < kN; ++i) CHECK(std::memcmp(g_base + kBlocks + i * kStride, Pattern(1000 + i).data(), 290) == 0);
  for (u32 id = 1; id <= 16; ++id) CHECK(Zero(id));  // (the stock rows: not touched)
  const auto chunk = s.WriteChunk(g_base, kModel);
  std::map<Uuid, rw::Entry> file;
  std::string why;
  CHECK(rw::Decode(chunk.data(), chunk.size(), &file, &why));
  CHECK(file.size() == kN);
  for (u32 i = 0; i < kN; ++i)  // (half of them never played: not written, zeros again after the load)
    if (i & 1) SetRows(ch::RunIdAt(i), std::vector<u8>(rw::kRowBytes, 0));
  const auto half = s.WriteChunk(g_base, kModel);
  CHECK(rw::Decode(half.data(), half.size(), &file, &why) && file.size() == kN / 2);
  std::memset(g_base + kBlocks, 0xEE, kN * kStride);  // (fresh blocks: whatever the heap had)
  rw::Store r;
  r.SetHooks(FakeHooks());
  r.Reset(false);
  r.Put(file);
  r.Sync(g_base, kModel, loaded, nullptr);
  u32 same = 0;
  for (u32 i = 0; i < kN; ++i) same += i & 1 ? Zero(ch::RunIdAt(i)) : RowsOf(ch::RunIdAt(i)) == Pattern(1000 + i);
  CHECK(same == kN);
  CHECK(r.Size() == kN / 2);
  ch::ClearRowBlocks();
  std::printf("test_char_rows: blocks: RowEA on 9 fields, %u characters round trip through OHCR\n", kN);
}

// ---- whole files: the ported write's and load's steps, the roster, the store and OHMT together ----

constexpr u32 kTable = 0x70000000, kRecs = 0x70010000, kFileStack = 0x70200000, kHandle = 0x1234, kCount = kFileStack + 64;
std::vector<u8> g_file;
size_t g_pos = 0;
u32 g_writes = 0, g_fail_write = 0;

// The game's build of the table: the official records, then the def files given ({def id, UUID}; nil: no package
// declares it), then what is done around it (table_build.h).
struct Def {
  u32 def;
  Uuid u;
};
u32 g_next_chunk = kBlocks, g_chunks_end = kBlocks + kMaxBlocks * kStride;  // (the runtime's system heap)
ch::build::Result Build(const std::vector<Def>& defs) {
  Put32(ch::kTableGlobal, kTable);
  Put32(kTable + ch::kBegin, kRecs);
  Put32(kTable + ch::kCapEnd, kRecs + 64 * ch::kRecBytes);
  if (!Get32(kTable + ch::kEnd)) Put32(kTable + ch::kEnd, kRecs);
  ch::build::Before(g_base);
  std::memset(g_base + kRecs, 0, 64 * ch::kRecBytes);
  std::vector<u32> ids = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
  std::vector<ch::build::Record> made;
  for (const Def& d : defs) {
    if (d.u.IsNil()) {
      ids.push_back(d.def);
    } else {
      made.push_back({ch::kBuildIdFirst + u32(made.size()), d.def, d.u});
      ids.push_back(made.back().id);
    }
  }
  std::sort(ids.begin(), ids.end());
  for (size_t i = 0; i < ids.size(); ++i) Put32(kRecs + u32(i) * ch::kRecBytes, ids[i]);
  Put32(kTable + ch::kEnd, kRecs + u32(ids.size()) * ch::kRecBytes);
  return ch::build::After(g_base, made, [](u32 bytes) -> u32 {
    if (g_next_chunk + bytes > g_chunks_end) return 0;
    const u32 at = g_next_chunk;
    g_next_chunk += bytes;
    return at;
  });
}
u32 RunOf(const Uuid& u) {
  u32 run = 0;
  ch::Global().Lookup(u, &run);
  return run;
}
u32 Selected() { return ch::GetWideByte(g_base, kModel + rw::kSelected); }
void Select(u32 id) { ch::PutWideByte(g_base, kModel + rw::kSelected, id, ch::Narrow::kId); }

bool WriteFileNow() {
  PPCContext ctx = gen_harness::NewContext(kFileStack);
  g_file.clear();
  g_writes = 0;
  const std::vector<u8> model(g_base + kModel, g_base + kModel + savefile::kStockSize);
  const u32 area = savefile::PrepareWrite(g_base, kModel);
  ctx.r3.u64 = kHandle;
  ctx.r4.u64 = kModel;
  ctx.r5.u64 = savefile::kStockSize;
  ctx.r6.u64 = kCount;
  ctx.r7.u64 = 0;
  Put32(kCount, 0);
  savefile::WriteStock(ctx, g_base);
  CHECK(ctx.r1.u32 == kFileStack);
  CHECK(std::memcmp(model.data(), g_base + kModel, model.size()) == 0);  // (the write leaves the model alone)
  if (ctx.r3.u32 == 0) return false;
  CHECK(Get32(kCount) == savefile::kStockSize && g_file.size() == savefile::kStockSize);
  // (a stock game's view: the model byte for byte, with an official character or a seat in use selected)
  std::vector<u8> want = model;
  want[rw::kSelected] = g_file[rw::kSelected];
  CHECK(want == g_file);
  CHECK(savefile::WriteArea(ctx, g_base, kHandle) && g_file.size() == savefile::kStockSize + area);
  return true;
}
void LoadFile(const std::vector<u8>& f) {
  PPCContext ctx = gen_harness::NewContext(kFileStack);
  g_file = f;
  std::memcpy(g_base + kModel, f.data(), savefile::kStockSize);
  g_pos = savefile::kStockSize;
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
  CHECK(!savefile::Refused());
}
bool ChunkOf(const std::vector<u8>& f, const char (&tag)[5], std::vector<u8>* out) {
  savefile::Area a;
  std::string why;
  if (f.size() == savefile::kStockSize) return false;
  CHECK(savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, &a, &why));
  for (const auto& c : a.chunks)
    if (c.tag == savefile::Tag(tag)) {
      *out = c.data;
      return true;
    }
  return false;
}
std::map<Uuid, rw::Entry> Entries(const std::vector<u8>& f) {
  std::vector<u8> d;
  std::map<Uuid, rw::Entry> m;
  std::string why;
  if (ChunkOf(f, "OHCR", &d)) CHECK(rw::Decode(d.data(), d.size(), &m, &why));
  return m;
}
Uuid SelectedIn(const std::vector<u8>& f) {
  std::vector<u8> d;
  sm::Meta m;
  std::string why;
  if (ChunkOf(f, "OHMT", &d)) CHECK(sm::Decode(d.data(), d.size(), &m, &why));
  return m.selected_character;
}

void TestFiles() {
  const Uuid A = U(501), B = U(502), C = U(503), D = U(504);
  std::memset(g_base + kModel, 0, 0x3B00);
  Put32(ch::kTableGlobal, 0);
  Blocks(0);
  ch::ResetCurrent();
  g_items = {{5007, Item(7)}};
  g_mastery.clear();
  auto hooks = FakeHooks();
  hooks.seat_in_use = [](u8* base, u32 seat) { return ch::PositionOf(base, seat) >= 0; };
  rw::Global().SetHooks(hooks);
  rw::ArmSave();

  // 1. an old save: no area, a character on seat 12 (selected) and one on seat 13; read before the table is built
  SetRows(5, Pattern(5));
  SetRows(12, Pattern(12));
  SetRows(13, Pattern(13));
  g_base[kModel + rw::kSelected] = 12;
  const std::vector<u8> old(g_base + kModel, g_base + kModel + savefile::kStockSize);
  LoadFile(old);
  CHECK(rw::SelectedPending() && Selected() == 12);
  CHECK(WriteFileNow() && g_file.size() == savefile::kStockSize);  // (written before the build: still a stock save)
  CHECK(g_file == old);  // (the seat it selects too)
  LoadFile(old);
  // (sub_822244B0 with no table: no record, so 0 goes to the current character and to the model's byte)
  Select(0);
  ch::SetCurrentId(g_base, ch::kGameData, 0);
  CHECK(WriteFileNow() && g_file == old);  // (written now: the seat the load is waiting for, not 0 or Soma)
  Build({{12, A}, {32, B}});  // (seat 13's character C is not installed)
  const u32 a = RunOf(A), b = RunOf(B);
  CHECK(ch::IsRosterId(a) && ch::IsRosterId(b) && a != b);
  CHECK(RowsOf(a) == Pattern(12) && Zero(b));
  CHECK(Selected() == a && g_base[kModel + rw::kSelected] == ch::kNarrowId && !rw::SelectedPending());
  CHECK(ch::CurrentId(g_base) == a && g_base[ch::kGameData + ch::kCurId + 1] == Pattern(12)[289]);  // (its colour)

  // 2. written: the stock block names an official character, OHMT and OHCR the mod's
  SetRows(b, Pattern(77));
  CHECK(WriteFileNow());
  const std::vector<u8> f2 = g_file;
  CHECK(f2[rw::kSelected] == 1 && SelectedIn(f2) == A);
  auto e = Entries(f2);
  CHECK(e.size() == 3 && e[A].rows == Pattern(12) && e[B].rows == Pattern(77) && e[rw::SeatUuid(13)].rows == Pattern(13));
  CHECK(std::memcmp(&f2[0x28], &old[0x28], 16 * 60) == 0);  // (the stock rows: as the old save had them)

  // 3. read again while the table stands: the wide selection at once
  std::memset(g_base + kModel, 0xEE, 0x3B00);
  std::memset(g_base + kBlocks, 0xEE, kMaxBlocks * kStride);
  LoadFile(f2);
  CHECK(Selected() == a && !rw::SelectedPending() && RowsOf(a) == Pattern(12) && RowsOf(b) == Pattern(77));

  // 4. A removed, the save loaded and written, A installed again: nothing of it lost; seat 13's character comes too
  Build({{32, B}});
  LoadFile(f2);
  CHECK(Selected() == 1 && RowsOf(b) == Pattern(77));
  CHECK(WriteFileNow());
  const std::vector<u8> f4 = g_file;
  e = Entries(f4);
  CHECK(f4[rw::kSelected] == 1 && SelectedIn(f4).IsNil() && e.size() == 3 && e[A].rows == Pattern(12));
  LoadFile(f4);
  Build({{12, A}, {32, B}, {13, C}});
  CHECK(RunOf(A) == a && RunOf(B) == b && RowsOf(a) == Pattern(12) && RowsOf(b) == Pattern(77));
  CHECK(RowsOf(RunOf(C)) == Pattern(13));
  // (and removed with the save in memory: what it did since the load is kept)
  SetRows(a, Pattern(90));
  Build({{32, B}, {13, C}});
  CHECK(WriteFileNow() && Entries(g_file)[A].rows == Pattern(90));
  Build({{12, A}, {32, B}, {13, C}});
  CHECK(RowsOf(a) == Pattern(90));

  // 5. a stock game's view of f2 (its 15,104 bytes), saved by it: an official character, the old seat rows
  LoadFile(std::vector<u8>(f2.begin(), f2.begin() + savefile::kStockSize));
  CHECK(Selected() == 1 && RowsOf(5) == Pattern(5) && RowsOf(a) == Pattern(12) && RowsOf(RunOf(C)) == Pattern(13) &&
        Zero(b));

  // 6. a save of the fork's phase 1: B was played at run id 13 and is selected; row 13 is B's copy, not seat 13's
  {
    std::vector<u8> f(savefile::kStockSize, 0);
    std::memset(g_base + kModel, 0, 0x3B00);
    SetRows(13, Pattern(60));
    g_base[kModel + rw::kSelected] = 13;
    std::memcpy(f.data(), g_base + kModel, f.size());
    savefile::Area area;
    sm::Meta m;
    m.selected_character = B;
    area.chunks.push_back({savefile::Tag("OHMT"), 1, 1, sm::Encode(m)});
    std::map<Uuid, rw::Entry> in;
    in[B].rows = Pattern(60);
    in[D].raw_version = 2;  // (an entry of a newer build)
    in[D].raw = {1, 2, 3};
    area.chunks.push_back({savefile::Tag("OHCR"), 1, 0, rw::Encode(in)});
    const auto tail = savefile::Serialize(area);
    f.insert(f.end(), tail.begin(), tail.end());
    LoadFile(f);
    CHECK(Selected() == b && RowsOf(b) == Pattern(60) && Zero(RunOf(C)) && Zero(a));
    CHECK(WriteFileNow() && g_file[rw::kSelected] == 1 && SelectedIn(g_file) == B);
    e = Entries(g_file);
    CHECK(e.size() == 2 && e[B].rows == Pattern(60) && e[D].raw_version == 2 && e[D].raw.size() == 3);
  }

  // 7. the game's reset (a new save): every block empty, nothing written for anyone; a mod character picked before it
  // ever has rows is still named (OHMT alone)
  std::memset(g_base + kModel, 0, 0x3B00);
  Select(1);
  savefile::AfterReset(g_base, kModel);
  CHECK(Zero(a) && Zero(b) && rw::Global().Size() == 0);
  CHECK(WriteFileNow() && g_file.size() == savefile::kStockSize && g_writes == 1);  // (byte for byte the game's write)
  Select(b);
  CHECK(WriteFileNow() && g_file[rw::kSelected] == 1 && SelectedIn(g_file) == B && Entries(g_file).empty());
  LoadFile(g_file);
  CHECK(Selected() == b);

  // 8. a seat no package declares: its record keeps id 14, its stock row and its byte in the file; when a package
  // declares it later, its character has the rows, though others have OHCR entries by then
  Build({{14, Uuid{}}, {32, B}});
  SetRows(14, Pattern(14));
  SetRows(b, Pattern(61));
  Select(14);
  CHECK(WriteFileNow() && g_file[rw::kSelected] == 14 && SelectedIn(g_file).IsNil());
  const std::vector<u8> f8 = g_file;
  LoadFile(f8);
  CHECK(Selected() == 14 && RowsOf(14) == Pattern(14) && !rw::SelectedPending());
  Build({{14, D}, {32, B}});
  LoadFile(f8);
  CHECK(RowsOf(RunOf(D)) == Pattern(14) && Selected() == RunOf(D));

  // 9. a failed write of the stock block is reported, in each of its parts
  for (g_fail_write = 1; g_fail_write <= 3; ++g_fail_write) CHECK(!WriteFileNow());
  g_fail_write = 0;
  // (a run id whose character is gone is never written)
  Build({{32, B}});
  CHECK(WriteFileNow() && g_file[rw::kSelected] == 1 && SelectedIn(g_file).IsNil());
  // an official selection: the game's own single write
  Select(7);
  CHECK(WriteFileNow() && g_file[rw::kSelected] == 7 && g_writes >= 1 && SelectedIn(g_file).IsNil());
  ch::build::NewLaunch();
  savefile::ResetForTest();
  std::printf("test_char_rows: files: ok\n");
}

// The SDK's "Restart": the title starts again in this process with new guest memory. The blocks are at other addresses
// there, and what was at the old ones belongs to someone else.
constexpr u32 kBlocks2 = 0x70300000;
void MapMemory(gen_harness::GuestMem& m) {
  m.Map(0x82910000, 0x30000);
  m.Map(kTable, 0x10000);
  m.Map(kRecs, 0x60000);
  m.Map(kBlocks, 0x20000);
  m.Map(kBlocks2, 0x20000);
  m.Map(kFileStack - 0x10000, 0x20000);
}
void TestRestart() {
  const Uuid A = U(601), B = U(602), C = U(603), D = U(604);
  u8* const first = g_base;
  std::memset(g_base + kModel, 0, 0x3B00);
  Put32(ch::kTableGlobal, 0);
  Put32(kTable + ch::kEnd, 0);
  g_next_chunk = kBlocks;
  g_items = {{5007, Item(7)}};
  g_mastery.clear();
  rw::Global().SetHooks(FakeHooks());
  rw::ArmSave();

  // launch 1: A and B play, B is selected and current; saved. A second record of A is set aside. A select is open.
  savefile::AfterReset(g_base, kModel);
  Build({{32, A}, {32, B}, {32, A}});
  CHECK(ch::Global().AsideCount() == 1);
  const u32 a = RunOf(A), b = RunOf(B);
  SetRows(a, Pattern(1));
  SetRows(b, Pattern(2));
  SetEquip(b, 3, 5007);
  Select(b);
  ch::SetCurrentId(g_base, ch::kGameData, b);
  CHECK(Selected() == b && ch::CurrentId(g_base) == b);
  CHECK(WriteFileNow() && SelectedIn(g_file) == B);
  const std::vector<u8> saved = g_file;
  const u32 old_block = ch::RowBlock(b);
  CHECK(old_block >= kBlocks && old_block < kBlocks + kMaxBlocks * kStride);
  ch::select::Make(0x71000000).block = 0x72000000;

  // launch 2, its blocks elsewhere: where they were there is something else now
  gen_harness::GuestMem again;
  MapMemory(again);
  g_base = again.base();
  std::memset(g_base + kBlocks, 0xEE, kMaxBlocks * kStride);
  g_next_chunk = kBlocks2;
  g_chunks_end = kBlocks2 + kMaxBlocks * kStride;
  const u32 gen = ch::Global().Generation();
  ch::build::NewLaunch();
  CHECK(!ch::Global().Built() && ch::Global().All().empty() && ch::Global().AsideCount() == 0);
  CHECK(ch::Global().Generation() != gen && RunOf(B) == 0 && rw::Global().Size() == 0 && !rw::SelectedPending());
  CHECK(ch::RowBlocks().empty() && !ch::select::Find(0x71000000));  // (its block is not freed in the new heap)
  g_base[ch::kGameData + ch::kCurId] = ch::kNarrowId;  // (the byte the last launch left there: no wide value for it)
  CHECK(ch::CurrentId(g_base) == ch::kNarrowId);
  g_base[kModel + rw::kSelected] = ch::kNarrowId;
  CHECK(Selected() == ch::kNarrowId);

  // the save is read before the first build, as at any start: the selection waits, and a write still names it
  LoadFile(saved);
  CHECK(rw::SelectedPending());
  CHECK(WriteFileNow() && SelectedIn(g_file) == B && Entries(g_file)[B].rows == Entries(saved)[B].rows);
  LoadFile(saved);
  Select(0);
  ch::SetCurrentId(g_base, ch::kGameData, 0);
  // (C before the others: another order gives no other run id to a character of the last launch)
  Build({{32, C}, {32, A}, {32, B}});
  CHECK(RunOf(A) == a && RunOf(B) == b && ch::IsRosterId(RunOf(C)) && RunOf(C) != a && RunOf(C) != b);
  for (const auto& [run, at] : ch::RowBlocks()) CHECK(at >= kBlocks2 && at < g_next_chunk);
  CHECK(ch::RowBlocks().size() == 3);
  CHECK(Selected() == b && ch::CurrentId(g_base) == b && !rw::SelectedPending());
  CHECK(RowsOf(a) == Pattern(1) && Equip(b, 3) == 5007 && Zero(RunOf(C)));
  // played and saved here: the launch before has no part in it
  SetRows(a, Pattern(3));
  CHECK(WriteFileNow() && Entries(g_file)[A].rows == Pattern(3) && SelectedIn(g_file) == B);
  const auto untouched = [&] {
    return std::all_of(g_base + kBlocks, g_base + kBlocks + kMaxBlocks * kStride, [](u8 v) { return v == 0xEE; });
  };
  CHECK(untouched());
  // the title again, then no room for another chunk: the 62nd new character and on are refused, the others stay
  std::vector<Def> many = {{32, A}, {32, B}};
  for (u32 n = 0; n < 70; ++n) many.push_back({32, U(700 + n)});
  g_chunks_end = g_next_chunk;
  const auto res = Build(many);
  CHECK(res.no_block == 70 - 61 && res.tag_clash.empty() && RowsOf(a) == Pattern(3) && !RunOf(U(769)));
  // two characters with one name tag: the later one is refused
  Uuid twin = A;
  twin.b[15] ^= 0xFF;
  const auto clash = Build({{32, A}, {32, twin}, {32, D}});
  CHECK(clash.tag_clash == std::vector<Uuid>{twin} && RunOf(A) == a && !RunOf(twin));
  CHECK(untouched());

  // the selected character gone with the Restart: Soma, as at any start
  ch::build::NewLaunch();
  std::memset(g_base + kModel, 0, 0x3B00);
  Put32(ch::kTableGlobal, 0);
  Put32(kTable + ch::kEnd, 0);
  g_next_chunk = kBlocks2;
  g_chunks_end = kBlocks2 + kMaxBlocks * kStride;
  LoadFile(saved);
  Build({{32, A}});
  CHECK(Selected() == 1 && RowsOf(a) == Pattern(1));

  // a save this build refuses (its area cut short): nothing is written for the rest of that launch. The next launch reads
  // a good one, and writes again
  g_file.assign(saved.begin(), saved.end() - 5);
  g_pos = savefile::kStockSize;
  PPCContext ctx = gen_harness::NewContext(kFileStack);
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
  CHECK(savefile::Refused());
  savefile::NewLaunch();
  ch::build::NewLaunch();
  CHECK(!savefile::Refused() && savefile::RefusedWhy().empty());
  LoadFile(saved);
  Build({{32, A}, {32, B}});
  CHECK(Selected() == RunOf(B) && WriteFileNow() && SelectedIn(g_file) == B);
  ch::build::NewLaunch();
  savefile::ResetForTest();
  g_base = first;
  std::printf("test_char_rows: a second launch: ok\n");
}

}  // namespace

extern "C" REX_FUNC(sub_82657128) {  // ReadFile(handle, buffer, bytes, &read, 0)
  const size_t n = std::min<size_t>(ctx.r5.u32, g_file.size() - g_pos);
  std::memcpy(base + ctx.r4.u32, g_file.data() + g_pos, n);
  g_pos += n;
  Put32(ctx.r6.u32, u32(n));
  ctx.r3.u64 = ctx.r3.u32 == kHandle;
}
extern "C" REX_FUNC(sub_826573F0) {  // WriteFile(handle, buffer, bytes, &written, 0)
  if (ctx.r3.u32 != kHandle || ++g_writes == g_fail_write) {
    ctx.r3.u64 = 0;
    return;
  }
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  Put32(ctx.r6.u32, ctx.r5.u32);
  ctx.r3.u64 = 1;
}

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  MapMemory(mem);
  TestRowsAddresses();
  TestCodec();
  TestFollowsRunIds();
  TestKeptEquips();
  TestLegacySeats();
  TestNoBlock();
  TestBlocks();
  TestFiles();
  TestRestart();
  if (g_fail) return 1;
  std::printf("test_char_rows: PASS\n");
  return 0;
}
