// OpenHoD: a script enemy's shot in the game's own code (gen/scriptenemy_shotgame.inc: a DLC shot's constructor, set-up, frame,
// map contact, hits, release and end), with OpenHoD's copy of the constructor (items/items_walks.cpp) and its own object
// (scriptenemy/shot.cpp). What those functions call is a fake here: the heap, strings, sprites, the map, the box list.
//
// 1. A shot with a module: the copy and the original make the same calls and leave the same memory.
// 2. A script enemy's: no module is loaded and no list asked, its picture comes from its enemy's package, the game moves it by
//    its own speed, a wall or a player's body ends it, its enemy's own body does not, the game removes it and nothing is left.
// 3. No memory: the game takes the shot away again.
// 4. A mod's shots (scriptenemy/modshots.cpp), an enemy's and a skill's, by both constructors.
#include "gen_harness.h"

#include <algorithm>
#include <bit>
#include <map>
#include <string>

#include "../items/items_shots.h"
#include "../scriptenemy/kinds.h"
#include "../scriptenemy/modshots.h"
#include "../ports/solids.h"
#include "../scriptenemy/shot.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace se = hod::scriptenemy;

namespace {
constexpr u32 kHeap = 0x40000000, kText = 0x42000000, kStrings = 0x43000000, kStack = 0x70000000, kScratch = 0x44000000;
constexpr u32 kThunk = 0x8C000000, kSpriteVt = 0x8D000000, kSpriteFn = 0x8D010000, kModuleFn = 0x8E000000, kFactory = 0x8E100000;
constexpr u32 kWrapperVt = 0x821EA188, kRegistry = 0x8291D9C4, kObjects = 0x8291D9F0, kMap = 0x8291D918;
constexpr u32 kEnemy = 0x00010007, kPlayer = 0x00020002;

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
  std::map<u32, u32> live;
  std::map<std::string, u32> answer;
  u32 next = kHeap, strings = kStrings, text = kText, refuse_from = ~0u;
  World() {
    m.Map(0, 0x1000), m.Map(0x82000000, 0x980000), m.Map(kHeap, 0x100000), m.Map(kText, 0x10000), m.Map(kStrings, 0x100000);
    m.Map(kStack, 0x20000), m.Map(kSpriteVt, 0x1000), m.Map(kScratch, 0x20000);
    for (u32 o = 0; o < 0x400; o += 4) m.W32(kSpriteVt + o, kSpriteFn + o);
    static const u32 kVt[] = {0x8248E170, 0x825BD7C0, 0x8248EC38, 0x8248F758, 0x82482128, 0x8248FAF8, 0x825F4170, 0x824823A0, 0x825F4170, 0x824911C0, 0x82484788, 0x825F4170,
                              0x82490CF0, 0x825F4168, 0x825DAC08, 0x825DAC08, 0x825F4170, 0x825F4170, 0x82492F20, 0x82486138, 0x82486168, 0x825C3D48, 0x8248D988, 0x8248D978,
                              0x8248F878, 0x824901E8, 0x82490310, 0x82490B28, 0x824843C8, 0x82484180, 0x8248FAC0, 0x82490FC0, 0x82491040, 0x824910C0, 0x82491140, 0x82486198};
    for (u32 i = 0; i < 36; ++i) m.W32(kWrapperVt + 4 * i, kVt[i]);
    m.W32(0x828F5778 + 44, 0x1234);
    m.W32(0x821E00A0, std::bit_cast<u32>(360000.f));   // (the exe's: no shot is faster than 600 pixels a second)
    // the table of the game's objects: handle, object; the object's flags at +8 (2: a player, 4: an enemy)
    const u32 mgr = kScratch, table = kScratch + 0x1000;
    m.W32(kObjects, mgr), m.W32(mgr + 172, table);
    for (const auto& [handle, flags] : {std::pair{kEnemy, 4u}, std::pair{kPlayer, 2u}}) {
      const u32 at = table + (handle & 0xFFFF) * 16, obj = kScratch + 0x800 + (flags << 4);
      m.W32(at, handle), m.W32(at + 4, obj), m.W32(obj + 8, flags);
    }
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
    if (n >= refuse_from && n != 460) return 0;
    const u32 at = next;
    next += (n + 0x3F) & ~0xFu;
    std::memset(m.At(at), 0xCD, n);
    live[at] = n;
    return at;
  }
  void Free(u32 a) {
    if (a) EXPECT(live.erase(a), "%08X is freed and was not allocated", a);
  }
};
World* g_w = nullptr;
PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
void Note(const char* fn, PPCContext& c, std::string text = {}) {
  g_w->log.push_back({fn, c.r3.u32, c.r4.u32, c.r5.u32, c.r6.u32, std::move(text)});
}
std::string Get(u32 s) { return g_w->m.R32(s + 24) >= 16 ? g_w->Str(g_w->m.R32(s + 4)) : g_w->Str(s + 4); }
void Set(u32 s, const std::string& t) {
  const u32 at = g_w->strings;
  g_w->strings += static_cast<u32>(t.size() + 16) & ~7u;
  std::memcpy(g_w->m.At(at), t.c_str(), t.size() + 1);
  g_w->m.W32(s + 4, at), g_w->m.W32(s + 20, static_cast<u32>(t.size())), g_w->m.W32(s + 24, 255);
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
SAVE(17) SAVE(20) SAVE(22) SAVE(23) SAVE(24) SAVE(25) SAVE(26) SAVE(27) SAVE(28) SAVE(29)
extern "C" REX_FUNC(rexshim_memcpy) { std::memmove(g_w->m.At(ctx.r3.u32), g_w->m.At(ctx.r4.u32), ctx.r5.u32); }
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = g_w->Alloc(ctx.r4.u32); }
extern "C" REX_FUNC(sub_825FC588) { g_w->Free(ctx.r3.u32); }
extern "C" REX_FUNC(sub_82441500) { ctx.r3.u64 = g_w->Alloc(ctx.r3.u32); }
extern "C" REX_FUNC(sub_8245BE70) { g_w->Free(ctx.r3.u32); }
extern "C" REX_FUNC(sub_82371AF8) { g_w->m.W32(ctx.r3.u32 + 24, 15), g_w->m.W32(ctx.r3.u32 + 20, 0), g_w->m.W8(ctx.r3.u32 + 4, 0); }
extern "C" REX_FUNC(sub_822491D0) { Set(ctx.r3.u32, g_w->Str(ctx.r4.u32)); }
extern "C" REX_FUNC(sub_822492F8) { Set(ctx.r3.u32, Get(ctx.r3.u32) + g_w->Str(ctx.r4.u32)); }
// the base of every shot: its place in the table of objects, its owner, nothing else yet
extern "C" REX_FUNC(sub_82481D60) {
  World& w = *g_w;
  const u32 s = ctx.r3.u32;
  std::memset(w.m.At(s), 0, 460);
  w.m.W32(s, kWrapperVt), w.m.W32(s + 4, 0x00030009), w.m.W32(s + 164, ctx.r5.u32), w.m.W32(s + 172, 0xFFFFFFFF);
}
// the list, unless a mod's shot is asked for: then OpenHoD's own lookup (items/items_shots.cpp) says where it is
extern "C" REX_FUNC(sub_82486AB0);
extern "C" REX_FUNC(test_list) {
  Note("list", ctx);
  if (g_w->answer["ours"]) return sub_82486AB0(ctx, base);
  ctx.r3.s64 = static_cast<i32>(g_w->answer["list"]);
}
#define sub_82486AB0 test_list
extern "C" REX_FUNC(sub_8259B9C0) { ctx.r3.u64 = ctx.r4.u32 == 90 ? g_w->Text("DLC90") : 0; }
extern "C" REX_FUNC(sub_82486F58) { Note("load ahead", ctx, g_w->Str(ctx.r3.u32)); }
extern "C" REX_FUNC(sub_826565F0) { Note("load", ctx, g_w->Str(ctx.r3.u32)); ctx.r3.u64 = g_w->answer["load"]; }
extern "C" REX_FUNC(sub_82656568) { Note("export", ctx); ctx.r3.u64 = kFactory; }
extern "C" REX_FUNC(sub_82656530) { Note("unload", ctx); }
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kScratch + 0x4000; }
extern "C" REX_FUNC(sub_82486648) { Note("picture", ctx, g_w->Str(ctx.r4.u32)); g_w->m.W32(ctx.r5.u32, 77); ctx.r3.u64 = 5; }
extern "C" REX_FUNC(sub_8223FA60) {
  std::memset(g_w->m.At(ctx.r3.u32), 0, 84);
  g_w->m.W32(ctx.r3.u32, kSpriteVt);
}
extern "C" REX_FUNC(sub_823916C0) {
  World& w = *g_w;
  const u32 v = ctx.r3.u32, first = w.m.R32(v + 4), n = first ? (w.m.R32(v + 8) - first) / 4 : 0, at = w.Alloc((n + 4) * 4);
  if (n) std::memcpy(w.m.At(at), w.m.At(first), n * 4);
  w.Free(first);
  w.m.W32(at + 4 * n, w.m.R32(ctx.r5.u32));
  w.m.W32(v + 4, at), w.m.W32(v + 8, at + 4 * n + 4), w.m.W32(v + 12, at + 4 * n + 16);
}
// the game's own sprites of a shot go with it
extern "C" REX_FUNC(sub_82483410) {
  World& w = *g_w;
  const u32 v = ctx.r3.u32 + 212;
  for (u32 p = w.m.R32(v + 4); p != w.m.R32(v + 8); p += 4) w.Free(w.m.R32(p));
  w.Free(w.m.R32(v + 4));
  for (u32 o = 4; o <= 12; o += 4) w.m.W32(v + o, 0);
}
extern "C" REX_FUNC(sub_823C7010) { g_w->WF(ctx.r3.u32, 1), g_w->WF(ctx.r3.u32 + 4, 2); }
// which boxes are in the list this frame
extern "C" REX_FUNC(sub_824844B8) { Note("boxes", ctx); }
#define FAKE(f) \
  extern "C" REX_FUNC(f) { Note(#f, ctx); const auto it = g_w->answer.find(#f); ctx.r3.u64 = it == g_w->answer.end() ? 0 : it->second; }
FAKE(sub_82224210) FAKE(sub_82227B70) FAKE(sub_82228D38) FAKE(sub_822329C8) FAKE(sub_82232AB0) FAKE(sub_82232BA0) FAKE(sub_82241300) FAKE(sub_82242798)
FAKE(sub_8224E4E8) FAKE(sub_82259FE8) FAKE(sub_8225CEC0) FAKE(sub_823C2468) FAKE(sub_823C2720) FAKE(sub_823C29C8) FAKE(sub_823C2D80) FAKE(sub_823C3150)
FAKE(sub_823C37D0) FAKE(sub_823C70A8) FAKE(sub_823D4098) FAKE(sub_82453960) FAKE(sub_8245CCE8) FAKE(sub_8245CD58) FAKE(sub_8245D008) FAKE(sub_8245F910)
FAKE(sub_824732E0) FAKE(sub_82476298) FAKE(sub_82483320) FAKE(sub_82483918) FAKE(sub_82483D08) FAKE(sub_82484DE0) FAKE(sub_82485F88) FAKE(sub_82486060)
FAKE(sub_82486198) FAKE(sub_82487EF8) FAKE(sub_8248A690) FAKE(sub_8248EAF8) FAKE(sub_82492FE0) FAKE(sub_824932B0) FAKE(sub_82493990) FAKE(sub_824960B8)
FAKE(sub_82496CE8) FAKE(sub_82523E48) FAKE(sub_82534460) FAKE(sub_82591AB8) FAKE(sub_82599F08) FAKE(sub_825A8088) FAKE(sub_825B5568) FAKE(sub_825B5760)
FAKE(sub_82533088) FAKE(sub_82533878) FAKE(sub_82533C60) FAKE(sub_825B73C0) FAKE(sub_825C0558) FAKE(sub_825C0668) FAKE(sub_825C07C8) FAKE(sub_824B96F8)

// where a target is: from its handle at +44 to +96 / +100
extern "C" REX_FUNC(sub_822438F0) {
  World& w = *g_w;
  const u32 e = ctx.r3.u32;
  const bool there = w.m.R32(e + 44) == kPlayer && !w.answer["player gone"];
  w.WF(e + 96, there ? static_cast<float>(w.answer["player x"]) : 0), w.WF(e + 100, there ? static_cast<float>(w.answer["player y"]) : 0);
  ctx.r3.u64 = 0;
}

extern "C" REX_FUNC(sub_8248DB90);
extern "C" REX_FUNC(sub_8248E1C8);
#include "gen/scriptenemy_shotgame.inc"
namespace hod::items::walks {
uint64_t LearnId(const uint8_t*, uint32_t) { return 0x746; }
}  // namespace hod::items::walks
#include "shotgame_ports.inc"
extern "C" REX_FUNC(sub_8248DB90) { port_openhod_items_sub_8248DB90(ctx, base); }
extern "C" REX_FUNC(sub_8248E1C8) { port_openhod_items_sub_8248E1C8(ctx, base); }

namespace {
void SpriteFn(PPCContext& ctx, uint8_t*) {
  const u32 off = ctx.ctr.u32 - kSpriteFn;
  if (off == 0) Note("sprite ended", ctx);
  if (off == 144 || off == 60 || off == 72) return void(g_w->m.W32(ctx.r3.u32, 0));   // (a word at r3)
  ctx.r3.u64 = 0;
}
void ModuleSlot(PPCContext& ctx, uint8_t*) {
  Note("module", ctx, std::to_string((ctx.ctr.u32 - kModuleFn) / 4));
  ctx.r3.u64 = kScratch + 0x5000;   // (an empty list, for the ones that give one; a 0 byte for the flags)
}
void Factory(PPCContext& ctx, uint8_t*) {
  World& w = *g_w;
  Note("factory", ctx);
  const u32 obj = w.answer["no object"] ? 0 : w.Alloc(0x340);
  if (obj) {
    const u32 vt = w.Alloc(356 * 4);
    for (u32 i = 0; i < 356; ++i) w.m.W32(vt + 4 * i, kModuleFn + 4 * i);
    w.m.W32(obj, vt);
  }
  ctx.r3.u64 = obj;
}
std::vector<PPCFunc*> g_functions;   // (what InstallShots asked a guest address for)
PPCFunc* Resolve(u32 a) {
  if (a >= kThunk && a < kThunk + 4 * g_functions.size()) return g_functions[(a - kThunk) / 4];
  if (a >= kSpriteFn && a < kSpriteFn + 0x400) return &SpriteFn;
  if (a >= kModuleFn && a < kModuleFn + 4 * 356) return &ModuleSlot;
  if (a == kFactory) return &Factory;
  switch (a) {
    case 0x8248F878: return &gen_sub_8248F878;
    case 0x8248FAC0: return &gen_sub_8248FAC0;
    case 0x82490FC0: return &gen_sub_82490FC0;
    case 0x82491040: return &gen_sub_82491040;
    case 0x824910C0: return &gen_sub_824910C0;
    case 0x82491140: return &gen_sub_82491140;
    case 0x82492F20: return [](PPCContext& __restrict ctx, uint8_t*) { ctx.r3.u64 = 0; };   // (is it paused?)
  }
  return nullptr;
}
u32 Invoke(PPCFunc* f, u32 r3, u32 r4 = 0, u32 r5 = 0, double f1 = 0) {
  PPCContext c = NewContext(kStack + 0x10000);
  c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5, c.f1.f64 = f1;
  for (int i = 14; i < 32; ++i) GR(c, i).u64 = 0xABC00000u + i;
  f(c, g_w->m.base());
  EXPECT(c.r1.u32 == kStack + 0x10000, "the stack is elsewhere afterwards");
  for (int i = 14; i < 32; ++i) EXPECT(GR(c, i).u32 == 0xABC00000u + i, "r%d is lost", i);
  return c.r3.u32;
}

// The constructor of a skill's shot: type and index, whose, where, for which hand, facing left, its level
u32 SkillShot(PPCFunc* f, u32 shot, u32 type, u32 index, u32 owner, float x, float y, bool left, u8 level) {
  PPCContext c = NewContext(kStack + 0x10000);
  World& w = *g_w;
  const u32 at = w.Text(std::string(16, 0));
  w.WF(at, x), w.WF(at + 4, y);
  c.r3.u64 = shot, c.r4.u64 = type, c.r5.u64 = index, c.r6.u64 = owner, c.r7.u64 = at, c.r8.u64 = 0, c.r9.u64 = 0, c.r10.u64 = level;
  w.m.W32(kStack + 0x10000 + 84, left);
  for (int i = 14; i < 32; ++i) GR(c, i).u64 = 0xABC00000u + i;
  f(c, w.m.base());
  EXPECT(c.r1.u32 == kStack + 0x10000, "the stack is elsewhere afterwards");
  for (int i = 14; i < 32; ++i) EXPECT(GR(c, i).u32 == 0xABC00000u + i, "r%d is lost", i);
  return c.r3.u32;
}

// 1. a shot with a module, by both constructors
void SameAsOriginal() {
  for (int variant = 0; variant < 10; ++variant) {
    World a, b;
    World* ws[2] = {&a, &b};
    PPCFunc* fns[2] = {&gen_sub_8248DB90, &port_openhod_items_sub_8248DB90};
    PPCFunc* skill[2] = {&gen_sub_8248E1C8, &port_openhod_items_sub_8248E1C8};
    for (int i = 0; i < 2; ++i) {
      World& w = *ws[i];
      g_w = &w;
      w.answer["load"] = variant % 5 == 1 ? 0 : 0x5555;
      w.answer["no object"] = variant % 5 == 2;
      w.answer["list"] = variant % 5 == 3 ? ~0u : 1;   // (not in the list)
      const u32 list = kScratch + 0x6000, reg = kScratch + 0x7000;
      std::memset(w.m.At(kScratch + 0x5000), 0, 0x100);
      w.m.W32(kRegistry, reg), w.m.W32(reg + 68, list), w.m.W32(reg + 72, list + 3 * 424);
      std::memcpy(w.m.At(list + 424 + 85), "DLC1:\\dll\\shot\\dllshotFCbone.dll", 33);
      const u32 shot = w.Alloc(460), req = w.Text(std::string(64, 0));
      w.WF(req, 10), w.WF(req + 8, 60), w.m.W32(req + 16, 8), w.m.W32(req + 20, 24), w.m.W32(req + 24, variant == 4), w.WF(req + 36, 12);
      const u32 got = variant < 5 ? Invoke(fns[i], shot, kEnemy, req) : SkillShot(skill[i], shot, 0, 73, variant & 1 ? kPlayer : kEnemy, 10, 20, variant == 9, 3);
      EXPECT(got == shot, "the constructor gives the shot");
    }
    EXPECT(a.log == b.log && !a.log.empty(), "variant %d: other calls (%zu, %zu)", variant, a.log.size(), b.log.size());
    EXPECT(!GuestMem::FirstDiff(a.m, b.m, kHeap, 0x10000), "variant %d: other memory", variant);
  }
}

// 2. a script enemy's
std::shared_ptr<const se::Kind> TestKind() {
  std::vector<std::string> log;
  const auto k = se::ReadKinds(20, "Boars", R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "snort", "name": "Snort",
    "sprite": "data/enemy/snort/p_snort1.opd", "anims": [{"name": "stand"}, {"name": "mud"}], "shots": [
      {"name": "mud", "anim": "mud", "life": 1.0, "box": [-6, -10, 8, 2]},
      {"name": "gust", "anim": "stand", "life": 0.5, "walls": "pass", "hit": "pass"},
      {"name": "bone", "anim": "stand", "life": 20, "walls": "pass", "gravity": 360, "power": 0.5},
      {"name": "stone", "anim": "stand", "life": 20, "walls": "pass", "gravity": 36000},
      {"name": "cloud", "anim": "stand", "life": 20, "walls": "pass", "slower": 600, "harmless": 0.25,
       "chase": {"after": 0.5, "speed": 60, "faster": 120, "turn": 90}},
      {"name": "dart", "anim": "stand", "life": 20, "walls": "pass", "chase": {"after": 0, "speed": 300}},
      {"name": "bolt", "anim": "stand", "life": 20, "walls": "pass", "chase": {"speed": 300, "turn": 90, "turn_for": 0.5}},
      {"name": "wind", "anim": "stand", "life": 20, "walls": "pass", "chase": {"speed": 300, "turn": 90, "aside": 90}},
      {"name": "flame", "anim": "stand", "life": 20, "walls": "pass", "keeps_ahead": 0.25, "gravity": -675},
      {"name": "thorn", "anim": "stand", "life": 20, "walls": "pass", "hit": "pass", "struck": "end"},
      {"name": "ghost", "anim": "stand", "life": 20, "walls": "pass", "struck": "pass"},
      {"name": "fire", "anim": "stand", "life": 20, "walls": "pass", "chase": {"after": 0, "speed": 300}, "element": ["fire", "poison"]},
      {"name": "arrow", "anim": "stand", "life": 20, "walls": "pass", "chase": {"after": 0, "speed": 300}, "element": []},
      {"name": "orb", "anim": "stand", "life": 20, "walls": "pass", "ends_with_enemy": true}]}]})", &log);
  EXPECT(k.size() == 1 && log.empty(), "the test's kind: %s", log.empty() ? "" : log[0].c_str());
  return k.at(0);
}
struct Shot {
  World& w;
  u32 s = 0, o = 0;
  Shot(World& w_, const std::shared_ptr<const se::Kind>& kind, size_t which, bool left = false, float wait = 0) : w(w_) {
    se::ShotOrder order;
    order.shot = which, order.x = 400, order.y = 300, order.vx = left ? -180.f : 180.f, order.vy = -30, order.left = left, order.power = 14, order.second = 1, order.target = kPlayer, order.wait = wait;
    PPCContext c = NewContext(kStack + 0x10000);
    const auto before = w.live;
    se::Fire(c, w.m.base(), kind, "DLC20", kEnemy, order);
    EXPECT(c.r1.u32 == kStack + 0x10000, "the stack is elsewhere after Fire");
    for (const auto& [at, n] : w.live)
      if (n == 460 && !before.count(at)) s = at;
    if (s) o = w.m.R32(s + 384);
  }
  void SetUp() { Invoke(&gen_sub_8248EC38, s); }
  void Frame(float dt = 1 / 60.f) {   // (as the game's frame: boxes, then moving and thinking)
    Invoke(&gen_sub_82482128, s, 0, 0, dt);
    w.WF(s + 44, w.F(s + 44) + w.F(s + 68) * dt), w.WF(s + 48, w.F(s + 48) + w.F(s + 72) * dt);
    Invoke(&gen_sub_82490310, s, 0, 0, dt);
  }
  // kind 2: one of its boxes touched a box of `owner`'s with these flags (8: a body); 1: an attack touched its box
  void Touch(u32 kind, u32 owner, u32 flags) {
    const u32 ours = w.Text(std::string(64, 0)), theirs = w.Text(std::string(64, 0)), pair = w.Text(std::string(16, 0));
    w.m.W32(ours + 4, 0x4000002A), w.m.W32(ours + 16, w.m.R32(s + 4)), w.m.W32(ours + 20, w.m.R32(s + 164));
    w.m.W32(theirs + 4, flags), w.m.W32(theirs + 16, owner), w.m.W32(theirs + 20, owner);
    w.m.W32(pair, kind == 2 ? ours : theirs), w.m.W32(pair + 4, kind == 2 ? theirs : ours);
    Invoke(&gen_sub_82490CF0, s, kind, pair);
  }
  bool Over() const { return w.m.R8(s + 23) != 0; }
  void Gone() {
    Invoke(&gen_sub_8248F758, s);
    Invoke(&gen_sub_8248E760, s);
    w.Free(s);
  }
};
void Install() {
  g_functions.clear();
  se::InstallShots([&](PPCFunc* f) -> uint32_t {
    g_functions.push_back(f);
    return kThunk + 4 * static_cast<u32>(g_functions.size() - 1);
  });
}

void Life() {
  const auto kind = TestKind();
  World w;
  g_w = &w;
  Install();
  w.answer["list"] = ~0u;
  w.m.W32(kMap, 0x1000), w.m.W32(kRegistry, kScratch + 0x7000);   // (the game's list of shots is there, and empty)
  Shot s(w, kind, 0);
  EXPECT(s.o && se::ShotsAlive() == 1 && !w.Count("load") && !w.Count("factory") && !s.Over(), "it is made without a module");
  EXPECT(w.m.R32(s.s + 164) == kEnemy && !w.m.R32(s.s + 376) && w.F(s.s + 272) == 14 && w.m.R32(s.s + 176) == 0x4000002A && !w.m.R32(s.s + 280),
         "its enemy is its owner, with the enemy's power; it teaches no spell");
  EXPECT(w.F(s.s + 44) == 400 && w.F(s.s + 48) == 300 && w.F(s.s + 68) == 180, "it starts where it was asked to: %g %g, %g a second", w.F(s.s + 44), w.F(s.s + 48), w.F(s.s + 68));
  s.SetUp();
  EXPECT(w.Last("picture") && w.Last("picture")->text == "DLC20:data/enemy/snort/p_snort1.opd" && w.Count("picture") == 1, "its picture: %s",
         w.Last("picture") ? w.Last("picture")->text.c_str() : "none");
  EXPECT(w.Last("sub_8225CEC0")->b == 1 && w.Last("sub_8225CEC0")->c == 1, "its animation, looping");
  s.Frame();
  EXPECT(!w.Count("boxes"), "no attack in its first frame");
  s.Frame();
  EXPECT(w.Count("boxes") == 1, "then its boxes hurt");
  EXPECT(std::abs(w.F(s.s + 44) - 406) < 0.01f && w.F(s.s + 68) == 180 && w.F(s.s + 72) == -30, "it flies on: %g, %g a second", w.F(s.s + 44), w.F(s.s + 68));
  EXPECT(w.Count("sub_823C2468") == 2 && w.Count("sub_823C2D80") == 2, "the map is asked for walls and floor");
  s.Touch(2, kEnemy, 0x40000008);
  s.Touch(1, kEnemy, 0x40000001);
  s.Frame();
  EXPECT(!s.Over(), "its enemy's own body and attacks don't end it");
  s.Touch(2, kPlayer, 0x80000008);
  EXPECT(!w.m.R8(s.s + 192), "a player's body ends it: it hurts no more");
  w.log.clear();
  s.Frame();
  EXPECT(s.Over() && !w.Count("boxes"), "and the game takes it away in this frame");
  s.Gone();
  EXPECT(!se::ShotsAlive() && w.Count("unload") == 1 && !w.Last("unload")->a, "gone; there is no module to unload");
  EXPECT(w.live.size() == 2, "left are this launch's table and the kind's entry (%zu)", w.live.size());
  // of what kind it hurts goes by the game's own way into the shot, whose word every box of it gets
  for (const auto& [which, word] : {std::pair{11, 0x4000410Au}, std::pair{12, 0x4000000Au}, std::pair{1, 0x4000002Au}}) {
    Shot x(w, kind, static_cast<size_t>(which));
    EXPECT(w.m.R32(x.s + 176) == word, "shot %d is of kind %X, not %X", which, w.m.R32(x.s + 176), word);
    x.Gone();
  }
  {   // one that ends with its enemy, one that doesn't, one that still hangs in the air: he dies, he is gone
    const u32 row = w.m.R32(w.m.R32(kObjects) + 172) + (kEnemy & 0xFFFF) * 16, him = w.m.R32(row + 4);
    for (const bool gone : {false, true}) {
      Shot orb(w, kind, 13), other(w, kind, 2), waits(w, kind, 13, false, 5);
      for (Shot* x : {&orb, &other, &waits}) x->SetUp(), x->Frame(), x->Frame();
      EXPECT(!orb.Over() && !other.Over() && !waits.Over(), "he lives: they fly");
      if (gone) w.m.W32(row, 0x00020007);   // (another one has his place)
      else w.m.W8(him + 466, 1);
      for (Shot* x : {&orb, &other, &waits}) x->Frame();
      EXPECT(orb.Over() && waits.Over() && !other.Over(), "%s: only those that end with him end", gone ? "gone" : "beaten");
      w.m.W32(row, kEnemy), w.m.W8(him + 466, 0);
      for (Shot* x : {&orb, &other, &waits}) x->Gone();
    }
  }
  // a wall, its time, one that passes through
  Shot wall(w, kind, 0, true);
  wall.SetUp(), wall.Frame();
  EXPECT(!wall.Over(), "nothing in its way yet");
  w.answer["sub_823C2468"] = 7;
  wall.Frame();
  EXPECT(wall.Over(), "a wall ends it");
  Shot gust(w, kind, 1);
  gust.SetUp();
  const int walls = w.Count("sub_823C2468");
  for (int i = 0; i < 29; ++i) gust.Frame();
  gust.Touch(2, kPlayer, 0x80000008);
  EXPECT(!gust.Over() && w.Count("sub_823C2468") == walls, "this one flies through walls and players");
  gust.Frame(), gust.Frame();
  EXPECT(gust.Over(), "until its time is over");
  // one that falls, half as strong as its enemy
  Shot bone(w, kind, 2);
  EXPECT(w.F(bone.s + 272) == 7, "its own power: %g", w.F(bone.s + 272));
  EXPECT(w.F(bone.s + 276) == 1, "how long he is safe after the hit stays the enemy's: %g", w.F(bone.s + 276));
  bone.SetUp();
  float top = 300;
  for (int i = 0; i < 60; ++i) bone.Frame(), top = std::min(top, w.F(bone.s + 48));
  EXPECT(std::abs(w.F(bone.s + 72) - 330) < 0.1f && w.F(bone.s + 68) == 180, "after a second it falls 360 a second faster, as fast ahead: %g, %g", w.F(bone.s + 72), w.F(bone.s + 68));
  EXPECT(top < 299 && top > 298, "it rises a little first: %g", top);
  EXPECT(std::abs(w.F(bone.s + 48) - 450) < 4, "then it is 150 lower, by v t + g t t / 2: %g", w.F(bone.s + 48));
  for (int i = 0; i < 60; ++i) bone.Frame();
  EXPECT(std::abs(w.F(bone.s + 72) - 690) < 0.2f && w.F(bone.s + 68) == 180,
         "past 600 a second, where the game slows other shots down, it keeps its speed ahead: %g, %g", w.F(bone.s + 72), w.F(bone.s + 68));
  bone.Gone();
  Shot stone(w, kind, 3);
  stone.SetUp();
  for (int i = 0; i < 7; ++i) stone.Frame();
  EXPECT(w.F(stone.s + 72) == 3000 && !stone.Over(), "never faster than anything else of an enemy: %g", w.F(stone.s + 72));
  stone.Gone();
  // one that stops and then comes after the player
  w.answer["player x"] = 403, w.answer["player y"] = 500;
  Shot cloud(w, kind, 4);
  cloud.SetUp();
  const auto speed = [&](const Shot& c) { return std::hypot(w.F(c.s + 68), w.F(c.s + 72)); };
  for (int i = 0; i < 6; ++i) cloud.Frame();
  EXPECT(std::abs(speed(cloud) - (std::hypot(180.f, 30.f) - 60)) < 0.1f && std::abs(w.F(cloud.s + 72) / w.F(cloud.s + 68) + 30 / 180.f) < 1e-3f,
         "it slows down, straight on: %g", speed(cloud));
  const int boxes = w.Count("boxes");
  cloud.Touch(2, kPlayer, 0x80000008);
  EXPECT(!cloud.Over() && w.m.R8(cloud.s + 192) == 0, "harmless yet: it hurts nobody and nobody ends it");
  for (int i = 0; i < 15; ++i) cloud.Frame();
  EXPECT(speed(cloud) == 0 && w.Count("boxes") > boxes, "it stands, and hurts now");
  for (int i = 0; i < 18; ++i) cloud.Frame();
  const float at = w.F(cloud.s + 44);
  EXPECT(speed(cloud) > 10 && speed(cloud) < 40 && w.F(cloud.s + 72) > 0, "then it comes, faster and faster: %g", speed(cloud));
  for (int i = 0; i < 30; ++i) cloud.Frame();
  EXPECT(std::abs(speed(cloud) - 60) < 0.01f && std::abs(w.F(cloud.s + 44) - 403) <= std::abs(at - 403) + 0.1f, "up to its speed, towards the player");
  w.answer["player x"] = 4000, w.answer["player y"] = static_cast<u32>(w.F(cloud.s + 48));
  const float way = std::atan2(w.F(cloud.s + 72), w.F(cloud.s + 68));
  for (int i = 0; i < 30; ++i) cloud.Frame();
  EXPECT(std::abs(way - std::atan2(w.F(cloud.s + 72), w.F(cloud.s + 68)) - 0.785f) < 0.02f, "it turns 45 degrees in half a second, the shorter way");
  for (int i = 0; i < 60; ++i) cloud.Frame();
  EXPECT(w.F(cloud.s + 68) > 59.9f, "and then flies at him: %g", w.F(cloud.s + 68));
  w.answer["player gone"] = 1;
  for (int i = 0; i < 30; ++i) cloud.Frame();
  EXPECT(w.F(cloud.s + 68) > 59.9f && std::abs(w.F(cloud.s + 72)) < 2, "a player who left: straight on: %g, %g", w.F(cloud.s + 68), w.F(cloud.s + 72));
  // flying to the left, a bit down, and he is a bit up there: past 180 degrees, not all the way round
  w.answer["player gone"] = 0;
  w.WF(cloud.s + 44, 3000), w.WF(cloud.s + 48, 2000);
  w.answer["player x"] = 100, w.answer["player y"] = 2600;
  for (int i = 0; i < 240; ++i) cloud.Frame();
  EXPECT(w.F(cloud.s + 68) < -50 && w.F(cloud.s + 72) > 0, "at him, to the left and down: %g, %g", w.F(cloud.s + 68), w.F(cloud.s + 72));
  w.answer["player y"] = 1400;
  for (int i = 0; i < 15; ++i) {
    cloud.Frame();
    EXPECT(w.F(cloud.s + 68) < -50, "over 180 degrees the short way: %g", w.F(cloud.s + 68));
  }
  for (int i = 0; i < 30; ++i) cloud.Frame();
  EXPECT(w.F(cloud.s + 72) < 0, "and up to him: %g", w.F(cloud.s + 72));
  cloud.Gone();
  w.answer["player gone"] = 1;
  Shot lost(w, kind, 5, true);
  lost.SetUp(), lost.Frame();
  EXPECT(w.F(lost.s + 68) < -290 && std::abs(speed(lost) - 300) < 0.01f, "nobody there from the start: the way it was fired: %g", w.F(lost.s + 68));
  lost.Gone();
  w.answer["player gone"] = 0;
  w.answer["player x"] = 400, w.answer["player y"] = 900;
  Shot dart(w, kind, 5);
  dart.SetUp(), dart.Frame();
  EXPECT(w.F(dart.s + 72) > 299, "at once at its speed: %g", w.F(dart.s + 72));
  w.answer["player y"] = 10;
  for (int i = 0; i < 20; ++i) dart.Frame();
  EXPECT(w.F(dart.s + 72) > 299, "it doesn't turn");
  dart.Gone();
  w.answer["player y"] = 900;
  Shot bolt(w, kind, 6);
  bolt.SetUp(), bolt.Frame();
  w.answer["player x"] = 40000, w.answer["player y"] = 300;
  for (int i = 0; i < 90; ++i) bolt.Frame();
  EXPECT(std::abs(std::atan2(w.F(bolt.s + 72), w.F(bolt.s + 68)) - 0.785f) < 0.06f, "it turns for half a second, then no more: %g, %g", w.F(bolt.s + 68), w.F(bolt.s + 72));
  bolt.Gone();
  w.answer["player x"] = 400, w.answer["player y"] = 9000;
  Shot wind(w, kind, 7);
  wind.SetUp(), wind.Frame();
  EXPECT(w.F(wind.s + 68) < -299, "beside the way to him, clockwise: he is below, it goes left: %g", w.F(wind.s + 68));
  for (int i = 0; i < 70; ++i) wind.Frame();
  EXPECT(w.F(wind.s + 72) > 290, "and comes round to him: %g", w.F(wind.s + 72));
  wind.Gone();
  // one that hangs in the air first: then it flies as it was fired, and lives as long as any
  Shot later(w, kind, 1, false, 0.5f);
  later.SetUp();
  for (int i = 0; i < 28; ++i) later.Frame();
  EXPECT(w.F(later.s + 44) == 400 && w.F(later.s + 48) == 300 && !later.Over(), "it hangs there: %g, %g", w.F(later.s + 44), w.F(later.s + 48));
  for (int i = 0; i < 20; ++i) later.Frame();
  EXPECT(w.F(later.s + 68) == 180 && w.F(later.s + 72) == -30 && w.F(later.s + 44) > 440, "then it flies: %g", w.F(later.s + 44));
  for (int i = 0; i < 8; ++i) later.Frame();
  EXPECT(!later.Over(), "its half second begins with its flight");
  for (int i = 0; i < 8; ++i) later.Frame();
  EXPECT(later.Over(), "and ends it");
  later.Gone();
  w.answer["player gone"] = 0;
  w.answer["player x"] = 400, w.answer["player y"] = 900;
  Shot aims(w, kind, 5, false, 0.25f);
  aims.SetUp();
  for (int i = 0; i < 10; ++i) aims.Frame();
  w.answer["player x"] = 4000, w.answer["player y"] = 300;
  for (int i = 0; i < 10; ++i) aims.Frame();
  EXPECT(w.F(aims.s + 68) > 299, "it aims when it lets go, not when it was fired: %g", w.F(aims.s + 68));
  aims.Gone();
  for (const char* name : {"a@1,2", "a~1", ""}) {
    std::vector<std::string> log;
    const std::string json = std::string(R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "s", "name": "S",
      "sprite": "data/enemy/snort/p_snort1.opd", "anims": [{"name": "a"}], "shots": [{"anim": "a", "name": ")") + name + "\"}]}]}";
    EXPECT(se::ReadKinds(20, "Bad", json, &log).empty() && log.size() == 1, "a shot called \"%s\" is refused", name);
  }
  for (const char* bad : {R"("slower": -1)", R"("harmless": "yes")", R"("chase": 1)", R"("chase": {"after": 1})", R"("chase": {"speed": 700})", R"("gravity": 5, "chase": {"speed": 60})", R"("gravity": "down")", R"("gravity": 1e9)", R"("power": -1)", R"("keeps_ahead": 1.1)", R"("keeps_ahead": -0.1)", R"("keeps_ahead": "half")", R"("struck": true)", R"("struck": "ends")", R"("element": "fire")", R"("element": ["water"])", R"("element": [256])", R"("ends_with_enemy": 1)"}) {
    std::vector<std::string> log;
    const std::string json = std::string(R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "s", "name": "S",
      "sprite": "data/enemy/snort/p_snort1.opd", "anims": [{"name": "a"}], "shots": [{"name": "x", "anim": "a", )") + bad + "}]}]}";
    EXPECT(se::ReadKinds(20, "Bad", json, &log).empty() && log.size() == 1, "%s is refused", bad);
  }
  // one that brakes ahead and is pulled up at once: a quarter of its speed is left after a second at any frame rate, the pull is its own
  for (const int fps : {30, 60, 120}) {
    Shot flame(w, kind, 8);
    flame.SetUp();
    for (int i = 0; i < fps; ++i) flame.Frame(1.f / fps);
    EXPECT(std::abs(w.F(flame.s + 68) - 45) < 0.1f && std::abs(w.F(flame.s + 72) + 705) < 0.5f, "%d FPS: %g ahead, %g up", fps, w.F(flame.s + 68), w.F(flame.s + 72));
    const double ahead = 180 * (1 - 0.25) / std::log(4.0), up = 30 + 675 / 2.0;
    EXPECT(std::abs(w.F(flame.s + 44) - 400 - ahead) < 7 && std::abs(300 - w.F(flame.s + 48) - up) < 13, "%d FPS: at %g, %g", fps, w.F(flame.s + 44), w.F(flame.s + 48));
    flame.Gone();
  }
  // a player's weapon (the game's own contact code; the attack's object is a player's): each ends as its data says, "struck" left out as "hit"
  const u32 table = w.Text(std::string(256, 0)), objects = w.Text(std::string(256, 0)), player = w.Text(std::string(64, 0));
  w.m.W32(0x8291D9F0, table), w.m.W32(table + 172, objects);
  w.m.W32(objects + (kPlayer & 0xFFFF) * 16, kPlayer), w.m.W32(objects + (kPlayer & 0xFFFF) * 16 + 4, player), w.m.W32(player + 8, 2);
  const struct { size_t shot; bool struck, hit; const char* what; } weapons[] = {
      {2, true, true, "nothing said: both end it"}, {1, false, false, "hit pass: neither"}, {9, true, false, "hit pass, struck end: only his weapon"}, {10, false, true, "struck pass: only his body"}};
  for (const auto& t : weapons)
    for (const bool weapon : {true, false}) {
      Shot x(w, kind, t.shot);
      x.SetUp(), x.Frame(), x.Frame();
      EXPECT(!x.Over() && w.F(x.s + 80) == 0, "it flies, with no HP of its own");
      x.Touch(weapon ? 1 : 2, kPlayer, weapon ? 0x80000001 : 0x80000008);
      x.Frame();
      EXPECT(x.Over() == (weapon ? t.struck : t.hit), "%s (%s)", t.what, weapon ? "his weapon" : "his body");
      x.Gone();
    }
  // online, at another PC's player: the game says nothing of the touch (solids.cpp). A chasing shot ends there all the same, where his PC ends it
  const u32 shots_row = objects + 9 * 16, control = w.Text(std::string(256, 0)), stats = w.Text(std::string(64, 0)), request = w.Text(std::string(64, 0)), box = w.Text(std::string(64, 0));
  const u32 him = w.Text(std::string(2400, 0));
  w.m.W32(objects + 2 * 16 + 4, him), w.m.W32(him + 8, 2), w.m.W32(him + 2340, control), w.m.W32(control + 0x58, stats), w.WF(stats + 4, 100);
  w.m.W32(request + 16, kPlayer), w.m.W32(box + 16, 0x00030009), w.m.W32(shots_row, 0x00030009);
  const auto refused = hod::solids::g_refused_hit.load();
  EXPECT(refused, "the game's touch query knows whom to tell");
  const struct { size_t shot; u32 where; bool over; const char* what; } touches[] = {
      {5, 2, true, "one that chases, another PC's player"}, {5, 1, false, "this PC's own, who can't be hurt just now"}, {2, 2, false, "one that only falls: as the game's own"}, {1, 2, false, "one that passes through players"},
      {11, 2, true, "one of fire and poison"}, {12, 2, true, "one of no kind"}};
  for (const auto& t : touches) {
    Shot x(w, kind, t.shot);
    w.m.W32(shots_row + 4, x.s), w.m.W32(him + 2352, t.where);
    w.m.W32(box + 4, w.m.R32(x.s + 176));
    x.SetUp(), x.Frame(), x.Frame();
    refused(w.m.base(), request, box);
    x.Frame();
    EXPECT(x.Over() == t.over, "%s", t.what);
    x.Gone();
  }
  w.m.W32(shots_row + 4, him);   // (no shot of ours: nothing)
  refused(w.m.base(), request, box);
  // he dies: his body stays, but nobody can touch it, so the shot flies on
  w.answer["player x"] = 400, w.answer["player y"] = 9000;
  Shot late(w, kind, 6);
  late.SetUp(), late.Frame();
  EXPECT(w.F(late.s + 72) > 299, "it flies down to him: %g", w.F(late.s + 72));
  w.WF(stats + 4, 0), w.answer["player x"] = 90000, w.answer["player y"] = 300;
  for (int i = 0; i < 20; ++i) late.Frame();
  EXPECT(w.F(late.s + 72) > 299, "dead: it turns no more: %g", w.F(late.s + 72));
  w.WF(stats + 4, 1);
  for (int i = 0; i < 5; ++i) late.Frame();
  EXPECT(w.F(late.s + 72) < 299, "alive: it turns to him");
  late.Gone();
  w.m.W32(him + 2352, 1), w.WF(stats + 4, 100);
  // many at once, from two enemies' worth of orders: each its own
  std::vector<Shot> many;
  for (int i = 0; i < 300; ++i) many.emplace_back(w, kind, static_cast<size_t>(i % 2));
  EXPECT(se::ShotsAlive() == 302 && w.live.size() > 600, "300 at once");
  for (Shot* s2 : {&wall, &gust}) s2->Gone();
  for (Shot& m : many) m.Gone();
  EXPECT(!se::ShotsAlive() && w.live.size() == 2, "all gone (%zu blocks left)", w.live.size());
  // no memory for the object: the game ends the empty shot
  w.refuse_from = 0x300;
  Shot none(w, kind, 0);
  EXPECT(none.s && !none.o && none.Over() && !se::ShotsAlive(), "no memory: the shot goes away again");
  none.Gone();
  w.refuse_from = 400;
  Shot nothing(w, kind, 99);
  EXPECT(!nothing.s, "a shot the kind doesn't have: nothing");
}

// 4. a mod's shots, of either base: no module, no entry in the list
void Mods() {
  namespace ms = se::modshots;
  namespace shots = hod::items::shots;
  std::vector<std::string> log;
  auto defs = ms::Read(90, "Mods", R"({"v": 1, "shots": [
    {"uuid": "11111111-2222-4333-8444-555555555551", "id": "worm", "file": "dllshotworm1.dll", "base": "legion-body", "type": 11, "sprite": "data/enemy/oh1/1.opd", "attack": 16458},
    {"uuid": "11111111-2222-4333-8444-555555555552", "id": "soul", "file": "dllshotsoul1.dll", "base": "zombie-soul", "type": 0, "sprite": "data/enemy/oh2/2.opd", "attack": 1026}]})", &log);
  ms::Set(defs, &log);
  std::vector<shots::OwnShot> files;
  for (const auto& f : ms::Files()) files.push_back({f.file, f.type});
  shots::SetOwn(files);
  shots::Set({{0, 512, "dllshotSoul1.dll"}});
  EXPECT(log.empty() && files.size() == 2, "the mod's data: %s", log.empty() ? "" : log[0].c_str());
  World w;
  g_w = &w;
  Install();
  w.answer["ours"] = 1;
  w.m.W32(kMap, 0x1000), w.m.W32(kRegistry, kScratch + 0x7000), w.m.W32(0x8291D9D4, kScratch + 0x7800);
  const auto frame = [&](u32 s) {
    Invoke(&gen_sub_82482128, s, 0, 0, 1 / 60.f);
    w.WF(s + 44, w.F(s + 44) + w.F(s + 68) / 60), w.WF(s + 48, w.F(s + 48) + w.F(s + 72) / 60);
    Invoke(&gen_sub_82490310, s, 0, 0, 1 / 60.f);
  };
  const auto over = [&](u32 s) { return w.m.R8(s + 23) != 0; };
  const auto gone = [&](u32 s) { Invoke(&gen_sub_8248F758, s), Invoke(&gen_sub_8248E760, s), w.Free(s); };
  // an enemy's: its script asks for it by its key
  const u32 key = shots::KeyFor("dllshotworm1.dll"), shot = w.Alloc(460), req = w.Text(std::string(64, 0));
  w.WF(req, 100), w.WF(req + 4, 50), w.WF(req + 8, 90), w.m.W32(req + 16, 11), w.m.W32(req + 20, key), w.m.W32(req + 24, 7), w.WF(req + 36, 12), w.m.W32(req + 40, 0x4000404A),
      w.WF(req + 44, 2);
  Invoke(&sub_8248DB90, shot, kEnemy, req);
  EXPECT(w.m.R32(shot + 384) && !over(shot) && !w.Count("load") && !w.Count("factory") && !w.m.R32(shot + 376), "an enemy's is made without a module");
  EXPECT(w.m.R32(shot + 164) == kEnemy && w.F(shot + 272) == 12 && w.m.R32(shot + 176) == 0x4000404A && w.F(shot + 276) == 2 && w.m.R32(shot + 0x170) == 7 && !w.m.R32(shot + 280),
         "its enemy's, with the power and the marker of the request; it teaches nothing");
  EXPECT(w.Str(w.m.R32(shot + 456) + 341) == "DLC90:", "its entry names its package");
  Invoke(&gen_sub_8248EC38, shot);
  const Call* burst = w.Last("sub_82483918");   // (the second layer: its burst, hidden)
  EXPECT(w.Count("picture") == 1 && w.Last("picture")->text == "DLC90:data/enemy/oh1/1.opd" && burst && burst->c == 114 && w.Str(burst->b) == "DLC90:data/enemy/oh1/1.opd",
         "its two layers from its own picture file: %s", w.Last("picture") ? w.Last("picture")->text.c_str() : "none");
  frame(shot), frame(shot);
  EXPECT(w.Count("boxes") == 1 && w.F(shot + 72) > 0 && !over(shot), "it hurts from its second frame, and falls");
  Invoke(&gen_sub_82490B28, shot, 0x40);   // (the map: it lands)
  frame(shot);
  EXPECT(w.m.R32(w.m.R32(shot + 384) + 0x324) <= 1, "its state is where a script reads it");
  w.m.W32(w.m.R32(shot + 384) + 0x324, 4);   // (hod.shot_end)
  frame(shot);
  EXPECT(over(shot), "a script ends it");
  gone(shot);
  // a skill's: the player's, by the item's index
  for (const bool player : {true, false}) {
    w.log.clear();
    w.answer["sub_82533088"] = 0x2042;
    const u32 s = w.Alloc(460);
    EXPECT(SkillShot(&sub_8248E1C8, s, 0, 512, player ? kPlayer : kEnemy, 300, 200, true, 4) == s && w.m.R32(s + 384) && !over(s) && !w.Count("load"), "a soul's is made without a module");
    EXPECT(w.m.R32(s + 164) == (player ? kPlayer : kEnemy) && w.F(s + 44) == 300 && w.F(s + 48) == 200, "whose, and where");
    if (player) EXPECT(w.m.R32(s + 176) == 0x2042 && w.Count("sub_82533878") == 1 && w.Last("sub_82533088")->a == 0 && w.Last("sub_82533088")->b == 512, "power and flags are the item's");
    else EXPECT(w.m.R32(s + 176) == 1026 && w.F(s + 272) == 10 && w.F(s + 276) == 1, "an enemy's: the entry's");
    Invoke(&gen_sub_8248EC38, s);
    EXPECT(w.Count("picture") == 2 && w.Last("picture")->text == "DLC90:data/enemy/oh2/p_n.opd", "its picture and the one that is never there");
    w.answer["sub_823C2D80"] = 0;
    for (int i = 0; i < 20; ++i) frame(s);
    const u32 o = w.m.R32(s + 384);
    EXPECT(w.m.R32(o + 0x318) == 1 && w.F(s + 72) > 100, "it falls (%g)", w.F(s + 72));
    w.answer["sub_823C2D80"] = static_cast<u32>(-1);
    for (int i = 0; i < 20; ++i) frame(s);
    EXPECT(w.m.R32(o + 0x318) == 2 && std::abs(w.F(s + 68)) == 60, "it walks (%g)", w.F(s + 68));
    EXPECT(w.F(o + 0x32C) == 4, "a level is a quarter of a second more (%g)", w.F(o + 0x32C));
    for (int i = 0; i < 230 && w.m.R32(o + 0x318) != 4; ++i) frame(s);
    EXPECT(w.m.R32(o + 0x318) == 4 && !w.m.R8(s + 192), "its time is over: it hurts no more");
    w.m.W32(o + 0x318, 5);
    frame(s);
    EXPECT(over(s), "and it is taken away");
    gone(s);
  }
  EXPECT(w.live.size() == 4, "left are two tables and two entries (%zu)", w.live.size());
  // many at once
  std::vector<u32> many;
  for (int i = 0; i < 300; ++i) many.push_back(w.Alloc(460)), SkillShot(&sub_8248E1C8, many.back(), 0, 512, kPlayer, 0, 0, i & 1, 0);
  for (const u32 s : many) {
    EXPECT(w.m.R32(s + 384), "one of many");
    gone(s);
  }
  EXPECT(w.live.size() == 4, "all gone (%zu)", w.live.size());
  w.refuse_from = 0x300;
  const u32 none = w.Alloc(460);
  SkillShot(&sub_8248E1C8, none, 0, 512, kPlayer, 0, 0, false, 0);
  EXPECT(!w.m.R32(none + 384) && over(none), "no memory: the shot goes away again");
  shots::ResetForTest(), ms::Set({}, &log);
}
}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;
  SameAsOriginal();
  Life();
  Mods();
  std::printf("test_scriptenemy_shotgame: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
