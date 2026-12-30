// OpenHoD game API: the command handlers (row T-recomp-fork-api-commands; HoD Map Editor
// docs/research/OPENHOD_GAME_API.md §2.1, §2.2, §4.4). api.toml declares each (kind command or test, its online rule);
// the core runs them at the drain point (never on the pipe thread), after the grant and online gates, in arrival order.
//
// A command calls the game's own function through Ctx::guest (the game glue: bh_guestcall.h on the drain's thread),
// as the behaviour engine's hod.* actions do (HoD Tools tools/hodproxy: features.h behaviour_game_call and
// behaviour/bh_game_api.h char_action_run, copied into src/hod/behaviour/proxy). A test command with no game function
// behind it writes one model field marked writable (fields.toml: the view's set_ refuses a value outside its limits).
// input.* and menu.confirm / cancel go through api_input.h (the SDK's pad filter), never guest memory.
//
// Game functions used (each [code]: present in generated/default, title update 2; [proxy]: the proxy's caller):
//   8244E268 recovery (player; f1 hp)                  [proxy] GF_RECOVER, hod.heal
//   8244E3C8 MP gain (player, 0, 0, 1; f1 mp)          [proxy] GF_HEARTS, hod.restore_mp (muted, no popup source)
//   822248A8 a slot's default item (character, slot)   [proxy] behaviour_equip (the menu's remove)
//   8245A000 the equip check (character, item, slot)   [proxy] behaviour_equip
//   8245A400 the equip setter (equipment, item, slot)  [proxy] behaviour_equip -> r3 1 equipped
//   823C9800 an item's maximum (item)                  [proxy] behaviour_modify_item
//   82459050 the chest's give (inventory map, item, n) [proxy] behaviour_modify_item; [code] 82460F40 the pickup
//   8245ABE8 the stats refresh (equipment)             [proxy] behaviour_modify_item; [code] 82460F40
//   8243F6D0 online? -> r3 byte; 8245F528(player) sends its equipment (type 2) [proxy] behaviour_net_resend_flush
//   ctrl vt+576 (entry 144) the character id function [proxy] PF_CHARACTER (`li r3,N; blr`, or a host seat's thunk)
//   enemy vt+0x5C the kill entry                       [code] 822417E0 calls it at HP <= 0 (generic 822404D8)
//   8244CA98 the cast (player, index, kind, sub, slot, r8-r10; f1; sp+92/+100/+108)   [code] 8244CE88 pops the
//            character's cast records into it (T-recomp-fork-api-cast; player.cast below)
//   823CA6D8 a skill's level (character, item type, index) [code] 8244CE88; ctrl vt+168 [code] 8244CE88 (level 1)
//   823C8C40 an item's row (id) -> 0 / the DLC package, -1 when no table covers its index [code] 823E0F70 (the shop's
//            "the row exists" test, SHOP_RE.md §3); the fork's port decodes extension ids (items_ports.cpp)
// Item ids (T-recomp-fork-api-item-ext): a stock id 1-8330, or an extension id (items.h: a mod item past its kind's
// stock range) whose row a loaded table holds (823C8C40 >= 0). That bound is checked before any other game function
// gets the id: an index no table covers never reaches the game. Extension ids keep their inventory byte in the fork's
// store (items_inv.h), not the save's byte array.
// Game-free: the offline test (tests/test_api_commands.cpp) runs them on a fake guest image and a fake guest call.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <optional>
#include <string>

#include "../chars/rowblocks.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../levelevents/gimmick_msg.h"
#include "../levelevents/levelevents.h"
#include "../picture.h"
#include "../ports/offscreen_switch.h"
#include "../spawn/spawn.h"
#include "api.h"
#include "api_ext.h"
#include "api_input.h"

namespace hod::api {

namespace {

constexpr uint32_t kFnRecover = 0x8244E268, kFnMpGain = 0x8244E3C8, kFnSlotDefault = 0x822248A8,
                   kFnEquipCheck = 0x8245A000, kFnEquipSet = 0x8245A400, kFnItemMax = 0x823C9800,
                   kFnGive = 0x82459050, kFnRefresh = 0x8245ABE8, kFnOnline = 0x8243F6D0, kFnSendEquip = 0x8245F528;
constexpr uint32_t kCharIdEntry = 144 * 4, kKillEntry = 0x5C, kFnItemRow = 0x823C8C40;
constexpr uint32_t kMaxItem = 0x208A;   // (the save's item bytes: ids 1-8330, as hod.equip / hod.owned)
constexpr uint32_t kLobbyEntry = 40, kLobbyMax = 16;  // online.lobby: the entry size (sub_82401F10 addi 40); a sane bound
constexpr double kMaxAmount = 1e6;      // (hod.heal / hod.restore_mp's limit)
constexpr uint32_t kButtonA = 0x1000, kButtonB = 0x2000;

template <class T>
json::Value Opt(const std::optional<T>& v) {
  return v ? json::Value(*v) : json::Value();
}

constexpr uint32_t kFnCast = 0x8244CA98, kFnSkillLevel = 0x823CA6D8, kLevelOneEntry = 168;

// (a module that runs at any address lies outside the game's range: the runtime's function table is asked)
bool IsCode(const Ctx& c, uint32_t a) {
  return c.guest && c.guest->runs ? c.guest->runs(a) : a >= 0x82000000u && a < 0x90000000u;
}

// A code pointer in a vtable (an entry the game itself calls through bctrl), big-endian.
std::optional<uint32_t> Entry(const Ctx& c, uint32_t vt, uint32_t off) {
  uint8_t b[4];
  if (!vt || !c.m->mem() || !c.m->mem()->Read(vt + off, b, 4)) return std::nullopt;
  const uint32_t v = uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
  if (!IsCode(c, v)) return std::nullopt;
  return v;
}

bool Call(const Ctx& c, uint32_t fn, std::initializer_list<uint64_t> args, uint64_t* r3 = nullptr,
          const double* f1 = nullptr) {
  if (!c.guest || !c.guest->call) return false;
  uint64_t a[8] = {};
  int n = 0;
  for (uint64_t v : args) {
    if (n == 8) return false;
    a[n++] = v;
  }
  return c.guest->call(fn, a, n, f1, r3, nullptr);
}

std::optional<Result> NeedGuest(const Ctx& c) {
  if (!c.guest || !c.guest->call) return Result::Err("unavailable", "guest calls");
  return std::nullopt;
}

// The entity behind the "h" argument (as api_reads.cpp's Resolve): stale when freed, reused or not in the table.
std::optional<Result> Resolve(Ctx& c, const json::Value& args, uint32_t* obj, uint32_t* kind) {
  uint32_t h = 0;
  if (!ParseHandle(*args.Find("h"), &h)) return Result::Err("bad args", "h");
  if (c.handles && c.handles->Stale(h)) return Result::Err("stale", args.Find("h")->as_string());
  *obj = c.m->EntityOf(h);
  if (!*obj) return Result::Err("stale", args.Find("h")->as_string());
  const auto k = model::EntityView(*c.m, *obj).kind();
  if (!k) return Result::Err("unavailable", "entity.kind");
  *kind = *k;
  return std::nullopt;
}

bool LocalAlive(const Ctx& c, uint32_t obj) {
  const model::PlayerView p(*c.m, obj);
  const auto local = p.is_local();
  const auto hp = p.ctrl_view().stats_view().hp();
  return local && *local == 1 && hp && *hp > 0;
}

// This machine's live player behind "h" (hod.heal's rule: the game's recovery and equip act on this machine's own
// player; another machine's copy is changed by its owner).
std::optional<Result> OwnPlayer(Ctx& c, const json::Value& args, uint32_t* obj) {
  uint32_t kind = 0;
  if (auto r = Resolve(c, args, obj, &kind)) return r;
  if (!(kind & 0x2u)) return Result::Err("bad target", "not a player");
  if (!LocalAlive(c, *obj)) return Result::Err("bad target", "not this machine's live player");
  return std::nullopt;
}

// A character the equip path takes: 1-15 (not Axe Armor, as before), or an installed mod character's number (a run id,
// chars/chars.h), whose save rows are in its own block (chars/rowblocks.h).
bool CanEquip(int64_t id) {
  return (id >= 1 && id <= 15) || (id > 16 && id <= 0x7FFFFFFF && chars::RowBlock(static_cast<uint32_t>(id)) != 0);
}

// The character id the player's module answers (its id function, ctrl vtable entry 144: the same id the equip
// setter reads); 0 when it can't be had.
int CharacterOf(const Ctx& c, uint32_t player) {
  const model::PlayerCtrlView ctrl = model::PlayerView(*c.m, player).ctrl_view();
  const auto vt = ctrl.character_vtable();
  const auto fn = vt ? Entry(c, *vt, kCharIdEntry) : std::nullopt;
  uint64_t r3 = 0;
  if (!ctrl || !fn || !Call(c, *fn, {ctrl.addr()}, &r3)) return 0;
  const int id = static_cast<int32_t>(static_cast<uint32_t>(r3));
  return CanEquip(id) ? id : 0;
}

// Online, the others' copy of the player gets the new equipment now (the proxy's resend: 8245F528 when 8243F6D0 says
// a session runs). [unchecked in the fork: the proxy sends it from the player's update after a short wait]
void SendEquipment(const Ctx& c, uint32_t player) {
  uint64_t online = 0;
  if (Call(c, kFnOnline, {}, &online) && (online & 0xFF)) Call(c, kFnSendEquip, {player});
}

// An item id the commands take: stock (lo-8330) or an extension id with a row (see the top). Needs the guest call for an
// extension id; *id is set when the answer is nothing (the id is fine).
std::optional<Result> ItemArg(const Ctx& c, const json::Value& args, const char* name, int64_t lo, uint32_t* id) {
  const json::Value* v = args.Find(name);
  const std::string want = std::string(name) + " must be " + std::to_string(lo) + "-8330, a loaded mod item's id or an item's UUID";
  if (!v) return Result::Err("bad args", want);
  int64_t value = 0;
  if (v->is_integer()) {
    value = v->as_int();
  } else if (v->is_string()) {  // (API 21: an item's UUID, through the identity registry)
    if (auto r = IdArgOf(1, args, name, &value)) return r;
  } else {
    return Result::Err("bad args", want);
  }
  if (value < lo || value > 0xFFFFFFFFll || !IsItemId(value)) return Result::Err("bad args", want);
  const uint32_t n = static_cast<uint32_t>(value);
  if (n <= kMaxItem) {
    *id = n;
    return std::nullopt;
  }
  if (auto r = NeedGuest(c)) return r;
  uint64_t row = 0;
  if (!Call(c, kFnItemRow, {n}, &row)) return Result::Err("failed", "the game's item row lookup could not be called");
  if (static_cast<int32_t>(static_cast<uint32_t>(row)) < 0)
    return Result::Err("bad args", std::string(name) + " " + std::to_string(n) + ": no loaded table has that item");
  *id = n;
  return std::nullopt;
}

// A good item id for the equip path's own values (a slot default): stock, or an extension id.
bool ItemShape(uint32_t id) { return id <= kMaxItem || items::IsExt(id); }

// The inventory byte of an item (copies = byte >> 4): the save's byte array, or the fork's store for an extension id.
std::optional<uint8_t> InvByte(const model::SaveView& s, uint32_t id) {
  if (!items::IsExt(id)) return s.inventory(id);
  if (!s) return std::nullopt;
  return items::inv::Get(s.addr(), id);
}

// hod.equip's path (features.h behaviour_equip): the menu's commit with the player's own seat. *equipped: the
// setter's answer (false also when the check refused the item). False: a call could not be made.
bool Equip(const Ctx& c, uint32_t player, int character, uint32_t slot, uint32_t item, bool* equipped) {
  *equipped = false;
  const auto eq = model::PlayerView(*c.m, player).equipment();
  if (!eq || !CanEquip(character) || slot > 14 || !ItemShape(item)) return false;
  uint64_t got = 0;
  const bool removing = item == 0;
  if (removing) {   // (the menu's remove: the slot's default, set without the check, as the menu does)
    if (!Call(c, kFnSlotDefault, {uint64_t(character), slot}, &got)) return false;
    item = static_cast<uint32_t>(got);
    if (!ItemShape(item)) return false;
  } else {
    if (!Call(c, kFnEquipCheck, {uint64_t(character), item, slot}, &got)) return false;
    if (!(got & 0xFF)) return true;   // (refused: not owned, not that slot's kind, or not this character's)
  }
  if (slot == 14) {   // (the menu's commit writes the save's per-character slot-14 count byte first: min(count, 255))
    const model::SaveView save = model::SaveOf(*c.m);
    const auto inv = InvByte(save, item);
    const uint32_t n = removing ? 0 : inv ? (*inv >> 4) : 0;
    if (!save.set_slot14_count(static_cast<uint32_t>(character), static_cast<uint8_t>(std::min<uint32_t>(n, 255))))
      return false;
  }
  got = 0;
  if (!Call(c, kFnEquipSet, {*eq, item, slot}, &got)) return false;
  *equipped = (got & 0xFF) != 0;
  SendEquipment(c, player);
  return true;
}

// This machine's first live player in the stage's list (0: none).
uint32_t LocalPlayer(const Ctx& c) {
  for (uint32_t seat = 0; seat <= 5; seat++) {
    const model::PlayerView p = c.m->Player(seat);
    if (p && LocalAlive(c, p.addr())) return p.addr();
  }
  return 0;
}

std::optional<Result> IntArg(const json::Value& args, const char* name, int64_t lo, int64_t hi, int64_t* out) {
  const json::Value* v = args.Find(name);
  if (!v || !v->is_integer() || v->as_int() < lo || v->as_int() > hi)
    return Result::Err("bad args", std::string(name) + " must be " + std::to_string(lo) + "-" + std::to_string(hi));
  *out = v->as_int();
  return std::nullopt;
}

json::Value InputAnswer(int seat, uint32_t bits, int ticks) {
  json::Value o = json::Value::Object();
  o.Set("seat", seat).Set("buttons", bits).Set("ticks", ticks);
  return o;
}

Result SetInput(const json::Value& args, bool suppress) {
  int64_t seat = 0, ticks = 0;
  if (auto r = IntArg(args, "seat", 0, input::kSeats - 1, &seat)) return *r;
  if (auto r = IntArg(args, "ticks", 0, input::kMaxTicks, &ticks)) return *r;
  uint32_t bits = 0;
  std::string bad;
  if (!input::Parse(*args.Find("buttons"), &bits, &bad)) return Result::Err("bad args", bad);
  if (!input::Set(static_cast<int>(seat), bits, static_cast<int>(ticks), suppress)) return Result::Err("bad args", "seat");
  return Result::Ok(InputAnswer(static_cast<int>(seat), bits, bits ? static_cast<int>(ticks) : 0));
}

}  // namespace

// ---- players

Result Api_player_heal(Ctx& c, const json::Value& args) {
  const double hp = args.Find("hp")->as_number();
  if (!(hp > 0 && hp <= kMaxAmount)) return Result::Err("bad args", "hp must be above 0, at most 1e6");
  if (auto r = NeedGuest(c)) return *r;
  uint32_t p = 0;
  if (auto r = OwnPlayer(c, args, &p)) return *r;
  if (!Call(c, kFnRecover, {p}, nullptr, &hp)) return Result::Err("failed", "the game's recovery could not be called");
  json::Value o = json::Value::Object();
  o.Set("hp", Opt(model::PlayerView(*c.m, p).ctrl_view().stats_view().hp()));
  return Result::Ok(std::move(o));
}

Result Api_player_restore_mp(Ctx& c, const json::Value& args) {
  const double mp = args.Find("mp")->as_number();
  if (!(mp > 0 && mp <= kMaxAmount)) return Result::Err("bad args", "mp must be above 0, at most 1e6");
  if (auto r = NeedGuest(c)) return *r;
  uint32_t p = 0;
  if (auto r = OwnPlayer(c, args, &p)) return *r;
  if (!Call(c, kFnMpGain, {p, 0, 0, 1}, nullptr, &mp))
    return Result::Err("failed", "the game's MP gain could not be called");
  json::Value o = json::Value::Object();
  o.Set("mp", Opt(model::PlayerView(*c.m, p).ctrl_view().stats_view().mp()));
  return Result::Ok(std::move(o));
}

// player.hurt (API 31, T-sense-player-hp): hod.hurt_self's own call (api_ext.h HurtSource: the proxy's
// behaviour_hurt_self), so the HP goes down through the game's incoming damage sub_8244BF10 (DEF, armour, the hurt and
// death handling, the HUD and the online sync as for a stage hazard). Without reaction it is the poison tick's form
// (no flinch, never below 1 HP); reaction is the hazard's form (flinch); lethal lets that hit kill.
constexpr uint32_t kHurtReaction = 1, kHurtLethal = 2, kHurtFromBack = 4;   // (bh_game.h kHurtReaction ...)

static std::optional<Result> BoolArg(const json::Value& args, const char* name, bool* out) {
  const json::Value* v = args.Find(name);
  if (!v) return std::nullopt;
  if (!v->is_bool()) return Result::Err("bad args", std::string(name) + " must be true or false");
  *out = v->as_bool();
  return std::nullopt;
}

Result Api_player_hurt(Ctx& c, const json::Value& args) {
  const double amount = args.Find("amount")->as_number();
  if (!(amount >= 1 && amount <= kMaxAmount)) return Result::Err("bad args", "amount must be 1-1e6");
  bool reaction = false, lethal = false, back = false;
  if (auto r = BoolArg(args, "reaction", &reaction)) return *r;
  if (auto r = BoolArg(args, "lethal", &lethal)) return *r;
  if (auto r = BoolArg(args, "from_back", &back)) return *r;
  if (lethal && !reaction) return Result::Err("bad args", "lethal needs reaction (the poison form never kills)");
  const HurtSource* src = GetHurtSource();
  if (!src || !src->hurt) return Result::Err("unavailable", "hurt");
  if (reaction && !lethal && !(src->clamp_on && src->clamp_on()))
    return Result::Err("unavailable", "a non-lethal reaction hit needs hod.hurt_self's HP clamp (a loaded mod that names "
                                      "hod.hurt_self); use lethal, or no reaction");
  uint32_t p = 0;
  if (auto r = OwnPlayer(c, args, &p)) return *r;
  const uint32_t opts = (reaction ? kHurtReaction : 0) | (lethal ? kHurtLethal : 0) | (back ? kHurtFromBack : 0);
  int32_t answer = 0;
  const int ran = src->hurt(p, amount, opts, &answer);
  if (ran < 0) return Result::Err("failed", "the game's incoming damage could not be called");
  if (ran == 0)
    return Result::Err("refused", "the damage was not dealt (a self-hurt running, no guest block this frame, or the "
                                  "player's position or HP unreadable)");
  json::Value o = json::Value::Object();
  o.Set("answer", answer).Set("hp", Opt(model::PlayerView(*c.m, p).ctrl_view().stats_view().hp()));
  return Result::Ok(std::move(o));
}

// player.stats (API 31, T-sense-stat-totals): the totals as the game sums them, by its own getters (each -> f1; the
// behaviour engine's stat rules hook the same functions, so mods' modifiers are in): STR sub_82452658, INT
// sub_824526D0, LCK sub_822300F0 (status vt+796 + vt+724, LUCK.md), physical DEF sub_82451AA8; ATK the weapon in
// equipment slot 0 as hod's p.atk asks it: its row sub_823C8BE8(item) (< 0: none), then sub_824519C8(player, row)
// (STR's share and every modifier in; Dana's MeleePower).
constexpr uint32_t kFnStr = 0x82452658, kFnInt = 0x824526D0, kFnLck = 0x822300F0, kFnDef = 0x82451AA8,
                   kFnWeaponRow = 0x823C8BE8, kFnWeaponAtk = 0x824519C8;

static std::optional<double> CallF1(const Ctx& c, uint32_t fn, std::initializer_list<uint64_t> args) {
  uint64_t a[8] = {};
  int n = 0;
  for (uint64_t v : args) a[n++] = v;
  double f1 = 0;
  if (!c.guest || !c.guest->call || !c.guest->call(fn, a, n, nullptr, nullptr, &f1) || !std::isfinite(f1))
    return std::nullopt;
  return f1;
}

Result Api_player_stats(Ctx& c, const json::Value& args) {
  if (auto r = NeedGuest(c)) return *r;
  uint32_t p = 0, kind = 0;
  if (auto r = Resolve(c, args, &p, &kind)) return *r;
  if (!(kind & 0x2u)) return Result::Err("bad target", "not a player");
  if (!model::PlayerView(*c.m, p).ctrl_view()) return Result::Err("unavailable", "player.ctrl (no status yet)");
  json::Value o = json::Value::Object();
  o.Set("str", Opt(CallF1(c, kFnStr, {p}))).Set("int", Opt(CallF1(c, kFnInt, {p})));
  o.Set("lck", Opt(CallF1(c, kFnLck, {p}))).Set("def", Opt(CallF1(c, kFnDef, {p})));
  const auto weapon = model::PlayerView(*c.m, p).equipment_view().slot(0);
  json::Value atk;
  if (weapon && *weapon && IsItemId(*weapon)) {   // (a live loadout's id; checked before the game gets it)
    uint64_t row = 0;
    if (Call(c, kFnWeaponRow, {*weapon}, &row) && static_cast<int32_t>(static_cast<uint32_t>(row)) >= 0)
      atk = Opt(CallF1(c, kFnWeaponAtk, {p, static_cast<uint32_t>(row)}));
  }
  o.Set("atk", std::move(atk));
  SetWithUuid(o, "weapon", 1, weapon ? json::Value(*weapon) : json::Value());
  return Result::Ok(std::move(o));
}

// player.cast (T-recomp-fork-api-cast): the cast the game's own queue would make, through 8244CA98 as 8244CE88 calls it
// for a popped cast record: r4 the item's index in its type, r5 the cast kind of that type (8244CE88's switch read
// backwards), r6 sub 0, r7 slot 0 (no launcher kept: the character's own state rules don't end it), r8-r10 0, f1 0;
// the stack words sp+92 0 (no voice), sp+100 the level (1 when ctrl vt+168 says so, else 823CA6D8(character, type,
// index), as 8244CE88), sp+108 0. A local player's cast online goes to the others as the game sends any cast. The
// MP the character's update would spend and its throw pose are not part of it (the input path is the character's).
// Kind 11 (the net-only event) is never made: no item type maps to it.
int CastKindOf(uint32_t type) {
  switch (type) {   // (8244CE88: kind 1..8, 10 -> type 3, 5..12; kind 9 and others -> 0)
    case 3: return 1;
    case 5: return 2;
    case 6: return 3;
    case 7: return 4;
    case 8: return 5;
    case 9: return 6;
    case 10: return 7;
    case 11: return 8;
    case 12: return 10;
    default: return 0;
  }
}

Result Api_player_cast(Ctx& c, const json::Value& args) {
  // (API 7: an extension id too, checked as player.equip checks it (its row a loaded table holds); Decode gives its
  // index past the stock range, the index the game's own cast of that mod skill passes)
  uint32_t item = 0;
  if (auto r = ItemArg(c, args, "item", 1, &item)) return *r;
  if (auto r = NeedGuest(c)) return *r;
  if (!c.guest->call_stack) return Result::Err("unavailable", "guest calls with stack arguments");
  uint32_t p = 0;
  if (auto r = OwnPlayer(c, args, &p)) return *r;
  uint8_t raw[17 * 4];
  if (!c.m->mem() || !c.m->mem()->Read(items::kTypeTable, raw, sizeof raw))
    return Result::Err("unavailable", "the item type table");
  uint32_t table[17];
  for (int i = 0; i < 17; i++)
    table[i] = uint32_t(raw[4 * i]) << 24 | uint32_t(raw[4 * i + 1]) << 16 | uint32_t(raw[4 * i + 2]) << 8 | raw[4 * i + 3];
  const items::Decoded d = items::Decode(table, item);
  const int kind = CastKindOf(d.type);
  if (!kind) return Result::Err("bad args", "item is not of a kind that is cast (weapon, sub-weapon, soul, magic, spell, glyph...)");
  const int character = CharacterOf(c, p);
  if (!character) return Result::Err("failed", "the player's character id could not be had");
  const model::PlayerCtrlView ctrl = model::PlayerView(*c.m, p).ctrl_view();
  const auto vt = ctrl.character_vtable();
  const auto one = vt ? Entry(c, *vt, kLevelOneEntry) : std::nullopt;
  uint64_t r3 = 0;
  if (!ctrl || !one || !Call(c, *one, {ctrl.addr()}, &r3)) return Result::Err("failed", "ctrl vt+168 could not be called");
  uint32_t level = 1;
  if (!(r3 & 0xFF)) {
    if (!Call(c, kFnSkillLevel, {uint64_t(character), d.type, d.index}, &r3))
      return Result::Err("failed", "the game's skill level could not be called");
    level = static_cast<uint32_t>(r3);
  }
  const uint64_t a[8] = {p, d.index, uint64_t(kind), 0, 0, 0, 0, 0};
  const StackWord words[3] = {{92, 0}, {100, level}, {108, 0}};
  const double f1 = 0.0;
  if (!c.guest->call_stack(kFnCast, a, 8, &f1, words, 3, nullptr))
    return Result::Err("failed", "the game's cast could not be called");
  json::Value o = json::Value::Object();
  o.Set("kind", json::Value(double(kind)));
  o.Set("index", json::Value(double(d.index)));
  o.Set("level", json::Value(double(level)));
  return Result::Ok(std::move(o));
}

Result Api_player_equip(Ctx& c, const json::Value& args) {
  int64_t slot = 0;
  uint32_t item = 0;
  if (auto r = IntArg(args, "slot", 0, 14, &slot)) return *r;
  if (auto r = ItemArg(c, args, "item", 0, &item)) return *r;
  if (auto r = NeedGuest(c)) return *r;
  uint32_t p = 0;
  if (auto r = OwnPlayer(c, args, &p)) return *r;
  const int character = CharacterOf(c, p);
  if (!character) return Result::Err("failed", "the player's character id could not be had");
  bool equipped = false;
  if (!Equip(c, p, character, static_cast<uint32_t>(slot), item, &equipped))
    return Result::Err("failed", "the game's equip path could not be called");
  json::Value o = json::Value::Object();
  o.Set("equipped", equipped).Set("character", character).Set("item", json::Value(double(item)));
  o.Set("character_uuid", UuidOrNull(3, character)).Set("item_uuid", UuidOrNull(1, item));
  return Result::Ok(std::move(o));
}

// ---- save (test)

Result Api_save_set_equipment(Ctx& c, const json::Value& args) {
  int64_t character = 0, slot = 0;
  uint32_t item = 0;
  if (auto r = IdArgOf(3, args, "character", &character)) return *r;
  if (character < 1 || character > 0x7FFFFFFF || !CanEquip(character))
    return Result::Err("bad args", "character must be 1-15 or an installed mod character's number or UUID");
  if (auto r = IntArg(args, "slot", 0, 14, &slot)) return *r;
  if (auto r = ItemArg(c, args, "item", 0, &item)) return *r;
  if (auto r = NeedGuest(c)) return *r;
  json::Value o = json::Value::Object();
  // (this machine's player plays that character in this stage: the equip menu's path, which also loads the skill)
  if (c.in_stage) {
    for (uint32_t seat = 0; seat <= 5; seat++) {
      const model::PlayerView p = c.m->Player(seat);
      if (!p || !LocalAlive(c, p.addr()) || CharacterOf(c, p.addr()) != character) continue;
      bool equipped = false;
      if (!Equip(c, p.addr(), static_cast<int>(character), static_cast<uint32_t>(slot), item, &equipped))
        return Result::Err("failed", "the game's equip path could not be called");
      o.Set("equipped", equipped).Set("via", "player");
      return Result::Ok(std::move(o));
    }
  }
  // (else the save model's loadout, as the stage start reads it: the game's check or default, then the slot word)
  uint64_t got = 0;
  uint32_t id = item;
  if (!id) {
    if (!Call(c, kFnSlotDefault, {uint64_t(character), uint64_t(slot)}, &got) || !ItemShape(static_cast<uint32_t>(got)))
      return Result::Err("failed", "the slot's default could not be had");
    id = static_cast<uint32_t>(got);
  } else {
    if (!Call(c, kFnEquipCheck, {uint64_t(character), id, uint64_t(slot)}, &got))
      return Result::Err("failed", "the game's equip check could not be called");
    if (!(got & 0xFF)) {
      o.Set("equipped", false).Set("via", "save");
      return Result::Ok(std::move(o));
    }
  }
  const model::SaveView save = model::SaveOf(*c.m);
  if (!save.set_equip(static_cast<uint32_t>(character), static_cast<uint32_t>(slot), id))
    return Result::Err("failed", "save.equip not written");
  if (slot == 14) {
    const auto inv = InvByte(save, id);
    save.set_slot14_count(static_cast<uint32_t>(character),
                          static_cast<uint8_t>(item && inv ? std::min<uint32_t>(*inv >> 4, 255) : 0));
  }
  o.Set("equipped", true).Set("via", "save");
  return Result::Ok(std::move(o));
}

Result Api_save_give(Ctx& c, const json::Value& args) {
  int64_t n = 0;
  uint32_t item = 0;
  if (auto r = ItemArg(c, args, "item", 1, &item)) return *r;
  if (auto r = IntArg(args, "n", 1, 9, &n)) return *r;
  if (auto r = NeedGuest(c)) return *r;
  const uint32_t p = LocalPlayer(c);
  if (!p) return Result::Err("bad target", "no live player of this machine in the stage");
  const model::PlayerView pv(*c.m, p);
  const auto inv = pv.inventory_map(), eq = pv.equipment();
  const model::SaveView save = model::SaveOf(*c.m);
  const auto have_byte = InvByte(save, item);
  if (!inv || !eq || !have_byte) return Result::Err("unavailable", "the player's inventory");
  uint64_t mx = 0;
  if (!Call(c, kFnItemMax, {uint64_t(item)}, &mx)) return Result::Err("failed", "the item's maximum could not be had");
  const int max = static_cast<int32_t>(static_cast<uint32_t>(mx)), have = *have_byte >> 4;
  const int k = std::min(static_cast<int>(n), max - have);
  json::Value o = json::Value::Object();
  if (k > 0) {
    if (!Call(c, kFnGive, {*inv, uint64_t(item), uint64_t(k)})) return Result::Err("failed", "the give could not be called");
    Call(c, kFnRefresh, {*eq});
    SendEquipment(c, p);
  }
  const auto now = InvByte(save, item);
  o.Set("given", std::max(k, 0)).Set("owned", now ? json::Value(*now >> 4) : json::Value());
  return Result::Ok(std::move(o));
}

Result Api_save_set_cleared(Ctx& c, const json::Value& args) {
  int64_t chapter = 0, difficulty = 0;
  if (auto r = IdArgOf(2, args, "chapter", &chapter)) return *r;
  if (chapter < 1 || chapter > LastClearChapter())
    return Result::Err("bad args", "chapter must be 1-" + std::to_string(LastClearChapter()) + " or a chapter's UUID");
  if (auto r = IntArg(args, "difficulty", 0, 1, &difficulty)) return *r;
  const auto was = ClearedRead(c, static_cast<uint32_t>(chapter), static_cast<uint32_t>(difficulty));
  if (!ClearedWrite(c, static_cast<uint32_t>(chapter), static_cast<uint32_t>(difficulty),
                    args.Find("cleared")->as_bool() ? 1 : 0))
    return Result::Err("failed", "save.cleared not written");
  json::Value o = json::Value::Object();
  o.Set("was", Opt(was));
  return Result::Ok(std::move(o));
}

// ---- stage (test)

Result Api_stage_set_time(Ctx& c, const json::Value& args) {
  const model::StageManagerView sm = model::StageManagerOf(*c.m);
  if (!sm) return Result::Err("unavailable", "stage manager");
  const double elapsed = args.Find("elapsed")->as_number();
  const json::Value* lim = args.Find("limit");
  const auto& fi = model::Info(model::Field::stage_manager_elapsed);
  if (!(elapsed >= fi.wlo && elapsed <= fi.whi)) return Result::Err("bad args", "elapsed must be 0-359999");
  if (lim && !(lim->as_number() >= fi.wlo && lim->as_number() <= fi.whi))
    return Result::Err("bad args", "limit must be 0-359999");
  if (lim && !sm.set_limit(static_cast<float>(lim->as_number()))) return Result::Err("failed", "limit not written");
  if (!sm.set_elapsed(static_cast<float>(elapsed))) return Result::Err("failed", "elapsed not written");
  json::Value o = json::Value::Object();
  o.Set("elapsed", Opt(sm.elapsed())).Set("limit", Opt(sm.limit()));
  return Result::Ok(std::move(o));
}

Result Api_drawing_far_pictures(Ctx& c, const json::Value& args) {
  if (const json::Value* all = args.Find("all")) ::hod::offscreen::g_draw_all = all->as_bool();
  json::Value o = json::Value::Object();
  o.Set("all", ::hod::offscreen::g_draw_all.load()).Set("frame", c.frame);
  o.Set("ms", std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count());
  return Result::Ok(std::move(o));
}

// picture.save / picture.state (API 29): the graphics driver's finished picture as a file (src/hod/picture.h)
Result Api_picture_save(Ctx& c, const json::Value& args) {
  std::string why;
  const uint32_t id = ::hod::picture::Save(args.Find("name")->as_string(), &why);
  if (!id) return why == "bad name" ? Result::Err("bad args", "name: 1-64 of A-Z a-z 0-9 _ -") : Result::Err("refused", why);
  json::Value o = json::Value::Object();
  o.Set("id", static_cast<int64_t>(id)).Set("frame", c.frame);
  return Result::Ok(std::move(o));
}

Result Api_picture_state(Ctx&, const json::Value&) {
  static constexpr const char* kPhases[] = {"none", "busy", "done", "failed"};
  const ::hod::picture::State s = ::hod::picture::Now();
  const auto text = [](const std::string& t) { return t.empty() ? json::Value() : json::Value(t); };
  json::Value o = json::Value::Object();
  o.Set("state", kPhases[static_cast<int>(s.phase)]).Set("id", static_cast<int64_t>(s.id)).Set("name", s.name);
  o.Set("file", text(s.file)).Set("width", static_cast<int64_t>(s.width)).Set("height", static_cast<int64_t>(s.height));
  o.Set("bits", s.bits).Set("driver", text(s.driver)).Set("why", text(s.why));
  return Result::Ok(std::move(o));
}

Result Api_stage_clear(Ctx&, const json::Value&) {
  json::Value o = json::Value::Object();
  o.Set("requested", ::hod::levelevents::RequestClear());
  return Result::Ok(std::move(o));
}

// entity.spawn (API 14): queued for the spawn's drain (spawn.h: the stage update's next playing frame); a ticket
Result Api_entity_spawn(Ctx&, const json::Value& args) {
  const std::string& kind = args.Find("kind")->as_string();
  const int64_t x = args.Find("x")->as_int(), y = args.Find("y")->as_int();
  const json::Value* fv = args.Find("facing");
  const json::Value* pv = args.Find("param");
  const int64_t facing = fv ? fv->as_int() : 1;
  const int64_t param = pv ? pv->as_int() : 0;
  if (facing != 1 && facing != -1) return Result::Err("bad args", "facing is 1 or -1");
  if (x < -0x80000000ll || x > 0x7FFFFFFFll || y < -0x80000000ll || y > 0x7FFFFFFFll) return Result::Err("range", "x, y");
  if (param < 0 || param > 0xFFFFFFFFll) return Result::Err("range", "param is 0..0xFFFFFFFF");
  ::hod::spawn::Why why = ::hod::spawn::Why::kOk;
  const uint32_t ticket = ::hod::spawn::Push(kind, static_cast<int32_t>(x), static_cast<int32_t>(y),
                                             static_cast<int>(facing), static_cast<uint32_t>(param), &why);
  if (!ticket) return Result::Err("refused", ::hod::spawn::WhyText(why));
  json::Value o = json::Value::Object();
  o.Set("ticket", static_cast<int64_t>(ticket));
  return Result::Ok(std::move(o));
}

Result Api_stage_end(Ctx& c, const json::Value& args) {
  const std::string& result = args.Find("result")->as_string();
  if (result == "cleared") {   // (API 13: the game's own clear, as stage.clear)
    const bool requested = ::hod::levelevents::RequestClear();
    json::Value o = json::Value::Object();
    o.Set("result", "cleared").Set("requested", requested);
    return Result::Ok(std::move(o));
  }
  if (result != "timeout")
    return Result::Err("unsupported", "result '" + result + "': 'timeout' or 'cleared'");
  const model::StageManagerView sm = model::StageManagerOf(*c.m);
  const auto limit = sm.limit();
  if (!sm || !limit) return Result::Err("unavailable", "stage_manager.limit");
  // (the frame code sub_825950B0: elapsed + penalty >= limit runs the time-up: result -1, flag 0x400)
  if (!sm.set_elapsed(*limit)) return Result::Err("failed", "elapsed not written");
  json::Value o = json::Value::Object();
  o.Set("result", "timeout");
  return Result::Ok(std::move(o));
}

// ---- entities (test)

Result Api_entity_set_hp(Ctx& c, const json::Value& args) {
  const double hp = args.Find("hp")->as_number();
  const auto& fi = model::Info(model::Field::enemy_hp);
  if (!(hp >= fi.wlo && hp <= fi.whi)) return Result::Err("bad args", "hp must be 0-1e7");
  uint32_t obj = 0, kind = 0;
  if (auto r = Resolve(c, args, &obj, &kind)) return *r;
  if (!(kind & 0x4u)) return Result::Err("bad target", "not an enemy (a player's HP: player.heal)");
  const model::EnemyView e(*c.m, obj);
  if (!e.set_hp(static_cast<float>(hp))) return Result::Err("failed", "enemy.hp not written");
  json::Value o = json::Value::Object();
  o.Set("hp", Opt(e.hp()));
  return Result::Ok(std::move(o));
}

Result Api_entity_kill(Ctx& c, const json::Value& args) {
  if (auto r = NeedGuest(c)) return *r;
  uint32_t obj = 0, kind = 0;
  if (auto r = Resolve(c, args, &obj, &kind)) return *r;
  if (!(kind & 0x4u)) return Result::Err("bad target", "not an enemy");
  const model::EnemyView e(*c.m, obj);
  json::Value o = json::Value::Object();
  const auto dying = e.dying();
  const auto dead = e.dead();
  if (!dying) return Result::Err("unavailable", "enemy.dying");
  if (*dying || (dead && *dead)) {
    o.Set("killed", false);
    return Result::Ok(std::move(o));
  }
  const auto vt = e.vtable();
  const auto fn = vt ? Entry(c, *vt, kKillEntry) : std::nullopt;
  if (!fn) return Result::Err("unavailable", "the enemy's kill entry (vt+0x5C)");
  if (!e.set_hp(0.0f)) return Result::Err("failed", "enemy.hp not written");
  if (!Call(c, *fn, {obj})) return Result::Err("failed", "the kill entry could not be called");
  o.Set("killed", true);
  return Result::Ok(std::move(o));
}

// entity.remove (API 22): the delete byte, as the game's minion sweep sub_8224C2B0 sets it; no game function to call
Result Api_entity_remove(Ctx& c, const json::Value& args) {
  uint32_t obj = 0, kind = 0;
  if (auto r = Resolve(c, args, &obj, &kind)) return *r;
  if (!(kind & 0x4u)) return Result::Err("bad target", "not an enemy");
  const model::EnemyView e(*c.m, obj);
  const auto boss = e.boss();
  const auto dying = e.dying();
  const auto dead = e.dead();
  if (!boss) return Result::Err("unavailable", "enemy.boss");
  if (!dying) return Result::Err("unavailable", "enemy.dying");
  if (!dead) return Result::Err("unavailable", "enemy.dead");
  if (*boss) return Result::Err("bad target", "a boss: the game's own removal keeps them");
  json::Value o = json::Value::Object();
  if (*dying || *dead) {
    o.Set("removed", false);
    return Result::Ok(std::move(o));
  }
  if (!e.set_dead(1)) return Result::Err("failed", "enemy.dead not written");
  o.Set("removed", true);
  return Result::Ok(std::move(o));
}

// ---- online (read)

// online.members: the fork's own member map; each member's character from its player in the stage (PlayerCharacterRead:
// the player object's own id field, a mod character's number included; null with no player there).
Result Api_online_members(Ctx& c, const json::Value&) {
  json::Value out = json::Value::Array();
  if (!c.in_group || !c.members) return Result::Ok(std::move(out));
  for (const MemberInfo& m : c.members()) {
    json::Value o = json::Value::Object();
    char xuid[20];
    std::snprintf(xuid, sizeof xuid, "%016llX", static_cast<unsigned long long>(m.xuid));
    o.Set("id", m.id).Set("xuid", xuid).Set("local", m.local).Set("host", m.host);
    o.Set("seat", m.slot >= 0 ? json::Value(m.slot) : json::Value());
    json::Value h, character;
    const model::PlayerView p = m.slot >= 0 && m.slot <= 5 ? c.m->Player(static_cast<uint32_t>(m.slot)) : model::PlayerView();
    if (p && p.addr()) {
      if (const auto ph = model::EntityView(*c.m, p.addr()).handle()) h = HandleText('p', *ph);
      if (const auto id = PlayerCharacterRead(c, p.addr())) character = *id;
    }
    o.Set("character_uuid", character.is_integer() ? UuidOrNull(3, character.as_int()) : json::Value());
    o.Set("h", std::move(h)).Set("character", std::move(character));
    out.Push(std::move(o));
  }
  return Result::Ok(std::move(out));
}

// online.seed (API 24): the lobby's random seed, the same on every PC once the host's is in.
Result Api_online_seed(Ctx& c, const json::Value&) {
  json::Value o = json::Value::Object();
  const model::LobbyView lobby = c.in_group ? model::GameOf(*c.m).lobby_view() : model::LobbyView();
  const auto seed = lobby ? lobby.seed() : std::nullopt;
  const auto set = lobby ? lobby.seed_set() : std::nullopt;
  o.Set("seed", seed ? json::Value(*seed) : json::Value()).Set("set", set && *set != 0);
  return Result::Ok(std::move(o));
}

// online.lobby (API 7): the lobby's member entries (GameData+19228, vector +284..+288, 40 bytes each), as the game
// keeps them: member id +0, character +1 (already this PC's number: idsync maps a received pick before the game stores
// it; a mod character's is kept whole beside the byte, chars/current.h), colour +2. local and host from the fork's member map.
Result Api_online_lobby(Ctx& c, const json::Value&) {
  json::Value out = json::Value::Array();
  if (!c.in_group) return Result::Ok(std::move(out));
  const model::LobbyView lobby = model::GameOf(*c.m).lobby_view();
  if (!lobby) return Result::Ok(std::move(out));
  const auto b = lobby.members_begin(), e = lobby.members_end();
  if (!b || !e || !*b || *e < *b || (*e - *b) % kLobbyEntry || (*e - *b) / kLobbyEntry > kLobbyMax)
    return Result::Ok(std::move(out));
  std::vector<MemberInfo> members;
  if (c.members) members = c.members();
  for (uint32_t a = *b; a < *e; a += kLobbyEntry) {
    const model::LobbyMemberView m(*c.m, a);
    const auto id = m.member();
    json::Value o = json::Value::Object();
    o.Set("member", id ? json::Value(int(*id)) : json::Value());
    {
      const auto v = m.character();
      o.Set("character", id && v ? json::Value(int(*v)) : json::Value());
      o.Set("character_uuid", id && v ? UuidOrNull(3, *v) : json::Value());
    }
    {
      const auto v = m.colour();
      o.Set("colour", id && v ? json::Value(int(*v)) : json::Value());
    }
    json::Value local, host;
    for (const MemberInfo& mi : members)
      if (id && mi.id == *id) {
        local = json::Value(mi.local);
        host = json::Value(mi.host);
      }
    {
      const json::Value* who = o.Find("character_uuid");
      const std::string character = who->is_string() ? who->as_string() : std::string();
      const LooksSource* s = GetLooksSource();
      const bool own = local.is_bool() && local.as_bool();
      const auto colour = model::GameOf(*c.m).local_colour();
      std::string look;
      if (id && s && own && s->stated && colour && !character.empty()) look = s->stated(character, *colour);
      if (id && s && !own && s->member) look = s->member(*id);
      SetLook(o, look, character);
    }
    o.Set("local", std::move(local)).Set("host", std::move(host));
    out.Push(std::move(o));
  }
  return Result::Ok(std::move(out));
}

// ---- input, menu (test)

Result Api_input_inject(Ctx&, const json::Value& args) { return SetInput(args, false); }
Result Api_input_suppress(Ctx&, const json::Value& args) { return SetInput(args, true); }

Result Api_menu_confirm(Ctx&, const json::Value&) {
  input::Set(0, kButtonA, 2, false);
  return Result::Ok(InputAnswer(0, kButtonA, 2));
}

Result Api_menu_cancel(Ctx&, const json::Value&) {
  input::Set(0, kButtonB, 2, false);
  return Result::Ok(InputAnswer(0, kButtonB, 2));
}

// ---- gimmicks (API 11; HoD Tools OPENHOD_MODDING_GAPS.md §3a)

// gimmick.trigger: the message enemySwitch's step sends a linked gimmick (sub_8238F3C0; the layout and the calls:
// levelevents/gimmick_msg.h). The game's own message flow then reaches the gimmick (its handler decides what the
// message does, as for a switch's).
Result Api_gimmick_trigger(Ctx& c, const json::Value& args) {
  namespace gm = ::hod::gimmickmsg;
  if (auto r = NeedGuest(c)) return *r;
  uint32_t obj = 0, kind = 0;
  if (auto r = Resolve(c, args, &obj, &kind)) return *r;
  if (kind & 0x6u) return Result::Err("bad target", "a player or an enemy, not a gimmick");
  const auto h = model::EntityView(*c.m, obj).handle();
  if (!h) return Result::Err("unavailable", "entity.handle");
  const json::Value* on = args.Find("on");
  const bool onoff = on && !on->is_null();
  const bool turn_on = onoff && on->as_bool();
  uint8_t hb[4];
  if (!c.m->mem() || !c.m->mem()->Read(gm::kHeapHolder + gm::kHeapAt, hb, 4))
    return Result::Err("unavailable", "the message heap");
  const uint32_t heap = uint32_t(hb[0]) << 24 | uint32_t(hb[1]) << 16 | uint32_t(hb[2]) << 8 | hb[3];
  if (!model::IsGuestPtr(heap)) return Result::Err("unavailable", "the message heap");
  uint64_t msg = 0;
  if (!Call(c, gm::kFnAlloc, {heap, onoff ? gm::kSizeOnOff : gm::kSizeTrigger, 0}, &msg) ||
      !model::IsGuestPtr(static_cast<uint32_t>(msg)))
    return Result::Err("failed", "no message from the message heap");
  const uint32_t m32 = static_cast<uint32_t>(msg);
  auto put32 = [&](uint32_t off, uint32_t v) {
    const uint8_t b[4] = {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
    return c.m->mem()->Write(m32 + off, b, 4);
  };
  auto put8 = [&](uint32_t off, uint8_t v) { return c.m->mem()->Write(m32 + off, &v, 1); };
  if (!gm::Fill(put32, put8, *h, onoff, turn_on)) return Result::Err("failed", "the message could not be written");
  if (!Call(c, gm::kFnPost, {m32})) return Result::Err("failed", "the message could not be posted");
  json::Value o = json::Value::Object();
  o.Set("sent", !onoff ? "trigger" : turn_on ? "on" : "off");
  return Result::Ok(std::move(o));
}

}  // namespace hod::api
