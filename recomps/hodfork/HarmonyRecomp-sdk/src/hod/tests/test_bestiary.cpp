// openhod: the Monster Compendium (OPENHOD_UUID_CONTENT.md §3): the table (src/hod/bestiary.cpp) and the ports
// (src/hod/ports/bestiary_ports.cpp, compendium_page.cpp) against the game's generated originals (gen/bestiary.inc).
//
// Equivalence: two fake guest memories set up the same way; the generated original runs on one, the port on the
// other, with stock inputs (record indexes below 256, the table seeded from the stock array as a save load does).
// Every game function they call is a fake that logs its name and r3-r6; the two runs must leave the same bytes in
// every compared range and make the same calls. Then the ports' own behaviour: indexes above 255 counted and listed,
// the mirror, the OHEN chunk, legacy slots.
#include "gen_harness.h"

#include <algorithm>
#include <cstring>
#include <functional>
#include <map>
#include <string>
#include <vector>

#include "../bestiary.h"
#include "../chars/current.h"
#include "../ports/bestiary_ports.h"
#include "../ports/compendium_drops.h"
#include "../ports/textbank.h"
#include "../scriptenemy/standins.h"
#include "../spawn/ended.h"

// every function the copies call (defined below as fakes)
#define DECL(n) extern "C" REX_FUNC(n);
DECL(sub_8243F6D0) DECL(sub_82232C78) DECL(sub_82232BA0) DECL(sub_822329C8) DECL(sub_82242F18) DECL(sub_82243248)
DECL(sub_82223348) DECL(sub_8224B910) DECL(sub_8245CD58) DECL(sub_82227480) DECL(sub_8245CCE8) DECL(sub_8228C970)
DECL(sub_82281D60) DECL(sub_823F72B0) DECL(sub_823EBF98) DECL(sub_8224D008) DECL(sub_825FC4B0) DECL(sub_823916C0)
DECL(sub_8224BA18) DECL(sub_823717A0) DECL(sub_82371880) DECL(sub_823C8D50) DECL(sub_823CA6D8) DECL(sub_823DC188)
DECL(sub_823F9370) DECL(sub_823FEB30) DECL(sub_823FEC10) DECL(sub_823FECF0) DECL(sub_8245D9A0) DECL(sub_82755180)
DECL(sub_827551C0) DECL(rexshim_memcpy) DECL(fake_virtual)
#undef DECL
#define DECL2(n) extern "C" REX_FUNC(n);

#include "gen/bestiary.inc"

// the entry page's builder: its pictures (the port: run_tests.cmd copies it out of ports/chars_wide_gen.cpp)
DECL2(sub_823F82A0) DECL2(sub_8224B980) DECL2(sub_823D2280) DECL2(sub_823F8110) DECL2(sub_82470C18) DECL2(sub_824760C0)
DECL2(sub_82619BF0) DECL2(__savegprlr_27) DECL2(__restgprlr_27)
#undef DECL2
#include "gen/compendium_entry.inc"
#include "compendium_entry_port.inc"

namespace bs = hod::bestiary;
using gen_harness::GuestMem;
using gen_harness::NewContext;

// the ports (built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_82247990);
extern "C" REX_FUNC(sub_82285218);
extern "C" REX_FUNC(sub_823F7178);
extern "C" REX_FUNC(sub_823F82A0);

namespace {

constexpr u32 kHeapRec = 0x828F0000, kHeapRecSize = 0x8000;  // 0x828F5778 (+4: the parent heap)
constexpr u32 kGlob = 0x8291C000, kGlobSize = 0x4000;        // 0x8291D8F4 record manager, 0x8291D968 players
constexpr u32 kGame = 0x40000000, kGameSize = 0x10000;       // sub_82223348's result; the model at +4120
constexpr u32 kKills = kGame + 4120 + bs::kKillsOffset;
constexpr u32 kObj = 0x41000000, kObjSize = 0x20000;         // the enemy (fields up to +0xFFFF)
constexpr u32 kRecs = 0x42000000, kRecStride = 0x100, kRecsSize = 0x80000;  // records (+76 listed flag, +80 name)
constexpr u32 kMgr = 0x43000000;                              // record manager (+656: the last index)
constexpr u32 kHeap = 0x44000000, kHeapSize = 0x100000;       // the fake allocator (16-byte slots)
constexpr u32 kMisc = 0x45000000, kMiscSize = 0x100000;       // vectors, attached objects, players, the page
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kBossRecord = 40;  // what sub_8224B910 gives for the boss name

struct Call {
  std::string fn;
  u32 r3, r4, r5, r6;
  bool operator==(const Call& o) const {
    return fn == o.fn && r3 == o.r3 && r4 == o.r4 && r5 == o.r5 && r6 == o.r6;
  }
};

// One fake world: memory, the call log, and what the fakes answer.
struct World {
  GuestMem m;
  std::vector<Call> log;
  u32 heap_next = kHeap;
  u32 nrec = 0;                        // records 0..nrec-1 exist
  u8 host = 1;                         // sub_8243F6D0's answer
  std::map<u32, u8> vanswer;           // indirect call: object -> answer (r3)
  std::map<u32, u32> cd58;             // sub_8245CD58: player entry -> character object
  bool alloc_size_in_log = true;
  World() {
    m.Map(0, 0x1000000);  // null pointers read zeros (the page follows many): calls go to the generic fake
    m.Map(0x82000000, 0x980000);  // the image: constants, the boss name, the heap record, the globals (zeros)
    for (auto [a, s] : {std::pair{kGame, kGameSize}, {kObj, kObjSize}, {kRecs, kRecsSize}, {kMgr, 0x1000u}, {kHeap, kHeapSize},
                        {kMisc, kMiscSize}, {kStack, kStackSize}})
      m.Map(a, s);
    m.W32(0x828F5778 + 4, 0x828F7000);  // the parent heap
    m.W32(0x8291D8F4, kMgr);
    // the item type table (items.h): the page builds item ids off it
    const u32 types[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
    for (u32 i = 0; i < 17; ++i) m.W32(0x821D4878 + 4 * i, types[i]);
  }
  u32 Rec(u32 r) const { return kRecs + r * kRecStride; }
  void AddRecords(u32 n, const std::function<bool(u32)>& listed) {
    nrec = n;
    m.W32(kMgr + 656, n - 1);
    for (u32 r = 0; r < n; ++r) {
      m.W8(Rec(r) + 76, 0);
      m.W8(Rec(r) + 77, listed(r) ? 1 : 0);
    }
  }
};
World* g_w = nullptr;

void Log(const char* fn, PPCContext& c) { g_w->log.push_back({fn, c.r3.u32, c.r4.u32, c.r5.u32, c.r6.u32}); }

PPCFunc* Resolve(u32 guest);

bool Same(World& a, World& b, const char* what) {
  bool ok = true;
  for (auto [s, n] : {std::pair{kGame, kGameSize}, {kObj, kObjSize}, {kRecs, kRecsSize}, {kHeap, kHeapSize},
                      {kMisc, kMiscSize}, {kHeapRec, kHeapRecSize}, {kGlob, kGlobSize}}) {
    const u32 d = GuestMem::FirstDiff(a.m, b.m, s, n);
    if (d) {
      std::printf("  %s: first difference at %08X (gen %02X, port %02X)\n", what, d, a.m.R8(d), b.m.R8(d));
      ok = false;
    }
  }
  if (!(a.log == b.log)) {
    ok = false;
    std::printf("  %s: calls differ (gen %zu, port %zu)\n", what, a.log.size(), b.log.size());
    for (size_t i = 0; i < std::max(a.log.size(), b.log.size()); ++i) {
      const Call* x = i < a.log.size() ? &a.log[i] : nullptr;
      const Call* y = i < b.log.size() ? &b.log[i] : nullptr;
      if (x && y && *x == *y) continue;
      std::printf("    #%zu gen %s %08X %08X %08X | port %s %08X %08X %08X\n", i, x ? x->fn.c_str() : "-",
                  x ? x->r3 : 0, x ? x->r4 : 0, x ? x->r5 : 0, y ? y->fn.c_str() : "-", y ? y->r3 : 0,
                  y ? y->r4 : 0, y ? y->r5 : 0);
      break;
    }
  }
  return ok;
}

// ---- the resolver: record r <-> a made-up UUID; official below 56
bool TUuidOf(u32 r, hod::ids::Uuid* out) {
  if (r == 0xFFFFFFFFu || r >= 2000) return false;
  *out = {};
  out->b[0] = 0xEE;
  out->b[14] = u8(r >> 8);
  out->b[15] = u8(r);
  return true;
}
bool TIndexOf(const hod::ids::Uuid& u, u32* r) {
  if (u.b[0] != 0xEE) return false;
  *r = (u32(u.b[14]) << 8) | u.b[15];
  return *r < 2000 && *r != 1999;  // 1999: "not installed" (dormant)
}
bool TOfficial(u32 r) { return r < 56; }
const bs::Resolver kRes{TUuidOf, TIndexOf, TOfficial};
u32 TNow() { return 1234567; }

hod::ids::Uuid U(u32 r) {
  hod::ids::Uuid u;
  TUuidOf(r, &u);
  return u;
}
const bs::Entry* Find(const std::vector<bs::Entry>& t, u32 r) {
  for (const auto& e : t)
    if (e.uuid == U(r)) return &e;
  return nullptr;
}

}  // namespace

// (the mods' drops on the page: test_compendium_drops.cpp)
void hod::compendium_drops::Opened(PPCContext&, uint8_t*, uint32_t) {}

// ---- the fakes (every game function the originals and the ports call)
#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(sub_8243F6D0) { Log("8243F6D0", ctx); ctx.r3.u64 = g_w->host; }
FAKE(sub_82232C78) { Log("82232C78", ctx); ctx.r3.u64 = g_w->m.R32(ctx.r3.u32) & 1; }
FAKE(sub_82232BA0) { Log("82232BA0", ctx); ctx.r3.u64 = kMisc + 0x8000; }
FAKE(sub_822329C8) { Log("822329C8", ctx); }
FAKE(sub_82242F18) { Log("82242F18", ctx); }
FAKE(sub_82243248) { Log("82243248", ctx); }
FAKE(sub_82223348) {  // no arguments: logged without registers
  g_w->log.push_back({"82223348", 0, 0, 0, 0});
  ctx.r3.u64 = kGame;
}
FAKE(sub_8224B910) {  // the record index for a name (0xFFFFFFFF: none)
  Log("8224B910", ctx);
  const u32 p = ctx.r3.u32;
  if (p == 0x821E1630) ctx.r3.u64 = kBossRecord;
  else if (p >= kRecs && p < kRecs + kRecsSize && (p - kRecs) % kRecStride == 80 && (p - kRecs) / kRecStride < g_w->nrec)
    ctx.r3.u64 = (p - kRecs) / kRecStride;
  else ctx.r3.u64 = 0xFFFFFFFFu;
}
FAKE(sub_8245CD58) {
  Log("8245CD58", ctx);
  auto it = g_w->cd58.find(ctx.r3.u32);
  ctx.r3.u64 = it == g_w->cd58.end() ? 0 : it->second;
}
FAKE(sub_82227480) { Log("82227480", ctx); }
FAKE(sub_8245CCE8) { Log("8245CCE8", ctx); ctx.r3.u64 = 0x5151; ctx.r5.u64 = 0x77; }
FAKE(sub_8228C970) { Log("8228C970", ctx); ctx.r5.u64 = 0x99; }
FAKE(sub_82281D60) {
  Log("82281D60", ctx);
  if (ctx.f1.f64 != 0.0) g_w->log.push_back({"f1!=0", 0, 0, 0, 0});
}
FAKE(sub_823F72B0) {  // clear the list: end = begin
  Log("823F72B0", ctx);
  g_w->m.W32(ctx.r3.u32 + 12 + 8, g_w->m.R32(ctx.r3.u32 + 12 + 4));
}
FAKE(sub_823EBF98) {  // reserve(vec, n)
  Log("823EBF98", ctx);
  const u32 v = ctx.r3.u32, n = ctx.r4.u32 + 1;
  if (g_w->m.R32(v + 4) == 0) {
    const u32 b = kMisc + 0x10000;
    g_w->m.W32(v + 4, b);
    g_w->m.W32(v + 8, b);
    g_w->m.W32(v + 12, b + (n / 2) * 4);  // half: the rest goes through the insert
  }
}
FAKE(sub_8224D008) {  // record by index
  Log("8224D008", ctx);
  const u32 r = ctx.r4.u32;
  ctx.r3.u64 = r < g_w->nrec ? g_w->Rec(r) : 0;
}
FAKE(sub_825FC4B0) {  // alloc(parent, size, align): 16-byte slots, so both runs get the same addresses
  if (g_w->alloc_size_in_log) Log("825FC4B0", ctx);
  else g_w->log.push_back({"825FC4B0", ctx.r3.u32, 0, ctx.r5.u32, 0});
  const u32 p = g_w->heap_next;
  g_w->heap_next += 16;
  ctx.r3.u64 = p;
}
FAKE(sub_823916C0) {  // insert(vec, pos, &value) at the end, growing
  Log("823916C0", ctx);
  const u32 v = ctx.r3.u32, val = g_w->m.R32(ctx.r5.u32);
  const u32 b = g_w->m.R32(v + 4), e = g_w->m.R32(v + 8);
  g_w->m.W32(e, val);
  g_w->m.W32(v + 8, e + 4);
  g_w->m.W32(v + 12, e + 4 + 64);
  (void)b;
}
// the page's calls: logged; answers 0 (sub_8224BA18: a package number from the index)
u32 g_package = 0;  // (not 0: the package every record comes from)
FAKE(sub_8224BA18) { Log("8224BA18", ctx); ctx.r3.u64 = g_package ? g_package : (ctx.r3.u32 * 7) & 0x3F; }
FAKE(sub_823717A0) { Log("823717A0", ctx); ctx.r3.u64 = 0; }
FAKE(sub_82371880) { Log("82371880", ctx); ctx.r3.u64 = 0; }
FAKE(sub_823C8D50) { Log("823C8D50", ctx); ctx.r3.u64 = 0; }
FAKE(sub_823CA6D8) { Log("823CA6D8", ctx); ctx.r3.u64 = 0; }
FAKE(sub_823DC188) { Log("823DC188", ctx); ctx.r3.u64 = 0; }
bool g_item_known = false;  // sub_823F9370's answer (the page shows an item only when it is known)
FAKE(sub_823F9370) { Log("823F9370", ctx); ctx.r3.u64 = g_item_known ? 1 : 0; }
FAKE(sub_823FEB30) { Log("823FEB30", ctx); ctx.r3.u64 = 0; }
FAKE(sub_823FEC10) { Log("823FEC10", ctx); ctx.r3.u64 = 0; }
FAKE(sub_823FECF0) { Log("823FECF0", ctx); ctx.r3.u64 = 0; }
FAKE(sub_8245D9A0) { Log("8245D9A0", ctx); ctx.r3.u64 = 0; }
FAKE(sub_82755180) { Log("82755180", ctx); ctx.r3.u64 = 0; }
FAKE(sub_827551C0) { Log("827551C0", ctx); ctx.r3.u64 = 0; }
FAKE(sub_8224B980) { Log("8224B980", ctx); ctx.r3.u64 = 0x5000 + ctx.r3.u32; }  // a record index -> its picture
FAKE(sub_823D2280) { Log("823D2280", ctx); }
FAKE(sub_823F8110) { Log("823F8110", ctx); }
FAKE(sub_82470C18) { Log("82470C18", ctx); }
FAKE(sub_824760C0) { Log("824760C0", ctx); }  // a picture put in its place on the page
FAKE(sub_82619BF0) { Log("82619BF0", ctx); }
FAKE(__savegprlr_27) { gen___savegprlr_27(ctx, base); }
FAKE(__restgprlr_27) { gen___restgprlr_27(ctx, base); }
FAKE(rexshim_memcpy) {  // memcpy(dst, src, n)
  Log("memcpy", ctx);
  std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32);
}
// the save and restore helpers: the copies (the page port calls them by their game names)
FAKE(__savegprlr_17) { gen___savegprlr_17(ctx, base); }
FAKE(__restgprlr_17) { gen___restgprlr_17(ctx, base); }
FAKE(__savefpr_28) { gen___savefpr_28(ctx, base); }
FAKE(__restfpr_28) { gen___restfpr_28(ctx, base); }
FAKE(__savegprlr_24) { gen___savegprlr_24(ctx, base); }
FAKE(__restgprlr_24) { gen___restgprlr_24(ctx, base); }
FAKE(__savegprlr_26) { gen___savegprlr_26(ctx, base); }
FAKE(__restgprlr_26) { gen___restgprlr_26(ctx, base); }
// an indirect call: logged with its address; answers by object (r3)
FAKE(fake_virtual) {
  Log("virtual", ctx);
  auto it = g_w->vanswer.find(ctx.r3.u32);
  ctx.r3.u64 = it == g_w->vanswer.end() ? 0 : it->second;
}
namespace {
PPCFunc* Resolve(u32) { return &fake_virtual; }
}  // namespace

namespace {

// Runs `fn` on world `w` with r3 = arg; the non-volatile registers must come back as they went in.
void Run(World& w, PPCFunc* fn, u32 arg, const char* what) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  for (int i = 14; i < 32; ++i) (&c.r14)[i - 14].u64 = 0x1000 + i;
  c.f31.f64 = 3.5;
  c.r3.u64 = arg;
  const PPCContext before = c;
  fn(c, w.m.base());
  bool regs = c.r1.u64 == before.r1.u64 && c.f31.f64 == 3.5;
  for (int i = 14; i < 32; ++i) regs &= (&c.r14)[i - 14].u64 == (&before.r14)[i - 14].u64;
  EXPECT(regs, "%s: non-volatile registers changed", what);
}

// A vtable whose slots all point at one code address (the generic fake takes any address).
void Vtable(World& w, u32 obj) {
  w.m.W32(obj, kMisc + 0xF000);
  for (u32 s = 0; s < 256; s += 4) w.m.W32(kMisc + 0xF000 + s, 0x82300000 + s);
}

// ---- the kill handler and the boss death
struct KillCase {
  const char* name;
  u32 record;        // record index of the enemy (its +192), or ~0 for none
  u8 counted;        // the once-byte at +0x10000-3167
  u8 host;
  u32 handle;        // +548
  int attached;      // objects in the two vectors
  int players;       // 0..6 players taken; with 6, `standing` of them answer 0 twice
  int standing;
  u32 stock_kills;   // kills[record] before
};

void SetupKill(World& w, const KillCase& k) {
  w.AddRecords(300, [](u32) { return true; });
  w.host = k.host;
  if (k.record != ~0u) w.m.W32(kObj + 192, w.Rec(k.record));
  w.m.W8(kObj + 0x10000 - 3167, k.counted);
  w.m.W8(kObj + 554, 0);
  w.m.W32(kObj + 552, 0x00010000);  // +552 u16 = 1
  w.m.W32(kObj + 548, k.handle);
  w.m.W8(kObj + 544, k.attached ? 1 : 0);
  // the two vectors at +260 (+264 begin, +268 end) and +244 (+248, +252)
  for (int v = 0; v < 2; ++v) {
    const u32 arr = kMisc + 0x1000 + v * 0x100, beginf = v ? kObj + 248 : kObj + 264;
    for (int i = 0; i < k.attached; ++i) {
      const u32 o = kMisc + 0x2000 + v * 0x400 + i * 0x80;
      Vtable(w, o);
      w.m.W32(arr + i * 4, o);
      if (i % 2 == 0) w.vanswer[o] = 1;
    }
    w.m.W32(beginf, arr);
    w.m.W32(beginf + 4, arr + k.attached * 4);
  }
  w.m.W8(kObj + 236, 1);
  w.m.W8(kObj + 62368, k.players ? 1 : 0);
  if (k.players) {
    const u32 pt = kMisc + 0x3000, slots = kMisc + 0x3100;
    w.m.W32(0x8291D968, pt);
    w.m.W32(pt + 20, slots);
    for (int i = 0; i < k.players; ++i) {
      const u32 e = kMisc + 0x3200 + i * 0x10, q = kMisc + 0x4000 + i * 0x1000, ch = kMisc + 0x9000 + i * 0x80;
      w.m.W32(slots + i * 4, e);
      w.cd58[e] = q;
      w.m.W32(q + 2340, ch);
      Vtable(w, ch);
      if (i >= k.standing) w.vanswer[ch] = 1;
    }
  }
  if (k.record != ~0u && k.record < 256) w.m.W32(kKills + k.record * 4, k.stock_kills);
  w.m.W32(kKills + kBossRecord * 4, 7);
}

void TestKill() {
  const KillCase cases[] = {
      {"plain kill", 5, 0, 1, 0xFFFFFFFF, 0, 0, 0, 3},
      {"counted already", 5, 1, 1, 0xFFFFFFFF, 0, 0, 0, 3},
      {"no record", ~0u, 0, 1, 0xFFFFFFFF, 0, 0, 0, 0},
      {"mod record below 256", 120, 0, 0, 0x10, 3, 0, 0, 0},
      {"at the cap", 9, 0, 1, 0x11, 1, 0, 0, 999999},
      {"handle, attached", 12, 0, 1, 0x10, 4, 0, 0, 1},
      {"six players, five down", 30, 0, 1, 0xFFFFFFFF, 0, 6, 1, 0},
      {"six players, two standing", 30, 0, 1, 0xFFFFFFFF, 2, 6, 2, 0},
      {"five players", 31, 0, 1, 0xFFFFFFFF, 0, 5, 0, 0},
  };
  for (const auto& k : cases) {
    for (int boss = 0; boss < 2; ++boss) {
      World a, b;
      SetupKill(a, k);
      SetupKill(b, k);
      b.cd58 = a.cd58;
      if (boss) {
        a.m.W8(kObj + 63400, k.counted);
        b.m.W8(kObj + 63400, k.counted);
      }
      bs::LoadBegin(b.m.base(), kKills);  // the table as a save load leaves it
      bs::LoadEnd(b.m.base(), kKills, false);
      std::string what = std::string(boss ? "boss death: " : "kill: ") + k.name;
      Run(a, boss ? &gen_sub_82285218 : &gen_sub_82247990, kObj, what.c_str());
      Run(b, boss ? &sub_82285218 : &sub_82247990, kObj, what.c_str());
      EXPECT(Same(a, b, what.c_str()), "%s: the port differs from the original", what.c_str());
    }
  }
}

// Above 255: stock doesn't count; the port counts in the table (not the array), and the page shows it.
void TestKillAbove255() {
  World w;
  SetupKill(w, {"", 290, 0, 1, 0xFFFFFFFF, 0, 0, 0, 0});
  w.AddRecords(300, [](u32) { return true; });
  bs::LoadBegin(w.m.base(), kKills);
  Run(w, &sub_82247990, kObj, "kill 290");
  w.m.W8(kObj + 0x10000 - 3167, 0);
  Run(w, &sub_82247990, kObj, "kill 290 again");
  const auto t = bs::Snapshot();
  const bs::Entry* e = Find(t, 290);
  EXPECT(e && e->kills == 2 && (e->flags & bs::kFlagSeen) && e->first_kill_time == 1234567,
         "record 290: 2 kills, seen, time (got %u)", e ? e->kills : 0);
  EXPECT(w.m.R32(kKills + (290 & 0xFF) * 4) == 0, "record 290 must not touch kills[34]");
  // a mod record below 256: mirrored into the array
  World v;
  SetupKill(v, {"", 100, 0, 1, 0xFFFFFFFF, 0, 0, 0, 0});
  bs::LoadBegin(v.m.base(), kKills);
  Run(v, &sub_82247990, kObj, "kill 100");
  EXPECT(v.m.R32(kKills + 100 * 4) == 1, "record 100 mirrored (got %u)", v.m.R32(kKills + 100 * 4));
  // a level's own thing (scriptenemy/standins.h): the rest of its end is the game's, but it is no kill
  World o;
  SetupKill(o, {"", 100, 0, 1, 0xFFFFFFFF, 0, 0, 0, 0});
  bs::LoadBegin(o.m.base(), kKills);
  hod::scriptenemy::g_is_object = +[](u32 s) { return s == kObj; };
  Run(o, &sub_82247990, kObj, "a thing's end");
  hod::scriptenemy::g_is_object = nullptr;
  const auto drops = [](const World& at) {
    return std::count_if(at.log.begin(), at.log.end(), [](const Call& c) { return c.fn.find("82242F18") != std::string::npos; });
  };
  EXPECT(o.m.R32(kKills + 100 * 4) == 0 && !Find(bs::Snapshot(), 100), "a thing is not counted");
  EXPECT(drops(o) == 1 && drops(v) == 1, "its drop is the game's");
  // one that ended with the enemy that let it go (spawn/ended.h): no item, no soul, no count, the rest as always
  World e2;
  SetupKill(e2, {"", 100, 0, 1, 0xFFFFFFFF, 0, 0, 0, 0});
  bs::LoadBegin(e2.m.base(), kKills);
  hod::spawn::g_ended_with_parent = +[](u32 s) { return s == kObj; };
  Run(e2, &sub_82247990, kObj, "ended with its parent");
  hod::spawn::g_ended_with_parent = nullptr;
  const auto souls = [](const World& at) {
    return std::count_if(at.log.begin(), at.log.end(), [](const Call& c) { return c.fn.find("82243248") != std::string::npos; });
  };
  EXPECT(e2.m.R32(kKills + 100 * 4) == 0 && !Find(bs::Snapshot(), 100), "one that ended is not counted");
  EXPECT(drops(e2) == 0 && souls(e2) == 0 && souls(v) == 1, "and gives nothing");
}

// ---- the list
void SetupList(World& w, u32 n) {
  w.AddRecords(n, [](u32 r) { return r % 3 != 1; });
  for (u32 r = 0; r < n && r < 256; ++r) w.m.W32(kKills + r * 4, r % 4 == 0 ? 0 : r);
  w.alloc_size_in_log = false;  // the port allocates 12 bytes where stock allocates 8
}

void TestList() {
  for (u32 n : {1u, 2u, 40u, 256u}) {
    World a, b;
    SetupList(a, n);
    SetupList(b, n);
    bs::LoadBegin(b.m.base(), kKills);
    bs::LoadEnd(b.m.base(), kKills, false);
    const u32 self = kMisc + 0x6000;
    Run(a, &gen_sub_823F7178, self, "list");
    Run(b, &sub_823F7178, self, "list");
    // the port's +8 index: check it, then clear it so the bytes compare
    const u32 begin = b.m.R32(self + 16), end = b.m.R32(self + 20);
    bool idx = true;
    for (u32 p = begin; p < end; p += 4) {
      const u32 ent = b.m.R32(p);
      idx &= b.m.R32(ent + 8) == (b.m.R32(ent) - kRecs) / kRecStride;
      b.m.W32(ent + 8, 0);
    }
    EXPECT(idx, "list %u: the u32 index at +8", n);
    std::string what = "list of " + std::to_string(n);
    EXPECT(Same(a, b, what.c_str()), "%s: the port differs from the original", what.c_str());
  }
  // 300 records: the port lists every one with its whole index, and "never defeated" from the table
  World w;
  SetupList(w, 300);
  bs::LoadBegin(w.m.base(), kKills);
  bs::LoadEnd(w.m.base(), kKills, false);
  w.m.W32(kObj + 192, w.Rec(299));
  w.m.W32(kObj + 548, 0xFFFFFFFF);
  Run(w, &sub_82247990, kObj, "kill 299");
  const u32 self = kMisc + 0x6000;
  Run(w, &sub_823F7178, self, "list 300");
  const u32 begin = w.m.R32(self + 16), end = w.m.R32(self + 20);
  u32 count = 0, last = 0, last_def = 0;
  for (u32 p = begin; p < end; p += 4, ++count) {
    last = w.m.R32(w.m.R32(p) + 8);
    last_def = w.m.R8(w.m.R32(p) + 5);
  }
  EXPECT(count == 200 && last == 299 && last_def == 0, "list of 300: %u entries, last %u never-defeated %u", count,
         last, last_def);
}

// ---- seen and hard (T-recomp-fork-uuid-bestiary-seen)
bool g_show = false;
bool ShowSource() { return g_show; }

void TestSeenHard() {
  // a kill on hard sets kFlagHard; one on normal doesn't
  for (int hard = 0; hard < 2; ++hard) {
    bs::Reset();
    World w;
    SetupKill(w, {"", 290, 0, 1, 0xFFFFFFFF, 0, 0, 0, 0});
    w.AddRecords(300, [](u32) { return true; });
    w.m.W8(kGame + 4036, static_cast<uint8_t>(hard));
    bs::LoadBegin(w.m.base(), kKills);
    Run(w, &sub_82247990, kObj, "kill 290");
    const auto t = bs::Snapshot();
    const bs::Entry* e = Find(t, 290);
    EXPECT(e && e->kills == 1 && ((e->flags & bs::kFlagHard) != 0) == (hard != 0), "kill on %s: hard flag %u",
           hard ? "hard" : "normal", e ? e->flags : 0);
  }
  // a mark before any other game-side use seeds the table first and is kept (the stock counts too)
  bs::Reset();
  World v;
  SetupList(v, 300);
  bs::MarkSeen(v.m.base(), kKills, 297);
  EXPECT((bs::FlagsOf(v.m.base(), kKills, 297) & bs::kFlagSeen) != 0, "mark before the seed: kept");
  EXPECT(bs::KillsOf(v.m.base(), kKills, 5) == 5 && v.m.R32(kKills + 5 * 4) == 5, "mark before the seed: counts kept");
  EXPECT(bs::FlagsOf(v.m.base(), kKills, 296) == 0, "unmarked: no flags");
  // the list: a seen, never-defeated entry is "never defeated" with the option off, known with it on
  const u32 self = kMisc + 0x6000;
  for (int on = 0; on < 2; ++on) {
    g_show = on != 0;
    bs::SetShowSeenSource(&ShowSource);
    Run(v, &sub_823F7178, self, "list 300 (seen)");
    const u32 begin = v.m.R32(self + 16), end = v.m.R32(self + 20);
    int found = -1, other = -1;
    for (u32 p = begin; p < end; p += 4) {
      const u32 ent = v.m.R32(p);
      if (v.m.R32(ent + 8) == 297) found = v.m.R8(ent + 5);
      if (v.m.R32(ent + 8) == 294) other = v.m.R8(ent + 5);
    }
    EXPECT(found == (on ? 0 : 1), "option %s: seen 297 never-defeated byte %d", on ? "on" : "off", found);
    EXPECT(other == 1, "option %s: unseen 294 stays never defeated (%d)", on ? "on" : "off", other);
  }
  bs::SetShowSeenSource(nullptr);
  g_show = false;
}

// ---- the page: stock entries, then an index above 255
void SetupPage(World& w, u32 entry_index) {
  w.AddRecords(300, [](u32) { return true; });
  for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, r * 3);
  const u32 page = kMisc + 0x7000, list = kMisc + 0x7800, arr = kMisc + 0x7C00, ent = kMisc + 0x7E00;
  w.m.W32(page + 196, list);
  w.m.W32(page + 188, 0);
  w.m.W32(list + 16, arr);
  w.m.W32(arr, ent);
  w.m.W32(ent, w.Rec(entry_index));
  w.m.W8(ent + 4, u8(entry_index));
  w.m.W8(ent + 5, 0);
  w.m.W32(ent + 8, entry_index);
}

void TestPage() {
  for (u32 r : {0u, 5u, 77u, 255u}) {
    World a, b;
    SetupPage(a, r);
    SetupPage(b, r);
    bs::LoadBegin(b.m.base(), kKills);
    bs::LoadEnd(b.m.base(), kKills, false);
    Run(a, &gen_sub_823F82A0, kMisc + 0x7000, "page");
    Run(b, &sub_823F82A0, kMisc + 0x7000, "page");
    std::string what = "page of record " + std::to_string(r);
    EXPECT(Same(a, b, what.c_str()), "%s: the port differs from the original", what.c_str());
  }
  // record 290 with 4 kills in the table: the bank lookup gets 290, the kills printed are 4
  World w;
  SetupPage(w, 290);
  bs::LoadBegin(w.m.base(), kKills);
  for (int i = 0; i < 4; ++i) bs::CountKill(w.m.base(), kKills, 290);
  Run(w, &sub_823F82A0, kMisc + 0x7000, "page 290");
  bool bank = false, kills = false;
  for (const auto& c : w.log) {
    bank |= c.fn == "8224BA18" && c.r3 == 290;
    kills |= c.fn == "827551C0" && c.r5 == 4;
  }
  EXPECT(bank && kills, "page 290: bank lookup with 290 (%d), kills 4 printed (%d)", bank, kills);
  // a record from package 77: its name's and description's ids carry the package's own upper bits (ports/textbank.h;
  // the original's are package 13's)
  for (const bool port : {false, true}) {
    World x;
    SetupPage(x, 5);
    g_package = 77;
    Run(x, port ? &sub_823F82A0 : &gen_sub_823F82A0, kMisc + 0x7000, "page of package 77");
    g_package = 0;
    int own = 0, other = 0;
    for (const auto& c : x.log)
      if (c.fn == "823DC188") {
        own += (c.r5 >> 22) == hod::textbank::WordOfPackage(77);
        other += (c.r5 >> 22) == (13u << 4);
      }
    EXPECT(port ? own > 0 && other == 0 : own == 0 && other > 0, "page of package 77 (%s): %d own ids, %d of package 13",
           port ? "port" : "original", own, other);
  }
  // a record item field (type << 16 | index) past its kind's stock range: the page names the extension id (items.h)
  for (const bool port : {false, true}) {
    World x;
    SetupPage(x, 5);
    x.m.W32(x.Rec(5) + 28, (13u << 16) | 5003u);  // consumable (type 13, 5000 stock indexes), index 5003
    g_item_known = true;
    Run(x, port ? &sub_823F82A0 : &gen_sub_823F82A0, kMisc + 0x7000, "page item");
    g_item_known = false;
    u32 named = 0;
    for (const auto& c : x.log)
      if (c.fn == "823C8D50") named = c.r3;
    const u32 want = port ? 0x10000u + (13u << 20) + 3u : 2321u + 5003u;
    EXPECT(named == want, "page item (%s): id %u, want %u", port ? "port" : "original", named, want);
  }
}

// ---- the entry page's builder: the pictures of the two entries it shows
void SetupEntry(World& w, u32 left, u32 right) {
  SetupPage(w, left);
  const u32 page = kMisc + 0x7000, list = kMisc + 0x7800, arr = kMisc + 0x7C00, ent2 = kMisc + 0x7E10;
  w.m.W32(list + 20, arr + 8);  // (two entries, the first chosen)
  w.m.W32(arr + 4, ent2);
  w.m.W32(ent2, w.Rec(right));
  w.m.W8(ent2 + 4, u8(right));
  w.m.W8(ent2 + 5, 0);
  w.m.W32(ent2 + 8, right);
  for (u32 k = 0; k < 30; ++k) {  // (the page's widgets, which the builder's own call makes in the game)
    const u32 wid = kMisc + 0x8000 + k * 0x40;
    if (w.m.R32(page + 4 * k) == 0) w.m.W32(page + 4 * k, wid);
  }
}

void TestEntryPictures() {
  auto pictures = [](const World& w) {
    std::vector<u32> asked, put;
    for (const auto& c : w.log) {
      if (c.fn == "8224B980") asked.push_back(c.r3);
      if (c.fn == "824760C0") put.push_back(c.r4);
    }
    return std::pair{asked, put};
  };
  for (auto [l, r] : {std::pair{0u, 1u}, {77u, 255u}}) {
    World a, b;
    SetupEntry(a, l, r);
    SetupEntry(b, l, r);
    bs::LoadBegin(b.m.base(), kKills);
    bs::LoadEnd(b.m.base(), kKills, false);
    Run(a, &gen_sub_823F7700, kMisc + 0x7000, "entry page");
    Run(b, &port_sub_823F7700, kMisc + 0x7000, "entry page");
    const std::string what = "entry page of records " + std::to_string(l) + " and " + std::to_string(r);
    EXPECT(Same(a, b, what.c_str()), "%s: the port differs from the original", what.c_str());
    EXPECT((pictures(b).first == std::vector<u32>{l, r}), "%s: their own pictures", what.c_str());
  }
  // records past 255: each its own picture (the original: 290 and 299 as 34 and 43)
  for (const bool port : {false, true}) {
    World w;
    SetupEntry(w, 290, 299);
    bs::LoadBegin(w.m.base(), kKills);
    bs::LoadEnd(w.m.base(), kKills, false);
    Run(w, port ? &port_sub_823F7700 : &gen_sub_823F7700, kMisc + 0x7000, "entry page past 255");
    const auto [asked, put] = pictures(w);
    const u32 l = port ? 290 : 34, r = port ? 299 : 43;
    EXPECT((asked == std::vector<u32>{l, r} && put == std::vector<u32>{0x5000 + l, 0x5000 + r}),
           "entry page past 255 (%s): %zu pictures, the first of record %u, want %u", port ? "port" : "original",
           asked.size(), asked.empty() ? 0 : asked[0], l);
  }
}

// ---- the table and the chunk
// One enemy in two packages (records 246 and 300, one UUID): one entry, both records' kills counted into it and shown at both.
void TestTwoRecords() {
  World w;
  const bs::Resolver two{[](u32 r, hod::ids::Uuid* out) { return r == 246 || r == 300 ? (*out = U(700), true) : false; },
                         [](const hod::ids::Uuid& u, u32* r) { return u == U(700) ? (*r = 246, true) : false; },
                         [](u32 r) { return r < 100; }};
  bs::SetResolver(&two);
  bs::Reset();
  u8* base = w.m.base();
  EXPECT(bs::CountKill(base, kKills, 246) == 1 && bs::CountKill(base, kKills, 300) == 2 && bs::CountKill(base, kKills, 246) == 3,
         "both records count into one entry");
  EXPECT(bs::KillsOf(base, kKills, 246) == 3 && bs::KillsOf(base, kKills, 300) == 3 && bs::Snapshot().size() == 1, "shown at both");
  bs::RebuildStock(base, kKills);
  EXPECT(w.m.R32(kKills + 246 * 4) == 3, "the stock array below 256");
  const auto ohen = bs::EncodeChunk();
  bs::Reset();
  bs::LoadBegin(base, kKills);
  EXPECT(bs::LoadChunk(ohen.data(), ohen.size()), "its chunk loads");
  bs::LoadLegacy(246, U(700));
  bs::LoadEnd(base, kKills, true);
  EXPECT(bs::KillsOf(base, kKills, 300) == 3 && bs::KillsOf(base, kKills, 246) == 3, "after a load");

  // records 236 and 246, one UUID, in saves an older build wrote: 236 has the entry (5 kills), 246 had no UUID, so its 4
  // kills are at its own number, and OHMT names 236 alone
  static bool known = true;
  const bs::Resolver pair{[](u32 r, hod::ids::Uuid* out) { return known && (r == 236 || r == 246) ? (*out = U(700), true) : false; },
                          [](const hod::ids::Uuid& u, u32* r) { return known && u == U(700) ? (*r = 236, true) : false; },
                          [](u32 r) { return r < 100; }};
  bs::SetResolver(&pair);
  const auto stock = [&](u32 a, u32 b) {
    bs::Reset();
    for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, 0);
    w.m.W32(kKills + 236 * 4, a);
    w.m.W32(kKills + 246 * 4, b);
    bs::LoadBegin(base, kKills);
  };
  std::vector<u8> five(28, 0);
  std::memcpy(five.data(), U(700).b, 16);
  five[19] = 5;
  const auto old_save = [&] {
    stock(5, 4);
    EXPECT(bs::LoadChunk(five.data(), five.size()), "the older save's chunk");
    bs::LoadLegacy(236, U(700));
    bs::LoadEnd(base, kKills, true);
  };
  for (const u32 first : {236u, 246u}) {
    old_save();
    EXPECT(bs::KillsOf(base, kKills, first) == 9 && bs::KillsOf(base, kKills, 482 - first) == 9, "5 + 4 kills are 9 (%u asked first)", first);
    EXPECT(bs::CountKill(base, kKills, 246) == 10, "the next kill is the tenth");
  }
  // the packages' order changed since: 246 may have been another enemy's number, so its count is not added
  {
    const bs::Resolver moved{[](u32 r, hod::ids::Uuid* out) { return r == 226 || r == 246 ? (*out = U(700), true) : false; },
                             [](const hod::ids::Uuid& u, u32* r) { return u == U(700) ? (*r = 226, true) : false; },
                             [](u32 r) { return r < 100; }};
    bs::SetResolver(&moved);
    stock(5, 4);
    EXPECT(bs::LoadChunk(five.data(), five.size()), "the older save's chunk");
    bs::LoadLegacy(236, U(700));
    for (u32 slot = 236; slot < 256; ++slot) bs::LoadMoved(slot);
    bs::LoadEnd(base, kKills, true);
    EXPECT(bs::KillsOf(base, kKills, 246) == 5 && bs::KillsOf(base, kKills, 226) == 5, "another order: the entry's own count");
    bs::SetResolver(&pair);
  }
  // loaded and written again, no enemy looked at, the enemies' records known only after the load: nothing is lost, and
  // nothing is added twice by the next loads
  known = false;
  old_save();
  known = true;
  for (int pass = 0; pass < 3; ++pass) {
    bs::RebuildStock(base, kKills);
    const auto chunk = bs::EncodeChunk();
    EXPECT(w.m.R32(kKills + 236 * 4) == 9 && w.m.R32(kKills + 246 * 4) == 0, "write %d: %u and %u in the array", pass,
           w.m.R32(kKills + 236 * 4), w.m.R32(kKills + 246 * 4));
    bs::Reset();
    bs::LoadBegin(base, kKills);
    EXPECT(bs::LoadChunk(chunk.data(), chunk.size()), "chunk %d", pass);
    bs::LoadLegacy(236, U(700));
    bs::LoadLegacy(246, U(700));
    bs::LoadEnd(base, kKills, true);
  }
  EXPECT(bs::KillsOf(base, kKills, 246) == 9 && bs::KillsOf(base, kKills, 236) == 9, "still 9 after three loads");
  // a kill of the second record is written at the first's place
  EXPECT(bs::CountKill(base, kKills, 246) == 10 && w.m.R32(kKills + 236 * 4) == 10 && w.m.R32(kKills + 246 * 4) == 0, "one place for the total");
  // this build's array read back by others: rewritten by the stock game (no chunks), or by the save converter, which keeps
  // one number per UUID. Never doubled
  const auto ten = bs::EncodeChunk();
  for (int how = 0; how < 3; ++how) {
    bs::RebuildStock(base, kKills);
    bs::Reset();
    bs::LoadBegin(base, kKills);
    if (how) EXPECT(bs::LoadChunk(ten.data(), ten.size()), "the converted save's chunk");
    if (how) bs::LoadLegacy(236, U(700));
    bs::LoadEnd(base, kKills, how != 0);
    EXPECT(bs::KillsOf(base, kKills, 246) == 10 && bs::KillsOf(base, kKills, 236) == 10, "read back %d: %u", how, bs::KillsOf(base, kKills, 236));
  }
  // the array changed under the table without a load (a replay): both slots are copies of the one count, not two counts
  w.m.W32(kKills + 5 * 4, 1);
  EXPECT(bs::KillsOf(base, kKills, 236) == 10 && bs::KillsOf(base, kKills, 246) == 10, "copies are not added");
  // a save with no chunks at all (stock, or the proxy's): two counts, one enemy
  stock(3, 4);
  bs::LoadEnd(base, kKills, false);
  EXPECT(bs::KillsOf(base, kKills, 246) == 7, "a stock save's two counts together");
  stock(999000, 4000);
  bs::LoadEnd(base, kKills, false);
  EXPECT(bs::KillsOf(base, kKills, 236) == bs::kKillCap, "never past the game's cap");
  bs::Reset();
  bs::SetResolver(&kRes);
}

// A replay puts the recording's kill array into the model and the player's back at its end: the player's table comes back whole.
void TestReplay() {
  World w;
  bs::SetResolver(&kRes);
  bs::Reset();
  u8* base = w.m.base();
  bs::CountKill(base, kKills, 5);
  for (int i = 0; i < 3; ++i) bs::CountKill(base, kKills, 400, true);  // (past the array)
  bs::MarkSeen(base, kKills, 401);
  const auto before = bs::EncodeChunk();
  u32 live[256];
  for (u32 r = 0; r < 256; ++r) live[r] = w.m.R32(kKills + r * 4);
  for (int twice = 0; twice < 2; ++twice) {
    bs::Hold();
    for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, r == 5 ? 77 : 0);
    EXPECT(bs::KillsOf(base, kKills, 5) == 77, "the replay plays with the recording's counts");
    bs::MarkSeen(base, kKills, 402);
    bs::CountKill(base, kKills, 400);
    for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, live[r]);
    bs::Release();
    EXPECT(bs::KillsOf(base, kKills, 400) == 3 && bs::KillsOf(base, kKills, 5) == 1 && bs::EncodeChunk() == before,
           "after the replay every count, flag and time is as it was");
  }
  bs::Release();
  EXPECT(bs::EncodeChunk() == before && bs::CountKill(base, kKills, 400) == 4, "nothing held: nothing changes, and it counts on");
  // a replay the player leaves to the title, then another save loaded: nothing of the first save comes back
  bs::Hold();
  for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, 0);
  bs::LoadBegin(base, kKills);
  bs::LoadEnd(base, kKills, true);
  bs::Release();
  EXPECT(bs::Snapshot().empty(), "a load in between");
  bs::Reset();
}

void TestTable() {
  World w;
  // no load ran (review 1): the first use seeds from the array, so a stock save's counts are kept
  bs::Reset();
  w.m.W32(kKills + 5 * 4, 50);
  w.m.W32(kKills + 130 * 4, 4);
  EXPECT(bs::KillsOf(w.m.base(), kKills, 7) == 0 && bs::CountKill(w.m.base(), kKills, 5) == 51 &&
             w.m.R32(kKills + 5 * 4) == 51,
         "unseeded: official 5 counts on from 50 (array %u)", w.m.R32(kKills + 5 * 4));
  EXPECT(bs::KillsOf(w.m.base(), kKills, 130) == 4, "unseeded: slot 130 kept as legacy and read");
  // another save loaded (review 2): the array changes under the table, which re-seeds from it
  w.m.W32(kKills + 5 * 4, 3);
  EXPECT(bs::KillsOf(w.m.base(), kKills, 5) == 3, "save B: record 5 shows 3 (got %u)", bs::KillsOf(w.m.base(), kKills, 5));
  EXPECT(bs::CountKill(w.m.base(), kKills, 5) == 4 && w.m.R32(kKills + 5 * 4) == 4, "save B: counts on from 3");
  for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, 0);  // a new game
  EXPECT(bs::KillsOf(w.m.base(), kKills, 5) == 0 && bs::KillsOf(w.m.base(), kKills, 130) == 0, "new game: all zero");
  w.m.W32(kKills + 5 * 4, 0);
  w.m.W32(kKills + 130 * 4, 0);
  for (u32 r = 0; r < 256; ++r) w.m.W32(kKills + r * 4, 0);
  w.m.W32(kKills + 3 * 4, 10);    // official
  w.m.W32(kKills + 100 * 4, 6);   // non-official: legacy
  w.m.W32(kKills + 101 * 4, 2);   // non-official: legacy, claimed by OHMT
  bs::LoadBegin(w.m.base(), kKills);
  // OHEN: official 3 with 4 kills (array newer: 10 kept), mod 400, dormant 1999
  std::vector<u8> ohen;
  auto add = [&](u32 r, u32 k, u32 f, u32 t) {
    auto u = U(r);
    ohen.insert(ohen.end(), u.b, u.b + 16);
    for (u32 v : {k, f, t})
      for (int s = 24; s >= 0; s -= 8) ohen.push_back(u8(v >> s));
  };
  add(3, 4, bs::kFlagSeen, 99);
  add(400, 12, 0, 5);
  add(1999, 8, 4, 0);
  EXPECT(bs::LoadChunk(ohen.data(), ohen.size()), "OHEN loads");
  EXPECT(!bs::LoadChunk(ohen.data(), ohen.size() - 1), "a cut OHEN is refused");
  bs::LoadLegacy(101, U(500));
  bs::LoadEnd(w.m.base(), kKills, false);
  auto t = bs::Snapshot();
  EXPECT(Find(t, 3) && Find(t, 3)->kills == 10 && Find(t, 3)->flags == bs::kFlagSeen && Find(t, 3)->first_kill_time == 99,
         "official 3: the larger count, the chunk's flags and time");
  EXPECT(Find(t, 400) && Find(t, 400)->kills == 12, "mod 400 taken");
  EXPECT(Find(t, 500) && Find(t, 500)->kills == 2, "slot 101 claimed by 500");
  EXPECT(bs::DormantCount() == 1, "one dormant (got %zu)", bs::DormantCount());
  EXPECT(w.m.R32(kKills + 100 * 4) == 6, "legacy slot 100 kept on a stock save");
  EXPECT(w.m.R32(kKills + 101 * 4) == 0, "claimed slot 101 cleared");
  EXPECT(w.m.R32(kKills + 3 * 4) == 10, "official mirrored");
  // a use of record 100 claims the legacy count (the proxy route's reading)
  EXPECT(bs::KillsOf(w.m.base(), kKills, 100) == 6, "legacy 100 read as record 100");
  EXPECT(bs::CountKill(w.m.base(), kKills, 100) == 7 && w.m.R32(kKills + 100 * 4) == 7, "legacy 100 counted on");
  // the chunk round trip keeps the dormant entry and the reserved flag bits
  const auto enc = bs::EncodeChunk();
  bs::LoadBegin(w.m.base(), kKills);
  EXPECT(bs::LoadChunk(enc.data(), enc.size()), "round trip loads");
  bs::LoadEnd(w.m.base(), kKills, true);
  t = bs::Snapshot();
  EXPECT(Find(t, 1999) && Find(t, 1999)->kills == 8 && Find(t, 1999)->flags == 4, "dormant kept with its flags");
  EXPECT(Find(t, 100) && Find(t, 100)->kills == 7, "record 100 kept");
  EXPECT(Find(t, 400) && Find(t, 400)->kills == 12, "mod 400 kept");
  // OHMT present: a slot no OHMT number claimed had no UUID when written, so it stays at its number (not dropped)
  w.m.W32(kKills + 120 * 4, 9);
  bs::LoadBegin(w.m.base(), kKills);
  bs::LoadEnd(w.m.base(), kKills, true);
  EXPECT(w.m.R32(kKills + 120 * 4) == 9, "numbered save: unclaimed legacy slot kept");
  // the cap
  bs::Reset();
  w.m.W32(kKills + 3 * 4, 999999);
  bs::LoadBegin(w.m.base(), kKills);
  EXPECT(bs::CountKill(w.m.base(), kKills, 3) == 999999, "capped");
  EXPECT(bs::CountKill(w.m.base(), kKills, 0xFFFFFFFF) == 0, "not found: not counted");
}

}  // namespace

u8* g_fault_base = nullptr;
LONG WINAPI Fault(EXCEPTION_POINTERS* e) {
  if (e->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && g_w) {
    const u64 a = e->ExceptionRecord->ExceptionInformation[1] - reinterpret_cast<u64>(g_w->m.base());
    std::printf("FAIL: guest access at %08llX outside the mapped ranges (last call %s)\n", a,
                g_w->log.empty() ? "-" : g_w->log.back().fn.c_str());
    std::fflush(stdout);
  }
  return EXCEPTION_CONTINUE_SEARCH;
}

int main() {
  AddVectoredExceptionHandler(1, Fault);
  gen_harness::g_resolve = &Resolve;
  bs::SetResolver(&kRes);
  bs::SetClock(&TNow);
  std::printf("-- %s\n", "TestTable");
  std::fflush(stdout);
  TestTable();
  TestTwoRecords();
  TestReplay();
  bs::SetResolver(&kRes);
  std::printf("-- %s\n", "TestKill");
  std::fflush(stdout);
  TestKill();
  bs::SetResolver(&kRes);
  std::printf("-- %s\n", "TestKillAbove255");
  std::fflush(stdout);
  TestKillAbove255();
  bs::SetResolver(&kRes);
  std::printf("-- %s\n", "TestList");
  std::fflush(stdout);
  TestList();
  bs::SetResolver(&kRes);
  std::printf("-- %s\n", "TestSeenHard");
  std::fflush(stdout);
  TestSeenHard();
  std::printf("-- %s\n", "TestPage");
  std::fflush(stdout);
  TestPage();
  std::printf("-- %s\n", "TestEntryPictures");
  std::fflush(stdout);
  TestEntryPictures();
  if (g_fail) {
    std::printf("test_bestiary: %d failed\n", g_fail);
    return 1;
  }
  std::printf("test_bestiary: all passed\n");
  return 0;
}
