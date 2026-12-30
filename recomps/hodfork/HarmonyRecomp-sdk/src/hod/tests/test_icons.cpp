// OpenHoD offline test: item icons of format 2 mods (items/icons.h, icons_game.cpp, and the icon edits of
// gen_items_walks.py), against the game's own functions on a fake guest memory.
//   - the core: page names, page headers, the stock sheet, Ask() in every state;
//   - the cell and sheet functions and the three menu pages with a sheet copy: for an unlisted id every register, every
//     call and every byte equal the original's, with and without a table; a listed id draws its own page and cell; "like"
//     draws what the other item draws;
//   - the sheet loader: pages go behind the game's sheets, the game's own free takes them all, and each way a page can
//     fail turns the cell and the sheet of its own items off together, and of no other item.
#include "gen_harness.h"

#include <functional>
#include <map>
#include <memory>
#include <string>

#include "../chars/rowblocks.h"
#include "../items/icons.h"
#include "../items/icons_game.h"
#include "../items/items.h"
#include "../items/walk_exit.h"

using namespace hod::items;
using gen_harness::GuestMem;
namespace ids = hod::ids;
namespace ic = hod::items::icons;

#define DECL(n) extern "C" REX_FUNC(n);
DECL(__savegprlr_19) DECL(__restgprlr_19) DECL(__savegprlr_22) DECL(__restgprlr_22) DECL(__savefpr_28)
DECL(__restfpr_28) DECL(__savegprlr_26) DECL(__restgprlr_26) DECL(sub_82223348) DECL(sub_823C8BE8) DECL(sub_823C9ED8) DECL(sub_823DA0C8)
DECL(sub_823DA2D0) DECL(sub_823DAE00) DECL(sub_823DBAE8) DECL(sub_823DCBC0) DECL(sub_823DFA40) DECL(sub_823E6958)
DECL(sub_823F46A8) DECL(sub_823F47C8) DECL(sub_823F48E8) DECL(sub_823FC6C8) DECL(sub_823FD200) DECL(sub_823FE0D0)
DECL(sub_8246D8E8) DECL(sub_8246E328) DECL(sub_8246E3B0) DECL(sub_8246E8E8) DECL(sub_8246EDE0) DECL(sub_824760C0)
DECL(sub_824761F0) DECL(sub_82476250) DECL(sub_827551C0) DECL(sub_82755080) DECL(sub_825FC4B0) DECL(sub_825FC588)
DECL(sub_82226B70) DECL(sub_822269F0) DECL(sub_82227110) DECL(sub_82227048) DECL(sub_82371AF8) DECL(sub_8259B9C0)
DECL(sub_823916C0) DECL(sub_82595678) DECL(__imp__sub_82595678)
DECL(sub_823C9448) DECL(sub_82595A68) DECL(openhod_items_sub_823E5950) DECL(sub_823F36F8) DECL(sub_823FBAA0)
#undef DECL

#include "gen/item_icons.inc"

#define REX_HOOK_RAW(name) extern "C" REX_FUNC(name)
#include "item_icon_ports.inc"

// ---- the fake game ----

static constexpr u32 kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
static constexpr u32 kManager = 0x60000000, kVec = kManager + 224, kPkg = 0x60001000, kHeapWord = 0x828F57A4;
static constexpr u32 kPage = 0x60002000, kWidgets = 0x60003000, kList = 0x60008000, kGame = 0x60009000;
static constexpr u32 kHeapAt = 0x61000000, kRows = 0x40000000, kStack = 0x70010000, kTex = 0x50000000;

struct Guest {
  GuestMem m;
  u32 heap = kHeapAt;
  std::vector<std::string> trace;
  std::map<u32, std::string> path;  // handle -> what it loads
  std::map<u32, u32> freed;
};
static Guest* g;
static std::map<std::string, int> g_load;  // path -> 1 loading, 2 no texture (else loaded)
static u32 g_drawn_tex, g_drawn_u, g_drawn_v, g_draws;
static bool g_mounted = true;

static void Note(const char* n, PPCContext& c) {
  char b[400];
  std::snprintf(b, sizeof b, "%s %llx %llx %llx %llx %llx %llx %llx %a %a %a %a", n, c.r3.u64, c.r4.u64, c.r5.u64, c.r6.u64,
                c.r7.u64, c.r8.u64, c.r9.u64, c.f1.f64, c.f2.f64, c.f3.f64, c.f4.f64);
  g->trace.push_back(b);
}
#define NOP(n) extern "C" REX_FUNC(n) {}
NOP(__savegprlr_19) NOP(__restgprlr_19) NOP(__savegprlr_22) NOP(__restgprlr_22) NOP(__savefpr_28) NOP(__restfpr_28)
// (sub_823916C0's frame: r26-r31 really kept, its caller here is host code)
static u64 g_keep[6];
extern "C" REX_FUNC(__savegprlr_26) {
  const u64 r[6] = {ctx.r26.u64, ctx.r27.u64, ctx.r28.u64, ctx.r29.u64, ctx.r30.u64, ctx.r31.u64};
  std::memcpy(g_keep, r, sizeof r);
}
extern "C" REX_FUNC(__restgprlr_26) {
  ctx.r26.u64 = g_keep[0], ctx.r27.u64 = g_keep[1], ctx.r28.u64 = g_keep[2];
  ctx.r29.u64 = g_keep[3], ctx.r30.u64 = g_keep[4], ctx.r31.u64 = g_keep[5];
}
#define CALL_NOTE(n, ret) \
  extern "C" REX_FUNC(n) { Note(#n, ctx); ctx.r3.u64 = ret; }
CALL_NOTE(sub_823DA0C8, 0) CALL_NOTE(sub_823DAE00, 0) CALL_NOTE(sub_823DBAE8, 0) CALL_NOTE(sub_823DCBC0, 0)
CALL_NOTE(sub_823DFA40, 0) CALL_NOTE(sub_823E6958, 0) CALL_NOTE(sub_823F46A8, 0) CALL_NOTE(sub_823F47C8, 0)
CALL_NOTE(sub_823F48E8, 0) CALL_NOTE(sub_823FC6C8, 0) CALL_NOTE(sub_823FD200, 0) CALL_NOTE(sub_823FE0D0, 0)
CALL_NOTE(sub_827551C0, 0) CALL_NOTE(sub_823C9ED8, 3) CALL_NOTE(sub_82223348, hod::chars::kGameData)
extern "C" REX_FUNC(sub_823DA2D0) {
  Note("sub_823DA2D0", ctx);
  g_drawn_tex = ctx.r3.u32;
  g_drawn_u = REX_LOAD_U32(ctx.r7.u32);
  g_drawn_v = REX_LOAD_U32(ctx.r7.u32 + 4);
  ++g_draws;
}
static REX_FUNC(VtNote) { Note("vtable", ctx); }
static REX_FUNC(VtFree) { g->freed[ctx.r3.u32]++; }

extern "C" REX_FUNC(sub_823C8BE8) {  // (the fork's port gives the same: items.h Decode)
  ctx.r3.u64 = Decode(kTypes, ctx.r3.u32).index;
}
// A row per (bytes, index), filled with noise
#define ROW(n, reg, bytes) \
  extern "C" REX_FUNC(n) { Note(#n, ctx); ctx.r3.u64 = kRows + (bytes) * 0x10000 + (ctx.reg.u32 & 0xFF) * 0x100; }
ROW(sub_8246D8E8, r5, ctx.r6.u32) ROW(sub_8246E328, r3, 201) ROW(sub_8246E3B0, r3, 202) ROW(sub_8246E8E8, r3, 203)
ROW(sub_8246EDE0, r3, 204)

static int StateOf(u32 h) {
  auto it = g_load.find(g->path[h]);
  return it == g_load.end() ? 0 : it->second;
}
// (the original's caller keeps its handle in r8 across this one: it may change r3, r9-r11 only)
extern "C" REX_FUNC(sub_824761F0) {
  const u32 h = ctx.r3.u32;
  ctx.r3.u64 = StateOf(h) == 1;
  ctx.r11.u64 = ctx.r10.u64 = ctx.r9.u64 = 0x1111;
}
static u32 TexOf(u32 h) { return kTex + (h - kHeapAt); }
extern "C" REX_FUNC(sub_82476250) {
  const u32 h = ctx.r3.u32;
  ctx.r3.u64 = StateOf(h) == 2 ? 0 : TexOf(h);
  ctx.r4.u64 = ctx.r5.u64 = ctx.r6.u64 = ctx.r7.u64 = ctx.r8.u64 = ctx.r9.u64 = ctx.r10.u64 = ctx.r11.u64 = 0x2222;
}
extern "C" REX_FUNC(sub_825FC4B0) {
  EXPECT(ctx.r3.u32 == 0x1234, "allocated from heap %08X", ctx.r3.u32);
  const u32 at = g->heap;
  g->heap += (ctx.r4.u32 + 15) & ~15u;
  ctx.r3.u64 = at;
}
NOP(sub_825FC588) NOP(sub_82226B70) NOP(sub_822269F0) NOP(sub_82227110) NOP(sub_82227048) NOP(sub_82371AF8)
extern "C" REX_FUNC(sub_82755080) { std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32); }
extern "C" REX_FUNC(sub_824760C0) {
  const u32 h = ctx.r3.u32;
  EXPECT(REX_LOAD_U32(h) == 0x821E9E2C && REX_LOAD_U32(h + 4) == 0xFFFFFFFF && !REX_LOAD_U32(h + 8) && !REX_LOAD_U32(h + 12),
         "the handle's words");
  g->path[h] = reinterpret_cast<char*>(base + ctx.r4.u32);
  REX_STORE_U32(h + 4, 7);
}
extern "C" REX_FUNC(sub_8259B9C0) {
  const u32 n = ctx.r4.u32;
  EXPECT(ctx.r3.u32 == 0x7777, "the package table");
  const u32 rec = kPkg + 36 * n;
  std::snprintf(reinterpret_cast<char*>(base + rec), 8, "DLC%02u", n);
  REX_STORE_U32(rec + 8, 0xFFFFFFFF);
  ctx.r3.u64 = g_mounted ? rec : 0;
}
extern "C" REX_FUNC(sub_823916C0) { gen_sub_823916C0(ctx, base); }
// The game's loader: four sheets, on a vector with room for exactly those
extern "C" REX_FUNC(__imp__sub_82595678) {
  const u32 vec = ctx.r3.u32 + 224;
  if (!REX_LOAD_U32(vec + 4)) {
    const u32 at = g->heap;
    g->heap += 16;
    REX_STORE_U32(vec + 4, at); REX_STORE_U32(vec + 8, at); REX_STORE_U32(vec + 12, at + 16);
  }
  for (int i = 0; i < 4; ++i) {
    const u32 h = g->heap;
    g->heap += 16;
    REX_STORE_U32(h, 0x821E9E2C); REX_STORE_U32(h + 4, 1);
    g->path[h] = "stock" + std::to_string(i);
    const u32 end = REX_LOAD_U32(vec + 8);
    EXPECT(end < REX_LOAD_U32(vec + 12), "room for the game's sheets");
    REX_STORE_U32(end, h); REX_STORE_U32(vec + 8, end + 4);
  }
  ctx.r3.u64 = ctx.r4.u64 = ctx.r11.u64 = 0x3333;
}

// the host files of the pages
static std::map<std::string, u32> g_height;  // path -> height (0: no file)
static bool g_same = false;                  // two pages with one name have the same content
static void MakeHead(u8* h, u32 width, u32 height, u32 bits) {
  std::memset(h, 0, 128);
  std::memcpy(h, "DDS ", 4);
  auto put = [h](u32 at, u32 v) { std::memcpy(h + at, &v, 4); };
  put(12, height), put(16, width), put(88, bits);
}
namespace hod::items::icons {
bool ReadHead(const PageRef& p, uint8_t head[kDdsHeader], uint64_t* size) {
  const u32 h = g_height[p.path];
  if (!h) return false;
  MakeHead(head, 256, h, 16);
  *size = 128 + 512ull * h;
  return true;
}
bool SameFile(const PageRef& a, const PageRef& b) {
  EXPECT(a.package != b.package, "asked about two packages' pages");
  return g_same;
}
}  // namespace hod::items::icons

static void Setup(Guest& t) {
  GuestMem& m = t.m;
  m.Map(0x82000000, 0x00A00000);
  m.Map(kManager, 0x10000);
  m.Map(kHeapAt, 0x10000);
  m.Map(kRows, 0x01000000);
  m.Map(kStack - 0x8000, 0x9000);
  u32 x = 12345;
  for (u32 i = 0; i < 0x01000000; i += 4) {
    x = x * 1664525 + 1013904223;
    m.W32(kRows + i, x);
  }
  for (u32 i = 0; i < 17; ++i) m.W32(kTypeTable + 4 * i, kTypes[i]);
  for (u32 i = 0; i < 16; ++i) m.W8(0x821DED30 + i, u8(i));
  m.W32(0x8291D9C8, kManager);
  m.W32(0x8291D9D4, 0x7777);
  m.W32(kHeapWord, 0x1234);
  for (u32 off : {9872u, 9852u, 9876u, 9836u, 9848u, 9856u, 9820u, 9832u}) {  // the kinds' table managers
    m.W32(0x82920000 - off, kGame + off);
    m.W32(kGame + off + 4, 0x55);
  }
  m.W32(0x8291D954, kGame);  // (-9900: the menu's drawing pieces, none of them there)
  m.W32(kGame, kGame + 0x10);
  m.W32(0x821E9E2C, 0x99990000);  // the handle's delete
  m.W32(0x821C0710 - 10712, 0x41800000);  // 16.0
  // one object serves as all three menu pages
  for (u32 i = 0; i < 45; ++i) {
    const u32 w = kWidgets + i * 0x40;
    m.W32(kPage + 4 * i, w);
    m.W32(w + 16, w + 0x20), m.W32(w + 0x20, w + 0x24), m.W32(w + 0x24, w + 0x28), m.W32(w + 0x30, 0x99990001);
  }
  m.W8(kPage + 196, 1), m.W8(kPage + 204, 1), m.W8(kPage + 268, 1);
  for (u32 off : {180u, 188u}) m.W32(kPage + off, kWidgets);
  m.W32(kPage + 256, kList), m.W32(kPage + 260, kList + 4);
}

static PPCFunc* ResolveFn(u32 a) {
  return a == 0x99990000 ? &VtFree : a == 0x99990001 ? &VtNote : nullptr;
}

struct Result {
  PPCContext ctx;
  std::vector<std::string> trace;
  u32 draws, tex, u, v;
};
static Result Run(PPCFunc* f, u32 id, u32 r3) {
  g->m.W32(hod::chars::kGameData + 4120 + 40, id);  // character 1's first slot (pages 18 and 19)
  g->m.W8(hod::chars::kGameData + 4033, 1);
  g->m.W32(kList, id);  // page 29's cursor
  std::memset(g->m.base() + kStack - 0x8000, 0, 0x8000);
  g->trace.clear();
  g_draws = g_drawn_tex = g_drawn_u = g_drawn_v = 0;
  Result r{gen_harness::NewContext(kStack)};
  r.ctx.r3.u64 = r3;
  for (PPCRegister* q : {&r.ctx.r4, &r.ctx.r5, &r.ctx.r6, &r.ctx.r7, &r.ctx.r8, &r.ctx.r9, &r.ctx.r10, &r.ctx.r11, &r.ctx.r28, &r.ctx.r31})
    q->u64 = 0xAB00 + r3 % 251;
  f(r.ctx, g->m.base());
  r.trace = g->trace;
  r.draws = g_draws, r.tex = g_drawn_tex, r.u = g_drawn_u, r.v = g_drawn_v;
  return r;
}
static float F(u32 bits) {
  float f;
  std::memcpy(&f, &bits, 4);
  return f;
}

struct Fn {
  const char* name;
  PPCFunc *orig, *port;
  bool by_id;  // r3 is the item id (else the menu page)
};
static const Fn kFns[] = {{"cell", &gen_sub_823C9448, &sub_823C9448, true},
                          {"sheet", &gen_sub_82595A68, &sub_82595A68, true},
                          {"page 19", &gen_sub_823E5950, &openhod_items_sub_823E5950, false},
                          {"page 18", &gen_sub_823F36F8, &sub_823F36F8, false},
                          {"page 29", &gen_sub_823FBAA0, &sub_823FBAA0, false}};

// Bit equality of a port and its original for one id: registers, calls, stack and the rest of memory.
static bool Same(const Fn& f, u32 id) {
  const u32 r3 = f.by_id ? id : kPage;
  const Result a = Run(f.orig, id, r3);
  std::vector<u8> sa(g->m.base() + kStack - 0x8000, g->m.base() + kStack), pa(g->m.base() + kManager, g->m.base() + kManager + 0x10000);
  const Result b = Run(f.port, id, r3);
  return std::memcmp(&a.ctx, &b.ctx, sizeof a.ctx) == 0 && a.trace == b.trace && a.draws == b.draws &&
         std::memcmp(sa.data(), g->m.base() + kStack - 0x8000, sa.size()) == 0 &&
         std::memcmp(pa.data(), g->m.base() + kManager, pa.size()) == 0;
}

static u32 CellOf(u32 id) { return Run(&sub_823C9448, id, id).ctx.r3.u32; }
static u32 TexOfItem(u32 id) { return Run(&sub_82595A68, id, id).ctx.r3.u32; }
static u32 StockCell(u32 id) { return Run(&gen_sub_823C9448, id, id).ctx.r3.u32; }
static u32 StockTex(u32 id) { return Run(&gen_sub_82595A68, id, id).ctx.r3.u32; }
static bool IsStock(u32 id) { return CellOf(id) == StockCell(id) && TexOfItem(id) == StockTex(id); }

// ---- tables, through the reader and an ids table ----

static std::map<u32, std::string> g_uuid;  // the test's item number -> UUID
static std::string U(u32 n) { return g_uuid[n]; }
static std::shared_ptr<const ids::Table> g_ids;
static void MakeIds(std::initializer_list<std::pair<u32, u32>> items) {  // (number, item id)
  const auto mine = [](u32 n) {
    char b[40];
    std::snprintf(b, sizeof b, "%08x-1111-4111-8111-111111111111", n);
    return std::string(b);
  };
  std::string text;  // (a game item keeps its official UUID)
  for (auto [u, id] : items)
    if (IsExt(id)) text += "item " + std::to_string(id) + " " + mine(u) + "\n";
  ids::Inputs in;
  std::vector<std::string> log;
  in.identity = ids::ParseIdentity(text, &log);
  g_ids = ids::Build(in);
  for (auto [u, id] : items) {
    ids::Uuid uu;
    EXPECT(g_ids->UuidOf(ids::Kind::Item, id, &uu), "ids: item %u", id);
    g_uuid[u] = ids::Format(uu);
    EXPECT(!IsExt(id) || g_uuid[u] == mine(u), "ids: the extension id's own UUID");
  }
}
static std::shared_ptr<const Table> MakeTable(const std::string& a, const std::string& b = "") {
  std::vector<PackageItems> pk{ReadItems(60, "pkg60", &a)};
  if (!b.empty()) pk.push_back(ReadItems(61, "pkg61", &b));
  return Build(pk, *g_ids);
}
static const std::string kP0 = "data/menu/ohicon/oh0_3f2a91c0.dds", kP1 = "data/menu/ohicon/oh1_0a0b0c0d.dds",
                         kP2 = "data/menu/ohicon/oh0_11223344.dds";
static std::string Doc(const std::string& pages, const std::string& items) {
  return "{\"version\":1,\"icon_pages\":[" + pages + "],\"items\":[" + items + "],\"chests\":[],\"drops\":[]}";
}
static std::string Own(u32 u, u32 page, u32 cell) {
  return "{\"uuid\":\"" + U(u) + "\",\"icon\":{\"page\":" + std::to_string(page) + ",\"cell\":" + std::to_string(cell) + "}}";
}
static std::string Like(u32 u, u32 to) { return "{\"uuid\":\"" + U(u) + "\",\"icon\":{\"like\":\"" + U(to) + "\"}}"; }
static std::string Q(const std::string& s) { return "\"" + s + "\""; }

static void FreeSheets() {  // the game's own free
  PPCContext c = gen_harness::NewContext(kStack);
  c.r3.u64 = kManager;
  gen_sub_825959C8(c, g->m.base());
}
static void Title() {  // the title's package job: free, load
  FreeSheets();
  PPCContext c = gen_harness::NewContext(kStack);
  c.r3.u64 = kManager;
  const PPCContext before = c;
  sub_82595678(c, g->m.base());
  EXPECT(c.r1.u64 == before.r1.u64 && c.r31.u64 == before.r31.u64 && c.r14.u64 == before.r14.u64, "the loader keeps the stack");
}
static u32 Sheets() { return (g->m.R32(kVec + 8) - g->m.R32(kVec + 4)) / 4; }
static u32 TexAt(u32 sheet) { return TexOf(g->m.R32(g->m.R32(kVec + 4) + 4 * sheet)); }

static const u32 kIds[] = {0, 1, 40, 50, 51, 100, 550, 551, 560, 1550, 1551, 1650, 1651, 1700, 1850, 1851, 1860, 1861, 2060,
                           2061, 2160, 2161, 2210, 2211, 2220, 2221, 2320, 2321, 2343, 7320, 7321, 8320, 8321, 8330, 8331,
                           9000, 65535, 0xFFFFFFFF};
static void AllSame(const char* when, std::initializer_list<u32> but = {}) {
  for (const Fn& f : kFns)
    for (u32 id : kIds) {
      bool skip = false;
      for (u32 b : but) skip |= b == id;
      if (!skip) EXPECT(Same(f, id), "%s: %s differs from the original for id %u", when, f.name, id);
    }
}

// Listed id: the cell function, the sheet function and all three menu pages agree on (texture, cell).
static void Draws(u32 id, u32 tex, u32 cell, const char* what) {
  EXPECT(CellOf(id) == cell, "%s: cell %u, not %u", what, CellOf(id), cell);
  EXPECT(TexOfItem(id) == tex, "%s: sheet %08X, not %08X", what, TexOfItem(id), tex);
  for (int k = 2; k < 5; ++k) {
    const Result r = Run(kFns[k].port, id, kPage);
    EXPECT(r.draws == 1 && r.tex == tex && F(r.u) == 16.f * (cell % 16) && F(r.v) == 16.f * (cell / 16),
           "%s: %s draws %08X at %g,%g (%u draws)", what, kFns[k].name, r.tex, F(r.u), F(r.v), r.draws);
  }
}

static void TestCore() {
  auto name = [](const std::string& path) {
    std::string n, why;
    return ic::NameOk({60, "p", path}, &n, &why) ? n : "! " + why;
  };
  EXPECT(name(kP0) == "oh0_3f2a91c0.dds" && name("data/menu/ohicon/sub/OH12_3F2A91C0.dds") == "oh12_3f2a91c0.dds", "names: good");
  for (const char* bad : {"icon00_item", "oh_3f2a91c0", "oh0_3f2a91c", "oh0_3f2a91c00", "ohx_3f2a91c0", "oh0_3f2a91cg", "oh0_3f2a91.0", "x"})
    EXPECT(name(std::string("data/menu/ohicon/") + bad + ".dds")[0] == '!', "names: %s", bad);

  u8 h[128];
  u32 cells = 0;
  std::string why;
  auto head = [&](u32 w, u32 ht, u32 bits, u64 size) {
    MakeHead(h, w, ht, bits);
    return ic::ReadHeader(h, size, &cells, &why);
  };
  EXPECT(head(256, 4096, 16, 128 + 512 * 4096) && cells == 4096, "header: tall page");
  EXPECT(head(256, 384, 16, 128 + 512 * 384) && cells == 384, "header: 384");
  EXPECT(!head(128, 256, 16, 1 << 24) && !head(256, 0, 16, 1 << 24) && !head(256, 8208, 16, 1 << 24) && !head(256, 256, 32, 1 << 24),
         "header: sizes the draws can't use");
  EXPECT(!head(256, 256, 16, 128 + 512 * 256 - 1) && !head(256, 256, 16, 10), "header: a short file");
  MakeHead(h, 256, 256, 16), h[0] = 'X';
  EXPECT(!ic::ReadHeader(h, 1 << 24, &cells, &why), "header: not a DDS");
}

static void TestStockSheet() {  // against the original, stock ids
  for (u32 id : kIds) {
    const u32 want = StockTex(id);
    EXPECT(TexAt(ic::StockSheet(kTypes, id)) == want, "StockSheet(%u)", id);
  }
}

int main() {
  gen_harness::g_resolve = &ResolveFn;
  auto mem = std::make_unique<Guest>();
  g = mem.get();
  Setup(*g);
  const u32 ext = kExtBase + (3u << kExtShift) + 5, ext2 = kExtBase + (6u << kExtShift);
  MakeIds({{1, 100}, {2, 560}, {3, 1700}, {4, ext}, {5, 2343}, {6, 551}, {7, ext2}, {8, 1861}, {9, 2221}});
  TestCore();

  // no format 2 mod
  Title();
  EXPECT(Sheets() == 4 && !AnyListed(), "no mod: the game's four sheets");
  TestStockSheet();
  for (int k = 2; k < 5; ++k) EXPECT(Run(kFns[k].orig, 51, kPage).draws == 1, "%s draws a stock icon here", kFns[k].name);
  AllSame("no table");
  const u32 ext_cell = CellOf(ext), ext_tex = TexOfItem(ext);
  EXPECT(ext_tex == TexAt(2), "an extension weapon has the weapon sheet");

  // the whole thing: two packages, a refused page entry, own cells, likes, a cell past its page
  g_height = {{kP0, 256}, {kP1, 4096}, {kP2, 512}};
  const std::string a = Doc(Q(kP0) + ",\"bad\"," + Q(kP1),
                            Own(1, 0, 37) + "," + Own(4, 2, 4095) + "," + Own(2, 0, 256) + "," + Like(3, 5) + "," + Like(7, 1) + "," + Like(8, 2));
  const std::string b = Doc(Q(kP2), Own(6, 0, 511) + "," + Like(9, 4));
  auto table = MakeTable(a, b);
  EXPECT(table->Pages().size() == 4 && table->Pages()[1].path.empty() && table->ItemCount() == 8, "the table");
  Publish(table);
  EXPECT(AnyListed(), "a table with items is seen");
  AllSame("a table, its pages not loaded yet", {1700});
  Draws(1700, StockTex(2343), StockCell(2343), "like a game item needs no page");
  Title();
  EXPECT(Sheets() == 7, "seven sheets, not %u", Sheets());
  EXPECT(g->path[g->m.R32(g->m.R32(kVec + 4) + 16)] == "DLC60:" + kP0 && g->path[g->m.R32(g->m.R32(kVec + 4) + 24)] == "DLC61:" + kP2,
         "the pages' paths");
  AllSame("a table in use", {100, 551, 1700, 1861, 2221});  // (560: its cell is past its page: the game's own)
  Draws(100, TexAt(4), 37, "own cell");
  Draws(ext, TexAt(5), 4095, "own cell of an extension id, tall page");
  Draws(551, TexAt(6), 511, "second package");
  Draws(1700, StockTex(2343), StockCell(2343), "like a game item of another kind");
  Draws(ext2, TexAt(4), 37, "like an item with its own cell");
  Draws(2221, TexAt(5), 4095, "like across packages");
  EXPECT(IsStock(560) && IsStock(1861), "a cell outside its page, and a like of it: both stock");
  // the question changes no register, the one that decides (it calls the game) included
  {
    Title();
    PPCContext c = gen_harness::NewContext(kStack);
    c.r3.u64 = 100, c.r8.u64 = 8, c.r9.u64 = 9, c.r10.u64 = 10, c.r11.u64 = 11;
    const PPCContext was = c;
    EXPECT(ic::Sheet(c, g->m.base(), 100, 2) == 4 && std::memcmp(&c, &was, sizeof c) == 0, "Sheet keeps the registers");
  }

  // the table made again (the stage start): same pages, same answers; other pages, both off; back again, on
  Publish(MakeTable(a, b));
  Draws(100, TexAt(4), 37, "rebuilt table");
  Publish(MakeTable(a));
  EXPECT(IsStock(100) && CellOf(ext) == ext_cell, "a table with other pages: both stock");
  Draws(1700, StockTex(2343), StockCell(2343), "a like with other pages");
  AllSame("a table with other pages", {1700});
  Publish(table);
  Draws(100, TexAt(4), 37, "the first table again");

  // a title reload frees everything, ours too, and loads again
  g->freed.clear();
  Title();
  EXPECT(g->freed.size() == 7 && Sheets() == 7, "the game frees the pages: %zu, %u", g->freed.size(), Sheets());
  for (auto& [h, n] : g->freed) EXPECT(n == 1, "freed %u times", n);
  Draws(551, TexAt(6), 511, "after a reload");
  FreeSheets();
  EXPECT(TexOfItem(100) == 0 && TexOfItem(51) == 0, "an emptied vector: no icon");

  // a page still loading: that icon isn't drawn, the rest are; then it comes
  g_load = {{"DLC60:" + kP0, 1}};
  Title();
  EXPECT(TexOfItem(100) == 0 && CellOf(100) == 37 && TexOfItem(551) == TexAt(6), "still loading: no icon");
  EXPECT(Run(&sub_823FBAA0, 100, kPage).draws == 0, "still loading: page 29 draws no icon");
  g_load.clear();
  Draws(100, TexAt(4), 37, "loaded later");
  // ... or fails after the first question: no icon, never a stock sheet with an own cell
  g_load = {{"DLC60:" + kP0, 1}};
  Title();
  EXPECT(CellOf(100) == 37, "asked while loading");
  g_load = {{"DLC60:" + kP0, 2}};
  EXPECT(TexOfItem(100) == 0 && CellOf(100) == 37 && TexOfItem(551) == TexAt(6), "failed after the first question: no icon");

  // each failure: both questions off for the items of that page, whichever is asked first; every other item keeps its icon.
  // Pages here: 0 pkg60 oh0 (100, and ext2 like it), 2 pkg60 oh1 (ext, and 2221 like it), 3 pkg61 oh0 (551)
  auto off = [&](const char* what, u32 sheets, bool p0, bool p1, bool p2) {
    for (int first = 0; first < 2; ++first) {  // (which question decides)
      Title();
      EXPECT(Sheets() == sheets, "%s: %u sheets", what, Sheets());
      for (u32 id : {100u, 551u}) first ? TexOfItem(id) : CellOf(id);
      u32 at = 4;  // (a page the game fails to load has its place all the same)
      const bool in_game = sheets == 7;
      const u32 s0 = in_game || p0 ? at++ : 0, s1 = in_game || p1 ? at++ : 0, s2 = in_game || p2 ? at++ : 0;
      if (p0) Draws(100, TexAt(s0), 37, what), Draws(ext2, TexAt(s0), 37, what);
      else EXPECT(IsStock(100), "%s: 100 is not stock", what);
      if (p1) Draws(ext, TexAt(s1), 4095, what), Draws(2221, TexAt(s1), 4095, what);
      else EXPECT(CellOf(ext) == ext_cell && TexOfItem(ext) == TexAt(2) && IsStock(2221), "%s: extension id", what);
      if (p2) Draws(551, TexAt(s2), 511, what);
      else EXPECT(IsStock(551), "%s: 551 is not stock", what);
      Draws(1700, StockTex(2343), StockCell(2343), what);
      AllSame(what, {100, 551, 1700, 2221});
    }
  };
  g_load.clear();
  off("all well", 7, true, true, true);
  g_load = {{"DLC60:" + kP0, 2}};
  off("the game finds no texture", 7, false, true, true);
  g_load = {{"DLC61:" + kP2, 2}};
  off("the game finds no texture of the last page", 7, true, true, false);
  g_load.clear();
  g_height[kP1] = 0;
  off("a file is missing", 6, true, false, true);
  g_height[kP1] = 8;
  off("a bad header", 6, true, false, true);
  g_height[kP1] = 4096;
  g_height[kP0] = 0;
  off("the first file is missing", 6, false, true, true);
  g_height[kP0] = 256;
  g_mounted = false;
  off("no package mounted", 4, false, false, false);
  g_mounted = true;

  // two packages' pages with one name: other content, the second one is left out; the same content, both draw the one
  Publish(MakeTable(a, Doc(Q(kP1), Own(6, 0, 5))));
  Title();
  EXPECT(Sheets() == 6 && IsStock(551), "two pages with one name: the second is left out");
  Draws(100, TexAt(4), 37, "two pages with one name");
  Draws(ext, TexAt(5), 4095, "two pages with one name: the first");
  g_same = true;
  Title();
  EXPECT(Sheets() == 6, "one sheet for two pages with the same content");
  Draws(551, TexAt(5), 5, "the same content");
  Draws(ext, TexAt(5), 4095, "the same content: the first");
  g_same = false;

  // a game sheet's name: that page alone
  Publish(MakeTable(Doc(Q("data/menu/ohicon/icon00_item.dds"), Own(6, 0, 5) + "," + Like(3, 5)), Doc(Q(kP0), Own(1, 0, 3))));
  Title();
  EXPECT(Sheets() == 5 && IsStock(551), "a game sheet's name");
  Draws(100, TexAt(4), 3, "beside a game sheet's name");
  Draws(1700, StockTex(2343), StockCell(2343), "a like beside a game sheet's name");

  // likes alone need no page
  Publish(MakeTable(Doc("", Like(3, 5))));
  Title();
  EXPECT(Sheets() == 4, "no pages");
  Draws(1700, StockTex(2343), StockCell(2343), "like without any page");
  AllSame("likes only", {1700});

  std::printf(g_fail ? "test_icons: %d FAILED\n" : "test_icons: OK\n", g_fail);
  return g_fail ? 1 : 0;
}
