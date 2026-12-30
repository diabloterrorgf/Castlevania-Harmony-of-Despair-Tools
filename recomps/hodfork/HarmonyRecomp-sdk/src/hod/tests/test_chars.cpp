// openhod: the character table as a roster, offline (src/hod/chars/chars.h; OPENHOD_UUID_CONTENT.md §4c.1-§4c.2).
//
// A fake table laid out as sub_8245BFA8 leaves it (vector of 808-byte records sorted by id at [0x8291D968] +4/+8/+0xC,
// the id mask at +0x10, GameData+60 = count - 1):
// - stock defs, and records no package declares (a Mod Loader seat's 12-15): byte for byte as the build left them;
// - 1000 installed characters: every one in the table with a run id of its own, whose low byte is never below 0x20; the
//   records' bytes; the mask, the listed count, the current character and its position; UUID <-> run id both ways;
// - rebuilds in another order, with characters removed, added and put back: a UUID keeps its run id, no run id is ever
//   another character's, the change callback and generation only when the set changed;
// - records set aside (a UUID twice, a refused or nil one) and put back before the next build, at the vector's end, so
//   the build's clear sees every record; none lost over many builds;
// - def ids and seats, hidden characters, official UUIDs;
// - the rules of current.h for run ids: Known, Bound, KeepId, the narrow bytes, ids that are nobody's.
#include "gen_harness.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <set>
#include <vector>

#include "../chars/chars.h"
#include "../ids/registry.h"

using namespace hod;
namespace ch = hod::chars;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

u8* g_base = nullptr;

constexpr u32 kTable = 0x70000000;
constexpr u32 kStore = 0x70010000;
constexpr u32 kCapRecords = 1100;

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }
u32 Get32(u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(g_base + a)); }

Uuid U(u32 n) {
  Uuid u;
  u.b[0] = 0xC4;
  u.b[12] = u8(n >> 24);
  u.b[13] = u8(n >> 16);
  u.b[14] = u8(n >> 8);
  u.b[15] = u8(n);
  return u;
}

// A record's bytes as the build would make them for def id `id` (+0 the id, the rest a pattern of the id).
std::vector<u8> Rec(u32 id) {
  std::vector<u8> r(ch::kRecBytes);
  for (u32 k = 4; k < ch::kRecBytes; ++k) r[k] = u8(id * 7 + k);
  r[0] = u8(id >> 24), r[1] = u8(id >> 16), r[2] = u8(id >> 8), r[3] = u8(id);
  return r;
}

// The build's result for these def ids (sorted, mask, GameData+60 = count - 1, the local player on `cur`).
void Build(std::vector<u32> defs, u32 cur = 16) {
  std::sort(defs.begin(), defs.end());
  std::memset(g_base + kStore, 0, kCapRecords * ch::kRecBytes);
  Put32(ch::kTableGlobal, kTable);
  Put32(kTable + ch::kBegin, kStore);
  Put32(kTable + ch::kCapEnd, kStore + kCapRecords * ch::kRecBytes);
  u32 mask = 0;
  for (size_t i = 0; i < defs.size(); ++i) {
    const auto r = Rec(defs[i]);
    std::memcpy(g_base + kStore + i * ch::kRecBytes, r.data(), r.size());
    if (defs[i] < 32) mask |= 1u << defs[i];
  }
  Put32(kTable + ch::kEnd, kStore + u32(defs.size()) * ch::kRecBytes);
  Put32(kTable + ch::kIdMask, mask);
  Put32(ch::kGameData + ch::kListedCount, u32(defs.size()) - 1);
  g_base[ch::kGameData + ch::kCurId] = u8(cur);
  const int p = ch::PositionOf(g_base, cur);
  g_base[ch::kGameData + ch::kCurPosition] = u8(p < 0 ? 0 : p);
}

std::vector<u32> Stock() { return {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16}; }

std::vector<u8> Snapshot() {
  const u32 b = Get32(kTable + ch::kBegin), e = Get32(kTable + ch::kEnd);
  std::vector<u8> s(g_base + b, g_base + e);
  for (u32 a : {kTable + ch::kIdMask, ch::kGameData + ch::kListedCount}) {
    for (int k = 0; k < 4; ++k) s.push_back(g_base[a + k]);
  }
  s.push_back(g_base[ch::kGameData + ch::kCurPosition]);
  return s;
}

// The record with run id `run` holds the bytes its def made (+0 aside).
bool RecordIs(u32 run, u32 def) {
  const int p = ch::PositionOf(g_base, run);
  if (p < 0) return false;
  const auto r = Rec(def);
  return std::memcmp(g_base + Get32(kTable + ch::kBegin) + u32(p) * ch::kRecBytes + 4, r.data() + 4,
                     ch::kRecBytes - 4) == 0;
}

bool Sorted() {
  const u32 n = ch::RecordCount(g_base);
  for (u32 i = 1; i < n; ++i)
    if (ch::RecordId(g_base, i - 1) >= ch::RecordId(g_base, i)) return false;
  return true;
}

constexpr u32 B(u32 i) { return ch::kBuildIdFirst + i; }  // the i-th declared record's id as the builder's wrapper makes it

// The records of a build: the stock ones, then one declared record per entry (its UUID's number), in this order.
struct Defs {
  std::vector<u32> mods;  // U(n) of build id B(i)
  std::vector<u32> seats; // records no package declares
};
std::vector<u32> Ids(const Defs& d) {
  auto ids = Stock();
  ids.insert(ids.end(), d.seats.begin(), d.seats.end());
  for (u32 i = 0; i < d.mods.size(); ++i) ids.push_back(B(i));
  return ids;
}
std::map<Uuid, u32> g_on_run;   // (AfterBuild's on_run: each character's run id ...)
bool g_on_run_seen = false;      // (... and whether the table already showed it when it was given)
bool (*g_seen_run)(u32) = nullptr;
u32 Rebuild(ch::Roster& r, const Defs& d, const ch::DefIdOfRecord& def_of = nullptr, u32 cur = 16) {
  if (Get32(ch::kTableGlobal)) r.BeforeBuild(g_base);
  Build(Ids(d), cur);
  return r.AfterBuild(
      g_base,
      [&d](u32 id, Uuid* out) {
        *out = U(d.mods.at(id - ch::kBuildIdFirst));
        return true;
      },
      def_of,
      [](u32 run, const Uuid& u) { g_on_run[u] = run, g_on_run_seen |= g_seen_run && g_seen_run(run); });
}
u32 RunOf(const ch::Roster& r, u32 n) {
  u32 run = 0;
  return r.Lookup(U(n), &run) ? run : 0;
}
// Every character of `d` is there as itself, the table in order, no one else.
void CheckAll(const ch::Roster& r, const Defs& d, const char* what) {
  u32 bad = 0;
  std::set<u32> runs;
  for (u32 i = 0; i < d.mods.size(); ++i) {
    const u32 run = RunOf(r, d.mods[i]);
    Uuid u;
    const bool ok = ch::IsRosterId(run) && (run & 0xFF) >= 0x20 && run >= ch::kRunFirst && RecordIs(run, B(i)) &&
                    r.UuidOfRun(run, &u) && u == U(d.mods[i]) && ch::Known(g_base, run) && r.Installed(u) &&
                    ch::RunIdAt(ch::RunOrdinal(run)) == run;
    runs.insert(run);
    bad += !ok;
  }
  EXPECT(bad == 0, "%s: %u characters are not themselves", what, bad);
  EXPECT(runs.size() == d.mods.size(), "%s: %zu run ids for %zu characters", what, runs.size(), d.mods.size());
  const u32 n = 12 + u32(d.seats.size() + d.mods.size());
  EXPECT(Sorted() && ch::RecordCount(g_base) == n && Get32(ch::kGameData + ch::kListedCount) == n - 1,
         "%s: %u records, %u listed, not %u", what, ch::RecordCount(g_base), Get32(ch::kGameData + ch::kListedCount), n);
  u32 mask = 0;
  for (u32 id : Stock()) mask |= 1u << id;
  for (u32 id : d.seats) mask |= 1u << id;
  EXPECT(Get32(kTable + ch::kIdMask) == mask, "%s: the id mask is %08X, not %08X", what, Get32(kTable + ch::kIdMask), mask);
  const auto all = r.All();
  EXPECT(all.size() == d.mods.size() && std::is_sorted(all.begin(), all.end(), [](auto& x, auto& y) { return x.first < y.first; }),
         "%s: All() lists %zu", what, all.size());
  EXPECT(ch::CurrentPosition(g_base) == u32(ch::PositionOf(g_base, ch::CurrentId(g_base))), "%s: the position is %u", what,
         ch::CurrentPosition(g_base));
}

void TestStockUnchanged() {
  ch::ResetCurrent();
  for (const Defs& d : {Defs{}, Defs{{}, {12, 13, 14, 15}}}) {
    Build(Ids(d));
    const auto before = Snapshot();
    ch::Roster r;
    int changes = 0;
    r.SetOnChange([&] { ++changes; });
    CHECK(!r.Built());
    CHECK(Rebuild(r, d) == 0);
    CHECK(Snapshot() == before);
    CHECK(r.Built() && r.All().empty() && r.AsideCount() == 0 && changes == 1);  // (it says which DLC characters are here)
    CHECK(Rebuild(r, d) == 0 && changes == 1);
    // a DLC character's record that is gone at the next build is told; and its coming back
    const u32 simon = kStore + u32(ch::PositionOf(g_base, 10)) * ch::kRecBytes;
    Put32(simon, 13);
    r.BeforeBuild(g_base), r.AfterBuild(g_base, nullptr);
    CHECK(changes == 2);
    Put32(simon, 10);
    r.BeforeBuild(g_base), r.AfterBuild(g_base, nullptr);
    CHECK(changes == 3);
    Uuid u;
    CHECK(!r.UuidOfRun(12, &u) && !r.UuidOfRun(ch::kRunFirst, &u) && r.SeatOfRun(12) == 0);
  }
}

void TestThousand() {
  ch::ResetCurrent();
  ch::Roster r;
  int changes = 0;
  r.SetOnChange([&] { ++changes; });
  Defs d;
  for (u32 i = 0; i < 1000; ++i) d.mods.push_back(5000 + i);
  CHECK(Rebuild(r, d) == 1000);
  CheckAll(r, d, "a thousand");
  CHECK(changes == 1);
  CHECK(RunOf(r, 5000) == 0x120 && RunOf(r, 5000 + 0xDF) == 0x1FF && RunOf(r, 5000 + 0xE0) == 0x220);
  std::map<u32, u32> run_of;
  std::map<u32, u32> owner;  // run id -> the only character it may ever be
  for (u32 n : d.mods) run_of[n] = RunOf(r, n), owner[run_of[n]] = n;
  // the current character is one past every byte: it and its position follow it through the rebuilds
  ch::SetCurrentId(g_base, ch::kGameData, run_of[5900]);
  ch::FollowTable(g_base);
  CHECK(ch::CurrentId(g_base) == run_of[5900] && ch::CurrentPosition(g_base) == 912);
  CHECK(g_base[ch::kGameData + ch::kCurId] == 0x20 && g_base[ch::kGameData + ch::kCurPosition] == 0xFF);

  // the same set in the other order: nothing changed
  const u32 gen = r.Generation();
  std::reverse(d.mods.begin(), d.mods.end());
  CHECK(Rebuild(r, d, nullptr, 0x20) == 1000);
  CheckAll(r, d, "reversed");
  CHECK(changes == 1 && r.Generation() == gen);
  for (u32 n : d.mods) CHECK(RunOf(r, n) == run_of[n]);
  CHECK(ch::CurrentId(g_base) == run_of[5900] && ch::CurrentPosition(g_base) == 912);

  // every third removed, 40 new ones first
  Defs e;
  for (u32 i = 0; i < 40; ++i) e.mods.push_back(9000 + i);
  for (u32 n : d.mods)
    if (n % 3) e.mods.push_back(n);
  e.seats = {14};
  Rebuild(r, e, nullptr, 0x20);
  CheckAll(r, e, "some removed, some new");
  CHECK(changes == 2 && r.Generation() != gen);
  for (u32 n : e.mods) {
    const u32 run = RunOf(r, n);
    if (n < 9000) CHECK(run == run_of[n]);
    else CHECK(!owner.count(run));  // (a removed character's run id is never given again)
    owner[run] = n;
  }
  u32 gone = 0;
  Uuid u;
  for (u32 n : d.mods)
    if (n % 3 == 0) gone += !r.Installed(U(n)) && !r.UuidOfRun(run_of[n], &u) && !ch::Known(g_base, run_of[n]);
  CHECK(gone == 333);
  // all back
  Rebuild(r, d, nullptr, 0x20);
  CheckAll(r, d, "put back");
  for (u32 n : d.mods) CHECK(RunOf(r, n) == run_of[n]);
}

void TestSetAside() {
  ch::ResetCurrent();
  ch::Roster r;
  // build ids: 0 -> U(1), 1 -> U(2), 2 -> U(1) again, 3 -> refused, 4 -> nil, 5 -> U(3); and an undeclared seat
  auto ids = Stock();
  ids.push_back(13);
  for (u32 i = 0; i < 6; ++i) ids.push_back(B(i));
  const ch::UuidOfBuildId map = [](u32 id, Uuid* out) {
    static const u32 n[] = {1, 2, 1, 0, 0, 3};
    const u32 i = id - ch::kBuildIdFirst;
    if (i == 3) return false;
    *out = n[i] ? U(n[i]) : Uuid{};
    return true;
  };
  for (int pass = 0; pass < 5; ++pass) {
    if (pass) {
      r.BeforeBuild(g_base);
      // the clear destroys every record there: the 16 kept and the 3 set aside, whole, the ids they were built with
      CHECK(ch::RecordCount(g_base) == 19 && r.AsideCount() == 0);
      std::set<u32> aside;
      for (u32 p = 16; p < 19; ++p) {
        const u32 id = ch::RecordId(g_base, p);
        aside.insert(id);
        CHECK(RecordIs(id, id));
      }
      CHECK((aside == std::set<u32>{B(2), B(3), B(4)}));
    }
    Build(ids);
    CHECK(r.AfterBuild(g_base, map) == 3);
    CHECK(r.AsideCount() == 3 && ch::RecordCount(g_base) == 16 && Sorted());
    CHECK(RecordIs(RunOf(r, 1), B(0)) && RecordIs(RunOf(r, 2), B(1)) && RecordIs(RunOf(r, 3), B(5)) && RecordIs(13, 13));
    for (u32 i = 0; i < 6; ++i) CHECK(ch::PositionOf(g_base, B(i)) < 0);  // (no build id is left in the table)
  }
  // no answer at all: every declared record aside, the stock table left
  r.BeforeBuild(g_base);
  Build(ids);
  CHECK(r.AfterBuild(g_base, nullptr) == 0 && r.AsideCount() == 6 && ch::RecordCount(g_base) == 13 && r.All().empty());
}

// A record whose id is no character's (a def's placeholder 32 that no package declares) is never in the table: such an id
// has no rows and no block. The seats 12-15, which have rows, stay.
void TestNoCharacter() {
  ch::ResetCurrent();
  ch::Roster r;
  auto ids = Stock();
  for (u32 id : {32u, 12u, 0u, 17u, 33u, 255u, 0x120u, B(0) - 1, B(0)}) ids.push_back(id);
  Build(ids);
  CHECK(r.AfterBuild(g_base, [](u32, Uuid* out) { return *out = U(1), true; }) == 1);
  CHECK(ch::RecordCount(g_base) == 14 && Sorted() && r.AsideCount() == 7);
  CHECK(RecordIs(12, 12) && RecordIs(RunOf(r, 1), B(0)) && ch::PositionOf(g_base, 32) < 0 && ch::PositionOf(g_base, 0) < 0);
  CHECK(Get32(ch::kGameData + ch::kListedCount) == 13 && !(Get32(kTable + ch::kIdMask) & 1u) && !ch::Known(g_base, 32));
}

// on_run: every installed character's run id, before the table shows it (its row block is set there), in every build.
void TestOnRun() {
  ch::ResetCurrent();
  ch::Roster r;
  Defs d;
  for (u32 i = 0; i < 300; ++i) d.mods.push_back(100 + i);
  g_seen_run = [](u32 run) { return ch::PositionOf(g_base, run) >= 0; };
  for (int build = 0; build < 2; ++build) {
    g_on_run.clear();
    g_on_run_seen = false;
    CHECK(Rebuild(r, d) == 300);
    CHECK(g_on_run.size() == 300 && !g_on_run_seen);
    for (u32 n : d.mods) CHECK(g_on_run.count(U(n)) && g_on_run[U(n)] == RunOf(r, n));
  }
  g_seen_run = nullptr;
}

void TestDefIds() {
  ch::ResetCurrent();
  ch::Roster r;
  // 20 characters whose defs share the tools' placeholder id 32, one for seat 13, two for seat 12, one with def id 40
  Defs d;
  for (u32 i = 0; i < 24; ++i) d.mods.push_back(100 + i);
  const ch::DefIdOfRecord def_of = [](u32 id) {
    const u32 i = id - ch::kBuildIdFirst;
    return i < 20 ? 32u : i == 20 ? 13u : i < 23 ? 12u : 40u;
  };
  CHECK(Rebuild(r, d, def_of) == 24);
  CheckAll(r, d, "shared def ids");
  u32 def = 0;
  CHECK(r.DefIdOf(U(107), &def) && def == 32 && r.SeatOfRun(RunOf(r, 107)) == 0);
  CHECK(r.DefIdOf(U(120), &def) && def == 13 && r.SeatOfRun(RunOf(r, 120)) == 13);
  CHECK(r.SeatOfRun(RunOf(r, 121)) == 12 && r.SeatOfRun(RunOf(r, 122)) == 12);
  CHECK(r.SeatOfRun(RunOf(r, 123)) == 0 && r.SeatOfRun(3) == 0 && r.SeatOfRun(0x7FFFFFFF) == 0);
  CHECK(!r.DefIdOf(U(999), &def));
}

void TestOfficial() {
  ch::Roster w;
  u32 run = 0;
  CHECK(w.Lookup(ids::OfficialUuid(ids::Kind::Character, 7), &run) && run == 7);
  CHECK(w.Lookup(ids::OfficialUuid(ids::Kind::Character, 16), &run) && run == 16);
  Uuid u;
  CHECK(w.UuidOfRun(3, &u) && u == ids::OfficialUuid(ids::Kind::Character, 3));
  CHECK(!w.Lookup(U(99), &run) && !w.Installed(U(99)));
  for (u32 id : {0u, 12u, 15u, 17u, 0x11Fu, 0x200u, 0xFFFFFFFFu}) CHECK(!w.UuidOfRun(id, &u));
  CHECK(w.Hidden(ids::OfficialUuid(ids::Kind::Character, 16)));
  CHECK(!w.Hidden(ids::OfficialUuid(ids::Kind::Character, 1)));
  w.SetHidden({U(5)});
  CHECK(w.Hidden(U(5)) && !w.Hidden(U(6)));
  // (hidden from lists only: it is in the table as any other)
  Defs d{{5, 6}, {}};
  ch::ResetCurrent();
  CHECK(Rebuild(w, d) == 2);
  CheckAll(w, d, "a hidden one");
  CHECK(w.Hidden(U(5)));
}

void TestWideRules() {
  // run ids: every one over two pages and far out, its low byte never an official id's, its ordinal back
  u32 last = 0, bad = 0;
  for (u32 n = 0; n < 100000; ++n) {
    const u32 id = ch::RunIdAt(n);
    bad += !(ch::IsRosterId(id) && (id & 0xFF) >= 0x20 && id > last && ch::RunOrdinal(id) == n && id < ch::kBuildIdFirst);
    last = id;
  }
  CHECK(bad == 0);
  CHECK(!ch::IsRosterId(0x20) && !ch::IsRosterId(0x11F) && !ch::IsRosterId(0x200) && !ch::IsRosterId(0x21F));
  ch::ResetCurrent();
  ch::Roster r;
  Defs d;
  for (u32 i = 0; i < 300; ++i) d.mods.push_back(i + 1);
  Rebuild(r, d);
  const u32 in = RunOf(r, 300), out = ch::RunIdAt(300);  // (the last one in, and the next: nobody's)
  CHECK(ch::Known(g_base, in) && !ch::Known(g_base, out) && !ch::Known(g_base, 12) && ch::Known(g_base, 16));
  CHECK(ch::Bound(g_base, in, 0) == 0 && ch::Bound(g_base, in - 1, 1) == 0);
  CHECK(ch::Bound(g_base, out, 0) == out && ch::Bound(g_base, 17, 0) == 17 && ch::Bound(g_base, 5, 0) == 5);
  CHECK(ch::KeepId(g_base, in) == in && ch::KeepId(g_base, out) == (out & 0xFF));
  // a copy of the byte elsewhere, its block copied, its memory used again
  constexpr u32 kA = kTable + 0x1000, kB = kTable + 0x2000;
  ch::PutWideByte(g_base, kA + 1, in, ch::Narrow::kId);
  ch::PutWideByte(g_base, kB + 2, RunOf(r, 1), ch::Narrow::kId);
  std::memcpy(g_base + kB, g_base + kA, 8);
  ch::CopyWideBytes(g_base, kA, kB, 8);
  CHECK(ch::GetWideByte(g_base, kB + 1) == in && ch::GetWideByte(g_base, kA + 1) == in && ch::GetWideByte(g_base, kB + 2) == 0);
  ch::ForgetWideByte(kB + 1);
  CHECK(ch::GetWideByte(g_base, kB + 1) == 0x20 && ch::GetWideByte(g_base, kA + 1) == in);
  g_base[kA + 1] = 3;  // (stock code wrote it: what was kept there is not copied on)
  std::memcpy(g_base + kB, g_base + kA, 8);
  ch::CopyWideBytes(g_base, kA, kB, 8);
  CHECK(ch::GetWideByte(g_base, kB + 1) == 3 && ch::WideOfByte(kB + 1, 0x20) == 0x20 && ch::GetWideByte(g_base, kA + 1) == 3);
  ch::ResetCurrent();
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(0x82910000, 0x30000);
  mem.Map(kTable, 0x10000);
  mem.Map(kStore, 0xF0000);
  TestStockUnchanged();
  TestThousand();
  TestSetAside();
  TestNoCharacter();
  TestOnRun();
  TestDefIds();
  TestOfficial();
  TestWideRules();
  if (g_fail) return 1;
  std::printf("test_chars: PASS\n");
  return 0;
}
