// openhod: Character Select by UUID (src/hod/chars/select.h, src/hod/ports/char_select.cpp; OPENHOD_UUID_CONTENT.md
// §4a.9, §4c.2; rows T-recomp-fork-uuid-char-select, T-recomp-fork-chars-unlimited-table).
//
// - The list: characters.json's parser, the order (official in table order, then mods by name, the saved order
//   first, hidden never), the UUID art path, the resident window.
// - Equivalence with stock: two fake guest memories with the stock table (ids 1-11 and 16); the generated originals
//   (gen/char_select.inc) run on one, the ports on the other: init, a run of presses through the whole list (wraps at
//   both ends, page steps, A, the colour, the commit), the tick, the portraits, both draws, the dtor. Every game
//   function they call is a fake that logs its name and arguments (and the strings it is given); the two runs must
//   leave the same bytes and make the same calls.
// - 40 rows (11 official + 29 installed mod characters, all in the table with run ids): the list's order, the scroll and
//   select arithmetic against a model of stock's rules, art for resident rows only (loaded and freed as the window moves,
//   all freed at the end), a mod character's play time from its row block, its own UUID portrait path, then every one of
//   the 40 rows picked in one session (the wide current id, table position and selected byte, the colour from and to the
//   character's own rows), a pick with no record refused.
// - 311 rows: a table position past 255 committed. No guest memory for the list: the official characters, as stock.
#include "gen_harness.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../chars/chars.h"
#include "../chars/looks_game.h"
#include "../chars/looks_net.h"
#include "../chars/looks_picker.h"
#include "../chars/modules.h"
#include "../chars/palette_game.h"
#include "../chars/rowblocks.h"
#include "../chars/select.h"
#include "../chars/table_build.h"
#include "../ids/registry.h"
#include "../ports/char_select.h"
#include "../ports/looks_label.h"
#include "../ports/looks_picker_game.h"

// every game function the copies call (defined below as fakes)
#define DECL(n) extern "C" REX_FUNC(n);
DECL(sub_82222A60) DECL(sub_82223348) DECL(sub_82224DD0) DECL(sub_8222BCC8) DECL(sub_8223D848) DECL(sub_8223D9C8)
DECL(sub_8223DB80) DECL(sub_82249098) DECL(sub_822490E8) DECL(sub_82370798) DECL(sub_82371AF8) DECL(sub_823D2280)
DECL(sub_823D2520) DECL(sub_823D2648) DECL(sub_823D31C8) DECL(sub_823DA0C8) DECL(sub_823DA2D0) DECL(sub_823DA4F8)
DECL(sub_823DA700) DECL(sub_823DBA88) DECL(sub_823DBAE8) DECL(sub_823DBB88) DECL(sub_823DC188) DECL(sub_823DC270)
DECL(sub_823DC320) DECL(sub_823DC3F8) DECL(sub_823DC490) DECL(sub_823DC528) DECL(sub_823DC940) DECL(sub_823DC9A0)
DECL(sub_823DCA50) DECL(sub_823DCB20) DECL(sub_823DCBC0) DECL(sub_823DCD28) DECL(sub_823DDBA0) DECL(sub_823DDC08)
DECL(sub_823DDC70) DECL(sub_823DF788) DECL(sub_823DFA40) DECL(sub_823DFCC0) DECL(sub_823E62E8) DECL(sub_82400CF0) DECL(sub_82400988)
DECL(sub_824022D0) DECL(sub_824110F8) DECL(sub_82412C48) DECL(sub_824130A0) DECL(sub_824131B0) DECL(sub_82413698)
DECL(sub_82419B78) DECL(sub_82441518) DECL(sub_82441B00) DECL(sub_82441F48) DECL(sub_824451B0) DECL(sub_82445228)
DECL(sub_824452A0) DECL(sub_82470C18) DECL(sub_82472DC8) DECL(sub_8247D6C8) DECL(sub_825B5568) DECL(sub_825B5760)
DECL(sub_823DAD28) DECL(sub_825B7440) DECL(sub_825FC4B0) DECL(sub_825FC588) DECL(sub_825FCF60) DECL(sub_82619BF0) DECL(sub_827551C0)
#undef DECL

#include "gen/char_select.inc"

// the ports (char_select.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_82411668);
extern "C" REX_FUNC(sub_82411840);
extern "C" REX_FUNC(sub_82411980);
extern "C" REX_FUNC(sub_82412420);
extern "C" REX_FUNC(sub_824125F0);
extern "C" REX_FUNC(sub_82412880);
extern "C" REX_FUNC(sub_82412E00);
extern "C" REX_FUNC(sub_82412F38);
extern "C" REX_FUNC(sub_824132B0);
extern "C" REX_FUNC(sub_824135C0);

using namespace hod;
namespace ch = hod::chars;
namespace cs = hod::chars::select;
using gen_harness::GuestMem;
using gen_harness::NewContext;
using ids::Uuid;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

// ---- the fake world ----
constexpr u32 kImage = 0x82100000, kImageSize = 0x100000;       // constants (floats) the code reads
constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x3000;     // the table global, -9900/-9904, the resources
constexpr u32 kHeapHolder = 0x828F5000;
constexpr u32 kGame = 0x82930000, kGameSize = 0x10000;          // GameData (0x82933588) and the save model
constexpr u32 kTable = 0x70000000, kStore = 0x70001000, kStoreCap = 400;
constexpr u32 kObj = 0x71000000, kParent = 0x71001000, kArg = 0x71002000;
constexpr u32 kHeap = 0x72000000, kHeapSize = 0x400000;
constexpr u32 kRes = 0x73000000, kResSize = 0x300000;
constexpr u32 kStack = 0x7F000000, kStackSize = 0x40000;
constexpr u32 kModel = ch::kGameData + 4120;
constexpr u32 kVt = 0x90000000;  // the widgets' fake vtable functions
constexpr u32 kBlocks = 0x74000000, kBlockStride = 320;  // the mod characters' row blocks

struct World {
  GuestMem m;
  u32 heap_next = kHeap;
  u32 tex_next = 1;
  std::vector<std::string> log;
};
World* g_w = nullptr;

u32 Alloc(u32 size) {
  const u32 a = g_w->heap_next;
  g_w->heap_next += (size + 15) & ~15u;
  std::memset(g_w->m.base() + a, 0, size);
  return a;
}

std::string Str(u32 a) {
  if (!a) return "(null)";
  const char* s = reinterpret_cast<const char*>(g_w->m.base() + a);
  return std::string(s, strnlen(s, 200));
}

void Log(const std::string& s) { g_w->log.push_back(s); }
void LogRegs(const char* name, PPCContext& ctx, int n = 4) {
  char buf[160];
  const u32 r[4] = {ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32};
  int k = std::snprintf(buf, sizeof buf, "%s", name);
  for (int i = 0; i < n; ++i) k += std::snprintf(buf + k, sizeof buf - k, " %08X", r[i]);
  Log(buf);
}

// the buttons the fakes report pressed (stock ids: 13 A, 14 B, 16 status, 1/17 up, 9/10 page up/down; 2 down)
int g_btn = -1;
std::string g_sprintf;  // what the fake sprintf writes ("": its values)
bool g_dbg = false;

// A record as the build makes it for def id `id`
std::vector<u8> Rec(u32 id) {
  std::vector<u8> r(ch::kRecBytes, 0);
  for (u32 k = 4; k < ch::kRecBytes; ++k) r[k] = u8(id * 13 + k);
  auto put = [&](u32 at, const std::string& s) {
    std::memset(r.data() + at - 1, 0, 64);
    r[at - 1] = u8(s.size());
    std::memcpy(r.data() + at, s.c_str(), s.size());
  };
  char p[64];
  for (u32 kind = 1; kind <= 4; ++kind) {
    static const char* names[] = {"", "chara_SEL", "ui_chara", "ui_face", "g_face"};
    std::snprintf(p, sizeof p, "data/menu/%s%02u.dds", names[kind], id - 1);
    put(cs::kRecSlotOffset[kind], p);
  }
  std::snprintf(p, sizeof p, "data/opd/player/p_ch%02u.opd", id);
  put(cs::kRecSlotOffset[5], p);
  r[0] = u8(id >> 24), r[1] = u8(id >> 16), r[2] = u8(id >> 8), r[3] = u8(id);
  const u32 text = 0x100000 + id;
  for (int k = 0; k < 4; ++k) r[668 + k] = u8(text >> (24 - 8 * k));
  return r;
}

void Table(GuestMem& m, std::vector<u32> defs) {
  std::sort(defs.begin(), defs.end());
  std::memset(m.base() + kStore, 0, kStoreCap * ch::kRecBytes);
  m.W32(ch::kTableGlobal, kTable);
  m.W32(kTable + ch::kBegin, kStore);
  m.W32(kTable + ch::kCapEnd, kStore + kStoreCap * ch::kRecBytes);
  for (size_t i = 0; i < defs.size(); ++i) {
    const auto r = Rec(defs[i]);
    std::memcpy(m.base() + kStore + i * ch::kRecBytes, r.data(), r.size());
  }
  m.W32(kTable + ch::kEnd, kStore + u32(defs.size()) * ch::kRecBytes);
  m.W32(ch::kGameData + ch::kListedCount, u32(defs.size()) - 1);
}

std::vector<u32> Stock() { return {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16}; }

void Setup(World& w, const std::vector<u32>& defs, u32 saved_id) {
  GuestMem& m = w.m;
  m.Map(0, 0x1000);  // (the draws read through null pointers' fields where the game would have objects: zeros)
  m.Map(kImage, kImageSize);
  m.Map(0x82800000, 0x160000);  // (the data the code reads: the heap holder, the globals, GameData; zeros)
  m.Map(kTable, 0x1000 + kStoreCap * ch::kRecBytes);
  m.Map(kObj, 0x3000);
  m.Map(kHeap, kHeapSize);
  m.Map(kRes, kResSize);
  m.Map(kStack, kStackSize);
  // the model object's constants (sub_82412F38)
  m.W32(0x821D8700, 0x3F800000);
  m.W32(0x821D8F38, 0x40000000);
  m.W32(0x821030C4, 0x3F000000);
  m.W32(kHeapHolder + 0x778 + 4, 0x12345678);  // [0x828F5778 + 4]: the heap (the fake allocator ignores it)
  Table(m, defs);
  m.W8(kModel + 0x32C8, u8(saved_id));
  m.W8(kModel + 0x32C8 + saved_id, 3);  // its colour
  m.W8(ch::kGameData + 4038, 1);        // offline (the colour's A goes to the commit)
  m.W32(0x8291D9E8, kRes);              // the texture manager: states at +8, names at +24
  m.W32(kRes + 8, kRes + 0x100000);
  m.W32(kRes + 24, kRes + 0x200000);
  for (u32 h = 0; h < 4000; ++h) m.W32(kRes + 0x100000 + h * 52 + 24, (h % 3) ? 1 : 7);  // some loaded (7)
  // [-9900]: the menu root (fields read by the draws: zeros)
  const u32 root = kObj + 0x2800;
  m.W32(0x8291D954, root);
  m.W32(root, root + 0x100);
  // the parent page (+344) and the object as the ctor leaves it
  m.W32(kObj + 344, kParent);
  m.W8(kParent + 152, 1);
  m.W32(kParent + 8, kParent + 0x200);
  m.W32(kParent + 64, kParent + 0x300);
  for (u32 i = 0; i < 16; ++i) m.W32(kObj + 84 + 4 * i, 0xFFFFFFFFu);
  m.W32(kObj + 312, 0xFFFFFFFFu);
  m.W32(kObj + 296, 0x5A5A);
  m.W32(kObj + 336, kParent + 0x400);
  m.W32(kParent + 0x400, kParent + 0x500);
}

// The 21 widgets sub_82412C48 makes: each W: +16 -> P, P+0 -> O, O+0 -> a vtable of fake functions.
void MakeWidgets(u32 obj) {
  for (u32 k = 0; k < 21; ++k) {
    const u32 w = Alloc(32), p = Alloc(16), o = Alloc(16), vt = Alloc(32);
    for (u32 f = 0; f < 8; ++f) g_w->m.W32(vt + 4 * f, kVt + 4 * f);
    g_w->m.W32(o, vt);
    g_w->m.W32(p, o);
    g_w->m.W32(w + 16, p);
    g_w->m.W32(obj + 4 * k, w);
  }
}

}  // namespace

// ---- the fakes ----
bool g_guest = false;  // this PC is a guest in an online room
u32 g_ms = 0;          // its clock
#define FAKE(name) extern "C" REX_FUNC(name)
#define LOGONLY(n, a) \
  FAKE(n) { LogRegs(#n, ctx, a); }
FAKE(sub_82223348) { ctx.r3.u64 = ch::kGameData; }
FAKE(sub_82657128) { EXPECT(false, "no file is read here"); }     // (savefile.cpp's, linked for the rows)
FAKE(sub_826573F0) { EXPECT(false, "no file is written here"); }
// The game's select heap: its own small objects only. The list's block, which grows with the characters, must not come
// from it (its size is the game's).
FAKE(sub_825FC4B0) {
  LogRegs("alloc", ctx, 3);
  EXPECT(ctx.r4.u32 <= 0x2000, "%u bytes asked of the game's select heap", ctx.r4.u32);
  ctx.r3.u64 = Alloc(ctx.r4.u32);
}
FAKE(sub_825FC588) { LogRegs("free", ctx, 1); }
FAKE(sub_825B5568) {
  Log("texture " + Str(ctx.r3.u32));
  ctx.r3.u64 = g_w->tex_next++;
}
FAKE(sub_825B5760) { LogRegs("texture-release", ctx, 2); }
std::set<u32> g_look_sprites;  // the sprites of looks made and not freed
FAKE(sub_823D2280) {
  const std::string path = Str(ctx.r4.u32);
  if (path.rfind("l:", 0) == 0) g_look_sprites.insert(ctx.r3.u32);
  Log("model " + path);
}
FAKE(sub_82222A60) {
  g_look_sprites.erase(ctx.r3.u32);
  LogRegs("delete", ctx, 1);
}
// The menus' own layers: a scene layer such as the picker's 10 read an empty vector's 0 in sub_82222C08 (the crash of
// looks_solo_20261222-032706), and theirs are behind the picker's panel. The picker draws nothing there.
FAKE(sub_823DAD28) { LogRegs("sub_823DAD28", ctx, 4); }
// The list's arrows (up, down): sprites that are in the picker's scene layer, before its panel (depth 1), while drawn.
u32 g_arrows[2] = {};
int g_arrow_y[2] = {};
FAKE(sub_823D31C8) {
  LogRegs("sub_823D31C8", ctx, 4);
  for (u32 k = 0; k < 2; ++k) {
    if (!g_arrows[k] || ctx.r3.u32 != g_arrows[k]) continue;
    Log(k ? "arrow down" : "arrow up");
    EXPECT(g_w->m.R32(g_arrows[k] + 120) == 10, "an arrow drawn into layer %u", g_w->m.R32(g_arrows[k] + 120));
    EXPECT(std::bit_cast<float>(g_w->m.R32(g_arrows[k] + 96)) == 1.5f, "an arrow's depth");
    EXPECT(ctx.r4.u32 == (k ? 15u : 13u) && ctx.r5.u32 == 1157 && ctx.r6.s32 == g_arrow_y[k], "arrow %u: clip %u at %u, %d", k,
           ctx.r4.u32, ctx.r5.u32, ctx.r6.s32);
  }
}
FAKE(sub_823D2520) { LogRegs("model-update", ctx, 1); }
FAKE(sub_82412C48) {
  LogRegs("82412C48", ctx, 1);
  MakeWidgets(ctx.r3.u32);
}
FAKE(sub_824130A0) {
  LogRegs("824130A0", ctx, 1);
  const u32 x = Alloc(16);
  g_w->m.W32(ctx.r3.u32 + 288, x);
}
FAKE(sub_823DC9A0) {
  LogRegs("823DC9A0", ctx, 1);
  g_w->m.W32(ctx.r3.u32, Alloc(64));
}
FAKE(sub_823DDBA0) {
  LogRegs("823DDBA0", ctx, 1);
  g_w->m.W32(ctx.r3.u32, Alloc(64));
}
FAKE(sub_823DC188) {  // a text by id into the buffer
  LogRegs("text", ctx, 3);
  char t[32];
  std::snprintf(t, sizeof t, "T%X", ctx.r5.u32);
  std::memcpy(g_w->m.base() + ctx.r3.u32, t, std::strlen(t) + 1);
}
FAKE(sub_827551C0) {  // sprintf: the values only, or g_sprintf
  if (!g_sprintf.empty()) {
    std::memcpy(g_w->m.base() + ctx.r3.u32, g_sprintf.c_str(), g_sprintf.size() + 1);
    ctx.r3.u64 = g_sprintf.size();
    return;
  }
  char t[64];
  std::snprintf(t, sizeof t, "S%u,%u,%u", ctx.r5.u32, ctx.r6.u32, ctx.r7.u32);
  Log(std::string("sprintf ") + t);
  std::memcpy(g_w->m.base() + ctx.r3.u32, t, std::strlen(t) + 1);
}
FAKE(sub_824451B0) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }  // held
FAKE(sub_824452A0) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }  // repeat
FAKE(sub_82445228) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }  // pressed
FAKE(sub_823DC490) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }
FAKE(sub_823DC528) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }
FAKE(sub_823DC3F8) { ctx.r3.u64 = int(ctx.r3.u32) == g_btn; }
FAKE(sub_823DC270) { LogRegs("sound", ctx, 1); }
FAKE(sub_824131B0) { LogRegs("cursor", ctx, 2); }
FAKE(sub_82224DD0) { LogRegs("82224DD0", ctx, 2); }
FAKE(sub_823DC320) { LogRegs("823DC320", ctx, 1); }
FAKE(sub_82249098) { LogRegs("82249098", ctx, 2); }
FAKE(sub_825B7440) {
  LogRegs("825B7440", ctx, 1);
  ctx.r3.u64 = 0x5000 + (ctx.r3.u32 & 0xFFF);
}
LOGONLY(sub_8222BCC8, 1) LOGONLY(sub_8223D848, 2) LOGONLY(sub_8223D9C8, 2) LOGONLY(sub_8223DB80, 3)
LOGONLY(sub_822490E8, 4) LOGONLY(sub_82370798, 1) LOGONLY(sub_82371AF8, 3) LOGONLY(sub_823D2648, 4)
LOGONLY(sub_823DA0C8, 2) LOGONLY(sub_823DA2D0, 2) LOGONLY(sub_823DA4F8, 2)
LOGONLY(sub_823DA700, 2) LOGONLY(sub_823DBA88, 1) LOGONLY(sub_823DBAE8, 1) LOGONLY(sub_823DBB88, 1)
LOGONLY(sub_823DC940, 1) LOGONLY(sub_823DCA50, 1) LOGONLY(sub_823DCB20, 1) LOGONLY(sub_823DCBC0, 1)
LOGONLY(sub_823DCD28, 1) LOGONLY(sub_823DDC08, 1) LOGONLY(sub_823DDC70, 1) LOGONLY(sub_823DF788, 1)
LOGONLY(sub_823DFA40, 1) LOGONLY(sub_823DFCC0, 1) LOGONLY(sub_823E62E8, 1)
FAKE(sub_82400CF0) {  // the lobby's member panel: +36 its list; START (5) and Y (16) open one, B closes it; 1: busy
  LogRegs("sub_82400CF0", ctx, 1);
  const u32 panel = ctx.r3.u32;
  const bool was = g_w->m.R32(panel + 36) != 0;
  if (!was && (g_btn == 5 || g_btn == 16)) g_w->m.W32(panel + 36, g_btn == 5 ? 1 : 2);
  if (was && g_btn == 14) g_w->m.W32(panel + 36, 0);
  ctx.r3.u64 = was || g_w->m.R32(panel + 36) != 0;
}
// the panel's hints (+52 "Gamer Card", +53 "Kick"): what the game's draw would show
int g_hints = -1;
FAKE(__imp__sub_82400988) { g_hints = g_w->m.R8(ctx.r3.u32 + 52) | g_w->m.R8(ctx.r3.u32 + 53) << 1; }
LOGONLY(sub_824022D0, 4) LOGONLY(sub_824110F8, 1) LOGONLY(sub_82413698, 3) LOGONLY(sub_82419B78, 1)
std::vector<u8> g_message;  // the last message sent
FAKE(sub_82441518) {
  LogRegs("sub_82441518", ctx, 2);
  g_message.clear();
  for (u32 i = 0; i < ctx.r5.u32; ++i) g_message.push_back(g_w->m.R8(ctx.r4.u32 + i));
}
LOGONLY(sub_82470C18, 1)
// this PC's member id, and whether a member is the host: a guest's page in an online room (TestGuestPick), else as before
FAKE(sub_82441B00) {
  LogRegs("sub_82441B00", ctx, 1);
  if (g_guest) ctx.r3.u64 = 7;
}
FAKE(sub_82441F48) {
  LogRegs("sub_82441F48", ctx, 1);
  if (g_guest) ctx.r3.u64 = 0;
}
LOGONLY(sub_82472DC8, 3) LOGONLY(sub_8247D6C8, 2) LOGONLY(sub_82619BF0, 1)
FAKE(sub_825FCF60) {  // the time in ms
  LogRegs("sub_825FCF60", ctx, 0);
  if (g_guest) ctx.r3.u64 = g_ms;
}
FAKE(fake_widget) { Log("widget " + std::to_string(ctx.r3.u32) + " " + Str(ctx.r4.u32)); }
FAKE(__savegprlr_20) { gen___savegprlr_20(ctx, base); }
FAKE(__restgprlr_20) { gen___restgprlr_20(ctx, base); }
FAKE(__savegprlr_22) { gen___savegprlr_22(ctx, base); }
FAKE(__restgprlr_22) { gen___restgprlr_22(ctx, base); }
FAKE(__savegprlr_24) { gen___savegprlr_24(ctx, base); }
FAKE(__restgprlr_24) { gen___restgprlr_24(ctx, base); }
FAKE(__savegprlr_25) { gen___savegprlr_25(ctx, base); }
FAKE(__restgprlr_25) { gen___restgprlr_25(ctx, base); }
FAKE(__savegprlr_26) { gen___savegprlr_26(ctx, base); }
FAKE(__restgprlr_26) { gen___restgprlr_26(ctx, base); }
FAKE(__savegprlr_27) { gen___savegprlr_27(ctx, base); }
FAKE(__restgprlr_27) { gen___restgprlr_27(ctx, base); }
FAKE(__savegprlr_29) { gen___savegprlr_29(ctx, base); }
FAKE(__restgprlr_29) { gen___restgprlr_29(ctx, base); }

// the parts of the picker that need the running game (looks_game.cpp, looks_label.cpp)
bool g_looks_missing = false;
namespace hod::chars::looks {
uint32_t GuestPath(uint8_t*, uint32_t, const std::string& file) {
  if (g_looks_missing) return 0;
  const std::string path = "l:" + file;
  const u32 at = Alloc(u32(path.size()) + 1);
  std::memcpy(g_w->m.base() + at, path.c_str(), path.size() + 1);
  return at;
}
uint32_t GuestPath(uint8_t* base, const Look& l) { return GuestPath(base, l.package, l.body); }
Uuid g_local_character;  // (looks_game.cpp reads it from the game's current character)
Uuid LocalLookUuid(uint8_t*) {
  const auto l = Local(g_local_character, g_w->m.R8(ch::kGameData + 4034));
  return l ? l->uuid : Uuid{};
}
namespace picker {
void DrawLabel(PPCContext&, uint8_t*, uint32_t which, float, float, const std::string* text, float) {
  Log("label " + std::to_string(which) + (text ? " '" + *text + "'" : std::string(" (game)")));
}
int GlyphWidth(PPCContext&, uint8_t*, uint32_t code) { return code < 0x80 ? 20 : -1; }
std::string Language(PPCContext&, uint8_t*) { return "en"; }
}  // namespace picker
}  // namespace hod::chars::looks

namespace {

PPCFunc* Resolve(u32 a) { return (a >= kVt && a < kVt + 32) ? &fake_widget : nullptr; }

struct Fns {
  PPCFunc *init, *dtor, *update, *tick, *draw, *draw2, *faces;
};
const Fns kGen = {&gen_sub_82411668, &gen_sub_82411840, &gen_sub_82411980, &gen_sub_82412420,
                  &gen_sub_824125F0, &gen_sub_82412880, &gen_sub_82412E00};
const Fns kPort = {&sub_82411668, &sub_82411840, &sub_82411980, &sub_82412420,
                   &sub_824125F0, &sub_82412880, &sub_82412E00};

void Run(World& w, PPCFunc* fn, u32 r3, u32 r4 = 0, double f1 = 1.0 / 60) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.f1.f64 = f1;
  fn(c, w.m.base());
}

// One frame: the update with a button, the tick, the portraits, both draws.
void Frame(World& w, const Fns& f, int btn) {
  g_btn = btn;
  if (g_dbg) std::printf("    update\n");
  Run(w, f.update, kObj);
  g_btn = -1;
  if (g_dbg) std::printf("    tick\n");
  Run(w, f.tick, kObj);
  if (g_dbg) std::printf("    draw\n");
  Run(w, f.draw, kObj);
  if (g_dbg) std::printf("    draw2\n");
  Run(w, f.draw2, kObj);
}

u32 Cursor(World& w) { return w.m.R32(kObj + cs::kObjCursor); }
u32 Top(World& w) { return w.m.R32(kObj + cs::kObjTop); }

Uuid U(u32 n) {
  Uuid u;
  u.b[0] = 0xC4;
  u.b[2] = u8(n >> 8);  // (the first 4 bytes are a character's name tag: one each)
  u.b[3] = u8(n);
  u.b[6] = 0x50;
  u.b[14] = u8(n >> 8);
  u.b[15] = u8(n);
  return u;
}

// ---- the list ----

void TestOrder() {
  std::vector<cs::Candidate> c;
  auto add = [&](Uuid u, u32 id, bool off, bool hid, std::string name) {
    cs::Candidate k;
    k.uuid = u;
    k.table_id = id;
    k.official = off;
    k.hidden = hid;
    k.name = std::move(name);
    c.push_back(k);
  };
  for (u32 id = 1; id <= 11; ++id) add(ids::OfficialUuid(ids::Kind::Character, id), id, true, false, "");
  add(ids::OfficialUuid(ids::Kind::Character, 16), 16, true, true, "");  // Axe Armor
  add(U(1), 0x120, false, false, "zed");
  add(U(2), 0x121, false, false, "Alice");
  add(U(3), 0x122, false, true, "Hidden one");
  add(U(4), 0x123, false, false, "bob");
  add(Uuid{}, 12, true, false, "");  // a no-UUID seat: with the official group
  std::vector<size_t> o = cs::Order(c, {});
  std::vector<size_t> want = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 16, 13, 15, 12};
  CHECK(o == want);
  // the saved order first: unknown, hidden, nil and repeated entries skipped
  o = cs::Order(c, {U(4), U(99), U(3), ids::OfficialUuid(ids::Kind::Character, 5), U(4), Uuid{}});
  want = {15, 4, 0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 16, 13, 12};
  CHECK(o == want);
  // ties by UUID
  c.clear();
  add(U(9), 0x120, false, false, "Same");
  add(U(8), 0x121, false, false, "same");
  o = cs::Order(c, {});
  CHECK((o == std::vector<size_t>{1, 0}));
}

void TestParseOrder() {
  std::vector<Uuid> o;
  std::string why;
  const std::string a = ids::Format(U(1)), b = ids::Format(U(2));
  CHECK(cs::ParseOrder("{\"version\": 1, \"order\": [\"" + a + "\", \"" + b + "\"]}", &o, &why));
  CHECK(o.size() == 2 && o[0] == U(1) && o[1] == U(2) && why.empty());
  CHECK(cs::ParseOrder("{\"version\": 1, \"order\": []}", &o, &why) && o.empty());
  CHECK(cs::ParseOrder("{\"version\": 1}", &o, &why) && o.empty());
  why.clear();
  CHECK(cs::ParseOrder("{\"version\": 1, \"order\": [\"" + a + "\", 5, \"nope\", \"" + a + "\"]}", &o, &why));
  CHECK(o.size() == 1 && !why.empty());
  CHECK(!cs::ParseOrder("{\"version\": 2, \"order\": []}", &o, &why));
  CHECK(!cs::ParseOrder("[1, 2]", &o, &why));
  CHECK(!cs::ParseOrder("{\"version\": 1, \"order\": {}}", &o, &why));
  CHECK(!cs::ParseOrder("not json", &o, &why));
}

void TestArtPath() {
  const Uuid u = U(0x1234);
  const std::string h = cs::Uuid32(u);
  std::set<std::string> files;  // what the package has under data/menu/chara/
  const cs::ArtExists has = [&](const Uuid& who, const std::string& f) { return who == u && files.count(f) > 0; };
  CHECK(h.size() == 32 && h == "c4001234000050000000000000001234");
  CHECK(cs::OwnArtPath("data/menu/ui_face12.dds", u, has).empty());  // (the package has neither)
  CHECK(cs::OwnArtPath("data/menu/ui_face12.dds", u, {}).empty());
  // an older package: by the whole UUID
  files = {h + "/ui_face.dds", h + "/chara_SEL.dds", h + "/ui-face.dds", h + "/.dds", h + "/p_ch.dds"};
  CHECK(cs::OwnArtPath("data/menu/ui_face12.dds", u, has) == "data/menu/chara/" + h + "/ui_face.dds");
  CHECK(cs::OwnArtPath("dlc3:data/menu/chara_SEL05.dds", u, has) == "dlc3:data/menu/chara/" + h + "/chara_SEL.dds");
  CHECK(cs::OwnArtPath("data/menu/ui_face12.dds", U(0x1235), has).empty());
  // the short name comes first, each picture by itself
  files.insert("cC4001234_chara_SEL.dds");
  CHECK(cs::OwnArtPath("dlc3:data/menu/chara_SEL05.dds", u, has) == "dlc3:data/menu/chara/cC4001234_chara_SEL.dds");
  CHECK(cs::OwnArtPath("data/menu/ui_face12.dds", u, has) == "data/menu/chara/" + h + "/ui_face.dds");
  // no stock art path
  const cs::ArtExists any = [](const Uuid&, const std::string&) { return true; };
  CHECK(cs::OwnArtPath("data/menu/g_face1.dds", u, any).empty());
  CHECK(cs::OwnArtPath("data/menu/12.dds", u, any).empty());
  CHECK(cs::OwnArtPath("data/opd/player/p_ch12.opd", u, any).empty());
  CHECK(cs::OwnArtPath("data/menu/ui-face12.dds", u, any).empty());
}

// The record maker's art paths: what lands in the sprintf's buffer, for a slot with `prefix` characters in it already.
void TestRecordArt() {
  World w;
  w.m.Map(kHeap, kHeapSize);
  w.m.Map(kStack, kStackSize);
  g_w = &w;
  const Uuid u = U(0x1234);
  const std::string h = cs::Uuid32(u);
  std::set<std::string> files;
  cs::Sources s;
  s.art_exists = [&](const Uuid& who, const std::string& f) { return who == u && files.count(f) > 0; };
  cs::SetSources(std::move(s));
  const u32 buf = Alloc(256), slot = Alloc(64), def = Alloc(16);
  auto art = [&](const char* kind, u32 id, u32 prefix, bool on = true) {
    g_sprintf = std::string("data/menu/") + kind + "19.dds";
    w.m.W8(slot, u8(prefix));
    w.m.W32(def, id);
    PPCContext ctx = NewContext(kStack + kStackSize - 0x1000);
    ctx.r3.u64 = buf, ctx.r5.u64 = 19, ctx.r30.u64 = def;
    cs::SetRecordArt(on, u);
    cs::ArtSprintf(ctx, w.m.base(), slot);
    cs::SetRecordArt(false, Uuid{});
    g_sprintf.clear();
    const std::string got = Str(buf);
    EXPECT(ctx.r3.u32 == got.size(), "the length of %s: %u", got.c_str(), ctx.r3.u32);
    return got;
  };
  const u32 kPrefix = 14;  // (a package's prefix)
  CHECK(art("chara_SEL", 20, kPrefix) == "data/menu/chara_SEL19.dds");
  for (const char* kind : {"chara_SEL", "ui_chara", "ui_face", "g_face"}) {
    const std::string k = kind, stock = "data/menu/" + k + "19.dds", own = "data/menu/chara/cC4001234_" + k + ".dds";
    // an older package's path fits no slot with a package prefix
    files = {h + "/" + k + ".dds"};
    CHECK(art(kind, 20, kPrefix) == stock);
    CHECK(art(kind, 20, 0) == "data/menu/chara/" + h + "/" + k + ".dds");
    // the short one fits every slot
    files.insert("cC4001234_" + k + ".dds");
    CHECK(art(kind, 20, kPrefix) == own);
    CHECK(kPrefix + own.size() <= cs::kSlotChars);
    // an official character and a record with no declaration keep the game's
    CHECK(art(kind, 4, kPrefix) == stock);
    CHECK(art(kind, 20, kPrefix, false) == stock);
  }
  cs::SetSources({});
  g_w = nullptr;
}

void TestResident() {
  CHECK(cs::Resident(11, 0).lo == 0 && cs::Resident(11, 0).hi == 11);
  CHECK(cs::Resident(16, 13).lo == 0 && cs::Resident(16, 13).hi == 16);
  const cs::Span a = cs::Resident(40, 0), b = cs::Resident(40, 20), c = cs::Resident(40, 37);
  CHECK(a.lo == 0 && a.hi == 6);
  CHECK(b.lo == 17 && b.hi == 26);
  CHECK(c.lo == 34 && c.hi == 40);
  for (u32 top = 0; top + 3 <= 40; ++top)
    for (u32 r = top; r < top + 3; ++r) CHECK(cs::Resident(40, top).Has(r));
}

// ---- equivalence with stock ----

void Compare(World& a, World& b, const char* step) {
  u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, 0x3000);
  if (!d) d = GuestMem::FirstDiff(a.m, b.m, kGame, kGameSize);
  if (!d) d = GuestMem::FirstDiff(a.m, b.m, kTable, 0x1000 + kStoreCap * ch::kRecBytes);
  if (!d) d = GuestMem::FirstDiff(a.m, b.m, kHeap, 0x40000);
  if (!d) d = GuestMem::FirstDiff(a.m, b.m, kGlobals, kGlobalsSize);
  EXPECT(d == 0, "%s: the memories differ at %08X", step, d);
  if (a.log != b.log) {
    size_t i = 0;
    while (i < a.log.size() && i < b.log.size() && a.log[i] == b.log[i]) ++i;
    EXPECT(false, "%s: the calls differ at #%zu: stock '%s', port '%s'", step, i,
           i < a.log.size() ? a.log[i].c_str() : "(end)", i < b.log.size() ? b.log[i].c_str() : "(end)");
  }
}

void TestStock(u32 saved_id) {
  cs::DropAll();
  cs::SetSources({});
  {
    cs::Sources s;
    s.uuid_of_run = [](u32 run, Uuid* out) { return ch::Global().UuidOfRun(run, out); };
    s.hidden = [](const Uuid& u) { return ch::Global().Hidden(u); };
    cs::SetSources(std::move(s));
  }
  World a, b;
  Setup(a, Stock(), saved_id);
  Setup(b, Stock(), saved_id);
    Run(a, kGen.init, kObj, kArg);
  Run(b, kPort.init, kObj, kArg);
  Compare(a, b, "init");
  CHECK(b.m.R32(kObj + cs::kObjCount) == 11);
  const cs::Session* s = cs::Find(kObj);
  CHECK(s && s->identity && s->block == 0);
  // the whole list: down past the end (wrap), up past the start (wrap), page steps both ways
  std::vector<int> presses;
  for (int i = 0; i < 13; ++i) presses.push_back(2);
  for (int i = 0; i < 3; ++i) presses.push_back(i % 2 ? 1 : 17);
  for (int i = 0; i < 7; ++i) presses.push_back(10);
  for (int i = 0; i < 7; ++i) presses.push_back(9);
  presses.push_back(2);
  presses.push_back(2);
  presses.push_back(13);  // A: the colour
  presses.push_back(10);  // (state 1: page down = the next colour)
  presses.push_back(13);  // A: offline -> state 4
  presses.push_back(-1);  // state 4 -> 5
  presses.push_back(-1);  // state 5: the commit
  presses.push_back(-1);
  int k = 0;
  for (int p : presses) {
    Frame(a, kGen, p);
    Frame(b, kPort, p);
    char step[48];
    std::snprintf(step, sizeof step, "press %d (#%d)", p, k++);
    Compare(a, b, step);
  }
  CHECK(a.m.R8(ch::kGameData + ch::kCurId) != 0);  // (the commit happened)
  Run(a, kGen.faces, kObj);
  Run(b, kPort.faces, kObj);
  Compare(a, b, "portraits");
  Run(a, kGen.dtor, kObj);
  Run(b, kPort.dtor, kObj);
  Compare(a, b, "dtor");
  CHECK(cs::Find(kObj) == nullptr);
}

// ---- 40 rows ----

constexpr u32 kMods = 29;  // numbers 20 .. 48 (U(n), "Mod <400 - n>"): with the 11 official ones, 40 rows

std::string ModName(u32 n) {
  char t[16];
  std::snprintf(t, sizeof t, "Mod %03u", 400 - n);  // (names sort the other way round from the numbers and run ids)
  return t;
}

std::set<std::string> g_art_with;  // "<uuid32>:<file under data/menu/chara/>"
int g_notices = 0;
bool g_no_guest = false;                       // the system heap has no room
int g_guest_allocs = 0, g_guest_frees = 0;     // the list's blocks (the system heap)
u32 g_mods = 0;  // the mod characters in the table

void SourcesMods() {
  cs::Sources s;
  s.uuid_of_run = [](u32 run, Uuid* out) { return ch::Global().UuidOfRun(run, out); };
  s.hidden = [](const Uuid& u) { return ch::Global().Hidden(u); };
  s.name = [](const Uuid& u) {
    for (u32 n = 20; n < 20 + g_mods; ++n)
      if (U(n) == u) return ModName(n);
    return std::string();
  };
  s.lookup = [](const Uuid& u, u32* run) { return ch::Global().Lookup(u, run); };
  s.art_exists = [](const Uuid& u, const std::string& file) { return g_art_with.count(cs::Uuid32(u) + ":" + file) > 0; };
  s.notice = [](const std::string&) { ++g_notices; };
  s.guest_alloc = [](u32 bytes) -> u32 {
    if (g_no_guest) return 0;
    ++g_guest_allocs;
    return Alloc(bytes);
  };
  s.guest_free = [](u32) { ++g_guest_frees; };
  cs::SetSources(std::move(s));
}

u32 RunOf(u32 n) {
  u32 run = 0;
  CHECK(ch::Global().Lookup(U(n), &run) && ch::IsRosterId(run));
  return run;
}
u32 BlockOf(u32 n) { return kBlocks + (n - 20) * kBlockStride; }

// The stock table and `mods` mod characters, as the build and chars_game.cpp leave them: run ids, row blocks.
// saved: the selected character (an official id, or 0: mod `saved_mod`).
void SetupMods(World& w, u32 mods, u32 saved, u32 saved_mod = 0) {
  g_mods = mods;
  ch::build::NewLaunch();  // (each world is a launch of its own: new guest memory)
  Setup(w, Stock(), saved ? saved : 1);
  GuestMem& m = w.m;
  m.Map(kBlocks, (mods * kBlockStride + 0xFFFF) & ~0xFFFFu);
  ch::build::Before(m.base());
  Table(m, Stock());
  const u32 stock = u32(Stock().size());
  std::vector<ch::build::Record> made;
  for (u32 n = 0; n < mods; ++n) {
    const auto r = Rec(20 + n % 70);  // (two digits in the art paths)
    const u32 at = kStore + (stock + n) * ch::kRecBytes;
    std::memcpy(m.base() + at, r.data(), r.size());
    m.W32(at, ch::kBuildIdFirst + n);
    made.push_back({ch::kBuildIdFirst + n, 20 + n, U(20 + n)});
  }
  m.W32(kTable + ch::kEnd, kStore + (stock + mods) * ch::kRecBytes);
  m.W32(ch::kGameData + ch::kListedCount, stock + mods - 1);
  u32 next = kBlocks;
  const auto res = ch::build::After(m.base(), made, [&next](u32 bytes) { return std::exchange(next, next + bytes); });
  CHECK(res.tag_clash.empty() && res.no_block == 0 && ch::Global().All().size() == mods);
  for (u32 n = 20; n < 20 + mods; ++n) {
    CHECK(ch::RowBlock(RunOf(n)) == BlockOf(n));
    m.W8(BlockOf(n) + ch::kRowFieldAt[ch::kRowColour].block_off, u8(n % 7));
  }
  if (!saved) ch::PutWideByte(m.base(), kModel + 0x32C8, RunOf(saved_mod), ch::Narrow::kId);
  SourcesMods();
}

// How many rows hold art now.
u32 ResidentCount(const cs::Session* s) {
  u32 n = 0;
  for (size_t r = 0; r < s->rows.size(); ++r) n += s->tex[r] != 0xFFFFFFFFu || s->model[r] != 0;
  return n;
}

bool ArtMatchesWindow(World& w) {
  const cs::Session* s = cs::Find(kObj);
  if (!s) return false;
  const cs::Span want = cs::Resident(u32(s->rows.size()), Top(w));
  for (u32 r = 0; r < s->rows.size(); ++r) {
    const bool has = s->tex[r] != 0xFFFFFFFFu && s->model[r] != 0;
    const bool none = s->tex[r] == 0xFFFFFFFFu && s->model[r] == 0;
    if (want.Has(r) ? !has : !none) return false;
  }
  return true;
}

// The cursor on `row`, the select open in its list.
void Open(World& w, u32 row) {
  const u32 n = w.m.R32(kObj + cs::kObjCount);
  w.m.W32(kObj + 348, 0);
  w.m.W8(kParent + 153, 0);  // (a commit closes the select: open again)
  w.m.W32(kObj + cs::kObjCursor, row);
  Uuid under;
  CHECK(cs::Cursor(w.m.base(), &under) && under == cs::Find(kObj)->rows[row].uuid);
  const u32 top = std::min(row ? row - 1 : 0, n - 3);
  Run(w, &sub_824132B0, kObj, top);  // (the row text: the top row, the art window)
}

// A on the row, A on its colour, the commit: the game's current character is `id` then.
void PickRow(World& w, u32 row, u32 id, const char* what) {
  Open(w, row);
  Frame(w, kPort, 13);
  EXPECT(w.m.R32(kObj + 348) == 1, "%s: row %u: state %u after A", what, row, w.m.R32(kObj + 348));
  Frame(w, kPort, 13);  // offline: state 4
  Frame(w, kPort, -1);  // state 5
  Frame(w, kPort, -1);  // the commit
  EXPECT(w.m.R32(kObj + 348) == 0, "%s: row %u: state %u at the end", what, row, w.m.R32(kObj + 348));
  const int pos = ch::PositionOf(w.m.base(), id);
  EXPECT(pos >= 0 && ch::CurrentId(w.m.base()) == id && ch::CurrentPosition(w.m.base()) == u32(pos),
         "%s: row %u: current %X at %u, want %X at %d", what, row, ch::CurrentId(w.m.base()),
         ch::CurrentPosition(w.m.base()), id, pos);
  EXPECT(ch::GetWideByte(w.m.base(), kModel + 0x32C8) == id, "%s: row %u: the selected byte %X, want %X", what, row,
         ch::GetWideByte(w.m.base(), kModel + 0x32C8), id);
  EXPECT(w.m.R8(ch::kGameData + ch::kCurId) == ch::NarrowId(id) && w.m.R8(kModel + 0x32C8) == ch::NarrowId(id),
         "%s: row %u: the bytes", what, row);
}

void TestForty() {
  cs::DropAll();
  World w;
  g_art_with.clear();
  g_notices = 0;
  g_art_with.insert(cs::Uuid32(U(25)) + ":" + cs::Uuid32(U(25)) + "/g_face.dds");  // (an older package)
  g_art_with.insert(cs::Uuid32(U(26)) + ":c" + ch::modules::Tag(U(26)) + "_g_face.dds");
  SetupMods(w, kMods, 4);
  // row data: mod 30's play time 3723 s (1:02:03) and 0x24B8 word 7, in its row block
  w.m.W32(BlockOf(30) + ch::kRowFieldAt[ch::kRowPlay].block_off, 3723);
  w.m.W32(BlockOf(30) + ch::kRowFieldAt[ch::kRowCnt1].block_off, 7);
  CHECK(ch::RecordCount(w.m.base()) == 12 + kMods);
  Run(w, kPort.init, kObj, kArg);
  const cs::Session* s = cs::Find(kObj);
  CHECK(s && !s->identity && s->view && s->paths);
  CHECK(w.m.R32(kObj + cs::kObjCount) == 40);
  if (!s || s->rows.size() != 40) return;
  // official 1-11 in table order, then the mods by name (number 48 first); each row's record is its character's
  const u32 view = w.m.R32(s->view + ch::kBegin);
  for (u32 r = 0; r < 11; ++r) CHECK(s->rows[r].uuid == ids::OfficialUuid(ids::Kind::Character, r + 1));
  for (u32 r = 11; r < 40; ++r) {
    CHECK(s->rows[r].uuid == U(48 - (r - 11)));
    CHECK(w.m.R32(view + r * ch::kRecBytes) == RunOf(48 - (r - 11)));
    CHECK(cs::RowOfId(w.m.base(), kObj, RunOf(48 - (r - 11))) == int(r));
  }
  CHECK(cs::RowOfId(w.m.base(), kObj, 16) == -1);  // (Axe Armor is in the table, not in the list)
  // the start row: the saved id 4's row, top one above it
  CHECK(Cursor(w) == 3 && Top(w) == 2);
  CHECK(ArtMatchesWindow(w));
  CHECK(ResidentCount(s) == 8);  // rows 0 .. 7 (top 2: [0, 8))
  // mod 25's own portrait (row 11 + 48 - 25 = 34): its UUID path; its record's slot keeps the stock one
  const u32 row25 = 11 + 48 - 25;
  CHECK(Str(cs::ArtPath(w.m.base(), kObj, row25, 4)) ==
        "data/menu/chara/" + cs::Uuid32(U(25)) + "/g_face.dds");
  CHECK(Str(cs::ArtPath(w.m.base(), kObj, row25 - 1, 4)) == "data/menu/chara/c" + ch::modules::Tag(U(26)) + "_g_face.dds");
  CHECK(Str(cs::ArtPath(w.m.base(), kObj, row25 + 1, 4)) == "data/menu/g_face23.dds");
  CHECK(Str(cs::ArtPath(w.m.base(), kObj, 2, 5)) == "data/opd/player/p_ch03.opd");
  CHECK(cs::ArtPath(w.m.base(), kObj, 40, 4) == 0);

  // the scroll and select arithmetic against stock's rules (sub_82411980): down/up step one row and wrap at the
  // ends, the top follows to keep the cursor in rows top .. top+2 (scrolling at the second visible row), the page
  // step is 2 rows (the top by 2 too, clamped)
  u32 cur = Cursor(w), top = Top(w);
  const u32 n = 40;
  auto model = [&](int btn) {
    if (btn == 2) {
      if (cur == n - 1) cur = 0, top = 0;
      else {
        if (cur >= top + 1 && top < n - 3) ++top;
        ++cur;
      }
    } else if (btn == 1) {
      if (cur == 0) cur = n - 1, top = n - 3;
      else {
        if (cur <= top + 1 && top > 0) --top;
        --cur;
      }
    } else if (btn == 10) {
      cur = std::min(cur + 2, n - 1);
      top = std::min(top + 2, n - 3);
    } else if (btn == 9) {
      cur = cur >= 2 ? cur - 2 : 0;
      top = top >= 2 ? top - 2 : 0;
    }
  };
  std::vector<int> presses;
  for (int i = 0; i < 45; ++i) presses.push_back(2);  // down through the end and round
  for (int i = 0; i < 8; ++i) presses.push_back(1);   // up past the start
  for (int i = 0; i < 25; ++i) presses.push_back(10);
  for (int i = 0; i < 25; ++i) presses.push_back(9);
  for (int i = 0; i < 30; ++i) presses.push_back(i % 3 ? 2 : 10);
  int k = 0;
  bool ok = true, art_ok = true, max_ok = true;
  for (int p : presses) {
    Frame(w, kPort, p);
    model(p);
    if (Cursor(w) != cur || Top(w) != top) {
      if (ok) EXPECT(false, "press #%d (%d): cursor %u top %u, stock's rules give %u %u", k, p, Cursor(w), Top(w), cur, top);
      ok = false;
    }
    art_ok = art_ok && ArtMatchesWindow(w);
    max_ok = max_ok && ResidentCount(cs::Find(kObj)) <= cs::kVisible + 2 * cs::kMargin;
    ++k;
  }
  CHECK(ok);
  CHECK(art_ok);
  CHECK(max_ok);

  // mod 30's row on screen: its play time (1:02:03) and word (7) from its block, as the row text formats them
  const u32 row30 = 11 + 48 - 30;
  w.log.clear();
  Run(w, &sub_824132B0, kObj, row30);
  bool saw_time = false, saw_word = false;
  for (const auto& l : w.log) {
    saw_time = saw_time || l == "sprintf S1,2,3";
    saw_word = saw_word || l == "sprintf S7,0,0" || l.rfind("sprintf S7,", 0) == 0;
  }
  CHECK(saw_time);
  CHECK(saw_word);
  CHECK(ArtMatchesWindow(w));

  // every row picked and committed, one after the other, in one session: no character is refused, dropped or renumbered;
  // a mod character's colour comes from its own rows and goes back there, and nothing else of the save model is touched
  for (u32 row = 0; row < 40; ++row) {
    const u32 number = row < 11 ? 0 : 48 - (row - 11);
    const u32 id = number ? RunOf(number) : row + 1;
    std::vector<u8> before(w.m.base() + kModel, w.m.base() + kModel + 0x4000);
    const u32 colour_at = number ? BlockOf(number) + ch::kRowFieldAt[ch::kRowColour].block_off : kModel + 0x32C8 + id;
    const u8 colour = w.m.R8(colour_at);
    Open(w, row);
    Frame(w, kPort, 13);
    EXPECT(w.m.R32(kObj + 328) == colour, "row %u: colour %u, want %u", row, w.m.R32(kObj + 328), colour);
    PickRow(w, row, id, "forty");
    EXPECT(w.m.R8(colour_at) == colour, "row %u: colour %u written, want %u", row, w.m.R8(colour_at), colour);
    before[0x32C8] = w.m.R8(kModel + 0x32C8);
    EXPECT(!std::memcmp(before.data(), w.m.base() + kModel, before.size()), "row %u: another byte of the save model changed",
           row);
  }
  CHECK(g_notices == 0);
  CHECK(ch::Global().All().size() == kMods);

  // a row whose character has no record (never expected): refused with a notice, no state change
  const u32 last = 48;  // (the last run id: the table's last record)
  const u32 end = w.m.R32(kTable + ch::kEnd);
  Open(w, 11 + 48 - last);
  w.m.W32(kTable + ch::kEnd, end - ch::kRecBytes);
  Frame(w, kPort, 13);
  CHECK(g_notices == 1);
  CHECK(w.m.R32(kObj + 348) == 0);
  w.m.W32(kTable + ch::kEnd, end);
  PickRow(w, 11 + 48 - last, RunOf(last), "after a refusal");

  // the dtor: every texture loaded is released, every model deleted, the block freed
  Run(w, kPort.dtor, kObj);
  int tex = 0, rel = 0, models = 0, dels = 0;
  for (const auto& l : w.log) {
    tex += l.rfind("texture ", 0) == 0;
    rel += l.rfind("texture-release", 0) == 0;
  }
  (void)models;
  (void)dels;
  CHECK(g_guest_allocs > 0 && g_guest_frees == g_guest_allocs);
  CHECK(cs::Find(kObj) == nullptr);
  (void)tex;
  (void)rel;
}

// Every texture loaded during a whole 40-row session is released by its end; models made are deleted.
void TestFortyBalance() {
  cs::DropAll();
  World w;
  g_art_with.clear();
  SetupMods(w, kMods, 1);
  Run(w, kPort.init, kObj, kArg);
  for (int i = 0; i < 60; ++i) Frame(w, kPort, i < 40 ? 2 : 10);
  Run(w, kPort.dtor, kObj);
  int tex = 0, rel = 0, models = 0, dels = 0;
  for (const auto& l : w.log) {
    tex += l.rfind("texture data", 0) == 0;
    rel += l.rfind("texture-release", 0) == 0;
    models += l.rfind("model ", 0) == 0;  // (the rows' and the three fixed objects', deleted by the dtor too)
    dels += l.rfind("delete", 0) == 0;
  }
  CHECK(tex > 9 && tex == rel);
  CHECK(models > 9 && models == dels);
}

// 300 mod characters: the saved one's row at the start, positions past a byte at the commit.
void TestThreeHundred() {
  cs::DropAll();
  World w;
  g_art_with.clear();
  g_notices = 0;
  SetupMods(w, 300, 0, 319);
  Run(w, kPort.init, kObj, kArg);
  const cs::Session* s = cs::Find(kObj);
  CHECK(s && !s->identity && s->rows.size() == 311 && w.m.R32(kObj + cs::kObjCount) == 311);
  if (!s || s->rows.size() != 311) return;
  CHECK(Cursor(w) == 11);  // (number 319: the first name)
  for (u32 number : {319u, 280u, 100u, 20u}) PickRow(w, 11 + 319 - number, RunOf(number), "three hundred");
  PickRow(w, 11 + 319 - 319, RunOf(319), "three hundred");
  CHECK(ch::CurrentPosition(w.m.base()) == 311 && w.m.R8(ch::kGameData + ch::kCurPosition) == ch::kNarrowPosition);
  PickRow(w, 0, 1, "three hundred, official");
  CHECK(w.m.R8(ch::kGameData + ch::kCurPosition) == 0);
  CHECK(g_notices == 0);
  Run(w, kPort.dtor, kObj);
}

// No guest memory for the view: the official characters as stock lists them, the saved mod character on the last row.
void TestNoHeap() {
  cs::DropAll();
  World w;
  g_art_with.clear();
  SetupMods(w, kMods, 0, 30);
  g_no_guest = true;
  Run(w, kPort.init, kObj, kArg);
  const cs::Session* s = cs::Find(kObj);
  CHECK(s && s->identity && !s->block && s->rows.size() == 11 && w.m.R32(kObj + cs::kObjCount) == 11);
  CHECK(Cursor(w) == 10);
  for (int i = 0; i < 13; ++i) Frame(w, kPort, 2);
  PickRow(w, 6, 7, "no heap");
  Run(w, kPort.dtor, kObj);
  g_no_guest = false;
  CHECK(cs::Find(kObj) == nullptr);
}

// A guest in an online room picks a mod character (B-fork-guest-pick-no-answer): the page sends the pick (type 5
// sub-op 2) and waits for the host's answer in lobby +233 / +234 (8247CB18's sub-op 3). Until it comes the page reads no
// button.
constexpr u32 kLobby = kObj + 0x2000;
int Sends(const World& w) {
  int n = 0;
  for (const auto& l : w.log) n += l.rfind("sub_82441518", 0) == 0;
  return n;
}
void TestGuestPick() {
  cs::DropAll();
  World w;
  g_art_with.clear();
  g_notices = 0;
  SetupMods(w, kMods, 1);
  Run(w, kPort.init, kObj, kArg);
  w.m.W8(ch::kGameData + 4038, 0);  // online
  w.m.W32(ch::kGameData + 19228, kLobby);
  g_guest = true;
  g_ms = 100000;
  auto pick = [&](u32 row) {
    Open(w, row);
    w.m.W8(kLobby + 233, 1);  // (an earlier answer: the pick clears it)
    w.m.W8(kLobby + 234, 1);
    Frame(w, kPort, 13);
    Frame(w, kPort, 13);
    EXPECT(w.m.R32(kObj + 348) == 2 && !w.m.R8(kLobby + 233) && !w.m.R8(kLobby + 234), "row %u: state %u after the pick",
           row, w.m.R32(kObj + 348));
  };
  auto answer = [&](u32 result) {
    w.m.W8(kLobby + 234, u8(result));
    w.m.W8(kLobby + 233, 1);
    Frame(w, kPort, -1);
  };
  // the pick carries the look the picker stands on after the game's 10 bytes (chars/looks_net.h)
  for (u32 n : {0u, 77u}) {
    ch::looks::SetPending(n ? U(n) : Uuid{});
    PPCContext c = NewContext(kStack + kStackSize - 0x100);
    c.r3.u64 = kObj;
    c.r24.u64 = 24, c.r25.u64 = 25, c.r30.u64 = 30, c.r31.u64 = 31;
    g_w = &w;
    sub_824135C0(c, w.m.base());
    const Uuid want = n ? U(n) : Uuid{};
    CHECK(g_message.size() == 26 && g_message[0] == 0 && g_message[1] == 2 &&
          std::memcmp(g_message.data() + 10, want.b, 16) == 0);
    CHECK(c.r24.u64 == 24 && c.r25.u64 == 25 && c.r30.u64 == 30 && c.r31.u64 == 31);  // (the saved registers are whole)
  }
  ch::looks::SetPending(Uuid{});
  // no answer: ten seconds of A, B and the directions do nothing; the pick goes out again every second
  pick(15);
  const int sent = Sends(w);
  for (int i = 0; i < 600; ++i) {
    g_ms += 17;
    const int btn[] = {14, 13, 16, 1, 2, 3, 4};
    Frame(w, kPort, btn[i % 7]);
  }
  CHECK(w.m.R32(kObj + 348) == 2 && Cursor(w) == 15);
  CHECK(Sends(w) - sent >= 9 && Sends(w) - sent <= 10);
  // the game's answers: 0 taken (the commit), 1 refused (its window about the colour)
  answer(0);
  CHECK(w.m.R32(kObj + 348) == 4);
  pick(15);
  answer(1);
  CHECK(w.m.R32(kObj + 348) == 3);
  CHECK(g_notices == 0);
  // the host hasn't got the character (2): back in the list at once with a notice, every time; the cursor moves and
  // another character can be picked
  for (int n = 1; n <= 2; ++n) {
    pick(15);
    const size_t logged = w.log.size();
    answer(2);
    CHECK(w.m.R32(kObj + 348) == 0 && Cursor(w) == 15 && g_notices == n);
    for (size_t i = logged; i < w.log.size(); ++i) CHECK(w.log[i].rfind("823DDBA0", 0) != 0);  // (not the game's window)
    CHECK(cs::Notice().text.rfind("The host hasn't got ", 0) == 0);
  }
  Frame(w, kPort, 2);
  CHECK(Cursor(w) != 15 && w.m.R32(kObj + 348) == 0);
  pick(3);
  answer(0);
  CHECK(w.m.R32(kObj + 348) == 4 && g_notices == 2);
  g_guest = false;
  Run(w, kPort.dtor, kObj);
}

// ---- the color picker with looks (ports/looks_picker_game.cpp) ----

namespace pick = hod::chars::looks::picker;

void InstallLooks(const Uuid& character, u32 n) {
  std::vector<ch::looks::Look> all;
  for (u32 i = 0; i < n; ++i) {
    ch::looks::Look l;
    l.uuid = U(1000 + i);
    l.character = character;
    l.name = "Look " + std::to_string(i);
    l.base = u8(i % 8);
    l.body = "l/" + std::to_string(i) + ".opd";
    all.push_back(l);
  }
  std::vector<std::string> log;
  ch::looks::Publish(std::make_shared<const ch::looks::List>(std::move(all), &log));
  CHECK(log.empty());
}

size_t Count(const World& w, const std::string& what, size_t from = 0) {
  size_t n = 0;
  for (size_t i = from; i < w.log.size(); ++i) n += w.log[i].rfind(what, 0) == 0;
  return n;
}

// The picker's draw as the page shows it (the tick's fade isn't simulated). Returns where its calls start in the log.
size_t DrawPicker(World& w) {
  w.m.W8(kObj + 334, 1);
  w.m.W32(kObj + 304, kRes + 0x10);
  w.m.W32(kObj + 308, kRes + 0x20);
  const size_t at = w.log.size();
  Run(w, kPort.draw2, kObj);
  return at;
}

void TestLooks(u32 looks) {
  cs::DropAll();
  SourcesMods();
  ch::looks::ClearChoices();
  g_looks_missing = false;
  World w;
  Setup(w, Stock(), 1);
  g_w = &w;
  const Uuid soma = ids::OfficialUuid(ids::Kind::Character, 1);
  InstallLooks(soma, looks);
  Run(w, kPort.init, kObj, kArg);
  const u32 arrows = Alloc(16);  // the list's up and down arrows
  w.m.W32(kObj + 288, arrows);
  for (u32 k = 0; k < 2; ++k) {
    const u32 holder = Alloc(4), rec = Alloc(36);
    w.m.W32(arrows + 4 * k, holder);
    w.m.W32(holder, rec);
    g_arrows[k] = Alloc(188);
    w.m.W32(rec + 28, g_arrows[k]);
    w.m.W32(g_arrows[k] + 120, 3);  // (as the game's constructor leaves it)
    w.m.W32(g_arrows[k] + 96, std::bit_cast<u32>(0.25f));
  }
  g_look_sprites.clear();
  const u32 count = 8 + looks + 1, custom = count - 1;  // (Custom last, without a body or a name here)
  g_arrow_y[0] = pick::Place(count).UpY(), g_arrow_y[1] = pick::Place(count).DownY();
  u32 at = 3, first = 0, opened = 3;  // (the saved color: Setup)
  auto look = [&](u32 e) { return e < 8 || e == custom ? Uuid{} : U(1000 + e - 8); };
  auto base_of = [&](u32 e) { return e < 8 ? e : (e - 8) % 8; };
  auto picks = [&](u32 e) { return e == custom ? opened : e; };  // (Custom stands for the entry the picker opened on)
  auto alive = [&] { return g_look_sprites.size(); };
  bool ok = true;
  auto same = [&](const char* what) {
    const pick::View v = pick::Current();
    const bool good = w.m.R32(kObj + 328) == base_of(picks(at)) && ch::looks::Pending() == look(picks(at)) && v.open &&
                      v.index == at && v.entries.size() == count && v.entries[at] == look(at);
    if (!good && ok) EXPECT(false, "%u looks, %s: entry %u, want %u; color %u, want %u", looks, what, v.index, at,
                            w.m.R32(kObj + 328), base_of(at));
    ok = ok && good;
  };
  Open(w, 0);
  Frame(w, kPort, 13);
  CHECK(w.m.R32(kObj + 348) == 1);
  same("open");
  // the steps, with the sprites made and the draw's calls each time
  std::vector<int> presses;
  for (u32 i = 0; i < std::min(count + 3, 80u); ++i) presses.push_back(4);
  for (int i = 0; i < 90; ++i) presses.push_back(3);
  for (int i = 0; i < 70; ++i) presses.push_back(2);
  for (int i = 0; i < 70; ++i) presses.push_back(1);
  for (int i = 0; i < 200; ++i) presses.push_back(1 + (i * 7 + i / 5) % 4);
  for (int p : presses) {
    const size_t from = w.log.size();
    Frame(w, kPort, p);
    const u32 to = pick::Step(count, at, pick::Dir(p), true);
    EXPECT(Count(w, "sound 00000002", from) == (to != at), "the sound of press %d", p);
    at = to;
    first = pick::Scroll(count, at, first);
    same("a step");
    const pick::Span kept = pick::Kept(count, first), shown = pick::Shown(count, first);
    const u32 want = kept.hi - std::max(std::min(kept.lo, kept.hi), 8u) - u32(kept.Has(custom));
    EXPECT(alive() == want, "%u looks, entry %u: %zu sprites, want %u", looks, at, alive(), want);
    const size_t d = DrawPicker(w);
    // a body per entry in view (Custom: none) and the cursor
    EXPECT(Count(w, "sub_823D2648", d) == shown.hi - shown.lo + 1 - u32(shown.Has(custom)), "%u looks, entry %u: %zu frames",
           looks, at, Count(w, "sub_823D2648", d));
    const pick::Layout l = pick::Place(count);
    const size_t up = l.scrolls && first > 0, down = l.scrolls && first + l.rows < pick::Rows(count);
    EXPECT(Count(w, "arrow up", d) == up && Count(w, "arrow down", d) == down, "the up and down arrows");
    EXPECT(Count(w, "sub_823D31C8", d) == size_t(at > 0) + size_t(at + 1 < count) + up + down, "the side arrows");
    EXPECT(Count(w, "sub_823DAD28", d) == 0, "nothing in the menus' layers");
    for (u32 a : g_arrows)
      EXPECT(w.m.R32(a + 120) == 3 && std::bit_cast<float>(w.m.R32(a + 96)) == 0.25f, "an arrow's sprite is left as it was");
    EXPECT(Count(w, "label 0 (game)", d) == 1 && Count(w, "label 0 '", d) == size_t(at >= 8 && at != custom), "the texts");
    EXPECT(Count(w, "sub_8223DB80", d) == 0 && Count(w, "sub_823DA4F8", d) == pick::Panel(l.extra).size(), "the panel");
  }
  // B: nothing is picked, every sprite is freed
  at = count - 1;
  auto to_entry = [&](u32 e) {
    for (u32 guard = 0; guard < 2000 && pick::Current().index != e; ++guard) Frame(w, kPort, 4);
    CHECK(pick::Current().index == e);
  };
  to_entry(count - 1);
  Frame(w, kPort, 14);
  CHECK(w.m.R32(kObj + 348) == 0 && alive() == 0 && !pick::Current().open && ch::looks::Pending().IsNil());
  CHECK(!ch::looks::HasChoices() && w.m.R8(kModel + 0x32C8 + 1) == 3);
  // A on a look: the base color in the game's fields, the look beside them; the picked one is animated
  auto commit = [&](u32 e) {
    Open(w, 0);
    Frame(w, kPort, 13);
    to_entry(e);
    Frame(w, kPort, 13);
    Frame(w, kPort, -1);
    CHECK(w.m.R32(kObj + 348) == 5);
    // the row in view first: from the opening entry step by step, as to_entry goes
    u32 top = pick::Scroll(count, opened, 0);
    for (u32 a = opened; a != e;) a = pick::Step(count, a, pick::Dir(4), true), top = pick::Scroll(count, a, top);
    const pick::Layout l = pick::Place(count);
    const size_t up = l.scrolls && top > 0, down = l.scrolls && top + l.rows < pick::Rows(count);
    const size_t d = DrawPicker(w);
    EXPECT(Count(w, "sub_823D31C8", d) == 1 + size_t(e > 0) + size_t(e + 1 < count) + up + down, "the pressed animation");
    EXPECT(Count(w, "arrow up", d) == up && Count(w, "arrow down", d) == down, "the arrows beside the pressed animation");
    opened = e;
    for (int i = 0; i < 100 && w.m.R32(kObj + 348); ++i) Frame(w, kPort, -1);
    CHECK(w.m.R32(kObj + 348) == 0 && alive() == 0);
    CHECK(w.m.R8(ch::kGameData + 4034) == base_of(e) && w.m.R8(kModel + 0x32C8 + 1) == base_of(e));
    CHECK(ch::looks::Chosen(soma, u8(base_of(e))) == look(e));
  };
  commit(count - 2);
  // the picker opens on it
  Open(w, 0);
  Frame(w, kPort, 13);
  at = count - 2;
  same("open on a look");
  // A on Custom opens the editor (no page yet: nothing happens, the picker stays); Custom stands for the look worn
  to_entry(custom);
  at = custom;
  same("Custom");
  Frame(w, kPort, 13);
  CHECK(w.m.R32(kObj + 348) == 1);
  same("A on Custom");
  Frame(w, kPort, 14);
  CHECK(ch::looks::Chosen(soma, u8(base_of(count - 2))) == look(count - 2));  // (B leaves it)
  commit(8);
  commit(5);
  CHECK(!ch::looks::HasChoices());
  // looks whose files can't be had: no sprite, no crash, still to be picked
  g_looks_missing = true;
  Open(w, 0);
  Frame(w, kPort, 13);
  Frame(w, kPort, 2);
  CHECK(alive() == 0);
  DrawPicker(w);
  g_looks_missing = false;
  Frame(w, kPort, 14);
  // the page goes while the picker is open
  Open(w, 0);
  Frame(w, kPort, 13);
  Frame(w, kPort, 2);
  CHECK(alive() > 0);
  Run(w, kPort.dtor, kObj);
  CHECK(alive() == 0 && !pick::Current().open);
  ch::looks::Publish(nullptr);
  ch::looks::ClearChoices();
  g_arrows[0] = g_arrows[1] = 0;
}

// Saved custom palettes in the picker (OPENHOD_CUSTOM_PALETTES.md section 2): after the looks, Custom last; A keeps the
// palette's own UUID while the lobby gets its content; X, Y and A on Custom go to the page; an edit or deletion of the one
// worn is worn at once and told to the lobby (colors, then 5/0), others are not; no "taken" rule.
std::vector<pick::Request> g_requests;
std::vector<Uuid> g_worn_sent;

ch::palette::Palette Pal(u32 id, const Uuid& who, u8 base, u8 red) {
  ch::palette::Palette p;
  p.uuid = U(2000 + id), p.character = who, p.base = base, p.name = "Pal " + std::to_string(id);
  for (u8 c = 1; c < 16; ++c) p.colors[{u8(0), c}] = {red, c, 7};
  return p;
}

void TestPalettes() {
  namespace pal = ch::palette;
  cs::DropAll();
  ch::looks::ClearChoices();
  g_looks_missing = false;
  World w;
  Setup(w, Stock(), 1);
  g_w = &w;
  const Uuid soma = ids::OfficialUuid(ids::Kind::Character, 1), alucard = ids::OfficialUuid(ids::Kind::Character, 2);
  ch::looks::g_local_character = soma;
  InstallLooks(soma, 2);
  pal::Arm(ch::looks::Installed());
  pal::Change([](pal::Set& s) { s.store.Clear(); });
  const pal::Palette p1 = Pal(1, soma, 2, 10), p2 = Pal(2, soma, 2, 10), p3 = Pal(3, soma, 5, 30);
  CHECK(pal::Save(p1) && pal::Save(p2) && pal::Save(p3) && pal::Save(Pal(4, alucard, 1, 1)));
  CHECK(p1.Content() == p2.Content());  // (equal palettes: one look)
  Run(w, kPort.init, kObj, kArg);
  g_look_sprites.clear();
  auto to_entry = [&](u32 e) {
    for (u32 guard = 0; guard < 100 && pick::Current().index != e; ++guard) Frame(w, kPort, 4);
    CHECK(pick::Current().index == e);
  };
  Open(w, 0);
  Frame(w, kPort, 13);
  pick::View v = pick::Current();
  CHECK(v.open && v.index == 3 && v.entries.size() == 8 + 2 + 3 + 1);
  CHECK(v.entries[8] == U(1000) && v.entries[10] == p1.Content() && v.entries[11] == p1.Content() &&
        v.entries[12] == p3.Content() && v.entries[13].IsNil());
  // the second of two equal palettes: its own name, its base color; the lobby is asked for its content
  to_entry(11);
  CHECK(w.m.R32(kObj + 328) == 2 && ch::looks::Pending() == p1.Content());
  CHECK(g_look_sprites.size() == 5);  // (2 looks, 3 palettes: Custom has no body)
  size_t d = DrawPicker(w);
  CHECK(Count(w, "label 0 'Pal 2'", d) == 1);
  // A: the save keeps its own UUID, so it opens there again (not on its twin)
  Frame(w, kPort, 13);
  for (int i = 0; i < 100 && w.m.R32(kObj + 348); ++i) Frame(w, kPort, -1);
  CHECK(w.m.R8(ch::kGameData + 4034) == 2 && ch::looks::Chosen(soma, 2) == p2.uuid && g_look_sprites.empty());
  CHECK(ch::looks::Local(soma, 2) && ch::looks::Local(soma, 2)->uuid == p1.Content());
  Open(w, 0);
  Frame(w, kPort, 13);
  CHECK(pick::Current().index == 11 && w.m.R32(kObj + 328) == 2);
  // the page's hooks: X on a color or a look starts a new palette from it, X on a saved one edits it, Y deletes it, A on
  // Custom starts one from the entry worn; Y elsewhere does nothing. None of them is the game's.
  g_requests.clear();
  pick::SetOpener([](PPCContext&, uint8_t*, uint32_t, const pick::Request& r) { g_requests.push_back(r); });
  to_entry(3);
  Frame(w, kPort, 15);
  Frame(w, kPort, 16);
  to_entry(9);
  Frame(w, kPort, 15);
  to_entry(12);
  Frame(w, kPort, 15);
  Frame(w, kPort, 16);
  to_entry(13);
  CHECK(w.m.R32(kObj + 328) == 2 && ch::looks::Pending() == p1.Content());  // (Custom: what the entry worn picks)
  Frame(w, kPort, 13);
  CHECK(w.m.R32(kObj + 348) == 1 && pick::Current().index == 13);
  CHECK(g_requests.size() == 5);
  if (g_requests.size() == 5) {
    const auto& r = g_requests;
    CHECK(r[0].act == pick::Act::kNew && r[0].from.kind == pick::Kind::kColor && r[0].from.base == 3 && r[0].character == soma);
    CHECK(r[1].act == pick::Act::kNew && r[1].from.kind == pick::Kind::kLook && r[1].from.look == U(1001));
    CHECK(r[2].act == pick::Act::kEdit && r[2].from.palette == p3.uuid && r[2].from.base == 5);
    CHECK(r[3].act == pick::Act::kDelete && r[3].from.palette == p3.uuid);
    CHECK(r[4].act == pick::Act::kNew && r[4].from.palette == p2.uuid);
  }
  // in a lobby: the member panel opens on START and Y as before, but not when the button is the page's or the picker's
  {
    const u32 holder = Alloc(4), panel = Alloc(64);
    w.m.W32(holder, panel);
    w.m.W32(0x8291D950, holder);
    static bool page_open;
    static u32 page_updates;
    page_open = false, page_updates = 0;
    pick::PageHooks h;
    h.open = [](u32 obj) { return obj == kObj && page_open; };
    h.update = [](PPCContext&, uint8_t*, u32) { return page_updates += page_open, page_open; };
    pick::SetPage(h);
    const auto list = [&] { return w.m.R32(panel + 36); };
    const auto asked = [&](int btn) {
      const size_t at = w.log.size();
      Frame(w, kPort, btn);
      return Count(w, "sub_82400CF0", at);
    };
    // the hints drawn over the member cards (bit 0 "Gamer Card": never, no_live_card.cpp; bit 1 "Kick"), with the page's two
    // bytes given
    const auto hints = [&](u8 cards = 1, u8 kick = 1) {
      w.m.W8(panel + 52, cards), w.m.W8(panel + 53, kick);
      PPCContext c = NewContext(kStack + kStackSize - 0x100);
      c.r3.u64 = panel;
      g_hints = -1;
      sub_82400988(c, w.m.base());
      CHECK(w.m.R8(panel + 52) == 0 && w.m.R8(panel + 53) == kick);  // (the kick list's byte stays the page's)
      return g_hints;
    };
    g_requests.clear();
    to_entry(12);  // a saved palette: Y deletes it, START is the panel's
    CHECK(hints() == 0 && hints(1, 0) == 0 && hints(0, 1) == 0);
    CHECK(asked(16) == 0 && list() == 0 && g_requests.size() == 1 && g_requests[0].act == pick::Act::kDelete);
    CHECK(asked(5) == 1 && list() == 1 && g_requests.size() == 1);
    CHECK(asked(16) == 1 && list() == 1 && g_requests.size() == 1);  // (open: every button is the panel's)
    CHECK(hints() == 2);
    CHECK(asked(14) == 1 && list() == 0 && w.m.R32(kObj + 348) == 1);
    to_entry(3);  // a color: Y is the panel's (the kick list)
    CHECK(asked(16) == 1 && list() == 2 && g_requests.size() == 1);
    asked(14);
    CHECK(hints() == 2 && hints(0, 0) == 0);
    page_open = true;
    CHECK(hints() == 0);  // (the page has both buttons, and draws over the cards)
    for (int btn : {5, 16, 13, 15, -1}) CHECK(asked(btn) == 0 && list() == 0);
    CHECK(page_updates == 5 && g_requests.size() == 1);
    w.m.W32(panel + 36, 1);  // (a panel that is open all the same stays the panel's, and can be closed)
    CHECK(asked(14) == 1 && list() == 0 && page_updates == 5);
    page_open = false;
    CHECK(asked(-1) == 1 && asked(5) == 1 && list() == 1);
    asked(14);
    Frame(w, kPort, 14);  // out of the picker: the list of characters, the panel as in the game
    CHECK(w.m.R32(kObj + 348) == 0 && asked(16) == 1 && list() == 2);
    asked(14);
    CHECK(hints() == 2);
    pick::SetPage({});
    w.m.W32(0x8291D950, 0);
    Frame(w, kPort, 13);  // back in the picker
    CHECK(pick::Active(kObj));
  }
  pick::SetOpener(nullptr);
  to_entry(11);

  // in a session
  w.m.W8(ch::kGameData + 4038, 0);
  w.m.W32(ch::kGameData + 19228, kLobby);
  g_worn_sent.clear();
  pick::SetWornSender([](PPCContext&, uint8_t*, const Uuid& l) { g_worn_sent.push_back(l); });
  // (the page's call: how many member records it sent)
  auto page = [&](const std::function<bool(PPCContext&)>& fn, bool want = true) {
    const size_t at = w.log.size();
    PPCContext c = NewContext(kStack + kStackSize - 0x100);
    CHECK(fn(c) == want);
    return Count(w, "sub_8247D6C8", at);
  };
  // the palette worn edited: worn at once with its new colors and told, colors first; a new base is refused
  pal::Palette e2 = Pal(2, soma, 6, 99);
  CHECK(page([&](PPCContext& c) { return pick::Save(c, w.m.base(), kObj, e2); }) == 1);
  e2.base = 2;
  CHECK(g_worn_sent.size() == 1 && g_worn_sent[0] == e2.Content() && e2.Content() != p1.Content());
  CHECK(ch::looks::Chosen(soma, 2) == p2.uuid && ch::looks::Local(soma, 2)->uuid == e2.Content());
  v = pick::Current();
  CHECK(v.index == 11 && v.entries[11] == e2.Content() && v.entries[10] == p1.Content() && v.entries.size() == 14);
  CHECK(w.m.R32(kObj + 328) == 2 && ch::looks::Pending() == e2.Content());
  // others edited (its old twin among them) and a new one: nobody is told; the cursor goes to the palette
  CHECK(page([&](PPCContext& c) { return pick::Save(c, w.m.base(), kObj, Pal(1, soma, 2, 50)); }) == 0);
  CHECK(pick::Current().index == 10);
  CHECK(page([&](PPCContext& c) { return pick::Save(c, w.m.base(), kObj, Pal(3, soma, 5, 40)); }) == 0);
  CHECK(page([&](PPCContext& c) { return pick::Save(c, w.m.base(), kObj, Pal(5, soma, 4, 1)); }) == 0);
  v = pick::Current();
  CHECK(v.index == 13 && v.entries.size() == 15 && v.entries[13] == Pal(5, soma, 4, 1).Content() && v.entries[14].IsNil());
  CHECK(w.m.R32(kObj + 328) == 4 && g_worn_sent.size() == 1);
  CHECK(page([&](PPCContext& c) { return pick::Save(c, w.m.base(), kObj, Pal(6, soma, 9, 1)); }, false) == 0);  // (base 9)
  // the palette worn deleted: its choice goes, its base color is worn, the lobby is told; the cursor on that color
  CHECK(page([&](PPCContext& c) { return pick::Delete(c, w.m.base(), kObj, p2.uuid); }) == 1);
  CHECK(g_worn_sent.size() == 2 && g_worn_sent[1].IsNil() && ch::looks::Chosen(soma, 2).IsNil() && !ch::looks::Local(soma, 2));
  v = pick::Current();
  CHECK(v.index == 2 && v.entries.size() == 14 && w.m.R32(kObj + 328) == 2 && ch::looks::Pending().IsNil());
  CHECK(page([&](PPCContext& c) { return pick::Delete(c, w.m.base(), kObj, p2.uuid); }, false) == 0);
  // no "taken" rule for custom palettes, not even equal ones; mod looks keep theirs
  ch::looks::LobbyOver();
  const u32 rec = Alloc(4);
  w.m.W8(rec, 5);
  w.m.W8(rec + 2, 2);
  ch::looks::SetMember(5, e2.Content());
  ch::looks::SetPending(e2.Content());
  CHECK(ch::looks::PickColor(w.m.base(), rec, 1, 2) == ~2u);
  ch::looks::SetMember(5, U(1000));
  ch::looks::SetPending(U(1000));
  CHECK(ch::looks::PickColor(w.m.base(), rec, 1, 2) == 2u);
  ch::looks::LobbyOver();
  // without a session nothing is sent
  w.m.W8(ch::kGameData + 4038, 1);
  ch::looks::Choose(soma, p1.uuid, 2);
  CHECK(ch::looks::Local(soma, 2));
  CHECK(page([&](PPCContext& c) { return pick::Delete(c, w.m.base(), kObj, p1.uuid); }) == 0);
  CHECK(g_worn_sent.size() == 2 && ch::looks::Chosen(soma, 2).IsNil());
  // the page closed: a save still changes the set, the picker is left alone
  Frame(w, kPort, 14);
  CHECK(!pick::Active(kObj) && !pick::Current().open);
  CHECK(page([&](PPCContext& c) { return pick::Save(c, w.m.base(), kObj, Pal(7, soma, 0, 1)); }) == 0);
  CHECK(!pick::Current().open);
  pick::SetWornSender(nullptr);
  Run(w, kPort.dtor, kObj);
  pal::Change([](pal::Set& s) { s.store.Clear(); });
  ch::looks::Publish(nullptr);
  ch::looks::ClearChoices();
  ch::looks::g_local_character = {};
}

// Online: a refused pick chooses nothing; after the "in use" window the picker stands where it was.
void TestLooksRefused() {
  cs::DropAll();
  ch::looks::ClearChoices();
  World w;
  g_art_with.clear();
  SetupMods(w, kMods, 1);
  g_w = &w;
  const Uuid mod = U(48);  // (row 11)
  InstallLooks(mod, 12);
  Run(w, kPort.init, kObj, kArg);
  w.m.W8(ch::kGameData + 4038, 0);
  w.m.W32(ch::kGameData + 19228, kLobby);
  g_guest = true;
  g_ms = 100000;
  auto answer = [&](u32 result) {
    w.m.W8(kLobby + 234, u8(result));
    w.m.W8(kLobby + 233, 1);
    Frame(w, kPort, -1);
  };
  const auto pending_sent = [&](const Uuid& u) { return g_message.size() == 26 && !std::memcmp(&g_message[10], u.b, 16); };
  for (u32 refusal : {1u, 2u}) {
    Open(w, 11);
    Frame(w, kPort, 13);
    Frame(w, kPort, 2);
    const u32 e = pick::Current().index;
    CHECK(e >= 8);
    Frame(w, kPort, 13);
    CHECK(w.m.R32(kObj + 348) == 2 && pending_sent(U(1000 + e - 8)));
    answer(refusal);
    CHECK(w.m.R32(kObj + 348) == (refusal == 1 ? 3 : 0) && !ch::looks::HasChoices());
    if (refusal == 1) {
      Frame(w, kPort, -1);  // (the window closes: the fake answers at once)
      CHECK(w.m.R32(kObj + 348) == 1 && pick::Current().index == e && ch::looks::Pending() == U(1000 + e - 8));
      Frame(w, kPort, 14);
    }
    CHECK(w.m.R32(kObj + 348) == 0 && !pick::Current().open && !ch::looks::HasChoices());
  }
  // a row without looks: the same picker, its 8 colors and Custom
  Open(w, 3);
  Frame(w, kPort, 13);
  CHECK(pick::Current().open && pick::Active(kObj) && pick::Current().entries.size() == 9);
  Frame(w, kPort, 14);
  g_guest = false;
  Run(w, kPort.dtor, kObj);
  ch::looks::Publish(nullptr);
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = &Resolve;
  std::printf("-- %s\n", "TestOrder");
  TestOrder();
  std::printf("-- %s\n", "TestParseOrder");
  TestParseOrder();
  std::printf("-- %s\n", "TestArtPath");
  TestArtPath();
  std::printf("-- %s\n", "TestRecordArt");
  TestRecordArt();
  std::printf("-- %s\n", "TestResident");
  TestResident();
  std::printf("-- %s\n", "TestStock");
  TestStock(4);
  TestStock(16);  // (the saved character not listed: the last row, as stock)
  std::printf("-- %s\n", "TestStock");
  TestStock(1);
  std::printf("-- %s\n", "TestForty");
  TestForty();
  std::printf("-- %s\n", "TestFortyBalance");
  TestFortyBalance();
  std::printf("-- %s\n", "TestThreeHundred");
  TestThreeHundred();
  std::printf("-- %s\n", "TestGuestPick");
  TestGuestPick();
  std::printf("-- %s\n", "TestLooks");
  for (u32 n : {1u, 8u, 9u, 40u, 57u, 500u}) TestLooks(n);  // (57: 65 entries, looks_solo L3)
  std::printf("-- %s\n", "TestLooksRefused");
  TestLooksRefused();
  std::printf("-- %s\n", "TestPalettes");
  TestPalettes();
  std::printf("-- %s\n", "TestNoHeap");
  TestNoHeap();
  if (g_fail) {
    std::printf("test_char_select: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_char_select: all passed\n");
  return 0;
}
