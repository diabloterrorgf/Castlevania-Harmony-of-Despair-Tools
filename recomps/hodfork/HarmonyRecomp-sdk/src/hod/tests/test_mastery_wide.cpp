// openhod: a mod character's mastery through the game's three functions that index the mastery words by character
// (T-recomp-fork-chars-unlimited-table): the award sub_8245D008, the skill level sub_823CA6D8 and the menu's bar
// sub_823E5050. Their ports (src/hod/items/items_walks.cpp, copied by extract_ports.py at every run) run on a fake guest
// memory. Run id 0x120 earns points in its own row block and reads the same points back (before the wide_sites.py edits
// of 823CA798 / 823E518C its level read as 0 points); ids 1 and 16 keep the stock words; an id no record has gets none.
// The held Hellfire's level (items/hellfire.h): soul 3's level is dark magic 2's for Alucard (id 2), the higher of the two
// for a character with his dark_magic group (run id 0x120 here), its own for any other.
#include "gen_harness.h"

#include <cmath>

#include "../chars/rowblocks.h"
#include "../items/hellfire.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../items/items_mastery.h"
#include "../items/items_shots.h"
#include "../items/walk_exit.h"

namespace ch = hod::chars;
using gen_harness::GuestMem;
using gen_harness::NewContext;

// What items_walks.cpp's static helpers do (BuildId over the guest's type table; the stock inventory byte).
namespace hod::items::walks {
static inline uint64_t BuildId(uint8_t* base, uint64_t base_word, uint64_t index) {
  uint32_t t[17];
  for (uint32_t k = 0; k < 17; ++k) t[k] = REX_LOAD_U32(hod::items::kTypeTable + 4 * k);
  return hod::items::BuildId(t, base_word, index);
}
static inline void ShotAward(PPCRegister* type, PPCRegister* index) {
  const hod::items::shots::Pair asked{type->u32, index->u32}, row = hod::items::shots::AwardOf(asked.type, asked.index);
  if (row != asked) type->u64 = row.type, index->u64 = row.index;
}
static inline uint8_t InvLoad(uint8_t* base, uint32_t addr, uint32_t) { return REX_LOAD_U8(addr); }
}  // namespace hod::items::walks

namespace {
constexpr u32 kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr u32 kTableObj = 0x40200000, kRecords = 0x40210000, kPlayer = 0x40300000, kCtrl = 0x40301000, kVt = 0x40302000;
constexpr u32 kBlock = 0x40400000, kOtherBlock = 0x40400140, kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kRun = 0x120, kOther = 0x121, kUnknown = 0x150;
u32 g_char = 0;  // what the player's id call (vtable +576) answers
}  // namespace

extern "C" {
// r28-r31 kept in the caller's frame, as the game's helpers do (the bar calls the level, which uses them too)
REX_FUNC(__savegprlr_28) {
  REX_STACK_STORE_U64(ctx.r1.u32 - 40, ctx.r28.u64);
  REX_STACK_STORE_U64(ctx.r1.u32 - 32, ctx.r29.u64);
  REX_STACK_STORE_U64(ctx.r1.u32 - 24, ctx.r30.u64);
  REX_STACK_STORE_U64(ctx.r1.u32 - 16, ctx.r31.u64);
}
REX_FUNC(__restgprlr_28) {
  ctx.r28.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 40);
  ctx.r29.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 32);
  ctx.r30.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 24);
  ctx.r31.u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 16);
}
REX_FUNC(sub_82223348) { (void)base; ctx.r3.u64 = ch::kGameData; }
REX_FUNC(sub_8245CD58) { (void)base; ctx.r3.u64 = kPlayer; }
REX_FUNC(sub_82452ED0) { (void)base; ctx.f1.f64 = 0.0; }
REX_FUNC(sub_825928D0) { (void)base; ctx.f1.f64 = 1.0; }
// sub_823C8BE8: an item id -> its index in its kind (it changes r3, r8-r11 only: r6 / r7 stay, as the callers expect)
REX_FUNC(sub_823C8BE8) {
  const u32 id = ctx.r3.u32;
  ctx.r3.u64 = 0;
  for (u32 t = 0; t < 16; ++t)
    if (id < REX_LOAD_U32(hod::items::kTypeTable + 4 * t + 4)) {
      ctx.r3.u64 = id - REX_LOAD_U32(hod::items::kTypeTable + 4 * t);
      return;
    }
}
REX_FUNC(char_id_call) { (void)base; ctx.r3.u64 = g_char; }
REX_FUNC(port_sub_823CA6D8);
}
#define sub_823CA6D8 port_sub_823CA6D8  // (the bar's own call)
#include "mastery_ports.inc"
#undef sub_823CA6D8

namespace {
PPCFunc* Resolve(u32 guest) { return guest == 0x82FF0000 ? char_id_call : nullptr; }

u8* g_fault_base = nullptr;
LONG CALLBACK OnFault(EXCEPTION_POINTERS* e) {
  if (e->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && e->ExceptionRecord->NumberParameters >= 2) {
    const auto at = static_cast<uintptr_t>(e->ExceptionRecord->ExceptionInformation[1]);
    const auto b = reinterpret_cast<uintptr_t>(g_fault_base);
    std::printf("FAIL: guest access at %08llX (outside the fake world)\n",
                static_cast<unsigned long long>(at >= b ? at - b : at));
    std::fflush(stdout);
    std::exit(1);
  }
  return EXCEPTION_CONTINUE_SEARCH;
}

struct Rig {
  GuestMem m;
  u8* base = m.base();
  PPCContext Ctx() { return NewContext(kStack + kStackSize - 0x1000); }
  // the local player's hit with kind 5's index n (game skill kind 1): `points` = 1 with these fakes
  void Award(u32 character, u32 n) {
    g_char = character;
    PPCContext c = Ctx();
    c.r3.u64 = 1;
    c.r4.u64 = 1;
    c.r5.u64 = n;
    port_openhod_items_sub_8245D008(c, base);
  }
  u32 Level(u32 character, u32 n) {
    PPCContext c = Ctx();
    c.r3.u64 = character;
    c.r4.u64 = 5;
    c.r5.u64 = n;
    port_sub_823CA6D8(c, base);
    return c.r3.u32;
  }
  double Bar(u32 character, u32 n) {
    PPCContext c = Ctx();
    c.r3.u64 = character;
    c.r4.u64 = kTypes[5] + n;
    port_sub_823E5050(c, base);
    return c.f1.f64;
  }
  void Float(u32 at, float f) {
    u32 v;
    std::memcpy(&v, &f, 4);
    m.W32(at, v);
  }
};
u32 StockWord(u32 id, u32 n) { return ch::kSaveModel + 0x2638 + (id - 1) * 200 + n * 4; }
}  // namespace

int main() {
  Rig r;
  GuestMem& m = r.m;
  m.Map(0x82000000, 0x1000000);  // the image's tables, GameData and the save model
  m.Map(kTableObj, 0x20000);
  m.Map(kPlayer, 0x4000);
  m.Map(kBlock, 0x1000);
  m.Map(kStack, kStackSize);
  gen_harness::g_resolve = Resolve;
  g_fault_base = r.base;
  AddVectoredExceptionHandler(1, &OnFault);
  for (u32 k = 0; k < 17; ++k) m.W32(hod::items::kTypeTable + 4 * k, kTypes[k]);
  // the points of levels 2-10 (table + 72) and, with the bar, of level 1 (+ 68: 0)
  for (u32 k = 1; k <= 9; ++k) m.W32(hod::items::kTypeTable + 68 + 4 * k, k * 10);
  constexpr u32 kFloats = 0x82100000 + 14392;  // lis -32240 = 0x82100000
  r.Float(kFloats, 0.0f);
  r.Float(kFloats - 1908, 0.0f);
  r.Float(kFloats - 2140, 1.0f);
  r.Float(kFloats - 172, 0.0001f);
  r.Float(0x82100000 + 12252, 1.0f);
  r.Float(0x821E0000 - 15280, 1.0f / 9.0f);
  // the award's gates: the player manager, a local player with a controller whose id call is char_id_call
  m.W32(static_cast<u32>(-2104360960 - 9880), 1);
  m.W32(kPlayer + 2352, 1);
  m.W32(kPlayer + 2340, kCtrl);
  m.W32(kCtrl, kVt);
  m.W32(kVt + 576, 0x82FF0000);
  // a character table: ids 1-16, then the run ids 0x120 and 0x121 with a block each
  m.W32(ch::kTableGlobal, kTableObj);
  m.W32(kTableObj + ch::kBegin, kRecords);
  for (u32 k = 0; k < 18; ++k) m.W32(kRecords + k * ch::kRecBytes, k < 16 ? k + 1 : kRun + k - 16);
  m.W32(kTableObj + ch::kEnd, kRecords + 18 * ch::kRecBytes);
  m.W32(kTableObj + ch::kCapEnd, kRecords + 18 * ch::kRecBytes);
  ch::SetRunIdRule([](uint32_t id) { return id >= 0x120 && (id & 0xFF) >= 0x20; });
  ch::SetRowBlock(kRun, kBlock);
  ch::SetRowBlock(kOther, kOtherBlock);
  // the skill is owned (the inventory's upper nibble is the count the level test reads)
  constexpr u32 kN = 7;
  m.W8(ch::kSaveModel + 1000 + kTypes[5] + kN, 0x10);

  struct Who {
    u32 id, word;
  } who[] = {{1, StockWord(1, kN)}, {16, StockWord(16, kN)}, {kRun, kBlock + 88 + kN * 4},
             {kOther, kOtherBlock + 88 + kN * 4}};
  // each earns a number of points of its own, one hit at a time
  u32 want = 5;
  for (const Who& w : who) {
    for (u32 k = 0; k < want; ++k) r.Award(w.id, kN);
    EXPECT(m.R32(w.word) == want, "id %X: its word holds %u, not the %u points earned", w.id, m.R32(w.word), want);
    want += 10;
  }
  // the level and the bar read the points the same character earned: 5, 15, 25, 35 points are levels 1, 2, 3, 4
  for (u32 k = 0; k < 4; ++k) {
    EXPECT(r.Level(who[k].id, kN) == k + 1, "id %X: level %u, not %u", who[k].id, r.Level(who[k].id, kN), k + 1);
    const double bar = r.Bar(who[k].id, kN), half = (k + 0.5) / 9.0;  // (halfway between two levels)
    EXPECT(std::fabs(bar - half) < 1e-5, "id %X: the bar is %f, not %f", who[k].id, bar, half);
  }
  // a number no record has: nothing earned, level 1 (no points), no byte written at its stock-form address
  r.Award(kUnknown, kN);
  EXPECT(m.R32(StockWord(kUnknown, kN)) == 0, "an unknown character earned points past the save's rows");
  EXPECT(r.Level(kUnknown, kN) == 1, "an unknown character: level %u, not 1", r.Level(kUnknown, kN));
  EXPECT(m.R32(StockWord(kRun, kN)) == 0, "run id 0x120's stock-form address was written");
  // the shot of a mod's copy names its original: the points go to the copy, and to the original again after it
  constexpr u32 kCopy = kN + 1;
  hod::items::shots::SetCopies({{1, kCopy, kN}});
  const u32 before = m.R32(StockWord(1, kN)), copy_before = m.R32(StockWord(1, kCopy));
  {
    const hod::items::shots::Build build(nullptr, 1, kCopy, hod::items::shots::TakeShot(1, kCopy));
    r.Award(1, kN);
  }
  EXPECT(m.R32(StockWord(1, kCopy)) == copy_before + 1, "a copy's hit earned the copy nothing");
  EXPECT(m.R32(StockWord(1, kN)) == before, "a copy's hit earned its original points");
  r.Award(1, kN);
  EXPECT(m.R32(StockWord(1, kN)) == before + 1, "the original's hit after a copy's earned it nothing");
  // the held Hellfire's level (types 6 and 7 count copies owned: the inventory byte's upper nibble)
  const auto copies = [&](u32 type, u32 index, u32 n) { m.W8(ch::kSaveModel + 1000 + kTypes[type] + index, static_cast<u8>(n << 4)); };
  const auto level = [&](u32 character, u32 type, u32 index) {
    PPCContext c = r.Ctx();
    c.r3.u64 = character, c.r4.u64 = type, c.r5.u64 = index;
    port_sub_823CA6D8(c, r.base);
    return c.r3.u32;
  };
  hod::items::hellfire::g_dark_magic = [](uint32_t id) { return id == kRun; };   // (the engine: its dark_magic group)
  struct Case {
    u32 soul3, dark2, alucard, mixed, other;  // copies of soul 3 and of dark magic 2; the level for id 2, 0x120, 0x121
  } cases[] = {{1, 5, 5, 5, 1}, {7, 5, 5, 7, 7}, {3, 0, 0, 3, 3}, {0, 4, 4, 4, 0}, {0, 0, 0, 0, 0}, {12, 2, 2, 9, 9}};
  for (const Case& k : cases) {
    copies(6, 3, k.soul3), copies(7, 2, k.dark2);
    EXPECT(level(2, 6, 3) == k.alucard, "soul 3 for Alucard (%u, %u copies): %u, not %u", k.soul3, k.dark2, level(2, 6, 3), k.alucard);
    EXPECT(level(kRun, 6, 3) == k.mixed, "soul 3 with dark_magic (%u, %u copies): %u, not the higher, %u", k.soul3, k.dark2,
           level(kRun, 6, 3), k.mixed);
    EXPECT(level(kOther, 6, 3) == k.other && level(1, 6, 3) == k.other, "soul 3 without it (%u, %u copies): %u, not its own %u",
           k.soul3, k.dark2, level(kOther, 6, 3), k.other);
    EXPECT(level(kRun, 7, 2) == (k.dark2 > 9 ? 9 : k.dark2), "dark magic 2 itself: its own level");
  }
  copies(6, 4, 1), copies(7, 2, 6);
  EXPECT(level(kRun, 6, 4) == 1, "another soul: its own level, %u", level(kRun, 6, 4));
  hod::items::hellfire::g_dark_magic = nullptr;
  copies(6, 3, 1);
  EXPECT(level(kRun, 6, 3) == 1 && level(2, 6, 3) == 6, "no engine: the stock rule alone");
  EXPECT(!hod::items::hellfire::t_reading, "the guard is down again");
  std::printf("%s test_mastery_wide\n", g_fail ? "FAILED" : "ok");
  return g_fail ? 1 : 0;
}
