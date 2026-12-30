// openhod: weapon skills and martial arts of other characters (chars/commands_game.cpp; HoD Tools
// docs/research/charhost/CAST_ROUTER_PLAN.md 8.2) under the game's own code: the exe's command step sub_82449A40, its
// weapon-skill lookup sub_82451CB0 and the history's clearing (gen/command_exe.inc), and ctrl entries 89, 265, 267, 268
// and the command block of Jonathan (martial arts), Soma (weapon skills) and Yoko (no table of her own), as recompiled.
//
// The step runs for every character, so the first thing proven is that one without command groups gets the game's own
// step bit for bit: both on the same random histories, all of memory and the registers compared.
#include "gen_harness.h"

#include <map>
#include <random>
#include <string>
#include <vector>

#include "../behaviour/bh_charuuid.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_charcommand.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;

static int g_checks = 0;
static std::string g_case;
#define CHECK(c)                               \
  do {                                         \
    ++g_checks;                                \
    EXPECT(c, "%s  [%s]", #c, g_case.c_str()); \
  } while (0)

// ---- the compiler's register save / restore
static std::vector<PPCContext> g_saved;
#define SAVE(n)                                                      \
  extern "C" REX_FUNC(__savegprlr_##n) { g_saved.push_back(ctx); }   \
  extern "C" REX_FUNC(__restgprlr_##n) {                             \
    const PPCContext& s = g_saved.back();                            \
    ctx.r18 = s.r18, ctx.r19 = s.r19, ctx.r20 = s.r20, ctx.r21 = s.r21, ctx.r22 = s.r22, ctx.r23 = s.r23; \
    ctx.r24 = s.r24, ctx.r25 = s.r25, ctx.r26 = s.r26, ctx.r27 = s.r27, ctx.r28 = s.r28, ctx.r29 = s.r29; \
    ctx.r30 = s.r30, ctx.r31 = s.r31;                                \
    g_saved.pop_back();                                              \
  }
SAVE(18)
SAVE(28)
SAVE(29)

namespace {
constexpr u32 kEnt = 0x40000000, kCtrl = 0x40002000, kVt = 0x40004000, kObj = 0x40005000, kObjVt = 0x40005100;
constexpr u32 kHead = 0x40006000, kNodes = 0x40006100, kWordsAt = 0x40007000, kTables = 0x40008000, kHeap = 0x40100000;
constexpr u32 kStack = 0x70010000, kFake = 0x7F000000;  // (kFake + 4 * entry: the test's own ctrl entries)
constexpr u32 kWeaponObj = 0x40009000, kSkillObj = 0x40009100, kArtRows = 0x4000A000, kWeaponRows = 0x4000B000,
              kSkillRows = 0x4000C000;

struct World {
  double mp = 100;
  int facing = 0;             // entry 162
  bool held = false;
  u32 owned = 0xFFFF;         // the arts, a bit each
  u32 knows = 0;              // entry 95: the weapon skills the module does
  bool caps = true;
} g_w;
std::map<u32, PPCFunc*> g_fn;
u32 g_alloc = kHeap;
int g_freed = 0, g_resets = 0;
u32 g_set_state = 0;
double g_paid = 0;
}  // namespace

// ---- the exe's functions around the step
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = g_alloc, g_alloc += (ctx.r4.u32 + 31) & ~15u; }
extern "C" REX_FUNC(sub_825FC588) { ++g_freed; }
extern "C" REX_FUNC(sub_823C8BE8) { ctx.r3.u64 = ctx.r3.u32 - 0x33; }        // an item id's index: weapons start at 0x33
extern "C" REX_FUNC(sub_8246C700) { ctx.r3.u64 = 40 + ctx.r3.u32; }          // a weapon's class
extern "C" REX_FUNC(sub_8246E8E8) { ctx.r3.u64 = kArtRows + 60 * ctx.r3.u32; }
extern "C" REX_FUNC(sub_8246D8E8) {                                          // a table's row
  if (ctx.r6.u32 == 150) ctx.r3.u64 = kWeaponRows + 150 * ctx.r5.u32;
  else if (ctx.r6.u32 == 54) ctx.r3.u64 = kSkillRows + 54 * ctx.r5.u32;
  else std::printf("FAIL: a row of %u bytes\n", ctx.r6.u32), ++g_fail;
}
extern "C" REX_FUNC(sub_823CAC80) { ctx.r3.u64 = ctx.r3.u32 == 12 && g_w.owned >> ctx.r4.u32 & 1; }
extern "C" REX_FUNC(sub_823CA298) { ctx.r3.u64 = ctx.r3.u32 == 12 ? 0xABCD0000u | REX_LOAD_U16(kArtRows + 60 * ctx.r4.u32 + 34) : 0; }
#include "gen/command_exe.inc"
#include "gen/command_jonathan.inc"
#include "gen/command_soma.inc"
#include "gen/command_yoko.inc"
extern "C" REX_FUNC(sub_82451CB0) { gen_sub_82451CB0(ctx, base); }
extern "C" REX_FUNC(sub_824F6238) { gen_sub_824F6238(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82449A40) { gen_sub_82449A40(ctx, base); }
extern "C" REX_FUNC(sub_82449A40);  // the port

namespace {

REX_FUNC(Mp) { ctx.f1.f64 = g_w.mp; }
REX_FUNC(Pay) { g_paid += ctx.f1.f64; }
REX_FUNC(Held) { ctx.r3.u64 = g_w.held; }
REX_FUNC(SetState) { g_set_state = ctx.r4.u32; }
REX_FUNC(Knows) { ctx.r3.u64 = 0xFF00 | (ctx.r4.u32 < 32 && g_w.knows >> ctx.r4.u32 & 1); }
REX_FUNC(Facing) { ctx.r3.s64 = g_w.facing; }
REX_FUNC(Reset) { ++g_resets; }
// (the behaviour engine's martial query thunk: a row of a script slot answers "no command")
REX_FUNC(NoCommand) { REX_STORE_U32(ctx.r5.u32, 0); REX_STORE_U32(ctx.r6.u32, 0xFFFFFFFFu); }

enum Module { kJonathan, kSoma, kYoko };
struct Code {
  PPCFunc *e89, *e267, *e268, *block;
};
const Code kCode[] = {{gen_sub_831365E8, gen_sub_83136660, gen_sub_831368C0, gen_sub_8313CCE0},
                      {gen_sub_830A6680, gen_sub_830A66F8, gen_sub_830A6958, gen_sub_830AC148},
                      {gen_sub_834042E0, gen_sub_83404358, gen_sub_834045B8, gen_sub_8340D728}};

struct Own {  // a row of the character's own table
  std::vector<u32> input;
  u32 state, art;
};
const std::vector<Own> kNone, kArts = {{{0x40, 2, 8, 1}, 37, 4}, {{0x40, 2, 8, 1, 4}, 38, 5}, {{0x40, 2, 1, 8, 2}, 39, 8},
                                       {{0x40, 4, 8}, 40, 0}},
                         kSkills = {{{0x60, 2, 0xA, 8}, 37, 0}};

charcmd::Row g_rows[8];
int g_nrows = 0, g_asked = 0;
int Rows(uint8_t*, uint32_t ctrl, charcmd::Row* out, int max) {
  ++g_asked;
  if (ctrl != kCtrl) return 0;
  int n = 0;
  for (; n < g_nrows && n < max; n++) out[n] = g_rows[n];
  return n;
}
void Art(u32 art, u32 to, std::initializer_list<u8> in) {
  charcmd::Row r{charcmd::kMartialArt, u8(to), u8(art), {}, 0};
  std::copy(in.begin(), in.end(), r.input);
  g_rows[g_nrows++] = r;
}
void Skills(u32 to, u32 skills) { g_rows[g_nrows++] = {charcmd::kWeaponSkill, u8(to), 0, {0x60, 2, 0xA, 8}, skills}; }
void Uppercut(u32 to = 50) { Art(0, to, {0x40, 4, 8}); }

void Build(GuestMem& m, Module mod, const std::vector<Own>& own, int kind, bool dead_row = false) {
  for (u32 a = kEnt; a < kEnt + 0x10000; a += 4) m.W32(a, 0);
  m.W32(kEnt + 2340, kCtrl), m.W32(kCtrl, kVt), m.W32(kEnt + 2504, kWordsAt);
  for (u32 e = 0; e < 300; e++) m.W32(kVt + 4 * e, kFake + 4 * e);
  const Code& c = kCode[mod];
  g_fn = {{kFake + 4 * 36, Mp}, {kFake + 4 * 37, Pay}, {kFake + 4 * 42, Held}, {kFake + 4 * 86, SetState}, {kFake + 4 * 95, Knows},
          {kFake + 4 * 162, Facing}, {kFake + 4 * 89, c.e89}, {kFake + 4 * 267, c.e267},
          {kFake + 4 * 268, dead_row ? NoCommand : c.e268}, {kFake + 0x1000, Reset},
          {0x823CAC80, sub_823CAC80}, {0x823CA298, sub_823CA298}};
  // the state object, and what the block looks at
  m.W32(kObj, kObjVt), m.W32(kObj + 4, kCtrl), m.W32(kObjVt + 16, kFake + 0x1000);
  m.W32(kCtrl + 556, 1), m.W8(kCtrl + 596, 1), m.W32(kCtrl + 832, 0x823CA298), m.W32(kCtrl + 836, 0x823CAC80);
  if (!own.empty()) {
    u32 at = kTables + 0x100;
    m.W32(kCtrl + 332, kTables), m.W32(kCtrl + 336, kTables + 0x40), m.W32(kCtrl + 340, u32(own.size())), m.W32(kCtrl + 344, kind);
    m.W32(kCtrl + 348, kTables + 0x80);
    for (u32 i = 0; i < own.size(); i++) {
      m.W32(kTables + 4 * i, at), m.W32(kTables + 0x40 + 4 * i, own[i].state), m.W32(kTables + 0x80 + 4 * i, own[i].art);
      for (u32 t : own[i].input) m.W32(at, t), at += 4;
      at += 4;
    }
  }
  // the exe's tables: arts cost 10 + art, skills 20 + skill; weapon w has skill w - 1 (0: none), up to 40
  m.W32(0x8291D970, kWeaponObj), m.W32(kWeaponObj + 4, 1), m.W32(0x8291D9A8, kSkillObj), m.W32(kSkillObj + 4, 1);
  auto w16 = [&](u32 a, u32 v) { m.W8(a, u8(v >> 8)), m.W8(a + 1, u8(v)); };
  for (u32 i = 0; i < 16; i++) w16(kArtRows + 60 * i + 34, 10 + i);
  for (u32 i = 0; i < 27; i++) w16(kWeaponRows + 150 * i + 42, i), w16(kSkillRows + 54 * i + 34, 20 + i);
  // (the item types' first ids, 824... the walk's table: +4 per type, weapons are type 3)
  for (u32 t = 0; t <= 17; t++) m.W32(0x821D4878 + 4 * t, t <= 1 ? 0 : t == 2 ? 0x10 : t == 3 ? 0x33 : 0x100 * t);
  g_w = World{}, g_nrows = 0, g_paid = 0, g_resets = g_freed = 0, g_set_state = 0;
}
void History(GuestMem& m, const std::vector<u32>& h) {
  m.W32(kEnt + 2416, kHead), m.W32(kEnt + 2420, u32(h.size()));
  u32 prev = kHead;
  for (u32 i = 0; i < h.size(); i++) {
    const u32 n = kNodes + 16 * i;
    m.W32(prev, n), m.W32(n + 4, prev), m.W32(n + 8, h[i]), prev = n;
  }
  m.W32(prev, kHead), m.W32(kHead + 4, prev);
}
void Hands(GuestMem& m, u32 x, u32 y) { m.W32(kWordsAt, x ? 0x33 + x : 0), m.W32(kWordsAt + 4, y ? 0x33 + y : 0); }
bool Cleared(const GuestMem& m) { return m.R32(kEnt + 2420) == 0 && m.R32(kHead) == kHead && m.R32(kHead + 4) == kHead; }

u32 Step(GuestMem& m, PPCFunc* f = sub_82449A40) {
  PPCContext c = NewContext(kStack);
  c.r3.u64 = kEnt;
  f(c, m.base());
  return c.r3.u32;
}
struct Asked {
  u32 on, state, index, weapon, cls, hand;
  float cost;
  bool operator==(const Asked&) const = default;
};
Asked Request(const GuestMem& m) {
  const u32 c = m.R32(kCtrl + 376);
  float f;
  std::memcpy(&f, &c, 4);
  return {m.R8(kCtrl + 352), m.R32(kCtrl + 356), m.R32(kCtrl + 364), m.R32(kCtrl + 368), m.R32(kCtrl + 372), m.R32(kCtrl + 380), f};
}
const Asked kNothing{0, 0, 0, 0, 0, 0, 0.f};
u32 Mask(std::initializer_list<int> skills) {
  u32 b = 0;
  for (int s : skills) b |= 1u << s;
  return b;
}
u32 Range(int a, int b) {
  u32 r = 0;
  for (int i = a; i <= b; i++) r |= 1u << i;
  return r;
}
const std::vector<u32> kUp = {8, 0, 4, 0x44}, kDdf = {8, 0xA, 2, 0x22}, kDdfY = {8, 0xA, 2, 0x42},
                       kKnee = {1, 9, 8, 0xA, 2, 0x42}, kFist = {4, 1, 9, 8, 0xA, 2, 0x42};

std::vector<u32> Random(std::mt19937& rng) {
  static const u32 dirs[] = {0, 1, 2, 4, 8, 9, 0xA, 5, 6}, btn[] = {0, 0, 0, 0x20, 0x40, 0x60, 0x10};
  std::vector<u32> h(rng() % 21);
  for (u32& v : h) v = dirs[rng() % 9] | btn[rng() % 7];
  if (rng() % 2 && !h.empty()) {   // (often the end of a real input, sometimes with something in between)
    static const std::vector<u32> in[] = {{8, 4, 0x44}, {8, 0xA, 2, 0x22}, {1, 8, 2, 0x42}, {4, 1, 8, 2, 0x42}, {2, 8, 1, 2, 0x42},
                                          {2, 1, 8, 2, 0x42}, {8, 9, 1, 0x21}, {4, 2, 8, 1, 0x41}};
    std::vector<u32> t = in[rng() % 8];
    if (rng() % 3 == 0) t.insert(t.begin() + rng() % t.size(), dirs[rng() % 9]);
    for (size_t i = 0; i < t.size() && i < h.size(); i++) h[h.size() - 1 - i] = t[t.size() - 1 - i];
  }
  return h;
}

// ---- 1: nobody's step changes without command groups
void SameAsStock(GuestMem& a, GuestMem& b) {
  std::mt19937 rng(20261222);
  int taken = 0;
  for (int i = 0; i < 20000; i++) {
    const int who = i % 5;   // Jonathan, Soma, Yoko, Jonathan's rows as script slots, and with no engine at all
    const Module mod = who == 1 ? kSoma : who == 2 ? kYoko : kJonathan;
    Build(a, mod, who == 1 ? kSkills : who == 2 ? kNone : kArts, who == 1 ? 9 : 10, who == 3);
    g_w.mp = rng() % 30, g_w.facing = rng() % 2, g_w.owned = rng(), g_w.knows = rng();
    Hands(a, rng() % 27, rng() % 27);
    a.W32(kCtrl + 356, rng() % 8 ? 0 : 23);
    History(a, Random(rng));
    b.CopyFrom(a);
    bhfork::g_char_commands = who == 4 ? nullptr : Rows;
    const u32 heap = g_alloc = kHeap;
    PPCContext ca = NewContext(kStack), cb = ca;
    ca.r3.u64 = cb.r3.u64 = kEnt;
    sub_82449A40(ca, a.base());
    g_alloc = heap;
    gen_sub_82449A40(cb, b.base());
    taken += int(cb.r3.u32);
    g_case = "stock " + std::to_string(i);
    if (std::memcmp(&ca, &cb, sizeof ca)) CHECK(!"the registers are the stock step's");
    if (GuestMem::FirstDiff(a, b, kEnt, 0x10000) || GuestMem::FirstDiff(a, b, kStack - 0x1000, 0x1000) ||
        GuestMem::FirstDiff(a, b, kHeap, 0x1000))
      CHECK(!"memory, the stack below it included, is the stock step's");
    if (g_fail > 5) return;
  }
  g_case = "stock";
  CHECK(taken > 300);   // (the histories do hit commands)
  std::printf("  the stock step took %d commands\n", taken);
  bhfork::g_char_commands = Rows;
}

// ---- 2: the matcher against entry 267 itself, one row at a time and all of them
void Matcher(GuestMem& m) {
  std::mt19937 rng(7);
  int hits = 0;
  for (int i = 0; i < 20000; i++) {
    Own o;
    const int len = 1 + rng() % 6;
    for (int k = 0; k < len; k++) o.input.push_back(k ? 1u << rng() % 4 | (rng() % 4 ? 0 : 1u << rng() % 4) : 0x20u << rng() % 2);
    if (rng() % 4 == 0) o.input[0] = 0x60;
    if (rng() % 2) o.input = kArts[rng() % 4].input;
    o.state = 37, o.art = 0;
    Build(m, Module(i % 3), {o}, 9);   // (kind 9: 267 looks at the input alone)
    g_w.facing = rng() % 2;
    const std::vector<u32> h = Random(rng);
    for (u32 k = 0; k < h.size(); k++) m.W32(kHeap + 4 * k, h[k]);
    PPCContext c = NewContext(kStack);
    c.r3.u64 = kCtrl, c.r4.u64 = kHeap, c.r5.u64 = h.size(), c.r6.u64 = kHeap + 0x800;
    m.W32(kHeap + 0x800, 0);
    kCode[i % 3].e267(c, m.base());
    u8 row[charcmd::kMaxInput] = {};
    for (u32 k = 0; k < o.input.size(); k++) row[k] = u8(o.input[k]);
    const charcmd::Match got = charcmd::match(row, h.data(), int(h.size()), g_w.facing == 1);
    g_case = "matcher " + std::to_string(i);
    if ((got.len > 0) != (c.r3.s32 == 0) || (got.len && (got.len != int(o.input.size()) || u32(got.hand) != m.R32(kHeap + 0x800))))
      CHECK(!"the row matches as entry 267 says, with its hand");
    hits += got.len > 0;
    if (g_fail > 5) return;
  }
  g_case = "matcher";
  CHECK(hits > 1000 && hits < 15000);
}

// ---- 3: a character's own command wins or loses against a group's exactly by the rule, on random histories
void Mixed(GuestMem& a, GuestMem& b) {
  std::mt19937 rng(99);
  int own = 0, groups = 0;
  for (int i = 0; i < 20000; i++) {
    const bool soma = i & 1;
    Build(a, soma ? kSoma : kJonathan, soma ? kSkills : kArts, soma ? 9 : 10);
    g_w.mp = rng() % 40, g_w.facing = rng() % 2, g_w.owned = rng(), g_w.knows = soma ? Range(0, 5) | 1u << 18 : 0;
    Hands(a, rng() % 27, rng() % 27);
    const std::vector<u32> h = Random(rng);
    History(a, h);
    Art(3, 52, {0x40, 2, 8, 1, 4}), Art(7, 51, {0x40, 2, 8, 1, 2}), Skills(50, Range(6, 24));
    if (soma) Uppercut(49);
    b.CopyFrom(a);
    g_alloc = kHeap;
    const u32 took = Step(a);
    g_alloc = kHeap;
    const u32 stock = Step(b, gen_sub_82449A40);
    const Asked got = Request(a), was = Request(b);
    g_case = "mixed " + std::to_string(i);
    if (was.on && got == was) {   // the character's own: exactly the stock step's
      own++;
      if (took != stock || GuestMem::FirstDiff(a, b, kEnt, 0x10000)) CHECK(!"its own command: the stock step");
    } else if (got.on) {          // a group's: longer than its own, or its own did nothing
      groups++;
      int len = 0, mine = 0;
      for (int k = 0; k < g_nrows; k++)
        if (g_rows[k].to == got.state) len = charcmd::match(g_rows[k].input, h.data(), int(h.size()), g_w.facing == 1).len;
      if (was.on)
        for (const Own& o : soma ? kSkills : kArts)
          if (o.state == was.state) mine = int(o.input.size());
      if (!(len > mine) || took != 1 || !Cleared(a) || got.state < 49) CHECK(!"a group's command: longer than its own");
    } else if (was.on || took != stock || GuestMem::FirstDiff(a, b, kEnt, 0x10000)) {
      CHECK(!"nothing: as the stock step");
    }
    if (g_fail > 5) return;
  }
  g_case = "mixed";
  CHECK(own > 300 && groups > 300);
}

// ---- 4: named cases
void Named(GuestMem& m) {
  g_case = "Yoko: an Uppercut";
  Build(m, kYoko, kNone, 0), Uppercut(), History(m, kUp), g_w.owned = 1;
  CHECK(Step(m) == 1 && Request(m) == (Asked{1, 50, 0, 0xFFFFFFFF, 0, 1, 10.f}) && Cleared(m) && g_freed == 4);
  // and her own command block starts it
  auto block = [&](Module mod) {
    PPCContext c = NewContext(kStack);
    c.r3.u64 = kObj;
    kCode[mod].block(c, m.base());
    return c.r3.u32 & 0xFF;
  };
  CHECK(block(kYoko) == 1 && g_set_state == 50 && m.R32(kCtrl + 360) == 50 && g_paid == -10 && g_resets == 1);

  g_case = "not owned, too little MP, exactly enough";
  Build(m, kYoko, kNone, 0), Uppercut(), History(m, kUp), g_w.owned = ~1u;
  CHECK(Step(m) == 0 && Request(m) == kNothing && m.R32(kEnt + 2420) == 4);   // (the history is kept, as entry 267's -1)
  Build(m, kYoko, kNone, 0), Uppercut(), History(m, kUp), g_w.mp = 9.5;
  CHECK(Step(m) == 0 && Request(m) == kNothing && m.R32(kEnt + 2420) == 4);
  g_w.mp = 10;
  CHECK(Step(m) == 1 && Request(m).state == 50);

  g_case = "a request pending";
  Build(m, kYoko, kNone, 0), Uppercut(), History(m, kUp), m.W32(kCtrl + 356, 23);
  CHECK(Step(m) == 1 && m.R32(kCtrl + 356) == 23 && !m.R8(kCtrl + 352) && Cleared(m));   // (as entry 89 and the step do)

  g_case = "weapon skills on Yoko";
  Build(m, kYoko, kNone, 0), Skills(51, Range(6, 24)), Hands(m, 11, 8), History(m, kDdf);
  CHECK(Step(m) == 1 && Request(m) == (Asked{1, 51, 10, 11, 51, 0, 30.f}));             // X: weapon 11, skill 10
  History(m, kDdfY), m.W32(kCtrl + 356, 0);
  CHECK(Step(m) == 1 && Request(m) == (Asked{1, 51, 7, 8, 48, 1, 27.f}));               // Y: weapon 8, skill 7
  CHECK(block(kYoko) == 1 && g_set_state == 51 && g_paid == -27);
  for (auto [x, why] : {std::pair<u32, const char*>{0, "no weapon"}, {27 - 1, "skill 25 isn't Alucard's"}, {3, "skill 2 is Soma's"}}) {
    g_case = why;
    Build(m, kYoko, kNone, 0), Skills(51, Range(6, 24)), Hands(m, x, 11), History(m, kDdf);
    CHECK(Step(m) == 0 && Request(m) == kNothing && m.R32(kEnt + 2420) == 4);
  }
  g_case = "a weapon without a skill";
  Build(m, kYoko, kNone, 0), Skills(51, Range(0, 5)), Hands(m, 1, 0), History(m, kDdf);
  for (u32 k = 0; k < 2; k++) m.W8(kWeaponRows + 150 + 42 + k, 0);
  CHECK(Step(m) == 0 && Request(m) == kNothing);
  g_case = "something else in the hand";
  Build(m, kYoko, kNone, 0), Skills(51, Range(0, 24)), History(m, kDdf), m.W32(kWordsAt, 0x401);
  CHECK(Step(m) == 0 && Request(m) == kNothing);
  g_case = "skill 19: the same weapon in both hands";
  Build(m, kYoko, kNone, 0), Skills(51, Range(6, 24)), Hands(m, 20, 11), History(m, kDdf);
  CHECK(Step(m) == 0 && Request(m) == kNothing);
  Hands(m, 20, 20);
  CHECK(Step(m) == 1 && Request(m).index == 19);

  g_case = "Soma with Alucard's skills";
  Build(m, kSoma, kSkills, 9), g_w.knows = Range(0, 5) | 1u << 18, Skills(51, Range(6, 24)), Hands(m, 3, 11), History(m, kDdf);
  CHECK(Step(m) == 1 && Request(m).state == 37 && Request(m).index == 2);               // his own weapon: his own state
  m.W32(kCtrl + 356, 0), History(m, kDdfY);
  CHECK(Step(m) == 1 && Request(m).state == 51 && Request(m).index == 10);              // Alucard's: the borrowed one
  CHECK(block(kSoma) == 1 && g_set_state == 51 && m.R32(kCtrl + 360) == 51);
  g_case = "Soma's skill 18, in both lists";
  Build(m, kSoma, kSkills, 9), g_w.knows = Range(0, 5) | 1u << 18, Skills(51, Range(6, 24)), Hands(m, 19, 0), History(m, kDdf);
  CHECK(Step(m) == 1 && Request(m).state == 37 && Request(m).index == 18);
  g_case = "three groups' skills";
  Build(m, kYoko, kNone, 0), Skills(51, Mask({0, 1, 2, 3, 4, 5, 18})), Skills(50, Range(6, 24)), Skills(49, Mask({25}));
  for (auto [w, st] : {std::pair<u32, u32>{1, 51}, {19, 51}, {7, 50}, {26, 49}}) {
    m.W32(kCtrl + 356, 0), Hands(m, w, 0), History(m, kDdf);
    CHECK(Step(m) == 1 && Request(m).state == st && Request(m).index == w - 1);
  }

  g_case = "one input, two meanings: Danger Knee and a weapon skill";
  Build(m, kJonathan, kArts, 10), Skills(51, Range(6, 24)), Hands(m, 11, 11), History(m, kKnee);
  CHECK(Step(m) == 1 && Request(m).state == 37 && Request(m).index == 4);               // his own first
  g_w.owned = 0, m.W32(kCtrl + 356, 0), History(m, kKnee);
  CHECK(Step(m) == 1 && Request(m).state == 51 && Request(m).index == 10);              // not owned: the skill
  Build(m, kYoko, kNone, 0), Skills(51, Range(6, 24)), Art(4, 50, {0x40, 2, 8, 1}), Hands(m, 11, 11), History(m, kKnee);
  CHECK(Step(m) == 1 && Request(m).state == 50 && Request(m).index == 4);               // a group's art before a skill
  g_case = "the longer input";
  Build(m, kYoko, kNone, 0), Art(4, 50, {0x40, 2, 8, 1}), Art(5, 51, {0x40, 2, 8, 1, 4}), History(m, kFist);
  CHECK(Step(m) == 1 && Request(m).state == 51);
  g_w.owned = 1u << 4, m.W32(kCtrl + 356, 0), History(m, kFist);
  CHECK(Step(m) == 1 && Request(m).state == 50);                                        // not owned: the next best

  g_case = "a row of the character's own that is a script slot";
  Build(m, kJonathan, {{{0x40, 2, 8, 1, 4}, 37, 3}}, 10, true), Art(5, 51, {0x40, 2, 8, 1, 4}), History(m, kFist);
  CHECK(Step(m) == 1 && Request(m).state == 51);
  Build(m, kJonathan, {{{0x40, 2, 8, 1, 4}, 37, 3}}, 10, true), Uppercut(), History(m, kFist);
  CHECK(Step(m) == 0 && Request(m) == kNothing && Cleared(m));                          // (nobody's: as without groups)

  g_case = "facing the other way";
  Build(m, kYoko, kNone, 0), Skills(51, Range(6, 24)), Hands(m, 11, 0), g_w.facing = 1, History(m, {8, 9, 1, 0x21});
  CHECK(Step(m) == 1 && Request(m).state == 51);
  Build(m, kYoko, kNone, 0), Skills(51, Range(6, 24)), Hands(m, 11, 0), g_w.facing = 1, History(m, kDdf);
  CHECK(Step(m) == 0 && Request(m) == kNothing);

  g_case = "no history";
  Build(m, kYoko, kNone, 0), Uppercut(), History(m, {}), g_asked = 0;
  CHECK(Step(m) == 0 && Request(m) == kNothing && !g_asked);
  g_case = "the caller's registers";
  Build(m, kYoko, kNone, 0), Uppercut(), History(m, kUp);
  PPCContext c = NewContext(kStack);
  c.r3.u64 = kEnt, c.r14.u64 = 14, c.r31.u64 = 31, c.f31.f64 = 3.5, c.lr = 0x82446E70;
  const PPCContext was = c;
  sub_82449A40(c, m.base());
  CHECK(c.r3.u32 == 1 && c.r1.u64 == was.r1.u64 && c.r14.u64 == 14 && c.r31.u64 == 31 && c.f31.f64 == 3.5 && c.lr == was.lr);
}

}  // namespace

int main() {
  static GuestMem a, b;
  for (GuestMem* m : {&a, &b}) {
    m->Map(kEnt, 0x10000), m->Map(kHeap, 0x2000), m->Map(kStack - 0x4000, 0x5000);
    m->Map(0x8291D000, 0x1000), m->Map(0x821D4000, 0x1000), m->Map(0x828F5000, 0x1000);
  }
  gen_harness::g_resolve = [](u32 fn) -> PPCFunc* {
    const auto it = g_fn.find(fn);
    return it == g_fn.end() ? nullptr : it->second;
  };
  bhfork::g_char_commands = Rows;
  SameAsStock(a, b);
  Matcher(a);
  Mixed(a, b);
  Named(a);
  std::printf("test_charcommands: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
