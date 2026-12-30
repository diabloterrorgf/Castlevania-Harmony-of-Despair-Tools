// OpenHoD: a script enemy's life, driven by the game's own code (gen/scriptenemy_game.inc: a DLC enemy's stand-in, its
// constructor, set-up, activation, frame, hit, death, reset, boxes and end) on OpenHoD's body (scriptenemy/body.cpp), with
// the constructor's copy-port (ports/standin_make.cpp). What those functions call is a fake here: the heap, strings, a
// sprite object, the map's probes, the box list, the kill.
//
// 1. An enemy with a module: the port and the original make the same calls and leave the same memory.
// 2. A script enemy: made by its record's UUID, its picture asked for from its package, its box where its picture says,
//    it moves as its brain says, is hurt, dies once, starts over, and leaves nothing behind.
// 3. Two kinds side by side; an enemy nobody has a script for; a brain that kills; no memory; no thunks.
// 5. Copies of DLC enemies on the official module (scriptenemy/dlccopy.h) beside an official one, by the same constructor.
// 4. The file: what is refused and why (scriptenemy/kinds.h).
#include "gen_harness.h"

#include <algorithm>
#include <bit>
#include <map>
#include <set>
#include <string>

#include "../ids/registry.h"
#include "../scriptenemy/body.h"
#define HOD_FORK_HOST 1
#include "../behaviour/proxy/enemyai/hodai_exe.h"
#include "../behaviour/proxy/enemyai/hodai_sound.h"
#include "../scriptenemy/dlccopy.h"
#include "../scriptenemy/kinds.h"
#include "../scriptenemy/standins.h"
#include "../behaviour/proxy/enemyai/hodai_dlc.h"
#include "../../online/game/dlckinds.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace se = hod::scriptenemy;

namespace {

constexpr u32 kHeap = 0x40000000, kHeapBytes = 0x1000000, kText = 0x42000000, kStack = 0x70000000;
constexpr u32 kThunk = 0x8C000000, kSpriteVt = 0x8D000000, kSpriteFn = 0x8D010000, kModuleFn = 0x8E000000, kFactory = 0x8E100000;
constexpr u32 kCopyThunk = 0x8C100000;
constexpr u32 kStandinBytes = 62464, kObjectAt = 62424, kStrings = 0x43000000;
constexpr u32 kSoundEntry = 0x821091C0 + 2 * 0x80;   // (the game's sound table, entry 2)
constexpr u32 kMap = 0x8291D918;   // the stage's map (0: none, and nothing asks it)

struct Call {
  std::string fn;
  u32 a = 0, b = 0, c = 0, d = 0;
  std::string text;
  bool operator==(const Call&) const = default;
};

struct World {
  GuestMem m;
  std::vector<Call> log;
  std::vector<PPCContext> saved;
  std::map<u32, u32> live;     // block -> size
  std::map<std::string, u32> answer;
  std::set<u32> freed;
  u32 next = kHeap, strings = kStrings, text = kText;
  u32 refuse_from = ~0u;       // allocations of this size and up fail
  bool playing = true;         // the sprite's animation runs
  World() {
    m.Map(0, 0x1000);
    m.Map(0x82000000, 0x980000);
    m.Map(kHeap, kHeapBytes);
    m.Map(kText, 0x10000);
    m.Map(kStrings, 0x100000);
    m.Map(kStack, 0x20000);
    m.Map(kSpriteVt, 0x1000);
    m.Map(kModuleFn, 0x1000);
    for (u32 o = 0; o < 0x400; o += 4) m.W32(kSpriteVt + o, kSpriteFn + o);
    m.W8(0x821E1920, 0x3A);   // the exe's ":" between a package and a path (the other constants these functions read are 0)
  }
  u32 Text(const std::string& s) {
    const u32 at = text;
    std::memcpy(m.At(at), s.c_str(), s.size() + 1);
    text += static_cast<u32>(s.size() + 8) & ~7u;
    return at;
  }
  std::string Str(u32 a) const { return a ? reinterpret_cast<const char*>(m.At(a)) : ""; }
  float F(u32 a) const { return std::bit_cast<float>(m.R32(a)); }
  void WF(u32 a, float v) { m.W32(a, std::bit_cast<u32>(v)); }
  int Count(const std::string& fn) const {
    return static_cast<int>(std::count_if(log.begin(), log.end(), [&](const Call& c) { return c.fn == fn; }));
  }
  const Call* Last(const std::string& fn) const {
    for (auto it = log.rbegin(); it != log.rend(); ++it)
      if (it->fn == fn) return &*it;
    return nullptr;
  }
  u32 Alloc(u32 n) {
    if (n >= refuse_from) return 0;
    const u32 at = next;
    next += (n + 0x3F) & ~0xFu;
    std::memset(m.At(at), 0xCD, n);   // (the game's heap gives used memory)
    live[at] = n;
    return at;
  }
  void Free(u32 a) {
    if (!a) return;
    EXPECT(live.erase(a), "%08X is freed and was not allocated", a);
  }
};
World* g_w = nullptr;
PPCFunc* g_copy_fns[6] = {};
PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
void Note(const char* fn, PPCContext& c, std::string text = {}) {
  g_w->log.push_back({fn, c.r3.u32, c.r4.u32, c.r5.u32, c.r6.u32, std::move(text)});
}
}  // namespace

#define SAVE(n)                                                       \
  extern "C" REX_FUNC(__savegprlr_##n) { g_w->saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                              \
    PPCContext s = g_w->saved.back();                                 \
    g_w->saved.pop_back();                                            \
    for (int i = n; i <= 31; ++i) GR(ctx, i) = GR(s, i);              \
    ctx.lr = s.r12.u64;                                               \
  }
SAVE(19) SAVE(20) SAVE(21) SAVE(22) SAVE(23) SAVE(24) SAVE(25) SAVE(26) SAVE(27) SAVE(28) SAVE(29)

extern "C" REX_FUNC(rexshim_memcpy) { std::memmove(g_w->m.At(ctx.r3.u32), g_w->m.At(ctx.r4.u32), ctx.r5.u32); }
extern "C" REX_FUNC(rexshim_memset) { std::memset(g_w->m.At(ctx.r3.u32), ctx.r4.u8, ctx.r5.u32); }
// the heap
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = g_w->Alloc(ctx.r4.u32); }
extern "C" REX_FUNC(sub_825FC588) { g_w->Free(ctx.r3.u32); }
extern "C" REX_FUNC(sub_82441500) { ctx.r3.u64 = g_w->Alloc(ctx.r3.u32); }
extern "C" REX_FUNC(sub_8245BE70) { g_w->Free(ctx.r3.u32); }
// the game's strings: +4 the buffer's address, +20 length, +24 room (16 and more: +4 is an address)
namespace {
std::string Get(u32 s) { return g_w->m.R32(s + 24) >= 16 ? g_w->Str(g_w->m.R32(s + 4)) : g_w->Str(s + 4); }
void Set(u32 s, const std::string& t) {
  const u32 at = g_w->strings;
  g_w->strings += static_cast<u32>(t.size() + 16) & ~7u;
  std::memcpy(g_w->m.At(at), t.c_str(), t.size() + 1);
  g_w->m.W32(s + 4, at), g_w->m.W32(s + 20, static_cast<u32>(t.size())), g_w->m.W32(s + 24, 255);
}
}  // namespace
extern "C" REX_FUNC(sub_82371AF8) { g_w->m.W32(ctx.r3.u32 + 24, 15), g_w->m.W32(ctx.r3.u32 + 20, 0), g_w->m.W8(ctx.r3.u32 + 4, 0); }
extern "C" REX_FUNC(sub_822491D0) { Set(ctx.r3.u32, g_w->Str(ctx.r4.u32)); }
extern "C" REX_FUNC(sub_822492F8) { Set(ctx.r3.u32, Get(ctx.r3.u32) + g_w->Str(ctx.r4.u32).substr(0, ctx.r5.u32)); }
extern "C" REX_FUNC(sub_822490E8) { Set(ctx.r3.u32, Get(ctx.r4.u32)); }
// lists that grow: r3 the list, r4 where, r5 the element
namespace {
void Push(PPCContext& ctx, u32 size) {
  World& w = *g_w;
  const u32 v = ctx.r3.u32, first = w.m.R32(v + 4), n = first ? (w.m.R32(v + 8) - first) / size : 0;
  const u32 at = w.Alloc((n + 8) * size);
  if (n) std::memcpy(w.m.At(at), w.m.At(first), n * size);
  w.Free(first);
  std::memcpy(w.m.At(at + n * size), w.m.At(ctx.r5.u32), size);
  w.m.W32(v + 4, at), w.m.W32(v + 8, at + (n + 1) * size), w.m.W32(v + 12, at + (n + 8) * size);
}
}  // namespace
extern "C" REX_FUNC(sub_823916C0) { Push(ctx, 4); }
extern "C" REX_FUNC(sub_8225B578) { Push(ctx, 16); }
extern "C" REX_FUNC(sub_8225B1F0) { Push(ctx, 52); }
// a sprite: a block with this test's table
extern "C" REX_FUNC(sub_8223FA60) {
  std::memset(g_w->m.At(ctx.r3.u32), 0, 84);
  g_w->m.W32(ctx.r3.u32, kSpriteVt);
  g_w->m.W32(ctx.r3.u32 + 4, g_w->Text(std::string(64, 0)));
}
extern "C" REX_FUNC(sub_8225CEC0) { Note("animate", ctx); }
extern "C" REX_FUNC(sub_823C4C40) { Note("box", ctx); ctx.r3.u64 = g_w->answer.count("box") ? g_w->answer["box"]++ : 0x1234; }
extern "C" REX_FUNC(sub_82247990) { Note("kill", ctx); }
extern "C" REX_FUNC(sub_826565F0) {
  const se::dlccopy::ModulePath copy(ctx, base);   // (as chars/modules_game.cpp has it)
  if (copy.refused()) return void(ctx.r3.u64 = 0);
  Note("load", ctx, g_w->Str(ctx.r3.u32)); ctx.r3.u64 = g_w->answer["load"]; }
extern "C" REX_FUNC(sub_82656568) { Note("export", ctx); ctx.r3.u64 = kFactory; }
extern "C" REX_FUNC(sub_82656530) { Note("unload", ctx); }
#define FAKE(f) \
  extern "C" REX_FUNC(f) { Note(#f, ctx); const auto it = g_w->answer.find(#f); ctx.r3.u64 = it == g_w->answer.end() ? 0 : it->second; }
FAKE(sub_8225AFA0)
// what a script's calls ask of the game
FAKE(sub_8225B080) FAKE(sub_8225B0C8) FAKE(sub_8225B150) FAKE(sub_823C2178) FAKE(sub_823C2340) FAKE(sub_825C0818)
FAKE(sub_8223F8C8) FAKE(sub_82543130)
extern "C" REX_FUNC(sub_8248DB90) { Note("shot", ctx); }
extern "C" REX_FUNC(sub_82486F58) {}   // (a mod's shot loads its pictures: not here)
extern "C" REX_FUNC(sub_8259B9C0) {   // the game counts its mounts up: package 45 is DLC00, 77 is DLC01
  const u32 p = ctx.r4.u32;
  ctx.r3.u64 = p == 45 ? g_w->Text("DLC00") : p == 77 ? g_w->Text("DLC01") : 0;
}
extern "C" REX_FUNC(sub_825912B8) { Note("bank", ctx, g_w->Str(ctx.r3.u32)); }   // a sound bank to load
extern "C" REX_FUNC(sub_82239218) {   // a sound by its name
  Note("sub_82239218", ctx);
  Note("sound", ctx, g_w->Str(ctx.r3.u32));
}
extern "C" REX_FUNC(sub_822438F0) {}   // (no shot here comes after a player)
extern "C" REX_FUNC(sub_8224E890) {   // a point and a direction: how far the first wall is, 0: none
  World& w = *g_w;
  std::string t;
  for (const u32 p : {ctx.r3.u32, ctx.r3.u32 + 4, ctx.r4.u32, ctx.r4.u32 + 4}) t += std::to_string(static_cast<int>(w.F(p))) + " ";
  Note("sight", ctx, t);
  ctx.f1.f64 = w.answer["sight"];
}
extern "C" REX_FUNC(sub_8222DD18) {   // a small effect: where, its scale, its animation
  World& w = *g_w;
  const u32 p = ctx.r4.u32;
  Note("effect", ctx, std::to_string(static_cast<int>(w.F(p))) + " " + std::to_string(static_cast<int>(w.F(p + 4))) + " " + std::to_string(w.m.R32(p + 0x1C)));
}
extern "C" REX_FUNC(sub_822328E8) { Note("effect given", ctx); g_w->m.W32(ctx.r3.u32, g_w->answer["effect given"]); }
extern "C" REX_FUNC(gen_sub_822544C0);
extern "C" REX_FUNC(gen_sub_82254578);
extern "C" REX_FUNC(sub_82246DF0) {   // the hit itself: 25 HP off, by the game's own "damaged" and "died" of the stand-in
  Note("hit", ctx);
  const u32 s = ctx.r3.u32;
  // (r9 1: maybe a part's, not the body's. Its end is not the enemy's: 82247744 to 82247964)
  if (ctx.r9.u32 && g_w->m.R32(g_w->m.R32(ctx.r5.u32 + 4)) != g_w->m.R32(s + 452)) {
    if (g_w->answer["elsewhere"]) return g_w->WF(s + 152, std::min(g_w->F(s + 152), g_w->F(s + 156)));   // (another PC's player struck: only the cut, 82247168)
    g_w->WF(s + 152, std::min(g_w->F(s + 152) - 25, g_w->F(s + 156)));
    const bool dead = !(g_w->F(s + 152) > 0);
    ctx.r4.u64 = ctx.r5.u32;
    return dead ? gen_sub_82254578(ctx, base) : gen_sub_822544C0(ctx, base);
  }
  const float left = g_w->F(s + 152) - 25;
  g_w->WF(s + 152, left > 0 ? left : 0);
  if (!(left > 0)) g_w->m.W8(s + 466, 1);
}
FAKE(sub_82223348) FAKE(sub_82242DA0) FAKE(sub_8225B198) FAKE(sub_82441618) FAKE(sub_822400E0)
FAKE(sub_8225A858) FAKE(sub_823C3150) FAKE(sub_8243F6D0) FAKE(sub_82440B70) FAKE(sub_82440E68)
FAKE(sub_82448730) FAKE(sub_8245CD58) FAKE(sub_82240348) FAKE(sub_822403E0) FAKE(sub_82257160) FAKE(sub_82441B00)
FAKE(sub_82441F48) FAKE(sub_823D4098) FAKE(sub_82243A78) FAKE(sub_82243AC0) FAKE(sub_82243B08)
FAKE(sub_82250AD8) FAKE(sub_824B96F8) FAKE(sub_82591AB8) FAKE(sub_82241DF0) FAKE(sub_82241EB8) FAKE(sub_82242490)
FAKE(sub_82257FA0) FAKE(sub_82441690) FAKE(sub_82523E48) FAKE(sub_82245AF8) FAKE(sub_8223FBB0)
FAKE(sub_8248A690) FAKE(sub_822329C8) FAKE(sub_82232AB0) FAKE(sub_82232BA0) FAKE(sub_82235518) FAKE(sub_822584D8)
FAKE(sub_822586B8) FAKE(sub_822587C0) FAKE(sub_822589D8) FAKE(sub_82258B00) FAKE(sub_82258C30) FAKE(sub_82258E70)
FAKE(sub_82258F98) FAKE(sub_822590C8) FAKE(sub_822592E8) FAKE(sub_82259888) FAKE(sub_82259BF0)
FAKE(HodCeilProbe_Enemy) FAKE(HodCellRead_Enemy) FAKE(HodFloorProbe_Enemy) FAKE(HodWallProbeL_Standin) FAKE(HodWallProbeR_Standin)
extern "C" REX_FUNC(sub_82756D30) { rexshim_memset(ctx, base); }
extern "C" REX_FUNC(sub_82243B90) {   // the collision box: four whole numbers
  World& w = *g_w;
  std::string t;
  for (u32 o = 0; o < 16; o += 4) t += std::to_string(static_cast<i32>(w.m.R32(ctx.r4.u32 + o))) + " ";
  Note("collision", ctx, t);
}

namespace {
double g_net_time = 0;
int g_sent = 0;   // records of damage in the messages
}  // namespace
FAKE(sub_8224DBE0)
extern "C" REX_FUNC(sub_82440F20) { Note("sub_82440F20", ctx), ctx.r3.u64 = 0, ctx.f1.f64 = g_net_time; }   // the session's clock, seconds
extern "C" REX_FUNC(sub_82441518) {   // a message to the others: r3 its type, r4 its bytes
  Note("sub_82441518", ctx), g_sent += ctx.r3.u32 == 3 ? g_w->m.R8(ctx.r4.u32) : 0;
  ctx.r3.u64 = 0;
}

#include "gen/scriptenemy_game.inc"
#include "gen/struck_by.inc"   // (whose blow it is, as sub_82246DF0 asks: see Whose)
#include "gen/enemy_death.inc"   // (the game's own send of an enemy's damage: see Whose)

extern "C" REX_FUNC(openhod_port_sub_82250B78);

namespace {

void SpriteFn(PPCContext& ctx, uint8_t* base) {
  World& w = *g_w;
  const u32 off = ctx.ctr.u32 - kSpriteFn, sprite = ctx.r3.u32;
  switch (off) {
    case 52: Note("picture", ctx, w.Str(ctx.r4.u32)); break;
    case 228:   // hitbox r6 of a picture, into four whole numbers at r4: 10 wide each side, 30 high
      w.m.W32(ctx.r4.u32, static_cast<u32>(-10)), w.m.W32(ctx.r4.u32 + 4, static_cast<u32>(-30));
      w.m.W32(ctx.r4.u32 + 8, 10), w.m.W32(ctx.r4.u32 + 12, 0);
      ctx.r3.u64 = 1;
      break;
    case 232: ctx.r3.u64 = 1; break;
    case 32: w.m.W8(sprite + 60, ctx.r4.u8); break;     // shown
    case 36: ctx.r3.u64 = w.m.R8(sprite + 60); break;
    case 112: w.m.W32(sprite + 64, ctx.r4.u32); break;  // mirrored
    case 116: ctx.r3.u64 = w.m.R32(sprite + 64); break;
    case 60: case 72: w.m.W32(sprite, 0), w.m.W32(sprite + 4, 0); return;   // two floats at r3
    case 144: w.m.W32(sprite, 0xFFFFFFFF); return;      // its time in the picture, a word at r3 (here r4 is the sprite)
    case 196: w.m.W32(sprite + 68, ctx.r4.u32); break;  // box flags
    default: ctx.r3.u64 = 0; break;
  }
  w.m.W8(sprite + 73, w.playing ? 1 : 0);
  (void)base;
}

// a module's object, for part 1: every entry answers 0 and is noted
// (part 5: a DLC enemy's module, which may lie at another address than its own, 0x88400000: hodai_dlc_bases.inc)
u32 g_moved = 0;
u32 ZombiImage() { return 0x88400000 + g_moved; }
u32 ZombiThinkAt() { return 0x88411A00 + g_moved; }
u32 ZombiVt() { return ZombiImage() + 0x2000; }
u32 ZombiPaths() { return ZombiImage() + 0x3000; }
void ZombiSlot(PPCContext&, uint8_t*);
void ZombiThink(PPCContext&, uint8_t*);
void ModuleSlot(PPCContext& ctx, uint8_t*) {
  const u32 n = (ctx.ctr.u32 - kModuleFn - 0x2000) / 4;
  Note("module", ctx);
  g_w->log.back().text = std::to_string(n);
  ctx.r3.u64 = n == 21 ? ctx.r3.u32 + 456 : n == 11 ? 0x1111 : 0;
}
void Factory(PPCContext& ctx, uint8_t*) {
  World& w = *g_w;
  Note("factory", ctx);
  const u32 obj = w.answer["no object"] ? 0 : w.Alloc(17600);
  if (obj) {
    std::memset(w.m.At(obj), 0, 17600);
    const u32 vt = w.Alloc(309 * 4);
    for (u32 i = 0; i < 309; ++i) w.m.W32(vt + 4 * i, kModuleFn + 0x2000 + 4 * i);
    w.m.W32(obj, w.answer["zombi"] ? ZombiVt() : vt);
    if (w.answer["zombi"]) w.m.W32(obj + 56, ZombiVt() + 0x1100);
    const u32 req = w.Alloc(120);   // two shots to load ahead
    for (u32 i = 0; i < 120; i += 4) w.m.W32(req + i, i);
    w.m.W32(obj + 460, req), w.m.W32(obj + 464, req + 120), w.m.W32(obj + 468, req + 120);
  }
  ctx.r3.u64 = obj;
}
PPCFunc* Resolve(u32 a) {
  if (a >= kThunk && a < kThunk + 4 * se::kSlots) return se::SlotForTest((a - kThunk) / 4);
  if (a >= kSpriteFn && a < kSpriteFn + 0x400) return &SpriteFn;
  if (a == kFactory) return &Factory;
  if (a == hodsnd::kLoad) return &sub_825912B8;
  if (a >= kCopyThunk && a < kCopyThunk + 24) return g_copy_fns[(a - kCopyThunk) / 4];
  if (a == ZombiThinkAt()) return &ZombiThink;
  if (a >= kModuleFn + 0x3000 && a < kModuleFn + 0x3000 + 4 * 309) return &ZombiSlot;
  if (a >= kModuleFn + 0x2000 && a < kModuleFn + 0x2000 + 4 * 309) return &ModuleSlot;
  return nullptr;
}
u32 g_thunks_left = ~0u;
void InstallBody() {
  u32 n = 0;
  se::Install([&](PPCFunc* f) -> uint32_t {
    EXPECT(f, "a missing function");
    return n < g_thunks_left ? kThunk + 4 * n++ : 0;
  });
}
std::vector<std::string> g_lines;

u32 Invoke(PPCFunc* f, u32 r3, u32 r4 = 0, u32 r5 = 0, double f1 = 0) {
  PPCContext c = NewContext(kStack + 0x10000);
  c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5, c.f1.f64 = f1;
  for (int i = 14; i < 32; ++i) GR(c, i).u64 = 0xABC00000u + i;
  f(c, g_w->m.base());
  EXPECT(c.r1.u32 == kStack + 0x10000, "the stack is elsewhere afterwards");
  for (int i = 14; i < 32; ++i) EXPECT(GR(c, i).u32 == 0xABC00000u + i, "r%d is lost", i);
  return c.r3.u32;
}

// The game's stand-in with a script enemy's record
struct Enemy {
  World& w;
  u32 s = 0, o = 0;
  Enemy(World& w_, const std::string& record, float x = 400, float y = 735, float hp = 80, const std::string& mount = "DLC20") : w(w_) {
    s = w.Alloc(kStandinBytes);
    std::memset(w.m.At(s), 0, kStandinBytes);
    w.m.W32(s + 4, 0x00010007);
    w.WF(s + 88, x), w.WF(s + 92, y);
    w.WF(s + 152, hp), w.WF(s + 156, hp);
    w.WF(s + 120, 1);        // it is placed looking right
    w.m.W32(s + 44, 0xFFFFFFFF);
    Invoke(&openhod_port_sub_82250B78, s, w.Text(mount + ":\\dll\\enemy\\" + record + ".dll"), w.Text(mount));
    o = w.m.R32(s + kObjectAt);
  }
  void Init() { Invoke(&gen_sub_822510C8, s); }
  void Activate() { Invoke(&gen_sub_822524A8, s); }
  void Frame(float dt = 1 / 60.f) { Invoke(&gen_sub_82252E88, s, 0, 0, dt); }
  void Boxes() { Invoke(&gen_sub_82256AB0, s); }
  void Hit(float left) { w.WF(s + 152, left), Invoke(&gen_sub_822544C0, s); }
  void Struck(u32 box) {   // the game's own "one of its boxes was hit" (r4 bit 0: an attack; r5: attack, box, ...)
    const u32 hit = w.Text(std::string(64, 0)), attack = w.Text(std::string(64, 0)), list = w.Text(std::string(8, 0));
    w.m.W32(hit, attack), w.m.W32(hit + 4, list), w.m.W32(list, box);
    Invoke(&gen_sub_82254240, s, 1, hit);
  }
  void Die() { w.WF(s + 152, 0), Invoke(&gen_sub_82254578, s), w.m.W8(s + 466, 1); }
  void Reset() { w.m.W8(s + 466, 0), Invoke(&gen_sub_82254650, s); }
  void End() { Invoke(&gen_sub_82251008, s, 1); }
  u32 Sprite() const { return w.m.R32(w.m.R32(s + 264)); }
  bool Shown() const { return w.m.R8(Sprite() + 60) != 0; }
};

struct Script;
void Whose(Enemy& e, Script& brain);
struct Script : se::Brain {
  std::vector<std::string> log;
  std::function<void(se::Body&, float)> think;
  std::function<void(se::Body&)> hurt, start;
  void Prepare(std::shared_ptr<const se::Kind> k) override { log.push_back("prepare " + k->id); }
  void Start(se::Body& b) override { log.push_back("start " + b.kind().id); if (start) start(b); }
  void Think(se::Body& b, float dt) override { if (think) think(b, dt); }
  void Hurt(se::Body& b) override { log.push_back("hurt"); if (hurt) hurt(b); }
  void Died(se::Body&) override { log.push_back("died"); }
  void Gone(uint64_t) override { log.push_back("gone"); }
  int Count(const std::string& s) const { return static_cast<int>(std::count(log.begin(), log.end(), s)); }
};

// Online the game says "damaged" for every player's figure that hits on this screen. Another PC's player is told with his PC's message
void Whose(Enemy& e, Script& brain) {
  World& w = e.w;
  constexpr u32 kManager = 0x8291D9F0, kPlayers = 0x8291D968;
  const u32 was[2] = {w.m.R32(kManager), w.m.R32(kPlayers)};
  const auto live = w.live;
  const u32 manager = w.Alloc(256), rows = w.Alloc(16 * 16), players = w.Alloc(64), seats = w.Alloc(64);
  for (u32 o = 0; o < 256; o += 4) w.m.W32(manager + o, 0), w.m.W32(rows + o, 0);
  for (u32 o = 0; o < 64; o += 4) w.m.W32(players + o, 0), w.m.W32(seats + o, 0);
  w.m.W32(kManager, manager), w.m.W32(manager + 172, rows), w.m.W32(kPlayers, players), w.m.W32(players + 20, seats);   // (six handles of their own block: 82221870)
  const auto make = [&](u32 i, u32 is, u32 owner, u32 whose) {   // -> its handle
    const u32 o = w.Alloc(2400), handle = 0x00050000 + i;
    std::memset(w.m.At(o), 0, 2400);
    w.m.W32(o + 8, is), w.m.W32(o + 164, owner), w.m.W32(o + 2352, whose);
    w.m.W32(rows + 16 * i, handle), w.m.W32(rows + 16 * i + 4, o);
    return handle;
  };
  const u32 here = make(1, 2, 0, 1), there = make(2, 2, 0, 2), left = make(3, 2, 0, 2);   // (left: a player of no seat any more)
  w.m.W32(seats, here), w.m.W32(seats + 4 * 5, there);
  const u32 trap = make(4, 1, 0, 2);
  const u32 hit = w.Alloc(64), attack = w.Alloc(64), box = w.Alloc(8);
  std::memset(w.m.At(hit), 0, 64), std::memset(w.m.At(attack), 0, 64);
  w.m.W32(hit, attack), w.m.W32(hit + 4, box), w.m.W32(box, 0x1234);
  const auto told = [&](u32 source) {
    const int before = brain.Count("hurt");
    w.m.W32(attack + 16, source);
    Invoke(&gen_sub_822544C0, e.s, hit);
    const int now = brain.Count("hurt") - before;
    // the game's own answer (822470D4 to 82247118), by its own code on the same memory: whoever lays that out wrongly hears of it here
    const u32 owner = (Invoke(&gen_sub_8224E700, source) & 0xFF) || !source ? 0 : Invoke(&gen_sub_82248C48, source);
    const bool anothers = owner && Invoke(&gen_sub_8245CD58, owner);
    EXPECT(now == (anothers ? 0 : 1), "source %08X: the game says it is %s", source, anothers ? "another PC's" : "to be counted here");
    return now;
  };
  EXPECT(told(here) == 1, "this PC's player strikes");
  EXPECT(told(there) == 0, "another PC's player strikes: not told here, but with his message");
  EXPECT(told(make(5, 0x20, here, 0)) == 1 && told(make(6, 8, here, 0)) == 1, "this PC's player's shots");
  EXPECT(told(make(7, 0x20, there, 0)) == 0 && told(make(8, 8, there, 0)) == 0, "another PC's player's shots");
  EXPECT(told(left) == 1 && told(trap) == 1 && told(make(9, 8, trap, 0)) == 1, "nobody's: the game takes the HP here");
  EXPECT(told(0) == 1 && told(0x00060002) == 1, "a source that is gone");
  // Each blow of this PC's player goes to the others by itself, however fast they come: their scripts hear of one for each message. By the
  // game's own send, which else waits a second after the last one (8224DCE8; the second is a constant of the exe's)
  constexpr u32 kSecond = 0x82102FDC;
  w.WF(kSecond, 1);
  const u32 enemies = w.Alloc(700), list = w.Alloc(16), out = w.Alloc(512), online = w.answer["sub_8243F6D0"], number = w.m.R32(e.s + 552);
  std::memset(w.m.At(enemies), 0, 700);
  w.m.W32(enemies + 20, list), w.m.W32(enemies + 24, list + 4), w.m.W32(enemies + 640, out), w.m.W32(enemies + 644, out + 256);
  w.m.W32(list, 0x00050009), w.m.W32(rows + 16 * 9, 0x00050009), w.m.W32(rows + 16 * 9 + 4, e.s);
  w.answer["sub_8243F6D0"] = 1, w.m.W32(e.s + 552, 4 << 16);
  const auto goes = [&](u32 source, double time) {   // (the damage as sub_82246DF0 leaves it for the send: 82247120)
    if (source == here) w.WF(e.s + 556, w.F(e.s + 556) + 5);
    told(source);
    const int before = g_sent;
    g_net_time = time, Invoke(&gen_sub_8224DCE8, enemies);
    return g_sent - before;
  };
  EXPECT(goes(here, 100) == 1 && goes(here, 100.1) == 1 && goes(here, 100.15) == 1 && w.F(e.s + 556) == 0, "three quick blows: three messages");
  EXPECT(goes(there, 103) == 0 && w.F(e.s + 564) > 100, "another PC's player's: none from here");
  w.answer["sub_8243F6D0"] = online, w.m.W32(e.s + 552, number), w.WF(e.s + 564, 0), w.WF(kSecond, 0);
  w.m.W32(kPlayers, 0);
  EXPECT(told(there) == 1, "no players' list");
  w.m.W32(kPlayers, was[1]), w.m.W32(kManager, was[0]);
  EXPECT(told(there) == 1, "no table");
  w.live = live;   // (its own objects)
  brain.log.erase(std::remove(brain.log.begin(), brain.log.end(), "hurt"), brain.log.end()), brain.log.push_back("hurt");   // (as before this)
}

const char* kU1 = "11111111-2222-4333-8444-555555555555";
const char* kU2 = "11111111-2222-4333-8444-666666666666";
const std::string kGood = R"({"v": 1, "enemies": [
  {"uuid": "11111111-2222-4333-8444-555555555555", "id": "snort", "name": "Snort", "sprite": "data/enemy/snort/p_snort1.opd",
   "anims": [{"name": "stand"}, {"name": "alert", "loop": false}], "box": [-10, -30, 10, 1], "gravity": true,
   "script": {"file": "ai.lua"}},
  {"uuid": "11111111-2222-4333-8444-666666666666", "id": "ghost", "sprite": "data/enemy/ghost/p_ghost.opd",
   "anims": [{"name": "float", "loop": true}], "touch": false, "faces": "right", "wings": 2},
  {"uuid": "11111111-2222-4333-8444-777777777777", "id": "king", "sprite": "data/enemy/king/p_king.opd", "box": [-20, -60, 20, 1], "gravity": true,
   "anims": [{"name": "stand"}, {"name": "bite", "loop": false}], "attack_box": true, "boss": true, "script": {"file": "king.lua"},
   "sounds": {"bank": "O_King", "names": ["roar", "groan"], "hurt": "roar", "death": 40},
   "shots": [{"name": "mud", "anim": "bite", "at": [12, -30], "life": 2, "sound": "groan"}]}]})";

const char* kInstalled = R"({"v": 1, "enemies": [{"uuid": "6706fdaf-49b7-42c6-937c-9598c6ebf32f", "id": "spitter", "name": "Spitter", "sprite": "data/enemy/DLL_ZSPIT/p_0c66uh5p.opd", "anims": [{"name": "idle", "loop": true}, {"name": "walk", "loop": true}, {"name": "alert", "loop": true}, {"name": "run", "loop": true}, {"name": "bite", "loop": true}], "box": [-9, -24, 9, 1], "gravity": true, "boss": true, "sounds": {"bank": "O_0c66uh5p", "names": ["squeal"], "death": "squeal"}, "shots": [{"name": "spit", "anim": "walk", "at": [10, -12], "life": 2.0, "walls": "end", "hit": "end", "box": [-18, -25, 14, 0], "sound": "squeal"}, {"name": "rock", "anim": "idle", "at": [0, -4], "life": 0.5, "walls": "pass", "hit": "pass", "box": [-18, -25, 14, 0]}], "script": {"file": "data/enemy/DLL_ZSPIT/ai.lua"}, "record": "DLL_PNK8V7W9A76"}]})";

const char* kBarrel = R"({"v": 1, "enemies": [{"uuid": "9b5a4a30-9add-460a-986a-b759540ba588", "id": "exploding_barrel", "name": "Exploding barrel", "sprite": "data/enemy/DLL_VNASX/p_bj9m8fh0.opd", "anims": [{"name": "stand", "loop": true}, {"name": "break", "loop": false}], "box": [-13, -36, 13, 1], "gravity": true, "touch": false, "sounds": {"bank": "O_bj9m8fh0", "names": [], "death": 54}, "object": {"lift": true, "breaks": true, "hit": 20, "blast": {"size": 60, "enemies": 80, "players": 40, "deadly": false}}, "death_anim": "break", "record": "DLL_9Q593DCPDCE"}]})";

void Kinds() {
  std::vector<std::string> log;
  auto kinds = se::ReadKinds(20, "Boars", kGood, &log);
  EXPECT(kinds.size() == 3, "%zu kinds", kinds.size());
  EXPECT(log.size() == 1 && log[0].find("wings") != std::string::npos, "the unknown key is told (%zu lines)", log.size());
  if (kinds.size() == 3) {
    EXPECT(kinds[0]->has_script && kinds[0]->script.Str("file") == "ai.lua" && !kinds[1]->has_script, "scripts");
    EXPECT(se::AnimIndex(*kinds[0], "alert") == 1 && se::AnimIndex(*kinds[0], "jump") == -1, "animation names");
    EXPECT(!kinds[0]->anims[1].loop && kinds[0]->anims[0].loop && kinds[1]->faces_right && !kinds[1]->touch, "values");
    EXPECT(kinds[1]->name == "ghost", "a kind without a name is called by its id");
  }
  struct Bad { const char *from, *to, *says; };
  const Bad bad[] = {
      {"\"uuid\": \"11111111-2222-4333-8444-555555555555\"", "\"uuid\": \"1111\"", "uuid"},
      {"\"id\": \"snort\"", "\"id\": \"Snort!\"", "\"id\""},
      {"data/enemy/snort/p_snort1.opd", "../p_x.opd", "sprite"},
      {"data/enemy/snort/p_snort1.opd", "data/enemy/a/b/p_x.opd", "sprite"},
      {"data/enemy/snort/p_snort1.opd", "data/enemy/../p_x.opd", "sprite"},
      {"[{\"name\": \"stand\"}, {\"name\": \"alert\", \"loop\": false}]", "[]", "anims"},
      {"\"name\": \"alert\"", "\"name\": \"stand\"", "two animations"},
      {"\"loop\": false}]", "\"loop\": 3}]", "loop"},
      {"[-10, -30, 10, 1]", "[10, -30, -10, 1]", "box"},
      {"[-10, -30, 10, 1]", "[-10, -30, 10.5, 1]", "box"},
      {"[-10, -30, 10, 1]", "[-10, -30, 1e300, 1]", "box"},
      {"[-10, -30, 10, 1]", "null", "gravity"},
      {"\"script\": {\"file\": \"ai.lua\"}", "\"script\": \"ai.lua\"", "script"},
  };
  for (const Bad& b : bad) {
    std::string t = kGood;
    const size_t at = t.find(b.from);
    EXPECT(at != std::string::npos, "test: %s", b.from);
    t.replace(at, std::strlen(b.from), b.to);
    log.clear();
    const size_t n = se::ReadKinds(20, "Boars", t, &log).size();
    bool said = false;
    for (const auto& l : log) said = said || (l.find("left out") != std::string::npos && l.find(b.says) != std::string::npos);
    EXPECT(n == 2 && said, "%s: %zu kinds, said: %s", b.to, n, log.empty() ? "nothing" : log[0].c_str());
  }
  for (const char* t : {"", "[]", "{\"v\": 2, \"enemies\": []}", "{\"v\": 1}", "{\"v\": 1, \"enemies\": [", "{\"v\": \"1\", \"enemies\": []}"}) {
    log.clear();
    EXPECT(se::ReadKinds(20, "Boars", t, &log).empty() && log.size() == 1, "a bad file (%s) is refused with a line", t);
  }
  {   // two authors' enemies in one level, both "snort" to their scripts
    std::string t = kGood;
    t.replace(t.find("\"id\": \"ghost\""), 13, "\"id\": \"snort\"");
    log.clear();
    const auto two = se::ReadKinds(20, "Boars", t, &log);
    EXPECT(two.size() == 3 && two[0]->id == two[1]->id && two[0]->uuid != two[1]->uuid, "two of one id: %zu kinds", two.size());
  }
  {   // what HoD Tools' install writes (hodlib/scriptenemies.py; from its test)
    log.clear();
    const auto k = se::ReadKinds(20, "Level", kInstalled, &log);
    EXPECT(k.size() == 1 && log.empty(), "an installed level's file: %zu kinds, %s", k.size(), log.empty() ? "" : log[0].c_str());
    if (k.size() == 1)
      EXPECT(k[0]->boss && k[0]->has_box && k[0]->gravity && k[0]->shots.size() == 2 && k[0]->sounds.size() == 1 && k[0]->death.own == 0 && !k[0]->record.empty() &&
                 k[0]->script.Str("file") == "data/enemy/DLL_ZSPIT/ai.lua", "and what it says");
  }
  {   // the enemies it may let go
    const auto with = [&](const std::string& list) {
      std::string t = kGood;
      const std::string script = "\"script\": {\"file\": \"ai.lua\"}";
      t.replace(t.find(script), script.size(), script + ", \"lets_go\": " + list);
      log.clear();
      return se::ReadKinds(20, "Boars", t, &log);
    };
    const std::string owl = "{\"name\": \"owl\", \"enemy\": \"6706fdaf-49b7-42c6-937c-9598c6ebf32f\", \"at\": [12, -40], \"at_once\": 100000, \"record\": \"DLL_ZOWL1\"}";
    const std::string row = "{\"name\": \"owl\", \"enemy\": \"6706fdaf-49b7-42c6-937c-9598c6ebf32f\", \"at_once\": 1, \"ends_with_parent\": ";
    auto k = with("[" + row + "true}]");
    EXPECT(k.size() == 3 && std::any_of(k.begin(), k.end(), [](const auto& one) { return !one->lets_go.empty() && one->lets_go[0].ends_with_parent; }), "ends_with_parent is read");
    k = with("[" + owl + "]");
    const auto it = std::find_if(k.begin(), k.end(), [](const auto& one) { return !one->lets_go.empty(); });
    EXPECT(k.size() == 3 && it != k.end() && (*it)->lets_go.size() == 1 && (*it)->lets_go[0].name == "owl" && (*it)->lets_go[0].x == 12 && (*it)->lets_go[0].y == -40 &&
               (*it)->lets_go[0].at_once == 100000 && !(*it)->lets_go[0].ends_with_parent && (*it)->lets_go[0].record == "DLL_ZOWL1" && hod::ids::Format((*it)->lets_go[0].enemy) == "6706fdaf-49b7-42c6-937c-9598c6ebf32f", "lets_go: %zu kinds, %s", k.size(), log.empty() ? "" : log[0].c_str());
    for (const auto& [list, says] : {std::pair<std::string, const char*>{"{}", "a list"}, {"[" + owl + ", " + owl + "]", "two called owl"}, {"[{\"name\": \"Owl\"}]", "name"},
                                     {"[{\"name\": \"owl\", \"at_once\": 1}]", "enemy"}, {"[" + row + "1}]", "ends_with_parent"},
                                     {"[{\"name\": \"owl\", \"enemy\": \"6706fdaf-49b7-42c6-937c-9598c6ebf32f\"}]", "at_once"},
                                     {"[{\"name\": \"owl\", \"enemy\": \"6706fdaf-49b7-42c6-937c-9598c6ebf32f\", \"at_once\": 0}]", "at_once"},
                                     {"[{\"name\": \"owl\", \"enemy\": \"6706fdaf-49b7-42c6-937c-9598c6ebf32f\", \"at_once\": 1, \"at\": [1]}]", "at"}}) {
      k = with(list);
      EXPECT(k.size() == 2 && std::any_of(log.begin(), log.end(), [&](const auto& l) { return l.find("lets_go") != std::string::npos && l.find(says) != std::string::npos; }), "lets_go %s: %zu kinds, %s", list.c_str(), k.size(), log.empty() ? "nothing" : log[0].c_str());
    }
  }
  EXPECT(se::RecordOfPath("DLC20:\\dll\\enemy\\DLL_Snort.dll") == "DLL_Snort" && se::RecordOfPath("x").empty() &&
             se::RecordOfPath("a\\b.DLL") == "b" && se::RecordOfPath("").empty(), "record names of paths");
  // which record is which kind: by UUID, in the kind's own package
  hod::ids::Inputs in;
  hod::ids::PackageDecl p;
  p.number = 20, p.folder = "Boars", p.has_ids = p.has_enemy_folder = true;
  hod::ids::Declared d;
  d.key = "DLL_Snort", hod::ids::Parse(kU1, &d.uuid), p.enemies.push_back(d);
  d.key = "DLL_Ghost", hod::ids::Parse(kU2, &d.uuid), p.enemies.push_back(d);
  d.key = "DLL_King", hod::ids::Parse("11111111-2222-4333-8444-777777777777", &d.uuid), p.enemies.push_back(d);
  in.packages.push_back(p);
  in.records_known = true;
  const u32 first = 56 + 19 * 10;
  in.records = {{first, "DLL_Snort", 20}, {first + 1, "DLL_Ghost", 20}, {first + 2, "DLL_King", 20}, {56, "DLL_FCzombi", 1}};
  const auto& packs = in.packages;
  log.clear();
  auto twice = kinds;
  twice.push_back(kinds[0]);
  se::SetKinds(twice, &log);
  EXPECT(se::Kinds().size() == 3 && log.size() == 1, "an enemy twice in one package: the first stays, with a line");
  log.clear();
  se::SetRecords(in.records, packs, &log);
  EXPECT(log.empty(), "every kind has its record");
  EXPECT(se::KindOf("DLL_Snort") == kinds[0] && se::KindOf("DLL_Ghost") == kinds[1] && !se::KindOf("DLL_FCzombi") &&
             !se::KindOf("dll_snort"), "kinds by record name");
  auto elsewhere = in.records;
  elsewhere[0].package = 21;
  se::SetRecords(elsewhere, packs, &log);
  EXPECT(!se::KindOf("DLL_Snort") && se::KindOf("DLL_Ghost"), "another package's record is not the kind's");
  EXPECT(log.size() == 1 && log[0].find("snort has no enemy record") != std::string::npos, "a kind without a record is told");
  // two records of one name: the game is asked which package is meant; an official enemy is never a kind
  const auto in_package = [](uint32_t n) { return [n](uint32_t p) { return p == n; }; };
  auto both = in.records;
  both.push_back({first + 10, "DLL_Snort", 21}), both.push_back({57, "DLL_Ghost", 1});
  for (int turn = 0; turn < 2; ++turn) {
    se::SetRecords(both, packs, &log);
    EXPECT(se::KindOf("DLL_Snort", in_package(20)) == kinds[0] && !se::KindOf("DLL_Snort", in_package(21)) && !se::KindOf("DLL_Snort") &&
               se::KindOf("DLL_Ghost", in_package(20)) == kinds[1] && !se::KindOf("DLL_Ghost", in_package(1)), "one name in two packages");
    std::reverse(both.begin(), both.end());
  }
  // the loader didn't say which package a record is from
  auto unknown = in.records;
  for (auto& r : unknown) r.package = 0;
  se::SetRecords(unknown, packs, &log);
  EXPECT(se::KindOf("DLL_Snort") == kinds[0], "a record of an unknown package: the only one that has it");
  // without ids: the kind names its record. The same enemy in two packages: each its own
  const std::string plain = R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "twin", "record": "DLL_Twin",
    "sprite": "data/enemy/twin/p_twin.opd", "anims": [{"name": "a"}]}]})";
  auto a = se::ReadKinds(45, "Level", plain, &log), b = se::ReadKinds(77, "Other", plain, &log);
  log.clear();
  auto all = kinds;
  all.push_back(a.at(0)), all.push_back(b.at(0));
  se::SetKinds(all, &log);
  EXPECT(se::Kinds().size() == 5 && log.empty(), "the same enemy in two packages is no mistake");
  auto more = in.records;
  more.push_back({first + 260, "DLL_Twin", 45}), more.push_back({first + 570, "DLL_Twin", 77});
  se::SetRecords(more, packs, &log);
  EXPECT(log.empty() && se::KindOf("DLL_Twin", in_package(45)) == a[0] && se::KindOf("DLL_Twin", in_package(77)) == b[0] && a[0] != b[0],
         "each package's record is its own kind");
  // two packages with different enemies under one record name: told, once
  auto other = se::ReadKinds(77, "Other", R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-999999999999", "id": "loner", "record": "DLL_Twin",
    "sprite": "data/enemy/loner/p_loner.opd", "anims": [{"name": "a"}]}]})", &log);
  all = kinds;
  all.push_back(a.at(0)), all.push_back(other.at(0));
  se::SetKinds(all, &log);
  log.clear();
  se::SetRecords(more, packs, &log);
  EXPECT(log.size() == 1 && log[0].find("loner has the record name DLL_Twin of another enemy, twin of Level") != std::string::npos,
         "one record name for two enemies: %zu lines, %s", log.size(), log.empty() ? "" : log[0].c_str());
  // a record without a name is not the record of a kind that names none
  auto nameless = in.records;
  nameless[0].name.clear();
  se::SetKinds(kinds, &log);
  log.clear();
  se::SetRecords(nameless, packs, &log);
  EXPECT(log.size() == 1 && log[0].find("snort has no enemy record") != std::string::npos, "a record without a name: %zu lines", log.size());
  // the twins again: the parts below use them
  all.back() = b.at(0);
  se::SetKinds(all, &log);
  se::SetRecords(more, packs, &log);
}

// 1. an enemy with a module
void SameAsOriginal() {
  for (int variant = 0; variant < 5; ++variant) {
    World a, b;
    World* ws[2] = {&a, &b};
    PPCFunc* fns[2] = {&gen_sub_82250B78, &openhod_port_sub_82250B78};
    for (int i = 0; i < 2; ++i) {
      World& w = *ws[i];
      g_w = &w;
      w.answer["load"] = variant == 1 ? 0 : 0x5555;
      w.answer["no object"] = variant == 2;
      if (variant == 3) w.m.W32(0x8291D95C, kText + 0x8000), w.answer["sub_82441B00"] = 1;   // online
      if (variant == 3) w.m.W32(kMap, 1);
      const u32 s = w.Alloc(kStandinBytes);
      const u32 path = variant == 4 ? 0 : w.Text("DLC1:\\dll\\enemy\\DLL_FCzombi.dll");
      EXPECT(Invoke(fns[i], s, path, w.Text("DLC1")) == s, "the constructor gives the stand-in");
    }
    EXPECT(a.log == b.log, "variant %d: other calls (%zu, %zu)", variant, a.log.size(), b.log.size());
    EXPECT(!GuestMem::FirstDiff(a.m, b.m, kHeap, 0x100000), "variant %d: other memory", variant);
    EXPECT(a.live == b.live, "variant %d: other blocks", variant);
  }
}

// What a script asks of the game and of its picture
void Asks(World& w, Enemy& e, Script& brain) {
  const u32 part = w.m.R32(e.o + 696), stage = w.Text(std::string(64, 0)), cells = w.Text(std::string(256, 0));
  w.m.W32(kMap, stage), w.m.W32(stage + 0x10, stage + 0x20), w.m.W32(stage + 0x14, cells);
  w.m.W32(stage + 0x24, 30u << 16 | 2u);   // 30 cells wide, 2 high: rooms 1 (0..9), 2 (10..29)
  for (u32 c = 0; c < 60; ++c) w.m.W8(cells + 2 * c, c % 30 < 10 ? 1 : 2);
  w.log.clear();
  w.m.W8(e.s + 285, 1);
  w.answer["sub_825C0818"] = 4711, w.answer["sub_823C2340"] = 1, w.answer["sight"] = 0;
  w.m.W32(kSoundEntry, 0x56585F41);   // "VX_A"
  bool in = false;
  brain.think = [&](se::Body& b, float) {
    in = true;
    b.SetPosition(200, 20);
    float l = 0, r = 0;
    EXPECT(b.RoomEdges(&l, &r) && l == 160 && r == 480, "its room: %g to %g", l, r);
    b.SetPosition(200, 40);   // (its feet in the row below the map: the row above them counts)
    EXPECT(b.RoomEdges(&l, &r) && l == 160, "its room from the floor's row");
    b.SetPosition(900, 20);
    EXPECT(!b.RoomEdges(&l, &r), "outside the map: no room");
    b.SetPosition(-3.5f, 20);
    EXPECT(b.InWater() && w.Last("sub_823C2340")->a == static_cast<u32>(-4) && w.Last("sub_823C2340")->b == 20, "water, asked where it stands");
    // (from 16 above its feet, hodgame::sight_line, to 8 above the target's point: a direction, not the target's place)
    EXPECT(b.SeesTarget() && w.Last("sight")->text == "-3 4 503 688 ", "sight: %s", w.Last("sight")->text.c_str());
    w.answer["sight"] = 40;
    EXPECT(!b.SeesTarget(), "a wall between them");
    w.answer["sight"] = 900;
    EXPECT(b.SeesTarget(), "a wall behind the target");
    EXPECT(b.Random() == 4711 && w.Last("sub_825C0818")->a == w.m.R32(e.o + 17404), "the game's random number, by its handle");
    EXPECT(b.gravity_scale() == 1 && !b.hard(), "gravity, difficulty");
    b.PlaySound(74);
    EXPECT(w.Last("sub_82250AD8") && w.Last("sub_82250AD8")->a == 74 && w.Last("sub_82250AD8")->b == static_cast<u32>(-4), "a sound");
    b.PlayVoice(2), b.PlayVoice(1), b.PlayVoice(0x7FFFFFFF);
    EXPECT(w.Count("sub_82239218") == 1 && w.Last("sub_82239218")->a == kSoundEntry, "a voice line; other entries: nothing");
    w.answer["effect given"] = 5;
    b.SetFacing(-1), b.Effect(3, 10, -5);
    EXPECT(w.Last("effect")->text == "-13 15 3" && !w.Count("sub_82543130"), "an effect ahead of it: %s", w.Last("effect")->text.c_str());
    w.answer["effect given"] = 0xFFFFFFFF;
    b.Effect(3, 0, 0);
    EXPECT(w.Count("sub_82543130") == 1 && w.Last("sub_82543130")->b == 1, "one the game doesn't take is ended");
    b.SetOffset(3, -9000), b.SetOpacity(50), b.SetRotation(450), b.SetScale(2);
    b.SetPosition(410, 700);
  };
  w.WF(e.s + 96, 500), w.WF(e.s + 100, 700);
  w.m.W32(0x828F5778 + 0x30, 0x1234);   // the heap of the small effects
  w.WF(e.s + 232, 1);
  e.Frame();
  EXPECT(in && w.F(part + 64) == 3 && w.F(part + 68) == -4096 && w.m.R8(part + 15) == 127 && std::abs(w.F(part + 80) - 1.5708f) < 1e-3f &&
             w.F(part + 56) == 2 && w.F(part + 60) == 2, "its picture: %g %g %d %g %g", w.F(part + 64), w.F(part + 68), w.m.R8(part + 15),
         w.F(part + 80), w.F(part + 56));
  w.m.W32(kMap, 0x1000);
}

// 2. a script enemy's life
void Life() {
  World w;
  g_w = &w;
  w.m.W32(kMap, 0x1000);
  InstallBody();
  Script brain;
  se::SetBrain(&brain);
  Enemy e(w, "DLL_Snort");
  EXPECT(e.o && !w.Count("load") && se::Alive() == 1, "it is made without a module");
  EXPECT(w.Str(w.m.R32(e.s + 48)) == "DLL_Snort", "its name");
  EXPECT(!w.m.R8(e.s + 236), "no boss");
  EXPECT(w.m.R32(e.o + 17524) == 0x8225ABA0 && w.m.R32(e.o + 72) == 0x823C2148, "the game's services are kept");
  e.Init();
  const Call* pic = w.Last("picture");
  EXPECT(pic && pic->text == "DLC20:data/enemy/snort/p_snort1.opd" && w.Count("picture") == 1, "its picture: %s",
         pic ? pic->text.c_str() : "none");
  EXPECT(w.Count("animate") == 1 && w.Last("animate")->b == 0 && w.Last("animate")->c == 1, "its first animation, looping");
  EXPECT(w.Last("collision") && w.Last("collision")->text == "-10 -30 10 1 ", "its collision box");
  EXPECT(w.m.R8(e.s + 285) == 1, "it falls");
  EXPECT(brain.log == std::vector<std::string>{"prepare snort"}, "its script is only read so far");
  e.Activate();
  EXPECT(w.Count("collision") == 2, "the box again when it is activated");
  EXPECT(w.m.R32(e.Sprite() + 64) == 2, "placed looking right: its pictures look left, so mirrored");
  EXPECT(e.Shown(), "it is drawn");
  // it stands
  int thinks = 0;
  uint64_t id = 0;
  brain.think = [&](se::Body& b, float dt) {
    ++thinks;
    id = b.instance();
    EXPECT(std::abs(dt - 1 / 60.f) < 1e-6f && b.x() == 400 && b.y() == 735 && b.home_x() == 400 && b.hp() == 80 && b.max_hp() == 80,
           "what the script sees: %g %g %g", dt, b.x(), b.hp());
    EXPECT(b.facing() == 1 && !b.HasTarget() && b.anim() == 0 && !b.AnimDone() && b.standin() == e.s && b.handle() == 0x00010007,
           "what the script sees");
    EXPECT(b.OnFloor() && b.WallAhead(-1) && !b.WallAhead(1) && !b.LedgeAhead(-1) && !b.LedgeAhead(1), "floor and walls");
  };
  w.answer["sub_8225B080"] = 3, w.answer["sub_8225B150"] = static_cast<u32>(-6);
  const u32 zero = w.Text(std::string(8, 0));
  w.answer["sub_822400E0"] = zero;
  e.Frame(), e.Frame();
  EXPECT(thinks == 2 && brain.Count("start snort") == 1, "two frames");
  EXPECT(w.F(e.s + 88) == 400 && w.F(e.s + 128) == 0 && !w.m.R8(e.s + 466), "it stands");
  // what players hit, and what hurts them: box 0 of its picture
  w.log.clear();
  e.Boxes();
  EXPECT(w.Count("box") == 1 && w.m.R32(e.s + 452) == 0x1234, "its body is in the game's box list (%d)", w.Count("box"));
  // it walks, turns, plays a short animation and falls
  brain.think = [&](se::Body& b, float) {
    b.SetVelocity(-96, b.vy());
    b.SetFacing(-1);
    if (b.anim() != 1) b.Play(1);
    EXPECT(!b.AnimDone(), "the animation has only begun");
  };
  w.WF(e.s + 132, 50);
  w.log.clear();
  e.Frame();
  EXPECT(w.F(e.s + 128) == -96 && w.F(e.s + 132) == 50, "its speed goes to the game, the fall stays (%g %g)", w.F(e.s + 128), w.F(e.s + 132));
  EXPECT(w.m.R32(e.Sprite() + 64) == 0, "it looks left");
  EXPECT(w.Count("animate") == 1 && w.Last("animate")->b == 1 && w.Last("animate")->c == 0, "animation 1, once");
  bool done = false;
  brain.think = [&](se::Body& b, float) { done = b.AnimDone(); };
  e.Frame();
  EXPECT(!done, "it plays");
  w.playing = false;
  e.Frame();   // (the sprite says so when it is asked in this frame, the enemy hears it in the next)
  e.Frame();
  EXPECT(done, "it has ended");
  w.playing = true;
  // online the easing moves the game's enemy after its think: the next think is there, and so is what it does from there
  EXPECT(se::IsStandin(e.s) && !se::IsStandin(e.o) && !se::IsStandin(e.s + 4) && se::AnyStandin(), "the game's enemy stands in for one of ours");
  const float was_x = w.F(e.s + 88), was_y = w.F(e.s + 92);
  float seen_x = 0, seen_y = 0;
  brain.think = [&](se::Body& b, float) { seen_x = b.x(), seen_y = b.y(); };
  w.WF(e.s + 88, was_x + 3), w.WF(e.s + 92, was_y - 2);
  e.Frame();
  EXPECT(seen_x == was_x + 3 && seen_y == was_y - 2 && w.F(e.s + 88) == was_x + 3 && w.F(e.s + 92) == was_y - 2, "moved by 3, -2: it thinks at %g %g and stays (%g %g)",
         seen_x - was_x, seen_y - was_y, w.F(e.s + 88) - was_x, w.F(e.s + 92) - was_y);
  brain.think = [&](se::Body& b, float) { b.SetPosition(was_x, was_y); };
  e.Frame();
  EXPECT(w.F(e.s + 88) == was_x && w.F(e.s + 92) == was_y, "and a script's own place comes back");
  brain.think = [&](se::Body& b, float) { done = b.AnimDone(); };
  // which box was hit decides: its own, or not at all
  w.log.clear();
  e.Struck(0x9999);
  EXPECT(!w.Count("hit") && w.F(e.s + 152) == 80, "a hit on another box is none");
  w.m.W32(e.s + 452, 0x1234);
  e.Struck(0x1234);
  EXPECT(w.Count("hit") == 1 && w.F(e.s + 152) == 55 && w.F(e.o + 17452 + 24) == 55 && !w.m.R8(e.o + 17452 + 28), "a hit on its body");
  w.WF(e.s + 152, 80);
  // it is hit and lives
  e.Hit(60);
  EXPECT(brain.Count("hurt") == 1, "it feels a hit");
  Whose(e, brain);
  brain.think = [&](se::Body& b, float) { EXPECT(b.hp() == 60, "60 left"); b.SetHp(70); };
  e.Frame();
  EXPECT(w.F(e.s + 152) == 70, "a script can heal it");
  // through a wall and back, harmless for a while
  w.log.clear();
  brain.think = [&](se::Body& b, float) {
    EXPECT(b.walls() && b.touch() && b.HasTarget() && b.target_x() == 500, "before");
    b.SetWalls(true), b.SetWalls(false), b.SetTouch(false), b.SetPosition(410, 700);
  };
  w.WF(e.s + 96, 500), w.WF(e.s + 100, 700);
  w.m.W32(0x828F5778 + 0x30, 0x1234);   // the heap of the small effects
  w.m.W8(e.s + 293, 1);
  e.Frame();
  EXPECT(!w.m.R8(e.s + 293) && !w.Count("collision") && w.F(e.s + 88) == 410 && w.F(e.s + 92) == 700 && w.m.R32(e.Sprite() + 68) == 8,
         "no walls, no touch, elsewhere");
  brain.think = [&](se::Body& b, float) { b.SetWalls(true), b.SetWalls(false), b.SetWalls(true), b.SetTouch(true); };
  w.m.W8(e.s + 293, 1);
  e.Frame();
  EXPECT(w.m.R8(e.s + 293) == 1 && w.Count("collision") == 1 && w.m.R32(e.Sprite() + 68) == 9, "and back");
  Asks(w, e, brain);
  // it dies
  w.log.clear();
  w.WF(e.s + 152, 20);
  e.Struck(0x1234);
  EXPECT(w.m.R8(e.o + 17452 + 28) == 1, "a dead body is off the game's list");
  w.log.clear();
  e.Boxes();
  EXPECT(!w.Count("box"), "nobody hits it any more");
  e.Die();
  EXPECT(brain.Count("died") == 1 && w.Count("kill") == 1 && !e.Shown() && brain.Count("hurt") == 1, "it dies, counted once, not drawn");
  thinks = 0;
  brain.think = [&](se::Body&, float) { ++thinks; };
  e.Frame();
  EXPECT(!thinks && w.Count("kill") == 1 && w.F(e.s + 128) == 0, "a dead enemy doesn't think");
  // the game starts it over
  w.WF(e.s + 152, 80);
  e.Reset();
  uint64_t id2 = 0;
  brain.think = [&](se::Body& b, float) { id2 = b.instance(); };
  e.Frame();
  const u32 part = w.m.R32(e.o + 696);
  EXPECT(w.m.R32(part + 12) == 0xFFFFFFFF && w.F(part + 56) == 1 && w.F(part + 64) == 0 && w.F(part + 68) == 0 && w.F(part + 80) == 0,
         "its picture as at first");
  EXPECT(brain.Count("start snort") == 2 && brain.Count("gone") == 1 && id2 && id2 != id && e.Shown(), "a new life");
  w.log.clear();
  e.Boxes();
  EXPECT(w.Count("box") == 1, "which can be hit again");
  const std::vector<std::string> before = brain.log;
  e.End();
  EXPECT(brain.Count("gone") == 2 && se::Alive() == 0, "it is gone");
  EXPECT(!w.Count("unload"), "there is no module to unload");
  // (left: this launch's one table, and the game's own sprite, which a fake here ends)
  for (const auto& [at, n] : w.live) EXPECT(n == 4 * se::kSlots || n == 144 || n == 84 || n == 32 || n == 36, "a block of %u bytes is left", n);
  se::SetBrain(nullptr);
}

// Bodies of its own beside the first one, by the game's code for its bosses of several parts
void PartsLife() {
  std::vector<std::string> log;
  const std::string text = R"({"v": 1, "enemies": [
    {"uuid": "11111111-2222-4333-8444-555555555555", "id": "queen", "sprite": "data/enemy/queen/p_queen.opd", "attack_box": true, "touch_element": ["slash"], "record": "DLL_Snort", "script": {"file": "q.lua"},
     "anims": [{"name": "stand"}, {"name": "s0"}, {"name": "s1"}, {"name": "s2"}, {"name": "s3"}, {"name": "shield", "loop": false}, {"name": "fall"}], "death_anim": "fall",
     "parts": [{"name": "sword", "count": 3, "anim": "s0", "turned": 4, "hp": 1}, {"name": "shield", "count": 2, "anim": "shield", "hp": 60, "hurts": false}]}]})";
  auto kinds = se::ReadKinds(20, "Boars", text, &log);
  EXPECT(kinds.size() == 1 && log.empty() && kinds[0]->part_count == 5 && kinds[0]->parts.size() == 2 && kinds[0]->parts[0].turned == 4 && kinds[0]->parts[1].hp == 60 &&
             !kinds[0]->parts[1].hurts && kinds[0]->parts[1].hittable, "read: %s", log.empty() ? "" : log[0].c_str());
  if (kinds.size() != 1) return;
  for (const auto& [from, to] : {std::pair<const char*, const char*>{"\"count\": 3", "\"count\": 0"}, {"\"count\": 3", "\"count\": 1.5"}, {"\"count\": 3, ", ""}, {"\"anim\": \"s0\"", "\"anim\": \"s9\""},
                                 {"\"turned\": 4", "\"turned\": 0"}, {"\"turned\": 4", "\"turned\": 7"}, {"\"turned\": 4", "\"turned\": 6"}, {"\"hp\": 1}", "\"hp\": 0}"}, {", \"hp\": 60", ""},
                                 {"\"hurts\": false", "\"hurts\": 0"}, {"\"name\": \"sword\"", "\"name\": \"shield\""}, {"\"name\": \"sword\"", "\"name\": \"Sword\""}}) {
    std::string t = text;
    t.replace(t.find(from), std::strlen(from), to);
    log.clear();
    EXPECT(se::ReadKinds(20, "Boars", t, &log).empty() && log.size() == 1 && log[0].find("part") != std::string::npos, "%s is refused: %s", to, log.empty() ? "" : log[0].c_str());
  }
  log.clear();
  se::SetKinds(kinds, &log);
  hod::ids::PackageDecl pk;
  pk.number = 20, pk.folder = "Boars", pk.has_ids = pk.has_enemy_folder = true;
  hod::ids::Declared d;
  d.key = "DLL_Snort", hod::ids::Parse(kU1, &d.uuid), pk.enemies.push_back(d);
  se::SetRecords({{56 + 19 * 10, "DLL_Snort", 20}, {56, "DLL_FCzombi", 1}}, {pk}, &log);
  World w;
  g_w = &w;
  w.m.W32(kMap, 0x1000);
  w.answer["sub_822400E0"] = w.Text(std::string(8, 0));
  InstallBody();
  Script brain;
  se::SetBrain(&brain);
  Enemy e(w, "DLL_Snort");
  e.Init();
  EXPECT(w.Count("picture") == 7, "the body, its attack box and five parts have a picture (%d)", w.Count("picture"));
  e.Activate();
  const auto sprite = [&](u32 i) { return w.m.R32(w.m.R32(e.s + 264) + 4 * i); };
  const auto shown = [&](u32 i) { return w.m.R8(sprite(i) + 60) != 0; };
  const auto pic = [&](u32 i) { return w.m.R32(e.o + 696) + 132 * i; };
  const auto desc = [&](u32 i) { return w.m.R32(e.o + 17440) + 52 * i; };   // (0: the attack box)
  std::vector<hod::scriptenemy::Dealt> mine;
  std::vector<float> theirs;
  std::function<void(se::Body&)> then;
  brain.think = [&](se::Body& b, float) {
    mine = b.PartsMine();
    if (!theirs.empty()) b.PartsTheirs(theirs);
    if (then) then(b);
  };
  e.Frame();
  EXPECT(mine.size() == 5 && shown(0) && !shown(2) && !shown(6), "at the start none is there");
  w.log.clear();
  e.Boxes();
  EXPECT(w.Count("box") == 2, "nor can one be hit (%d)", w.Count("box"));
  // all are placed
  then = [&](se::Body& b) {
    for (size_t i = 0; i < 5; ++i) {
      const double turn = 100.0 * static_cast<double>(i) - 100;
      b.PartMove(i, 10.f * static_cast<float>(i), -20, &turn), b.PartShow(i, true);
    }
    b.PartMove(5, 1, 1, nullptr), b.PartShow(99, true), b.PartMend(SIZE_MAX);   // (none: nothing)
    b.SetOffset(7, 7), b.SetFacing(1), b.SetRotation(30), b.Play(0);
  };
  e.Frame();
  EXPECT(shown(2) && shown(6) && w.F(pic(3) + 64) == 10 && w.F(pic(3) + 68) == -20 && w.F(pic(3) + 80) == 0 && std::abs(w.F(pic(4) + 80) + 1.7453f) < 1e-3f,
         "placed and turned (clockwise: less, for the game): %g", w.F(pic(4) + 80));
  EXPECT(w.F(pic(1) + 64) == 7 && w.m.R32(pic(2) + 48) == 0 && w.m.R32(pic(0) + 48) == 2, "the body's own turning and offset aren't theirs");
  EXPECT(w.m.R32(pic(2)) == 4 && w.m.R32(pic(3)) == 1 && w.m.R32(pic(4)) == 2 && w.m.R32(pic(5)) == 5 && w.m.R32(pic(1)) == 7, "each shows the picture with the box for its turn: %u %u %u %u",
         w.m.R32(pic(2)), w.m.R32(pic(3)), w.m.R32(pic(4)), w.m.R32(pic(5)));
  EXPECT(w.m.R32(sprite(2) + 68) == 0x29 && w.m.R32(sprite(5) + 68) == 8, "a sword hurts, of its body's kind, and is hit, a shield is only hit");
  then = nullptr;
  w.answer["box"] = 0x2000;
  w.log.clear();
  e.Boxes();
  EXPECT(w.Count("box") == 7 && w.m.R32(e.s + 452) == 0x2000 && w.m.R32(desc(1)) == 0x2002, "seven boxes in the game's list (%d)", w.Count("box"));
  // a blow on a sword: it is broken, the enemy lives and has all its HP
  e.Struck(0x2002);
  EXPECT(w.F(e.s + 152) == 80 && !w.m.R8(e.s + 466) && w.m.R8(desc(1) + 28) == 1 && !w.Count("kill"), "a sword breaks, not the enemy (%g)", w.F(e.s + 152));
  bool broken = false, other = false, hurt = false;
  float hp = -1;
  then = [&](se::Body& b) { broken = b.PartBroken(0), other = b.PartBroken(1) || b.PartHit(3), hurt = b.PartHit(0), hp = b.part_hp(0); };
  e.Frame();
  EXPECT(broken && hurt && !other && hp == 0 && mine[0].hp == 1 && mine[0].round == 0 && !shown(2) && shown(3), "its script hears of it once");
  EXPECT(brain.Count("hurt") == 0 && brain.Count("died") == 0, "the enemy itself wasn't hit");
  e.Frame();
  EXPECT(!broken && !hurt, "once");
  w.answer["box"] = 0x2100, w.log.clear(), e.Boxes();
  EXPECT(w.Count("box") == 6 && w.m.R32(desc(1)) == 0xFFFFFFFF, "a broken one is not there");
  // a shield takes three
  const u32 shield = w.m.R32(desc(4));
  e.Struck(shield);
  then = [&](se::Body& b) { broken = b.PartBroken(3), hurt = b.PartHit(3), hp = b.part_hp(3); };
  e.Frame();
  EXPECT(!broken && hurt && hp == 35 && mine[3].hp == 25 && shown(5), "25 of 60 off: %g", hp);
  // what the other PCs' players did
  theirs = {0, 1, 0, 20, 0};
  then = [&](se::Body& b) { broken = b.PartBroken(1), hurt = b.PartHit(3), hp = b.part_hp(3); };
  e.Frame();
  EXPECT(broken && hurt && hp == 15 && mine[3].hp == 25 && mine[1].hp == 0 && !shown(3), "another player's blows: %g", hp);
  e.Frame();
  EXPECT(!broken && !hurt && hp == 15, "counted once");
  // whole again
  theirs.clear();
  then = [&](se::Body& b) { b.PartMend(0), b.PartMend(1); };
  e.Frame();
  then = nullptr;
  e.Frame();
  EXPECT(shown(2) && shown(3) && mine[0].hp == 0 && mine[0].round == 1 && mine[3].round == 0 && !w.m.R8(desc(1) + 28) && w.F(desc(1) + 24) == 1, "whole again, in their next round");
  // how it is, on another PC
  std::vector<se::PartLook> looks;
  then = [&](se::Body& b) {
    looks = b.PartsGive();
    looks[0].round = 7, looks[0].x = 99, looks[0].turn = 270, looks[4].shown = false, looks[1].harmless = true, looks[1].opacity = 50;
    b.PartsTake(looks);
    b.PartsTake({});   // (of another kind: nothing)
    looks[3].anim = 30000, b.PartsTake(looks);   // (a damaged word: its kind's own)
    EXPECT(b.part(3)->anim == -1, "an animation it hasn't isn't taken");
  };
  e.Frame();
  EXPECT(w.m.R8(pic(3) + 15) == 127, "half solid (%u)", w.m.R8(pic(3) + 15));   // (in this frame: the fake picture gives its colour back as white)
  then = nullptr;
  e.Frame();
  EXPECT(mine[0].round == 7 && w.F(pic(2) + 64) == 99 && w.m.R32(pic(2)) == 4 && std::abs(w.F(pic(2) + 80) + 4.7124f) < 1e-3f && !shown(6) && w.m.R32(sprite(3) + 68) == 8, "as the owner's word says");
  // a blow on the body ends it, and all of them with it
  w.answer["box"] = 0x2200, e.Boxes();
  w.WF(e.s + 152, 20);
  e.Struck(w.m.R32(e.s + 452));
  e.Die();
  for (u32 i = 1; i < 7; ++i) EXPECT(!shown(i), "part %u is gone with it", i);
  EXPECT(shown(0) && w.m.R32(pic(0)) == 6 && brain.Count("died") == 1, "its end is shown");
  w.log.clear(), e.Boxes();
  EXPECT(!w.Count("box"), "nothing to hit");
  // a new life
  w.WF(e.s + 152, 80);
  e.Reset();
  e.Frame();
  EXPECT(mine[0].round == 8 && mine[3].round == 1 && mine[3].hp == 0 && !shown(2) && w.F(desc(4) + 24) == 60 && !w.m.R8(desc(4) + 28), "whole and not shown, as at first, in their next round");
  e.End();
  for (const auto& [at, n] : w.live) EXPECT(n == 4 * se::kSlots || n == 144 || n == 84 || n == 32 || n == 36 || n % 52 == 0 || n % 16 == 0, "a block of %u bytes is left", n);
  EXPECT(se::Alive() == 0, "it is gone");
  // a shield stronger than its enemy: a blow takes what it takes, one of another PC's player nothing
  {
    World weak;
    g_w = &weak;
    weak.m.W32(kMap, 0x1000);
    weak.answer["sub_822400E0"] = weak.Text(std::string(8, 0));
    InstallBody();
    Enemy f(weak, "DLL_Snort", 400, 735, 9);
    f.Init(), f.Activate();
    float hp = -1;
    bool hit = false, broke = false;
    brain.think = [&](se::Body& b, float) { mine = b.PartsMine(), b.PartShow(3, true), hp = b.part_hp(3), hit = b.PartHit(3), broke = b.PartBroken(3); };
    f.Frame();
    weak.answer["box"] = 0x2000, f.Boxes();
    const auto strike = [&] { f.Struck(weak.m.R32(weak.m.R32(f.o + 17440) + 52 * 4)), f.Frame(); };
    strike();
    EXPECT(hit && !broke && hp == 35 && mine[3].hp == 25, "60 HP on an enemy of 9: 25 off, %g left", hp);
    weak.answer["elsewhere"] = 1, strike();
    EXPECT(!hit && !broke && hp == 35 && mine[3].hp == 25, "another PC's player: his PC tells of it, %g left", hp);
    weak.answer["elsewhere"] = 0, strike();
    EXPECT(hit && !broke && hp == 10 && mine[3].hp == 50, "%g left", hp);
    strike();
    EXPECT(hit && broke && hp == 0 && mine[3].hp == 60 && weak.F(f.s + 152) == 9 && !weak.m.R8(f.s + 466), "broken by the third, the enemy has its 9");
    f.End();
  }
  // no memory for the parts: it comes without them
  {
    World none;
    g_w = &none;
    none.m.W32(kMap, 0x1000);
    none.answer["sub_822400E0"] = none.Text(std::string(8, 0));
    InstallBody();
    Enemy f(none, "DLL_Snort");
    none.refuse_from = 8 * 132;   // (the list of pictures can't grow past four)
    f.Init(), f.Activate();
    size_t parts = 9;
    brain.think = [&](se::Body& b, float) { parts = b.parts(), b.PartMove(0, 1, 1, nullptr), b.PartShow(0, true), b.PartsTheirs({1, 1, 1, 1, 1}); EXPECT(b.PartsMine().empty() && b.part_hp(0) == 0, "none"); };
    f.Frame();
    EXPECT(parts == 0, "without memory it has none (%zu)", parts);
    none.refuse_from = ~0u;
    f.End();
  }
  g_w = &w;
  se::SetBrain(nullptr);
}

// A level's own thing: it breaks where it is, its last pictures play once, and it is told apart from an enemy
void Barrel() {
  std::vector<std::string> log;
  const std::string text = R"({"v": 1, "enemies": [
    {"uuid": "11111111-2222-4333-8444-555555555555", "id": "barrel", "sprite": "data/enemy/barrel/p_barrel.opd", "box": [-10, -30, 10, 1], "gravity": true,
     "touch": false, "object": true, "anims": [{"name": "stand"}, {"name": "break"}], "death_anim": "break", "record": "DLL_Snort"}]})";
  auto kinds = se::ReadKinds(20, "Boars", text, &log);
  EXPECT(kinds.size() == 1 && log.empty() && kinds[0]->object && kinds[0]->death_anim == 1 && !kinds[0]->anims[1].loop, "read (%zu lines)", log.size());
  for (const auto& [from, to] : {std::pair<const char*, const char*>{"\"object\": true", "\"object\": true, \"boss\": true"}, {"\"death_anim\": \"break\"", "\"death_anim\": \"burst\""},
                                 {"\"object\": true", "\"object\": 1"}, {"\"object\": true, ", "\"boss\": true, "}, {"\"death_anim\": \"break\"", "\"death_anim\": \"stand\""}}) {
    std::string t = text;
    t.replace(t.find(from), std::strlen(from), to);
    log.clear();
    EXPECT(se::ReadKinds(20, "Boars", t, &log).empty() && log.size() == 1, "%s is refused", to);
  }
  {   // what HoD Tools' install writes (hodlib/scriptenemies.py; from its test_things.py)
    log.clear();
    const auto k = se::ReadKinds(20, "Level", kBarrel, &log);
    EXPECT(k.size() == 1 && log.empty(), "an installed barrel: %zu kinds, %s", k.size(), log.empty() ? "" : log[0].c_str());
    if (k.size() == 1) EXPECT(k[0]->object && k[0]->death_anim == 1 && !k[0]->touch && k[0]->gravity && !k[0]->has_script && k[0]->death.game >= 0, "and what it says");
  }
  EXPECT(!se::IsObject(0x1000), "no thing was made yet");
  log.clear();
  se::SetKinds(kinds, &log);
  hod::ids::PackageDecl p;
  p.number = 20, p.folder = "Boars", p.has_ids = p.has_enemy_folder = true;
  hod::ids::Declared d;
  d.key = "DLL_Snort", hod::ids::Parse(kU1, &d.uuid), p.enemies.push_back(d);
  se::SetRecords({{56 + 19 * 10, "DLL_Snort", 20}, {56, "DLL_FCzombi", 1}}, {p}, &log);
  EXPECT(log.empty(), "it has its record");
  {
    World w;
    g_w = &w;
    InstallBody();
    Enemy e(w, "DLL_Snort"), other(w, "DLL_FCzombi");
    e.Init(), e.Activate();
    EXPECT(e.o && se::IsObject(e.s) && !se::IsObject(other.s) && !se::IsObject(0), "it is a thing, others are not");
    e.Frame();
    EXPECT(w.m.R32(e.Sprite() + 68) == 8, "it can be hit and doesn't hurt");
    w.WF(e.s + 132, 90);
    e.Die();
    const u32 part = w.m.R32(e.o + 696);
    EXPECT(e.Shown() && w.m.R32(part) == 1 && !w.m.R8(part + 43) && w.m.R32(e.Sprite() + 68) == 0 && !w.m.R8(e.s + 285), "it breaks, seen, out of everybody's way, and falls no more");
    w.m.W8(part + 28, 1), w.m.W8(part + 40, 1);
    Invoke(se::SlotForTest(7), e.o, 0, 0, 1 / 60.f);
    EXPECT(w.m.R8(part + 41) == 1, "an end from the animation before does not count");
    w.m.W8(part + 28, 0), w.m.W8(part + 40, 0);
    Invoke(se::SlotForTest(7), e.o, 0, 0, 1 / 60.f);
    EXPECT(w.m.R8(part + 41) == 1, "still breaking");
    w.m.W8(part + 40, 1);
    Invoke(se::SlotForTest(7), e.o, 0, 0, 1 / 60.f);
    EXPECT(w.m.R8(part + 41) == 0, "then it is gone");
    e.Reset();
    EXPECT(e.Shown() && w.m.R32(part) == 0 && w.m.R8(e.o + 553) == 1, "started over it stands there again");
    // a script breaks it: at its next frame, by the game's own death
    w.log.clear();
    w.m.W8(e.s + 552, 0), w.m.W8(e.s + 553, 7), w.m.W8(e.s + 560, 3);
    EXPECT(!se::BreakObject(other.s) && !se::BreakObject(0) && se::BreakObject(e.s) && !se::BreakObject(e.s), "asked once, of a thing only");
    EXPECT(!w.Count("kill"), "not in the asking");
    e.Frame();
    EXPECT(w.Count("kill") == 1 && w.m.R8(e.s + 466) == 1 && e.Shown() && w.m.R32(part) == 1, "it dies and breaks");
    EXPECT(w.m.R8(e.s + 560) == 0x83, "marked for the other PCs, as a blow's death is (%02X)", w.m.R8(e.s + 560));
    e.Frame();
    EXPECT(w.Count("kill") == 1 && !se::BreakObject(e.s), "once");
    const u32 s = e.s;
    e.End(), other.End();
    EXPECT(!se::IsObject(s), "gone, it is nothing");
  }
}

// An enemy with a picture for its end: as a thing's, but it is an enemy: a kill. It stays where it died, in the air too
void DeathPicture() {
  std::vector<std::string> log;
  const auto make = [&](const char* more) {
    const std::string text = std::string(R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "snort", "sprite": "data/enemy/snort/p_snort1.opd",
      "box": [-10, -30, 10, 1], "gravity": true, "attack_box": true, "anims": [{"name": "stand"}, {"name": "fall", "loop": true}], "record": "DLL_Snort", "script": {"file": "ai.lua"},
      "shots": [{"name": "mud", "anim": "stand"}])") + more + "}]}";
    log.clear();
    auto kinds = se::ReadKinds(20, "Boars", text, &log);
    EXPECT(kinds.size() == 1 && log.empty(), "read (%zu lines)", log.size());
    se::SetKinds(kinds, &log);
    hod::ids::PackageDecl p;
    p.number = 20, p.folder = "Boars", p.has_ids = p.has_enemy_folder = true;
    hod::ids::Declared d;
    d.key = "DLL_Snort", hod::ids::Parse(kU1, &d.uuid), p.enemies.push_back(d);
    se::SetRecords({{56 + 19 * 10, "DLL_Snort", 20}}, {p}, &log);
    EXPECT(log.empty(), "it has its record");
    return kinds;
  };
  for (const bool with : {true, false}) {
    const auto kinds = make(with ? R"(, "death_anim": "fall")" : "");
    EXPECT(kinds[0]->death_anim == (with ? 1 : -1) && kinds[0]->anims[1].loop == !with && !kinds[0]->object, "it has to end");
    {   // it was just fading, twice its size, on its head: with a picture for its end it is seen, as big as it was, upright
      World w;
      g_w = &w;
      InstallBody();
      se::SetBrain(nullptr);
      Enemy e(w, "DLL_Snort");
      e.Init(), e.Activate(), e.Frame();
      const u32 part = w.m.R32(e.o + 696);
      w.m.W8(part + 15, 51), w.WF(part + 56, 2), w.WF(part + 80, 3);
      Invoke(se::SlotForTest(32), e.o);
      EXPECT(w.m.R8(part + 15) == (with ? 255 : 51) && w.F(part + 56) == 2 && w.F(part + 80) == (with ? 0 : 3), "faded to a fifth and dead: %d, turned %g", w.m.R8(part + 15), w.F(part + 80));
      e.End();
    }
    for (const float dt : {1 / 30.f, 1 / 60.f, 1 / 120.f}) {
      for (const bool air : {false, true}) {
        World w;
        g_w = &w;
        w.m.W32(0x828F5778 + 44, 0x1234);   // the heap of the shots
        InstallBody();
        Script brain;
        se::SetBrain(&brain);
        Enemy e(w, "DLL_Snort");
        e.Init(), e.Activate();
        const auto shots = [&] { return Invoke(se::SlotForTest(21), e.o), w.Count("shot"); };   // the game asks for its shots
        int thinks = 0;
        brain.think = [&](se::Body& b, float) { ++thinks, b.SetVelocity(60, b.vy()), b.Shoot(0, 180, 0), b.SetOpacity(20), b.SetScale(2); };
        w.m.W8(e.s + 293, air ? 1 : 0);
        w.WF(e.s + 132, air ? 90 : 0);
        e.Frame(dt);
        const u32 part = w.m.R32(e.o + 696), second = w.m.R32(w.m.R32(e.s + 264) + 4);
        EXPECT(thinks == 1 && w.F(e.s + 128) == 60 && w.m.R32(e.Sprite() + 68) == 9 && w.m.R8(second + 60), "it lives, walks and hurts");
        EXPECT(shots() == 1, "and shoots");
        w.log.clear();
        w.WF(e.s + 152, 0);
        e.Struck(0x1234);
        e.Die();
        EXPECT(w.Count("kill") == 1 && brain.Count("died") == 1, "counted once (%d)", w.Count("kill"));
        EXPECT(e.Shown() == with && !w.m.R8(second + 60), "only its body is still seen, and only with a picture for its end");
        if (with) EXPECT(w.m.R32(part) == 1 && w.m.R32(e.Sprite() + 68) == 0, "its picture, out of everybody's way");
        EXPECT(w.m.R8(e.s + 285) == (with ? 0 : 1), "with a picture it falls no more; without, the game lets it fall as ever");
        // the pictures' frames: no script, no second kill, no box, no shot
        w.log.clear();
        w.m.W8(part + 28, 0), w.m.W8(part + 40, 0);
        for (int i = 0; i < 5; ++i) {
          w.WF(e.s + 132, air ? 90.f + i : 0);
          w.WF(e.s + 88, w.F(e.s + 88) + 2);   // (a late place from another PC)
          const float x = w.F(e.s + 88);
          e.Frame(dt), e.Boxes();
          EXPECT(e.Shown() == with && w.F(e.s + 128) == 0 && w.F(e.s + 132) == (air && !with ? 90.f + i : 0) && w.F(e.s + 88) == x, "it doesn't walk; its fall is the game's, with a picture it has none (%g %g)",
                 w.F(e.s + 128), w.F(e.s + 132));
        }
        e.Struck(0x1234), e.Hit(0);
        EXPECT(thinks == 1 && !w.Count("kill") && !w.Count("box") && !shots() && !brain.Count("hurt") && brain.Count("died") == 1 && w.m.R8(e.s + 466) == 1,
               "dead is dead (%d thinks, %d boxes, %d shots)", thinks, w.Count("box"), w.Count("shot"));
        if (dt == 1 / 30.f) {   // the stage is left meanwhile
          e.End();
          EXPECT(se::Alive() == 0 && brain.Count("gone") == 1, "gone with the stage");
          continue;
        }
        w.playing = false;
        e.Frame(dt), e.Frame(dt), e.Frame(dt);
        EXPECT(!e.Shown() && !w.Count("kill"), "then it is gone");
        w.playing = true;
        w.WF(e.s + 152, 80);
        e.Reset(), e.Frame(dt);
        EXPECT(e.Shown() && thinks == 2 && w.m.R32(part) == 0 && w.m.R32(e.Sprite() + 68) == 9 && w.m.R32(second + 68) == 1 && w.m.R8(second + 60) && w.m.R8(e.s + 285) == 1, "started over it lives, falls, hurts and is hit again");
        e.End();
      }
    }
  }
  se::SetBrain(nullptr);
}

// 3. a boss with attack boxes, sounds and shots of its own
void King() {
  World w;
  g_w = &w;
  w.m.W32(kMap, 0x1000), w.m.W32(0x828F5778 + 44, 0x1234);
  const u32 stage = w.Text(std::string(255, 0));
  w.m.W32(hodsnd::kStageMgr, stage), w.m.W32(stage + hodsnd::kMgrFlags, hodsnd::kStageRunning), w.WF(stage + hodsnd::kMgrElapsed, 1);
  const u32 none = w.Text(std::string(64, 0));
  for (const u32 p : {hodsnd::kSbPtr, hodsnd::kWbPtr}) w.m.W32(p, none);
  InstallBody();
  Script brain;
  se::SetBrain(&brain);
  Enemy e(w, "DLL_King");
  EXPECT(e.o && w.m.R8(e.s + 236) == 1, "a boss from the start");
  e.Init(), e.Activate();
  const u32 parts = w.m.R32(e.o + 696);
  EXPECT(w.m.R32(e.o + 700) == parts + 2 * 132 && w.Count("picture") == 2 && w.m.R32(parts + 132) == 2, "a second part: the attack boxes' pictures");
  const u32 more = w.m.R32(e.o + 17440);
  EXPECT(w.m.R32(e.o + 17444) == more + 52 && w.m.R32(more + 4) == 1 && w.m.R8(more + 8) == 1 && !w.m.R8(more + 28) && w.F(more + 24) == 80, "its descriptor");
  const u32 second = w.m.R32(w.m.R32(e.s + 264) + 4);
  EXPECT(w.m.R32(e.Sprite() + 68) == 9 && w.m.R32(second + 68) == 1, "the body can be hit and hurts, the attack box only hurts");
  // its fight begins when a player is in its room
  const auto slot = [&](int n) { return Invoke(se::SlotForTest(n), e.o); };
  w.m.W8(e.o + 544, 3), w.m.W8(e.o + 545, 4);
  EXPECT(!slot(13) && !slot(14) && !slot(35), "nobody there");
  w.m.W8(e.o + 544, 4);
  EXPECT(slot(13) == 1 && !slot(14) && !slot(35), "a player in its room");
  w.m.W8(e.o + 544, 3);
  EXPECT(slot(13) == 1, "it stays so");
  // it looks, shoots, bites
  brain.think = [&](se::Body& b, float) {
    b.SetFacing(1);
    b.Play(1);
    b.Shoot(0, 180, 0), b.Shoot(1, 180, 0), b.Shoot(0, 1e300 * 1e300, 0);
    b.AttackBox(430, 700, 410, 720);
    float box[4];
    EXPECT(!b.PictureBox(1, box), "the picture's boxes come with the next frame");
  };
  w.log.clear();
  e.Frame();
  EXPECT(w.Count("bank") == 1 && w.Last("bank")->text == "DLC20:\\data\\sound\\VX_ENEMY_O_King", "its sounds are asked for");
  EXPECT(w.Count("sound") == 1 && w.Last("sound")->text == "VX_O_King_S01", "the shot's sound: %s", w.Last("sound") ? w.Last("sound")->text.c_str() : "none");
  EXPECT(w.m.R32(parts) == 1 && w.m.R32(parts + 132) == 3 && w.m.R32(parts + 48) == w.m.R32(parts + 132 + 48), "both parts bite, both the same way");
  EXPECT(w.m.R8(parts + 102) == 1, "it asked for its picture's boxes");
  EXPECT(!w.Count("shot"), "the shot waits for the game");
  EXPECT(slot(21) == e.o + 456 && w.Count("shot") == 1 && w.Last("shot")->b == 0x00010007, "the game makes it: once, its enemy the owner");
  EXPECT(w.m.R32(e.o + 460) == w.m.R32(e.o + 464), "nothing is left in the list for the game's own shots");
  (void)slot(21);
  EXPECT(w.Count("shot") == 1, "and only once");
  const u32 out = w.Text(std::string(64, 0));
  EXPECT(Invoke(se::SlotForTest(104), e.o, out) == 1 && w.F(out) == 410 && w.F(out + 4) == 700 && w.F(out + 8) == 430 && w.F(out + 12) == 720 &&
             w.m.R32(out + 24) == 0x40000001 && !Invoke(se::SlotForTest(104), e.o, out), "one attack box, left before right");
  // its picture's boxes, turned a quarter
  Invoke(se::SlotForTest(107), e.o);
  const u32 boxes = w.Alloc(32);
  for (u32 i = 0; i < 8; ++i) w.WF(boxes + 4 * i, static_cast<float>(i));
  w.m.W32(parts + 112, boxes), w.m.W32(parts + 116, boxes + 32), w.m.W32(parts + 120, boxes + 32), w.WF(parts + 80, 1.57079633f);
  brain.think = [&](se::Body& b, float) {
    float box[4];
    EXPECT(b.PictureBox(1, box) && std::abs(box[0] - 5) < 1e-4 && std::abs(box[1] + 6) < 1e-4 && std::abs(box[2] - 7) < 1e-4 && std::abs(box[3] + 4) < 1e-4,
           "box 1: %g %g %g %g", box[0], box[1], box[2], box[3]);
    EXPECT(!b.PictureBox(2, box), "there is no third");
    b.ShootOfGame(8, 24, 1, 5, 6, 7, 8);
  };
  w.log.clear();
  PPCContext c = NewContext(kStack + 0x10000);
  c.r3.u64 = e.o, c.f1.f64 = 1 / 60.f;
  se::SlotForTest(7)(c, w.m.base());
  EXPECT(!w.Count("bank"), "its sounds are asked for once a stage");
  const u32 list = w.m.R32(e.o + 460);
  EXPECT(w.m.R32(e.o + 464) == list + 60 && w.m.R32(list + 16) == 8 && w.m.R32(list + 20) == 24 && w.m.R32(list + 32) == 1 && w.F(list + 8) == 7 && !w.m.R32(list + 24),
         "a shot of the game goes into the game's list");
  // harmless: the body can still be hit, nothing of it hurts
  brain.think = [](se::Body& b, float) { b.SetTouch(false), b.SetAttackBoxes(false); };
  e.Frame();
  EXPECT(w.m.R32(e.Sprite() + 68) == 8 && w.m.R32(second + 68) == 0, "harmless: %X %X", w.m.R32(e.Sprite() + 68), w.m.R32(second + 68));
  brain.think = [](se::Body& b, float) { b.SetTouch(true), b.SetAttackBoxes(true); };
  e.Frame();
  EXPECT(w.m.R32(e.Sprite() + 68) == 9 && w.m.R32(second + 68) == 1, "and it hurts again");
  // hit and dead
  brain.think = nullptr;
  w.log.clear();
  e.Hit(60);
  EXPECT(w.Count("sound") == 1 && w.Last("sound")->text == "VX_O_King_S00", "its hurt sound");
  e.Die();
  EXPECT(w.Count("sub_82250AD8") == 1 && w.Last("sub_82250AD8")->a == 40 && w.Count("sound") == 1, "its death sound, a sound of the game");
  EXPECT(!w.m.R8(parts + 41) && !w.m.R8(parts + 132 + 41), "neither part is left");
  w.m.W8(e.o + 64, 1);
  EXPECT(slot(14) == 1 && slot(35) == 1, "the fight is over: the music, the stage");
  w.log.clear();
  brain.think = [](se::Body& b, float) { b.Shoot(0, 60, 0); };
  w.WF(e.s + 152, 80);
  e.Reset();
  EXPECT(w.m.R8(parts + 41) && w.m.R8(parts + 132 + 41) && w.m.R32(parts) == 0 && w.m.R32(parts + 132) == 2, "both again");
  EXPECT(!w.m.R8(e.o + 62) && !w.m.R8(e.o + 63) && !w.m.R8(e.o + 65), "its fight starts anew");
  e.End();
  EXPECT(se::Alive() == 0, "gone");
  // another stage at the same place in memory, where it is met later than it was last seen: its sounds are asked for again
  w.WF(stage + hodsnd::kMgrElapsed, 12);
  brain.think = nullptr;
  w.log.clear();
  Enemy again(w, "DLL_King");
  again.Init(), again.Activate(), again.Frame();
  EXPECT(w.Count("bank") == 1, "its sounds in a later stage (%d)", w.Count("bank"));
  Enemy second_king(w, "DLL_King");
  second_king.Init(), second_king.Activate(), second_king.Frame();
  EXPECT(w.Count("bank") == 1, "not for each of them");
  again.End(), second_king.End();
  se::SetBrain(nullptr);
}

// One enemy in two packages, whose mounts have other numbers than they
void Twins() {
  World w;
  g_w = &w;
  w.m.W32(kMap, 0x1000), w.m.W32(0x8291D9D4, 0x1234);
  InstallBody();
  for (const auto& [mount, package] : {std::pair{"DLC00", 45u}, std::pair{"DLC01", 77u}}) {
    Enemy e(w, "DLL_Twin", 400, 735, 80, mount);
    EXPECT(e.o, "%s: it is made", mount);
    if (!e.o) continue;
    PPCContext c = NewContext(kStack + 0x10000);
    e.Init();
    EXPECT(w.Last("picture") && w.Last("picture")->text == std::string(mount) + ":data/enemy/twin/p_twin.opd", "package %u: its own picture", package);
    e.End();
  }
  Enemy none(w, "DLL_Twin", 400, 735, 80, "DLC02");
  EXPECT(!none.o, "a third package's record of the name is no script enemy");
}

// Of what kinds its body and its attack boxes hurt: the words of the game's boxes, on, off, on again and in a new life
void Elements() {
  World w;
  g_w = &w;
  w.m.W32(kMap, 0x1000), w.m.W32(0x8291D9D4, 0x1234);
  std::vector<std::string> log;
  const std::string king = "\"attack_box\": true, \"boss\": true", kinds = "\"record\": \"DLL_King\", \"touch_element\": [\"slash\", \"poison\"], \"attack_element\": [\"stone\"], ";
  std::string json = kGood;
  json.replace(json.find(king), king.size(), kinds + king);
  auto mine = se::ReadKinds(20, "Boars", json, &log);
  EXPECT(mine.size() == 3 && log.size() == 1 && mine[2]->touch_element == 0x4020 && mine[2]->attack_element == 0x8000 && !mine[0]->touch_element && !mine[0]->attack_element,
         "read; left out: of no kind");
  for (const char* key : {"touch_element", "attack_element"})
    for (const char* bad : {"\"fire\"", "[\"Fire\"]", "[\"fire\", 1]", "{}", "true"}) {
      std::vector<std::string> why;
      std::string t = kGood;
      t.replace(t.find(king), king.size(), std::string("\"") + key + "\": " + bad + ", " + king);
      EXPECT(se::ReadKinds(20, "Boars", t, &why).size() == 2 && why.size() == 2 && (why[0] + why[1]).find(key) != std::string::npos, "%s: %s is refused", key, bad);
    }
  se::SetKinds(mine, &log);
  se::SetRecords({{56 + 19 * 10 + 2, "DLL_King", 20}}, {}, &log);
  InstallBody();
  Script brain;
  se::SetBrain(&brain);
  {
    Enemy e(w, "DLL_King");
    e.Init(), e.Activate(), e.Frame();
    const u32 body = e.Sprite() + 68, bite = w.m.R32(w.m.R32(e.s + 264) + 4) + 68, out = w.Text(std::string(64, 0));
    EXPECT(w.m.R32(body) == 0x4029 && w.m.R32(bite) == 0x8001 && w.m.R32(e.s + 62460) == 0x40000000, "%X %X", w.m.R32(body), w.m.R32(bite));
    brain.think = [](se::Body& b, float) { b.SetTouch(false), b.SetAttackBoxes(false), b.AttackBox(410, 700, 430, 720); };
    e.Frame();
    EXPECT(w.m.R32(body) == 8 && !w.m.R32(bite), "harmless: of no kind either: %X %X", w.m.R32(body), w.m.R32(bite));
    EXPECT(Invoke(se::SlotForTest(104), e.o, out) == 1 && w.m.R32(out + 24) == 0x40008001, "the script's own box: %X", w.m.R32(out + 24));
    brain.think = [](se::Body& b, float) { b.SetTouch(true), b.SetAttackBoxes(true); };
    e.Frame();
    EXPECT(w.m.R32(body) == 0x4029 && w.m.R32(bite) == 0x8001, "and it hurts again: %X %X", w.m.R32(body), w.m.R32(bite));
    brain.think = [](se::Body& b, float) { b.SetAttackBoxes(false); };
    e.Frame();
    brain.think = nullptr;
    e.Die(), w.WF(e.s + 152, 80), e.Reset();
    EXPECT(w.m.R32(body) == 0x4029 && w.m.R32(bite) == 0x8001, "a new life: %X %X", w.m.R32(body), w.m.R32(bite));
    e.End();
  }
  se::SetBrain(nullptr);
}

void Others() {
  World w;
  g_w = &w;
  w.m.W32(kMap, 0x1000);
  g_lines.clear();
  se::SetLog([](const std::string& l) { g_lines.push_back(l); });
  InstallBody();
  // two kinds and two of a kind on one body, no brain: they stand, can be hit and die
  Enemy a(w, "DLL_Snort"), b(w, "DLL_Ghost", 100, 200), c(w, "DLL_Snort", 50, 60);
  for (Enemy* e : {&a, &b, &c}) e->Init(), e->Activate(), e->Frame();
  EXPECT(w.m.R32(a.o) == w.m.R32(b.o), "one table for all kinds");
  EXPECT(w.Count("picture") == 3 && w.Str(w.m.R32(b.s + 48)) == "DLL_Ghost", "each with its own picture and name");
  EXPECT(w.m.R8(b.s + 285) == 0 && w.Count("collision") == 4, "the ghost floats, without a box");
  EXPECT(w.m.R32(b.Sprite() + 64) == 0, "its pictures look right already");
  EXPECT(w.m.R32(b.Sprite() + 68) == 8 && w.m.R32(b.s + 62460) == 0x40000000, "it can be hit and doesn't hurt on touch");
  EXPECT(w.m.R32(a.Sprite() + 68) == 9 && w.m.R32(a.s + 62460) == 0x40000000, "the other does");
  a.Hit(5), a.Die();
  EXPECT(!a.Shown() && b.Shown() && c.Shown() && w.Count("kill") == 1, "only the one that died");
  // a script that ends its enemy
  Script brain;
  se::SetBrain(&brain);
  brain.think = [](se::Body& body, float) { body.Kill(), body.SetVelocity(9, 9); };
  c.Frame();
  EXPECT(w.Count("kill") == 2 && w.m.R8(c.s + 466) == 1 && brain.Count("died") == 1 && !c.Shown(), "Kill: the game's own death (%d, %d, %d, %d)", w.Count("kill"), w.m.R8(c.s + 466),
         brain.Count("died"), c.Shown());
  c.Frame();
  EXPECT(w.Count("kill") == 2 && brain.Count("died") == 1, "once");
  w.log.clear();
  c.Boxes();
  EXPECT(!w.Count("box"), "and nobody hits it any more");
  w.log.assign(2, {"kill"});
  Enemy d(w, "DLL_Snort");
  d.Init(), d.Activate();
  brain.start = [](se::Body& body) { body.SetHp(-1); };
  brain.log.clear();
  d.Frame();
  EXPECT(w.Count("kill") == 3 && brain.Count("died") == 1, "no HP in its first call");
  for (Enemy* e : {&a, &b, &c, &d}) e->End();
  EXPECT(se::Alive() == 0, "all gone");
  // no memory: no enemy, and it is said; another launch: no functions
  w.refuse_from = 17600;
  w.answer["load"] = 0;
  const u32 s = w.strings;
  (void)s;
  w.m.Map(kStack + 0x20000, 0x1000);
  {
    const u32 st = w.next;
    w.next += 0x10000;
    w.live[st] = kStandinBytes;
    Invoke(&openhod_port_sub_82250B78, st, w.Text("DLC20:\\dll\\enemy\\DLL_Snort.dll"), w.Text("DLC20"));
    EXPECT(!w.m.R32(st + kObjectAt) && g_lines.size() == 1, "no memory: left to the game's own refusal (%zu lines)", g_lines.size());
  }
  w.refuse_from = ~0u;
  g_thunks_left = 100;
  InstallBody();
  Enemy f(w, "DLL_Snort");
  EXPECT(!f.o && g_lines.size() == 2, "no functions: no enemy (%zu lines)", g_lines.size());
  g_thunks_left = ~0u;
  InstallBody();
  Enemy g(w, "DLL_Snort");
  brain.log.clear();
  brain.start = nullptr, brain.think = nullptr;
  g.Init(), g.Activate(), g.Frame();
  InstallBody();   // (the game was started again: the old one's memory is gone)
  EXPECT(g.o && brain.Count("gone") == 1 && se::Alive() == 0, "a new launch forgets the last one's enemies");
  se::SetBrain(nullptr);
}

// 5. copies of DLC enemies on the official module (scriptenemy/dlccopy.h): made by the same constructor, beside the official one
std::vector<std::string> g_acts;   // what a copy's script, and the module's own functions, were asked
bool g_script_ok = true;
const char* g_script_says = nullptr;
struct FakeScript : hodexe::Script {
  std::string name;
  std::shared_ptr<void> born() override {
    g_acts.push_back("born " + name);
    return std::shared_ptr<void>(new int(0), [n = name](void* p) { delete static_cast<int*>(p), g_acts.push_back("gone " + n); });
  }
  bool step(void*, uint8_t*, void*, hodai::Host& h, bool, double, double*, double*) override {
    if (g_script_says) h.say(g_script_says);
    return g_acts.push_back("step " + name), g_script_ok;
  }
  void pass(void*, double) override {}
};
std::shared_ptr<hodexe::Script> LoadFake(const char* record, const std::string& json, std::string* why) {
  if (json.find("broken") != std::string::npos) return *why = "a mistake", nullptr;
  auto s = std::make_shared<FakeScript>();
  s->name = record;
  return s;
}
// the module's own table: its think, and the slots a copy has its own functions in
void ZombiSlot(PPCContext& ctx, uint8_t*) {
  const u32 n = (ctx.ctr.u32 - kModuleFn - 0x3000) / 4;
  g_acts.push_back("module " + std::to_string(n));
  ctx.r3.u64 = n == 21 ? ctx.r3.u32 + 456 : n == 11 ? 0x1111 : n == 12 ? 7 : n == 92 ? ZombiPaths() : 0;
}
void ZombiThink(PPCContext&, uint8_t*) { g_acts.push_back("own think"); }
u32 g_copy_thunks = ~0u;
void InstallCopies() {
  u32 n = 0;
  se::dlccopy::Install([&](PPCFunc* f) -> uint32_t { return n < g_copy_thunks ? (g_copy_fns[n] = f, kCopyThunk + 4 * n++) : 0; });
}
std::string Hex(const std::string& s) {
  std::string out;
  for (const unsigned char c : s) out += "0123456789abcdef"[c >> 4], out += "0123456789abcdef"[c & 15];
  return out;
}
std::string CopyLine(const std::string& record, const std::string& json) { return "dlccopy " + record + " " + Hex(json) + "\n"; }
u32 CallSlot(World& w, u32 object, u32 slot, double f1 = 0) {
  PPCContext c = NewContext(kStack + 0x10000);
  c.r3.u64 = object, c.f1.f64 = f1;
  c.ctr.u64 = w.m.R32(w.m.R32(object) + 4 * slot);
  gen_harness::Resolve(c.ctr.u32)(c, w.m.base());
  EXPECT(c.r1.u32 == kStack + 0x10000, "slot %u: the stack is elsewhere afterwards", slot);
  return c.r3.u32;
}
bool Did(std::initializer_list<const char*> want) {
  const bool same = std::equal(g_acts.begin(), g_acts.end(), want.begin(), want.end(), [](const std::string& a, const char* b) { return a == b; });
  if (!same)
    for (const auto& a : g_acts) std::printf("  did: %s\n", a.c_str());
  g_acts.clear();
  return same;
}
void Copies(u32 moved) {
  g_moved = moved;
  namespace dc = se::dlccopy;
  static std::vector<std::string> said;
  said.clear();
  World w;
  g_w = &w;
  w.m.Map(ZombiImage(), 0x80000);
  w.m.W32(kMap, 0x1000);
  w.m.W32(0x8291D9D4, 0x1000);   // (the table of mounted packages)
  for (u32 i = 0; i < 309; ++i) w.m.W32(ZombiVt() + 4 * i, i == 7 ? ZombiThinkAt() : kModuleFn + 0x3000 + 4 * i);
  std::strcpy(reinterpret_cast<char*>(w.m.At(ZombiPaths())), "data/enemy/DLL_FCzombi/p_FCzombi.opd");
  std::strcpy(reinterpret_cast<char*>(w.m.At(ZombiPaths() + 0x100)), "DLL_FCzombi");
  w.answer["load"] = 0x5555, w.answer["zombi"] = 1;
  dc::SetLog([](const std::string& line) { said.push_back(line); });
  InstallCopies();
  const std::string good = R"({"base": "DLL_FCzombi", "dlc": 45, "module": "DLL_Own1C", "mode": 1, "id": "copy", "lua": "x", "gravity": 1.5, "boss": true,
    "paths": [["data/enemy/DLL_FCzombi/p_FCzombi.opd", "data/enemy/DLL_Own1C/pown1c.opd"]]})";
  // the lines, before there is a script engine and with one
  auto log = dc::SetText(CopyLine("DLL_Ab12C", good));
  EXPECT(dc::Count() == 1 && log.size() == 2 && log[0].find("no script engine") != std::string::npos, "no script engine: its base's own AI, with a line");
  dc::SetScriptLoader(&LoadFake);
  const std::string base = R"({"base": "DLL_FCzombi", "dlc": 45)";
  struct Bad { std::string line; const char* says; };
  const Bad bad[] = {{"dlccopy DLL_Bad1", "damaged"}, {"dlccopy DLL_Bad1 7", "damaged"}, {"dlccopy DLL_Bad1 7g", "damaged"}, {CopyLine("DLL_Bad1", "[]"), "damaged"},
                     {CopyLine("zombi.190", good), "record"}, {CopyLine("DLL_Bad1", R"({"base": "DLL_Nobody", "dlc": 4})"), "no copy of a DLC enemy"},
                     {CopyLine("DLL_Bad1", R"({"base": "DLL_FCzombi"})"), "which DLC"}, {CopyLine("DLL_Bad1", base + R"(, "gravity": 9})"), "gravity"},
                     {CopyLine("DLL_Bad1", base + R"(, "gravity": "2"})"), "gravity"}, {CopyLine("DLL_Bad1", base + R"(, "boss": 1})"), "boss"},
                     {CopyLine("DLL_Bad1", base + R"(, "box": [1, 2, 3]})"), "box"}, {CopyLine("DLL_Bad1", base + R"(, "bank": ["../x", 1]})"), "sound bank"},
                     {CopyLine("DLL_Bad1", base + R"(, "bank": ["Tag12", 0]})"), "sound bank"}, {CopyLine("DLL_Bad1", base + R"(, "mode": 3})"), "mode"},
                     {CopyLine("DLL_Bad1", base + R"(, "module": "../x"})"), "module"}, {CopyLine("DLL_Bad1", base + R"(, "paths": [["a", "b"]]})"), "path"},
                     {CopyLine("DLL_Bad1", base + R"(, "paths": [["data/enemy/a/p.opd", "data/enemy/../p.opd"]]})"), "path"}};
  for (const Bad& b : bad) {
    log = dc::SetText(b.line);
    EXPECT(dc::Count() == 0 && log.size() == 1 && log[0].find(b.says) != std::string::npos, "%s: %s", b.says, log.empty() ? "nothing said" : log[0].c_str());
  }
  std::string text = "clone zombi.190 1 0 -\r\n" + CopyLine("DLL_Ab12C", good) + CopyLine("DLL_Ab12D", R"({"base": "DLL_FCzombi", "dlc": 45})") + CopyLine("DLL_Ab12D", good) +
                     CopyLine("DLL_NoDlc", R"({"base": "DLL_FCzombi", "dlc": 46})") + CopyLine("DLL_Broke", R"({"base": "DLL_FCzombi", "dlc": 45, "mode": 2, "lua": "broken"})") + "uuid x y\n";
  log = dc::SetText(text);
  EXPECT(dc::Count() == 4 && log.size() == 3 && log[0].find("a second line") != std::string::npos && log[1].find("a mistake") != std::string::npos && log[2].find("4 on the official") != std::string::npos,
         "four copies: %zu, %zu lines", dc::Count(), log.size());
  // the files in a package that nothing has to run (the DLC check at the launch), read from the text alone
  dc::SetText("");
  EXPECT(dc::ModuleFiles(text) == (std::set<std::string>{"dll_own1c.dll", "dll_ab12d.dll", "dll_nodlc.dll", "dll_broke.dll"}) && dc::Count() == 0, "their module files: %zu", dc::ModuleFiles(text).size());
  EXPECT(dc::ModuleFiles("").empty() && dc::ModuleFiles("clone zombi.190 1 0 -\nuuid x y\n").empty(), "other lines: none");
  for (const Bad& b : bad) EXPECT(dc::ModuleFiles(b.line).empty(), "a refused line frees no file: %s", b.says);
  dc::SetText(text);

  // side by side: the official one, a copy with all of its own, one with nothing but its record
  g_acts.clear();
  Enemy official(w, "DLL_FCzombi", 100, 735, 80, "DLC00"), copy(w, "DLL_Ab12C"), plain(w, "DLL_Ab12D");
  std::vector<std::string> loads;
  for (const Call& c : w.log)
    if (c.fn == "load") loads.push_back(c.text);
  EXPECT(loads == (std::vector<std::string>{"DLC00:\\dll\\enemy\\DLL_FCzombi.dll", "DLC00:\\dll\\enemy\\DLL_FCzombi.dll", "DLC00:\\dll\\enemy\\DLL_FCzombi.dll"}), "all three load the official module");
  EXPECT(official.o && copy.o && plain.o && dc::Alive() == 2, "two are copies: %zu", dc::Alive());
  const u32 vt = w.m.R32(copy.o);
  EXPECT(w.m.R32(official.o) == ZombiVt() && vt != ZombiVt() && w.m.R32(plain.o) != vt && w.m.R32(plain.o) != ZombiVt(), "each its own table, the official one the module's");
  int other = 0;
  for (u32 i = 0; i < 309; ++i) other += w.m.R32(vt + 4 * i) != w.m.R32(ZombiVt() + 4 * i);
  EXPECT(other == 6, "six of 309 entries are other ones: %d", other);
  EXPECT(w.Str(w.m.R32(copy.o + 56)) == "DLL_Ab12C" && w.Str(w.m.R32(official.o + 56)) == "DLL_FCzombi", "its record's name");
  std::string path;
  u32 own = 0;
  EXPECT(dc::Of(copy.o, &path, &own) && path == "dll/enemy/dll_own1c.dll" && own == ZombiVt() && !dc::Of(official.o, &path, &own) && !dc::Of(0, &path, &own), "what a mod's line names it by: %s", path.c_str());
  {   // online (desync_game.cpp KindOf): which DLC enemy it is a copy of, by the think of its own table
    const char* of = nullptr;
    u32 think = 0;
    int mode = -1;
    EXPECT(se::DlcCopy(copy.o, w.m.R32(vt + 28), &of, &think, &mode) && std::string(of) == "DLL_FCzombi" && think == ZombiThinkAt() - g_moved && mode == 1, "a copy beside its script");
    EXPECT(se::DlcCopy(plain.o, w.m.R32(w.m.R32(plain.o) + 28), &of, &think, &mode) && mode == 0, "a plain copy");
    EXPECT(!se::DlcCopy(official.o, ZombiThinkAt(), &of, &think, &mode) && !se::DlcCopy(official.o, w.m.R32(vt + 28), &of, &think, &mode) &&
               !se::DlcCopy(copy.o, ZombiThinkAt(), &of, &think, &mode) && !se::DlcCopy(0, 0, &of, &think, &mode), "an official one, or a think that is another's: none");
    namespace dk = online::game::dlckinds;
    for (const dk::Kind& k : dk::kKinds) {
      const int i = hodlc::base_index(k.name);
      EXPECT(i >= 0 && hodlc::kBases[i].think == k.think && dk::ByThink(k.think) == &k, "%s: its module's think", k.name);
    }
    for (const char* name : dk::kFixed) EXPECT(hodlc::base_index(name) >= 0, "%s", name);
    for (const char* name : dk::kBig) EXPECT(hodlc::base_index(name) >= 0, "%s", name);
    EXPECT(!dk::ByThink(0) && !dk::ByThink(0x88B11A08), "R. Medusa asks for the host: none of them");
  }
  g_acts.clear();
  EXPECT(CallSlot(w, copy.o, 12) == 1 && Did({}), "a boss as it says");
  EXPECT(CallSlot(w, plain.o, 12) == 7 && CallSlot(w, official.o, 12) == 7 && Did({"module 12", "module 12"}), "else as its base");
  EXPECT(w.Str(CallSlot(w, copy.o, 92)) == "data/enemy/DLL_Own1C/pown1c.opd" && CallSlot(w, plain.o, 92) == ZombiPaths() && CallSlot(w, official.o, 92) == ZombiPaths() && Did({"module 92", "module 92", "module 92"}), "its own picture");
  CallSlot(w, official.o, 7, 1 / 60.), CallSlot(w, plain.o, 7, 1 / 60.);
  EXPECT(Did({"own think", "own think"}), "no script: its base's think");
  CallSlot(w, copy.o, 7, 1 / 60.), CallSlot(w, copy.o, 7, 1 / 60.);
  EXPECT(Did({"own think", "born DLL_Ab12C", "step DLL_Ab12C", "own think", "step DLL_Ab12C"}), "beside its own AI");
  {   // a second one of the record: the same table, a life of its own
    Enemy twin(w, "DLL_Ab12C");
    EXPECT(w.m.R32(twin.o) == vt && dc::Alive() == 3, "a twin");
    g_acts.clear();
    CallSlot(w, twin.o, 7, 1 / 60.);
    EXPECT(Did({"own think", "born DLL_Ab12C", "step DLL_Ab12C"}), "its own script's life");
    CallSlot(w, twin.o, 10);
    EXPECT(Did({"module 10", "gone DLL_Ab12C"}) && w.m.R32(twin.o) == ZombiVt() && dc::Alive() == 2, "it ends in the module's own way");
  }
  {   // me:say: a line each in the game's log, 200 a launch
    char line[64];
    std::snprintf(line, sizeof line, "ai %08X: I see 50%% %%s", copy.o);
    g_script_says = "I see 50% %s";
    said.clear();
    CallSlot(w, copy.o, 7, 1 / 60.), CallSlot(w, plain.o, 7, 1 / 60.);
    EXPECT(said == std::vector<std::string>{line}, "its line, none for one without a script: %s", said.empty() ? "nothing" : said[0].c_str());
    for (int i = 0; i < 300; ++i) CallSlot(w, copy.o, 7, 1 / 60.);
    EXPECT(said.size() == 201 && said[199] == line && said[200].find("more says") != std::string::npos, "200 lines, then one that says so: %zu", said.size());
    g_script_says = nullptr, g_acts.clear();
  }
  g_script_ok = false;
  CallSlot(w, copy.o, 7, 1 / 60.), CallSlot(w, copy.o, 7, 1 / 60.);
  EXPECT(Did({"own think", "step DLL_Ab12C", "gone DLL_Ab12C", "own think"}), "a script that breaks: its base's AI goes on");
  g_script_ok = true;
  // (settings read again while they live: they stay what they are)
  dc::SetText("");
  EXPECT(dc::Count() == 0 && CallSlot(w, copy.o, 12) == 1 && dc::Of(copy.o, &path, &own), "one that is there keeps what it was made with");
  Enemy after(w, "DLL_Ab12C");
  EXPECT(w.m.R32(after.o) == ZombiVt() && w.Last("load")->text == "DLC20:\\dll\\enemy\\DLL_Ab12C.dll", "no line: as before");
  dc::SetText(text);
  g_acts.clear();
  CallSlot(w, copy.o, 0), CallSlot(w, plain.o, 307);
  EXPECT(Did({"module 0", "module 307"}) && dc::Alive() == 0, "the other two ends");

  // its own sounds: the bank is asked for once a stage, also where the next stage is at the same place in memory and the copy
  // is met later there than the last one was seen (the game unloads the banks with the stage)
  {
    dc::SetText(CopyLine("DLL_Ab12E", R"({"base": "DLL_FCzombi", "dlc": 45, "bank": ["Ab12E", 2]})"));
    const auto code_is = [&](u32 a, u32 word) { return w.m.W32(a, word), true; };   // (the game's sound code, as the engine looks for it)
    hodsnd::code_ok(code_is);
    constexpr u32 stage = kHeap + 0xF00000;
    w.m.W32(hodsnd::kStageMgr, stage), w.m.W32(stage + hodsnd::kMgrFlags, hodsnd::kStageRunning);
    for (const float met : {1.f, 12.f, 40.f}) {
      w.WF(stage + hodsnd::kMgrElapsed, met);
      w.log.clear();
      Enemy one(w, "DLL_Ab12E"), two(w, "DLL_Ab12E");
      for (int i = 0; i < 3; ++i) CallSlot(w, one.o, 7, 1 / 60.), CallSlot(w, two.o, 7, 1 / 60.);
      EXPECT(w.Count("bank") == 1 && w.Last("bank")->text == "DLC20:\\data\\sound\\VX_ENEMY_Ab12E", "a stage met at %g s: its sounds are asked for once (%d)", met, w.Count("bank"));
      CallSlot(w, one.o, 10);
      Enemy later(w, "DLL_Ab12E");
      CallSlot(w, later.o, 7, 1 / 60.);
      EXPECT(w.Count("bank") == 1, "not again for one made later beside another (%d)", w.Count("bank"));
      CallSlot(w, two.o, 10), CallSlot(w, later.o, 10);
      EXPECT(dc::Alive() == 0, "the stage is over");
    }
    dc::SetText(text);
    g_acts.clear();
  }

  // what there is no module for, or another one
  said.clear();
  w.log.clear();
  Enemy lost(w, "DLL_NoDlc"), again(w, "DLL_NoDlc");
  EXPECT(!lost.o && !again.o && !w.Count("load") && (moved ? said.empty() : said.size() == 1 && said[0].find("package 46") != std::string::npos), "without its DLC: no enemy, one line in a run (%zu)", said.size());
  w.m.W32(ZombiVt() + 28, ZombiThinkAt() + 4);
  said.clear();
  Enemy strange(w, "DLL_Ab12C");
  EXPECT(w.m.R32(strange.o) == ZombiVt() && said.size() == 1 && dc::Alive() == 0, "a module OpenHoD does not know: it runs as its base, with a line");
  w.m.W32(ZombiVt() + 28, ZombiThinkAt());
  g_copy_thunks = 5;
  InstallCopies();
  said.clear();
  Enemy none(w, "DLL_Ab12C");
  EXPECT(w.m.R32(none.o) == ZombiVt() && said.size() == 1, "no room for its functions: as its base, with a line");
  g_copy_thunks = ~0u;
  InstallCopies();
  Enemy fresh(w, "DLL_Ab12C");
  EXPECT(dc::Alive() == 1 && w.m.R32(fresh.o) != vt, "another launch: guest memory of its own");
  InstallCopies();
  EXPECT(dc::Alive() == 0, "a new launch forgets them");
  dc::SetText("");
  dc::SetLog(nullptr), dc::SetScriptLoader(nullptr);
}

}  // namespace

// "hangs": it starts in the air where the level put it. No gravity in the game's object from its set-up on (the game's first rule for the
// floor asks for that, 82240CB0), and the port of the second one (82240970, wideplace_ports.cpp) is told so. Its walls and its box are as ever
void Hanging() {
  std::vector<std::string> log;
  for (const char* more : {"", R"(, "hangs": false)", R"(, "hangs": true)"}) {
    const bool hangs = std::strstr(more, "true") != nullptr;
    const std::string text = std::string(R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "snort", "sprite": "data/enemy/snort/p_snort1.opd",
      "box": [-10, -30, 10, 1], "gravity": true, "anims": [{"name": "stand"}], "record": "DLL_Snort", "script": {"file": "ai.lua"})") + more + "}]}";
    log.clear();
    const auto kinds = se::ReadKinds(20, "Boars", text, &log);
    EXPECT(kinds.size() == 1 && log.empty() && kinds[0]->hangs == hangs && kinds[0]->gravity, "read%s", more);
    se::SetKinds(kinds, &log);
    hod::ids::PackageDecl p;
    p.number = 20, p.folder = "Boars", p.has_ids = p.has_enemy_folder = true;
    hod::ids::Declared d;
    d.key = "DLL_Snort", hod::ids::Parse(kU1, &d.uuid), p.enemies.push_back(d);
    se::SetRecords({{56 + 19 * 10, "DLL_Snort", 20}}, {p}, &log);
    World w;
    g_w = &w;
    InstallBody();
    Script brain;
    bool falls = false, asked = false;
    brain.think = [&](se::Body& b, float) { falls = b.gravity(), asked = true; };
    se::SetBrain(&brain);
    Enemy e(w, "DLL_Snort");
    e.Init();
    EXPECT(se::Hangs(e.s) == hangs && !se::Hangs(e.s + 4) && !se::Hangs(0), "the game's object is known%s", more);
    EXPECT(w.m.R8(e.o + 553) == !hangs, "gravity after its set-up%s: %d", more, w.m.R8(e.o + 553));
    e.Activate(), e.Frame();
    EXPECT(asked && falls == !hangs && w.m.R8(e.o + 553) == !hangs, "gravity in its first think%s: %d", more, falls);
    EXPECT(w.m.R32(e.o + 668) == static_cast<u32>(-10), "its box%s", more);
    brain.think = [&](se::Body& b, float) { b.SetGravity(true); };
    e.Frame();
    EXPECT(w.m.R8(e.o + 553) == 1, "its script turns it on%s", more);
    e.Die(), e.Reset();   // (a new life: as at the start)
    EXPECT(w.m.R8(e.o + 553) == !hangs && se::Hangs(e.s) == hangs, "gravity after it starts over%s: %d", more, w.m.R8(e.o + 553));
    e.End();
    EXPECT(!se::Hangs(e.s), "gone%s", more);
    se::SetBrain(nullptr);
  }
  log.clear();
  EXPECT(se::ReadKinds(20, "Boars", R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "snort", "sprite": "data/enemy/snort/p_snort1.opd",
      "anims": [{"name": "stand"}], "hangs": 1}]})", &log).empty() && log.size() == 1 && log[0].find("hangs") != std::string::npos, "a number is refused");
}

int main() {
  gen_harness::g_resolve = &Resolve;
  Kinds();
  SameAsOriginal();
  Life();
  King();
  Twins();
  Others();
  Copies(0);
  Copies(0x80100000u - 0x88400000u);   // (its module moved, as the second of two big DLC bosses)
  Elements();
  PartsLife();
  Barrel();   // (last: it sets the kinds anew)
  DeathPicture();
  Hanging();
  std::printf("test_scriptenemy_game: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
