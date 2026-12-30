// OpenHoD: extra slot groups in the running game (groups_game.h).
#include "groups_game.h"

#include "rowblocks.h"

#include <atomic>
#include <cstring>
#include <string>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "../behaviour/bh_guestcall.h"
#include "../ids/registry.h"
#include "../items/items.h"
#include "../ports/guest_ui.h"
#include "../ports/port_common.h"
#include "../textkeys.h"
#include "chars.h"
#include "groups.h"
#include "offitems.h"

extern "C" REX_FUNC(sub_823EAC40);  // the equipment page: build the current row (header, list, pages)
extern "C" REX_FUNC(sub_823EA728);  // the equipment page: place the list (page, cursor, list)
extern "C" REX_FUNC(sub_823EA0C8);  // the equipment page: the current line's help and hand
extern "C" REX_FUNC(openhod_wide_sub_82224F48);  // the copy count (its row-block port: chars/wide_sites.py HOOKED)
REX_EXTERN(__imp__XGetLanguage);    // the kernel's language (the game's text banks follow it) [inferred, as textkeys]

namespace hod::chars::groups {
namespace {

using hod::port::L32;
using hod::port::L8;

// [code] OPENHOD_MOVE_SLOTS.md §4.3a / §4.4a findings (the same as sets_game.cpp's)
constexpr uint32_t kFnItemRow = 0x823C8C40;     // (id) -> the item's row in its kind's tables, below 0: none
constexpr uint32_t kFnEquipCheck = 0x8245A000;  // (character, id, slot) -> u8
constexpr uint32_t kFnEquipSet = 0x8245A400;    // (loadout, id, slot) -> u8
constexpr uint32_t kFnEquipClear = 0x8245A7D0;  // (loadout, slot)
constexpr uint32_t kFnSlotDefault = 0x822248A8; // (character, slot) -> 172 for a hand the character must fill, else 0
constexpr uint32_t kFnOnline = 0x8243F6D0;      // () -> u8: a session runs
constexpr uint32_t kFnSendLoadout = 0x8245F528; // (player): message 110
constexpr uint32_t kFnItemStats = 0x8245DF78;   // (character, local, slot, type, index, 1, sums): one item's stats
constexpr uint32_t kPlayerCtrl = 2340;          // player +2340: the controller (vtable at +0)
constexpr uint32_t kPlayerLocal = 2352;         // player +2352 == 1: this machine's player
constexpr uint32_t kPlayerLoadout = 2504;       // the Loadout object
constexpr uint32_t kCtrlCharEntry = 576;        // ctrl vt+576: the character id
constexpr uint32_t kRebuildSums = 80;           // sub_8245ABE8: the stat sums at r1 + 80 (sub_82459D78 cleared them)
constexpr uint32_t kFirstExtraSlot = 15;        // the slot number sub_8245DF78 gets for a stored item (not 1: a
                                                // two-hander's second hand is the only slot it tests)
// the equipment page (r3 of its update sub_823E8500 and its row build sub_823EAC40)
constexpr uint32_t kMenuInner = 528, kMenuInnerBusy = 153;
constexpr uint32_t kMenuTitle = 184;            // the row title widget
constexpr uint32_t kMenuRow = 348;              // the current row
constexpr uint32_t kMenuCursors = 352;          // u32 per row: the list cursor
constexpr uint32_t kMenuList = 416;
constexpr uint32_t kMenuPlayer = 440;           // a pointer to the player handle
constexpr uint32_t kMenuPopup = 472, kMenuQuantity = 516;
constexpr uint32_t kOwnerCharacter = 4033;      // sub_82223348() + 4033: the character shown (1-based run id)
static_assert(kOwnerCharacter == kCurId, "the shown character is GameData's current id (chars/current.h)");
constexpr uint32_t kOwnerModel = 4120;          // sub_82223348() + 4120: the save model
constexpr uint32_t kFnOwner = 0x82223348;
constexpr uint32_t kFnPlayerOf = 0x8245CD58;    // (handle) -> the live player or 0
constexpr uint32_t kFnModelClear = 0x82224A50;  // (model, character, slot)
constexpr uint32_t kFnModelSet = 0x82224948;    // (model, character, slot, id) -> u8
// [code] the row titles: the 15-word stack table inside sub_823EAC40 (menus_re_findings.md §2.1)
constexpr uint32_t kRowTitle[kStockSlots] = {0x10026F, 0x10026F, 0x1000E0, 0x100019, 0x1000E2, 0x1000E2, 0x1000E2, 0x1000E2,
                                             0x100018, 0x100023, 0x100016, 0x100021, 0x100013, 0x100013, 0x10001D};

std::atomic<bool> g_any{false};
std::atomic<int> g_lang{-1};

using HostFn = void (*)(void*, uint8_t*);

HostFn Fn(uint32_t guest) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return nullptr;
  const auto found = runtime->FindFunction(guest);
  return found && *found ? reinterpret_cast<HostFn>(*found) : nullptr;
}

bool Call(PPCContext& ctx, uint8_t* base, uint32_t guest, std::initializer_list<uint64_t> args, uint64_t* r3 = nullptr) {
  const HostFn f = Fn(guest);
  uint64_t a[8] = {};
  int n = 0;
  for (uint64_t v : args) a[n++] = v;
  uint64_t got = 0;
  const bool ok = f && behaviour::CallGuest(ctx, base, f, a, n, &got, nullptr, nullptr, nullptr, nullptr, 0, guest);
  if (r3) *r3 = got;
  return ok;
}

// (sets.h / groups.h Guest::row)
bool HasRow(PPCContext& ctx, uint8_t* base, uint32_t id) {
  uint64_t r = 0;
  return !Call(ctx, base, kFnItemRow, {id}, &r) || static_cast<int32_t>(r) >= 0;
}

// The character behind a player (its run id and UUID); false when it can't be had.
bool PlayerCharacter(PPCContext& ctx, uint8_t* base, uint32_t actor, uint32_t* character, Uuid* uuid) {
  const uint32_t ctrl = L32(base, actor + kPlayerCtrl);
  const uint32_t vt = ctrl ? L32(base, ctrl) : 0;
  const uint32_t fn = vt ? L32(base, vt + kCtrlCharEntry) : 0;
  uint64_t c = 0;
  if (!fn || !Call(ctx, base, fn, {ctrl}, &c)) return false;
  *character = static_cast<uint32_t>(c);
  return Global().UuidOfRun(*character, uuid);
}

std::string Lang(PPCContext& ctx, uint8_t* base) {
  int l = g_lang.load(std::memory_order_relaxed);
  if (l < 0) {
    PPCContext c = ctx;
    __imp__XGetLanguage(c, base);
    l = textkeys::LangOfXLanguage(c.r3.u32);
    g_lang.store(l, std::memory_order_relaxed);
  }
  return textkeys::LangName(l);
}

// The character the page shows, its save model, and the host of the current row's ring (false: the page is left alone).
bool MenuRing(PPCContext& ctx, uint8_t* base, uint32_t menu, uint32_t* character, uint32_t* model, Uuid* uuid,
              uint8_t* host) {
  uint64_t owner = 0;
  if (!Call(ctx, base, kFnOwner, {}, &owner) || !owner) return false;
  // (the wide current character, as the ported page reads +4033 (kOwnerCharacter): chars/current.h)
  *character = CurrentId(base, static_cast<uint32_t>(owner));
  *model = static_cast<uint32_t>(owner) + kOwnerModel;
  // (the page reads the model's words only for c < 16, @823EAC7C, through Bound in its port: a run id past 16 with
  //  rows of its own passes, its words through RowEA)
  if (!*character || Bound(base, *character, 0) >= 16 || !Global().UuidOfRun(*character, uuid)) return false;
  const int h = HostOfRow(*uuid, L32(base, menu + kMenuRow));
  if (h < 0) return false;
  *host = static_cast<uint8_t>(h);
  return true;
}

void SetRowTitle(PPCContext& ctx, uint8_t* base, uint32_t menu, uint32_t row, const Uuid& uuid, uint8_t host) {
  const size_t count = Ring(uuid, host).size();
  if (count <= 1 || row >= kStockSlots) return;
  const uint32_t widget = L32(base, menu + kMenuTitle);
  const uint32_t holder = widget ? L32(base, widget + 16) : 0;
  const uint32_t label = holder ? L32(base, holder) : 0;
  if (!label) return;
  gui::StackRoom room(ctx, base, 256);
  char* t = reinterpret_cast<char*>(base + room.at());
  const Pos front = Front(uuid, host);
  std::string text;
  if (front.Stock()) {  // the game's own text (any language: its bytes kept as they are)
    gui::Call(ctx, base, sub_823DC188, room.at(), 256, kRowTitle[row]);
    text.assign(t, strnlen(t, 255));
  } else {
    text = PosText(uuid, front, Lang(ctx, base));
  }
  const std::string s = Title(text, FrontPlace(uuid, host), count);
  if (s.size() > 255) return;
  std::memcpy(t, s.c_str(), s.size() + 1);
  if (PPCFunc* set_text = gui::Slot(base, label, 8)) gui::Call(ctx, base, set_text, label, room.at(), 1);
}

bool MenuSelect(PPCContext& ctx, uint8_t* base, uint32_t menu) {
  if (!g_any.load(std::memory_order_relaxed) || !menu) return false;
  const uint32_t row = L32(base, menu + kMenuRow);
  if (row >= kStockSlots) return false;
  // the update's own gates (sub_823E8500 @823E850C-823E8568): busy, a message box, the page or quantity popup
  const uint32_t inner = L32(base, menu + kMenuInner);
  if (inner && L8(base, inner + kMenuInnerBusy)) return false;
  if (gui::ModalUp(ctx, base) || L8(base, menu + kMenuPopup) || L8(base, menu + kMenuQuantity)) return false;
  const int dir = gui::Moved(ctx, base, gui::kLeft) ? -1 : gui::Moved(ctx, base, gui::kRight) ? 1 : 0;
  if (!dir) return false;
  uint32_t character = 0, model = 0;
  Uuid uuid;
  uint8_t host = 0;
  if (!MenuRing(ctx, base, menu, &character, &model, &uuid, &host)) return false;
  if (Ring(uuid, host).size() <= 1) return false;
  // with a live player (the book in a stage) its Loadout, else the save model, through the game's own functions (as
  // the page's commit sub_823EBCC8 does). An empty slot is the slot's default (172, the bare hand, for a hand the
  // character must fill): read as empty, and cleared by setting it (the model's set fixes a two-hander's other hand).
  uint64_t player = 0;
  const uint32_t handle = L32(base, menu + kMenuPlayer);
  if (handle) Call(ctx, base, kFnPlayerOf, {L32(base, handle)}, &player);
  const uint32_t loadout = player ? L32(base, static_cast<uint32_t>(player) + kPlayerLoadout) : 0;
  uint64_t def = 0;
  Call(ctx, base, kFnSlotDefault, {character, host}, &def);
  const uint32_t empty = static_cast<uint32_t>(def);
  Guest g;
  g.pending = [&](uint32_t slot) { return offitems::Take(uuid, slot); };
  g.keep = [&](uint32_t slot, const Uuid& item) { return !empty && offitems::Keep(uuid, slot, item); };
  g.row = [&](uint32_t id) { return HasRow(ctx, base, id); };
  // (a hand slot is never 0: its default would count as an item at the save, and the kept one would go)
  g.check = [&](uint32_t id, uint32_t slot) {
    uint64_t r = 0;
    return Call(ctx, base, kFnEquipCheck, {character, id, slot}, &r) && (r & 0xFF);
  };
  if (loadout) {
    g.set = [&](uint32_t id, uint32_t slot) {
      uint64_t r = 0;
      return Call(ctx, base, kFnEquipSet, {loadout, id, slot}, &r) && (r & 0xFF);
    };
    g.word = [&](uint32_t slot) {
      const uint32_t w = L32(base, loadout + slot * 4);
      return w == empty ? 0u : w;
    };
    g.clear = [&](uint32_t slot) {
      if (empty) g.set(empty, slot);
      else Call(ctx, base, kFnEquipClear, {loadout, slot});
    };
  } else {
    // (the model's word of character c, slot s: model + 4 * (15c + s - 5), as sub_823EAC40 @823EAC9C reads it)
    // (a run id with a row block of its own: its block's word, rowblocks.h)
    const uint32_t at = RowEA(base, model + 4 * (15 * character + host - 5), kRowEquip);
    g.set = [&](uint32_t id, uint32_t slot) {
      uint64_t r = 0;
      Call(ctx, base, kFnModelSet, {model, character, slot, id}, &r);
      return L32(base, at) == id;
    };
    g.word = [&](uint32_t) {
      const uint32_t w = L32(base, at);
      return w == empty ? 0u : w;
    };
    g.clear = [&](uint32_t slot) {
      if (empty) g.set(empty, slot);
      else Call(ctx, base, kFnModelClear, {model, character, slot});
    };
  }
  const RotateResult r = Rotate(uuid, host, dir, g);
  if (!r.rotated) return false;
  REXLOG_INFO("openhod: slot groups: menu: character {} slot {}: {}{} -> {}{} ({}/{}; {})", character, host,
              r.from.Stock() ? "stock" : r.from.name, r.from.Stock() ? std::string() : " " + std::to_string(r.from.index),
              r.to.Stock() ? "stock" : r.to.name, r.to.Stock() ? std::string() : " " + std::to_string(r.to.index),
              r.to_place + 1, r.count,
              r.placed ? "item equipped" : r.dropped ? "item left out" : r.dormant ? "item kept for a mod that is off"
                                                                                    : "empty");
  if (loadout) {  // (online: the others get the new stock slot now)
    uint64_t online = 0;
    if (Call(ctx, base, kFnOnline, {}, &online) && (online & 0xFF)) Call(ctx, base, kFnSendLoadout, {player});
  }
  // rebuild as the update's LB / RB does (@823E8CF0-823E8D54): the row, the list at its cursor, the help; a sound
  gui::Call(ctx, base, sub_823EAC40, menu);
  gui::Call(ctx, base, sub_823EA728, menu, L32(base, menu + kMenuCursors + 4 * row), L32(base, menu + kMenuList));
  gui::Call(ctx, base, sub_823EA0C8, menu);
  gui::Sound(ctx, base, gui::kSoundValue);
  return true;
}

}  // namespace

void Arm(bool title_update) {
  SetResolvers([](uint32_t id, Uuid* out) { return ids::UuidOf(ids::Kind::Item, id, out); },
               [](const Uuid& u, uint32_t* id) { return ids::IndexOf(ids::Kind::Item, u, id); });
  if (!title_update) {
    REXLOG_INFO("openhod: slot groups: off (the stat rebuild's port is a title update 2 address)");
    return;
  }
  g_any.store(AnyGroups());  // (at every launch: the SDK's Restart reads the packages again)
  if (g_any.load())
    REXLOG_INFO("openhod: slot groups: on (left / right on a group's stock row in the equipment menu)");
  else
    REXLOG_INFO("openhod: slot groups: no character has extra slot groups this start (items.json \"layouts\")");
}

void OnStatRebuild(PPCContext& ctx, uint8_t* base) {
  if (!g_any.load(std::memory_order_relaxed)) [[likely]]
    return;
  const uint32_t actor = ctx.r27.u32;  // the Loadout's owner (r25 the Loadout)
  if (!actor || L32(base, actor + kPlayerLocal) != 1) return;  // (the store is this machine's player's)
  uint32_t character = 0;
  Uuid uuid;
  if (!PlayerCharacter(ctx, base, actor, &character, &uuid)) return;
  std::vector<uint32_t> worn;
  if (!Replayed(&worn))
    for (const auto& [host, id] : Live(uuid)) worn.push_back(id);
  if (worn.empty()) return;
  uint32_t table[17];
  for (uint32_t i = 0; i < 17; ++i) table[i] = L32(base, items::kTypeTable + 4 * i);
  const uint32_t sums = ctx.r1.u32 + kRebuildSums;
  uint32_t slot = kFirstExtraSlot;
  for (const uint32_t id : worn) {
    const items::Decoded d = items::Decode(table, id);
    Call(ctx, base, kFnItemStats, {character, 1, slot++, d.type, d.index, 1, sums});
  }
}

bool MenuSelectHook(PPCContext& ctx, uint8_t* base, uint32_t menu) { return MenuSelect(ctx, base, menu); }

void MenuTitleHook(PPCContext& ctx, uint8_t* base, uint32_t menu) {
  if (!g_any.load(std::memory_order_relaxed) || !menu) return;
  uint32_t character = 0, model = 0;
  Uuid uuid;
  uint8_t host = 0;
  if (!MenuRing(ctx, base, menu, &character, &model, &uuid, &host)) return;
  SetRowTitle(ctx, base, menu, L32(base, menu + kMenuRow), uuid, host);
}

}  // namespace hod::chars::groups

// The copies of item r6 that character r4's slot r5 group holds (the menu's copy check, the "x N" counts): the game's
// count plus the live stored items of the character's rings in that duplicate group.
REX_HOOK_RAW(sub_82224F48) {
  const uint32_t character = ctx.r4.u32, slot = ctx.r5.u32, id = ctx.r6.u32;
  openhod_wide_sub_82224F48(ctx, base);
  if (!id || slot >= hod::chars::groups::kStockSlots || slot == 14 || !hod::chars::groups::AnyGroups()) return;
  hod::ids::Uuid uuid;
  if (!hod::chars::Global().UuidOfRun(character, &uuid)) return;
  ctx.r3.u64 = ctx.r3.u32 + hod::chars::groups::Copies(uuid, slot, id);
}
