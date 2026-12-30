// OpenHoD: skill sets in the running game (sets_game.h).
#include "sets_game.h"

#include <atomic>
#include <mutex>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "../api/model/model_game.h"
#include "../behaviour/bh_guestcall.h"
#include "../bus.h"
#include "../hooks_gen.h"
#include "../ids/registry.h"
#include "../net/ports_loadout.h"
#include "../ports/guest_ui.h"
#include "../items/wcat_game.h"
#include "../ports/port_common.h"
#include "chars.h"
#include "groups_game.h"
#include "offitems.h"
#include "sets.h"

extern "C" REX_FUNC(sub_823EAC40);  // the equipment page: build the current row (header, list, pages)
extern "C" REX_FUNC(sub_823EA728);  // the equipment page: place the list (page, cursor, list)
extern "C" REX_FUNC(sub_823EA0C8);  // the equipment page: the current line's help and hand
// the update's copy-port with the wide current character (chars/wide_sites.py HOOKED, chars_wide_gen.cpp)
extern "C" REX_FUNC(openhod_wide_sub_823E8500);
extern "C" REX_FUNC(openhod_wide_sub_823EAC40);  // (the row build's copy-port, wide: chars_wide_gen.cpp)

namespace hod::chars::sets {
namespace {

using hod::port::L32;
using hod::port::L8;

// [code] OPENHOD_MOVE_SLOTS.md §4.3a findings
constexpr uint32_t kFnItemRow = 0x823C8C40;     // (id) -> the item's row in its kind's tables, below 0: none
constexpr uint32_t kFnEquipCheck = 0x8245A000;  // (character, id, slot) -> u8
constexpr uint32_t kFnEquipSet = 0x8245A400;    // (loadout, id, slot) -> u8
constexpr uint32_t kFnEquipClear = 0x8245A7D0;  // (loadout, slot)
constexpr uint32_t kFnOnline = 0x8243F6D0;      // () -> u8: a session runs
constexpr uint32_t kFnSendLoadout = 0x8245F528; // (player): message 110
constexpr uint32_t kPlayerCtrl = 2340;          // player +2340: the controller (vtable at +0)
constexpr uint32_t kPlayerLocal = 2352;         // player +2352 == 1: this machine's player
constexpr uint32_t kPlayerAltInput = 2364;      // u8: the held/pressed words at +2368/+2372 instead of the record's
constexpr uint32_t kPlayerAltHeld = 2368;
constexpr uint32_t kPlayerLoadout = 2504;       // the Loadout object
constexpr uint32_t kCtrlCharEntry = 576;        // ctrl vt+576: the character id (the stage fill's)
constexpr uint32_t kCtrlInputEntry = 1084;      // ctrl vt+1084: the input record {+0 held, +4 pressed}
constexpr uint32_t kSkillBit = 0x80;            // the skill button in the record (sub_82450C88's pressed test)

LaunchArm g_arm;  // (the launching thread's)
std::atomic<bool> g_any{false};  // some character has 2+ sets this start

// The local player the frame end last found, and its character (reset at the stage's enter and leave).
struct Local {
  uint32_t actor = 0;
  uint32_t character = 0;
  Uuid uuid;
  uint16_t sets = 1;
};
std::mutex g_local_mu;
Local g_local;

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

// A virtual call on the player's controller: entry `off` of its vtable.
bool CtrlCall(PPCContext& ctx, uint8_t* base, uint32_t actor, uint32_t off, uint64_t* r3) {
  const uint32_t ctrl = L32(base, actor + kPlayerCtrl);
  const uint32_t vt = ctrl ? L32(base, ctrl) : 0;
  const uint32_t fn = vt ? L32(base, vt + off) : 0;
  return fn && Call(ctx, base, fn, {ctrl}, r3);
}

// The character behind `actor` (cached for the local player); false when it can't be had.
bool CharacterOf(PPCContext& ctx, uint8_t* base, uint32_t actor, Local* out) {
  {
    std::lock_guard lock(g_local_mu);
    if (g_local.actor == actor && g_local.character) {
      *out = g_local;
      return true;
    }
  }
  uint64_t c = 0;
  if (!CtrlCall(ctx, base, actor, kCtrlCharEntry, &c)) return false;
  Local l;
  l.actor = actor;
  l.character = static_cast<uint32_t>(c);
  if (!Global().UuidOfRun(l.character, &l.uuid)) return false;
  l.sets = Count(l.uuid);
  std::lock_guard lock(g_local_mu);
  if (g_local.actor != actor) ClearChord();  // (another player: presses made for the last one go)
  g_local = l;
  *out = l;
  return true;
}

// A replay plays (the game data's flag): the save model holds the recorded run's equipment until it ends, so a switch
// would put the replay's items into the player's own sets (and the player's pad is not the replay's).
constexpr uint32_t kReplayPlays = 0x82933588 + 4040;
bool InReplay(uint8_t* base) { return L8(base, kReplayPlays) != 0; }

bus::Result OnFrameEnd(bus::HookCall&, void*) {
  if (!g_any.load(std::memory_order_relaxed)) return bus::Result::kContinue;
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return bus::Result::kContinue;
  uint8_t* base = bound.base;
  if (InReplay(base)) {
    SetSkillHeld(false);
    return bus::Result::kContinue;
  }
  uint32_t actor = 0;
  for (const auto& p : api::model::LiveFast().Players()) {
    if (L32(base, p.addr() + kPlayerLocal) == 1) {
      actor = p.addr();
      break;
    }
  }
  bool held = false;
  Local l;
  if (actor && CharacterOf(*bound.ctx, base, actor, &l) && l.sets > 1) {
    uint64_t rec = 0;
    if (L8(base, actor + kPlayerAltInput)) held = (L32(base, actor + kPlayerAltHeld) & kSkillBit) != 0;
    else if (CtrlCall(*bound.ctx, base, actor, kCtrlInputEntry, &rec) && rec)
      held = (L32(base, static_cast<uint32_t>(rec)) & kSkillBit) != 0;
  }
  SetSkillHeld(held);
  return bus::Result::kContinue;
}

void ResetStage() {
  {
    std::lock_guard lock(g_local_mu);
    g_local = Local{};
  }
  SetSkillHeld(false);
  ClearChord();
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  ResetStage();
  return bus::Result::kContinue;
}
bus::Result OnStageLeave(bus::HookCall&, void*) {
  ResetStage();
  return bus::Result::kContinue;
}

// The loadout message (net/ports_loadout.h): the local player's active set number (ForWire, sets.h); the stored sets
// stay on this PC (nothing on another PC reads them). No apply seam: a remote player's set is its stock slots 8-11.
void ReadExtra(PPCContext& ctx, uint8_t* base, uint32_t player, uint32_t, net::loadout::Extra* out) {
  Local l;
  if (!CharacterOf(ctx, base, player, &l)) return;
  const Wire w = ForWire(ViewOf(l.uuid, {}));
  if (w.send) out->active_set = w.active;
}

// ---- the equipment menu (OPENHOD_MOVE_SLOTS.md §4.4a (a)): on the skill rows 4-7, left / right switch the active
// set; the skill rows' title reads "<title> < k/n >". The menu keeps showing the save model's words (the active set):
// no reader is ported and no word is swapped for a view.

// [code] §4.4a: the equipment page (r3 of its update sub_823E8500 and its row build sub_823EAC40)
constexpr uint32_t kMenuInner = 528;        // an object whose u8 +153 makes the update return at once
constexpr uint32_t kMenuInnerBusy = 153;
constexpr uint32_t kMenuTitle = 184;        // the row title widget
constexpr uint32_t kMenuRow = 348;          // the current row (slot = 0x821D3C80[row])
constexpr uint32_t kMenuCursors = 352;      // u32 per row: the list cursor
constexpr uint32_t kMenuList = 416;
constexpr uint32_t kMenuPlayer = 440;       // a pointer to the player handle (sub_8245CD58(*(+440)), @823EBD40)
constexpr uint32_t kMenuPopup = 472;        // u8: the page popup is open
constexpr uint32_t kMenuQuantity = 516;     // u8: the quantity popup is open
static_assert(kCurId == 4033, "sub_82223348() + 4033: the character shown (chars/current.h)");
constexpr uint32_t kOwnerModel = 4120;      // sub_82223348() + 4120: the save model
constexpr uint32_t kTitleSkill = 0x1000E2;  // the skill rows' title
constexpr uint32_t kFnOwner = 0x82223348;
constexpr uint32_t kFnPlayerOf = 0x8245CD58;    // (handle) -> the live player or 0
constexpr uint32_t kFnModelClear = 0x82224A50;  // (model, character, slot)
constexpr uint32_t kFnModelSet = 0x82224948;    // (model, character, slot, id) -> u8

// The character the page shows and its sets (false: the selector and the title leave the page alone).
bool MenuCharacter(PPCContext& ctx, uint8_t* base, uint32_t* character, uint32_t* model, Uuid* uuid, uint16_t* count) {
  uint64_t owner = 0;
  if (!Call(ctx, base, kFnOwner, {}, &owner) || !owner) return false;
  *character = CurrentId(base, static_cast<uint32_t>(owner));  // (wide: current.h)
  *model = static_cast<uint32_t>(owner) + kOwnerModel;
  // (the page reads the model's words only for c < 16, @823EAC7C, through Bound in its port: a run id passes, its words
  //  through RowEA)
  if (!*character || Bound(base, *character, 0) >= 16 || !Global().UuidOfRun(*character, uuid)) return false;
  *count = Count(*uuid);
  return *count > 1;
}

// The skill rows' title (after the game's own build, which set the stock text).
void MenuTitleAfterBuild(PPCContext& ctx, uint8_t* base, uint32_t menu) {
  if (!g_any.load(std::memory_order_relaxed) || !menu || !MenuRow(L32(base, menu + kMenuRow))) return;
  uint32_t character = 0, model = 0;
  Uuid uuid;
  uint16_t count = 0;
  if (!MenuCharacter(ctx, base, &character, &model, &uuid, &count)) return;
  const uint32_t widget = L32(base, menu + kMenuTitle);
  const uint32_t holder = widget ? L32(base, widget + 16) : 0;
  const uint32_t label = holder ? L32(base, holder) : 0;
  if (!label) return;
  // the game's own text (any language: its bytes are kept as they are), then " < k/n >" after it
  gui::StackRoom room(ctx, base, 256);
  gui::Call(ctx, base, sub_823DC188, room.at(), 256, kTitleSkill);
  char* t = reinterpret_cast<char*>(base + room.at());
  const size_t n = strnlen(t, 255);
  const std::string suffix = MenuTitle(std::string(), Active(uuid), count);
  if (n + suffix.size() > 255) return;
  std::memcpy(t + n, suffix.c_str(), suffix.size() + 1);
  if (PPCFunc* set_text = gui::Slot(base, label, 8)) gui::Call(ctx, base, set_text, label, room.at(), 1);
}

// The selector, before the game's update: true when it switched (the update is skipped this frame).
bool MenuSelect(PPCContext& ctx, uint8_t* base, uint32_t menu) {
  if (!g_any.load(std::memory_order_relaxed) || !menu) return false;
  const uint32_t row = L32(base, menu + kMenuRow);
  if (!MenuRow(row)) return false;
  // the update's own gates (sub_823E8500 @823E850C-823E8568): busy, a message box, the page or quantity popup
  const uint32_t inner = L32(base, menu + kMenuInner);
  if (inner && L8(base, inner + kMenuInnerBusy)) return false;
  if (gui::ModalUp(ctx, base) || L8(base, menu + kMenuPopup) || L8(base, menu + kMenuQuantity)) return false;
  const int dir = gui::Moved(ctx, base, gui::kLeft) ? -1 : gui::Moved(ctx, base, gui::kRight) ? 1 : 0;
  if (!dir) return false;
  uint32_t character = 0, model = 0;
  Uuid uuid;
  uint16_t count = 0;
  if (!MenuCharacter(ctx, base, &character, &model, &uuid, &count)) return false;
  const uint16_t from = Active(uuid);
  const uint16_t to = MenuStep(from, count, dir);
  if (to == from) return false;
  // with a live player (the book in a stage) its Loadout, as the in-stage chord; else the save model, through the
  // game's own functions (as the page's commit sub_823EBCC8 does)
  uint64_t player = 0;
  const uint32_t handle = L32(base, menu + kMenuPlayer);
  if (handle) Call(ctx, base, kFnPlayerOf, {L32(base, handle)}, &player);
  const uint32_t loadout = player ? L32(base, static_cast<uint32_t>(player) + kPlayerLoadout) : 0;
  Guest g;
  g.pending = [&](uint32_t slot) { return offitems::Take(uuid, slot); };
  g.keep = [&](uint32_t slot, const Uuid& item) { return offitems::Keep(uuid, slot, item); };
  g.row = [&](uint32_t id) { return HasRow(ctx, base, id); };
  g.check = [&](uint32_t id, uint32_t slot) {
    uint64_t r = 0;
    return Call(ctx, base, kFnEquipCheck, {character, id, slot}, &r) && (r & 0xFF);
  };
  if (loadout) {
    g.word = [&](uint32_t slot) { return L32(base, loadout + slot * 4); };
    g.clear = [&](uint32_t slot) { Call(ctx, base, kFnEquipClear, {loadout, slot}); };
    g.set = [&](uint32_t id, uint32_t slot) {
      uint64_t r = 0;
      return Call(ctx, base, kFnEquipSet, {loadout, id, slot}, &r) && (r & 0xFF);
    };
  } else {
    // (the model's word of character c, slot s: model + 4 * (15c + s - 5), as sub_823EAC40 @823EAC9C reads it; a run
    //  id's is in its own row block)
    const auto word = [&](uint32_t slot) {
      return L32(base, RowEA(base, model + 4 * (15 * character + slot - 5), kRowEquip));
    };
    g.word = word;
    g.clear = [&](uint32_t slot) { Call(ctx, base, kFnModelClear, {model, character, slot}); };
    g.set = [&, word](uint32_t id, uint32_t slot) {
      uint64_t r = 0;
      Call(ctx, base, kFnModelSet, {model, character, slot, id}, &r);
      return word(slot) == id;
    };
  }
  const SwitchResult r = Switch(uuid, to, g);
  if (!r.switched) return false;
  REXLOG_INFO("openhod: skill sets: menu: character {} set {} -> {} ({} equipped, {} left out, {} kept for a mod that is off)",
              character, r.from, r.to, r.placed, r.dropped, r.dormant);
  if (loadout) {  // (online: the others get the new slots 8-11 now, as after the in-stage switch)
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
    REXLOG_INFO("openhod: skill sets: off (the skill input's port is a title update 2 address)");
    return;
  }
  // (at every launch: a Restart reads the packages again, and a stage it ended was never left)
  {
    std::lock_guard lock(g_local_mu);
    g_local = Local{};
  }
  SetSkillHeld(false);
  ClearChord();
  g_any.store(AnyLayouts());
  static bus::Owner* owner = bus::RegisterOwner("skillsets");
  const LaunchArm::Step step = g_arm.Launch(g_any.load());
  if (step.stage) {
    bus::Subscribe(HookId::StageEnter, owner, 60, &OnStageEnter);
    bus::Subscribe(HookId::StageLeave, owner, 60, &OnStageLeave);
  }
  if (step.frame) bus::Subscribe(HookId::ApiFrameEnd, owner, 60, &OnFrameEnd);
  if (g_any.load()) {
    net::loadout::SetExtraSeams(&ReadExtra, nullptr);
    REXLOG_INFO("openhod: skill sets: on (characters with 2+ sets switch with skill + the Next skill set button)");
  } else {
    REXLOG_INFO("openhod: skill sets: no character has more than 1 set this start (items.json \"layouts\")");
  }
}

void OnSkillGate(PPCContext& ctx, uint8_t* base) {
  if (!g_any.load(std::memory_order_relaxed) || Pending() == 0) [[likely]]
    return;
  if (InReplay(base)) {
    ClearChord();
    return;
  }
  const uint32_t actor = ctx.r26.u32;
  if (L32(base, actor + kPlayerLocal) != 1) return;  // (the caller's own gate; checked again)
  Local l;
  if (!CharacterOf(ctx, base, actor, &l)) return;
  const uint32_t steps = TakePending();
  if (l.sets <= 1) return;
  const uint16_t from = Active(l.uuid);
  const uint16_t to = Target(from, steps, l.sets);
  if (to == from) return;
  const uint32_t loadout = L32(base, actor + kPlayerLoadout);
  if (!loadout) return;
  Guest g;
  g.pending = [&](uint32_t slot) { return offitems::Take(l.uuid, slot); };
  g.keep = [&](uint32_t slot, const Uuid& item) { return offitems::Keep(l.uuid, slot, item); };
  g.row = [&](uint32_t id) { return HasRow(ctx, base, id); };
  g.word = [&](uint32_t slot) { return L32(base, loadout + slot * 4); };
  g.clear = [&](uint32_t slot) { Call(ctx, base, kFnEquipClear, {loadout, slot}); };
  g.check = [&](uint32_t id, uint32_t slot) {
    uint64_t r = 0;
    return Call(ctx, base, kFnEquipCheck, {l.character, id, slot}, &r) && (r & 0xFF);
  };
  g.set = [&](uint32_t id, uint32_t slot) {
    uint64_t r = 0;
    return Call(ctx, base, kFnEquipSet, {loadout, id, slot}, &r) && (r & 0xFF);
  };
  const SwitchResult r = Switch(l.uuid, to, g);
  if (!r.switched) return;
  REXLOG_INFO("openhod: skill sets: character {} set {} -> {} ({} equipped, {} left out, {} kept for a mod that is off)",
              l.character, r.from, r.to, r.placed, r.dropped, r.dormant);
  uint64_t online = 0;
  if (Call(ctx, base, kFnOnline, {}, &online) && (online & 0xFF)) Call(ctx, base, kFnSendLoadout, {actor});
}

bool MenuSelectHook(PPCContext& ctx, uint8_t* base, uint32_t menu) { return MenuSelect(ctx, base, menu); }
void MenuTitleHook(PPCContext& ctx, uint8_t* base, uint32_t menu) { MenuTitleAfterBuild(ctx, base, menu); }

bool LocalSets(LiveSets* out) {
  Local l;
  {
    std::lock_guard lock(g_local_mu);
    l = g_local;
  }
  if (!l.actor || !l.character) return false;
  out->character = l.character;
  out->sets = l.sets;
  out->active = Active(l.uuid);
  out->pending = Pending();
  return true;
}

}  // namespace hod::chars::sets

// The equipment page's update (r3 the page): the skill sets' selector, then the slot groups' (groups_game.h: other
// rows); the game's update when neither moved.
REX_HOOK_RAW(sub_823E8500) {
  const uint32_t menu = ctx.r3.u32;
  if (hod::chars::sets::MenuSelectHook(ctx, base, menu)) return;
  if (hod::chars::groups::MenuSelectHook(ctx, base, menu)) return;
  ctx.r3.u64 = menu;
  openhod_wide_sub_823E8500(ctx, base);  // (the game's update, ported: chars_wide_gen.cpp)
}

// The equipment page's row build (r3 the page): the game's, the mods' weapon category pages, then the skill rows' title
// with the active set, or a slot group ring's host row title with its front (groups_game.h). The
// behaviour engine's source hook sub_823EAC40 (menu-icons) runs this as the game's own function: gen_bh_hooks.py PORTED.
extern "C" REX_FUNC(openhod_port_sub_823EAC40) {
  const uint32_t menu = ctx.r3.u32;
  openhod_wide_sub_823EAC40(ctx, base);  // (the game's row build, ported: chars_wide_gen.cpp)
  const uint64_t r3 = ctx.r3.u64;
  hod::items::wcat::AfterRowBuild(ctx, base, menu);  // (the mods' weapon category pages: items/wcat_game.h)
  hod::chars::sets::MenuTitleHook(ctx, base, menu);
  hod::chars::groups::MenuTitleHook(ctx, base, menu);
  ctx.r3.u64 = r3;
}
