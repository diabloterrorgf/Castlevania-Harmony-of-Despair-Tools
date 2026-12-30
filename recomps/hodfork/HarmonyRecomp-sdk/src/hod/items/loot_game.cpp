// OpenHoD: the chests and drops of format 2 mods in the running game (loot_game.h).
// HOD_PORT_TEST builds the file for src/hod/tests/test_loot.cpp.
#include "loot_game.h"

#include <cmath>
#include <string>

#include "../levelrules/lr_mem.h"
#include "items.h"
#include "loot.h"
#include "soul_drops.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "generated/default/harmonyrecomp_init.h"  // the codegen's macros (as items_walks.cpp)
#endif
#include "../ports/port_common.h"

extern "C" REX_FUNC(sub_823AA600);  // a chest's own item joins the list when the player can use it
extern "C" REX_FUNC(sub_823C98B0);  // (item, character) -> u8: can use it
extern "C" REX_FUNC(sub_8245CCE8);  // -> the first local player's handle
extern "C" REX_FUNC(sub_8245CD58);  // (a player's handle) -> the player
extern "C" REX_FUNC(sub_822300F0);  // (player) -> f1: Luck, all sources
extern "C" REX_FUNC(sub_82452ED0);  // (player, ability) -> f1: its value

namespace hod::items::loot {
namespace {

using namespace ::hod::levelrules::mem;

constexpr uint32_t kChestVt = 0x821E7700;
constexpr uint32_t kHandle = 4;
constexpr uint32_t kChestStyle = 240, kChestThief = 300, kChestSoul = 304, kChestLuck = 308, kChestWater = 349,
                   kChestWords = 408;
constexpr uint32_t kEnemyRecord = 192, kEnemyDrop = 62360, kEnemySoul = 62364;
constexpr uint32_t kPlayerStatus = 2340, kStatusCharacter = 576;  // (vtable slot: the character id)
constexpr uint32_t kThiefRing = 14, kSoulRing = 10;                // (abilities)
constexpr uint32_t kSoulType = 6;

Places g_places;

// The chest's entry in the item table (t keeps it alive), or nullptr.
const Chest* EntryOf(uint8_t* base, const Table& t, uint32_t chest) {
  Place p;
  if (t.Chests().empty() || !Ptr(chest) ||
      !g_places.Find(chest, L32(base, chest + kHandle), L32(base, chest + kChestWords), &p))
    return nullptr;
  return t.ChestAt(p.stage, p.hard, p.style, p.x, p.y);
}

// The first local player and the character id the game asks the item test with (as sub_823AA600), or 0.
uint32_t LocalPlayer(PPCContext& ctx, uint8_t* base, uint32_t* character) {
  sub_8245CCE8(ctx, base);
  if (!ctx.r3.u32) return 0;
  sub_8245CD58(ctx, base);
  const uint32_t player = ctx.r3.u32;
  if (!Ptr(player)) return 0;
  *character = 0;
  if (const uint32_t status = L32(base, player + kPlayerStatus)) {
    ctx.r3.u64 = status;
    ctx.ctr.u64 = L32(base, L32(base, status) + kStatusCharacter);
    REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
    *character = ctx.r3.u32;
  }
  return player;
}

std::vector<Weighted> UsableBy(PPCContext& ctx, uint8_t* base, const std::vector<Pick>& add, uint32_t character) {
  return Usable(add, [&](uint32_t id) {
    ctx.r3.u64 = id;
    ctx.r4.u64 = character;
    sub_823C98B0(ctx, base);
    return (ctx.r3.u32 & 0xFF) != 0;
  });
}

Decoded ItemOf(uint8_t* base, uint32_t id) {
  uint32_t types[17];
  for (uint32_t k = 0; k < 17; ++k) types[k] = L32(base, kTypeTable + 4 * k);
  return Decode(types, id);
}

// The mods' list for an enemy (t keeps it alive), or nullptr.
const Drop* DropOf(uint8_t* base, const Table& t, uint32_t enemy, std::string* name) {
  const uint32_t record = t.Drops().empty() ? 0 : L32(base, enemy + kEnemyRecord);
  if (!Ptr(record)) return nullptr;
  *name = RecordName(base, record);
  return t.DropFor(*name);
}

bool RollsOf(uint8_t* base, uint32_t object, Roll kind, Rolls* out) {
  uint32_t state;
  if (!PeekState([&](uint32_t a) { return L32(base, a); }, L32(base, object + kHandle), &state)) return false;
  *out = RollsFrom(state, kind);
  return true;
}

int32_t Whole(double v) { return std::isnan(v) ? 0 : static_cast<int32_t>(std::fmin(std::fmax(v, -100000.0), 100000.0)); }

// One of the items, by the player's Luck and rings (an ability), or 0.
uint32_t PickFor(PPCContext& ctx, uint8_t* base, const std::vector<Weighted>& items, uint32_t player, uint32_t ring,
                 const Rolls& rolls) {
  ctx.r3.u64 = player;
  sub_822300F0(ctx, base);
  const int32_t luck = Whole(ctx.f1.f64);
  ctx.r3.u64 = player;
  ctx.r4.u64 = ring;
  sub_82452ED0(ctx, base);
  const int32_t rings = Whole(ctx.f1.f64);
  return PickDrop(items, luck, rings > 0 ? static_cast<uint32_t>(rings) : 0, rolls);
}

}  // namespace

void GimmickMade(uint8_t* base, uint32_t object, int32_t x, int32_t y, uint32_t words) {
  if (!Ptr(object) || L32(base, object) != kChestVt || Current()->Chests().empty()) return;
  // (Survival has sets of its own, under the name of the list's first stage)
  if (Survival(base)) return;
  char stage[64];
  StageName(base, stage, sizeof stage);
  Place p;
  p.handle = L32(base, object + kHandle);
  p.words = words;
  p.stage = stage;
  p.hard = Difficulty(base) != 0;  // (as sub_82594CA8 chooses the set file)
  p.style = L32(base, object + kChestStyle);
  p.x = static_cast<uint32_t>(x) & 0xFFFF;  // (the maker's caller reads both words signed; the table has them plain)
  p.y = static_cast<uint32_t>(y) & 0xFFFF;
  g_places.Note(object, std::move(p));
}

void ChestEntryCall(PPCContext& ctx, uint8_t* base) {
  const auto t = Current();
  if (const Chest* c = EntryOf(base, *t, ctx.r3.u32)) {
    for (uint32_t id : c->remove) {
      if (id != ctx.r5.u32) continue;
      ctx.r3.u64 = 0;
      return;
    }
  }
  sub_823AA600(ctx, base);
}

void OnChestPicked(PPCContext& ctx, uint8_t* base) {
  const uint32_t chest = ctx.r30.u32;
  const auto t = Current();
  const Chest* c = EntryOf(base, *t, chest);
  if (!c || c->add.empty() || L8(base, chest + kChestWater)) return;
  Rolls rolls;
  if (!RollsOf(base, chest, Roll::kChest, &rolls)) return;
  const PPCContext saved = ctx;
  uint32_t id = 0, character = 0;
  if (LocalPlayer(ctx, base, &character)) {
    id = PickChest(UsableBy(ctx, base, c->add, character), [&](uint32_t i) { return ItemOf(base, i).type; },
                   {L32(base, chest + kChestLuck), L32(base, chest + kChestThief), L32(base, chest + kChestSoul)}, rolls);
  }
  ctx = saved;
  if (!id) return;
  ctx.r3.u64 = id;
#if !defined(HOD_PORT_TEST)
  PORT_LOG("hoditems: the chest at %u,%u of %s gives a mod's item: id %u", c->x, c->y, c->stage.c_str(), id);
#endif
}

void OnEnemyRolled(PPCContext& ctx, uint8_t* base) {
  const uint32_t enemy = ctx.r26.u32;
  const auto t = Current();
  std::string name;
  const Drop* d = DropOf(base, *t, enemy, &name);
  Rolls rolls;
  if (!d || L32(base, enemy + kEnemyDrop) || !RollsOf(base, enemy, Roll::kDrop, &rolls)) return;
  const PPCContext saved = ctx;
  uint32_t id = 0, character = 0;
  if (const uint32_t player = LocalPlayer(ctx, base, &character)) {
    std::vector<Weighted> items = UsableBy(ctx, base, d->add, character);
    if (souldrop::Earns(character)) std::erase_if(items, [&](const Weighted& w) { return ItemOf(base, w.id).type == kSoulType; });
    id = PickFor(ctx, base, items, player, kThiefRing, rolls);
  }
  ctx = saved;
  if (!id) return;
  S32(base, enemy + kEnemyDrop, id);
#if !defined(HOD_PORT_TEST)
  PORT_LOG("hoditems: %s drops a mod's item: id %u", name.c_str(), id);
#endif
}

bool OnSoulRolled(PPCContext& ctx, uint8_t* base) {
  if (!(ctx.r28.u32 & 0xFF)) return false;
  const uint32_t enemy = ctx.r30.u32;
  const auto t = Current();
  std::string name;
  const Drop* d = DropOf(base, *t, enemy, &name);
  Rolls rolls;
  if (!d || L32(base, enemy + kEnemySoul) || !RollsOf(base, enemy, Roll::kSoul, &rolls)) return false;
  const PPCContext saved = ctx;
  uint32_t id = 0, character = 0;
  if (const uint32_t player = LocalPlayer(ctx, base, &character)) {
    std::vector<Weighted> items = UsableBy(ctx, base, d->add, character);
    std::erase_if(items, [&](const Weighted& w) { return ItemOf(base, w.id).type != kSoulType; });
    id = PickFor(ctx, base, items, player, kSoulRing, rolls);
  }
  ctx = saved;
  if (!id) return false;
  ctx.r3.u64 = ItemOf(base, id).index;
  ctx.r28.u64 = 0;
#if !defined(HOD_PORT_TEST)
  PORT_LOG("hoditems: %s gives a mod's soul: id %u", name.c_str(), id);
#endif
  return true;
}

}  // namespace hod::items::loot
