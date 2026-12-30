// OpenHoD: the mods' drops on the Compendium's page (compendium_drops.h). Three functions of the page run as the game's
// own with something before or after them:
//   sub_823F7548 (each frame): the rows' next step;
//   sub_823F7C40 (the draw): the stars and orbs of the mods' rows, after the game's;
//   sub_823F8D18 (a row of stars): not drawn for the record's own drop while the row shows another.
// HOD_PORT_TEST builds the file for src/hod/tests/test_compendium_drops.cpp.
#include "compendium_drops.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <map>
#include <memory>
#include <mutex>

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "generated/default/harmonyrecomp_init.h"  // the codegen's macros (as loot_game.cpp)
#endif
#include "port_common.h"

#include "../chars/current.h"
#include "../items/items.h"
#include "../items/itemtable.h"
#include "../items/loot_game.h"
#include "../items/soul_drops.h"
#include "../levelrules/lr_mem.h"

extern "C" REX_FUNC(__imp__sub_823F7548);
extern "C" REX_FUNC(__imp__sub_823F7C40);
extern "C" REX_FUNC(__imp__sub_823F8D18);
extern "C" REX_FUNC(sub_823F9370);  // (type << 16 | index) -> u8: the player has had the item
extern "C" REX_FUNC(sub_823CA6D8);  // (character, type, index) -> its level
extern "C" REX_FUNC(sub_823C98B0);  // (item, character) -> u8: can use it
extern "C" REX_FUNC(sub_823C8D50);  // (item) -> its name's text id
extern "C" REX_FUNC(sub_823DC188);  // (buffer, size, text id): the text in the player's language
extern "C" REX_FUNC(sub_823FECF0);  // (buffer, 1/10,000): the percentage, as the page writes it
extern "C" REX_FUNC(sub_823FEB30);  // (the record's rare chance) -> 1/10,000 for this player
extern "C" REX_FUNC(sub_8245D9A0);  // (character, out): his stats with his equipment
extern "C" REX_FUNC(sub_823F9208);  // (page, f1 x, r4 known, r6 type << 16 | index): a soul's nine orbs

namespace hod::compendium_drops {
namespace {

using ::hod::items::loot::Weighted;
using ::hod::levelrules::mem::L16;
using ::hod::levelrules::mem::L32;
using ::hod::levelrules::mem::L8;
using ::hod::levelrules::mem::LF;
using ::hod::levelrules::mem::Ptr;
using ::hod::levelrules::mem::S32;

constexpr uint32_t kSoulType = 6;
// the page's object
constexpr uint32_t kActive = 180, kFirst = 188, kTwo = 192, kStarsMode = 193, kList = 196;
struct Widgets {
  uint32_t name[2], chance[2], soul;
};
constexpr Widgets kWidgets[2] = {{{40, 44}, {48, 52}, 32}, {{96, 100}, {104, 108}, 88}};
constexpr uint32_t kStarsX[2] = {1062, 1798}, kSoulStarsY = 664, kStarsY[2] = {755, 794};
constexpr uint32_t kOrbsX[2] = {0x821DF6F0, 0x821E00E4};  // (floats of the image, as sub_823F7C40 loads them)
// the page's texts for "not known" and "none" (sub_823F82A0's r18, r19, r21)
constexpr uint32_t kUnknownName = 0x821E8500, kUnknownChance = 0x821E8504, kNone = 0x821E850C;
// an enemy's record
constexpr uint32_t kCommon = 28, kRare = 32, kSoul = 36, kCommonChance = 70, kRareChance = 72;
// what sub_8245D9A0 writes
constexpr uint32_t kLuck = 44, kSoulRings = 180, kThiefRings = 196;
// this file's guest frame: as sub_823F82A0's (its buffers at +96 and the stats at +608)
constexpr uint32_t kFrame = 1088, kText = 96, kTextSize = 256, kStats = 608;

struct Side {
  bool on = false, known = false;  // (known: the enemy was defeated, so its page is filled)
  uint32_t record = 0;
  Plan plan;
  size_t step = 0;
};
struct Page {
  Side side[2];
  uint64_t opened = 0, last = 0;
};

std::mutex g_mu;
std::map<uint32_t, std::shared_ptr<Page>> g_pages;  // (two while a page turns)
uint64_t (*g_clock)() = nullptr;

uint64_t Now() {
  if (g_clock) return g_clock();
  return static_cast<uint64_t>(
      std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

std::shared_ptr<Page> Find(uint32_t page) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_pages.empty()) return nullptr;
  const auto it = g_pages.find(page);
  return it == g_pages.end() ? nullptr : it->second;
}

// The registers back as they were, and a guest frame of our own, for the calls between.
class Frame {
 public:
  Frame(PPCContext& ctx, uint8_t* base) : ctx_(ctx), saved_(ctx) {
    const uint32_t sp = ctx.r1.u32 - kFrame;
    S32(base, sp, ctx.r1.u32);
    ctx.r1.u64 = sp;
  }
  ~Frame() { ctx_ = saved_; }
  Frame(const Frame&) = delete;
  Frame& operator=(const Frame&) = delete;

 private:
  PPCContext& ctx_;
  const PPCContext saved_;
};

int32_t Whole(float v) { return std::isnan(v) ? 0 : static_cast<int32_t>(std::fmin(std::fmax(v, -100000.0f), 100000.0f)); }

items::Decoded ItemOf(uint8_t* base, uint32_t id) {
  uint32_t types[17];
  for (uint32_t k = 0; k < 17; ++k) types[k] = L32(base, items::kTypeTable + 4 * k);
  return items::Decode(types, id);
}
// type << 16 | index, as a record names an item; 0 for one that doesn't fit
uint32_t Packed(uint8_t* base, uint32_t id) {
  const items::Decoded d = ItemOf(base, id);
  return d.index > 0xFFFF ? 0 : d.type << 16 | d.index;
}

uint32_t EntryOf(uint8_t* base, uint32_t page, uint32_t side) {
  return L32(base, L32(base, L32(base, page + kList) + 16) + 4 * (L32(base, page + kFirst) + side));
}

// Whether the player has had the item: the page's question for a drop, and its question for a soul.
bool Had(PPCContext& ctx, uint8_t* base, uint32_t id) {
  const uint32_t item = Packed(base, id);
  if (!item) return false;
  ctx.r3.u64 = item;
  sub_823F9370(ctx, base);
  if (ctx.r3.u32 & 0xFF) return true;
  if (item >> 16 != kSoulType) return false;
  ctx.r3.u64 = items::souldrop::kSoma;
  ctx.r4.u64 = kSoulType;
  ctx.r5.u64 = item & 0xFFFF;
  sub_823CA6D8(ctx, base);
  return ctx.r3.s32 > 0;
}

// Sets a widget's text (as sub_823F82A0 does).
void SetText(PPCContext& ctx, uint8_t* base, uint32_t widget, uint32_t text) {
  const uint32_t label = L32(base, L32(base, widget + 16));
  ctx.r3.u64 = label;
  ctx.r4.u64 = text;
  ctx.r5.u64 = 1;
  ctx.ctr.u64 = L32(base, L32(base, label) + 8);
  REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
}
void SetChance(PPCContext& ctx, uint8_t* base, uint32_t widget, uint32_t chance) {
  const uint32_t text = ctx.r1.u32 + kText;
  ctx.r3.u64 = text;
  ctx.r4.u64 = chance;
  sub_823FECF0(ctx, base);
  SetText(ctx, base, widget, text);
}

void StatsOf(PPCContext& ctx, uint8_t* base) {
  ctx.r3.u64 = chars::CurrentId(base);
  ctx.r4.u64 = ctx.r1.u32 + kStats;
  sub_8245D9A0(ctx, base);
}

// One item row of a side (slot 0 the upper).
void PutRow(PPCContext& ctx, uint8_t* base, uint32_t page, uint32_t side, uint32_t slot, const Side& s, const Row& row) {
  const uint32_t name = L32(base, page + kWidgets[side].name[slot]);
  const uint32_t chance = L32(base, page + kWidgets[side].chance[slot]);
  uint32_t id = row.id;
  if (row.own) {
    uint32_t types[17];
    for (uint32_t k = 0; k < 17; ++k) types[k] = L32(base, items::kTypeTable + 4 * k);
    const uint32_t item = L32(base, s.record + (row.own == 1 ? kCommon : kRare));
    id = static_cast<uint32_t>(items::BuildId(types, types[(item >> 16) & 15], item & 0xFFFF));
  }
  if (!id) {
    const uint32_t text = ctx.r1.u32 + kText;
    S32(base, text, 0);
    SetText(ctx, base, name, kNone);  // (also for an enemy never defeated, as the game)
    SetText(ctx, base, chance, text);
    return;
  }
  if (!s.known || !Had(ctx, base, id)) {
    SetText(ctx, base, name, kUnknownName);
    SetText(ctx, base, chance, kUnknownChance);
    return;
  }
  ctx.r3.u64 = id;
  sub_823C8D50(ctx, base);
  ctx.r5.u64 = ctx.r3.u32;
  ctx.r4.u64 = kTextSize;
  ctx.r3.u64 = ctx.r1.u32 + kText;
  sub_823DC188(ctx, base);
  SetText(ctx, base, name, ctx.r1.u32 + kText);
  uint32_t c = row.chance;
  if (row.own == 1) {  // (as the page: the common drop's with Luck alone)
    StatsOf(ctx, base);
    c = static_cast<uint32_t>((Whole(LF(base, ctx.r1.u32 + kStats + kLuck)) + L16(base, s.record + kCommonChance)) * 10);
  } else if (row.own == 2) {
    ctx.r3.u64 = L16(base, s.record + kRareChance);
    sub_823FEB30(ctx, base);
    c = ctx.r3.u32;
  }
  SetChance(ctx, base, chance, c);
}

void PutStep(PPCContext& ctx, uint8_t* base, uint32_t page, uint32_t side, const Side& s, bool first) {
  for (uint32_t slot = 0; slot < 2; ++slot) {
    const Row& row = s.plan.rows[2 * s.step + slot];
    if (first && (row.own || !row.id)) continue;  // (the game has just set it)
    PutRow(ctx, base, page, side, slot, s, row);
  }
}

// The page's next step, when it is time.
void Tick(PPCContext& ctx, uint8_t* base, uint32_t page) {
  const std::shared_ptr<Page> p = Find(page);
  if (!p) return;
  p->last = Now();
  const uint64_t n = (p->last - p->opened) / kStepMs;
  for (uint32_t side = 0; side < 2; ++side) {
    Side& s = p->side[side];
    if (!s.on || !s.known || s.plan.Steps() < 2) continue;  // (never defeated: all "???", and their number is not told)
    const size_t step = static_cast<size_t>(n % s.plan.Steps());
    if (step == s.step) continue;
    s.step = step;
    Frame frame(ctx, base);
    PutStep(ctx, base, page, side, s, false);
  }
}

// The mods' stars and orbs, after the game's.
void Drawn(PPCContext& ctx, uint8_t* base, uint32_t page) {
  const std::shared_ptr<Page> p = Find(page);
  if (!p || !L8(base, page + kActive)) return;
  const bool stars = L8(base, page + kStarsMode) != 0;
  for (uint32_t side = 0; side < 2; ++side) {
    const Side& s = p->side[side];
    if (!s.on || !s.known) continue;
    Frame frame(ctx, base);
    const auto put = [&](const Row& row, uint32_t y) {
      if (!row.id || !Had(ctx, base, row.id)) return;
      ctx.r3.u64 = page;
      ctx.r4.u64 = kStarsX[side];
      ctx.r5.u64 = y;
      ctx.r6.u64 = Stars(row.chance);
      __imp__sub_823F8D18(ctx, base);
    };
    if (stars) {
      put(s.plan.soul, kSoulStarsY);
      for (uint32_t slot = 0; slot < 2; ++slot) put(s.plan.rows[2 * s.step + slot], kStarsY[slot]);
    }
    if (const uint32_t soul = s.plan.soul.id ? Packed(base, s.plan.soul.id) : 0) {
      ctx.r3.u64 = page;
      ctx.f1.f64 = LF(base, kOrbsX[side]);
      ctx.r4.u64 = 1;
      ctx.r6.u64 = soul;
      sub_823F9208(ctx, base);
    }
  }
}

// Whether a row of stars the game draws is of a drop the row doesn't show now.
bool Hidden(uint32_t page, uint32_t x, uint32_t y) {
  const std::shared_ptr<Page> p = Find(page);
  if (!p) return false;
  for (uint32_t side = 0; side < 2; ++side)
    for (uint32_t slot = 0; slot < 2; ++slot)
      if (x == kStarsX[side] && y == kStarsY[slot]) {
        const Side& s = p->side[side];
        return s.on && !s.plan.rows[2 * s.step + slot].own;
      }
  return false;
}

}  // namespace

void SetClock(uint64_t (*now_ms)()) { g_clock = now_ms; }

uint32_t Stars(uint32_t chance) {
  if (!chance) return 0;
  uint32_t n = 5;
  for (const uint32_t most : {100u, 300u, 1000u, 3000u}) {
    if (chance <= most) break;
    --n;
  }
  return n;
}

Plan Make(bool common, bool rare, bool soul, const std::vector<Weighted>& list, const Player& p,
          const std::function<bool(uint32_t)>& is_soul, const std::function<bool(uint32_t)>& can_use) {
  Plan out;
  if (list.empty()) return out;
  // the two rolls' sums (loot_game.cpp OnEnemyRolled, OnSoulRolled): only what the player's character can use rolls
  uint64_t sum[2] = {0, 0};
  const auto roll = [&](uint32_t id) { return p.earns_souls && is_soul(id) ? 1 : 0; };
  for (const Weighted& w : list)
    if (can_use(w.id)) sum[roll(w.id)] += w.weight;
  std::vector<Row> mods;
  for (const Weighted& w : list) {
    const int r = roll(w.id);
    const uint64_t all = sum[r] + (can_use(w.id) ? 0 : w.weight);  // (else: what one who can use it would get)
    const uint64_t whole = items::loot::DropChance(all, p.luck, r ? p.soul_rings : p.thief_rings);
    Row row{w.id, 0, all ? static_cast<uint32_t>(whole * w.weight / all) : 0};
    if (whole && !row.chance) row.chance = 1;
    if (!soul && !out.soul.id && is_soul(w.id)) out.soul = row;
    else mods.push_back(row);
  }
  out.rows = {Row{0, static_cast<uint8_t>(common ? 1 : 0), 0}, Row{0, static_cast<uint8_t>(rare ? 2 : 0), 0}};
  size_t next = 0;
  for (Row& row : out.rows)
    if (!row.own && next < mods.size()) row = mods[next++];
  out.rows.insert(out.rows.end(), mods.begin() + static_cast<std::ptrdiff_t>(next), mods.end());
  if (out.rows.size() % 2) out.rows.push_back({});
  return out;
}

void Opened(PPCContext& ctx, uint8_t* base, uint32_t page) {
  const uint64_t now = Now();
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (!g_pages.empty())  // (this object's older page, and those no longer updated: closed)
      std::erase_if(g_pages, [&](const auto& e) { return e.first == page || now - e.second->last > 60000; });
  }
  const auto table = items::Current();
  if (table->Drops().empty()) return;
  Page made;
  made.opened = made.last = now;
  Frame frame(ctx, base);
  bool any = false;
  for (uint32_t side = 0; side < (L8(base, page + kTwo) ? 2u : 1u); ++side) {
    const uint32_t entry = EntryOf(base, page, side), record = Ptr(entry) ? L32(base, entry) : 0;
    if (!Ptr(record)) continue;
    const items::Drop* drop = table->DropFor(items::loot::RecordName(base, record));
    if (!drop) continue;
    if (!any) StatsOf(ctx, base);  // (stays in the frame: no call below writes there but another StatsOf)
    any = true;
    const uint32_t stats = ctx.r1.u32 + kStats, character = chars::CurrentId(base);
    Player who;
    who.luck = Whole(LF(base, stats + kLuck));
    who.thief_rings = static_cast<uint32_t>(std::max(0, Whole(LF(base, stats + kThiefRings))));
    who.soul_rings = static_cast<uint32_t>(std::max(0, Whole(LF(base, stats + kSoulRings))));
    who.earns_souls = items::souldrop::Earns(character);
    Side& s = made.side[side];
    s.record = record;
    s.known = L8(base, entry + 5) == 0;
    s.plan = Make(
        L32(base, record + kCommon) != 0, L32(base, record + kRare) != 0, L32(base, record + kSoul) != 0,
        items::loot::Usable(drop->add, [](uint32_t) { return true; }), who,
        [&](uint32_t id) { return ItemOf(base, id).type == kSoulType; },
        [&](uint32_t id) {
          ctx.r3.u64 = id;
          ctx.r4.u64 = character;
          sub_823C98B0(ctx, base);
          return (ctx.r3.u32 & 0xFF) != 0;
        });
    s.on = !s.plan.rows.empty();
    if (!s.on) continue;
    PutStep(ctx, base, page, side, s, true);
    if (s.plan.soul.id) {
      const uint32_t widget = L32(base, page + kWidgets[side].soul);
      if (s.known && Had(ctx, base, s.plan.soul.id)) SetChance(ctx, base, widget, s.plan.soul.chance);
      else SetText(ctx, base, widget, kUnknownChance);
    }
  }
  if (!any) return;
  std::lock_guard<std::mutex> lock(g_mu);
  g_pages[page] = std::make_shared<Page>(std::move(made));
}

}  // namespace hod::compendium_drops

PORT_FUNC(sub_823F7548) {
  ::hod::compendium_drops::Tick(ctx, base, ::hod::port::L32(base, ctx.r3.u32 + 156));
  __imp__sub_823F7548(ctx, base);
}

PORT_FUNC(sub_823F7C40) {
  const uint32_t page = ctx.r3.u32;
  __imp__sub_823F7C40(ctx, base);
  ::hod::compendium_drops::Drawn(ctx, base, page);
}

PORT_FUNC(sub_823F8D18) {
  if (::hod::compendium_drops::Hidden(ctx.r3.u32, ctx.r4.u32, ctx.r5.u32)) return;
  __imp__sub_823F8D18(ctx, base);
}
