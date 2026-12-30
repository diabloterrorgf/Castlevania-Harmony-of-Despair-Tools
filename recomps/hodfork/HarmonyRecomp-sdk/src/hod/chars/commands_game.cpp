// OpenHoD: weapon skills and martial arts of other characters, the game side (T-charmods-mix-arts; HoD Tools
// docs/research/charhost/CAST_ROUTER_PLAN.md 8.2): a source port of the game's command step sub_82449A40.
//
// [code] The player's think sub_82446AD8 calls it (its only caller) for this machine's players whose capability bit 0x1
// is answered yes. It hands the input history (entity+2412: a list, oldest first, its count at +2420) to ctrl entry 267,
// which picks a row of the character's own command table; entry 268 gives the row's kind; a weapon skill asks
// sub_82451CB0 for the skill of the weapon in that hand (entry 95: may this character do it); entry 89 stores the
// request, and the history is cleared. The running state's update then starts the state in ctrl+356 and pays the MP.
//
// A character with command groups (behaviour/proxy/hodproxy/behaviour/bh_charcommand.h, charhost_mech.h
// charhost_commands) has more rows, matched here by the same rules. Its own command keeps the step below untouched; a
// group's stores the request entry 89 would, with the host state that holds the donor's as ctrl+356. Everything after
// that is the game's own code: the MP, the state change, the damage, the copies online.
//
// HOD_PORT_TEST builds the file for src/hod/tests/test_charcommands.cpp.
//
// Every other player (all official characters, and mod characters without such a group) runs the game's own function.
#include <cstring>

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#include <rex/ppc/hook.h>
#else
#include "generated/default/harmonyrecomp_init.h"  // the codegen's macros (as items_walks.cpp)

#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>
#endif

#include "../behaviour/bh_charuuid.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_charcommand.h"
#include "../guestaddr.h"

REX_EXTERN(__imp__sub_82449A40);
extern "C" REX_FUNC(sub_82451CB0);  // (entity, hand code, &skill, &weapon, &class) -> its own code may do the skill
extern "C" REX_FUNC(sub_823CAC80);  // (item type, index) -> how many the save owns
extern "C" REX_FUNC(sub_823CA298);  // (item type, index) -> its MP cost
extern "C" REX_FUNC(sub_8246D8E8);  // (the stock table, its packages', index, row bytes) -> the row
extern "C" REX_FUNC(sub_824F6238);  // clears the input history

namespace {

constexpr uint32_t kCtrlAt = 2340, kHistory = 2412, kHistoryHead = 2416, kHistoryCount = 2420, kWords = 2504;
constexpr uint32_t kInputs = 332, kRows = 340;                                   // ctrl: the character's own command table
constexpr uint32_t kAsked = 352, kState = 356, kIndex = 364, kWeapon = 368, kClass = 372, kCost = 376, kHand = 380;
constexpr uint32_t kGetMp = 36, kSwapped = 162, kMatch = 267, kKind = 268;       // ctrl vtable entries
constexpr uint32_t kWeaponTable = 0x8291D970, kSkillTable = 0x8291D9A8;          // -> a table object
constexpr uint32_t kWeaponBytes = 150, kWeaponSkillAt = 42, kSkillBytes = 54, kSkillCostAt = 34;
constexpr uint32_t kArtType = 12, kTwinSkill = 19;                               // (19 wants the same weapon in both hands)
constexpr int kMaxHistory = 32, kMaxRows = 16;  // (the game keeps 20 values: 824495E8; a character has at most 8 groups)

uint32_t L32(const uint8_t* base, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(base, a), 4);
  return __builtin_bswap32(v);
}
void S32(uint8_t* base, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(::hod::GuestAt(base, a), &v, 4);
}
uint32_t L16(const uint8_t* base, uint32_t a) {
  uint16_t v;
  std::memcpy(&v, ::hod::GuestAt(base, a), 2);
  return __builtin_bswap16(v);
}

// The game's functions, called on a copy of the thread's context with a stack frame of their own below the caller's
struct Game {
  const PPCContext& ctx;
  uint8_t* base;
  uint32_t entity, ctrl;

  uint32_t Out(int i) const { return ctx.r1.u32 - 0x100u + 4 * i; }  // (three words for answers)
  PPCContext Frame() const {
    PPCContext c = ctx;
    c.r1.u64 = ctx.r1.u32 - 0x200u;
    return c;
  }
  uint32_t Call(PPCFunc* f, uint32_t r3, uint32_t r4 = 0, uint32_t r5 = 0, uint32_t r6 = 0, uint32_t r7 = 0) const {
    PPCContext c = Frame();
    c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5, c.r6.u64 = r6, c.r7.u64 = r7;
    f(c, base);
    return c.r3.u32;
  }
  PPCContext Entry(uint32_t e, uint32_t r4 = 0, uint32_t r5 = 0, uint32_t r6 = 0) const {
    PPCContext c = Frame();
    c.r3.u64 = ctrl, c.r4.u64 = r4, c.r5.u64 = r5, c.r6.u64 = r6;
    c.ctr.u64 = L32(base, L32(base, ctrl) + 4 * e);
    PPCContext& ctx = c;  // (the macro's name for it)
    REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
    return c;
  }
  uint32_t RowOf(uint32_t table, uint32_t index, uint32_t bytes) const {
    const uint32_t t = L32(base, table), stock = t ? L32(base, t + 4) : 0;
    return stock ? Call(sub_8246D8E8, stock, t + 12, index, bytes) : 0;
  }
};

struct Pick {  // what entry 89 stores
  uint32_t index, weapon, cls;
  float cost;
  int hand;
};

// How many tokens the character's own command has that it would do now (0: none). list: the history for entry 267
int OwnLength(const Game& g, uint32_t list, int count) {
  S32(g.base, g.Out(0), 0);
  const int n = g.Entry(kMatch, list, count, g.Out(0)).r3.s32;
  if (n < 0) return 0;
  const uint32_t hand = L32(g.base, g.Out(0)), inputs = L32(g.base, g.ctrl + kInputs);
  S32(g.base, g.Out(1), 0), S32(g.base, g.Out(2), 0);
  g.Entry(kKind, n, g.Out(1), g.Out(2));
  const uint32_t kind = L32(g.base, g.Out(1));
  if (kind == charcmd::kWeaponSkill) {
    if (!(g.Call(sub_82451CB0, g.entity, hand, g.Out(0), g.Out(1), g.Out(2)) & 0xFF)) return 0;
  } else if (kind != charcmd::kMartialArt) {
    return 0;  // (a row of a script slot, or one its mod answers with none)
  }
  int len = 0;
  for (uint32_t row = L32(g.base, inputs + 4 * n); len < kMaxHistory && L32(g.base, row + 4 * len);) len++;
  return len;
}

bool May(const Game& g, const charcmd::Row& r, const charcmd::Match& m, Pick* p) {
  if (r.kind == charcmd::kMartialArt) {
    const float cost = static_cast<float>(g.Call(sub_823CA298, kArtType, r.art) & 0xFFFF);
    if (!g.Call(sub_823CAC80, kArtType, r.art) || !(static_cast<double>(cost) <= g.Entry(kGetMp).f1.f64)) return false;
    *p = {r.art, 0xFFFFFFFFu, 0, cost, m.hand};
    return true;
  }
  // (the weapon and its class as the game's own function finds them; its answer is entry 95's, the host's own skills)
  for (int i = 0; i < 3; i++) S32(g.base, g.Out(i), 0xFFFFFFFFu);
  g.Call(sub_82451CB0, g.entity, m.hand, g.Out(0), g.Out(1), g.Out(2));
  const uint32_t weapon = L32(g.base, g.Out(1)), cls = L32(g.base, g.Out(2));
  if (weapon == 0xFFFFFFFFu) return false;  // (no weapon in that hand)
  const uint32_t row = g.RowOf(kWeaponTable, weapon, kWeaponBytes), skill1 = row ? L16(g.base, row + kWeaponSkillAt) : 0;
  if (!skill1 || skill1 > 32 || !(r.skills >> (skill1 - 1) & 1)) return false;
  const uint32_t words = L32(g.base, g.entity + kWords);
  if (skill1 - 1 == kTwinSkill && L32(g.base, words) != L32(g.base, words + 4)) return false;
  const uint32_t skill = g.RowOf(kSkillTable, skill1 - 1, kSkillBytes);
  *p = {skill1 - 1, weapon, cls, static_cast<float>(skill ? L16(g.base, skill + kSkillCostAt) : 0), m.hand};
  return true;
}

// A group's command for this player's history: stored, the history cleared -> true. False: the game's own step
bool GroupCommand(const Game& g) {
  charcmd::Row rows[kMaxRows];
  const int n = bhfork::g_char_commands(g.base, g.ctrl, rows, kMaxRows);
  if (n <= 0) return false;
  uint32_t hist[kMaxHistory];
  const uint32_t head = L32(g.base, g.entity + kHistoryHead);
  int count = 0;
  for (uint32_t at = L32(g.base, head); at != head; at = L32(g.base, at)) {
    if (count == kMaxHistory) return false;  // (never: see there)
    hist[count++] = L32(g.base, at + 8);
  }
  const bool swap = g.Entry(kSwapped).r3.s32 == 1;
  // (no group's input is there, as in most frames: the game's own step, and nothing of it is asked twice)
  charcmd::Match m{};
  if (charcmd::choose(rows, n, hist, count, swap, 0, [](int, const charcmd::Match&) { return true; }, &m) < 0) return false;
  int own = 0;
  if (L32(g.base, g.ctrl + kInputs) && L32(g.base, g.ctrl + kRows)) {
    // (the history as the step hands it over, on the stack too: the calls' frames go below it)
    const uint32_t list = g.ctx.r1.u32 - 0x200u - 4 * kMaxHistory;
    for (int i = 0; i < count; i++) S32(g.base, list + 4 * i, hist[i]);
    PPCContext deep = g.ctx;
    deep.r1.u64 = list;
    own = OwnLength(Game{deep, g.base, g.entity, g.ctrl}, list, count);
  }
  Pick p{};
  const int k = charcmd::choose(rows, n, hist, count, swap, own,
                                [&](int i, const charcmd::Match& x) { return May(g, rows[i], x, &p); }, &m);
  if (k < 0) return false;
  if (!L32(g.base, g.ctrl + kState)) {  // (entry 89: one request at a time)
    uint32_t cost;
    std::memcpy(&cost, &p.cost, 4);
    *::hod::GuestAt(g.base, g.ctrl + kAsked) = 1;
    S32(g.base, g.ctrl + kState, rows[k].to), S32(g.base, g.ctrl + kIndex, p.index);
    S32(g.base, g.ctrl + kWeapon, p.weapon), S32(g.base, g.ctrl + kClass, p.cls);
    S32(g.base, g.ctrl + kCost, cost), S32(g.base, g.ctrl + kHand, p.hand != charcmd::kHandX);
  }
  g.Call(sub_824F6238, g.entity + kHistory);
  return true;
}

}  // namespace

// r3 the player -> 1: a command was taken
REX_HOOK_RAW(sub_82449A40) {
  const uint32_t entity = ctx.r3.u32, ctrl = L32(base, entity + kCtrlAt);
  if (bhfork::g_char_commands && L32(base, entity + kHistoryCount) && GroupCommand(Game{ctx, base, entity, ctrl})) {
    ctx.r3.u64 = 1;
    return;
  }
  __imp__sub_82449A40(ctx, base);
}
