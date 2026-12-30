// openhod: a mod's copy of one of the game's skills is cast as its original (src/hod/items/castas.h): the skill button's port
// (items_walks.cpp, copied by walks_extract.py) asks a ctrl for the cast, the game's own cast states of Charlotte, Soma and Maria
// (gen/castas_*.inc) queue the shot, and the late update's port hands the queue on. The copy's shot must be the original's
// in everything but the index: above all tied to the state (record +16) where the original's is.
#include "gen_harness.h"

#include <cstring>
#include <vector>

#include "../items/castas.h"
#include "../items/items.h"
#include "../items/items_shots.h"
#include "../items/walk_exit.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace ca = hod::items::castas;
namespace sh = hod::items::shots;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {
constexpr u32 kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kClasses[16] = {0, 0, 0, 1, 0, 2, 3, 4, 5, 6, 7, 8, 0, 0, 0, 0};  // the exe's table after the types
constexpr u32 kPlayer = 0x60000000, kCtrl = 0x60002000, kVt = 0x60003000, kEquip = 0x60004000, kPad = 0x60005000;
constexpr u32 kQueue = 0x60006000, kState = 0x60007000, kStateVt = 0x60008000, kStack = 0x70000000;
constexpr u32 kFnBase = 0x82FF0000;  // the fake vtables' functions: kFnBase + the entry's offset
bool g_refuse = false;
std::vector<std::vector<u32>> g_cast;  // the records the late update took
}  // namespace

// ---- what the button calls
extern "C" REX_FUNC(sub_823C8BE8) { ctx.r3.u64 = hod::items::Decode(kTypes, ctx.r3.u32).index; }
static u32 g_price_index = 0;
extern "C" REX_FUNC(sub_823CA298) { g_price_index = ctx.r4.u32, ctx.r3.u64 = 5; }
extern "C" REX_FUNC(sub_823CA4E0) { ctx.r3.u64 = 1; }
extern "C" REX_FUNC(sub_82451610) {}
namespace hod::chars::sets {
static void OnSkillGate(PPCContext&, uint8_t*) {}
}  // namespace hod::chars::sets
extern "C" REX_FUNC(sub_8244D2B8) { ctx.r3.u64 = ctx.r3.u32 != 0; }  // the tied shot is out
extern "C" REX_FUNC(sub_823CA6D8) { ctx.r3.u64 = 1; }
static u32 g_group = 0;  // a soul's group: 5 comes out on the button
extern "C" REX_FUNC(sub_8246EA48) { ctx.r3.u64 = g_group; }
extern "C" REX_FUNC(sub_8246EC00) { ctx.r3.u64 = 5; }
static std::vector<u32> g_out;  // the guardian souls that came out
extern "C" REX_FUNC(sub_82487EF8) { g_out.push_back(ctx.r4.u32), ctx.r3.u64 = 0x777; }
extern "C" REX_FUNC(sub_82448730) {}
extern "C" REX_FUNC(sub_82453960) {}
extern "C" REX_FUNC(sub_82459E30) {}
extern "C" REX_FUNC(sub_82487E28) {}
extern "C" REX_FUNC(sub_82487E90) {}
// a shot's base constructor: the pair it asks its rows for
static std::vector<sh::Pair> g_rows;
static void Asked(const PPCContext& ctx) { g_rows.push_back({ctx.r3.u32, ctx.r4.u32}); }
extern "C" REX_FUNC(sub_82481D60) {}
extern "C" REX_FUNC(sub_8245CD58) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_82533088) { Asked(ctx), ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_82533878) { Asked(ctx), ctx.f1.f64 = 0; }
extern "C" REX_FUNC(sub_82533C60) { Asked(ctx), ctx.f1.f64 = 0; }
namespace hod::items::walks {
static inline uint64_t BuildId(uint8_t*, uint64_t word, uint64_t index) { return hod::items::BuildId(kTypes, word, index); }
static inline void ShotRow(PPCRegister* type, PPCRegister* index) {  // (items_walks.cpp's own helper)
  const sh::Pair asked{type->u32, index->u32}, row = sh::RowOf(asked.type, asked.index);
  if (row != asked) type->u64 = row.type, index->u64 = row.index;
}
}  // namespace hod::items::walks
static std::vector<PPCContext> g_saved;
#define SAVE(n)                                                  \
  extern "C" REX_FUNC(__savegprlr_##n) { g_saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                         \
    const PPCContext& s = g_saved.back();                        \
    ctx.r25 = s.r25, ctx.r26 = s.r26, ctx.r27 = s.r27, ctx.r28 = s.r28, ctx.r29 = s.r29, ctx.r30 = s.r30, ctx.r31 = s.r31; \
    g_saved.pop_back();                                          \
  }
SAVE(25)
SAVE(26)
SAVE(27)
SAVE(28)
SAVE(29)
#define REX_HOOK_RAW(name) extern "C" REX_FUNC(name)
#include "castas_ports.inc"
#include "castas_cuts.inc"

// ---- what the states call: the motion, the voice and the base state's own work do nothing here
// (what each is asked is kept: the copy's cast must ask the same, its motion among it)
static std::vector<std::vector<u32>> g_asked;
static void Ask(const PPCContext& ctx, u32 fn) {
  g_asked.push_back({fn, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32, ctx.r7.u32});
}
#define NOTHING(name) \
  extern "C" REX_FUNC(name) { Ask(ctx, __LINE__), ctx.r3.u64 = 0; }
NOTHING(sub_831CA230) NOTHING(sub_831CA8B8) NOTHING(sub_831CAEE0) NOTHING(sub_831CBCB8) NOTHING(sub_831CBEB8)
NOTHING(sub_830A19F8) NOTHING(sub_830AA868) NOTHING(sub_830AAAE0) NOTHING(sub_830AC380) NOTHING(sub_830AC3D8)
NOTHING(sub_830AC580) NOTHING(sub_83499A78) NOTHING(sub_8349A110) NOTHING(sub_8349B530) NOTHING(sub_8349B638)
NOTHING(sub_8349B730)
NOTHING(sub_83012070)
NOTHING(sub_8301C148)
NOTHING(sub_8301C840)
NOTHING(sub_83012B08)
NOTHING(sub_8301BD18)
NOTHING(sub_8301BF70)
NOTHING(sub_8301CB90)
NOTHING(sub_8301D9E8)
NOTHING(sub_8301DA40)
NOTHING(sub_8301DAC8)
NOTHING(sub_8301DBC0)
#define COPIES(name) \
  extern "C" REX_FUNC(name) { std::memcpy(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
COPIES(sub_831D19D0)
COPIES(sub_83024C40)
COPIES(sub_830B2AE0)
COPIES(sub_834A19C0)
#include "gen/castas_alucard.inc"
#include "gen/castas_charlotte.inc"
#include "gen/castas_maria.inc"
#include "gen/castas_soma.inc"

// a cast fires through the factory, which takes the shot it makes; a second one inside makes its own
static std::vector<sh::Pair> g_made;
extern "C" REX_FUNC(openhod_port_sub_8244CA98);
extern "C" REX_FUNC(__imp__sub_8244CA98) {
  const u32 type = ctx.r5.u32 == 4 ? 2 : ctx.r5.u32 == 3 ? 0 : 8;
  const sh::Pair shot = sh::TakeShot(type, ctx.r4.u32);
  g_made.push_back(shot);
  const sh::Build build(base, type, ctx.r4.u32, shot);
  g_made.push_back(sh::TakeShot(type, ctx.r4.u32));
  ctx.r3.u64 = 0x60008800, ctx.r6.u64 = shot.type, ctx.r7.u64 = shot.index, ctx.r10.u64 = 0;
  sub_82534A18(ctx, base);
}

extern "C" REX_FUNC(sub_8244CE88);
extern "C" REX_FUNC(__imp__sub_8244CE88) {
  for (u32 r = REX_LOAD_U32(kCtrl + 424); r < REX_LOAD_U32(kCtrl + 428); r += 44) {
    std::vector<u32> rec;
    for (u32 i = 0; i < 44; i += 4) rec.push_back(REX_LOAD_U32(r + i));
    g_cast.push_back(rec);
  }
  REX_STORE_U32(kCtrl + 428, kQueue);
}

namespace {

// the ctrl's vtable: +448 the button's question, which keeps the cast; +144 the MP; every other entry answers 0
REX_FUNC(VtTake) {
  if (g_refuse) {
    ctx.r3.u64 = 0;
    return;
  }
  ctx.r8 = {}, ctx.r3.u64 = kCtrl;
  gen_sub_831C3F18(ctx, base);
  REX_STORE_U32(kCtrl + 608, ctx.r4.u32);  // (the next state update's step)
  ctx.r3.u64 = 1;
}
REX_FUNC(VtMp) { ctx.f1.f64 = 1000.0; }
REX_FUNC(VtZero) { Ask(ctx, kFnBase), ctx.r3.u64 = 0; }
REX_FUNC(VtMotion) { Ask(ctx, kStateVt), ctx.r3.u64 = 0; }  // a state's +20: the motion r4
REX_FUNC(VtOne) { ctx.r3.u64 = 1; }
REX_FUNC(VtPad) { ctx.r3.u64 = kPad; }
u32 g_state_asked = 0, g_voice_of = 0;
REX_FUNC(VtSetState) { g_state_asked = ctx.r4.u32, ctx.r3.u64 = 0; }
REX_FUNC(VtVoice) { Ask(ctx, kFnBase), g_voice_of = ctx.r5.u32, ctx.r3.u64 = 0; }
PPCFunc* Resolve(u32 guest) {
  switch (guest - kFnBase) {
    case 344: return VtSetState;
    case 556: return gen_sub_830A5478;
    case 560: return gen_sub_830A5490;
    case 568: return VtOne;
    case 592: return VtOne;
    case 1116: return VtVoice;
    case 448: return VtTake;
    case 144: return VtMp;
    case 0x1014: return VtMotion;
    case 352: return VtOne;
    case 1084: return VtPad;
    default: return VtZero;
  }
}

struct Skill {
  const char* what;
  u32 type, original;  // the item type and index
  PPCFunc *ground, *air;
  bool tied;
};
const Skill kSkills[] = {
    {"Charlotte's spell 9", 8, 9, gen_sub_831C16A0, gen_sub_831C1920, true},
    {"Charlotte's spell 5", 8, 5, gen_sub_831C16A0, gen_sub_831C1920, false},
    {"Soma's soul 28", 6, 28, gen_sub_830A15D8, gen_sub_830A1FF0, true},
    {"Soma's soul 34", 6, 34, gen_sub_830A15D8, gen_sub_830A1FF0, true},
    {"Maria's beast 4", 11, 4, gen_sub_834914D8, gen_sub_834917F8, true},
    {"Alucard's dark magic 0", 7, 0, gen_sub_83011AB8, gen_sub_83012740, true},
    {"Alucard's dark magic 1", 7, 1, gen_sub_83011AB8, gen_sub_83012740, false},
    {"Maria's beast 1", 11, 1, gen_sub_834914D8, gen_sub_834917F8, false},
};
constexpr u32 kCopyIndex = 3000;  // (past every stock range: an extension id)

struct World {
  GuestMem m;
  std::vector<std::vector<u32>> asked;  // by the last cast's enter
  World() {
    gen_harness::g_resolve = Resolve;
    ca::ResetForTest();
    g_saved.clear(), g_cast.clear(), g_refuse = false;
    m.Map(0x821D4000, 0x1000), m.Map(kPlayer, 0x10000), m.Map(kStack, 0x20000);
    for (u32 image : {0x83000000u, 0x83080000u, 0x831B0000u, 0x83480000u}) m.Map(image, 0x60000);  // the modules' constants
    for (u32 i = 0; i < 17; ++i) m.W32(0x821D4878 + 4 * i, kTypes[i]);
    for (u32 i = 0; i < 16; ++i) m.W32(0x821D4878 + 104 + 4 * i, kClasses[i]);
    for (u32 i = 0; i < 0x1000; i += 4) m.W32(kVt + i, kFnBase + i), m.W32(kStateVt + i, kFnBase + 0x1000 + i);
    m.W32(kPlayer + 2340, kCtrl), m.W32(kPlayer + 2504, kEquip);
    m.W32(kCtrl, kVt), m.W32(kCtrl + 556, 1);
    m.W32(kCtrl + 424, kQueue), m.W32(kCtrl + 428, kQueue), m.W32(kCtrl + 432, kQueue + 44 * 8);
    m.W32(kState, kStateVt), m.W32(kState + 4, kCtrl);
    m.W32(kPad + 4, 0x80);
    m.Map(0x82100000, 0x10000);  // the exe's constants
    m.W32(kState + 12, kPad);
  }
  u32 Press(u32 item) {
    m.W32(kEquip + 32, item);  // slot 8, the one skill
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kPlayer;
    sub_82450C88(c, m.base());
    return c.r3.u32;
  }
  void Run(PPCFunc* f, u32 r3) {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = r3;
    f(c, m.base());
  }
  // the button, the state's enter, the late update: the shots the cast gets
  std::vector<std::vector<u32>> Cast(u32 item, PPCFunc* enter) {
    g_cast.clear();
    CHECK(Press(item) == 1);
    g_asked.clear();
    Run(enter, kState);
    asked = g_asked;
    Run(sub_8244CE88, kPlayer);
    return g_cast;
  }
};

u32 IdOf(u32 type, u32 index) {
  u32 id = 0;
  CHECK(hod::items::IdOf(kTypes, type, index, &id));
  return id;
}

void TestCopiesAsOriginals() {
  for (const Skill& s : kSkills) {
    const u32 shot = u32(sh::ShotTypeOf(s.type));
    sh::SetCopies({{shot, kCopyIndex, s.original}});
    for (PPCFunc* enter : {s.ground, s.air}) {
      World w;
      const auto own = w.Cast(IdOf(s.type, s.original), enter);
      const auto own_asked = w.asked;
      const auto copy = w.Cast(IdOf(s.type, kCopyIndex), enter);
      EXPECT(w.asked == own_asked, "%s: the copy's cast asks for another motion or voice", s.what);
      bool motion = false;
      for (const auto& a : own_asked) motion |= a[0] == kStateVt && a[2] != 0;
      if (enter == s.ground) EXPECT(motion, "%s: no motion seen", s.what);
      const auto again = w.Cast(IdOf(s.type, s.original), enter);
      CHECK(own == again && own.size() == copy.size());
      if (enter == s.ground) EXPECT(own.size() == 1 && (own[0][4] != 0) == s.tied, "%s: the game's own tie", s.what);
      for (size_t i = 0; i < own.size() && i < copy.size(); ++i) {
        EXPECT(own[i][0] == s.original && copy[i][0] == kCopyIndex, "%s: the shots' indexes %u, %u", s.what, own[i][0], copy[i][0]);
        auto as = copy[i];
        as[0] = own[i][0];
        EXPECT(as == own[i], "%s: the copy's shot is another one (tie %u, the original's %u)", s.what, copy[i][4], own[i][4]);
      }
    }
  }
}

void TestNotACopy() {
  World w;
  // no copies at all: what the button gives the ctrl is the item's index
  sh::SetCopies({});
  CHECK(w.Press(IdOf(8, 9)) == 1 && w.m.R32(kCtrl + 312) == 9);
  CHECK(w.Press(IdOf(8, kCopyIndex)) == 1 && w.m.R32(kCtrl + 312) == kCopyIndex);
  sh::SetCopies({{8, kCopyIndex, 9}, {10, 300, 133}});
  CHECK(w.Press(IdOf(8, 7)) == 1 && w.m.R32(kCtrl + 312) == 7);
  // another class with the same index, a weapon's copy, and classes that aren't skills
  CHECK(ca::ForModule(5, kCopyIndex) == 9 && ca::ForModule(6, kCopyIndex) == kCopyIndex && ca::ForModule(1, 300) == 300);
  CHECK(ca::ForModule(0, 300) == 300 && ca::ForModule(9, 300) == 300 && ca::ForModule(0xFFFFFFFF, 300) == 300);
}

// Whose shots stay: only the original's, of the copy the ctrl casts now, from a skill slot.
void TestQueue() {
  sh::SetCopies({{8, kCopyIndex, 9}, {8, kCopyIndex + 1, 9}});
  World w;
  const auto queue = [&](u32 index, u32 kind, u32 slot_kind) {
    const u32 at = w.m.R32(kCtrl + 428);
    w.m.W32(at, index), w.m.W32(at + 4, kind), w.m.W32(at + 40, slot_kind), w.m.W32(kCtrl + 428, at + 44);
  };
  const auto taken = [&] {
    g_cast.clear();
    w.Run(sub_8244CE88, kPlayer);
    std::vector<u32> out;
    for (const auto& r : g_cast) out.push_back(r[0]);
    return out;
  };
  using V = std::vector<u32>;
  CHECK(w.Press(IdOf(8, kCopyIndex)) == 1);
  queue(9, 5, 2), queue(9, 3, 2), queue(8, 5, 2), queue(9, 5, 1), queue(9, 5, 5);
  CHECK((taken() == V{kCopyIndex, kCopyIndex, kCopyIndex, 9, kCopyIndex}));
  CHECK(g_cast[1][1] == 5 && g_cast[1][7] == ca::OtherWord(3, 9) && g_cast[2][7] == ca::OtherWord(5, 8) && g_cast[0][7] == 0);
  // a refused cast changes nothing
  g_refuse = true;
  CHECK(w.Press(IdOf(8, kCopyIndex + 1)) == 0);
  queue(9, 5, 2);
  CHECK((taken() == V{kCopyIndex}));
  g_refuse = false;
  CHECK(w.Press(IdOf(8, kCopyIndex + 1)) == 1);
  queue(9, 5, 2);
  CHECK((taken() == V{kCopyIndex + 1}));
  // a weapon's attack since; then the original itself
  w.m.W32(kCtrl + 316, 1);
  queue(9, 5, 2);
  CHECK((taken() == V{9}));
  CHECK(w.Press(IdOf(8, 9)) == 1);
  queue(9, 5, 2);
  CHECK((taken() == V{9}));
  w.m.W32(kPlayer + 2340, 0);  // a player without a ctrl
  taken();
}

// Hellfire (dark magic 2) held: the state's update queues soul 3's shot in its place. A copy's is that shot too, as its own.
void TestHeldHellfire() {
  sh::SetCopies({{2, kCopyIndex, 2}});
  World w;
  const auto cast = [&](u32 index, bool held) {
    w.m.W32(kPad, held ? 0x80 : 0), w.m.W8(kState + 44, 0), w.m.W32(kState + 48, 0);
    CHECK(w.Press(IdOf(7, index)) == 1);
    w.Run(gen_sub_83011AB8, kState);
    w.Run(gen_sub_83011EC0, kState);
    g_cast.clear();
    w.Run(sub_8244CE88, kPlayer);
    CHECK(g_cast.size() == 1);
    return g_cast.empty() ? std::vector<u32>(11) : g_cast[0];
  };
  const auto fire = [&](const std::vector<u32>& r) {  // as sub_8244CE88 hands a record over; the word goes as 16 bits online
    g_made.clear(), g_rows.clear();
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kPlayer, c.r4.u64 = r[0], c.r5.u64 = r[1], c.r6.u64 = r[3], c.r7.u64 = r[4], c.r10.u64 = r[7] & 0xFFFF;
    openhod_port_sub_8244CA98(c, w.m.base());
  };
  auto tap = cast(2, false), tap_copy = cast(kCopyIndex, false), hold = cast(2, true), hold_copy = cast(kCopyIndex, true);
  CHECK(tap[0] == 2 && tap[1] == 4 && hold[0] == 3 && hold[1] == 3);  // the game's own
  CHECK(tap_copy[0] == kCopyIndex && tap_copy[1] == 4 && tap_copy[7] == 0);
  CHECK(hold_copy[0] == kCopyIndex && hold_copy[1] == 4 && hold_copy[7] == ca::OtherWord(3, 3));
  fire(hold);
  CHECK((g_made == std::vector<sh::Pair>{{0, 3}, {0, 3}}) && w.m.R32(0x60008800 + 360) == 0 && w.m.R32(0x60008800 + 356) == 3);
  fire(hold_copy);
  CHECK((g_made == std::vector<sh::Pair>{{0, 3}, {2, 2}}));  // soul 3's shot, once
  CHECK(g_rows.size() == 3);
  for (const sh::Pair& row : g_rows) CHECK((row == sh::Pair{2, kCopyIndex}));  // with the copy's row
  CHECK(w.m.R32(0x60008800 + 360) == 2 && w.m.R32(0x60008800 + 356) == kCopyIndex);
  fire(tap_copy);
  CHECK((g_made == std::vector<sh::Pair>{{2, 2}, {2, 2}}) && g_rows[0] == (sh::Pair{2, kCopyIndex}));
  // the same word where it means something else: tie slot 4, an item that is no copy
  hold_copy[4] = 4;
  fire(hold_copy);
  CHECK((g_made[0] == sh::Pair{2, 2}));
  hold_copy[4] = 0, hold_copy[0] = 1;
  fire(hold_copy);
  CHECK((g_made[0] == sh::Pair{2, 1}));
  // everything else of the copy's two shots is the original's
  tap_copy[0] = 2, hold_copy = cast(kCopyIndex, true), hold_copy[0] = 3, hold_copy[1] = 3, hold_copy[7] = 0;
  CHECK(tap_copy == tap && hold_copy == hold);
}

// Dark Metamorphosis (dark magic 0) out: the blood asks for its index and kind among the tied shots.
void TestBloodHeals() {
  sh::SetCopies({{2, kCopyIndex, 0}, {2, kCopyIndex + 1, 1}, {0, kCopyIndex, 0}});
  World w;
  const auto heals = [&](u32 slot, u32 index, u32 kind, bool out = true) {
    for (u32 k = 0; k < 5; ++k) w.m.W32(kPlayer + 2564 + 4 * k, 0), w.m.W32(kPlayer + 2584 + 4 * k, 0), w.m.W32(kPlayer + 2604 + 4 * k, 0);
    w.m.W32(kPlayer + 2564 + 4 * slot, out), w.m.W32(kPlayer + 2584 + 4 * slot, index), w.m.W32(kPlayer + 2604 + 4 * slot, kind);
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kPlayer;
    sub_82448600(c, w.m.base());
    return c.r3.u32;
  };
  for (u32 slot : {1u, 2u, 4u}) {
    CHECK(heals(slot, 0, 4) == 1 && heals(slot, 17, 9) == 1);          // the game's own two
    CHECK(heals(slot, kCopyIndex, 4) == 1);                            // the copy
    CHECK(heals(slot, kCopyIndex + 1, 4) == 0 && heals(slot, kCopyIndex, 3) == 0 && heals(slot, kCopyIndex, 9) == 0);
    CHECK(heals(slot, 1, 4) == 0 && heals(slot, 0, 3) == 0 && heals(slot, kCopyIndex, 4, false) == 0);
  }
}

// The guardian soul Soma holds: Final Guard 36, Medusa Head 47 and R. Medusa 67 start a state of his.
void TestGuardians() {
  for (const u32 original : {36u, 47u, 67u}) {
    sh::SetCopies({{0, kCopyIndex, original}});
    World w;
    w.m.W8(kCtrl + 596, 1), w.m.W32(kCtrl + 604, 6), w.m.W32(kCtrl + 608, 6);
    w.m.W32(kCtrl + 308, original == 36 ? 0 : 2);
    w.m.W32(kPad, 0x100), w.m.W32(kPad + 4, 0x100);
    const auto hold = [&](u32 index) {
      w.m.W32(kEquip + 48, index == 0xFFFFFFFF ? 0 : IdOf(6, index));
      w.Run(sub_824501D0, kPlayer);
      g_state_asked = 0;
      w.Run(gen_sub_830A3060, kState);
      return g_state_asked;
    };
    const u32 state = hold(original);
    CHECK(state == (original == 36 ? 39u : 38u));
    CHECK(hold(kCopyIndex) == state && hold(1) == 0);
    CHECK(hold(kCopyIndex) == state);
    // what it costs, read back from the module
    const auto price = [&] {
      PPCContext c = NewContext(kStack + 0x10000);
      c.r31.u64 = kPlayer, c.r3.u64 = kEquip;
      cut_sub_82445D78(c, w.m.base());
      return g_price_index;
    };
    CHECK(price() == kCopyIndex);
    // Final Guard's state queues its shot, tied
    w.m.W32(kState + 8, 0x60009000);
    g_cast.clear();
    w.Run(gen_sub_830A2790, kState);
    const u32 at = w.m.R32(kCtrl + 428);
    for (u32 i = 0; i < 44; i += 4) w.m.W32(at + i, 0);
    w.m.W32(at, 23), w.m.W32(at + 4, 3), w.m.W32(at + 40, 6), w.m.W32(kCtrl + 428, at + 44);  // every module's soul 23
    w.Run(sub_8244CE88, kPlayer);
    CHECK(g_cast.size() == 2 && g_cast[0][1] == 3 && g_cast[0][4] == 1 && g_cast[0][10] == 6 && g_cast[1][0] == 23);
    CHECK(g_cast[0][0] == (original == 36 ? kCopyIndex : 36u));
    // the soul put away, then the original held: nothing of the copy stays
    hold(0xFFFFFFFF);
    CHECK(w.m.R32(kCtrl + 760) == 0xFFFFFFFF);
    hold(original);
    CHECK(price() == original);
    g_cast.clear();
    w.Run(gen_sub_830A2790, kState);
    w.Run(sub_8244CE88, kPlayer);
    CHECK(g_cast.size() == 1 && g_cast[0][0] == 36);
  }
}

// A guardian soul comes out, the player's own and another player's: its voice is the original's, the shot asked for the copy's.
void TestGuardianVoice() {
  sh::SetCopies({{0, kCopyIndex, 21}});
  World w;
  g_group = 5, g_out.clear();
  w.m.W32(kPad, 0x100), w.m.W32(kPad + 4, 0x100);
  w.m.W32(kEquip + 48, IdOf(6, kCopyIndex));
  g_voice_of = 0;
  w.Run(sub_824501D0, kPlayer);
  CHECK(g_voice_of == 21 && g_out == std::vector<u32>{kCopyIndex} && w.m.R32(kPlayer + 2696) == kCopyIndex);
  World v;
  g_voice_of = 0, g_out.clear();
  v.m.W32(kPlayer + 2696, 0xFFFFFFFF);
  PPCContext c = NewContext(kStack + 0x10000);
  c.r3.u64 = kPlayer, c.r4.u64 = kCopyIndex, c.r5.u64 = 1;
  sub_824504F0(c, v.m.base());
  CHECK(g_voice_of == 21 && g_out == std::vector<u32>{kCopyIndex} && v.m.R32(kPlayer + 2696) == kCopyIndex);
  g_group = 0;
}

// Another player's skill pose (sub_824626F0): his module gets the original's index, for the item in his slot.
void TestOtherPlayersPose() {
  sh::SetCopies({{8, kCopyIndex, 9}, {2, kCopyIndex, 2}});
  World w;
  w.m.Map(0x821CA000, 0x1000);
  for (u32 i = 0; i < 6; ++i) w.m.W32(0x821CA52C + 4 * i, i < 2 ? 0xFFFFFFFF : 6 + i);  // slot kind -> equipment word
  const auto pose = [&](u32 item, u32 slot_kind) {
    w.m.W32(kEquip + 4 * (6 + slot_kind), item);
    PPCContext c = NewContext(kStack + 0x10000);
    c.r31.u64 = kPlayer, c.r27.u64 = slot_kind, c.r29.u64 = 0;
    cut_sub_824626F0(c, w.m.base());
    CHECK(g_cut_exit == 0x82462FC8 && c.r11.u32 == kFnBase + 460);
    return std::pair<u32, u32>{c.r5.u32, c.r6.u32};
  };
  CHECK((pose(IdOf(8, kCopyIndex), 2) == std::pair<u32, u32>{9, 5}) && (pose(IdOf(8, 9), 2) == std::pair<u32, u32>{9, 5}));
  CHECK((pose(IdOf(7, kCopyIndex), 5) == std::pair<u32, u32>{2, 4}) && (pose(IdOf(8, 7), 3) == std::pair<u32, u32>{7, 5}));
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  TestCopiesAsOriginals();
  TestNotACopy();
  TestQueue();
  TestHeldHellfire();
  TestBloodHeals();
  TestGuardians();
  TestGuardianVoice();
  TestOtherPlayersPose();
  std::printf(g_fail ? "test_castas: %d FAILED\n" : "test_castas: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
