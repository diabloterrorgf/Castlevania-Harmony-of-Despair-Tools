// openhod: the item-id codec (src/hod/items/items.h) and the ports of the central decoders (items_ports.cpp) against
// the game's generated originals (gen/items_decode.inc). OPENHOD_MOVE_SLOTS.md §3.1.
//
// 1. The codec: Decode equals a brute-force read of the type table for every stock id; IdOf and Decode round-trip
//    for every kind's stock indexes and for extension indexes.
// 2. Equivalence: every id 0-9000, every 16th id to 0x10000, and random words that are not extension ids, through
//    each port and its original on two copies of the same fake guest memory: the same r3, the same calls to the
//    functions they call (fakes that log their arguments and answer from them), the same bytes.
// 3. Extension ids: the ports give the codec's type and index, and call the per-kind functions as the original does
//    for that type, with the extension index.
// 4. Equipment by declaration (src/hod/chars/equip.h, T-recomp-fork-uuid-char-equip): with rules set, official ids
//    and a non-official id with no rule answer as the original; "like 8" answers as id 8; a "kinds" and an "items"
//    rule answer by their kind / item where the original reaches its mask test, and as nobody (id 33) elsewhere.
// 4. Slot declarations (items_decl.h, hodmods\items.json): the parser's refusals, and sub_823C96C8's port answers a
//    declared id with its category while every other id (official ids included) keeps the original's answer.
// 5. The equip check (sub_8245A000's port, cut from items_walks.cpp; the original in gen/equip_check.inc): a declared id
//    is taken in the slots of its category and in no other, when it is owned and the character may use it, as the save
//    model's set decides (sub_8245A328 and sub_823C98B0); every other stock id answers as the original.
#include "gen_harness.h"

#include <random>
#include <string>
#include <vector>

#include "../items/items.h"
#include "../items/items_decl.h"
#include "../items/items_inv.h"
#include "../items/items_shots.h"
#include "../items/packrows.h"
#include "../items/walk_exit.h"
#include "../chars/current.h"
#include "../chars/equip.h"
// the functions the copies call: fakes below
extern "C" REX_FUNC(sub_823CA478);
extern "C" REX_FUNC(sub_8246D740);
extern "C" REX_FUNC(sub_8246D8E8);
extern "C" REX_FUNC(sub_8246E328);
extern "C" REX_FUNC(sub_8246E3B0);
extern "C" REX_FUNC(sub_8246E588);
extern "C" REX_FUNC(sub_8246E8E8);
extern "C" REX_FUNC(sub_8246EC70);
extern "C" REX_FUNC(sub_8246EDE0);
#include "gen/items_decode.inc"
extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);
extern "C" REX_FUNC(sub_82223348);
extern "C" REX_FUNC(sub_8245A328);

extern "C" REX_FUNC(sub_823C8BE8);  // the ports (items_ports.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_823C8C40);
extern "C" REX_FUNC(sub_823C96C8);
extern "C" REX_FUNC(sub_823C98B0);
extern "C" REX_FUNC(sub_823C9800);
#include "gen/equip_check.inc"
#include "equip_ports.inc"  // port_sub_8245A000 (cut_ports.py, from items_walks.cpp at every run)

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace hi = hod::items;

namespace {

constexpr u32 kT[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kImage = 0x821C0000, kImageSize = 0x40000;    // the type table and the switch tables near it
constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x4000;  // the per-kind managers' pointers (0x8291D9xx)
constexpr u32 kRows = 0x60000000, kRowsSize = 0x80000;       // what the fakes return: rows of random bytes
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;

// ---- the functions the decoders call: log the call, answer from the arguments
struct Call {
  u32 fn, r3, r4, r5, r6;
  bool operator==(const Call& o) const {
    return fn == o.fn && r3 == o.r3 && r4 == o.r4 && r5 == o.r5 && r6 == o.r6;
  }
};
std::vector<Call>* g_log = nullptr;
bool g_answer_without_r4 = false;  // (TestEquip: the fakes' answers must not depend on the character id in r4)
u32 Mix(u32 a, u32 b, u32 c) {
  u32 h = 2166136261u;
  for (u32 v : {a, b, c}) h = (h ^ v) * 16777619u;
  return h;
}
void Fake(PPCContext& ctx, u32 fn) {
  if (g_log) g_log->push_back({fn, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32});
  const u32 h = Mix(fn, ctx.r3.u32, ctx.r5.u32 ^ (g_answer_without_r4 ? 0u : ctx.r4.u32));
  switch (h & 3) {
    case 0: ctx.r3.u64 = 0; break;                                       // no row
    case 1: ctx.r3.u64 = fn == 0x8246D740 ? 0xFFFFFFFFull : 0; break;  // the table lookup: -1; getters: no row
    default: ctx.r3.u64 = kRows + ((h >> 4) % (kRowsSize / 4)) / 4 * 4;  // a row
  }
}
#define FAKE(addr) \
  extern "C" REX_FUNC(sub_##addr) { Fake(ctx, 0x##addr); (void)base; }
FAKE(823CA478)
FAKE(8246D740)
FAKE(8246D8E8)
FAKE(8246E328)
FAKE(8246E3B0)
FAKE(8246E588)
FAKE(8246E8E8)
FAKE(8246EC70)
FAKE(8246EDE0)

// The managers of dark magic, spirits and beasts (packrows.h: sub_823C8C40's port asks them): a base table with every
// stock index, and one package table (40) with the kind's first extension index.
constexpr u32 kTables = 0x61000000;
void SetupTables(GuestMem& m) {
  m.Map(kTables, 0x1000);
  u32 at = kTables;
  for (u32 type : {7u, 10u, 11u}) {
    const u32 range = kT[type + 1] - kT[type];
    const u32 manager = at, file = at + 0x60, data = at + 0x80, entry = at + 0xA0, pack = at + 0xE0, rows = at + 0x100;
    at += 0x200;
    m.W32(hi::packrows::ManagerOf(type), manager);
    m.W32(manager + 4, file), m.W32(file + 16, data), m.W32(data + 8, range);
    m.W32(manager + 16, entry), m.W32(manager + 20, entry + hi::packrows::kEntryBytes);
    m.W32(entry, 40), m.W32(entry + 32, range), m.W32(entry + 36, range), m.W32(entry + 40, range + 1);
    m.W32(entry + 44, pack), m.W32(pack + 16, rows);
  }
  m.W32(hi::packrows::kReady, 1);
}

void Setup(GuestMem& m) {
  m.Map(kImage, kImageSize);
  for (u32 i = 0; i < 17; ++i) m.W32(hi::kTypeTable + 4 * i, kT[i]);
  m.Map(kGlobals, kGlobalsSize);
  std::mt19937 r(7);
  for (u32 a = kGlobals; a < kGlobals + kGlobalsSize; a += 4) m.W32(a, kRows + (r() % (kRowsSize / 4)) / 4 * 4);
  m.Map(kRows, kRowsSize);
  // rows hold words that are also addresses inside the rows, so a pointer read from one stays mapped
  for (u32 a = kRows; a < kRows + kRowsSize; a += 4) m.W32(a, kRows + (r() % (kRowsSize / 4)) / 4 * 4);
  m.Map(kStack, kStackSize);
  SetupTables(m);
}

using Fn = void (*)(PPCContext&, u8*);
struct Pair {
  const char* name;
  Fn gen, port;
};
const Pair kPairs[] = {
    {"823C8BE8", gen_sub_823C8BE8, sub_823C8BE8}, {"823C8C40", gen_sub_823C8C40, sub_823C8C40},
    {"823C96C8", gen_sub_823C96C8, sub_823C96C8}, {"823C98B0", gen_sub_823C98B0, sub_823C98B0},
    {"823C9800", gen_sub_823C9800, sub_823C9800},
};

struct Run {
  u32 r3;
  std::vector<Call> log;
};
Run Call1(GuestMem& m, Fn f, u32 id, u32 r4) {
  Run out;
  g_log = &out.log;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = id;
  c.r4.u64 = r4;
  f(c, m.base());
  g_log = nullptr;
  out.r3 = c.r3.u32;
  return out;
}

void TestCodec() {
  int n = 0;
  for (u32 id = 0; id < 0x10000; ++id) {
    const hi::Decoded d = hi::Decode(kT, id);
    u32 t = 0, idx = 0;
    if (id == 0) idx = 0xFFFFFFFFu;
    else {
      bool found = false;
      for (u32 k = 0; k < 16 && !found; ++k)
        if (id >= kT[k] && id < kT[k + 1]) t = k, idx = id - kT[k], found = true;
    }
    EXPECT(d.type == t && d.index == idx && !d.ext, "Decode(%u) = %u/%u, want %u/%u", id, d.type, d.index, t, idx);
    ++n;
  }
  for (u32 t = 0; t < 16; ++t) {
    const u32 range = kT[t + 1] - kT[t];
    for (u32 i = 0; i < range + 3000; ++i) {
      u32 id = 0;
      const bool ok = hi::IdOf(kT, t, i, &id);
      const bool want = i < range || (t >= 3 && t <= 15);
      EXPECT(ok == want, "IdOf(%u, %u) ok %d", t, i, ok);
      if (!ok || id == 0) continue;  // id 0 is "no item": the game decodes it to index -1
      const hi::Decoded d = hi::Decode(kT, id);
      EXPECT(d.type == t && d.index == i && d.ext == (i >= range), "round trip %u/%u -> %08X -> %u/%u", t, i, id,
             d.type, d.index);
      ++n;
    }
    u32 id = 0;
    EXPECT(!hi::IdOf(kT, t, range + hi::kExtMask + 1, &id), "IdOf(%u) past 20 bits", t);
  }
  EXPECT(!hi::IsExt(0x10000) && !hi::IsExt(0x10000 + (2u << 20)) && hi::IsExt(0x10000 + (3u << 20)) &&
             hi::IsExt(0x10000 + (15u << 20) + hi::kExtMask) && !hi::IsExt(0x10000 + (16u << 20)),
         "IsExt bounds");
  std::printf("codec: %d checks\n", n);
}

void TestEquivalence() {
  GuestMem a, b;
  Setup(a);
  b.CopyFrom(a);
  std::vector<u32> ids;
  for (u32 id = 0; id <= 9000; ++id) ids.push_back(id);
  for (u32 id = 9001; id < 0x10000; id += 16) ids.push_back(id);
  std::mt19937 r(11);
  while (ids.size() < 30000) {
    const u32 v = r();
    if (!hi::IsExt(v)) ids.push_back(v);
  }
  int runs = 0;
  for (const Pair& p : kPairs) {
    std::printf("equivalence: %s\n", p.name);
    for (u32 id : ids) {
      const u32 r4 = 1 + id % 17;  // the character for 823C98B0 (1-16, and 17)
      const Run g = Call1(a, p.gen, id, r4);
      const Run q = Call1(b, p.port, id, r4);
      EXPECT(g.r3 == q.r3, "%s(%08X): r3 %08X, port %08X", p.name, id, g.r3, q.r3);
      EXPECT(g.log == q.log, "%s(%08X): the calls differ (%zu, port %zu)", p.name, id, g.log.size(), q.log.size());
      ++runs;
    }
    const u32 d = GuestMem::FirstDiff(a, b, kStack, kStackSize);
    EXPECT(d == 0, "%s: stack bytes differ at %08X", p.name, d);
  }
  std::printf("equivalence: %d runs\n", runs);
}

// An extension id of (t, i) against the original run with a stock id of the same type: the same per-kind calls, with
// the extension index where the original passes its index.
void TestExtension() {
  GuestMem m;
  Setup(m);
  int n = 0;
  for (u32 t = 3; t <= 15; ++t) {
    const u32 range = kT[t + 1] - kT[t];
    for (u32 k : {0u, 1u, 77u, 4095u, hi::kExtMask}) {
      u32 ext = 0;
      EXPECT(hi::IdOf(kT, t, range + k, &ext), "IdOf ext");
      const Run ix = Call1(m, sub_823C8BE8, ext, 0);
      EXPECT(ix.r3 == range + k, "823C8BE8(ext %u/%u) = %u", t, range + k, ix.r3);
      // the stock id with the same type, index 0
      const u32 stock = kT[t];
      for (const Pair& p : kPairs) {
        if (p.port == sub_823C8BE8) continue;
        const Run g = Call1(m, p.gen, stock, 6);
        const Run q = Call1(m, p.port, ext, 6);
        bool same = g.log.size() == q.log.size();
        for (size_t i = 0; same && i < g.log.size(); ++i) {
          Call x = g.log[i], y = q.log[i];
          // the index argument (r5 for the row lookups, r3 for the per-kind getters) may differ: index 0 vs ext
          same = x.fn == y.fn;
        }
        EXPECT(same, "%s(ext %u/%u): calls %zu, stock-type calls %zu", p.name, t, range + k, q.log.size(),
               g.log.size());
        // the index the port passed on: some call must carry range + k (when the original passes its index)
        bool stock_index = false, ext_index = false;
        for (const Call& c : g.log) stock_index |= (c.r3 == 0 || c.r5 == 0);
        // (or the id itself, to a function that decodes it again: 823C9800 passes a consumable's id to 823CA478)
        for (const Call& c : q.log) ext_index |= (c.r3 == range + k || c.r5 == range + k || c.r3 == ext);
        EXPECT(!stock_index || ext_index, "%s(ext %u/%u): the extension index is not passed on", p.name, t, range + k);
        ++n;
      }
    }
  }
  std::printf("extension: %d checks\n", n);
}

// Which package a dark magic, a spirit or a beast is from (B-fork-copy-row-base-table-only): the original says the base
// game for every index.
void TestPackageOf() {
  GuestMem m;
  Setup(m);
  for (u32 t : {7u, 10u, 11u}) {
    const u32 range = kT[t + 1] - kT[t];
    u32 of_package = 0, of_none = 0;
    EXPECT(hi::IdOf(kT, t, range, &of_package) && hi::IdOf(kT, t, range + 1, &of_none), "IdOf");
    EXPECT(Call1(m, sub_823C8C40, kT[t], 0).r3 == 0 && Call1(m, sub_823C8C40, kT[t + 1] - 1, 0).r3 == 0, "type %u: the game's own", t);
    EXPECT(Call1(m, sub_823C8C40, of_package, 0).r3 == 40, "type %u: a package's", t);
    EXPECT(Call1(m, sub_823C8C40, of_none, 0).r3 == 0xFFFFFFFF, "type %u: no table's", t);
  }
}

// hod::items::BuildId (the sweep's `T[type] + index` sites): the game's sum for stock, the extension id past the range.
void TestBuildId() {
  int n = 0;
  for (u32 t = 0; t < 16; ++t) {
    const u32 range = kT[t + 1] - kT[t];
    for (u32 i = 0; i < range + 3000; ++i) {
      const u64 got = hi::BuildId(kT, kT[t], i);
      u64 want = u64(kT[t]) + i;
      if (i >= range && t >= 3 && t <= 15) want = hi::kExtBase + (t << hi::kExtShift) + (i - range);
      // types 0-2 share no base with 3-15, but type 1's base 1 + i may equal another kind's id: still the sum
      EXPECT(got == want, "BuildId(T[%u], %u) = %llX, want %llX", t, i, (unsigned long long)got,
             (unsigned long long)want);
      ++n;
    }
    // an offset past 20 bits, and words with upper bits, stay the game's sum
    EXPECT(hi::BuildId(kT, kT[t], range + hi::kExtMask + 1) == u64(kT[t]) + range + hi::kExtMask + 1,
           "BuildId past 20 bits");
    EXPECT(hi::BuildId(kT, kT[t] | (1ull << 40), range) == (kT[t] | (1ull << 40)) + range, "BuildId upper word");
    EXPECT(hi::BuildId(kT, kT[t], range | (1ull << 33)) == u64(kT[t]) + (range | (1ull << 33)), "BuildId upper idx");
    n += 3;
  }
  // a base word that is no kind's base: the sum
  EXPECT(hi::BuildId(kT, 12345, 99999) == 12345ull + 99999, "BuildId unknown base");
  std::printf("build: %d checks\n", n);
}

// IndexIn / NextInKind (gen_items_walks.py LITERAL): a loop over one kind from its base to base + count lists exactly
// the ids of indexes 0 .. count-1, stock and extension, both as `id < BuildId(base, count)` (sub_823FC8A0's shape)
// and as `IndexIn(id, base) < count` (sub_82459288's); with count <= range it is the game's loop.
void TestKindLoop() {
  int n = 0;
  for (u32 t = 3; t <= 15; ++t) {
    const u32 range = kT[t + 1] - kT[t];
    for (u32 count : {0u, 1u, range - 1, range, range + 1, range + 7}) {
      std::vector<u32> want;
      for (u32 i = 0; i < count; ++i) {
        u32 id;
        EXPECT(hi::IdOf(kT, t, i, &id), "IdOf");
        want.push_back(id);
      }
      std::vector<u32> a, b;
      const u32 end = u32(hi::BuildId(kT, kT[t], count));
      for (u64 id = kT[t]; u32(id) < end && a.size() < count + 2; id = hi::NextInKind(kT, id)) a.push_back(u32(id));
      for (u64 id = kT[t]; u32(hi::IndexIn(kT, id, kT[t])) < count && b.size() < count + 2;
           id = hi::NextInKind(kT, id)) b.push_back(u32(id));
      EXPECT(a == want, "kind %u count %u: bound loop lists %zu ids", t, count, a.size());
      EXPECT(b == want, "kind %u count %u: index loop lists %zu ids", t, count, b.size());
      n += 2;
    }
  }
  // the game's arithmetic elsewhere: stock ids, other kinds' extension ids, upper words, types 0-2
  for (u32 id = 0; id < 8400; ++id) {
    const bool last = [&] { for (u32 t = 3; t <= 15; ++t) if (id + 1 == kT[t + 1]) return true; return false; }();
    if (!last) EXPECT(hi::NextInKind(kT, id) == u64(id) + 1, "NextInKind(%u)", id);
    EXPECT(hi::IndexIn(kT, id, 1651) == u64(id) - 1651, "IndexIn(%u)", id);
    n += 2;
  }
  u32 soul0, glyph0;
  hi::IdOf(kT, 6, 200, &soul0);
  hi::IdOf(kT, 9, 100, &glyph0);
  EXPECT(hi::IndexIn(kT, soul0 + 3, 1651) == 203, "IndexIn ext soul");
  EXPECT(hi::IndexIn(kT, glyph0, 1651) == u64(glyph0) - 1651, "IndexIn other kind's ext");
  EXPECT(hi::IndexIn(kT, soul0 | (1ull << 32), 1651) == (soul0 | (1ull << 32)) - 1651, "IndexIn upper word");
  EXPECT(hi::NextInKind(kT, soul0) == u64(soul0) + 1, "NextInKind ext");
  EXPECT(hi::NextInKind(kT, 1850) == soul0, "NextInKind last soul");
  EXPECT(hi::NextInKind(kT, 1850 | (1ull << 32)) == (1850 | (1ull << 32)) + 1, "NextInKind upper word");
  std::printf("kind loops: %d checks\n", n + 6);
}

// OPENHOD_WALK_EXIT against the walk it stands for, as the codegen writes it, for every item type. The counter starts
// at 0 (gen_items_walks.py ports only such walks: the loop's bound is on the counter).
void LiteralWalk(PPCContext& ctx, u8* base, u32 id, u64 c0) {
  // lis r10,-32227; addi r10,r10,18552; addi r10,r10,4; r11 = c0
  ctx.r10.s64 = -2112028672;
  ctx.r10.s64 = ctx.r10.s64 + 18552;
  ctx.r10.s64 = ctx.r10.s64 + 4;
  ctx.r11.u64 = c0;
  ctx.r3.u64 = id;
loop:
  ctx.r9.u64 = REX_LOAD_U32(ctx.r10.u32 + 0);
  ctx.cr6.Compare<u32>(ctx.r3.u32, ctx.r9.u32, ctx.xer);
  if (ctx.cr6.lt) return;
  ctx.r11.s64 = ctx.r11.s64 + 1;
  ctx.r10.s64 = ctx.r10.s64 + 4;
  ctx.cr6.Compare<u32>(ctx.r11.u32, 16, ctx.xer);
  if (ctx.cr6.lt) goto loop;
  ctx.r11.u64 = 0xDEAD;  // ran out (never for the ids used here)
}
void ExtWalk(PPCContext& ctx, u8* base, u32 id, u64 c0) {
  ctx.r10.s64 = -2112028672;
  ctx.r10.s64 = ctx.r10.s64 + 18552;
  ctx.r10.s64 = ctx.r10.s64 + 4;
  ctx.r11.u64 = c0;
  ctx.r3.u64 = id;
  if (hi::IsExt(ctx.r3.u32)) {
    OPENHOD_WALK_EXIT(r11, r10, r9, cr6, hi::ExtType(ctx.r3.u32));
    return;
  }
  ctx.r11.u64 = 0xBEEF;
}
void TestWalkExit() {
  GuestMem m;
  Setup(m);
  int n = 0;
  for (u32 t = 3; t <= 15; ++t) {
    for (u64 c0 : {0ull}) {
      for (u32 so : {0u, 1u}) {
        PPCContext a = NewContext(kStack + kStackSize - 0x100), b = a;
        a.xer.so = b.xer.so = static_cast<u8>(so);
        u32 ext = 0;
        hi::IdOf(kT, t, kT[t + 1] - kT[t] + 9, &ext);
        LiteralWalk(a, m.base(), kT[t] + (kT[t + 1] - kT[t]) / 2, c0);  // a stock id of type t
        ExtWalk(b, m.base(), ext, c0);
        EXPECT(a.r11.u64 == b.r11.u64 && a.r10.u64 == b.r10.u64 && a.r9.u64 == b.r9.u64,
               "walk exit t %u c0 %llX: C %llX/%llX P %llX/%llX L %llX/%llX", t, (unsigned long long)c0,
               (unsigned long long)a.r11.u64, (unsigned long long)b.r11.u64, (unsigned long long)a.r10.u64,
               (unsigned long long)b.r10.u64, (unsigned long long)a.r9.u64, (unsigned long long)b.r9.u64);
        EXPECT(a.cr6.lt == b.cr6.lt && a.cr6.gt == b.cr6.gt && a.cr6.eq == b.cr6.eq && a.cr6.so == b.cr6.so,
               "walk exit t %u: cr6 %u%u%u%u / %u%u%u%u", t, a.cr6.lt, a.cr6.gt, a.cr6.eq, a.cr6.so, b.cr6.lt, b.cr6.gt,
               b.cr6.eq, b.cr6.so);
        ++n;
      }
    }
  }
  std::printf("walk exit: %d checks\n", n);
}

// The extension inventory store (items_inv.h): per model, zero bytes not kept, Snapshot sorted, Restore replaces.
void TestInv() {
  namespace iv = hi::inv;
  int n = 0;
  u32 a = 0, b = 0, c = 0;
  hi::IdOf(kT, 4, 1000 + 5, &a);  // spells: index past 1000
  hi::IdOf(kT, 13, 5000, &b);
  hi::IdOf(kT, 3, 10, &c);  // a stock id: not kept by Restore
  const u32 m1 = 0x829345A0, m2 = 0x82940000;
  EXPECT(iv::Get(m1, a) == 0, "empty store");
  iv::Set(m1, a, 0x31);
  iv::Set(m1, b, 0x12);
  iv::Set(m2, a, 0x07);
  EXPECT(iv::Get(m1, a) == 0x31 && iv::Get(m1, b) == 0x12 && iv::Get(m2, a) == 0x07, "Set/Get per model");
  // the owned count's share (sub_82224B48): bit 1 only, per model
  EXPECT(iv::CountOwned(m1) == 1 && iv::CountOwned(m2) == 1 && iv::CountOwned(0x82950000) == 0, "CountOwned");
  n += 1;
  auto s = iv::Snapshot(m1);
  EXPECT(s.size() == 2 && s[0].first == a && s[1].first == b, "Snapshot sorted (%zu)", s.size());
  iv::Set(m1, a, 0);
  EXPECT(iv::Get(m1, a) == 0 && iv::Snapshot(m1).size() == 1, "a zero byte is dropped");
  iv::Restore(m1, {{a, 0x22}, {c, 0x33}, {b, 0}});
  s = iv::Snapshot(m1);
  EXPECT(s.size() == 1 && s[0].first == a && s[0].second == 0x22, "Restore replaces, skips stock ids and zeros");
  EXPECT(iv::Get(m2, a) == 0x07, "Restore keeps other models");
  iv::Clear(m1);
  iv::Clear(m2);
  EXPECT(iv::Snapshot(m1).empty() && iv::Snapshot(m2).empty(), "Clear");
  for (u32 id = 0; id < 0x10000; ++id) {
    EXPECT(iv::Bounded(id) == id, "Bounded(%u)", id);
    ++n;
  }
  EXPECT(iv::Bounded(a) == 0 && iv::Bounded(b) == 0, "Bounded(ext) passes the 8331 bound");
  // the accessor's address: model + 1000 + id in u32 (A = model + id), undone the same way
  const u32 addr = m1 + iv::kInvOffset + b;
  EXPECT(addr - iv::kInvOffset - b == m1, "model from the address");
  std::printf("inventory store: %d checks\n", n + 9);
}

namespace eq = hod::chars::equip;
using hod::ids::Uuid;

Uuid U(uint8_t n) {
  Uuid u{};
  u.b[0] = 0xE0;
  u.b[15] = n;
  return u;
}
constexpr u32 kListedWeapon = 51 + 7, kListedConsumable = 2321 + 62;  // (the type table: weapon 51, consumable 2321)
// run ids: "equips" like 8 / kinds weapon / two items; no "equips": seat 12's def / no seat
constexpr u32 kLike8 = hod::chars::kRunFirst, kWeapons = kLike8 + 1, kItems = kLike8 + 2, kSeat12 = kLike8 + 3,
              kNeither = kLike8 + 4;
bool RunUuid(uint32_t run, Uuid* out) {
  if (run < kLike8 || run > kNeither) return false;
  *out = U(uint8_t(13 + run - kLike8));
  return true;
}
uint32_t RunSeat(uint32_t run) { return run == kSeat12 ? 12 : 0; }
bool ItemUuid(uint32_t item, Uuid* out) {
  *out = U(uint8_t(item & 0xFF) ^ 0x80);
  return item == kListedWeapon || item == kListedConsumable;
}

void TestEquip() {
  GuestMem m;
  Setup(m);
  g_answer_without_r4 = true;
  std::map<Uuid, eq::Rule> rules;
  rules[U(13)].like_id = 8;
  rules[U(14)].kinds = 1u << 3;  // weapon
  Uuid a, b;
  ItemUuid(kListedWeapon, &a);
  ItemUuid(kListedConsumable, &b);
  rules[U(15)].items = {a, b};
  eq::SetResolvers(&RunUuid, &ItemUuid, &RunSeat);
  eq::SetRules(rules);
  EXPECT(eq::RuleCount() == 3, "rules %zu", eq::RuleCount());
  int n = 0, reached = 0;
  for (u32 id = 0; id <= 9000; ++id) {
    const auto G = [&](u32 c) { return Call1(m, gen_sub_823C98B0, id, c).r3; };
    const auto P = [&](u32 c) { return Call1(m, sub_823C98B0, id, c).r3; };
    for (u32 c : {1u, 5u, 8u, 9u, 11u, 12u, 16u}) EXPECT(P(c) == G(c), "%u for %u: port %u, game %u", id, c, P(c), G(c));
    EXPECT(P(kLike8) == G(8), "like 8: %u: port %u, id 8 %u", id, P(kLike8), G(8));
    EXPECT(P(kSeat12) == G(12), "seat 12: %u: port %u, id 12 %u", id, P(kSeat12), G(12));
    // where the original reaches the mask test with a row: the OR over every character id (the fakes' masks are
    // never 0: their words are addresses 0x6xxxxxxx)
    u32 any = 0;
    for (u32 c = 1; c <= 32; ++c) any |= G(c);
    const hi::Decoded d = hi::Decode(kT, id);
    const u32 nobody = G(33);  // (bit 32 of a mask: never)
    reached += d.type == 3 && any;
    EXPECT(P(kWeapons) == (d.type == 3 ? any : nobody), "kinds weapon: %u (type %u): port %u", id, d.type, P(kWeapons));
    EXPECT(P(kNeither) == nobody, "no equips, no seat: %u: port %u, want %u", id, P(kNeither), nobody);
    const u32 want15 = id == kListedWeapon ? any : id == kListedConsumable ? G(8) : nobody;
    EXPECT(P(kItems) == want15, "items: %u: port %u, want %u", id, P(kItems), want15);
    n += 12;
  }
  EXPECT(reached > 50, "weapon rows reached %d", reached);
  eq::SetRules({});
  for (u32 id = 0; id <= 9000; id += 7)
    EXPECT(Call1(m, sub_823C98B0, id, kLike8).r3 == Call1(m, gen_sub_823C98B0, id, 33).r3, "rules cleared: %u", id);
  eq::SetResolvers(nullptr, nullptr);
  g_answer_without_r4 = false;
  std::printf("equipment rules: %d checks\n", n);
}

}  // namespace

// items.json's declarations: what the parser keeps and refuses; the port's answer for a declared id; every other id
// unchanged (the equivalence above ran with no declarations).
void TestDecl() {
  namespace d = hi::decl;
  std::vector<d::Decl> out;
  std::vector<std::string> log;
  EXPECT(!d::Parse("not json", &out, &log) && out.empty(), "decl: bad JSON refused");
  EXPECT(!d::Parse("{\"version\":2,\"items\":[]}", &out, &log), "decl: version 2 refused");
  u32 g101 = 0, s300 = 0;
  EXPECT(hi::IdOf(kT, 9, 101, &g101) && hi::IsExt(g101), "IdOf glyph 101");  // a 102nd glyph
  EXPECT(hi::IdOf(kT, 6, 300, &s300) && hi::IsExt(s300), "IdOf soul 300");
  const u32 g20 = kT[9] + 20;  // a mod glyph inside the stock range
  const u32 sw = kT[5] + 30;   // a subweapon
  const u32 wp = kT[3] + 7;    // a weapon
  char text[2048];
  std::snprintf(text, sizeof text,
                "{\"version\":1,\"items\":["
                "{\"uuid\":\"a\",\"id\":%u,\"kind\":\"glyph\",\"slot\":\"special\"},"  // kept: 12
                "{\"uuid\":\"b\",\"id\":%u,\"kind\":\"glyph\",\"slot\":\"skill\"},"    // kept: 8
                "{\"uuid\":\"c\",\"id\":%u,\"kind\":\"soul\",\"slot\":\"enchant\"},"   // kept: 13
                "{\"uuid\":\"d\",\"id\":%u,\"kind\":\"subweapon\"},"                    // no slot: nothing
                "{\"uuid\":\"e\",\"id\":%u,\"kind\":\"weapon\",\"slot\":\"skill\"},"   // weapon: refused
                "{\"uuid\":\"f\",\"id\":%u,\"kind\":\"spell\",\"slot\":\"skill\"},"    // kind mismatch: refused
                "{\"uuid\":\"g\",\"id\":%u,\"kind\":\"glyph\",\"slot\":\"hat\"},"      // unknown slot: refused
                "{\"uuid\":\"h\",\"id\":%u,\"kind\":\"glyph\",\"slot\":\"skill\"},"    // twice: the first kept
                "{\"uuid\":\"i\",\"id\":0,\"kind\":\"glyph\",\"slot\":\"skill\"}"      // no id: refused
                "],\"layouts\":[]}",
                g101, g20, s300, sw, wp, g20, g20, g101);
  log.clear();
  EXPECT(d::Parse(text, &out, &log), "decl: parse");
  EXPECT(out.size() == 3, "decl: %zu kept (3)", out.size());
  EXPECT(log.size() == 5, "decl: %zu refusals logged (5)", log.size());
  d::Set(out);
  EXPECT(d::SlotCategory(g101) == d::kSpecial && d::SlotCategory(g20) == d::kSkill &&
             d::SlotCategory(s300) == d::kEnchant && d::SlotCategory(sw) == d::kNone,
         "decl: SlotCategory");

  GuestMem a, b;
  Setup(a);
  b.CopyFrom(a);
  const Run r1 = Call1(a, sub_823C96C8, g101, 0);
  EXPECT(r1.r3 == 12 && r1.log.empty(), "decl: 823C96C8(declared glyph 101) = %u, %zu calls", r1.r3, r1.log.size());
  const Run r2 = Call1(a, sub_823C96C8, s300, 0);
  EXPECT(r2.r3 == 13, "decl: 823C96C8(declared soul 300) = %u", r2.r3);
  const Run r3 = Call1(a, sub_823C96C8, g20, 0);
  EXPECT(r3.r3 == 8, "decl: 823C96C8(declared glyph 20) = %u", r3.r3);
  // every official and undeclared id: the original's answer and calls
  int n = 0;
  for (u32 id = 0; id <= 9000; ++id) {
    if (d::SlotCategory(id) != d::kNone) continue;
    const Run g = Call1(b, gen_sub_823C96C8, id, 0);
    const Run q = Call1(a, sub_823C96C8, id, 0);
    EXPECT(g.r3 == q.r3 && g.log == q.log, "decl: 823C96C8(%u) differs with declarations set", id);
    ++n;
  }
  d::Set({});
  EXPECT(d::SlotCategory(g101) == d::kNone, "decl: cleared");
  std::printf("decl: %d ids unchanged\n", n);
}

// ---- 5: the equip check
constexpr u32 kSave = 0x62000000;              // what sub_82223348 returns; its inventory bytes at +4120 + 1000 + id
constexpr u32 kSaveModel = kSave + 4120;
std::vector<PPCContext> g_saved;

// the rule in words: the slots a declared category takes
bool CategoryTakes(i32 category, u32 slot) {
  return category == hi::decl::kSkill ? slot >= 8 && slot <= 11 : static_cast<u32>(category) == slot;
}

void TestEquipCheck() {
  namespace d = hi::decl;
  GuestMem m;
  Setup(m);
  m.Map(kSave, 0x4000);
  const auto Own = [&](u32 id, bool owned) {  // (the copies are the byte's high half)
    const u8 v = owned ? 0x13 : 0x03;
    if (hi::IsExt(id)) hi::inv::Set(kSaveModel, id, v);
    else m.base()[kSaveModel + hi::inv::kInvOffset + id] = v;
  };
  const auto Check = [&](Fn f, u32 character, u32 id, u32 slot) {
    PPCContext c = NewContext(kStack + kStackSize - 0x100);
    c.r3.u64 = character;
    c.r4.u64 = id;
    c.r5.u64 = slot;
    f(c, m.base());
    EXPECT(g_saved.empty(), "the frames are balanced");
    return c.r3.u32 & 0xFF;
  };
  // (r5 as the check leaves it, the slot: the fakes answer from it too)
  const auto May = [&](u32 id, u32 character, u32 slot) {
    PPCContext c = NewContext(kStack + kStackSize - 0x100);
    c.r3.u64 = id;
    c.r4.u64 = character;
    c.r5.u64 = slot;
    sub_823C98B0(c, m.base());
    return (c.r3.u32 & 0xFF) != 0;
  };
  for (u32 id = 1; id < 8331; ++id) Own(id, id % 7 != 0);

  // declared: one id in and one past the stock range of each skill kind, in each category. Martial art 0 in the special
  // slot is the Kicks mod's Kick.
  std::vector<u32> ids;
  for (u32 type = 5; type <= 12; ++type)
    for (u32 index : {0u, 3u, kT[type + 1] - kT[type] + 1}) {
      u32 id = 0;
      EXPECT(hi::IdOf(kT, type, index, &id), "IdOf %u %u", type, index);
      ids.push_back(id);
    }
  int taken = 0, refused = 0, forbidden = 0, same = 0;
  for (i32 category : {d::kSkill, d::kSpecial, d::kEnchant}) {
    std::vector<d::Decl> decls;
    for (u32 id : ids) {
      d::Decl one;
      one.id = id;
      one.category = category;
      decls.push_back(one);
    }
    d::Set(decls);
    for (u32 id : ids)
      for (const bool owned : {true, false}) {
        Own(id, owned);
        for (u32 character : {1u, 3u, 6u, 11u})
          for (u32 slot = 0; slot < 15; ++slot) {
            const bool takes = CategoryTakes(category, slot), may = May(id, character, slot);
            const bool want = owned && takes && may;
            const u32 got = Check(port_sub_8245A000, character, id, slot);
            EXPECT(got == want, "equip check: id %u declared %d, character %u, slot %u, owned %d, may %d: %u, want %d", id,
                   category, character, slot, owned, may, got, want);
            // the save model's set asks this one: the stage start can't take off what the menu put in
            EXPECT((Call1(m, gen_sub_8245A328, id, slot).r3 & 0xFF) == takes, "the model's rule: id %u slot %u", id, slot);
            taken += want;
            refused += owned && !takes;
            forbidden += owned && takes && !may;
          }
      }
    // every stock id without a declaration: the original's answer, in every slot
    for (u32 id = 0; id < 8331; ++id) {
      if (d::SlotCategory(id) != d::kNone) continue;
      for (u32 slot = 0; slot < 15; ++slot) {
        const u32 g = Check(gen_sub_8245A000, 3, id, slot), q = Check(port_sub_8245A000, 3, id, slot);
        EXPECT(g == q, "equip check: stock id %u slot %u: %u, the original %u", id, slot, q, g);
        same += g != 0;
      }
    }
  }
  EXPECT(taken > 50 && refused > 50 && forbidden > 50 && same > 1000, "equip check: %d taken, %d refused, %d forbidden, %d",
         taken, refused, forbidden, same);
  // a declaration without a slot ("shot" only) and a cleared list: the game's rule again (martial art 0: nowhere)
  for (const bool shot_only : {true, false}) {
    d::Decl one;
    one.id = kT[12];
    if (shot_only) d::Set({one});
    else d::Set({});
    Own(kT[12], true);
    for (u32 slot = 0; slot < 15; ++slot)
      EXPECT(Check(port_sub_8245A000, 3, kT[12], slot) == 0, "martial art 0 without a slot of its own in slot %u", slot);
  }
  hi::inv::Clear(kSaveModel);
  std::printf("equip check: %d taken, %d refused by slot, %d by character; %d stock answers kept\n", taken, refused,
              forbidden, same);
}

// "game_characters" (equip.h): for every official character the port gives the original's answer, plus the listed items
// and kinds for a character with an entry; run through the original and the port over every item id.
void TestGameAdded() {
  GuestMem m;
  Setup(m);
  g_answer_without_r4 = true;
  constexpr u32 kOfficial[] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
  Uuid a, b;
  ItemUuid(kListedWeapon, &a);
  ItemUuid(kListedConsumable, &b);
  std::map<uint32_t, eq::Added> added;
  added[1].items = {a, b};
  added[5].kinds = 1u << 6;  // soul
  added[16].kinds = 1u << 13;  // consumable
  int n = 0, more = 0;
  for (const bool declared : {false, true}) {
    eq::SetResolvers(&RunUuid, &ItemUuid);
    eq::SetGameAdded(declared ? added : std::map<uint32_t, eq::Added>{});
    for (u32 id = 0; id <= 9000; ++id) {
      const auto G = [&](u32 c) { return Call1(m, gen_sub_823C98B0, id, c).r3; };
      u32 any = 0;  // (the original reaches a test that some character passes)
      for (u32 c = 1; c <= 32; ++c) any |= G(c);
      const u32 type = hi::Decode(kT, id).type;
      for (u32 c : kOfficial) {
        const bool plus = declared && ((c == 1 && (id == kListedWeapon || id == kListedConsumable)) ||
                                       (c == 5 && type == 6) || (c == 16 && type == 13));
        const u32 game = G(c), want = plus ? game | any : game, got = Call1(m, sub_823C98B0, id, c).r3;
        EXPECT(got == want, "%u for %u (declared %d): port %u, want %u", id, c, declared, got, want);
        more += got != game;
        ++n;
      }
    }
    if (!declared) EXPECT(more == 0, "nothing declared: %d answers changed", more);
  }
  EXPECT(more > 10, "declared: only %d answers changed", more);
  eq::SetGameAdded({});
  eq::SetResolvers(nullptr, nullptr);
  g_answer_without_r4 = false;
  std::printf("game characters: %d checks, %d answers added\n", n, more);
}

extern "C" {
REX_FUNC(__savegprlr_29) { (void)base; g_saved.push_back(ctx); }
REX_FUNC(__restgprlr_29) {
  (void)base;
  ctx.r29 = g_saved.back().r29, ctx.r30 = g_saved.back().r30, ctx.r31 = g_saved.back().r31;
  g_saved.pop_back();
}
REX_FUNC(sub_82223348) { (void)base; ctx.r3.u64 = kSave; }
REX_FUNC(sub_8245A328) { gen_sub_8245A328(ctx, base); }
}

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  TestCodec();
  TestEquivalence();
  TestExtension();
  TestPackageOf();
  TestEquip();
  TestGameAdded();
  TestBuildId();
  TestKindLoop();
  TestWalkExit();
  TestInv();
  TestDecl();
  TestEquipCheck();
  std::printf(g_fail ? "test_items: %d FAILED\n" : "test_items: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
