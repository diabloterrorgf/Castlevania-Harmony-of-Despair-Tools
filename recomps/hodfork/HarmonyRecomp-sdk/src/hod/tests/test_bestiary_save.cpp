// openhod: the Monster Compendium in the save, offline (OPENHOD_UUID_CONTENT.md §4.3; src/hod/ports/bestiary_save.cpp).
//
// The OHEN chunk through the save's extension area (savefile.h) with fake guest ReadFile / WriteFile, as the ported
// load and write run it: a round trip keeps counts above 255, flags and first kill times; a write before any load keeps
// the stock array's counts; a stock save (no area) and the game's reset; an official count newer in the stock block
// than in the chunk wins; an empty table writes no chunk; a malformed chunk refuses the save.
#include "gen_harness.h"

#include <cstring>
#include <memory>
#include <vector>

#include "../bestiary.h"
#include "../ids/registry.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"

using namespace hod;
namespace bs = hod::bestiary;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

gen_harness::GuestMem* g_mem = nullptr;
u8* g_base = nullptr;

constexpr u32 kModel = 0x829345A0;  // game state 0x82933588 + 4120
constexpr u32 kArr = kModel + bs::kKillsOffset;
constexpr u32 kStack = 0x70100000;
constexpr u32 kHandle = 0x1234;

std::vector<u8> g_file;
size_t g_pos = 0;

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }
u32 Get32(u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(g_base + a)); }

}  // namespace

// ReadFile(handle, buffer, bytes, &read, 0)
extern "C" REX_FUNC(sub_82657128) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  const size_t n = std::min<size_t>(ctx.r5.u32, g_file.size() - g_pos);
  std::memcpy(base + ctx.r4.u32, g_file.data() + g_pos, n);
  g_pos += n;
  Put32(ctx.r6.u32, u32(n));
  ctx.r3.u64 = 1;
}
// WriteFile(handle, buffer, bytes, &written, 0)
extern "C" REX_FUNC(sub_826573F0) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  Put32(ctx.r6.u32, ctx.r5.u32);
  ctx.r3.u64 = 1;
}

namespace {

// records 0..1999 have UUIDs (EE .. hi lo); below 56 official; 1999 not installed (dormant)
bool TUuidOf(u32 r, ids::Uuid* out) {
  if (r == 0xFFFFFFFFu || r >= 2000) return false;
  *out = {};
  out->b[0] = 0xEE;
  out->b[14] = u8(r >> 8);
  out->b[15] = u8(r);
  return true;
}
bool TIndexOf(const ids::Uuid& u, u32* r) {
  if (u.b[0] != 0xEE) return false;
  *r = (u32(u.b[14]) << 8) | u.b[15];
  return *r < 2000 && *r != 1999;
}
bool TOfficial(u32 r) { return r < 56; }
const bs::Resolver kRes{TUuidOf, TIndexOf, TOfficial};
u32 TNow() { return 1234567; }

void ZeroModel() { std::memset(g_base + kModel, 0, savefile::kStockSize); }

// the ported write: the area is built first (the writer rebuilds the array), then the stock block, then the area
std::vector<u8> Write(PPCContext& ctx) {
  const u32 n = savefile::PrepareWrite(g_base, kModel);
  g_file.assign(g_base + kModel, g_base + kModel + savefile::kStockSize);
  ctx.r1.u64 = kStack;
  CHECK(savefile::WriteArea(ctx, g_base, kHandle));
  CHECK(g_file.size() == savefile::kStockSize + n);
  return g_file;
}

// the ported load: the game's ReadFile fills the model with the stock block, then the area is read
void Load(PPCContext& ctx, const std::vector<u8>& f) {
  g_file = f;
  std::memcpy(g_base + kModel, f.data(), savefile::kStockSize);
  g_pos = savefile::kStockSize;
  ctx.r1.u64 = kStack;
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
}

bool HasOhen(const std::vector<u8>& f) {
  if (f.size() <= savefile::kStockSize) return false;
  savefile::Area a;
  std::string why;
  if (!savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, &a, &why)) return false;
  for (const auto& c : a.chunks)
    if (c.tag == savefile::Tag("OHEN")) return c.version == bs::kOhenVersion && (c.flags & savefile::kFlagRequired);
  return false;
}

void Fresh() {
  bs::Reset();
  savefile::ResetForTest();
  ZeroModel();
}

void TestRoundTrip() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  savefile::AfterReset(g_base, kModel);
  Put32(kArr + 3 * 4, 5);  // an official count the table has not seen yet (it re-seeds from the changed array)
  bs::CountKill(g_base, kArr, 3, false);     // 6
  bs::CountKill(g_base, kArr, 300, true);    // above 255: table only
  bs::CountKill(g_base, kArr, 300, false);   // 2
  bs::MarkSeen(g_base, kArr, 70);            // seen, never killed
  const std::vector<u8> f = Write(ctx);
  CHECK(HasOhen(f));
  CHECK(Get32(kArr + 3 * 4) == 6);

  // another run: the table and the model start empty, then the save is loaded
  Fresh();
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(bs::KillsOf(g_base, kArr, 3) == 6);
  CHECK(bs::KillsOf(g_base, kArr, 300) == 2);
  CHECK(bs::FlagsOf(g_base, kArr, 300) == (bs::kFlagSeen | bs::kFlagHard));
  CHECK(bs::FlagsOf(g_base, kArr, 70) == bs::kFlagSeen);
  CHECK(bs::KillsOf(g_base, kArr, 70) == 0);
  bool time_ok = false;
  for (const auto& e : bs::Snapshot())
    if (e.uuid.b[15] == u8(300) && e.uuid.b[14] == 1) time_ok = e.first_kill_time == 1234567;
  CHECK(time_ok);
  // written again unchanged: the same file
  CHECK(Write(ctx) == f);
}

// A save loaded while the registry knows official records only (the game reads it before its enemy records are made, or
// a run where nothing refreshed the registry): a mod enemy's kills stay in the table and show once its record has its
// UUID, below and above 256; until then the record has no count (B-fork-compendium-title-no-mod-enemies).
bool g_records_known = true;
bool LateUuidOf(u32 r, ids::Uuid* out) { return (g_records_known || TOfficial(r)) && TUuidOf(r, out); }
bool LateIndexOf(const ids::Uuid& u, u32* r) { return TIndexOf(u, r) && (g_records_known || TOfficial(*r)); }
void TestRecordsAfterLoad() {
  static const bs::Resolver late{LateUuidOf, LateIndexOf, TOfficial};
  bs::SetResolver(&late);
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  savefile::AfterReset(g_base, kModel);
  bs::CountKill(g_base, kArr, 246, false);
  bs::CountKill(g_base, kArr, 1046, false);
  const std::vector<u8> f = Write(ctx);
  Fresh();
  g_records_known = false;
  Load(ctx, f);
  CHECK(bs::KillsOf(g_base, kArr, 1046) == 0);
  g_records_known = true;  // the record loader ended: ids::Refresh
  CHECK(bs::KillsOf(g_base, kArr, 246) == 1);
  CHECK(bs::KillsOf(g_base, kArr, 1046) == 1);
  CHECK(Write(ctx).size() == f.size());
  bs::SetResolver(&kRes);
}

// a write before any load (the table never seeded): the stock array's counts stay, and go into the chunk
void TestWriteBeforeLoad() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  Put32(kArr + 10 * 4, 9);   // official
  Put32(kArr + 100 * 4, 4);  // non-official with a UUID (legacy: kept at its number)
  const std::vector<u8> f = Write(ctx);
  CHECK(Get32(kArr + 10 * 4) == 9);
  CHECK(Get32(kArr + 100 * 4) == 4);
  CHECK(std::memcmp(f.data() + bs::kKillsOffset + 10 * 4, "\0\0\0\x09", 4) == 0);
  Fresh();
  Load(ctx, f);
  CHECK(bs::KillsOf(g_base, kArr, 10) == 9);
  CHECK(bs::KillsOf(g_base, kArr, 100) == 4);
}

// a stock save (no area): every count is the stock block's; slots keep their numbers (no OHMT)
void TestStockLoad() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  std::vector<u8> f(savefile::kStockSize, 0);
  f[bs::kKillsOffset + 20 * 4 + 3] = 7;   // official
  f[bs::kKillsOffset + 200 * 4 + 3] = 2;  // non-official
  Load(ctx, f);
  CHECK(!savefile::Refused());
  CHECK(bs::KillsOf(g_base, kArr, 20) == 7);
  CHECK(bs::KillsOf(g_base, kArr, 200) == 2);
  bs::CountKill(g_base, kArr, 200, false);
  CHECK(bs::KillsOf(g_base, kArr, 200) == 3);
  CHECK(Get32(kArr + 200 * 4) == 3);
}

// the stock block newer than the chunk (a run on stock since): an official count only grows; a non-official one is
// the chunk's (the stock block's slot may be another record's in that run)
void TestStockNewer() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  savefile::AfterReset(g_base, kModel);
  bs::CountKill(g_base, kArr, 5, false);
  bs::CountKill(g_base, kArr, 60, false);
  std::vector<u8> f = Write(ctx);
  CHECK(HasOhen(f));
  f[bs::kKillsOffset + 5 * 4 + 3] = 8;  // the stock run killed it 7 more times
  Fresh();
  Load(ctx, f);
  CHECK(bs::KillsOf(g_base, kArr, 5) == 8);
  CHECK(bs::KillsOf(g_base, kArr, 60) == 1);
}

// an empty table writes no chunk (the file stays a stock file); the game's reset empties the table
void TestEmptyAndReset() {
  Fresh();
  savefile::AfterReset(g_base, kModel);
  CHECK(savefile::PrepareWrite(g_base, kModel) == 0);
  bs::CountKill(g_base, kArr, 300, false);
  CHECK(bs::KillsOf(g_base, kArr, 300) == 1);
  ZeroModel();  // the game's reset zeroes the model, then the port tells the modules
  savefile::AfterReset(g_base, kModel);
  CHECK(bs::KillsOf(g_base, kArr, 300) == 0);
  CHECK(bs::Snapshot().empty());
  CHECK(savefile::PrepareWrite(g_base, kModel) == 0);
}

// OHMT's step 7: the stock block's non-official slots read back through the save's numbering. Old slot 100 was record
// 300's (its count moves there), old 103 was 150's (it moves between two stock slots), old 101 was 301's, which OHEN
// also has (the chunk's entry wins); slot 102 has no enemy number in OHMT (the writing run had no UUID for it, so the
// game read the count there): it stays at its number although record 102 has a UUID this run. Without OHMT every slot
// stays at its number.
ids::Uuid Rec(u32 r) {
  ids::Uuid u;
  TUuidOf(r, &u);
  return u;
}
void TestOhmtLegacy() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  std::vector<u8> f(savefile::kStockSize, 0);
  f[bs::kKillsOffset + 100 * 4 + 3] = 4;
  f[bs::kKillsOffset + 101 * 4 + 3] = 6;
  f[bs::kKillsOffset + 102 * 4 + 3] = 9;
  f[bs::kKillsOffset + 103 * 4 + 3] = 5;
  f[bs::kKillsOffset + 7 * 4 + 3] = 3;  // official
  savemeta::Meta m;
  m.stamp = "test";
  m.numbers = {{ids::Kind::Enemy, 100, Rec(300)}, {ids::Kind::Enemy, 101, Rec(301)}, {ids::Kind::Item, 102, Rec(302)},
               {ids::Kind::Enemy, 103, Rec(150)}};
  savefile::Area a;
  a.chunks.push_back({savefile::Tag("OHMT"), savemeta::kVersion, savefile::kFlagRequired, savemeta::Encode(m)});
  const ids::Uuid r301 = Rec(301);
  std::vector<u8> ohen(r301.b, r301.b + 16);
  for (u32 v : {2u, bs::kFlagSeen, 0u})
    for (int s = 24; s >= 0; s -= 8) ohen.push_back(u8(v >> s));
  a.chunks.push_back({savefile::Tag("OHEN"), bs::kOhenVersion, savefile::kFlagRequired, ohen});
  std::vector<u8> file = f;
  const std::vector<u8> area = savefile::Serialize(a);
  file.insert(file.end(), area.begin(), area.end());
  Fresh();
  Load(ctx, file);
  CHECK(!savefile::Refused());
  CHECK(bs::KillsOf(g_base, kArr, 300) == 4);
  CHECK(bs::KillsOf(g_base, kArr, 301) == 2);
  CHECK(bs::KillsOf(g_base, kArr, 7) == 3);
  CHECK(Get32(kArr + 100 * 4) == 0 && Get32(kArr + 101 * 4) == 0 && Get32(kArr + 103 * 4) == 0);
  CHECK(Get32(kArr + 150 * 4) == 5 && bs::KillsOf(g_base, kArr, 150) == 5);
  CHECK(bs::KillsOf(g_base, kArr, 100) == 0);
  CHECK(Get32(kArr + 102 * 4) == 9 && bs::KillsOf(g_base, kArr, 102) == 9);  // not named: kept, not dropped

  // the same area without OHMT: the slots keep their numbers (OHEN's entry for 301 as read)
  a.chunks.erase(a.chunks.begin());
  file = f;
  const std::vector<u8> area2 = savefile::Serialize(a);
  file.insert(file.end(), area2.begin(), area2.end());
  Fresh();
  Load(ctx, file);
  CHECK(!savefile::Refused());
  CHECK(bs::KillsOf(g_base, kArr, 100) == 4);
  CHECK(bs::KillsOf(g_base, kArr, 102) == 9);
  CHECK(bs::KillsOf(g_base, kArr, 300) == 0);
  CHECK(bs::KillsOf(g_base, kArr, 301) == 2);
}

// An older build's save with one enemy in packages 19 and 20 (records 236 and 246): the entry has the first's 5 kills, the
// second's 4 are at slot 246, which OHMT doesn't name. They are one count now, unless package 20 is another one since.
bool PairUuidOf(u32 r, ids::Uuid* out) { return r == 236 || r == 246 ? TUuidOf(700, out) : TOfficial(r) && TUuidOf(r, out); }
bool PairIndexOf(const ids::Uuid& u, u32* r) { return u == Rec(700) ? (*r = 236, true) : TIndexOf(u, r) && TOfficial(*r); }
void TestTwoPackages() {
  const bs::Resolver pair{PairUuidOf, PairIndexOf, TOfficial};
  bs::SetResolver(&pair);
  PPCContext ctx = gen_harness::NewContext(kStack);
  std::vector<u8> f(savefile::kStockSize, 0);
  f[bs::kKillsOffset + 236 * 4 + 3] = 5;
  f[bs::kKillsOffset + 246 * 4 + 3] = 4;
  savemeta::Meta m;
  m.stamp = "test";
  m.numbers = {{ids::Kind::Enemy, 236, Rec(700)}, {ids::Kind::Package, 19, Rec(19)}, {ids::Kind::Package, 20, Rec(20)}};
  const ids::Uuid u = Rec(700);
  std::vector<u8> ohen(u.b, u.b + 16);
  for (u32 v : {5u, bs::kFlagSeen, 0u})
    for (int s = 24; s >= 0; s -= 8) ohen.push_back(u8(v >> s));
  savefile::Area a;
  a.chunks.push_back({savefile::Tag("OHMT"), savemeta::kVersion, savefile::kFlagRequired, savemeta::Encode(m)});
  a.chunks.push_back({savefile::Tag("OHEN"), bs::kOhenVersion, savefile::kFlagRequired, ohen});
  // (package 20 as it was, then another mod's; then the records 236 and 246 of packages 18 and 19 with more than ten each:
  // no package 20, and 19 unchanged or not)
  struct How {
    bool big;
    u32 now;
    bool sum;
  };
  for (const How& h : {How{false, 20, true}, How{false, 21, false}, How{true, 19, true}, How{true, 21, false}}) {
    m.numbers = {{ids::Kind::Enemy, 236, Rec(700)}, {ids::Kind::Package, h.big ? 18u : 19u, Rec(h.big ? 18 : 19)},
                 {ids::Kind::Package, h.big ? 19u : 20u, Rec(h.big ? 19 : 20)}};
    a.chunks[0].data = savemeta::Encode(m);
    f.resize(savefile::kStockSize);
    const std::vector<u8> area = savefile::Serialize(a);
    f.insert(f.end(), area.begin(), area.end());
    auto t = std::make_shared<ids::Table>();
    t->Insert(ids::Kind::Package, h.big ? 18 : 19, Rec(h.big ? 18 : 19), false, false, "a");
    t->Insert(ids::Kind::Package, h.big ? 19 : 20, Rec(h.now), false, false, "b");
    ids::Publish(t);
    Fresh();
    Load(ctx, f);
    CHECK(!savefile::Refused());
    CHECK(bs::KillsOf(g_base, kArr, 246) == (h.sum ? 9u : 5u) && bs::KillsOf(g_base, kArr, 236) == (h.sum ? 9u : 5u));
  }
  ids::Publish(ids::Build(ids::Inputs{}));
  bs::SetResolver(&kRes);
}

// a malformed chunk (length not a multiple of 28) refuses the save; the run then never writes
void TestMalformed() {
  PPCContext ctx = gen_harness::NewContext(kStack);
  Fresh();
  savefile::Area a;
  savefile::Chunk c;
  c.tag = savefile::Tag("OHEN");
  c.version = bs::kOhenVersion;
  c.flags = savefile::kFlagRequired;
  c.data.assign(27, 0xEE);
  a.chunks.push_back(c);
  std::vector<u8> f(savefile::kStockSize, 0);
  const std::vector<u8> area = savefile::Serialize(a);
  f.insert(f.end(), area.begin(), area.end());
  Load(ctx, f);
  CHECK(savefile::Refused());
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_mem = &mem;
  g_base = mem.base();
  mem.Map(0x82930000, 0x10000);
  mem.Map(0x70000000, 0x110000);  // the stack for the fake file calls
  bs::SetResolver(&kRes);
  bs::SetClock(TNow);
  TestRoundTrip();
  TestRecordsAfterLoad();
  TestWriteBeforeLoad();
  TestStockLoad();
  TestStockNewer();
  TestEmptyAndReset();
  TestMalformed();
  TestOhmtLegacy();
  TestTwoPackages();
  if (g_fail) {
    std::printf("test_bestiary_save: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_bestiary_save: PASS\n");
  return 0;
}
