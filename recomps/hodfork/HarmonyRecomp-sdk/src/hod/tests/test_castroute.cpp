// openhod: the cast router (src/hod/behaviour/proxy/hodproxy/behaviour/bh_castroute.h; plan: HoD Tools
// docs/research/charhost/CAST_ROUTER_PLAN.md 3 and 8.3) under the game's own state code: Soma's recompiled base state
// update, idle, jump, fall and crouch states, landing code, motion end, resets and the button's entries
// (gen/castroute_soma.inc), as title update 2 has them. The host's six functions of states 23 / 25 and two of the donors
// are recorders over the code every module shares; the third donor is Shanoa's real 23 and 25 (gen/castroute_shanoa.inc).
// The router is called as charhost_cast_call does it in the game: begin, the donor's or the host's function on the same
// registers with r3 the donor's object, end.
//
// A state update is one Frame(); the motion's end (the exe's 82447CA4 calls ctrl entry 98) is MotionEnd().
#include "gen_harness.h"

#include <map>
#include <string>
#include <utility>
#include <vector>

#ifndef CASTROUTE_HEADER  // (a broken copy of the router, to see the checks fail)
#define CASTROUTE_HEADER "../behaviour/proxy/hodproxy/behaviour/bh_castroute.h"
#endif
#include CASTROUTE_HEADER

using gen_harness::GuestMem;
using gen_harness::NewContext;

static int g_checks = 0;
static std::string g_case;
#define CHECK(c)                                 \
  do {                                           \
    ++g_checks;                                  \
    EXPECT(c, "%s  [%s]", #c, g_case.c_str());   \
  } while (0)

// ---- what the game's code calls besides itself
static std::vector<PPCContext> g_saved;
#define SAVE(n)                                                  \
  extern "C" REX_FUNC(__savegprlr_##n) { g_saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                         \
    const PPCContext& s = g_saved.back();                        \
    ctx.r25 = s.r25, ctx.r26 = s.r26, ctx.r27 = s.r27, ctx.r28 = s.r28, ctx.r29 = s.r29, ctx.r30 = s.r30, ctx.r31 = s.r31; \
    g_saved.pop_back();                                          \
  }
SAVE(25)
SAVE(29)
#define NOTHING(name) \
  extern "C" REX_FUNC(name) { ctx.r3.u64 = 0; }
NOTHING(sub_830A19F8)  // a weapon's swing while crouching
NOTHING(sub_830A3060)  // Soma's guardian button
NOTHING(sub_830AB678)  // starts effect components (no writer of ctrl+608 below it)
NOTHING(sub_830AB720)  // queues a shot
NOTHING(sub_830AB810) NOTHING(sub_830AB878) NOTHING(sub_830ABDD8) NOTHING(sub_830AC1E8)  // idle: other buttons, its motion
NOTHING(sub_830AC3D8)  // the voice
NOTHING(sub_830AC488)  // the landing's sound
static bool g_magnes = false;  // Shanoa: "Magnes now" (her glyph's update then asks setState(37))
extern "C" REX_FUNC(sub_832514E8) { ctx.r3.u64 = g_magnes ? 1 : 0; }
NOTHING(sub_8325B908) NOTHING(sub_8325B9B8)  // her voice and sounds
static std::vector<std::pair<u32, u32>> g_glyphs;  // her shots: the index, the object that queued it
extern "C" REX_FUNC(sub_8325AC90) { g_glyphs.push_back({ctx.r4.u32, ctx.r3.u32}); }
#include "gen/castroute_shanoa.inc"
#include "gen/castroute_soma.inc"
#include "gen/castrule_alucard.inc"
#include "gen/castrule_charlotte.inc"
#include "gen/castrule_jonathan.inc"
#include "gen/castrule_maria.inc"
#include "../chars/modules.h"

namespace {
using Fn = PPCFunc*;
using castroute::Donor;
enum Class : u32 { kSimon = 2, kSoma = 3, kCharlotte = 5, kShanoa = 6, kYoko = 7 };
enum Who : int { kHost = 0, kGlyph, kSpell, kSub, kWhos };  // the host's own; Shanoa; two donors of the shared code
enum : int { kEnter = castroute::kEnter, kUpdate = castroute::kUpdate, kExit = castroute::kExit };
enum : int { kGround = castroute::kGround, kAir = castroute::kAir };

// Title update 2's Soma and Shanoa: the ctrl's vtable and the states', at their own addresses
constexpr u32 kCtrlVt = 0x83092E50;
constexpr u32 kVt1 = 0x83093480, kVt11 = 0x8309337C, kVt15 = 0x83093340, kVt16 = 0x83093354, kVt32 = 0x83093A74;
constexpr u32 kVt23 = 0x830932D0, kVt24 = 0x830932E8, kVt25 = 0x83093300;
constexpr u32 kShanoa23 = 0x832431D0, kShanoa25 = 0x83243200;
// Entry 283 of the four modules that have a rule of their own (the others': 830ACD10, yes to all)
constexpr u32 kRuleJonathan = 0x83131500, kRuleCharlotte = 0x831C13F8, kRuleAlucard = 0x83011A28, kRuleMaria = 0x834913F0;
// The test's own
constexpr u32 kFakes = 0x7F000000;  // the recorders: + 0x1000 * who + 0x100 * place + 4 * word
constexpr u32 kZero = 0x7F100000, kMotionRow = 0x7F100004, kAnim = 0x7F100008, kStEnter = 0x7F10000C, kStNone = 0x7F100010;
constexpr u32 kGenVt = 0x50000000, kEntVt = 0x50000100, kRow = 0x50000200, kDonorVts = 0x50000400;
constexpr u32 kSetThunk = 0x7F100014;  // entry 86: the setState thunk's cast half (below), then the real one
// Her module: its image, her TryHurt's setState call's return (title update 2: TryHurt 0x1A7F0), and the host slot the
// test gives Magnes' 37 (plan 3.5); Soma's own TryHurt's return
constexpr u32 kShanoaImage = 0x83240000, kShanoaHurtRet = 0x8325A848, kPull = 52, kSomaHurtRet = 0x830AB208;
constexpr u32 kPlayers = 0x60000000, kStack = 0x70000000;

struct Call {
  int who, place, word;
  u32 obj, ctrl;
  u32 f[6];  // the object's +20 .. +40 as the function found them
};
std::vector<Call> g_calls;
u8 g_lock[kWhos];  // what a recorder's update leaves in obj+32
std::map<u32, Fn> g_fn;
std::map<u32, castroute::Casts<4>*> g_casts;  // by ctrl, as the game half's player records
GuestMem* g_m = nullptr;

struct Mem {
  u8* b;
  u32 rd(u32 a) const { return __builtin_bswap32(*reinterpret_cast<const u32*>(b + a)); }
  void wr(u32 a, u32 v) const { *reinterpret_cast<u32*>(b + a) = __builtin_bswap32(v); }
};

void Record(const PPCContext& ctx, u8* base, int who, int place, int word) {
  const Mem m{base};
  Call c{who, place, word, ctx.r3.u32, m.rd(ctx.r3.u32 + 4), {}};
  for (u32 i = 0; i < 6; ++i) c.f[i] = m.rd(c.obj + 20 + 4 * i);
  g_calls.push_back(c);
}

// The values a recorder's enter leaves in its object, after the shared code cleared it
u32 ShotWait(int who) { return 0x2400u + u32(who); }
u32 Param(int who, int place) { return 0x2800u + 16 * u32(who) + u32(place); }
u32 BoxX(int who) { return 0x3F000000u + (u32(who) << 16); }  // (floats: 0.5 and up)
u32 BoxY(int who) { return 0x40000000u + (u32(who) << 16); }
struct Asked {
  u32 lr, st, to;  // a setState call: its return address, the state asked for, the state stored (0: dropped)
};
std::vector<Asked> g_asked;
u32 MotionOf(int who, int place) { return who == kGlyph ? (place ? 75 : 73) : 230u + 2 * u32(who) + u32(place); }

template <int W, int P, int X>
void Cast(PPCContext& ctx, u8* base) {
  Record(ctx, base, W, P, X);
  if (W == kGlyph) {  // Shanoa's own functions
    static const Fn real[2][3] = {{gen_sub_83251680, gen_sub_83251860, gen_sub_832518D0},
                                  {gen_sub_83251BA0, gen_sub_83251D80, gen_sub_83251E00}};
    real[P][X](ctx, base);
    return;
  }
  const u32 obj = ctx.r3.u32, ctrl = REX_LOAD_U32(obj + 4);
  if (X == kEnter) {
    if (P == kAir) gen_sub_830AA868(ctx, base);
    else gen_sub_830AAAE0(ctx, base);
    if (REX_LOAD_U32(ctrl + 608) == 6) return;  // (it went back to idle)
    REX_STORE_U32(obj + 24, ShotWait(W));
    REX_STORE_U32(obj + 36, BoxX(W));
    REX_STORE_U32(obj + 40, BoxY(W));
    ctx.r3.u64 = obj, ctx.r4.u64 = MotionOf(W, P), ctx.r5.u64 = Param(W, P);
    gen_harness::Resolve(REX_LOAD_U32(REX_LOAD_U32(obj) + 20))(ctx, base);
  } else if (X == kUpdate) {
    if (P == kAir) gen_sub_830AA930(ctx, base);
    else gen_sub_830AAC88(ctx, base);
    REX_STORE_U8(obj + 32, g_lock[W]);
  } else {
    if (P == kAir) gen_sub_830AA9F0(ctx, base);
    else gen_sub_830AADC0(ctx, base);
  }
}
template <int W>
void AddCasts() {
  const Fn f[2][3] = {{Cast<W, 0, 0>, Cast<W, 0, 1>, Cast<W, 0, 2>}, {Cast<W, 1, 0>, Cast<W, 1, 1>, Cast<W, 1, 2>}};
  for (u32 p = 0; p < 2; ++p)
    for (u32 x = 0; x < 3; ++x) g_fn[kFakes + 0x1000 * W + 0x100 * p + 4 * x] = f[p][x];
}

// What the six words of the host's 23 / 25 are answered with (charhost_cast_call; its log lines and locks left out)
template <int X>
void Route(PPCContext& ctx, u8* base) {
  const Mem m{base};
  const u32 obj = ctx.r3.u32, ctrl = m.rd(obj + castroute::kObjCtrl);
  const int p = castroute::place_of(m, ctrl, obj);
  const auto it = g_casts.find(ctrl);
  int k = -1;
  Donor d{};
  if (p >= 0 && it != g_casts.end() && it->second->any() && (k = castroute::begin(m, *it->second, ctrl, obj, p, X)) >= 0)
    d = it->second->d[k];
  if (p < 0) {
    EXPECT(false, "a routed object is in no slot  [%s]", g_case.c_str());
    return;
  }
  if (k >= 0) ctx.r3.u64 = d.obj[p];
  gen_harness::Resolve(k >= 0 ? m.rd(d.vt[p] + 4u * X) : kFakes + 0x100 * u32(p) + 4u * X)(ctx, base);
  if (k >= 0) castroute::end(m, d, obj, p);
}

// Entry 86 as the setState thunk answers it on a character with casts (charhost.h; its hurt_react, held rules and log
// lines left out): a donor's code asks for its own states, as host states (castroute::request), then the real setState
void SetStateThunk(PPCContext& ctx, u8* base) {
  const Mem m{base};
  const u32 ctrl = ctx.r3.u32, lr = static_cast<u32>(ctx.lr), st = ctx.r4.u32;
  const auto it = g_casts.find(ctrl);
  const u32 to = it == g_casts.end() ? st : u32(castroute::request(*it->second, lr, int(st), int(m.rd(ctrl + 572))));
  g_asked.push_back({lr, st, to});
  if (!to) return;
  ctx.r4.u64 = to;
  gen_sub_830A69B0(ctx, base);
}
void Zero(PPCContext& ctx, u8*) { ctx.r3.u64 = 0; }
void MotionRow(PPCContext& ctx, u8*) { ctx.r3.u64 = kRow; }  // entry 284: every motion has art
// Entry 283 as modules_game.cpp answers it: the module's own rule, left out while entry 112 runs for another's cast
uint32_t g_mark = 0;
template <Fn F>
void Rule(PPCContext& ctx, u8* base) {
  if (hod::chars::modules::RuleLeftOut(ctx.r3.u32, g_mark)) ctx.r3.u64 = 1;
  else F(ctx, base);
}
Fn Resolve(u32 guest) {
  const auto it = g_fn.find(guest);
  return it == g_fn.end() ? nullptr : it->second;
}
void FillFunctions() {
  AddCasts<kHost>(), AddCasts<kGlyph>(), AddCasts<kSpell>(), AddCasts<kSub>();
  g_fn[kSetThunk] = SetStateThunk;
  g_fn[kZero] = Zero, g_fn[kMotionRow] = MotionRow, g_fn[kAnim] = Zero, g_fn[kStEnter] = Zero, g_fn[kStNone] = Zero;
#define REAL(a) g_fn[0x##a] = gen_sub_##a
  REAL(830A69B0), REAL(830A5100), REAL(830A5208), REAL(830A5370), REAL(830A6520), REAL(830A61C0), REAL(830A60E0);
  REAL(830A60D0), REAL(830A60D8), REAL(830A4CD8), REAL(830A6588), REAL(830ACD10), REAL(830AB590);
  REAL(830AAAB0), REAL(830AB598), REAL(830AAA38);
  REAL(830AF1B0), REAL(830A3000), REAL(830AF4B8), REAL(830A2A40), REAL(830A2B60);
  REAL(830A2688), REAL(830A26A0), REAL(830A2700), REAL(830AD480), REAL(830A2730), REAL(830A1BC8), REAL(830A9750);
  REAL(83259F30), REAL(83259FB0), REAL(8325C948);
#undef REAL
  g_fn[kRuleJonathan] = Rule<gen_sub_83131500>, g_fn[kRuleCharlotte] = Rule<gen_sub_831C13F8>;
  g_fn[kRuleAlucard] = Rule<gen_sub_83011A28>, g_fn[kRuleMaria] = Rule<gen_sub_834913F0>;
  g_fn[0x830A15D8] = g_fn[0x830A1FF0] = Route<kEnter>;
  g_fn[0x830A18D0] = g_fn[0x830A22E0] = Route<kUpdate>;
  g_fn[0x830A19F0] = g_fn[0x830A2400] = Route<kExit>;
  g_fn[0x83251680] = Cast<kGlyph, 0, 0>, g_fn[0x83251860] = Cast<kGlyph, 0, 1>, g_fn[0x832518D0] = Cast<kGlyph, 0, 2>;
  g_fn[0x83251BA0] = Cast<kGlyph, 1, 0>, g_fn[0x83251D80] = Cast<kGlyph, 1, 1>, g_fn[0x83251E00] = Cast<kGlyph, 1, 2>;
}

u32 Run(Fn f, u32 r3, u32 r4 = 0, u32 r5 = 0, u32 r6 = 0, u32 r7 = 0) {
  PPCContext c = NewContext(kStack + 0x10000);
  c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5, c.r6.u64 = r6, c.r7.u64 = r7;
  f(c, g_m->base());
  return c.r3.u32;
}

// A player: ctrl, entity, input and one object per state, and the donors' objects the router may use
struct Player {
  u32 ctrl, ent, pad;
  castroute::Casts<4> cast;
  explicit Player(int n) : ctrl(kPlayers + 0x10000 * u32(n)), ent(ctrl + 0x2000), pad(ctrl + 0x3000) {
    GuestMem& m = *g_m;
    m.W32(ctrl, kCtrlVt), m.W32(ctrl + 88, ent), m.W32(ent, kEntVt);
    for (u32 s = 1; s <= 53; ++s) {  // (the next word, +308, is "on the ground": 0 and 1)
      const u32 vt = s == 1 ? kVt1 : s == 11 ? kVt11 : s == 15 ? kVt15 : s == 16 ? kVt16 : s == 23 ? kVt23
                   : s == 24 ? kVt24 : s == 25 ? kVt25 : s == 32 ? kVt32 : kGenVt;
      m.W32(St(s), vt), m.W32(St(s) + 4, ctrl), m.W32(St(s) + 8, ent), m.W32(St(s) + 12, pad);
      m.W32(ctrl + 92 + 4 * s, St(s));
    }
    Put(556, 1), Put(572, 1), m.W8(ctrl + 560, 1);  // the PC's own player, idle
    Put(604, 6), Put(608, 6), Put(612, 3), Put(756, 6);
    Put(60, 1), Put(584, 2);      // on the ground
    m.W32(ctrl + 564, 0x3C888889);  // 1/60 s a frame
    m.W32(ent + 316, 0x3F800000), m.W32(ent + 388, 0x40000000);  // (the walk's speed in the air)
    m.W32(St(11) + 32, 0x41200000), m.W32(St(15) + 20, 0x43480000);
    m.W32(St(11) + 52, ctrl), m.W32(St(15) + 28, ctrl), m.W32(St(16) + 32, ctrl);  // (Soma's own word of each)
    g_casts[ctrl] = &cast;
  }
  ~Player() { g_casts.erase(ctrl); }
  Player(const Player&) = delete;
  u32 St(u32 s) const { return ctrl + 0x4000 + 0x40 * s; }
  u32 Get(u32 o) const { return g_m->R32(ctrl + o); }
  void Put(u32 o, u32 v) { g_m->W32(ctrl + o, v); }
  u32 DonorObj(int i, int p) const { return ctrl + 0x6000 + 0x80 * u32(i) + 0x40 * u32(p); }
  Player& With(int i, int who, u8 cls) {
    Donor& d = cast.d[i];
    d.cls = cls;
    for (int p = 0; p < 2; ++p) {
      d.obj[p] = DonorObj(i, p);
      d.vt[p] = who == kGlyph ? (p ? kShanoa25 : kShanoa23) : kDonorVts + 0x40 * u32(who) + 0x20 * u32(p);
      g_m->W32(d.obj[p], d.vt[p]), g_m->W32(d.obj[p] + 4, ctrl), g_m->W32(d.obj[p] + 8, ent), g_m->W32(d.obj[p] + 12, pad);
    }
    if (who == kGlyph)  // (as charhost_cast.h's cast_build: her image, her TryHurt, her 37 -> Magnes' slot)
      d.base = kShanoaImage, d.hurt_ret = kShanoaHurtRet, d.nremap = 1, d.remap[0] = {37, kPull};
    return *this;
  }
  Player& All() { return With(0, kGlyph, kShanoa).With(1, kSpell, kCharlotte).With(2, kSub, kSimon); }
  void InAir(u32 state) { Put(60, 0), Put(572, state), Put(584, 34), Put(308, 3); }
  void Land() { Put(60, 1); }

  // entry 112, as the skill button asks: kind, index, class, weapon type
  bool Press(u32 kind, u32 cls, u32 index = 9) { return Run(gen_sub_830A5208, ctrl, kind, index, cls, 1) == 1; }
  void Remote(u32 kind, u32 cls, u32 index = 9) { Run(gen_sub_830A5370, ctrl, kind, index, cls, 1); }  // entry 115
  void SetState(u32 s) { Run(gen_sub_830A69B0, ctrl, s, 0); }                                          // entry 86
  void Frame() { g_calls.clear(), Run(gen_sub_830A42E8, ctrl); }
  void MotionEnd() { g_calls.clear(), Run(gen_sub_830A5100, ctrl); }  // entry 98
  void Reset() {                                                      // word 4 of the current state's object
    const u32 o = Get(92 + 4 * Get(572));
    Run(gen_harness::Resolve(g_m->R32(g_m->R32(o) + 16)), o);
  }
  bool Busy() const { return (Run(gen_sub_830A6520, ctrl) & 0xFF) != 0; }  // entry 250
};

struct World {
  GuestMem m;
  World() {
    g_m = &m;
    g_calls.clear(), g_saved.clear(), g_glyphs.clear(), g_casts.clear(), g_asked.clear();
    g_magnes = false;
    for (u8& x : g_lock) x = 0;
    gen_harness::g_resolve = Resolve;
    m.Map(0x83090000, 0x8000), m.Map(0x83240000, 0x8000), m.Map(kGenVt, 0x1000), m.Map(kPlayers, 0x40000), m.Map(kStack, 0x20000);
    const std::pair<u32, float> consts[] = {  // the constants this code loads (the others are 0)
        {0x830921FC, 24.0f}, {0x83092210, 0.7f}, {0x8309223C, 1.5f}, {0x83092260, 0.5f}, {0x83092294, 1.0f}, {0x830922B4, -4.0f},
        {0x830922C0, -1.0f}, {0x83092E00, 0.01f}, {0x83092E04, 32.0f}, {0x83092E38, 16.0f},
        {0x832421F8, -11.0f}, {0x832421FC, 2.0f}, {0x83242220, -1.0f}, {0x83242D04, 1.0f}};
    for (const auto& [a, f] : consts) {
      u32 w;
      std::memcpy(&w, &f, 4);
      m.W32(a, w);
    }
    const auto vt = [&](u32 at, std::initializer_list<u32> words) {
      for (u32 w : words) m.W32(at, w), at += 4;
    };
    for (u32 i = 0; i < 300; ++i) m.W32(kCtrlVt + 4 * i, kZero);  // an entry that isn't here answers 0
    const std::pair<u32, u32> entries[] = {{42, 0x830A4CD8}, {86, kSetThunk}, {98, 0x830A5100}, {112, 0x830A5208},
        {115, 0x830A5370}, {135, 0x830A6588}, {145, 0x830AB590}, {150, 0x830ACD10}, {162, 0x830A60D0}, {163, 0x830A60D8},
        {218, 0x830A60E0}, {250, 0x830A6520}, {262, 0x830AB590}, {283, 0x830ACD10}, {284, kMotionRow}, {285, 0x830A61C0}};
    for (const auto& [e, f] : entries) m.W32(kCtrlVt + 4 * e, f);
    vt(kVt1, {0x830AF1B0, 0x830A3000, 0x830AF4B8, 0x830ACD10, 0x830AB598});
    vt(kVt11, {kStEnter, 0x830A2A40, 0x830A2B60, 0x830ACD10, 0x830AB598});
    vt(kVt15, {0x830A2688, 0x830A26A0, 0x830A2700, 0x830ACD10, 0x830AB598});
    vt(kVt16, {0x830AD480, 0x830A2730, 0x830A2700, 0x830ACD10, 0x830AB598});
    vt(kVt23, {0x830A15D8, 0x830A18D0, 0x830A19F0, 0x830ACD10, 0x830AAAB0, 0x830AAA38});
    vt(kVt24, {0x830A1BC8, kStNone, kStNone, 0x830ACD10, 0x830AAAB0, 0x830AAA38});
    vt(kVt25, {0x830A1FF0, 0x830A22E0, 0x830A2400, 0x830ACD10, 0x830AAAB0, 0x830AAA38});
    vt(kVt32, {0x830A9750, kStNone, kStNone, 0x830AB590, 0x830AB598});
    vt(kShanoa23, {0x83251680, 0x83251860, 0x832518D0, 0x8325C948, 0x83259FB0, 0x83259F30});
    vt(kShanoa25, {0x83251BA0, 0x83251D80, 0x83251E00, 0x8325C948, 0x83259FB0, 0x83259F30});
    vt(kGenVt, {kStEnter, kStNone, kStNone, 0x830ACD10, 0x830AB598});
    vt(kEntVt, {kZero, kZero, kZero, kAnim});
    for (u32 w = 0; w < kWhos; ++w)
      for (u32 p = 0; p < 2; ++p) {
        const u32 f = kFakes + 0x1000 * w + 0x100 * p;
        vt(kDonorVts + 0x40 * w + 0x20 * p, {f, f + 4, f + 8, 0x830ACD10, 0x830AAAB0, 0x830AAA38});
      }
  }
};

// The calls of the last Frame or MotionEnd, three letters each: who (h g s b), the place (G A), the word (e u x)
std::string Calls() {
  std::string s;
  for (const Call& c : g_calls) {
    if (!s.empty()) s += ' ';
    s += "hgsb"[c.who], s += c.place == kAir ? 'A' : 'G', s += "eux"[c.word];
  }
  return s;
}
std::string By(int who, char place, const char* words) {
  std::string s;
  for (const char* w = words; *w; ++w) {
    if (!s.empty()) s += ' ';
    s += "hgsb"[who], s += place, s += *w;
  }
  return s;
}
u32 F32(float f) {
  u32 w;
  std::memcpy(&w, &f, 4);
  return w;
}
void Junk(u32 obj, u32 seed) {  // an object's fields left from an older use
  for (u32 o = 20; o < 44; o += 4) g_m->W32(obj + o, seed + o);
}
// The first call's object and fields; none when nothing ran (the check of Calls() has failed then)
const Call& First() {
  static const Call none{-1, -1, -1, 0, 0, {}};
  return g_calls.empty() ? none : g_calls.front();
}
const Call& Last() { return g_calls.empty() ? First() : g_calls.back(); }

struct Skill {
  u32 cls;
  int who, donor;
};
const Skill kSkills[] = {{kShanoa, kGlyph, 0}, {kCharlotte, kSpell, 1}, {kSoma, kHost, -1}, {kSimon, kSub, 2}, {kYoko, kHost, -1},
                         {kCharlotte, kSpell, 1}, {kCharlotte, kSpell, 1}, {kShanoa, kGlyph, 0}};

// ---- the choice: by class, at every enter again; on the ground, from the button to idle
void TestChoiceOnTheGround() {
  World w;
  Player p(0);
  p.All();
  u32 kind = 2;
  for (const Skill& s : kSkills) {
    g_case = "ground, class " + std::to_string(s.cls) + ", kind " + std::to_string(kind);
    const u32 host = p.St(23), obj = s.donor < 0 ? host : p.DonorObj(s.donor, kGround);
    Junk(host, 0x1000 * s.cls);
    CHECK(p.Press(kind, s.cls) && p.Get(604) == kind);
    p.Frame();  // idle asks for 23
    CHECK(Calls().empty() && p.Get(580) == 23 && p.Get(608) == kind && p.Get(604) == 6);
    p.Frame();
    CHECK(Calls() == By(s.who, 'G', "eu") && p.Get(572) == 23 && p.Get(608) == kind);
    CHECK(First().obj == obj && Last().obj == obj);
    for (u32 i = 0; i < 6; ++i) CHECK(First().f[i] == 0x1000 * s.cls + 20 + 4 * i);  // the enter finds the host's fields
    CHECK(p.Get(584) == MotionOf(s.who, kGround) && p.Busy() && !p.Press(kind, s.cls));
    CHECK(w.m.R32(host + 20) == 1 && p.Get(612) == 1);
    p.Frame();
    CHECK(Calls() == By(s.who, 'G', "u") && w.m.R32(host + 20) == 2 && p.Get(612) == 2);
    if (s.who != kGlyph) {
      CHECK(w.m.R32(host + 24) == ShotWait(s.who) && w.m.R32(host + 28) == Param(s.who, 0));
      CHECK(w.m.R32(host + 36) == BoxX(s.who) && w.m.R32(host + 40) == BoxY(s.who));
    }
    const u32 param = w.m.R32(host + 28);
    p.MotionEnd();
    CHECK(Calls() == By(s.who, 'G', "x") && p.Get(580) == 1 && p.Get(588) == param && p.Get(608) == 6);
    CHECK(w.m.R32(host + 20) == 0 && !p.Busy());
    p.Frame();
    CHECK(Calls().empty() && p.Get(572) == 1);
    kind = kind == 5 ? 2 : kind + 1;
  }
  CHECK(g_glyphs.size() == 2 && g_glyphs[0] == std::make_pair(9u, p.DonorObj(0, kGround)));
}

// What isn't a skill's cast is the host's: weapon swings (kinds 0 and 1), an enter with no request, no class; a donor that
// could not be built
void TestHostsOwn() {
  for (const u32 kind : {0u, 1u}) {
    for (const u32 cls : {u32(kShanoa), u32(kCharlotte), u32(kSoma)}) {
      World w;
      Player p(0);
      p.All();
      g_case = "swing " + std::to_string(kind) + ", class " + std::to_string(cls);
      CHECK(p.Press(2, kCharlotte));  // a donor's cast before it
      p.Frame(), p.Frame(), p.MotionEnd(), p.Frame();
      CHECK(p.Press(kind, cls));
      p.Frame(), p.Frame();
      CHECK(Calls() == "hGe hGu" && p.Get(608) == kind);
      p.MotionEnd();
      CHECK(Calls() == "hGx" && p.Get(580) == 1);
      p.Frame();
      p.InAir(15);
      CHECK(p.Press(kind, cls));
      p.Frame();
      CHECK(Calls() == "hAe hAu" && p.Get(572) == 15);
    }
  }
  World w;
  Player p(0);
  p.All();
  g_case = "state 23 with no request";
  p.Put(316, kCharlotte);
  p.SetState(23), p.Frame();
  CHECK(Calls() == "hGe" && p.Get(572) == 1 && p.Get(608) == 6);
  g_case = "class 0, with a donor that could not be built";  // (its class is 0)
  p.With(3, kSub, 0);
  CHECK(castroute::pick(p.cast, 3, 0) == -1);
  CHECK(p.Press(3, 0));
  p.Frame(), p.Frame();
  CHECK(Calls() == "hGe hGu");
  p.MotionEnd(), p.Frame();
  g_case = "a donor that could not be built";
  p.cast.d[1] = Donor{};
  CHECK(p.Press(3, kCharlotte));
  p.Frame(), p.Frame();
  CHECK(Calls() == "hGe hGu");
  p.Frame();
  CHECK(Calls() == "hGu");
  p.MotionEnd();
  CHECK(Calls() == "hGx" && p.Get(608) == 6);
  p.Frame();
  CHECK(p.Press(3, kSimon));  // the others cast as before
  p.Frame(), p.Frame();
  CHECK(Calls() == "bGe bGu");
  g_case = "one donor is gone in the middle of its cast";
  p.cast.d[2] = Donor{};
  p.Frame();
  CHECK(Calls() == "hGu");
  p.MotionEnd();
  CHECK(Calls() == "hGx" && p.Get(608) == 6 && p.Get(580) == 1);
  p.Frame();
  g_case = "the player's record is cleared in the middle of a cast";
  CHECK(p.Press(3, kShanoa));
  p.Frame(), p.Frame();
  CHECK(Calls() == "gGe gGu");
  p.cast = castroute::Casts<4>{};
  p.MotionEnd();
  CHECK(Calls() == "hGx" && p.Get(608) == 6 && p.Get(580) == 1);
}

// State 24's own enter writes state 23 and calls slot 23's enter, through the host's object
void TestCrouch() {
  for (const Skill& s : kSkills) {
    World w;
    Player p(0);
    p.All();
    g_case = "crouch, class " + std::to_string(s.cls);
    p.Put(572, 8);
    CHECK(p.Press(4, s.cls));
    p.Put(608, 4), p.Put(604, 6), p.SetState(24);  // (as the crouch's update asks)
    w.m.W32(p.St(24) + 40, 0x12345678);
    p.Frame();
    CHECK(Calls() == By(s.who, 'G', "eu") && p.Get(572) == 23 && p.Get(608) == 4);
    CHECK(w.m.R32(p.St(24) + 40) == 0 && p.Get(584) == MotionOf(s.who, kGround));
    p.Frame();
    CHECK(Calls() == By(s.who, 'G', "u"));
    p.MotionEnd();
    CHECK(Calls() == By(s.who, 'G', "x") && p.Get(608) == 6 && p.Get(580) == 1);
  }
}

// In the air: enter and update in the button's frame, the state stays; the motion's end goes through the air state's exit
void TestAir() {
  for (const u32 state : {11u, 15u, 16u}) {
    World w;
    Player p(0);
    p.All();
    p.InAir(state);
    if (state == 11) w.m.W32(p.pad, 0x10);  // (jump held: it keeps rising)
    for (const Skill& s : kSkills) {
      g_case = "air " + std::to_string(state) + ", class " + std::to_string(s.cls);
      Junk(p.St(25), 0x1000 * s.cls);
      CHECK(p.Press(5, s.cls));
      p.Frame();
      CHECK(Calls() == By(s.who, 'A', "eu") && p.Get(572) == state && p.Get(580) == 0 && p.Get(608) == 5 && p.Get(604) == 6);
      CHECK(First().obj == (s.donor < 0 ? p.St(25) : p.DonorObj(s.donor, kAir)));
      for (u32 i = 0; i < 6; ++i) CHECK(First().f[i] == 0x1000 * s.cls + 20 + 4 * i);
      CHECK(p.Get(584) == MotionOf(s.who, kAir) && w.m.R32(p.St(25) + 20) == 1 && p.Busy());
      p.Frame();
      CHECK(Calls() == By(s.who, 'A', "u") && w.m.R32(p.St(25) + 20) == 2);
      p.MotionEnd();
      CHECK(Calls() == By(s.who, 'A', "x") && p.Get(572) == state && p.Get(580) == 0 && p.Get(608) == 6 && !p.Busy());
      p.Frame();
      CHECK(Calls().empty() && p.Get(572) == state);
    }
  }
}

// A ground cast after an air cast of the same donor is a cast of its own, not a landing: its enter finds the host's fields
void TestGroundAfterAir() {
  World w;
  Player p(0);
  p.All();
  for (const Skill& s : kSkills) {
    g_case = "ground after air, class " + std::to_string(s.cls);
    p.InAir(16);
    CHECK(p.Press(2, s.cls));
    p.Frame(), p.Frame(), p.MotionEnd();
    p.Land(), p.Put(572, 1);
    Junk(p.St(23), 0x3000), Junk(p.St(25), 0x4000);
    if (s.donor >= 0) Junk(p.DonorObj(s.donor, kAir), 0x6000);
    CHECK(p.Press(2, s.cls));
    p.Frame(), p.Frame();
    CHECK(Calls() == By(s.who, 'G', "eu"));
    for (u32 i = 0; i < 6; ++i) CHECK(First().f[i] == 0x3000 + 20 + 4 * i);
    p.MotionEnd(), p.Frame();
  }
}

// The air state reads obj+32 of the host's slot 25 after the update: 1 locks the walk in the air
void TestAirControl() {
  for (const u32 state : {11u, 15u, 16u})
    for (const Skill& s : kSkills) {
      if (s.who == kGlyph) continue;
      for (const u8 lock : {u8(0), u8(1)}) {
        World w;
        Player p(0);
        p.All();
        p.InAir(state);
        g_case = "air control, state " + std::to_string(state) + ", class " + std::to_string(s.cls) + ", lock " + std::to_string(lock);
        g_lock[s.who] = lock;
        w.m.W32(p.pad, 0x11);
        CHECK(p.Press(2, s.cls));
        p.Frame();
        CHECK(w.m.R8(p.St(25) + 32) == lock && (w.m.R32(p.ent + 336) == 0) == (lock == 1));
        if (state == 11) CHECK(w.m.R8(p.St(11) + 48) == !lock);
        w.m.W32(p.ent + 336, 0), g_lock[s.who] = !lock;  // changed in a later update
        p.Frame();
        CHECK(Calls() == By(s.who, 'A', "u") && (w.m.R32(p.ent + 336) == 0) == (lock == 0));
      }
    }
}

// ---- landing
// Shanoa's 75 has a ground twin: the game goes on in 23 with 73 and no enter. Her own 23 carries on from her air object.
void TestLandingHandOver() {
  for (const u32 state : {15u, 16u})
    for (const u8 lock : {u8(0), u8(1)})
      for (const int frames : {1, 2, 3}) {
        World w;
        Player p(0);
        p.All();
        p.InAir(state);
        g_case = "glyph lands from " + std::to_string(state) + " in frame " + std::to_string(frames) + ", lock " + std::to_string(lock);
        const u32 air = p.DonorObj(0, kAir), ground = p.DonorObj(0, kGround), h23 = p.St(23), h25 = p.St(25);
        Junk(h23, 0xA000), Junk(ground, 0xB000);
        w.m.W8(h23 + 32, !lock), w.m.W8(ground + 32, !lock);
        CHECK(p.Press(3, kShanoa, 12));
        for (int i = 1; i < frames; ++i) p.Frame();
        if (frames > 1) {  // what a cast may keep in its object
          w.m.W32(h25 + 24, 0x77), w.m.W32(h25 + 28, 0x78), w.m.W8(h25 + 32, lock);
          w.m.W32(h25 + 36, F32(3.5f)), w.m.W32(h25 + 40, F32(-2.25f));
        }
        p.Land();
        p.Frame();
        CHECK(Calls() == (frames == 1 ? "gAe gAu" : "gAu"));  // no exit, no enter
        CHECK(p.Get(572) == 23 && p.Get(580) == 0 && p.Get(584) == 73 && p.Get(608) == 3 && p.Get(312) == 12);
        // the game took +20 and +28 to slot 23's object; the rest there is an older use's
        CHECK(w.m.R32(h23 + 20) == (frames == 1 ? 1u : 2u) && w.m.R32(h23 + 28) == w.m.R32(h25 + 28));
        CHECK(w.m.R32(h23 + 24) == 0xA000 + 24 && w.m.R32(h23 + 36) == 0xA000 + 36 && w.m.R32(h23 + 40) == 0xA000 + 40);
        u32 at[6];
        for (u32 i = 0; i < 6; ++i) at[i] = w.m.R32(air + 20 + 4 * i);
        if (frames > 1) CHECK(at[1] == 0x77 && at[2] == 0x78 && at[4] == F32(3.5f) && at[5] == F32(-2.25f) && at[3] >> 24 == lock);
        p.Frame();
        CHECK(Calls() == "gGu" && p.Get(572) == 23 && p.Get(580) == 0);
        CHECK(First().obj == ground);
        for (u32 i = 0; i < 6; ++i) CHECK(First().f[i] == at[i]);
        CHECK(p.Get(612) == 2 && w.m.R32(h23 + 20) == 2 && w.m.R32(h23 + 24) == at[1] && w.m.R32(h23 + 36) == at[4]);
        CHECK(p.Get(616) == at[4] && p.Get(620) == at[5]);  // the attack box's shift
        // from here her ground object is the one that counts
        w.m.W32(air + 24, 0xDEAD), w.m.W32(air + 36, 0xDEAD);
        p.Frame();
        CHECK(Calls() == "gGu" && First().f[1] == at[1] && First().f[4] == at[4]);
        CHECK(g_glyphs.size() == 1 && g_glyphs[0] == std::make_pair(12u, air));  // one shot
        p.MotionEnd();
        CHECK(Calls() == "gGx" && p.Get(580) == 1 && p.Get(588) == at[2] && p.Get(608) == 6 && !p.Busy());
        p.Frame();
        CHECK(p.Get(572) == 1 && p.Press(2, kSoma));
        p.Frame(), p.Frame();
        CHECK(Calls() == "hGe hGu");  // the next one is the host's own
      }
  // Between the landing and the next update: the motion's end, or the host's object changed from outside
  for (const bool changed : {false, true}) {
    World w;
    Player p(0);
    p.All();
    p.InAir(16);
    g_case = changed ? "landing, then +20 and +28 change" : "landing, then the motion's end";
    CHECK(p.Press(3, kShanoa));
    p.Frame(), p.Frame();
    w.m.W32(p.St(25) + 28, 0x55);
    p.Land(), p.Frame();
    CHECK(p.Get(572) == 23 && w.m.R32(p.St(23) + 20) == 2);
    if (changed) {
      w.m.W32(p.St(23) + 20, 0), w.m.W32(p.St(23) + 28, 0x56);
      p.Frame();
      CHECK(Calls() == "gGu" && First().f[0] == 0 && First().f[2] == 0x56 && w.m.R32(p.St(23) + 20) == 1);
    } else {
      p.MotionEnd();
      CHECK(Calls() == "gGx" && p.Get(580) == 1 && p.Get(588) == 0x55 && p.Get(608) == 6);
    }
  }
  World w;
  Player p(0);
  p.All();
  p.InAir(16);
  g_case = "hurt right after the landing";
  CHECK(p.Press(3, kShanoa));
  p.Frame(), p.Land(), p.Frame(), p.Put(692, 3), p.Frame();
  CHECK(Calls() == "gGu gGx" && p.Get(580) == 27 && p.Get(608) == 6);
}

// Every other cast ends on landing: no motion of theirs has a ground twin
void TestLandingEnds() {
  for (const u32 state : {15u, 16u})
    for (const Skill& s : kSkills) {
      if (s.who == kGlyph) continue;
      World w;
      Player p(0);
      p.All();
      p.InAir(state);
      g_case = "lands from " + std::to_string(state) + ", class " + std::to_string(s.cls);
      CHECK(p.Press(3, s.cls));
      p.Frame(), p.Land(), p.Frame();
      CHECK(Calls() == By(s.who, 'A', "ux") && p.Get(572) == state && p.Get(580) == 17 && p.Get(608) == 6);
      p.Frame();
      CHECK(Calls().empty() && p.Get(572) == 17 && !p.Busy() && p.Press(2, kShanoa));
    }
}

// ---- hurt: the air state's own code calls its exit, and that slot 25's; on the ground the donor's update its own exit
void TestHurt() {
  for (const Skill& s : kSkills) {
    for (const u32 state : {11u, 15u, 16u}) {
      World w;
      Player p(0);
      p.All();
      p.InAir(state);
      if (state == 11) w.m.W32(p.pad, 0x10);
      g_case = "hurt in the air, state " + std::to_string(state) + ", class " + std::to_string(s.cls);
      CHECK(p.Press(3, s.cls));
      p.Frame(), p.Put(692, 3), p.Frame();
      CHECK(Calls() == By(s.who, 'A', "x") && p.Get(580) == 27 && p.Get(608) == 6);
      p.Put(692, 0), p.Frame();
      CHECK(p.Get(572) == 27 && !p.Busy());
    }
    World w;
    Player p(0);
    p.All();
    g_case = "hurt on the ground, class " + std::to_string(s.cls);
    CHECK(p.Press(3, s.cls));
    p.Frame(), p.Frame(), p.Put(692, 3), p.Frame();
    CHECK(Last().word == kExit && Last().who == s.who && p.Get(580) == 27 && p.Get(608) == 6);
  }
}

// ---- step 4: her own setState and TryHurt, by their real return addresses (plan 3.4, 3.5)
void TestDonorCalls() {
  {
    World w;
    Player p(0);
    p.All();
    g_case = "her glyph's update asks for Magnes' 37";
    CHECK(p.Press(3, kShanoa));
    p.Frame(), p.Frame();
    CHECK(Calls() == "gGe gGu" && g_asked.size() == 1 && g_asked[0].st == 23 && g_asked[0].to == 23);  // (idle's own ask)
    g_magnes = true, g_asked.clear(), p.Frame();
    CHECK(Calls() == "gGu" && g_asked.size() == 1 && g_asked[0].lr == 0x832518BC && g_asked[0].st == 37 && g_asked[0].to == kPull);
    CHECK(castroute::donor_at(p.cast, 0x832518BC) == 0 && p.Get(580) == kPull);
    g_case = "already in Magnes' slot: her ask is dropped";
    p.Put(580, 0), p.Put(572, kPull), g_asked.clear();
    g_calls.clear(), Run(gen_harness::Resolve(0x830A18D0), p.St(23));  // (her 23 update, through the route, in that slot)
    CHECK(Calls() == "gGu" && g_asked.size() == 1 && g_asked[0].st == 37 && g_asked[0].to == 0 &&
          p.Get(580) == 0);
    g_case = "the host's own setState(37)";
    p.Put(572, 23), g_asked.clear();
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = p.ctrl, c.r4.u64 = 37, c.lr = 0x830A2000;  // (a return into Soma's own code)
    SetStateThunk(c, w.m.base());
    CHECK(g_asked.size() == 1 && g_asked[0].to == 37 && p.Get(580) == 37);
  }
  for (const Skill& s : {kSkills[0], kSkills[1]}) {
    World w;
    Player p(0);
    p.All();
    g_case = "hurt in the donor's update on the ground, class " + std::to_string(s.cls);
    CHECK(p.Press(3, s.cls));
    p.Frame(), p.Frame(), p.Put(692, 3), g_asked.clear(), p.Frame();
    CHECK(Last().word == kExit && Last().who == s.who && p.Get(580) == 27 && !g_asked.empty());
    const u32 lr = g_asked.empty() ? 0 : g_asked.back().lr;
    if (s.who == kGlyph)  // her real update: her own TryHurt calls setState, from the address cast_build computes
      CHECK(lr == kShanoaHurtRet && castroute::hurt_call(p.cast, lr) && g_asked.back().to == 27);
    else  // (a recorder's update: the host's TryHurt runs, at Soma's address: the host's own hurt_react check)
      CHECK(!castroute::hurt_call(p.cast, lr));
  }
  {
    World w;
    Player p(0);
    p.All();
    p.InAir(15);
    g_case = "hurt in an air cast: the host's air state's TryHurt";
    CHECK(p.Press(3, kShanoa));
    p.Frame(), p.Put(692, 3), g_asked.clear(), p.Frame();
    CHECK(Calls() == "gAx" && p.Get(580) == 27 && g_asked.size() == 1 && g_asked[0].lr == kSomaHurtRet &&
          !castroute::hurt_call(p.cast, kSomaHurtRet) && castroute::donor_at(p.cast, kSomaHurtRet) < 0);
  }
}

// ---- a state forced by someone else: setState never calls the old state's exit
// What the game's own code does then: ctrl+608 keeps the cast's kind, entry 250 stays busy and every button is refused for
// as long as the player stands. (Plan 3.4 inferred it.) An air state ends it: it goes on with slot 25's update, and its
// landing runs the exit. The current state's reset (word 4) before the setState avoids all of it.
void TestForcedState() {
  for (const Skill& s : {kSkills[0], kSkills[1], kSkills[2]}) {
    for (const bool air : {false, true})
      for (const bool reset : {false, true}) {
        World w;
        Player p(0);
        p.All();
        g_case = std::string("idle forced in ") + (air ? "an air" : "a ground") + " cast, class " + std::to_string(s.cls) +
                 (reset ? ", after the reset" : "");
        if (air) p.InAir(16);
        CHECK(p.Press(3, s.cls));
        p.Frame(), p.Frame();
        CHECK(Calls() == (air ? By(s.who, 'A', "u") : By(s.who, 'G', "eu")) && p.Busy());
        if (reset) p.Reset();
        CHECK(p.Get(608) == (reset ? 6u : 3u));
        p.SetState(1), p.Land();
        bool quiet = true;
        for (int i = 0; i < 120; ++i) p.Frame(), quiet &= Calls().empty() && p.Get(572) == 1 && !p.Get(580);
        CHECK(quiet);
        if (reset) {
          CHECK(p.Get(608) == 6 && !p.Busy() && p.Press(2, kSimon));
          p.Frame(), p.Frame();
          CHECK(Calls() == "bGe bGu");
          continue;
        }
        CHECK(p.Get(608) == 3 && p.Busy() && !p.Press(2, kSimon) && !p.Press(0, 1));
        p.MotionEnd();  // idle's own exit leaves it too
        CHECK(p.Get(608) == 3 && p.Busy());
        // off a ledge: the fall runs slot 25's update with no enter, whoever cast goes on; the landing ends it
        p.Put(60, 0), p.Frame();
        CHECK(p.Get(580) == 15);
        p.Frame();
        CHECK(Calls() == By(s.who, 'A', "u") && p.Get(572) == 15 && p.Busy());
        p.Land(), p.Frame();
        CHECK(Calls() == By(s.who, 'A', "ux") && p.Get(608) == 6 && !p.Busy());
        p.Frame();
        CHECK(p.Press(2, kSimon));
      }
  }
  World w;
  Player p(0);
  p.All();
  g_case = "a room change in a cast";  // state 32's enter resets
  CHECK(p.Press(3, kCharlotte));
  p.Frame(), p.Frame(), p.SetState(32), p.Frame();
  CHECK(p.Get(572) == 32 && p.Get(608) == 6 && !p.Busy() && Calls().empty());
}

// An air state forced in the middle of a cast: it goes on with slot 25's update, with no enter
void TestForcedAir() {
  for (const Skill& s : kSkills) {
    {
      World w;
      Player p(0);
      p.All();
      g_case = "a fall forced in a ground cast, class " + std::to_string(s.cls);
      CHECK(p.Press(3, s.cls));
      p.Frame(), p.Frame();
      Junk(p.St(25), 0x5000);
      w.m.W32(p.St(25) + 20, 0), w.m.W8(p.St(25) + 32, 0);
      p.SetState(15), p.Put(60, 0);
      p.Frame();
      CHECK(Calls() == By(s.who, 'A', "u") && p.Get(572) == 15 && p.Get(608) == 3);
      CHECK(First().f[0] == 0 && First().f[1] == 0x5000 + 24 && First().f[5] == 0x5000 + 40);  // slot 25's, as in the game
      p.MotionEnd();
      CHECK(Calls() == By(s.who, 'A', "x") && p.Get(608) == 6 && !p.Busy() && p.Get(572) == 15);
    }
    World w;
    Player p(0);
    p.All();
    g_case = "another air state forced in an air cast, class " + std::to_string(s.cls);
    p.InAir(16);
    CHECK(p.Press(3, s.cls));
    p.Frame(), p.Frame();
    const u32 wait = w.m.R32(p.St(25) + 24);
    p.SetState(15), p.Frame();
    CHECK(Calls() == By(s.who, 'A', "u") && p.Get(572) == 15 && First().f[0] == 2 && First().f[1] == wait);
    g_case += ", after the reset";
    p.Reset(), p.SetState(16), p.Frame();
    CHECK(Calls().empty() && p.Get(608) == 6);
    CHECK(p.Press(4, kSimon));
    p.Frame();
    CHECK(Calls() == "bAe bAu");
  }
}

// ---- whose objects
// The ctrl's address is another player's now: the donors' objects still name the old one's entity (or ctrl)
void TestAddressUsedAgain() {
  for (const u32 word : {castroute::kObjBody, castroute::kObjCtrl})
    for (const bool air : {false, true}) {
      World w;
      Player p(0);
      p.All();
      const u32 obj = p.DonorObj(1, air), was = w.m.R32(obj + word);
      g_case = "the donor's object names another player at +" + std::to_string(word) + (air ? ", air" : ", ground");
      if (air) p.InAir(16);
      const std::string host = air ? "hA" : "hG";
      const auto cast = [&] {
        CHECK(p.Press(3, kCharlotte));
        p.Frame();
        if (!air) p.Frame();
      };
      cast();
      CHECK(Last().who == kSpell);
      const u32 other = p.ent + 0x800;
      if (word == castroute::kObjBody) w.m.W32(p.ctrl + 88, other), w.m.W32(other, kEntVt);
      else w.m.W32(obj + word, p.ctrl + 0x10000);
      Junk(obj, 0x9000);
      p.Frame();
      CHECK(Calls() == host + "u" && First().obj == p.St(air ? 25 : 23));
      CHECK(w.m.R32(obj + 20) == 0x9000 + 20 && w.m.R32(obj + 40) == 0x9000 + 40);  // not touched
      if (word == castroute::kObjBody) w.m.W32(p.ctrl + 88, p.ent);
      else w.m.W32(obj + word, was);
      p.Frame();
      CHECK(Calls() == host + "u");  // to the cast's end
      p.MotionEnd();
      CHECK(Calls() == host + "x" && p.Get(608) == 6);
      p.Frame();
      cast();
      CHECK(Last().who == kSpell);  // the next enter decides again
      p.MotionEnd(), p.Frame();
      w.m.W32(obj + word, 0x1234);  // an enter with such an object
      cast();
      CHECK(Calls() == host + "e " + host + "u");
    }
}

void TestTwoPlayers() {
  World w;
  Player a(0), b(1);
  a.With(0, kGlyph, kShanoa).With(1, kSpell, kCharlotte);
  b.With(0, kSub, kCharlotte).With(2, kSpell, kShanoa);
  g_case = "two players";
  const auto both = [&] {
    a.Frame();
    const std::string s = Calls();
    b.Frame();
    return s + " | " + Calls();
  };
  CHECK(a.Press(2, kShanoa) && b.Press(3, kShanoa));
  both();
  CHECK(both() == "gGe gGu | sGe sGu" && First().obj == b.DonorObj(2, kGround));
  a.MotionEnd();
  CHECK(Calls() == "gGx" && b.Get(608) == 3);
  CHECK(both() == " | sGu" && a.Press(2, kCharlotte));
  both();
  CHECK(both() == "sGe sGu | sGu" && w.m.R32(a.St(23) + 24) == ShotWait(kSpell));
  b.MotionEnd();
  CHECK(Calls() == "sGx" && a.Get(608) == 2);
  b.InAir(15), b.Put(580, 0);
  CHECK(b.Press(5, kCharlotte));
  CHECK(both() == "sGu | bAe bAu" && First().obj == b.DonorObj(0, kAir));
  CHECK(both() == "sGu | bAu");
  g_case = "a player without donors beside them";
  Player c(2);
  CHECK(c.Press(2, kCharlotte));
  c.Frame(), c.Frame();
  CHECK(Calls() == "hGe hGu");
}

// ---- another PC's player here: PAMA sets the state, PAAT the request (entry 115)
void TestRemoteCopy() {
  for (const bool together : {true, false}) {
    World w;
    Player p(0);
    p.All();
    p.Put(556, 0);
    g_case = together ? "copy: state 23 and the request in one frame" : "copy: the request a frame after state 23";
    p.Put(316, kShanoa), p.Put(312, 3);  // of an older cast
    p.SetState(23);
    if (together) p.Remote(4, kCharlotte);
    p.Frame();
    // the enter finds no request: the host's goes back to idle, which takes one that is there in the same update
    CHECK(Calls() == "hGe" && p.Get(572) == 1 && p.Get(580) == (together ? 23u : 0u));
    if (!together) {
      p.Remote(4, kCharlotte);
      p.Frame();
      CHECK(Calls().empty() && p.Get(580) == 23);
    }
    p.Frame();
    CHECK(Calls() == "sGe sGu" && p.Get(608) == 4 && p.Get(572) == 23);
    // a new request before the copy's cast is over (its owner's is): the old one's update ends it, then the new one's enter
    p.Remote(2, kSimon);
    p.Frame();
    CHECK(Calls() == "sGu" && p.Get(580) == 23 && p.Get(608) == 2);
    p.Frame();
    CHECK(Calls() == "bGe bGu");
    p.Remote(2, kSoma);
    p.Frame(), p.Frame();
    CHECK(Calls() == "hGe hGu");
    p.MotionEnd(), p.Frame();
    p.InAir(15);
    g_case += ", then in the air";
    p.Remote(3, kCharlotte), p.Frame();
    CHECK(Calls() == "sAe sAu");
    p.Remote(3, kShanoa), p.Frame();  // (an air state runs the enter over the running cast)
    CHECK(Calls() == "gAe gAu" && p.Get(584) == 75);
  }
}

// ---- the button's question: entry 112 (the same code in all 12 modules) with each frame's own entry 283, as modules_game.cpp
// answers the two. The donor's rule for the air counts for its casts, the frame's own for everything else.
struct Frame283 {
  const char* name;
  u32 rule;
  bool (*air_ok)(u32 index, u32 type);  // its own rule, as its code reads (index r5, weapon type r6)
};
const Frame283 kFrames[] = {
    {"a frame with no rule", 0x830ACD10, [](u32, u32) { return true; }},
    {"Jonathan", kRuleJonathan, [](u32, u32 type) { return type != 1; }},
    {"Charlotte", kRuleCharlotte, [](u32 i, u32) { return i != 1 && i != 3 && i != 17; }},
    {"Alucard", kRuleAlucard, [](u32 i, u32) { return i == 1 || i == 3; }},
    {"Maria", kRuleMaria, [](u32 i, u32) { return i != 4; }},
};
// The skill button with the answers on: 1 asked and taken, 0 refused; `answer` is what the game half says (castroute::Ask)
bool Button(Player& p, int answer, u32 kind, u32 index, u32 cls, u32 type) {
  namespace mod = hod::chars::modules;
  u32 r3 = 0;
  mod::AnswerAttack(mod::CastAskOf(answer), p.ctrl, g_mark, [&] { r3 = Run(gen_sub_830A5208, p.ctrl, kind, index, cls, type); });
  return r3 == 1;
}
void TestButton() {
  const u8 spell_air[] = {1, 3, 17}, dark_air[] = {1, 3};
  for (const Frame283& f : kFrames) {
    World w;
    w.m.W32(kCtrlVt + 4 * 283, f.rule);
    Player p(0), q(1);
    p.All();
    const Donor there = p.cast.d[1], gone{};
    const auto nothing_asked = [&] { return p.Get(604) == 6 && p.Get(608) == 6 && p.Get(640) == 0 && g_mark == 0; };
    const auto clear = [&] { p.Put(604, 6), p.Put(612, 3), p.Put(640, 0); };
    for (int air = 0; air < 2; ++air) {
      if (air) p.InAir(15), q.InAir(15);
      for (u32 i = 0; i < 32; ++i)
        for (u32 type = 0; type < 2; ++type) {
          g_case = std::string("button, ") + f.name + (air ? ", air" : ", ground") + ", index " + std::to_string(i) + ", type " + std::to_string(type);
          const bool own_ok = !air || f.air_ok(i, type);
          // the frame's own cast, and one of no group: its own rule
          CHECK(Button(p, castroute::kOwn, 2, i, kSoma, type) == own_ok && (own_ok ? p.Get(604) == 2 : nothing_asked()));
          clear();
          // another's cast: the donor's rule (Charlotte's list: not these; Alucard's: only these)
          const int spell = castroute::ask(there, 0, spell_air, 3, i, air != 0);
          const bool spell_ok = !air || (i != 1 && i != 3 && i != 17);
          CHECK(Button(p, spell, 3, i, kCharlotte, type) == spell_ok);
          if (spell_ok) CHECK(p.Get(604) == 3 && p.Get(312) == i && p.Get(316) == kCharlotte && p.Get(320) == type && p.Get(640) == 1 && !g_mark);
          else CHECK(nothing_asked());
          clear();
          const int dark = castroute::ask(there, 1, dark_air, 2, i, air != 0);
          CHECK(Button(p, dark, 5, i, kCharlotte, type) == (!air || i == 1 || i == 3));
          clear();
          // a donor that could not be built: nothing is asked for, so nothing is paid
          CHECK(!Button(p, castroute::ask(gone, 0, nullptr, 0, i, air != 0), 2, i, kShanoa, type) && nothing_asked());
        }
    }
    // refused by the module (a request is already there): the mark is gone, and the frame's own rule is back
    g_case = std::string("button, the mark, ") + f.name;
    const u32 bad = f.rule == kRuleAlucard ? 0 : f.rule == kRuleMaria ? 4 : 1;  // (an index this frame refuses in the air, with type 1)
    p.Put(604, 2);
    CHECK(!Button(p, castroute::kForeign, 3, bad, kCharlotte, 1) && g_mark == 0 && p.Get(604) == 2);
    clear();
    CHECK(Button(p, castroute::kOwn, 3, bad, kSoma, 1) == f.air_ok(bad, 1));
    clear();
    // it is one ctrl's: another player asked meanwhile has the frame's rule
    g_mark = q.ctrl;
    CHECK((Run(Resolve(f.rule), p.ctrl, 2, bad, 1) == 1) == f.air_ok(bad, 1) && Run(Resolve(f.rule), q.ctrl, 2, bad, 1) == 1);
    g_mark = 0;
    // weapon swings aren't the rule's affair
    CHECK(Button(p, castroute::kOwn, 0, bad, 0, 1));
    clear();
  }
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  FillFunctions();
  TestChoiceOnTheGround();
  TestHostsOwn();
  TestCrouch();
  TestAir();
  TestGroundAfterAir();
  TestAirControl();
  TestLandingHandOver();
  TestLandingEnds();
  TestHurt();
  TestDonorCalls();
  TestForcedState();
  TestForcedAir();
  TestAddressUsedAgain();
  TestTwoPlayers();
  TestRemoteCopy();
  TestButton();
  if (g_fail) std::printf("test_castroute: %d of %d checks FAILED\n", g_fail, g_checks);
  else std::printf("test_castroute: ok (%d checks)\n", g_checks);
  return g_fail ? 1 : 0;
}
