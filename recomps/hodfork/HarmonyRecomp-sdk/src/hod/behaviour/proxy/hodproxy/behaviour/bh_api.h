// bh_api.h: the hod.* script API, first part (spec §5, v0.15/v0.16 three phases): the calls that need no game hook.
//   Lua:  hod.api (the engine's API version), hod.log(level, ...), hod.on(event, fn, {order=, filter=}),
//         hod.rand(), hod.rand_int(a, b), hod.lerp(a, b, t), hod.clamp(x, lo, hi), hod.dist(x1, y1, x2, y2),
//         hod.deferred() (false until deferred handlers exist), hod.data(name) (read-only lazy views, bh_data.h),
//         hod.after(s, fn) / hod.every(s, fn) -> id, hod.cancel(id) -> bool (bh_timers.h; timers_run drives them),
//         hod.vars(h) (an object's own table, 64 keys), hod.shared.get/set(key, value) (copies, bh_shared.h)
//         hod.get / p.<field>, hod.heal, hod.add_mastery, hod.skill_power (bh_game_api.h, through bh_game.h)
//         hod.sprite, hod.sprite_ready, hod.frame_rect, hod.draw, hod.draw_quads (bh_draw_api.h)
//   WASM: imports from "hod" (§8.3): log(level i32, ptr, len), rand() -> f64, rand_int(f64 a, f64 b) -> f64, and the
//         data reads (v0.7 E: caller-supplied buffers that return the size needed): data, data_num, data_len,
//         data_str, data_key (below); after(f64 s, i32 fn) -> i32 id, every(f64 s, i32 fn) -> i32 id,
//         cancel(i32 id) -> i32 (fn: an index into the module's function table, a void(i32 id) function),
//         shared_num/shared_set_num/shared_str/shared_set_str/shared_del (numbers and strings of hod.shared)
//   Engine: lm_emit(), which runs an event's handlers in (order, registration) order, each in its own protected
//         entry with the handler budget; the events' hooks come later (the hub's chains or v0.18's catalogue).
// The three phases (v0.15): phase 1 reads and checks arguments with the raising luaL_check* calls; phase 2
// (bh_engine_enter) takes locks and copies, and nothing in it raises; phase 3 builds Lua values and checks
// bh_engine_dropped. The functions here have no lock to take: most are phase 1 then a plain push.
#pragma once
#include <algorithm>
#include <bit>
#include <cmath>
#include <deque>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
#include <vector>
#include "bh_data.h"
#include "bh_game.h"
#include "bh_objects.h"
#include "bh_enemies.h"
#include "bh_grow.h"      // (the tables all mods share: menu texts and pictures, fills, boxes)
#include "bh_livemap.h"   // (bh_solid.h's cells)
#include "bh_stable.h"    // (bh_sound.h's bank table)
#include "bh_shared.h"
#include "bh_lua.h"
#include "bh_wasm.h"
#include "bh_store_api.h"
#include "bh_colview.h"   // (the debug view's capture table, namespace bhcv)
#include "bh_aiview.h"    // (the AI view's capture table, namespace bhav)
#include "bh_feed.h"      // (debug feeds from outside tools, namespace bhfeed)
#include "bh_screenfit.h"   // (space "screen": screen_area, the debug draws)
#include "../padmap.h"     // (padmap::reads: hod.key's pad buttons follow the copy's pad option)
#include "../ovl_list.h"   // (hod.overlay's list for the proxy's overlay layer, namespace ovl: bh_overlay.h)

namespace bh {

#ifndef HOD_FORK_HOST
static const int kApiVersion = 1;
#else
static const int kApiVersion = 2;   // (a mod's own `api` line picks its form: bh_values_api.h)
static int api_clear_stage(lua_State* L);   // (OpenHoD's hod.clear_stage: src/hod/behaviour/bh_levelevents.h)
static int api_skeletons_go_on(lua_State* L);   // (OpenHoD's hod.skeletons_go_on: the same file)
static int api_next_chapter(lua_State* L);   // (OpenHoD's hod.next_chapter: the same file)
static int api_spawn_enemy(lua_State* L);   // (OpenHoD's hod.spawn_enemy / hod.spawned: src/hod/behaviour/bh_spawn.h)
static int api_spawned(lua_State* L);
static int api_switch(lua_State* L);   // (OpenHoD's hod.switch .. hod.restore_blocks: src/hod/behaviour/bh_stageorder.h)
static int api_switched(lua_State* L);
static int api_end_survival(lua_State* L);   // (OpenHoD's hod.end_survival: src/hod/behaviour/bh_survivalend.h)
static int api_copy_blocks(lua_State* L);
static int api_clear_blocks(lua_State* L);
static int api_restore_blocks(lua_State* L);
m3ApiRawFunction(wapi_spawn_enemy);
m3ApiRawFunction(wapi_spawned);
static int api_enemy_info(lua_State* L);   // (OpenHoD's hod.enemy_info: src/hod/behaviour/bh_enemyinfo.h)
static int api_pick_up_hint(lua_State* L);   // (OpenHoD's hod.pick_up_hint / hod.break_thing: src/hod/behaviour/bh_things.h)
static int api_break_thing(lua_State* L);
m3ApiRawFunction(wapi_enemy_info);
static int api_grab(lua_State* L);   // (OpenHoD's hod.grab and its family: src/hod/behaviour/bh_grab.h)
static int api_grab_offset(lua_State* L);
static int api_throw(lua_State* L);
static int api_release(lua_State* L);
static int api_held(lua_State* L);
static int api_things(lua_State* L);
m3ApiRawFunction(wapi_grab);
m3ApiRawFunction(wapi_grab_offset);
m3ApiRawFunction(wapi_throw_held);
m3ApiRawFunction(wapi_release_held);
m3ApiRawFunction(wapi_held);
m3ApiRawFunction(wapi_things);
#endif

// --- events -----------------------------------------------------------------------------------------------------------

// The filter keys each event reads (§5.1); a key no event reads is refused at hod.on (a typo would match everything)
// host characters (bh_character.h, after the events)
static bool char_filter_match(Mod& m, uint64_t h, const char* name);
static int char_get_field(lua_State* L, uint64_t h, const char* name, size_t n);
static int char_field_get(Mod& m, uint64_t h, const char* name, size_t n, double* v, int* ty);   // (WASM get_num)
static bool char_field_known(Mod& m, const char* name, size_t n);
static int api_state(lua_State* L);
static int api_set_state(lua_State* L);
static int api_hurt_rule(lua_State* L);
static int api_character(lua_State* L);
static int api_grounded(lua_State* L);
static int api_native_off(lua_State* L);
static int api_play_motion(lua_State* L);
static int api_mute_native_voice(lua_State* L);
static int api_motion_map(lua_State* L);
static int api_facing(lua_State* L);
static int api_reset_attack(lua_State* L);
static int api_mirror(lua_State* L);
static int api_mirrored(lua_State* L);
static int api_stream(lua_State* L);     // (v0.68)
static int api_streamed(lua_State* L);
static int api_is_replay(lua_State* L);
static int api_set(lua_State* L);
// hod.debug.record's hooks (bh_record.h, below): a handler run begins / ends, a field read, the game's answer
static void rec_event(Mod& m, uint8_t ev, const EmitArg* a, int n);
static void rec_event_end(Mod& m);
static void rec_read_top(lua_State* L, uint64_t h, const char* name, size_t n);
static void rec_read(Mod& m, uint64_t h, const char* name, size_t n, int ty, double v);
static bool char_name_ok(const Mod& m, lua_State* L, int idx) {
  if (lua_type(L, idx) != LUA_TSTRING) return false;
  for (int i = 0; i < m.nchars; i++)
    if (!strcmp(m.chars[i].name, lua_tostring(L, idx))) return true;
  return false;
}

static bool filter_key_ok(uint8_t ev, const char* k) {
  switch (ev) {
    case EV_FRAME:
    case EV_TICK:
    case EV_BEFORE_UPDATE:
    case EV_AFTER_UPDATE:
    case EV_EQUIP:
    case EV_ANIM:
    case EV_CHARACTER_SPAWN:
    case EV_STATE_ENTER:
    case EV_STATE_EXIT:
    case EV_LAND:
    case EV_DISPLAY:
    case EV_HURT_REACT:
    case EV_INPUT:
    case EV_ATTACK:
    case EV_MASTERY:
    case EV_SUBWEAPON_COST:
    case EV_DRAW_BODY: return !strcmp(k, "player") || !strcmp(k, "character");   // (character: v0.23 B; draw_body:
    //  its handlers run with the drawn player's handle, player_match)
    case EV_HURT: return !strcmp(k, "character");   // (the target's character)
    case EV_SPAWN:
    case EV_REMOVE:
    case EV_DEATH: return !strcmp(k, "kind");
    case EV_CAST:
    case EV_CAST_PRELOAD:
    case EV_CAST_FIRE: return !strcmp(k, "kind") || !strcmp(k, "index");
    case EV_ITEM_USE: return !strcmp(k, "kind") || !strcmp(k, "index") || !strcmp(k, "player") || !strcmp(k, "how");
    case EV_PICKUP: return !strcmp(k, "kind") || !strcmp(k, "index") || !strcmp(k, "player");
    case EV_MENU: return !strcmp(k, "screen");
    case EV_NET: return !strcmp(k, "net");
    case EV_THINK:
    case EV_DYING: return !strcmp(k, "enemy");
    case EV_SHOT_THINK: return !strcmp(k, "shot");
    default: return false;
  }
}

// cast / cast_preload kinds: the game's spawn kinds (8244CA98 r5; research 2026-11-29). Names only where the item
// type is known; the others are numbers (hod.cast_kinds has the named ones)
static const struct {
  const char* name;
  int kind;
} kCastKindNames[] = {{"weapon", 1}, {"subweapon", 2}, {"soul", 3}, {"dark_magic", 4}, {"spell", 5}, {"glyph", 6},
                       {"spirit", 7}, {"beast", 8}, {"weapon_skill", 9}, {"martial_art", 10}, {"union", 11}};   // (A4)
static const int kCastKindMax = 11;
// A cast kind from a Lua value (an integer 1..11 or a name): 0 when it is neither
static int cast_kind_of(lua_State* L, int idx) {
  if (lua_type(L, idx) == LUA_TSTRING) {
    for (const auto& k : kCastKindNames)
      if (!strcmp(lua_tostring(L, idx), k.name)) return k.kind;
    return 0;
  }
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  return isint && v >= 1 && v <= kCastKindMax ? (int)v : 0;
}
// item types (item_use / pickup's kind, ITEM_EVENTS_RE.md §5.1: the id decoder's types at 0x821D4878, names as in
// ITEM_SLOTS_SPEC.md; hod.item_kinds has them). Not the cast kinds: many item types have none
static const struct {
  const char* name;
  int kind;
} kItemKindNames[] = {{"money", 1},  {"hearts", 2},  {"weapon", 3},  {"armor", 4},       {"subweapon", 5},
                      {"soul", 6},   {"darkmagic", 7}, {"spell", 8}, {"glyph", 9},       {"spirit", 10},
                      {"beast", 11}, {"martial", 12}, {"consumable", 13}, {"special", 14}};
static const int kItemKindMax = 15;   // (the decoder's 16 bounds: types 0..15)
// An item type from a Lua value (an integer 1..15 or a name): 0 when it is neither
static int item_kind_of(lua_State* L, int idx) {
  if (lua_type(L, idx) == LUA_TSTRING) {
    for (const auto& k : kItemKindNames)
      if (!strcmp(lua_tostring(L, idx), k.name)) return k.kind;
    return 0;
  }
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  return isint && v >= 1 && v <= kItemKindMax ? (int)v : 0;
}
// item_use's how (its 4th argument: an EmitArg::STR, the kEmitStrings index; WASM gets that index, 1 or 2)
enum ItemHow : int32_t { HOW_NONE = 0, HOW_BUTTON = 1, HOW_PICKUP = 2 };
static int item_how_of(lua_State* L, int idx) {
  if (lua_type(L, idx) != LUA_TSTRING) return HOW_NONE;
  if (!strcmp(lua_tostring(L, idx), "button")) return HOW_BUTTON;
  if (!strcmp(lua_tostring(L, idx), "pickup")) return HOW_PICKUP;
  return HOW_NONE;
}

// cast answers (a handler's string result, or its declared miss)
enum CastAnswer : uint8_t { CAST_NATIVE = 0, CAST_HANDLED = 1, CAST_REFUSE = 2 };
static const char* const kCastAnswers[] = {"native", "handled", "refuse", nullptr};
static int cast_answer_of(lua_State* L, int idx) {
  if (lua_type(L, idx) != LUA_TSTRING) return -1;
  for (int i = 0; kCastAnswers[i]; i++)
    if (!strcmp(lua_tostring(L, idx), kCastAnswers[i])) return i;
  return -1;
}
// menu screens (the menu event's first argument and its filter): Character Select, the equipment screen, and the
// other screens that draw the menu footer by their caller until a game run names them (research 2026-11-29); "martial":
// the Martial Arts page, after its update 823ED2E0 (DSS G7; features.h behaviour_martial_page); "select-confirm": once
// when a character is confirmed on Character Select (the game's select voice 823DC320; features.h
// behaviour_select_voice), with that character's number
enum MenuScreen : uint8_t { MS_SELECT = 0, MS_EQUIP, MS_823E6340, MS_823F4090, MS_82434480, MS_8243A600, MS_MARTIAL,
                            MS_SELECT_CONFIRM, MS_COUNT };
static const char* const kMenuScreens[MS_COUNT] = {"select", "equip", "menu-823E6340", "menu-823F4090",
                                                   "menu-82434480", "menu-8243A600", "martial", "select-confirm"};
static int menu_screen_of(const char* s) {
  for (int i = 0; i < MS_COUNT; i++)
    if (!strcmp(s, kMenuScreens[i])) return i;
  return -1;
}

static uint8_t event_of(const char* name) {
  for (int i = 1; i < EV_COUNT; i++)
    if (!strcmp(kEventNames[i], name)) return (uint8_t)i;
  return EV_NONE;
}

static const char* const kKindNames[K_MAX] = {"-",     "player", "enemy", "actor", "shot",   "strike", "hurtbox", "modifier",
                                              "rule",  "claim",  "timer", "sound", "hazard", "result", "data",
#ifdef HOD_FORK_HOST
                                              "item value", "character value", "text",
#endif
};
#ifdef HOD_FORK_HOST
#include "bh_values_api.h"   // (script values: hod.item, hod.character; the calls' api 2 arguments)
#include "bh_values_events.h"   // (an api 2 mod's events, their filters and whose a handler is)
#endif

static void events_recompute_mask(LuaMod* lm) {
  uint64_t m = 0;
  for (int i = 0; i < lm->nhandlers; i++) m |= 1ull << lm->handlers[i].event;
  lm->event_mask = m;
  heard_changed(lm->mod);
}

// hod.on(event, fn [, {order = n, filter = {...}}]): at load or during stage_start only; at most 64 per mod in the older
// proxy
static int api_on(lua_State* L) {
  LuaMod* lm = lm_of(L);
  // phase 1: arguments (raising is allowed here)
  bool via_net = lm->net_reg;   // (hod.net.on's own call: bh_net.h)
  lm->net_reg = false;
  const char* name = luaL_checkstring(L, 1);
  luaL_checktype(L, 2, LUA_TFUNCTION);
  if (!lm->load.loading && !lm->reg_open) return luaL_error(L, "hod.on: only while the mod loads or in stage_start");
  if (!strncmp(name, "net:", 4) && !(via_net && !strcmp(name, "net:")))
    return luaL_error(L, "hod.on('%s'): use hod.net.on(name, fn)", name);
  if ((!strcmp(name, "state_enter") || !strcmp(name, "state_exit")) && !lm->mod->nchars)
    return luaL_error(L, "hod.on('%s'): state hooks are in this engine build for a mod's host characters only", name);
  if (!strcmp(name, "hurt_react") && !lm->mod->nchars)   // (spec v0.44: TryHurt's setState word, bh_character.h)
    return luaL_error(L, "hod.on('hurt_react'): this event is for a mod's host characters only");
  uint8_t ev = event_of(name);
  if (ev == EV_NONE) return luaL_error(L, "hod.on: unknown event '%s'", name);
#ifndef HOD_FORK_HOST
  if (ev >= EV_ROOM_CHANGED && ev <= EV_SWITCHED)   // (OpenHoD's level and grab events: no hook raises them in the proxy)
    return luaL_error(L, "hod.on('%s'): an event of OpenHoD only", name);
#endif
  if ((ev == EV_THINK || ev == EV_DYING) && !enemy_mod_has_any(lm->mod->index))
    return luaL_error(L, "hod.on('%s'): this mod declares no enemies (behaviour.txt enemy lines)", name);
  if (ev == EV_SHOT_THINK && !enemy_mod_has_any(lm->mod->index, true))
    return luaL_error(L, "hod.on('shot_think'): this mod declares no shots (behaviour.txt shot lines)");
  if (ev == EV_DRAW_BODY && !lm->load.loading)   // (its draw hooks are installed at boot only for mods that use it)
    return luaL_error(L, "hod.on('draw_body'): only while the mod loads");
#ifdef HOD_FORK_HOST
  const bhfork::Owners* who = nullptr;
  if (lua_api2(L) && !via_net) who = api2_on_options(L, ev, name);
#endif
  lua_Integer order = 0;
  int miss = CAST_NATIVE, result = CAST_NATIVE;
  bool item_ev = ev == EV_ITEM_USE || ev == EV_PICKUP;   // (result= and miss=: ITEM_EVENTS_RE.md §5.4)
  int32_t fkind = -1, findex = -1;
  bool has_filter = false;
  if (!lua_isnoneornil(L, 3)) {
    luaL_checktype(L, 3, LUA_TTABLE);
    lua_pushnil(L);
    while (lua_next(L, 3)) {   // (only known option names: a typo is an error, not a silent default)
      if (lua_type(L, -2) != LUA_TSTRING) return luaL_error(L, "hod.on: option names are strings");
      const char* k = lua_tostring(L, -2);
      if (strcmp(k, "order") && strcmp(k, "filter") && (strcmp(k, "miss") || (ev != EV_CAST && !item_ev)) &&
          (strcmp(k, "result") || !item_ev))
        return luaL_error(L, "hod.on: unknown option '%s'", k);
      lua_pop(L, 1);
    }
    if (lua_getfield(L, 3, "order") != LUA_TNIL) {
      int isint = 0;
      order = lua_tointegerx(L, -1, &isint);
      if (!isint || order < -1000000 || order > 1000000)
        return luaL_error(L, "hod.on: order must be an integer from -1000000 to 1000000");
    }
    lua_pop(L, 1);
    if (lua_getfield(L, 3, "result") != LUA_TNIL && (result = cast_answer_of(L, -1)) < 0)
      return luaL_error(L, "hod.on('%s'): result must be \"native\", \"handled\" or \"refuse\"", name);
    lua_pop(L, 1);
    miss = result;   // (miss defaults to result: an item event's handler that can't run gives what it declared)
    if (lua_getfield(L, 3, "miss") != LUA_TNIL && (miss = cast_answer_of(L, -1)) < 0)
      return luaL_error(L, "hod.on('%s'): miss must be \"native\", \"handled\" or \"refuse\"", name);
    if (miss != CAST_NATIVE && !lm->load.loading)
      return luaL_error(L, "hod.on('%s'): miss= (or result=) only while the mod loads", name);
    lua_pop(L, 1);
    if (lua_getfield(L, 3, "filter") != LUA_TNIL) {
      if (!lua_istable(L, -1)) return luaL_error(L, "hod.on: filter must be a table");
      int fi = lua_gettop(L);
      lua_pushnil(L);
      while (lua_next(L, fi)) {
        if (lua_type(L, -2) != LUA_TSTRING || !filter_key_ok(ev, lua_tostring(L, -2)))
          return luaL_error(L, "hod.on('%s'): filter key '%s' is not one this event reads", name,
                            lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
        if (!strcmp(lua_tostring(L, -2), "kind") && (ev == EV_SPAWN || ev == EV_REMOVE || ev == EV_DEATH) &&
            (lua_type(L, -1) != LUA_TSTRING || obj_kind_of_name(lua_tostring(L, -1)) == K_NONE))
          return luaL_error(L, "hod.on('%s'): filter kind must be \"player\", \"enemy\", \"actor\" or \"shot\"", name);
        if (!strcmp(lua_tostring(L, -2), "character") && !char_name_ok(*lm->mod, L, -1))
          return luaL_error(L, "hod.on('%s'): filter character must be the local name of one of this mod's host "
                            "characters", name);
        if (!strcmp(lua_tostring(L, -2), "player") &&   // (a player handle, or true: every player's own frame/tick)
            !(lua_type(L, -1) == LUA_TBOOLEAN && lua_toboolean(L, -1)) && !lm_to_handle(L, -1, K_PLAYER))
          return luaL_error(L, "hod.on('%s'): filter player must be a player handle or true", name);
        if (!strcmp(lua_tostring(L, -2), "kind") && (ev == EV_CAST || ev == EV_CAST_PRELOAD || ev == EV_CAST_FIRE) &&
            !(fkind = cast_kind_of(L, -1)))
          return luaL_error(L, "hod.on('%s'): filter kind must be 1..11 or a name in hod.cast_kinds", name);
        if (!strcmp(lua_tostring(L, -2), "kind") && item_ev && !(fkind = item_kind_of(L, -1)))
          return luaL_error(L, "hod.on('%s'): filter kind must be 1..15 or a name in hod.item_kinds", name);
        if (!strcmp(lua_tostring(L, -2), "how") && !item_how_of(L, -1))
          return luaL_error(L, "hod.on('item_use'): filter how must be \"button\" or \"pickup\"");
        if (!strcmp(lua_tostring(L, -2), "index")) {
          int isint = 0;
          lua_Integer v = lua_tointegerx(L, -1, &isint);
          if (!isint || v < 0 || v > 0x7FFFFFFF) return luaL_error(L, "hod.on('%s'): filter index must be an integer >= 0", name);
          findex = (int32_t)v;
        }
        if (!strcmp(lua_tostring(L, -2), "screen") &&
            (lua_type(L, -1) != LUA_TSTRING || menu_screen_of(lua_tostring(L, -1)) < 0))
          return luaL_error(L, "hod.on('menu'): unknown screen in the filter");
        if (!strcmp(lua_tostring(L, -2), "enemy") &&   // (one of this mod's own enemies: behaviour.txt's enemy lines)
            (lua_type(L, -1) != LUA_TSTRING || (findex = enemy_decl_of_id(lm->mod->index, lua_tostring(L, -1))) < 0))
          return luaL_error(L, "hod.on('%s'): filter enemy must be the id of one of this mod's enemy lines", name);
        if (!strcmp(lua_tostring(L, -2), "shot") &&   // (one of this mod's own shots: behaviour.txt's shot lines)
            (lua_type(L, -1) != LUA_TSTRING || (findex = enemy_decl_of_id(lm->mod->index, lua_tostring(L, -1), true)) < 0))
          return luaL_error(L, "hod.on('shot_think'): filter shot must be the id of one of this mod's shot lines");
        lua_pop(L, 1);
      }
      has_filter = true;
    } else {
      lua_pop(L, 1);
    }
  }
  if (lm->nhandlers >= kMaxHandlers || lm->mod->nhandlers >= kMaxHandlers)
    return luaL_error(L, "hod.on: more than %d handlers", kMaxHandlers);
  if (!array_room(lm->handlers, lm->handlers_cap, lm->nhandlers + 1) ||
      (miss != CAST_NATIVE && !lm->cast_misses.at((size_t)lm->ncast_misses)))
    return luaL_error(L, "hod.on: no memory for the handler");
  int filter_ref = has_filter ? luaL_ref(L, LUA_REGISTRYINDEX) : LUA_NOREF;   // (pops the filter; may raise: phase 1)
  lua_pushvalue(L, 2);
  int fn_ref = luaL_ref(L, LUA_REGISTRYINDEX);
  // phase 2: the registration (plain C)
  bh_engine_enter(L);
  int at = lm->nhandlers;
  while (at > 0 && lm->handlers[at - 1].order > (int32_t)order) at--;   // (stable: equal orders keep their seq order)
  memmove(&lm->handlers[at + 1], &lm->handlers[at], sizeof(LuaHandler) * (size_t)(lm->nhandlers - at));
  lm->handlers[at] = {ev,     !lm->load.loading, (int32_t)order, lm->mod->reg_seq++, fn_ref,
                      filter_ref, (uint8_t)miss,  fkind,          findex,             (uint8_t)result};
#ifdef HOD_FORK_HOST
  lm->handlers[at].who = who;
#endif
  lm->nhandlers++;
  lm->mod->nhandlers++;
  lm->event_mask |= 1ull << ev;
  heard_changed(lm->mod);
  if (miss != CAST_NATIVE) {   // (at load only, one thread: the entry is complete before the count publishes it)
    LONG k = lm->ncast_misses;
    lm->cast_misses[k] = {(int32_t)order, lm->handlers[at].seq, fkind, findex, (uint8_t)miss, ev};
#ifdef HOD_FORK_HOST
    lm->cast_misses[k].who = who;
#endif
    InterlockedExchange(&lm->ncast_misses, k + 1);
  }
  bh_engine_leave(L);
  return 0;
}

// An event argument the engine pushes outside a protected call (the unprotected-raise rule: no strings or tables)
// (EmitArg: bh_deferred.h, which queues them)
// (a text or table, EmitArg::VAL, is nil here: the handler's protected call makes it, nv_args_fill)
static void nv_args_fill(lua_State* L, const EmitArg* a, int n);   // (bh_netval.h)
static void emit_push(lua_State* L, const EmitArg& a) {
  switch (a.t) {
    case EmitArg::INT: lua_pushinteger(L, a.i); break;
    case EmitArg::NUM: lua_pushnumber(L, a.d); break;
    case EmitArg::BOOL: lua_pushboolean(L, a.b); break;
    case EmitArg::HANDLE: lm_push_handle(L, a.h); break;
    case EmitArg::STR:   // (interned at the state's start: a registry read, no allocation)
      if (a.i >= 0 && a.i < (int64_t)(sizeof kEmitStrings / sizeof kEmitStrings[0]))
        lua_rawgetp(L, LUA_REGISTRYINDEX, kEmitStrings[a.i]);
      else
        lua_pushnil(L);
      break;
    case EmitArg::REF: lua_rawgeti(L, LUA_REGISTRYINDEX, (int)a.i); break;   // (a registry read: no allocation)
    default: lua_pushnil(L); break;
  }
}

// match: the event's filter test, called inside the protected call with the handler's filter table on top (it may
// raise: that is the handler's error); without one, a handler that has a filter is skipped (never run unfiltered).
// on_result: the handler's one result on top (not called when the filter skipped it), outside any protected call: it must not raise or allocate (read it
// with lua_type / lua_toboolean / lua_tonumberx / lua_tointegerx only).
// (EmitMatchFn: bh_deferred.h)
typedef void (*EmitResultFn)(lua_State* L, void* ud);
// read: the handler's one result on top, inside the protected call (a blocking event's answer, read with any Lua call:
// a raise there is the handler's error); it runs before the handler's entry ends, so a later stop drops nothing it
// already took (v0.15: what a stopped call returned is not used: read only fields of a plain result)
typedef void (*EmitReadFn)(lua_State* L, void* ud);
struct EmitCtx {
  EmitMatchFn match;
  void* ud;
  EmitReadFn read;
};

// Returns (ran, result): ran is false when the filter skipped the handler. (Returned, not kept in LuaMod: a nested
// emit inside the handler would overwrite a shared flag.)
static int lm_tramp_handler(lua_State* L) {
  LuaMod* lm = lm_of(L);
  int i = lm->call_handler;
  lm->call_handler = -1;
  if (i < 0 || i >= lm->nhandlers) return luaL_error(L, "hod: no handler");
  int fn_ref = lm->handlers[i].fn_ref, filter_ref = lm->handlers[i].filter_ref;   // (copies: the array may shift)
  EmitCtx* cx = (EmitCtx*)lm->emit_ctx;
#ifdef HOD_FORK_HOST
  if (!owners_hear(lm->handlers[i].who, lm->cur_event, (const EmitArg*)lm->emit_args, lm->emit_nargs,
                   lm->mod->index)) {   // (api 2)
    lua_settop(L, 0);
    lua_pushboolean(L, 0);
    lua_pushnil(L);
    return 2;
  }
#endif
  if (filter_ref != LUA_NOREF) {
    bool ok = false;
    if (cx && cx->match) {
      lua_rawgeti(L, LUA_REGISTRYINDEX, filter_ref);
      ok = cx->match(L, cx->ud);
      lua_pop(L, 1);
    }
    if (!ok) {
      lua_settop(L, 0);
      lua_pushboolean(L, 0);
      lua_pushnil(L);
      return 2;
    }
  }
  if (lm->emit_args) nv_args_fill(L, (const EmitArg*)lm->emit_args, lm->emit_nargs);
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) api2_event_args(L, lm->cur_event);
#endif
  lua_rawgeti(L, LUA_REGISTRYINDEX, fn_ref);
  lua_insert(L, 1);
  lua_call(L, lua_gettop(L) - 1, 1);
  if (cx && cx->read) cx->read(L, cx->ud);
  lua_pushboolean(L, 1);
  lua_insert(L, -2);
  return 2;
}

// Releases the registry references of the mod's dead Lua timers (inside a protected call: luaL_unref writes the
// registry); their slots become free
static void lm_timers_release(lua_State* L, TimerSet& ts) {
  for (int i = 0; i < ts.cap && ts.ndead; i++) {
    Timer& t = ts.t[i];
    if (t.kind != TK_LUA || !t.dead) continue;
    if (t.fn_ref != LUA_NOREF) luaL_unref(L, LUA_REGISTRYINDEX, t.fn_ref);
    timer_free(ts, i);
    ts.ndead--;
  }
}

static int lm_tramp_timer_sweep(lua_State* L) {
  lm_timers_release(L, lm_of(L)->mod->timers);
  return 0;
}

// Drops the registrations made in stage_start (after stage_end; inside a protected call: luaL_unref writes the
// registry), and releases the timers the stage clear killed
static int lm_tramp_stage_clear(lua_State* L) {
  LuaMod* lm = lm_of(L);
  lm_timers_release(L, lm->mod->timers);
  int k = 0;
  for (int i = 0; i < lm->nhandlers; i++) {
    LuaHandler h = lm->handlers[i];
    if (!h.stage) {
      lm->handlers[k++] = h;
      continue;
    }
    luaL_unref(L, LUA_REGISTRYINDEX, h.fn_ref);
    if (h.filter_ref != LUA_NOREF) luaL_unref(L, LUA_REGISTRYINDEX, h.filter_ref);
    lm->mod->nhandlers--;
  }
  lm->nhandlers = k;
  events_recompute_mask(lm);
  return 0;
}

// Runs every handler of event ev in order. Returns how many ran to the end. A handler stopped by an error or a
// fatal stop turns the mod off (lm_call); a stop of any kind in stage_start does too (v0.17: a stage with the mod's
// claims but without its handlers would be worse). hod.on is open during stage_start (its own handlers, not other
// events emitted inside them); those registrations last until the end of stage_end, and a new stage_start drops any
// left (a stage that ended without stage_end), whether or not the mod has handlers for either event.
// The mod's stage timers go too (timers made outside the load: bh_timers.h), WASM ones included; a mod without Lua
// gets its stage clear from the event driver (timers_stage_clear).
static void lm_stage_clear(LuaMod* lm) {
  bool any = false;
  for (int i = 0; i < lm->nhandlers && !any; i++) any = lm->handlers[i].stage;
  TimerSet& ts = lm->mod->timers;
  timers_stage_clear(ts);
  if ((!any && !ts.ndead) || lm->mod->off.load()) return;
  lua_pushcfunction(lm->L, lm_tramp_stage_clear);
  if (lm_call(lm, 0, 0, kHandlerBudget, kHandlerCpuMs) != ENTRY_OK) lm_fail_closed(lm, "stage registrations");
}

static int lm_emit_run(LuaMod* lm, uint8_t ev, const EmitArg* args, int nargs, EmitMatchFn match,
                       EmitResultFn on_result, void* ud, int64_t only_seq = -1, EmitReadFn read = nullptr);
// (only_seq: -1 every handler of the event, -2 those with a filter (a queued per-player notification), else that one)

// One handler of the mod (by its registration number): the cross-mod chain's step (bh_events.h). No stage clear here:
// the chain does it once per mod.
static int lm_emit_seq(LuaMod* lm, uint8_t ev, const EmitArg* args, int nargs, uint32_t seq,
                       EmitMatchFn match = nullptr, EmitResultFn on_result = nullptr, void* ud = nullptr,
                       EmitReadFn read = nullptr) {
  if (!lm || ev == EV_NONE || ev >= EV_COUNT || lm->mod->off.load()) return 0;
  return lm_emit_run(lm, ev, args, nargs, match, on_result, ud, (int64_t)seq, read);
}

static int lm_emit(LuaMod* lm, uint8_t ev, const EmitArg* args, int nargs, EmitMatchFn match, EmitResultFn on_result,
                   void* ud) {
  if (!lm || ev == EV_NONE || ev >= EV_COUNT || lm->mod->off.load()) return 0;
  if (ev == EV_STAGE_START) lm_stage_clear(lm);
  int ran = lm_emit_run(lm, ev, args, nargs, match, on_result, ud);
  if (ev == EV_STAGE_END) lm_stage_clear(lm);
  return ran;
}

// lm_emit_run's next handler of ev at index from or later: one that only_seq asks for and that was there when the run
// began (its number below end); -1: none
static int lm_emit_next(const LuaMod* lm, uint8_t ev, int64_t only_seq, uint32_t end, int from) {
  for (int i = from; i < lm->nhandlers; i++) {
    const LuaHandler& h = lm->handlers[i];
    if (h.event == ev && (int32_t)(h.seq - end) < 0 &&
        (only_seq == -1 || h.seq == (uint32_t)only_seq || (only_seq == -2 && h.filter_ref != LUA_NOREF)))
      return i;
  }
  return -1;
}
static int lm_emit_run(LuaMod* lm, uint8_t ev, const EmitArg* args, int nargs, EmitMatchFn match,
                       EmitResultFn on_result, void* ud, int64_t only_seq, EmitReadFn read) {
  lm->emit_failed = false;
  if (!(lm->event_mask & (1ull << ev)) || lm->mod->off.load()) return 0;
  lua_State* L = lm->L;
  const uint32_t end = lm->mod->reg_seq;   // (this event's handlers now: registrations during the run wait for the next)
  int i = lm_emit_next(lm, ev, only_seq, end, 0);
  const bool any = i >= 0;
  EmitCtx cx = {match, ud, read};
  uint8_t prev_event = lm->cur_event;
  void* prev_ctx = lm->emit_ctx;   // (a handler may emit again: nested entries)
  const void* prev_args = lm->emit_args;
  int prev_nargs = lm->emit_nargs;
  bool prev_open = lm->reg_open;
  int ran = 0;
  bool failed = false;
  if (any) rec_event(*lm->mod, ev, args, nargs);   // (hod.debug.record: bh_record.h)
  while (i >= 0 && !lm->mod->off.load()) {
    const int32_t order = lm->handlers[i].order;
    const uint32_t seq = lm->handlers[i].seq;
    lua_pushcfunction(L, lm_tramp_handler);   // (a light C function: no allocation, the unprotected-raise rule)
    for (int a = 0; a < nargs; a++) emit_push(L, args[a]);
    lm->call_handler = i;
    lm->cur_event = ev;
    lm->emit_ctx = &cx;
    lm->emit_args = args;
    lm->emit_nargs = nargs;
    lm->reg_open = ev == EV_STAGE_START;
    bool st = ev == EV_STAGE_START;   // (stage_start gets the load budgets: a stop there is fatal, v0.17)
    EntryResult r = lm_call(lm, nargs, 2, st ? kLoadBudget : kHandlerBudget, st ? kLoadCpuMs : kHandlerCpuMs);
    lm->cur_event = prev_event;
    lm->emit_ctx = prev_ctx;
    lm->emit_args = prev_args;
    lm->emit_nargs = prev_nargs;
    lm->reg_open = prev_open;
    lm->call_handler = -1;
    if (r == ENTRY_OK) {
      if (lua_toboolean(L, -2)) {
        ran++;
        if (on_result) on_result(L, ud);
      }
      lua_pop(L, 2);
    } else {
      failed = true;
      if (ev == EV_STAGE_START && r != ENTRY_DECLARED) lm_fail_closed(lm, "a stage_start handler was stopped");
    }
    int from = i + 1;   // (a registration in it may have shifted the list: the next is the first behind it in (order, seq))
    if (i >= lm->nhandlers || lm->handlers[i].seq != seq)
      for (from = 0; from < lm->nhandlers && (lm->handlers[from].order < order ||
                     (lm->handlers[from].order == order && (int32_t)(lm->handlers[from].seq - seq) <= 0)); from++) {}
    i = lm_emit_next(lm, ev, only_seq, end, from);
  }
  if (any) rec_event_end(*lm->mod);
  lm->emit_failed = failed;   // (after the loop: a nested emit inside a handler set it for its own run)
  return ran;
}

// The per-player frame/tick's filter test (inside the handler's protected call, the filter table on top): its
// player is true (every player) or this player's handle. ud: the player's handle (uint64_t*).
static bool player_filter(lua_State* L, uint64_t h) {
  bool any = false, ok = true;
  if (lua_getfield(L, -1, "player") != LUA_TNIL)
    any = true, ok = (lua_type(L, -1) == LUA_TBOOLEAN && lua_toboolean(L, -1)) || (h && lm_to_handle(L, -1, K_PLAYER) == h);
  lua_pop(L, 1);
  if (lua_getfield(L, -1, "character") == LUA_TSTRING)   // (v0.23 B: the mod's character of that name)
    any = true, ok = ok && h && char_filter_match(*lm_of(L)->mod, h, lua_tostring(L, -1));
  lua_pop(L, 1);
  return any && ok;
}
static bool player_match(lua_State* L, void* ud) { return player_filter(L, *(const uint64_t*)ud); }

// think's filter test: {enemy = id} names the thinking enemy's declaration. ud: its EnemyDecl.
static bool enemy_match(lua_State* L, void* ud) {
  const EnemyDecl* d = (const EnemyDecl*)ud;
  lua_getfield(L, -1, "enemy");
  bool ok = lua_type(L, -1) == LUA_TSTRING && !strcmp(lua_tostring(L, -1), d->id);
  lua_pop(L, 1);
  return ok;
}

// shot_think's filter test: {shot = id} names the thinking shot's declaration. ud: its EnemyDecl.
static bool shot_match(lua_State* L, void* ud) {
  const EnemyDecl* d = (const EnemyDecl*)ud;
  lua_getfield(L, -1, "shot");
  bool ok = lua_type(L, -1) == LUA_TSTRING && !strcmp(lua_tostring(L, -1), d->id);
  lua_pop(L, 1);
  return ok;
}

// The object events' filter test (spawn, remove, death; inside the handler's protected call, the filter table on
// top): its kind is the object's. ud: the object's Kind (a uint8_t*).
static bool kind_match(lua_State* L, void* ud) {
  Kind k = (Kind)*(const uint8_t*)ud;
  lua_getfield(L, -1, "kind");
  bool ok = lua_type(L, -1) == LUA_TSTRING && obj_kind_of_name(lua_tostring(L, -1)) == k;
  lua_pop(L, 1);
  return ok;
}

// cast / cast_preload's filter test (the filter table on top): each key given must equal the cast's. ud: int32_t[2]
// {kind, index}
static bool cast_match(lua_State* L, void* ud) {
  const int32_t* c = (const int32_t*)ud;
  lua_getfield(L, -1, "kind");
  bool ok = lua_isnil(L, -1) || cast_kind_of(L, -1) == c[0];
  lua_pop(L, 1);
  if (!ok) return false;
  lua_getfield(L, -1, "index");
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, -1, &isint);
  ok = lua_isnil(L, -1) || (isint && v == c[1]);
  lua_pop(L, 1);
  return ok;
}

// item_use / pickup's filter test (the filter table on top): each key given must equal the event's. ud: the event's
// state, whose first fields are an ItemKey
struct ItemKey {
  int32_t kind, index;
  uint64_t player;
  int32_t how;   // ItemHow (pickup: HOW_NONE)
};
static bool item_match(lua_State* L, void* ud) {
  const ItemKey* c = (const ItemKey*)ud;
  lua_getfield(L, -1, "kind");
  bool ok = lua_isnil(L, -1) || item_kind_of(L, -1) == c->kind;
  lua_pop(L, 1);
  if (!ok) return false;
  lua_getfield(L, -1, "index");
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, -1, &isint);
  ok = lua_isnil(L, -1) || (isint && v == c->index);
  lua_pop(L, 1);
  if (!ok) return false;
  lua_getfield(L, -1, "player");
  ok = lua_isnil(L, -1) || (lua_type(L, -1) == LUA_TBOOLEAN && lua_toboolean(L, -1)) ||
       (c->player && lm_to_handle(L, -1, K_PLAYER) == c->player);
  lua_pop(L, 1);
  if (!ok) return false;
  lua_getfield(L, -1, "how");
  ok = lua_isnil(L, -1) || item_how_of(L, -1) == c->how;
  lua_pop(L, 1);
  return ok;
}

// menu's filter test: its screen is this one. ud: the screen (a uint8_t*, MenuScreen)
static bool menu_match(lua_State* L, void* ud) {
  lua_getfield(L, -1, "screen");
  bool ok = lua_type(L, -1) == LUA_TSTRING && menu_screen_of(lua_tostring(L, -1)) == *(const uint8_t*)ud;
  lua_pop(L, 1);
  return ok;
}

// --- element and status bits (the attack descriptor's +4 / incoming damage's r7; research 2026-11-29) -------------------
static const struct {
  const char* name;
  uint32_t bit;
} kElementBits[] = {{"slash", 0x20},     {"strike", 0x40},  {"pierce", 0x80}, {"fire", 0x100},
                    {"ice", 0x200},      {"lightning", 0x400}, {"holy", 0x800}, {"dark", 0x1000},
                    {"curse", 0x2000},   {"poison", 0x4000}, {"stone", 0x8000}};
static const uint32_t kElementMask = 0x1FE0, kStatusMask = 0xE000;

// The bits named by the value at idx: an integer mask, or a table of names ({"fire", "holy"}); unknown names and
// other values give 0. Inside a protected call (a blocking event's reader).
static uint32_t bits_of(lua_State* L, int idx) {
  idx = lua_absindex(L, idx);
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (isint) return (uint32_t)v & (kElementMask | kStatusMask);
  if (lua_type(L, idx) != LUA_TTABLE) return 0;
  uint32_t bits = 0;
  lua_Integer n = (lua_Integer)lua_rawlen(L, idx);
  for (lua_Integer i = 1; i <= n && i <= 32; i++) {
    if (lua_rawgeti(L, idx, i) == LUA_TSTRING)
      for (const auto& e : kElementBits)
        if (!strcmp(lua_tostring(L, -1), e.name)) bits |= e.bit;
    lua_pop(L, 1);
  }
  return bits;
}

// An option's element / status bits, checked (the value at idx; nil gives 0): bits, or a list of names, of mask's kinds
// only. Anything else raises: a mistyped name gave 0, which a damage rule's `when` reads as "any hit"
// (B-bh-element-name-typo). where: the call and its key, for the error
static uint32_t bits_arg(lua_State* L, int idx, uint32_t mask, const char* where) {
  static const char* const kBad = "%s must be hod.elements bits of the right kind, or a list of names such as {\"fire\"}";
  idx = lua_absindex(L, idx);
  if (lua_isnil(L, idx)) return 0;
  int isint = 0;
  const lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (isint) {
    if (v & ~(lua_Integer)mask) luaL_error(L, kBad, where);
    return (uint32_t)v;
  }
  if (lua_type(L, idx) != LUA_TTABLE) luaL_error(L, kBad, where);
  const lua_Integer n = (lua_Integer)lua_rawlen(L, idx);
  if (n > 32) luaL_error(L, "%s: more than 32 names", where);
  uint32_t bits = 0;
  for (lua_Integer i = 1; i <= n; i++) {
    uint32_t bit = 0;
    const bool str = lua_rawgeti(L, idx, i) == LUA_TSTRING;
    if (str)
      for (const auto& e : kElementBits)
        if (!strcmp(lua_tostring(L, -1), e.name)) bit = e.bit & mask;
    if (!bit) luaL_error(L, "%s: %s isn't one of its names", where, str ? lua_tostring(L, -1) : luaL_typename(L, -1));
    bits |= bit;
    lua_pop(L, 1);
  }
  if (!n) {   // ({fire = true}: keys instead of a list)
    lua_pushnil(L);
    if (lua_next(L, idx)) luaL_error(L, kBad, where);
  }
  return bits;
}

// mp_gain's source codes (hod.mp_sources): which game call gave the MP (its return address). 2 is the curse status's
// MP drain (8244E138: the status loop's r30 == 1, vt+328 the status query, a negative amount); it was named "regen"
// until K7 C4 prep, but natural regeneration never passes 8244E3C8 (its four exe callers: hit, curse, item, hearts):
// a regeneration change is the stat "mp_regen"
enum MpSource : uint8_t { MPS_OTHER = 0, MPS_HIT, MPS_CURSE, MPS_ITEM, MPS_HEARTS };

#include "bh_rules_api.h"
#include "bh_game_api.h"
#include "bh_draw_api.h"
#include "bh_bytes.h"
#include "bh_sound.h"
#include "bh_netval.h"   // (what a mod sends to the other PCs, of any size)
#include "bh_net.h"
#include "bh_strike.h"
#include "bh_fill.h"   // (v0.72 hod.enemy_fill: an enemy's flat-colour silhouette, draw-only)
#include "bh_hurtbox.h"   // (hod.hurtbox: player hurt boxes, spec v0.48)
#include "bh_history.h"   // (DSS G6: hod.body_history)
#include "bh_menutext.h"   // (DSS G7: hod.menu_text, the Martial Arts rows)
#include "bh_menuitems.h"   // (DSS: hod.item_text, hod.menu_footer; v0.33 hod.item_name; v0.38 hod.menu_value)
#include "bh_menudraw.h"   // (v0.42 hod.menu_draw, part 1: Character Select)
#include "bh_skill_api.h"   // (Familiars G6-G8: status, cast_skill, soul_orb, exists)
#include "bh_character_api.h"   // (host characters, v0.23: the load steps and the Lua calls)
#include "bh_texture.h"   // (assets.textures: hod.texture, draw_quads source = {texture}; v0.52)
#include "bh_menupal.h"   // (hod.menu_palette: a host body's palette row in the menus, per costume)
#include "bh_weaponclip.h"   // (DSS: hod.weapon_clip)
#include "bh_anchor.h"   // (DSS: hod.anchor)
#include "bh_inputsup.h"   // (DSS: hod.input.suppress)
#include "bh_solid.h"   // (Dana's request 1: hod.solid_box, hod.solid_clear, hod.cell)
#include "bh_debugview.h"   // (the debug view: hod.key, hod.collision_boxes, hod.cells, hod.cell_runs, hod.cell_mask)
#include "bh_debugdraw.h"   // (debug mode's draws: hod.debug.box, line, point, text, watch)
#include "bh_overlay.h"     // (hod.overlay: draws on the proxy's own overlay layer, ovl_list.h)
#include "bh_trace.h"   // (hod.trace: fields of a player each update into the log)
#include "bh_record.h"   // (hod.debug.record: events, arguments and reads of a player into the log)
#include "bh_debugx.h"   // (hod.debug.fields, hooks, stats, mark / measure, net: follow-up B part 7)

// --- the other Lua calls ----------------------------------------------------------------------------------------------

static int api_log(lua_State* L) {
  static const char* const kLevels[] = {"debug", "info", "warn", "error", nullptr};
  int level = luaL_checkoption(L, 1, nullptr, kLevels);   // phase 1
  if (level == 0 && !lm_of(L)->mod->debug) return 0;   // ("debug" lines only in debug mode, v0.20 B)
  return lm_log_values(L, 2, kLevels[level]);
}

static int api_rand(lua_State* L) {
  lua_pushnumber(L, mod_rand(*lm_of(L)->mod));
  return 1;
}

static int api_rand_int(lua_State* L) {
  lua_Integer a = luaL_checkinteger(L, 1), b = luaL_checkinteger(L, 2);
  if (a > b) return luaL_error(L, "hod.rand_int: a > b");
  if ((lua_Unsigned)b - (lua_Unsigned)a >= (1ull << 53)) return luaL_error(L, "hod.rand_int: range over 2^53");
  lua_pushinteger(L, mod_rand_int(*lm_of(L)->mod, a, b));
  return 1;
}

static int api_lerp(lua_State* L) {
  lua_Number a = luaL_checknumber(L, 1), b = luaL_checknumber(L, 2), t = luaL_checknumber(L, 3);
  lua_pushnumber(L, a + (b - a) * t);
  return 1;
}

static int api_clamp(lua_State* L) {
  lua_Number x = luaL_checknumber(L, 1), lo = luaL_checknumber(L, 2), hi = luaL_checknumber(L, 3);
  if (!(lo <= hi)) return luaL_error(L, "hod.clamp: lo > hi");
  lua_pushnumber(L, x < lo ? lo : x > hi ? hi : x);
  return 1;
}

static int api_dist(lua_State* L) {
  lua_Number x1 = luaL_checknumber(L, 1), y1 = luaL_checknumber(L, 2), x2 = luaL_checknumber(L, 3),
             y2 = luaL_checknumber(L, 4);
  lua_pushnumber(L, std::hypot(x2 - x1, y2 - y1));
  return 1;
}

// Whether an action called now for object h (0: none named) would be deferred (v0.6 C, v0.7 E, v0.8): immediate only
// inside a player's own update (its handlers and its drain), for that player or no object; everything else (global
// handlers, other players' objects, menus, object events, timers) is deferred to the owner's drain.
static bool api_is_deferred(uint64_t h) {
  ThreadState* t = ts();
  if (!t->in_owner_update || t->owner_scope < 0 || t->scope_source != 1) return true;
  if (!h) return false;
  HandleSlot hs;
  return !(handle_get(g_handles, h, K_PLAYER, &hs) && hs.owner == t->owner_scope);
}

// hod.deferred([h]) -> bool
static int api_deferred(lua_State* L) {
  uint64_t h = lua_isnoneornil(L, 1) ? 0 : lm_to_handle(L, 1, K_NONE);
  lua_pushboolean(L, (lua_isnoneornil(L, 1) || h) ? api_is_deferred(h) : 1);
  return 1;
}

// --- hod.data: read-only lazy views (spec §5.10, v0.7 E) ---------------------------------------------------------------
// hod.data(name) returns the file's top value: a container as a view (a full userdata of the locked metatable
// "hod.data"), anything else as its Lua value (null is nil). A view reads the parsed JSON on each index: v.key,
// v[1] (arrays from 1), #v (an array's length; 0 for an object), pairs(v) (arrays in order, objects in key order),
// v1 == v2 (the same node). Writes raise. No metamethod runs script code; nothing is copied into the Lua heap but
// what a read returns (strings, and a new view per container read). The data outlives the Lua state (freed after it).

static const char* const kDataMt = "hod.data";
struct DView {
  const DataSet* ds;
  uint32_t node;
};

// Phase 1 for engine functions that take data (v0.17 "engine data views in arguments"): the view at idx, or null
static DView* lm_to_dview(lua_State* L, int idx) { return (DView*)luaL_testudata(L, idx, kDataMt); }

// Pushes node x's value. Charged like the WASM reads (v0.21 C: 8 per node, 1/16 per string byte) before anything is
// made, on top of what the allocator charges for the bytes (a spent budget raises here: a protected Lua C function)
static void dv_push(lua_State* L, const DataSet* ds, uint32_t x) {
  const DNode& n = ds->nodes[x];
  uint32_t slen = 0;
  if (dn_type(n) == DT_STR) ds_str(ds, n.u.a, &slen);
  lm_charge(L, (size_t)kDataNodeCost + slen / 16);
  switch (dn_type(n)) {
    case DT_NULL: lua_pushnil(L); break;
    case DT_FALSE: lua_pushboolean(L, 0); break;
    case DT_TRUE: lua_pushboolean(L, 1); break;
    case DT_INT: lua_pushinteger(L, (lua_Integer)n.i); break;
    case DT_NUM: lua_pushnumber(L, n.num); break;
    case DT_STR: {
      uint32_t len;
      const char* s = ds_str(ds, n.u.a, &len);
      lua_pushlstring(L, s, len);
      break;
    }
    default: {
      DView* v = (DView*)lua_newuserdatauv(L, sizeof(DView), 0);
      v->ds = ds;
      v->node = x;
      luaL_setmetatable(L, kDataMt);
    }
  }
}

// The child of view v for the key at idx, or kNoNode
static uint32_t dv_child(lua_State* L, const DView* v, int idx) {
  const DNode& n = v->ds->nodes[v->node];
  if (dn_type(n) == DT_ARR) {
    if (lua_type(L, idx) != LUA_TNUMBER) return kNoNode;
    int isint = 0;
    lua_Integer k = lua_tointegerx(L, idx, &isint);
    return isint && k >= 1 ? ds_arr_get(v->ds, v->node, (uint64_t)(k - 1)) : kNoNode;
  }
  if (lua_type(L, idx) != LUA_TSTRING) return kNoNode;
  size_t kl = 0;
  const char* k = lua_tolstring(L, idx, &kl);
  lm_charge(L, kl / 16 * 20);   // (a binary search compares the key about 20 times)
  return ds_obj_get(v->ds, v->node, k, kl);
}

static int dv_index(lua_State* L) {
  const DView* v = (const DView*)luaL_checkudata(L, 1, kDataMt);
  uint32_t c = dv_child(L, v, 2);
  if (c == kNoNode) lua_pushnil(L);
  else dv_push(L, v->ds, c);
  return 1;
}

static int dv_newindex(lua_State* L) { return luaL_error(L, "hod.data is read-only"); }

static int dv_len(lua_State* L) {
  const DView* v = (const DView*)luaL_checkudata(L, 1, kDataMt);
  const DNode& n = v->ds->nodes[v->node];
  lua_pushinteger(L, dn_type(n) == DT_ARR ? (lua_Integer)n.u.b : 0);
  return 1;
}

// pairs' step: (view, key) -> the next key and value (arrays: 1..n; objects: in key order)
static int dv_next(lua_State* L) {
  const DView* v = (const DView*)luaL_checkudata(L, 1, kDataMt);
  const DataSet* ds = v->ds;
  const DNode& n = ds->nodes[v->node];
  int64_t pos = 0;   // (the position to answer)
  if (!lua_isnoneornil(L, 2)) {
    if (dn_type(n) == DT_ARR) {
      int isint = 0;
      lua_Integer k = lua_type(L, 2) == LUA_TNUMBER ? lua_tointegerx(L, 2, &isint) : 0;
      if (!isint || k < 1 || (uint64_t)k > n.u.b) return luaL_error(L, "hod.data: invalid key to next");
      pos = k;
    } else {
      size_t kl = 0;
      const char* k = lua_type(L, 2) == LUA_TSTRING ? lua_tolstring(L, 2, &kl) : nullptr;
      int64_t p = k ? ds_obj_pos(ds, v->node, k, kl) : -1;
      if (p < 0) return luaL_error(L, "hod.data: invalid key to next");
      pos = p + 1;
    }
  }
  if (pos >= (int64_t)n.u.b) {
    lua_pushnil(L);
    return 1;
  }
  uint32_t c = ds->kids[n.u.a + pos];
  if (dn_type(n) == DT_ARR) {
    lua_pushinteger(L, pos + 1);
  } else {
    uint32_t kn;
    const char* ks = ds_str(ds, ds->nodes[c].key, &kn);
    lm_charge(L, kn / 16);
    lua_pushlstring(L, ks, kn);
  }
  dv_push(L, ds, c);
  return 2;
}

static int dv_pairs(lua_State* L) {
  luaL_checkudata(L, 1, kDataMt);
  lua_pushcfunction(L, dv_next);
  lua_pushvalue(L, 1);
  lua_pushnil(L);
  return 3;
}

static int dv_eq(lua_State* L) {
  const DView* a = lm_to_dview(L, 1);
  const DView* b = lm_to_dview(L, 2);
  lua_pushboolean(L, a && b && a->ds == b->ds && a->node == b->node);
  return 1;
}

// hod.data(name): one of the mod's data files (a `data <name>` line in behaviour.txt)
static int api_data(lua_State* L) {
  size_t n = 0;
  const char* name = luaL_checklstring(L, 1, &n);   // phase 1
#ifdef HOD_FORK_HOST
  if (lua_api2(L) && values_data_name(name, n))
    return luaL_error(L, "hod.data: '%s' holds this start's numbers: use hod.%s(\"<name>\")", name, n == 5 ? "item" : "character");
#endif
  const DataSet* ds = lm_of(L)->mod->data;
  int f = ds_file(ds, name, n);
  if (f < 0) {   // (lua_pushfstring has no precision: the name is cut here)
    char msg[160];
    snprintf(msg, sizeof msg, "hod.data: this mod has no data '%.40s' (a \"data %.40s\" line)", name, name);
    return luaL_error(L, "%s", msg);
  }
  dv_push(L, ds, ds->files[f].root);
  return 1;
}

static void dv_open(lua_State* L) {
  static const luaL_Reg kMeta[] = {{"__index", dv_index}, {"__newindex", dv_newindex}, {"__len", dv_len},
                                   {"__pairs", dv_pairs}, {"__eq", dv_eq},             {nullptr, nullptr}};
  luaL_newmetatable(L, kDataMt);
  luaL_setfuncs(L, kMeta, 0);
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  lua_pop(L, 1);
}

// --- timers (bh_timers.h) ----------------------------------------------------------------------------------------------

static int api_timer_add(lua_State* L, bool every) {
  LuaMod* lm = lm_of(L);
  const char* what = every ? "hod.every" : "hod.after";
  // phase 1: arguments, a slot, the reference (luaL_ref may raise: here, before anything is kept)
  lua_Number s = luaL_checknumber(L, 1);
  luaL_checktype(L, 2, LUA_TFUNCTION);
  int64_t ticks = timer_ticks(s);
  if (ticks < 0) return luaL_error(L, "%s: s must be from 1/60 s to a year", what);
  TimerSet& ts = lm->mod->timers;
  if (timers_free_slot(ts) < 0 && ts.ndead) {
    if (ts.cap > 256) lm_charge(L, (size_t)ts.cap / 64);   // (the walk over a long list)
    lm_timers_release(L, ts);
  }
  int slot = timers_new_slot(ts, lm->mod->mem);
  if (slot < 0) {
    if (ts.cap >= kMaxTimers) return luaL_error(L, "%s: more than %d timers", what, kMaxTimers);
    return luaL_error(L, "%s: no memory left for another timer (the mod's 16 MB)", what);
  }
  lua_pushvalue(L, 2);
  int ref = luaL_ref(L, LUA_REGISTRYINDEX);
  // phase 2: the timer (plain C); kept only if the outermost entry ends without a stop (timers_settle)
  bh_engine_enter(L);
  Timer& t = ts.t[slot];
  t = {};
  t.id = ts.next_id++;
  if (!ts.next_id) ts.next_id = 1;
  t.kind = TK_LUA;
  ts.any.store(true, std::memory_order_relaxed);
  t.stage = !lm->load.loading;
  t.pending = true;
  ts.npending++;
  t.fn_ref = ref;
  t.due = ts.now + ticks;
  t.period = every ? ticks : 0;
  bh_engine_leave(L);
  lua_pushinteger(L, (lua_Integer)t.id);
  return 1;
}
static int api_after(lua_State* L) { return api_timer_add(L, false); }
static int api_every(lua_State* L) { return api_timer_add(L, true); }

// hod.cancel(id): true when the id was one of this mod's live Lua timers
static int api_cancel(lua_State* L) {
  lua_Integer id = luaL_checkinteger(L, 1);
  TimerSet& ts = lm_of(L)->mod->timers;
  if (ts.cap > 256) lm_charge(L, (size_t)ts.cap / 64);   // (the walk over a long list)
  int i = id > 0 && id <= (lua_Integer)UINT32_MAX ? timers_find(ts, (uint32_t)id) : -1;
  if (i < 0 || ts.t[i].kind != TK_LUA) {
    lua_pushboolean(L, 0);
    return 1;
  }
  timer_kill(ts, i);
  lm_timers_release(L, ts);
  lua_pushboolean(L, 1);
  return 1;
}

// timers_run's trampoline: the timer function (lm->call_ref, read once) with the id below it
static int lm_tramp_timer(lua_State* L) {
  LuaMod* lm = lm_of(L);
  int ref = lm->call_ref;
  lm->call_ref = LUA_NOREF;
  if (ref == LUA_NOREF) return luaL_error(L, "hod: no timer");
  if (lm->val_args) nv_args_fill(L, (const EmitArg*)lm->val_args, lm->val_nargs);   // (a state's display: bh_character.h)
  lua_rawgeti(L, LUA_REGISTRYINDEX, ref);
  lua_insert(L, 1);
  lua_call(L, lua_gettop(L) - 1, 0);
  return 0;
}

// One tick of the mod's clock: fires the timers due, in (due, id) order, each its own entry with the handler budget
// (Lua: a survivable time stop keeps an `every`; an error or fatal stop turns the mod off; WASM: any trap does). A
// timer made or cancelled by an earlier one in the same tick is seen: the list is re-checked by id. lm: the mod's Lua
// state, or null (its Lua timers then wait). From the tick drain point only (never inside an entry).
static bool timer_due_before(const TimerDue& a, const TimerDue& b) { return a.due != b.due ? a.due < b.due : a.id < b.id; }
static void timers_run(Mod& m, LuaMod* lm) {
  if (m.off.load()) return;
  TimerSet& ts = m.timers;
  ts.now++;
  if (lm && ts.ndead) {
    lua_pushcfunction(lm->L, lm_tramp_timer_sweep);
    lm_call(lm, 0, 0, kHandlerBudget, kHandlerCpuMs);
  }
  int n = 0, used = 0;
  bool sorted = true;
  for (int i = 0; i < ts.cap; i++) {
    const Timer& t = ts.t[i];
    used += t.kind != TK_FREE;
    if (t.kind == TK_FREE || t.dead || t.pending || (t.kind == TK_LUA && !lm) || t.due > ts.now) continue;
    if (!array_room(ts.due, ts.due_cap, n + 1)) break;   // (no memory: the rest at the next tick)
    ts.due[n] = {t.due, t.id, i};
    sorted = sorted && (!n || timer_due_before(ts.due[n - 1], ts.due[n]));
    n++;
  }
  if (!sorted) std::sort(ts.due, ts.due + n, timer_due_before);
  if (!used) ts.any.store(false, std::memory_order_relaxed);   // (none left: bh_events.h skips the mod until it makes one)
  for (int k = 0; k < n && !m.off.load(); k++) {
    const int i = ts.due[k].slot;
    if (!timer_is(ts, i, ts.due[k].id)) continue;
    Timer t = ts.t[i];   // (a copy: the slot may be killed or reused by the call)
    // an every is rescheduled now; an after stays live (hod.cancel sees it) but can't fire again until it is killed
    // after its call, or retried at the next tick when the call couldn't enter (stack headroom, a busy runtime)
    ts.t[i].due = t.period ? (t.due + t.period > ts.now ? t.due + t.period : ts.now + t.period) : INT64_MAX;
    bool declared;
    if (t.kind == TK_LUA) {
      lua_pushcfunction(lm->L, lm_tramp_timer);   // (the unprotected-raise rule: a light C function and an integer)
      lua_pushinteger(lm->L, (lua_Integer)t.id);
      lm->call_ref = t.fn_ref;
      declared = lm_call(lm, 1, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_DECLARED;
      lm->call_ref = LUA_NOREF;
    } else {
      int32_t a = (int32_t)t.id;
      const void* av[1] = {&a};
      declared = wm_call_fn((WasmMod*)t.wasm_mod, (IM3Function)t.fn, "a timer", 1, av, kWasmHandlerUnits,
                            kHandlerCpuMs) == WCALL_DECLARED;
    }
    if (!t.period) {
      if (timer_is(ts, i, t.id)) {   // (gone if the call cancelled it)
        if (declared && !m.off.load()) ts.t[i].due = ts.now + 1;
        else timer_kill(ts, i);   // (Lua keeps its reference until the next release)
      }
    }
  }
}

// --- hod.vars (spec §5.10, v0.16/v0.17) --------------------------------------------------------------------------------
// hod.vars(h) -> a proxy for the object's own table (players, enemies, actors, shots): v.key, v.key = value (any Lua
// value of the mod's state), pairs(v), #v; at most 64 keys per object in the older proxy (v0.3 B). The tables live in the registry
// ("hod.vars": handle -> table, "hod.vars.n": handle -> key count), keyed by the handle's value (index + generation),
// so a reused slot never sees an old object's vars; the engine drops an object's vars when it is removed
// (lm_vars_purge; players keep theirs across death and revive). The proxy hands out no reference to the table itself.

// (the proxies' metatable has its own registry name: under "hod.vars", the store's, dropping the store took it along)
static const char* const kVarsMt = "hod.vars.mt";
#ifdef HOD_FORK_HOST   // (OpenHoD: they are in the mod's 16 MB)
static const int kVarsMaxKeys = INT32_MAX;
#else
static const int kVarsMaxKeys = 64;
#endif
struct VarsProxy {
  uint64_t h;
};

static bool vars_kind_ok(Kind k) { return k == K_PLAYER || k == K_ENEMY || k == K_ACTOR || k == K_SHOT; }

// Pushes the object's vars table, or nil when it has none and !create (inside a protected call)
static void vars_push_store(lua_State* L, uint64_t h, bool create) {
  if (create) lm_of(L)->has_vars.store(true, std::memory_order_relaxed);
  if (lua_getfield(L, LUA_REGISTRYINDEX, "hod.vars") != LUA_TTABLE) {
    lua_pop(L, 1);
    lua_newtable(L);
    lua_pushvalue(L, -1);
    lua_setfield(L, LUA_REGISTRYINDEX, "hod.vars");
  }
  lua_pushlightuserdata(L, (void*)(uintptr_t)h);
  if (lua_rawget(L, -2) == LUA_TNIL && create) {
    lua_pop(L, 1);
    lua_newtable(L);
    lua_pushlightuserdata(L, (void*)(uintptr_t)h);
    lua_pushvalue(L, -2);
    lua_rawset(L, -4);
  }
  lua_remove(L, -2);
}

// The object's key count (registry "hod.vars.n")
static lua_Integer vars_count(lua_State* L, uint64_t h) {
  if (lua_getfield(L, LUA_REGISTRYINDEX, "hod.vars.n") != LUA_TTABLE) {
    lua_pop(L, 1);
    return 0;
  }
  lua_pushlightuserdata(L, (void*)(uintptr_t)h);
  lua_rawget(L, -2);
  lua_Integer n = lua_tointeger(L, -1);
  lua_pop(L, 2);
  return n;
}
static void vars_set_count(lua_State* L, uint64_t h, lua_Integer n) {
  if (lua_getfield(L, LUA_REGISTRYINDEX, "hod.vars.n") != LUA_TTABLE) {
    lua_pop(L, 1);
    lua_newtable(L);
    lua_pushvalue(L, -1);
    lua_setfield(L, LUA_REGISTRYINDEX, "hod.vars.n");
  }
  lua_pushlightuserdata(L, (void*)(uintptr_t)h);
  if (n) lua_pushinteger(L, n);
  else lua_pushnil(L);
  lua_rawset(L, -3);
  lua_pop(L, 1);
}

static int vars_index(lua_State* L) {
  const VarsProxy* p = (const VarsProxy*)luaL_checkudata(L, 1, kVarsMt);
  vars_push_store(L, p->h, false);
  if (lua_isnil(L, -1)) return 1;
  lua_pushvalue(L, 2);
  lua_rawget(L, -2);
  return 1;
}

static int vars_newindex(lua_State* L) {
  const VarsProxy* p = (const VarsProxy*)luaL_checkudata(L, 1, kVarsMt);
  uint64_t h = p->h;
  if (lua_isnil(L, 2)) return luaL_error(L, "hod.vars: a key can't be nil");
  if (lua_type(L, 2) == LUA_TNUMBER && lua_tonumber(L, 2) != lua_tonumber(L, 2))
    return luaL_error(L, "hod.vars: a key can't be NaN");
  vars_push_store(L, h, !lua_isnil(L, 3));
  if (lua_isnil(L, -1)) return 0;   // (clearing a key of an object without vars)
  int st = lua_gettop(L);
  lua_pushvalue(L, 2);
  bool had = lua_rawget(L, st) != LUA_TNIL;
  lua_pop(L, 1);
  bool has = !lua_isnil(L, 3);
  lua_Integer n = vars_count(L, h);
  if (!had && has && n >= kVarsMaxKeys) return luaL_error(L, "hod.vars: more than %d keys on one object", kVarsMaxKeys);
  lua_pushvalue(L, 2);
  lua_pushvalue(L, 3);
  lua_rawset(L, st);
  if (had != has) vars_set_count(L, h, n + (has ? 1 : -1));
  return 0;
}

static int vars_next(lua_State* L) {
  const VarsProxy* p = (const VarsProxy*)luaL_checkudata(L, 1, kVarsMt);
  vars_push_store(L, p->h, false);
  if (lua_isnil(L, -1)) return 1;
  lua_pushvalue(L, 2);
  if (!lua_next(L, -2)) {
    lua_pushnil(L);
    return 1;
  }
  return 2;
}

static int vars_pairs(lua_State* L) {
  luaL_checkudata(L, 1, kVarsMt);
  lua_pushcfunction(L, vars_next);
  lua_pushvalue(L, 1);
  lua_pushnil(L);
  return 3;
}

static int vars_len(lua_State* L) {
  const VarsProxy* p = (const VarsProxy*)luaL_checkudata(L, 1, kVarsMt);
  vars_push_store(L, p->h, false);
  lua_pushinteger(L, lua_isnil(L, -1) ? 0 : (lua_Integer)lua_rawlen(L, -1));
  return 1;
}

static int vars_eq(lua_State* L) {
  const VarsProxy* a = (const VarsProxy*)luaL_testudata(L, 1, kVarsMt);
  const VarsProxy* b = (const VarsProxy*)luaL_testudata(L, 2, kVarsMt);
  lua_pushboolean(L, a && b && a->h == b->h);
  return 1;
}

static int api_vars(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_NONE);   // phase 1
  if (!h || !vars_kind_ok(handle_kind(h))) return luaL_error(L, "hod.vars: a player, enemy, actor or shot handle expected");
  VarsProxy* p = (VarsProxy*)lua_newuserdatauv(L, sizeof(VarsProxy), 0);
  p->h = h;
  luaL_setmetatable(L, kVarsMt);
  return 1;
}

static void vars_open(lua_State* L) {
  static const luaL_Reg kMeta[] = {{"__index", vars_index}, {"__newindex", vars_newindex}, {"__len", vars_len},
                                   {"__pairs", vars_pairs}, {"__eq", vars_eq},             {nullptr, nullptr}};
  luaL_newmetatable(L, kVarsMt);
  luaL_setfuncs(L, kMeta, 0);
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  lua_pop(L, 1);
}

// Drops object h's vars (the engine, when the object is removed: part of the remove event's drain). Its own protected
// entry; the handle goes in as light userdata (the unprotected-raise rule allows it).
static int lm_tramp_vars_purge(lua_State* L) {
  uint64_t h = (uint64_t)(uintptr_t)lua_touserdata(L, 1);
  for (const char* t : {"hod.vars", "hod.vars.n"}) {
    if (lua_getfield(L, LUA_REGISTRYINDEX, t) == LUA_TTABLE) {
      lua_pushlightuserdata(L, (void*)(uintptr_t)h);
      lua_pushnil(L);
      lua_rawset(L, -3);
    }
    lua_pop(L, 1);
  }
  return 0;
}
static void lm_vars_purge(LuaMod* lm, uint64_t h) {
  if (!lm || !h || lm->mod->off.load()) return;
  lua_pushcfunction(lm->L, lm_tramp_vars_purge);
  lua_pushlightuserdata(lm->L, (void*)(uintptr_t)h);
  lm_call(lm, 1, 0, kHandlerBudget, kHandlerCpuMs);
}

// Drops every object's vars (a stage's start and end: all the object handles have gone or go with it). The objects still
// there when a stage ends get no remove event, so their tables stayed until the mod's memory was full
// (B-bh-vars-kept-over-stages)
static int lm_tramp_vars_clear(lua_State* L) {
  for (const char* t : {"hod.vars", "hod.vars.n"}) {
    lua_pushnil(L);
    lua_setfield(L, LUA_REGISTRYINDEX, t);
  }
  return 0;
}
static void lm_vars_clear(LuaMod* lm) {
  if (!lm || lm->mod->off.load() || !lm->has_vars.load(std::memory_order_relaxed)) return;
  lua_pushcfunction(lm->L, lm_tramp_vars_clear);
  if (lm_call(lm, 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK) lm->has_vars.store(false, std::memory_order_relaxed);
}

// --- hod.shared (bh_shared.h) -----------------------------------------------------------------------------------------

static const int kSharedEntryCost = 8;   // instructions per value copied; bytes cost 1/16 each (v0.21 C)

// hod.shared.set(key, value): copies value in (nil deletes). Phase 1 checks and sizes it (raising), then the blob is
// built in C memory and kept (plain C).
static int api_shared_set(lua_State* L) {
  LuaMod* lm = lm_of(L);
  size_t kn = 0;
  const char* k = luaL_checklstring(L, 1, &kn);
  if (!kn || kn > kSharedKeyMax) return luaL_error(L, "hod.shared.set: keys are 1-64 bytes");
  SharedStore& st = lm->mod->shared;
  int t = lua_type(L, 2);
  if (t == LUA_TNIL || t == LUA_TNONE) {
    int i = shared_find(st, k, kn);
    if (i >= 0) shared_drop(st, *lm->mod, i);
    return 0;
  }
  // phase 1: the size (and every check)
  uint64_t size = 0;   // (bigger than 32 bits only before the check below)
  uint32_t entries = 0, charged = 0;
  auto scalar_size = [&](int idx, bool key) -> int64_t {   // (-1: not allowed)
    switch (lua_type(L, idx)) {
      case LUA_TBOOLEAN: return key ? -1 : 1;
      case LUA_TNUMBER:
        if (key && !lua_isinteger(L, idx)) return -1;
        return 9;
      case LUA_TSTRING: {
        size_t n = lua_rawlen(L, idx);
        if (n > (key ? kSharedKeyMax : kSharedStrMax)) return -2;
        return 5 + (int64_t)n;
      }
#ifdef HOD_FORK_HOST
      case LUA_TLIGHTUSERDATA: {
        const uint64_t h = key || !lua_api2(L) ? 0 : lm_to_handle(L, idx, K_NONE);
        return h && value_kind(handle_kind(h)) ? 9 : -1;
      }
#endif
      default: return -1;
    }
  };
  if (t == LUA_TTABLE) {
    size = 5;
    lua_pushnil(L);
    while (lua_next(L, 2)) {   // (raw: a metatable's __pairs or __index is not used)
      if (entries >= kSharedTableMax) return luaL_error(L, "hod.shared.set: a table of more than 256 entries");
      if (++entries - charged == 1024) lm_charge(L, 1024 * kSharedEntryCost), charged = entries;   // (a long walk pays as it goes)
      int64_t ks = scalar_size(-2, true), vs = scalar_size(-1, false);
      if (ks == -2 || vs == -2) return luaL_error(L, "hod.shared.set: a string over 4 KB (keys: 64 bytes)");
      if (ks < 0) return luaL_error(L, "hod.shared.set: table keys are strings or integers");
      if (vs < 0) return luaL_error(L, "hod.shared.set: table values are booleans, numbers or strings (a flat table)");
      size += (uint64_t)(ks + vs);
      lua_pop(L, 1);
    }
  } else {
    int64_t vs = scalar_size(2, false);
    if (vs == -2) return luaL_error(L, "hod.shared.set: a string over 4 KB");
    if (vs < 0) return luaL_error(L, "hod.shared.set: values are booleans, numbers, strings or flat tables");
    size = (uint64_t)vs;
    entries = 1;
  }
  if (size > kSharedMaxBytes) return luaL_error(L, "hod.shared.set: over 256 KB");
  if (size > lm->mod->mem.cap) return luaL_error(L, "hod.shared.set: the mod's 16 MB is full");
  lm_charge(L, (size_t)(entries - charged) * kSharedEntryCost + (size_t)size / 16);
  // phase 2: the copy (plain C; lua_next and lua_to* on these types don't raise or allocate)
  bh_engine_enter(L);
  uint8_t* blob = (uint8_t*)malloc(size ? (size_t)size : 1);
  SBuf b = {blob, 0, (uint32_t)size, blob != nullptr};
  auto put = [&](int idx) {
    switch (lua_type(L, idx)) {
      case LUA_TBOOLEAN: sb_tag(b, lua_toboolean(L, idx) ? SV_TRUE : SV_FALSE); break;
      case LUA_TNUMBER:
        if (lua_isinteger(L, idx)) sb_int(b, (int64_t)lua_tointeger(L, idx));
        else sb_num(b, (double)lua_tonumber(L, idx));
        break;
#ifdef HOD_FORK_HOST
      case LUA_TLIGHTUSERDATA: sb_value(b, lm_to_handle(L, idx, K_NONE)); break;
#endif
      default: {
        size_t n = 0;
        const char* s = lua_tolstring(L, idx, &n);   // (a string already: no conversion)
        sb_str(b, s, (uint32_t)n);
      }
    }
  };
  if (t == LUA_TTABLE) {
    sb_tag(b, SV_TABLE);
    sb_put(b, &entries, 4);
    lua_pushnil(L);
    while (lua_next(L, 2)) {
      put(-2);
      put(-1);
      lua_pop(L, 1);
    }
  } else {
    put(2);
  }
  const char* why = b.ok ? nullptr : "no memory";
  bool kept = b.ok && shared_put(st, *lm->mod, k, kn, blob, b.n, &why);
  if (!kept) free(blob);
  bh_engine_leave(L);
  if (!kept) return luaL_error(L, "hod.shared.set: %s", why);
  return 0;
}

static void sv_push(lua_State* L, const SVal& v) {
  switch (v.t) {
    case SV_FALSE: lua_pushboolean(L, 0); break;
    case SV_TRUE: lua_pushboolean(L, 1); break;
    case SV_INT: lua_pushinteger(L, (lua_Integer)v.i); break;
    case SV_NUM: lua_pushnumber(L, v.d); break;
    case SV_STR: lua_pushlstring(L, v.s, v.n); break;
    case SV_VALUE: lm_push_handle(L, (uint64_t)v.i); break;
    default: lua_pushnil(L); break;
  }
}

// hod.shared.get(key) -> a copy of the value (a new table for a table), or nil
static int api_shared_get(lua_State* L) {
  LuaMod* lm = lm_of(L);
  size_t kn = 0;
  const char* k = luaL_checklstring(L, 1, &kn);
  SharedStore& st = lm->mod->shared;
  int i = shared_find(st, k, kn);
  if (i < 0) {
    lua_pushnil(L);
    return 1;
  }
  const SharedSlot& s = st.s[i];
  uint32_t at = 0;
  SVal v;
  if (!sv_read(s.blob, s.blen, &at, &v)) return luaL_error(L, "hod.shared.get: a broken value");
  lm_charge(L, (size_t)kSharedEntryCost * (v.t == SV_TABLE ? v.n + 1 : 1) + s.blen / 16);
  if (v.t != SV_TABLE) {
    sv_push(L, v);
    return 1;
  }
  // (the blob is read again by position: nothing in this loop changes the store)
  lua_createtable(L, 0, (int)v.n);
  for (uint32_t e = 0; e < v.n; e++) {
    SVal kv, vv;
    if (!sv_read(s.blob, s.blen, &at, &kv) || !sv_read(s.blob, s.blen, &at, &vv))
      return luaL_error(L, "hod.shared.get: a broken value");
    sv_push(L, kv);
    sv_push(L, vv);
    lua_rawset(L, -3);
  }
  return 1;
}

// --- debugging (v0.20, v0.21 C) ------------------------------------------------------------------------------------------

static void fmt_handle(char* b, size_t n, uint64_t h) {
  Kind k = handle_kind(h);
  snprintf(b, n, "<%s #%u gen=%u>", k < K_MAX ? kKindNames[k] : "?", handle_index(h), handle_gen(h));
}

// The traceback's first line: the event and its arguments (plain C: they are C values, EmitArg)
static size_t api_format_args(LuaMod* lm, char* out, size_t room) {
  int n = snprintf(out, room, "  in event %s(", kEventNames[lm->cur_event < EV_COUNT ? lm->cur_event : 0]);
  if (n < 0 || (size_t)n >= room) return 0;
  size_t o = (size_t)n;
  const EmitArg* a = (const EmitArg*)lm->emit_args;
#ifdef HOD_FORK_HOST
  EmitArg vals[kEvArgs];
  if (a && lm->mod->api >= 2) a = api2_emit_args(lm->cur_event, a, lm->emit_nargs, vals);
#endif
  for (int i = 0; a && i < lm->emit_nargs && o + 64 < room; i++) {
    char v[48];
    switch (a[i].t) {
      case EmitArg::INT: snprintf(v, sizeof v, "%lld", (long long)a[i].i); break;
      case EmitArg::NUM: snprintf(v, sizeof v, "%.14g", a[i].d); break;
      case EmitArg::BOOL: snprintf(v, sizeof v, "%s", a[i].b ? "true" : "false"); break;
      case EmitArg::HANDLE: fmt_handle(v, sizeof v, a[i].h); break;
      case EmitArg::STR:
        snprintf(v, sizeof v, "\"%s\"", a[i].i >= 0 && a[i].i < (int64_t)(sizeof kEmitStrings / sizeof kEmitStrings[0]) ? kEmitStrings[a[i].i] : "?");
        break;
      case EmitArg::REF: snprintf(v, sizeof v, "(a script state)"); break;
      default: snprintf(v, sizeof v, "nil"); break;
    }
    o += (size_t)snprintf(out + o, room - o, "%s%s", i ? ", " : "", v);
  }
  if (o + 3 < room) o += (size_t)snprintf(out + o, room - o, ")\n");
  return o;
}

// hod.debug.dump(value [, depth]) -> string: tables to depth ≤4 (default 2), 64 entries per table, cycles marked,
// handles as <kind #index gen=N>, data views as their JSON path, vars as <vars of ...>; no metamethod runs (raw reads).
// At most 256 nodes and 4 KB (then "..."), charged 8 per node and 1/16 per byte before the string is made (v0.21 C).
struct DumpCtx {
  lua_State* L;
  char buf[kLogBytes + 4];
  size_t n;
  int nodes;
  bool cut;
  int path[8];   // stack indexes of the tables being dumped (cycles)
  int npath;
};

static void dump_put(DumpCtx& c, const char* s, size_t k) {
  if (c.cut) return;
  if (c.n + k > kLogBytes) {
    k = kLogBytes - c.n;
    c.cut = true;
  }
  for (size_t i = 0; i < k; i++) {
    unsigned char ch = (unsigned char)s[i];
    c.buf[c.n++] = (ch < 0x20 && ch != '\t') || ch == 0x7f ? ' ' : (char)ch;
  }
}
static void dump_puts(DumpCtx& c, const char* s) { dump_put(c, s, strlen(s)); }

// A data view's JSON path: <data name/a/0/b>
static void dump_view(DumpCtx& c, const DView* v) {
  const DataSet* ds = v->ds;
  uint32_t chain[kDataMaxDepth + 2];
  int d = 0;
  for (uint32_t x = v->node; x != kNoParent && d < kDataMaxDepth + 2; x = dn_parent(ds->nodes[x])) chain[d++] = x;
  const char* fname = "?";
  for (int i = 0; i < ds->nfiles; i++)
    if (ds->files[i].root == chain[d - 1]) fname = ds->files[i].name;
  dump_puts(c, "<data ");
  dump_puts(c, fname);
  for (int i = d - 2; i >= 0; i--) {
    uint32_t x = chain[i], p = chain[i + 1];
    dump_put(c, "/", 1);
    if (dn_type(ds->nodes[p]) == DT_OBJ) {
      uint32_t kn;
      const char* ks = ds_str(ds, ds->nodes[x].key, &kn);
      for (uint32_t m = 0; m < kn; m++)
        dump_put(c, ks[m] == '~' ? "~0" : ks[m] == '/' ? "~1" : ks + m, ks[m] == '~' || ks[m] == '/' ? 2 : 1);
    } else {
      const DNode& pn = ds->nodes[p];
      uint32_t pos = 0;
      while (pos < pn.u.b && ds->kids[pn.u.a + pos] != x) pos++;
      char b[16];
      snprintf(b, sizeof b, "%u", pos);
      dump_puts(c, b);
    }
  }
  dump_put(c, ">", 1);
}

static void dump_value(DumpCtx& c, int idx, int depth) {
  lua_State* L = c.L;
  if (c.cut) return;
  if (++c.nodes > kLogNodes) {
    c.cut = true;
    return;
  }
  char b[64];
  switch (lua_type(L, idx)) {
    case LUA_TNIL: dump_puts(c, "nil"); return;
    case LUA_TBOOLEAN: dump_puts(c, lua_toboolean(L, idx) ? "true" : "false"); return;
    case LUA_TNUMBER:
      if (lua_isinteger(L, idx)) snprintf(b, sizeof b, "%lld", (long long)lua_tointeger(L, idx));
      else snprintf(b, sizeof b, "%.14g", lua_tonumber(L, idx));
      dump_puts(c, b);
      return;
    case LUA_TSTRING: {
      size_t n = 0;
      const char* s = lua_tolstring(L, idx, &n);   // (a string: no conversion)
      dump_put(c, "\"", 1);
      dump_put(c, s, n);
      dump_put(c, "\"", 1);
      return;
    }
    case LUA_TLIGHTUSERDATA: {
      uint64_t h = lm_to_handle(L, idx, K_NONE);
      if (h) fmt_handle(b, sizeof b, h);
      else snprintf(b, sizeof b, "<lightuserdata>");
      dump_puts(c, b);
      return;
    }
    case LUA_TUSERDATA: {
      if (const DView* v = lm_to_dview(L, idx)) return dump_view(c, v);
      if (const VarsProxy* p = (const VarsProxy*)luaL_testudata(L, idx, kVarsMt)) {
        char hb[48];
        fmt_handle(hb, sizeof hb, p->h);
        snprintf(b, sizeof b, "<vars of %s>", hb);
        dump_puts(c, b);
        return;
      }
      dump_puts(c, "<userdata>");
      return;
    }
    case LUA_TTABLE: break;
    default: snprintf(b, sizeof b, "<%s>", lua_typename(L, lua_type(L, idx))); dump_puts(c, b); return;
  }
  int t = lua_absindex(L, idx);
  for (int i = 0; i < c.npath; i++)
    if (lua_rawequal(L, c.path[i], t)) {
      dump_puts(c, "<cycle>");
      return;
    }
  if (depth <= 0 || c.npath >= 8) {
    dump_puts(c, "{...}");
    return;
  }
  c.path[c.npath++] = t;
  dump_put(c, "{", 1);
  int entries = 0;
  lua_pushnil(L);
  while (lua_next(L, t)) {   // (raw: no __pairs, no __index)
    if (entries == 64 || c.cut) {
      lua_pop(L, 2);
      dump_puts(c, entries == 64 ? ", ..." : "");
      break;
    }
    if (entries++) dump_puts(c, ", ");
    if (lua_type(L, -2) == LUA_TSTRING) {
      size_t kn = 0;
      const char* k = lua_tolstring(L, -2, &kn);
      dump_put(c, k, kn);
    } else {
      dump_put(c, "[", 1);
      dump_value(c, -2, 0);
      dump_put(c, "]", 1);
    }
    dump_puts(c, " = ");
    dump_value(c, -1, depth - 1);
    lua_pop(L, 1);
  }
  dump_put(c, "}", 1);
  c.npath--;
}

static int api_debug_dump(lua_State* L) {
  lua_Integer depth = luaL_optinteger(L, 2, 2);   // phase 1
  if (depth < 0) depth = 0;
  if (depth > 4) depth = 4;
  luaL_checkany(L, 1);
  luaL_checkstack(L, 4 * 8 + 8, "hod.debug.dump");   // (the walk's stack slots: 2 per level)
  lua_settop(L, 1);
  DumpCtx* c = (DumpCtx*)lua_newuserdatauv(L, sizeof(DumpCtx), 0);   // (scratch in the heap, not on the C stack)
  c->L = L;
  c->n = 0;
  c->nodes = 0;
  c->cut = false;
  c->npath = 0;
  dump_value(*c, 1, (int)depth);
  if (c->cut) {
    memcpy(c->buf + c->n, "...", 3);
    c->n += 3;
  }
  lm_charge(L, (size_t)c->nodes * kLogNodeCost + c->n / 16);
  lua_pushlstring(L, c->buf, c->n);
  return 1;
}

static int api_debug_on(lua_State* L) {
  lua_pushboolean(L, lm_of(L)->mod->debug);
  return 1;
}

// hod.debug.assert(cond [, msg]) (debug): when cond is false or nil, logs msg and a traceback from the caller and
// fails the mod closed with an uncatchable stop (a script pcall can't swallow it); off debug mode a no-op
static int api_debug_assert(lua_State* L) {
  LuaMod* lm = lm_of(L);
  luaL_checkany(L, 1);
  if (!lm->mod->debug || lua_toboolean(L, 1)) return 0;
  const char* msg = lua_type(L, 2) == LUA_TSTRING ? lua_tostring(L, 2) : "assertion failed";
  lm->tb_len = 0;   // (this assert's own traceback, from its caller)
  lm_record_tb(L, lm, 1, true);
  mod_log(*lm->mod, "hod.debug.assert: %.200s", msg);
  if (lm->tb_len > 1) mod_log(*lm->mod, "traceback:\n%s", lm->tb);
  lm->tb_len = 1;   // (logged: the entry's end doesn't log it again)
  lm_fail_closed(lm, "hod.debug.assert");
  lm_set_stop(lm, STOP_OFF);
  return lm_raise_stop(L, lm);
}

// Makes the global hod table (inside the load's protected open)
static void api_open_lua(lua_State* L) {
  static const luaL_Reg kFns[] = {{"log", api_log},   {"on", api_on},       {"rand", api_rand},
                                  {"rand_int", api_rand_int}, {"lerp", api_lerp}, {"clamp", api_clamp},
                                  {"dist", api_dist}, {"deferred", api_deferred}, {"data", api_data},
                                  {"after", api_after}, {"every", api_every}, {"cancel", api_cancel},
                                  {"vars", api_vars}, {"claim_skill", api_claim_skill},
                                  {"damage_rule", api_damage_rule}, {"attack_rule", api_attack_rule},
                                  {"modifier", api_modifier}, {"set_modifier", api_set_modifier},
                                  {"withdraw", api_withdraw}, {"rule_uses", api_rule_uses},
                                  {"body_override", api_body_override}, {"get", api_get}, {"trace", api_trace},
                                  {"heal", api_heal}, {"add_mastery", api_add_mastery}, {"equip", api_equip},
                                  {"modify_item", api_modify_item},
                                  {"drain_hp", api_drain_hp}, {"clear_enemy_shots", api_clear_enemy_shots},
                                  {"hurt_self", api_hurt_self},
                                  {"skill_power", api_skill_power}, {"sprite", api_sprite},
                                  {"sprite_ready", api_sprite_ready}, {"frame_rect", api_frame_rect},
                                  {"draw", api_draw}, {"draw_quads", api_draw_quads}, {"texture", api_texture}, {"players", api_players},
                                  {"body_sprite", api_body_sprite},
                                  {"spend_mp", api_spend_mp}, {"restore_mp", api_restore_mp},
                                  {"floor_push", api_floor_push}, {"wall", api_wall},
                                  {"stage_size", api_stage_size}, {"camera", api_camera}, {"bytes", api_bytes},
                                  {"sound", api_sound}, {"sound_everywhere", api_sound_everywhere}, {"sound_bank", api_sound_bank}, {"stop_sound", api_stop_sound}, {"sound_playing", api_sound_playing},
                                  {"actors", api_actors}, {"preload_shot", api_preload_shot},   // (v0.45 small calls)
                                  {"music", api_music}, {"music_now", api_music_now}, {"stage", api_stage},
                                  {"voice_language", api_voice_language},
                                  {"strike", api_strike}, {"strike_touched", api_strike_touched},
                                  {"enemy_fill", api_enemy_fill},   // (v0.72)
                                  {"guard_box", api_guard_box}, {"hurtbox", api_hurtbox}, {"nearest_enemy", api_nearest_enemy},
                                  {"body_history", api_body_history}, {"menu_text", api_menu_text}, {"weapon_clip", api_weapon_clip}, {"anchor", api_anchor}, {"item_text", api_item_text}, {"item_name", api_item_name}, {"menu_footer", api_menu_footer}, {"menu_value", api_menu_value}, {"menu_draw", api_menu_draw}, {"menu_draw_clear", api_menu_draw_clear}, {"menu_palette", api_menu_palette},
                                  {"enemy_boxes", api_enemy_boxes}, {"owned", api_owned}, {"saved_equip", api_saved_equip}, {"mastery", api_mastery}, {"enemy_move", api_enemy_move}, {"enemy_kill", api_enemy_kill}, {"enemy_path", api_enemy_path},
                                  {"enemy_shot", api_enemy_shot}, {"shot_move", api_shot_move}, {"shot_end", api_shot_end},
                                  {"shot_place", api_shot_place}, {"shot_keep", api_shot_keep}, {"spawn_shot", api_spawn_shot},
                                  {"enemy_sprite", api_enemy_sprite}, {"shot_sprite", api_shot_sprite},
                                  {"enemy_boss_start", api_enemy_boss_start}, {"shot_mode", api_shot_mode},
                                  {"ceiling_push", api_ceiling_push}, {"solid_box", api_solid_box},
                                  {"solid_clear", api_solid_clear}, {"cell", api_cell},
                                  {"key", api_key}, {"watch", api_watch}, {"collision_boxes", api_collision_boxes}, {"cells", api_cells},
                                  {"cell_runs", api_cell_runs}, {"cell_mask", api_cell_mask}, {"ray_cell", api_ray_cell},
                                  {"rooms", api_rooms}, {"room_at", api_room_at}, {"ai_view", api_ai_view},
                                  {"debug_feed", api_debug_feed},
                                  {"has_status", api_has_status}, {"cure_status", api_cure_status},
                                  {"add_status", api_add_status},
                                  {"cast_skill", api_cast_skill}, {"soul_orb", api_soul_orb}, {"exists", api_exists},
                                  {"state", api_state}, {"set_state", api_set_state}, {"hurt_rule", api_hurt_rule},   // (host characters, v0.23)
                                  {"character", api_character}, {"grounded", api_grounded},
                                  {"native_off", api_native_off}, {"set", api_set},
                                  {"play_motion", api_play_motion}, {"mute_native_voice", api_mute_native_voice}, {"motion_map", api_motion_map},
                                  {"facing", api_facing}, {"reset_attack", api_reset_attack}, {"is_replay", api_is_replay}, {"mirror", api_mirror}, {"mirrored", api_mirrored}, {"stream", api_stream}, {"streamed", api_streamed}, {"is_host", api_is_host}, {"owns", api_owns},
                                  {"cpu_ms", api_cpu_ms},   // (v0.57: debug mode only)
                                  {"last_stop", lm_api_last_stop}, {"clear_stop", lm_api_clear_stop},   // (Lua only)
                                  {nullptr, nullptr}};
  g_handle_get = handle_field_get;   // (p.hp and the other player fields, bh_game_api.h)
  dv_open(L);
  bv_open(L);
  vars_open(L);
  luaL_newlib(L, kFns);
#ifdef HOD_FORK_HOST
  lua_pushcfunction(L, api_mod_characters);   // (OpenHoD only: bh_sound.h; a mod tests type(hod.mod_characters))
  lua_setfield(L, -2, "mod_characters");
  lua_pushcfunction(L, api_clear_stage);   // (OpenHoD only: src/hod/behaviour/bh_levelevents.h; a mod tests type(hod.clear_stage))
  lua_setfield(L, -2, "clear_stage");
  lua_pushcfunction(L, api_skeletons_go_on);   // (OpenHoD only: the same file; a mod tests type(hod.skeletons_go_on))
  lua_setfield(L, -2, "skeletons_go_on");
  lua_pushcfunction(L, api_next_chapter);   // (OpenHoD only: the same file; a mod tests type(hod.next_chapter))
  lua_setfield(L, -2, "next_chapter");
  lua_pushcfunction(L, api_end_survival);   // (OpenHoD only: src/hod/behaviour/bh_survivalend.h; a mod tests type(hod.end_survival))
  lua_setfield(L, -2, "end_survival");
  lua_pushcfunction(L, api_spawn_enemy);   // (OpenHoD only: src/hod/behaviour/bh_spawn.h; a mod tests type(hod.spawn_enemy))
  lua_setfield(L, -2, "spawn_enemy");
  lua_pushcfunction(L, api_spawned);
  lua_setfield(L, -2, "spawned");
  lua_pushcfunction(L, api_enemy_info);   // (OpenHoD only: src/hod/behaviour/bh_enemyinfo.h; a mod tests type(hod.enemy_info))
  lua_setfield(L, -2, "enemy_info");
  lua_pushcfunction(L, api_pick_up_hint);   // (OpenHoD only: src/hod/behaviour/bh_things.h; a mod tests type(hod.break_thing))
  lua_setfield(L, -2, "pick_up_hint");
  lua_pushcfunction(L, api_break_thing);
  lua_setfield(L, -2, "break_thing");
  static const luaL_Reg kStageOrders[] = {{"switch", api_switch}, {"switched", api_switched}, {"copy_blocks", api_copy_blocks},
                                          {"clear_blocks", api_clear_blocks}, {"restore_blocks", api_restore_blocks}, {nullptr, nullptr}};
  luaL_setfuncs(L, kStageOrders, 0);   // (OpenHoD only: src/hod/behaviour/bh_stageorder.h; a mod tests type(hod.switch))
  static const luaL_Reg kGrab[] = {{"grab", api_grab}, {"grab_offset", api_grab_offset}, {"throw", api_throw},
                                   {"release", api_release}, {"held", api_held}, {"things", api_things}, {nullptr, nullptr}};
  luaL_setfuncs(L, kGrab, 0);   // (OpenHoD only: src/hod/behaviour/bh_grab.h; a mod tests type(hod.grab))
#endif
  static const luaL_Reg kShared[] = {{"get", api_shared_get}, {"set", api_shared_set}, {nullptr, nullptr}};
  luaL_newlib(L, kShared);
  lua_setfield(L, -2, "shared");
  api_store_open_lua(L);   // (hod.store, bh_store_api.h)
  for (const char* s : kEmitStrings) {   // (event argument strings, interned for emit_push)
    lua_pushstring(L, s);
    lua_rawsetp(L, LUA_REGISTRYINDEX, s);
  }
  static const luaL_Reg kNet[] = {{"send", api_net_send}, {"on", api_net_on}, {nullptr, nullptr}};
  luaL_newlib(L, kNet);
  lua_setfield(L, -2, "net");
  static const luaL_Reg kInput[] = {{"suppress", api_input_suppress}, {"history", api_input_history},
                                    {"inject", api_input_inject},     {"hold_for", api_input_hold_for},
                                    {"release", api_input_release},   {nullptr, nullptr}};
  luaL_newlib(L, kInput);
  lua_setfield(L, -2, "input");
  lua_createtable(L, 0, (int)(sizeof kElementBits / sizeof kElementBits[0]));   // hod.elements: name -> bit
  for (const auto& e : kElementBits) {
    lua_pushinteger(L, e.bit);
    lua_setfield(L, -2, e.name);
  }
  lua_setfield(L, -2, "elements");
  lua_createtable(L, 0, 5);   // hod.mp_sources: name -> code (mp_gain's third argument)
  static const char* const kSrc[] = {"other", "hit", "curse", "item", "hearts"};
  for (int i = 0; i < 5; i++) {
    lua_pushinteger(L, i);
    lua_setfield(L, -2, kSrc[i]);
  }
  lua_setfield(L, -2, "mp_sources");
  lua_createtable(L, 0, (int)(sizeof kCastKindNames / sizeof kCastKindNames[0]));   // hod.cast_kinds: name -> kind
  for (const auto& k : kCastKindNames) {
    lua_pushinteger(L, k.kind);
    lua_setfield(L, -2, k.name);
  }
  lua_setfield(L, -2, "cast_kinds");
  lua_createtable(L, 0, (int)(sizeof kItemKindNames / sizeof kItemKindNames[0]));   // hod.item_kinds: name -> type
  for (const auto& k : kItemKindNames) {
    lua_pushinteger(L, k.kind);
    lua_setfield(L, -2, k.name);
  }
  lua_setfield(L, -2, "item_kinds");
  lua_createtable(L, 0, MS_COUNT);   // hod.menu_screens: name -> code (menu's first argument)
  for (int i = 0; i < MS_COUNT; i++) {
    lua_pushinteger(L, i);
    lua_setfield(L, -2, kMenuScreens[i]);
  }
  lua_setfield(L, -2, "menu_screens");
  static const luaL_Reg kDebug[] = {{"dump", api_debug_dump}, {"on", api_debug_on}, {"assert", api_debug_assert},
                                    {"box", api_debug_box}, {"line", api_debug_line}, {"point", api_debug_point},
                                    {"text", api_debug_text}, {"watch", api_debug_watch},
                                    {"record", api_debug_record}, {"fields", api_debug_fields},
                                    {"hooks", api_debug_hooks},   {"stats", api_debug_stats},
                                    {"mark", api_debug_mark},     {"measure", api_debug_measure},
                                    {"net", api_debug_net},       {nullptr, nullptr}};
  luaL_newlib(L, kDebug);
  lua_setfield(L, -2, "debug");
  overlay_api_register(L);   // (hod.overlay)
  g_lm_format_args = api_format_args;
#ifdef HOD_FORK_HOST
  values_open_lua(L);   // (api 2: hod.item, hod.character)
  lua_pushinteger(L, lua_api2(L) ? lm_of(L)->mod->api : 1);   // (the mod's own form)
#else
  lua_pushinteger(L, kApiVersion);
#endif
  lua_setfield(L, -2, "api");
  lua_setglobal(L, "hod");
}

// --- WebAssembly imports ("hod", §8.3) ------------------------------------------------------------------------------

m3ApiRawFunction(wapi_log) {
  m3ApiGetArg(int32_t, level);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  if (level < 0 || level > 3) m3ApiTrap("hod.log: level is 0-3 (debug, info, warn, error)");
  if (len < 0 || (size_t)len > kLogBytes) m3ApiTrap("hod.log: length over 4 KB");
  m3ApiCheckMem(p, (size_t)len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm_pay(runtime, (uint64_t)kLogNodeCost + (uint64_t)len / 16)) m3ApiTrap(wm_pay_trap(runtime));   // (v0.21 C)
  if (level == 0 && !wm->mod->debug) m3ApiSuccess();   // (debug lines: debug mode only)
  static const char* const kLevels[] = {"debug", "info", "warn", "error"};
  char buf[kLogBytes + 1];
  for (int32_t k = 0; k < len; k++) {
    unsigned char c = (unsigned char)p[k];
    buf[k] = (c < 0x20 && c != '\t') || c == 0x7f ? ' ' : (char)c;
  }
  buf[len] = 0;
  char cols[32];
  log_cols(cols, sizeof cols);
  mod_log_script(*wm->mod, "[%s] %.3f %s - wasm: %s", kLevels[level],
          g_log_t0 ? qpc_to_ms(qpc_now() - g_log_t0) / 1000.0 : 0.0, cols, buf);
  m3ApiSuccess();
}

// deferred(i32 handle or 0) -> i32: hod.deferred for WebAssembly (an unknown or stale handle: 1)
m3ApiRawFunction(wapi_deferred) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  uint64_t h = wh ? handle_of_wasm(wh) : 0;
  m3ApiReturn((wh && !h) ? 1 : api_is_deferred(h) ? 1 : 0);
}

m3ApiRawFunction(wapi_rand) {
  m3ApiReturnType(double);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(mod_rand(*wm->mod));
}

m3ApiRawFunction(wapi_rand_int) {
  m3ApiReturnType(double);
  m3ApiGetArg(double, a);
  m3ApiGetArg(double, b);
  // integers within ±2^53, a <= b
  if (!(a == std::floor(a)) || !(b == std::floor(b)) || !(a <= b) || std::fabs(a) > 9007199254740992.0 ||
      std::fabs(b) > 9007199254740992.0 || b - a >= 9007199254740992.0)
    m3ApiTrap("hod.rand_int: integers a <= b within 2^53");
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn((double)mod_rand_int(*wm->mod, (int64_t)a, (int64_t)b));
}

// --- WASM data reads (v0.7 E: into caller-supplied buffers; each returns the size needed and writes only when it fits)
// name: the data's name (≤40 bytes); path: a JSON pointer (RFC 6901, ≤4096 bytes: "" the top value, "/rod/2/power";
// array indexes from 0). Results: -1 when the name, the path or the kind doesn't match.
//   data(name, nlen, path, plen, buf, blen) -> i32      the value's JSON text (compact, members in file order)
//   data_num(name, nlen, path, plen) -> f64             a number (true 1, false 0), NaN otherwise
//   data_len(name, nlen, path, plen) -> i32             an array's or object's member count
//   data_str(name, nlen, path, plen, buf, blen) -> i32  a string's bytes (UTF-8, not quoted or escaped)
//   data_key(name, nlen, path, plen, i, buf, blen) -> i32  an object's i-th key (from 0, in key order)
// Work is charged to the entry's gas (v0.21 C: 8 per node, 1/16 per byte, 50 gas units per instruction).

static bool wd_pay(void* rt, uint64_t instr) { return wm_pay((IM3Runtime)rt, instr); }

// Resolves (name, path) to a node, or kNoNode; false when the gas ran out
static bool wd_find(IM3Runtime rt, const char* name, int32_t nl, const char* path, int32_t pl, uint32_t* out) {
  *out = kNoNode;
  if (!wm_pay(rt, (uint64_t)kDataNodeCost * 2 + (uint64_t)pl / 2)) return false;   // (a lookup per segment)
  WasmMod* wm = (WasmMod*)m3_GetUserData(rt);
  const DataSet* ds = wm->mod->data;
  int f = ds_file(ds, name, (size_t)nl);
  if (f >= 0) *out = ds_pointer(ds, ds->files[f].root, path, (size_t)pl);
  return true;
}

#ifdef HOD_FORK_HOST   // (an api 2 module asks for values: bh_values_api.h)
#define WD_VALUES \
  if (wasm_api2(runtime) && values_data_name(name, (size_t)nl)) m3ApiTrap("hod.data: items and characters hold this start's numbers: use item / character_value")
#else
#define WD_VALUES (void)0
#endif
#define WD_ARGS                                                                    \
  m3ApiGetArgMem(const char*, name);                                               \
  m3ApiGetArg(int32_t, nl);                                                        \
  m3ApiGetArgMem(const char*, path);                                               \
  m3ApiGetArg(int32_t, pl);                                                        \
  if (nl < 0 || nl > 40 || pl < 0 || pl > 4096) m3ApiTrap("hod.data: name over 40 bytes or path over 4096"); \
  m3ApiCheckMem(name, (size_t)nl);                                                 \
  m3ApiCheckMem(path, (size_t)pl);                                                 \
  WD_VALUES;                                                                       \
  uint32_t x;                                                                      \
  if (!wd_find(runtime, name, nl, path, pl, &x)) m3ApiTrap(wm_pay_trap(runtime));    \
  const DataSet* ds = ((WasmMod*)m3_GetUserData(runtime))->mod->data;

// Copies n bytes to buf when they fit (and pays for them); the result is n either way
#define WD_COPY(src, n)                                                            \
  do {                                                                             \
    if ((size_t)(n) <= (size_t)bl) {                                               \
      if (!wm_pay(runtime, (uint64_t)(n) / 16)) m3ApiTrap(wm_pay_trap(runtime));     \
      memcpy(buf, src, (size_t)(n));                                               \
    }                                                                              \
    m3ApiReturn((int32_t)(n));                                                     \
  } while (0)

m3ApiRawFunction(wapi_data) {
  m3ApiReturnType(int32_t);
  WD_ARGS;
  m3ApiGetArgMem(char*, buf);
  m3ApiGetArg(int32_t, bl);
  if (bl < 0) m3ApiTrap("hod.data: negative buffer length");
  m3ApiCheckMem(buf, (size_t)bl);
  if (x == kNoNode) m3ApiReturn(-1);
  size_t size = 0;
  if (!ds_json(ds, x, nullptr, &size, wd_pay, runtime)) m3ApiTrap(wm_pay_trap(runtime));
  if (size > 0x7FFFFFFF) m3ApiTrap("hod.data: value over 2 GB");
  if (size <= (size_t)bl && !ds_json(ds, x, buf, &size, wd_pay, runtime)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn((int32_t)size);
}

m3ApiRawFunction(wapi_data_num) {
  m3ApiReturnType(double);
  WD_ARGS;
  double v = std::nan("");
  if (x != kNoNode) {
    const DNode& n = ds->nodes[x];
    switch (dn_type(n)) {
      case DT_INT: v = (double)n.i; break;
      case DT_NUM: v = n.num; break;
      case DT_TRUE: v = 1; break;
      case DT_FALSE: v = 0; break;
      default: break;
    }
  }
  m3ApiReturn(v);
}

m3ApiRawFunction(wapi_data_len) {
  m3ApiReturnType(int32_t);
  WD_ARGS;
  int32_t r = -1;
  if (x != kNoNode && (dn_type(ds->nodes[x]) == DT_ARR || dn_type(ds->nodes[x]) == DT_OBJ)) r = (int32_t)ds->nodes[x].u.b;
  m3ApiReturn(r);
}

m3ApiRawFunction(wapi_data_str) {
  m3ApiReturnType(int32_t);
  WD_ARGS;
  m3ApiGetArgMem(char*, buf);
  m3ApiGetArg(int32_t, bl);
  if (bl < 0) m3ApiTrap("hod.data: negative buffer length");
  m3ApiCheckMem(buf, (size_t)bl);
  if (x == kNoNode || dn_type(ds->nodes[x]) != DT_STR) m3ApiReturn(-1);
  uint32_t sn;
  const char* s = ds_str(ds, ds->nodes[x].u.a, &sn);
  WD_COPY(s, sn);
}

m3ApiRawFunction(wapi_data_key) {
  m3ApiReturnType(int32_t);
  WD_ARGS;
  m3ApiGetArg(int32_t, i);
  m3ApiGetArgMem(char*, buf);
  m3ApiGetArg(int32_t, bl);
  if (bl < 0) m3ApiTrap("hod.data: negative buffer length");
  m3ApiCheckMem(buf, (size_t)bl);
  if (x == kNoNode || dn_type(ds->nodes[x]) != DT_OBJ || i < 0 || (uint32_t)i >= ds->nodes[x].u.b) m3ApiReturn(-1);
  uint32_t kn;
  const char* k = ds_str(ds, ds->nodes[ds->kids[ds->nodes[x].u.a + (uint32_t)i]].key, &kn);
  WD_COPY(k, kn);
}

#undef WD_ARGS
#undef WD_COPY

// --- WASM timers: after/every(f64 s, i32 fn) -> i32 id, cancel(i32 id) -> i32 (1: cancelled) ----------------------------
// fn is an index into the module's function table (a C function pointer); the callback is void(i32 id). A bad s,
// index or signature, or a timer past the most (the older proxy: 256; OpenHoD: the mod's 16 MB), traps (registration errors are fatal for WASM).
static M3Result wt_add(IM3Runtime runtime, double s, int32_t fn, bool every, int32_t* out) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  int64_t ticks = timer_ticks(s);
  if (ticks < 0) return every ? "hod.every: s must be from 1/60 s to a year" : "hod.after: s must be from 1/60 s to a year";
  IM3Function f = nullptr;
  if (fn < 0 || m3_GetTableFunction(&f, wm->module, (uint32_t)fn) || !f) return "hod.after/every: no function at that table index";
  if (m3_GetArgCount(f) != 1 || m3_GetArgType(f, 0) != c_m3Type_i32 || m3_GetRetCount(f) != 0)
    return "hod.after/every: the callback must be void(i32)";
  TimerSet& ts = wm->mod->timers;
  int slot = -1;
  wm_keep(wm, [&] { return (slot = timers_new_slot(ts, wm->mod->mem)) >= 0; });
  if (slot < 0) return ts.cap >= kMaxTimers ? "hod.after/every: more than 256 timers"
                                            : "hod.after/every: no memory left for another timer (the mod's 16 MB)";
  if (ts.next_id > 0x7FFFFFFFu) return "hod.after/every: out of timer ids";
  Timer& t = ts.t[slot];
  t = {};
  t.id = ts.next_id++;
  t.kind = TK_WASM;
  ts.any.store(true, std::memory_order_relaxed);
  t.stage = !wm->mod->loading;
  t.fn = f;
  t.wasm_mod = wm;
  t.due = ts.now + ticks;
  t.period = every ? ticks : 0;
  *out = (int32_t)t.id;
  return m3Err_none;
}

m3ApiRawFunction(wapi_after) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, s);
  m3ApiGetArg(int32_t, fn);
  int32_t id = 0;
  M3Result r = wt_add(runtime, s, fn, false, &id);
  if (r) m3ApiTrap(r);
  m3ApiReturn(id);
}

m3ApiRawFunction(wapi_every) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, s);
  m3ApiGetArg(int32_t, fn);
  int32_t id = 0;
  M3Result r = wt_add(runtime, s, fn, true, &id);
  if (r) m3ApiTrap(r);
  m3ApiReturn(id);
}

m3ApiRawFunction(wapi_cancel) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  TimerSet& ts = wm->mod->timers;
  if (ts.cap > 256 && !wm_pay(runtime, (uint64_t)ts.cap / 64)) m3ApiTrap(wm_pay_trap(runtime));
  int i = id > 0 ? timers_find(ts, (uint32_t)id) : -1;
  if (i < 0 || ts.t[i].kind != TK_WASM || ts.t[i].wasm_mod != wm) m3ApiReturn(0);
  timer_kill(ts, i);
  m3ApiReturn(1);
}

// --- WASM hod.shared: numbers and strings (tables are Lua-only) --------------------------------------------------------
//   shared_num(k, kl) -> f64             a number (true 1, false 0), NaN when missing or not a number
//   shared_set_num(k, kl, f64) -> i32    1 kept, 0 refused (the mod's 16 MB; the older proxy: 256 keys / 256 KB)
//   shared_str(k, kl, buf, bl) -> i32    a string's bytes (the size needed; written when it fits), -1 otherwise
//   shared_set_str(k, kl, p, pl) -> i32  1 kept, 0 refused (and for strings over 4 KB)
//   shared_del(k, kl) -> i32             1 when the key was there
//   shared_value(k, kl) -> i32           OpenHoD, api 2: an item, character or text as the module holds it, 0 otherwise
//   shared_set_value(k, kl, v) -> i32    the same kept: 1, 0 refused; a number that is none of them traps
// Keys are 1-64 bytes: a key length outside that traps.

#define WS_KEY                                                                    \
  m3ApiGetArgMem(const char*, k);                                                 \
  m3ApiGetArg(int32_t, kl);                                                       \
  if (kl < 1 || kl > (int32_t)kSharedKeyMax) m3ApiTrap("hod.shared: keys are 1-64 bytes"); \
  m3ApiCheckMem(k, (size_t)kl);                                                   \
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);                                \
  SharedStore& st = wm->mod->shared;

m3ApiRawFunction(wapi_shared_num) {
  m3ApiReturnType(double);
  WS_KEY;
  if (!wm_pay(runtime, kSharedEntryCost)) m3ApiTrap(wm_pay_trap(runtime));
  int i = shared_find(st, k, (size_t)kl);
  SVal v = {};
  uint32_t at = 0;
  double r = std::nan("");
  if (i >= 0 && sv_read(st.s[i].blob, st.s[i].blen, &at, &v))
    r = v.t == SV_INT ? (double)v.i : v.t == SV_NUM ? v.d : v.t == SV_TRUE ? 1 : v.t == SV_FALSE ? 0 : r;
  m3ApiReturn(r);
}

static int32_t ws_put(SharedStore& st, WasmMod* wm, const char* k, int32_t kl, uint8_t* blob, uint32_t n) {
  const char* why = nullptr;
  if (wm_keep(wm, [&] { return shared_put(st, *wm->mod, k, (size_t)kl, blob, n, &why); })) return 1;
  free(blob);
  return 0;
}

m3ApiRawFunction(wapi_shared_set_num) {
  m3ApiReturnType(int32_t);
  WS_KEY;
  m3ApiGetArg(double, d);
  if (!wm_pay(runtime, kSharedEntryCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint8_t* blob = (uint8_t*)malloc(9);
  if (!blob) m3ApiReturn(0);
  SBuf b = {blob, 0, 9, true};
  sb_num(b, d);
  m3ApiReturn(ws_put(st, wm, k, kl, blob, b.n));
}

m3ApiRawFunction(wapi_shared_str) {
  m3ApiReturnType(int32_t);
  WS_KEY;
  m3ApiGetArgMem(char*, buf);
  m3ApiGetArg(int32_t, bl);
  if (bl < 0) m3ApiTrap("hod.shared: negative buffer length");
  m3ApiCheckMem(buf, (size_t)bl);
  if (!wm_pay(runtime, kSharedEntryCost)) m3ApiTrap(wm_pay_trap(runtime));
  int i = shared_find(st, k, (size_t)kl);
  SVal v = {};
  uint32_t at = 0;
  if (i < 0 || !sv_read(st.s[i].blob, st.s[i].blen, &at, &v) || v.t != SV_STR) m3ApiReturn(-1);
  if (v.n <= (uint32_t)bl) {
    if (!wm_pay(runtime, v.n / 16)) m3ApiTrap(wm_pay_trap(runtime));
    memcpy(buf, v.s, v.n);
  }
  m3ApiReturn((int32_t)v.n);
}

m3ApiRawFunction(wapi_shared_set_str) {
  m3ApiReturnType(int32_t);
  WS_KEY;
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, pl);
  if (pl < 0) m3ApiTrap("hod.shared: negative length");
  m3ApiCheckMem(p, (size_t)pl);
  if (!wm_pay(runtime, kSharedEntryCost + (uint64_t)pl / 16)) m3ApiTrap(wm_pay_trap(runtime));
  if ((size_t)pl > kSharedStrMax) m3ApiReturn(0);
  uint8_t* blob = (uint8_t*)malloc(5 + (size_t)pl);
  if (!blob) m3ApiReturn(0);
  SBuf b = {blob, 0, 5 + (uint32_t)pl, true};
  sb_str(b, p, (uint32_t)pl);
  m3ApiReturn(ws_put(st, wm, k, kl, blob, b.n));
}

m3ApiRawFunction(wapi_shared_del) {
  m3ApiReturnType(int32_t);
  WS_KEY;
  int i = shared_find(st, k, (size_t)kl);
  if (i < 0) m3ApiReturn(0);
  shared_drop(st, *wm->mod, i);
  m3ApiReturn(1);
}

#ifdef HOD_FORK_HOST
m3ApiRawFunction(wapi_shared_value) {
  m3ApiReturnType(int32_t);
  WS_KEY;
  if (!wasm_api2(runtime)) m3ApiTrap("hod.shared_value: for api 2 mods");
  if (!wm_pay(runtime, kSharedEntryCost)) m3ApiTrap(wm_pay_trap(runtime));
  int i = shared_find(st, k, (size_t)kl);
  SVal v = {};
  uint32_t at = 0;
  if (i < 0 || !sv_read(st.s[i].blob, st.s[i].blen, &at, &v) || v.t != SV_VALUE) m3ApiReturn(0);
  const uint64_t h = (uint64_t)v.i;
  m3ApiReturn(handle_kind(h) == K_TEXT ? (int32_t)handle_gen(h) : value_to_wasm(h));
}
m3ApiRawFunction(wapi_shared_set_value) {
  m3ApiReturnType(int32_t);
  WS_KEY;
  m3ApiGetArg(int32_t, w);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.shared_set_value: for api 2 mods");
  const uint64_t h = wasm_text_ok(*wm->mod, (uint32_t)w) ? handle_pack(K_TEXT, 1, (uint32_t)w) : value_of_wasm(w);
  if (!h) m3ApiTrap("hod.shared_set_value: the value is an item, a character or a text, not a number");
  if (!wm_pay(runtime, kSharedEntryCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint8_t* blob = (uint8_t*)malloc(9);
  if (!blob) m3ApiReturn(0);
  SBuf b = {blob, 0, 9, true};
  sb_value(b, h);
  m3ApiReturn(ws_put(st, wm, k, kl, blob, b.n));
}
#endif

#undef WS_KEY

// --- WASM events: on(name_ptr, len, fn, order) -> i32 -----------------------------------------------------------------
// fn: a table index. frame/tick callbacks are void(i32 player, f64 dt) (player 0: the global frame), stage_start and
// stage_end void(). Only in hod_init or inside this module's stage_start handlers (those last until stage_end);
// order -1000000..1000000; the older proxy: 64 registrations per mod with its Lua ones. Other events: not for WASM in this build (a
// trap, as is any refusal: registration errors are fatal for WASM). The answered events (hurt, attack, mp_gain,
// mastery, input) give their answer through hod.answer inside the handler (parity stage 5); net handlers come from
// net_on (hod.net.on's form).
// One registration (on / net_on): nullptr, or the trap's message (logged details first)
static const char* wasm_on_add(WasmMod* wm, uint8_t ev, const char* ev_name, const char* sig, int32_t fn, int32_t order,
                               uint16_t net_tag) {
  if (order < -1000000 || order > 1000000) return "hod.on: order must be from -1000000 to 1000000";
  IM3Function f = nullptr;
  if (fn < 0 || m3_GetTableFunction(&f, wm->module, (uint32_t)fn) || !f) return "hod.on: no function at that table index";
  bool ok = (sig[0] == 'v' ? m3_GetRetCount(f) == 0 : m3_GetRetCount(f) == 1 && m3_GetRetType(f, 0) == c_m3Type_i32);
  uint32_t argc = (uint32_t)strlen(sig) - 3;
  ok = ok && m3_GetArgCount(f) == argc;
  for (uint32_t i = 0; ok && i < argc; i++)
    ok = m3_GetArgType(f, i) == (sig[2 + i] == 'F' ? c_m3Type_f64 : c_m3Type_i32);
  if (!ok) {
    mod_log(*wm->mod, "hod.on: a %s handler must be %s", ev_name, ev == EV_HIT ? "v(iiFi) or v(iiFii)" : sig);
    return "hod.on: the handler's signature doesn't fit the event";
  }
  if (wm->nhandlers >= kMaxWasmHandlers || wm->mod->nhandlers >= kMaxHandlers) return "hod.on: more than 64 handlers";
  if (!array_room(wm->handlers, wm->handlers_cap, wm->nhandlers + 1)) return "hod.on: no memory for the handler";
  int at = wm->nhandlers;
  while (at > 0 && wm->handlers[at - 1].order > order) at--;   // (stable: equal orders keep their seq order)
  memmove(&wm->handlers[at + 1], &wm->handlers[at], sizeof(WasmHandler) * (size_t)(wm->nhandlers - at));
  wm->handlers[at] = {ev, !wm->mod->loading, order, wm->mod->reg_seq++, f, net_tag};
  wm->event_mask |= 1ull << ev;
  wm->nhandlers++;
  wm->mod->nhandlers++;
  heard_changed(wm->mod);
  return nullptr;
}
m3ApiRawFunction(wapi_on) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, fn);
  m3ApiGetArg(int32_t, order);
  if (len < 1 || len > 32) m3ApiTrap("hod.on: an event name of 1-32 bytes");
  m3ApiCheckMem(name, (size_t)len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->mod->loading && !wm->reg_open) m3ApiTrap("hod.on: only in hod_init or in stage_start");
  char ev_name[33];
  memcpy(ev_name, name, (size_t)len);
  ev_name[len] = 0;
  uint8_t ev = event_of(ev_name);
  // (the events WebAssembly takes and their signatures: 'i' i32, 'F' f64; the result first, 'v' none. Players are
  // WASM handles (wasm_handle), 0 = nil)
  static const struct {
    uint8_t ev;
    const char* sig;
  } kSigs[] = {{EV_FRAME, "v(iF)"},   {EV_TICK, "v(iF)"},          {EV_BEFORE_UPDATE, "v(iF)"}, {EV_AFTER_UPDATE, "v(iF)"},
               {EV_STAGE_START, "v()"}, {EV_STAGE_END, "v()"},      {EV_EQUIP, "v(iii)"},       {EV_ANIM, "v(iiii)"},
               {EV_MENU, "v(ii)"},     {EV_CAST, "i(iiii)"},        {EV_CAST_PRELOAD, "i(iii)"},
               {EV_STORE, "v(i)"},     {EV_ITEM_USE, "i(iiii)"},    {EV_PICKUP, "i(iiiFFi)"},
               {EV_CAST_FIRE, "v(iiiiFFi)"}, {EV_HURTBOX_TOUCH, "v(iii)"},
               {EV_THINK, "v(iF)"},     {EV_DYING, "i(i)"},          {EV_SHOT_THINK, "v(iF)"},   // (parity stage 3)
               {EV_SPAWN, "v(i)"},      {EV_REMOVE, "v(i)"},         {EV_DEATH, "v(i)"},          {EV_REVIVE, "v(i)"},
               {EV_HIT, "v(iiFi)"},     {EV_CHARACTER_SPAWN, "v(i)"}, {EV_STATE_ENTER, "v(ii)"},
               {EV_STATE_EXIT, "v(ii)"}, {EV_LAND, "v(i)"},          {EV_DISPLAY, "v(iiii)"},     // (stage 4)
               {EV_HURT, "v(iiFiii)"},  {EV_ATTACK, "v(ii)"},       {EV_MP_GAIN, "v(iFi)"},      {EV_MASTERY, "v(iiii)"},    {EV_SUBWEAPON_COST, "v(iiF)"},
               {EV_INPUT, "v(iiii)"},   {EV_DRAW_BODY, "v(iii)"},   // (stage 5)
#ifdef HOD_FORK_HOST
               // (OpenHoD level events: room_changed(player, room, from), boss_defeated(enemy), stage_cleared(how:
               //  0 boss, 1 rules, 2 script), gimmick(gimmick, message: 0 trigger, 1 on, 2 off, sender or 0))
               {EV_ROOM_CHANGED, "v(iii)"}, {EV_BOSS_DEFEATED, "v(i)"}, {EV_STAGE_CLEARED, "v(i)"},
               {EV_GIMMICK, "v(iii)"},
               {EV_BOSS_ROOM, "v(ii)"},   // (boss_room(room, state: 0 fight, 1 done))
               // (grabbed, thrown(player, enemy), throw_land(.., surface: 0 floor, 1 wall, 2 ceiling),
               //  throw_hit(.., target), grab_end(.., reason 0-11: bh_grab.h); an enemy that is gone: 0)
               {EV_GRABBED, "v(ii)"}, {EV_THROWN, "v(ii)"}, {EV_THROW_LAND, "v(iii)"}, {EV_THROW_HIT, "v(iii)"},
               {EV_GRAB_END, "v(iii)"},
#endif
              };
  const char* sig = nullptr;
  for (const auto& s : kSigs)
    if (s.ev == ev) sig = s.sig;
  if (ev == EV_HIT) {   // (hit takes either form: v(iiFi), or v(iiFii) with the strike that made it or 0; parity 2a)
    IM3Function hf = nullptr;
    if (fn >= 0 && !m3_GetTableFunction(&hf, wm->module, (uint32_t)fn) && hf && m3_GetArgCount(hf) == 5) sig = "v(iiFii)";
  }
  if (!sig)
    m3ApiTrap("hod.on: WebAssembly takes frame, tick, before_update, after_update, stage_start, stage_end, equip, anim, "
              "menu, cast, cast_preload, cast_fire, store, item_use, pickup, think, dying, shot_think, spawn, remove, death, "
              "revive, hit, character_spawn, state_enter, state_exit, land, display, hurt, attack, mp_gain, mastery, subweapon_cost, input, "
              "hurtbox_touch and draw_body in this engine build (net: net_on; OpenHoD also room_changed, boss_defeated, "
              "stage_cleared, gimmick, boss_room, grabbed, thrown, throw_land, throw_hit and grab_end)");
  // (the Lua hod.on's refusals, the same rules)
  if ((ev == EV_STATE_ENTER || ev == EV_STATE_EXIT) && !wm->mod->nchars)
    m3ApiTrap("hod.on: state hooks are in this engine build for a mod's host characters only");
  if ((ev == EV_THINK || ev == EV_DYING) && !enemy_mod_has_any(wm->mod->index))
    m3ApiTrap("hod.on: this mod declares no enemies (behaviour.txt enemy lines)");
  if (ev == EV_SHOT_THINK && !enemy_mod_has_any(wm->mod->index, true))
    m3ApiTrap("hod.on: this mod declares no shots (behaviour.txt shot lines)");
  if (ev == EV_DRAW_BODY && !wm->mod->loading)   // (its draw hooks are installed at boot only for mods that use it)
    m3ApiTrap("hod.on: draw_body only in hod_init");
  if (const char* e = wasm_on_add(wm, ev, ev_name, sig, fn, order, 0)) m3ApiTrap(e);
  m3ApiReturn(1);
}
// on_miss(name_ptr, len, fn, order, miss) -> i32: on for cast, item_use and pickup with Lua's miss= (parity 2d): the
// answer when the handler can't run (its mod's lock busy, or the run trapped): 0 native, 1 handled, 2 refuse. In
// hod_init only (as Lua's "miss= only while the mod loads"); other events or values trap. The signature is on's.
m3ApiRawFunction(wapi_on_miss) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, fn);
  m3ApiGetArg(int32_t, order);
  m3ApiGetArg(int32_t, miss);
  if (len < 1 || len > 32) m3ApiTrap("hod.on_miss: an event name of 1-32 bytes");
  m3ApiCheckMem(name, (size_t)len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->mod->loading) m3ApiTrap("hod.on_miss: only in hod_init");
  char ev_name[33];
  memcpy(ev_name, name, (size_t)len);
  ev_name[len] = 0;
  uint8_t ev = event_of(ev_name);
  const char* sig = ev == EV_CAST ? "i(iiii)" : ev == EV_ITEM_USE ? "i(iiii)" : ev == EV_PICKUP ? "i(iiiFFi)" : nullptr;
  if (!sig) m3ApiTrap("hod.on_miss: for cast, item_use and pickup only");
  if (miss < CAST_NATIVE || miss > CAST_REFUSE) m3ApiTrap("hod.on_miss: miss is 0 native, 1 handled or 2 refuse");
  if (const char* e = wasm_on_add(wm, ev, ev_name, sig, fn, order, 0)) m3ApiTrap(e);
  uint32_t seq = wm->mod->reg_seq - 1;   // (the entry wasm_on_add just wrote)
  for (int h = 0; h < wm->nhandlers; h++)
    if (wm->handlers[h].seq == seq) wm->handlers[h].miss = (uint8_t)miss;
  if (miss != CAST_NATIVE) {   // (at load only, one thread: the entry is complete before the count publishes it)
    LONG k = wm->nmisses;
    if (!wm->misses.at((size_t)k)) m3ApiTrap("hod.on_miss: no memory for the handler");
    wm->misses[k] = {order, seq, (uint8_t)miss, ev};
    InterlockedExchange(&wm->nmisses, k + 1);
  }
  m3ApiReturn(1);
}
// net_on(name_ptr, len, fn, order) -> i32: hod.net.on's form. fn void(i32 sender, i32 value): the mod's own messages of
// that name (bh_net.h's tags; ev_wasm_run checks them), as the Lua handlers' net filter
m3ApiRawFunction(wapi_net_on) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, fn);
  m3ApiGetArg(int32_t, order);
  if (len < 1 || len > 40) m3ApiTrap("hod.net_on: the name must be [a-z0-9_-], 1-40 characters");
  m3ApiCheckMem(name, (size_t)len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->mod->loading && !wm->reg_open) m3ApiTrap("hod.net_on: only in hod_init or in stage_start");
  if (!net_name_ok(name, (size_t)len)) m3ApiTrap("hod.net_on: the name must be [a-z0-9_-], 1-40 characters");
  if (const char* e = wasm_on_add(wm, EV_NET, "net", "v(ii)", fn, order, (uint16_t)net_name_tag(name, (size_t)len)))
    m3ApiTrap(e);
  dnet_name_add(*wm->mod, name, (size_t)len);   // (hod.debug.net's lines name it)
  m3ApiReturn(1);
}
// answer(key_ptr, len, f64 value) -> i32: an answered event's answer, the Lua table's fields one call each (hurt:
// amount, cancel, strip_status, absorb; attack: add_elements, scale, cancel; mp_gain: amount; mastery: points; input:
// buttons, pressed, released, consume; masks as numbers, booleans 0 / 1). Only inside such a handler; taken when the
// handler ends cleanly. 1 taken, 0 a value the event ignores (as Lua's), a key the event lacks traps.
m3ApiRawFunction(wapi_answer) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, key);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(double, v);
  if (len < 1 || len > 32) m3ApiTrap("hod.answer: a key of 1-32 bytes");
  m3ApiCheckMem(key, (size_t)len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->ans_fn || !wm->ans_st)
    m3ApiTrap("hod.answer: only inside a hurt, attack, mp_gain, mastery, subweapon_cost or input handler");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  int r = wm->ans_fn(wm->ans_st, key, (size_t)len, v, (int)wm->mod->index);
  if (r < 0) m3ApiTrap("hod.answer: not an answer of this event");
  m3ApiReturn(r);
}

// --- WASM debugging: debug_on() -> i32; debug_assert(i32 cond, ptr, len): in debug mode a false cond traps with the
// message (fails the mod closed); off debug mode a no-op
m3ApiRawFunction(wapi_debug_on) {
  m3ApiReturnType(int32_t);
  m3ApiReturn(((WasmMod*)m3_GetUserData(runtime))->mod->debug ? 1 : 0);
}

m3ApiRawFunction(wapi_debug_assert) {
  m3ApiGetArg(int32_t, cond);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->mod->debug || cond) m3ApiSuccess();
  if (len < 0 || len > 200) len = 0;
  m3ApiCheckMem(p, (size_t)len);
  char m[256];
  snprintf(m, sizeof m, "hod.debug.assert: %.*s", (int)len, len ? p : "assertion failed");
  for (char* q = m; *q; q++)
    if ((unsigned char)*q < 0x20) *q = ' ';
  mod_log(*wm->mod, "%s", m);
  m3ApiTrap("hod.debug.assert failed");
}

// The loader's import binder: links what the module imports; an import of anything else fails at compile (wasm3:
// "missing imported function") when called, so the module is refused at load
static bool api_link_wasm(WasmMod* wm, void*) {
  static const WasmImport kImps[] = {{"log", "v(i*i)", &wapi_log},          {"rand", "F()", &wapi_rand},
                              {"rand_int", "F(FF)", &wapi_rand_int},  {"data", "i(*i*i*i)", &wapi_data},
                              {"data_num", "F(*i*i)", &wapi_data_num}, {"data_len", "i(*i*i)", &wapi_data_len},
                              {"data_str", "i(*i*i*i)", &wapi_data_str}, {"data_key", "i(*i*ii*i)", &wapi_data_key},
                              {"after", "i(Fi)", &wapi_after},         {"every", "i(Fi)", &wapi_every},
                              {"cancel", "i(i)", &wapi_cancel},        {"shared_num", "F(*i)", &wapi_shared_num},
                              {"shared_set_num", "i(*iF)", &wapi_shared_set_num},
                              {"shared_str", "i(*i*i)", &wapi_shared_str},
                              {"shared_set_str", "i(*i*i)", &wapi_shared_set_str},
                              {"shared_del", "i(*i)", &wapi_shared_del},
                              {"debug_on", "i()", &wapi_debug_on},     {"debug_assert", "v(i*i)", &wapi_debug_assert},
                              {"debug_box", "i(FFFFiiF)", &wapi_debug_box}, {"debug_line", "i(FFFFiiF)", &wapi_debug_line},
                              {"debug_point", "i(FFiiF)", &wapi_debug_point},
                              {"debug_text", "i(FF*iiiF)", &wapi_debug_text},
                              {"debug_watch", "i(*i*i)", &wapi_debug_watch}, {"watch", "i(*i*i)", &wapi_watch},
                              {"debug_record", "i(i*ii)", &wapi_debug_record},
                              {"debug_fields", "i(i*i)", &wapi_debug_fields},
                              {"debug_hooks", "i(*i*i)", &wapi_debug_hooks},
                              {"debug_stats", "i(*i)", &wapi_debug_stats},
                              {"debug_mark", "i(*i)", &wapi_debug_mark},
                              {"debug_measure", "F(*i)", &wapi_debug_measure},
                              {"debug_net", "i(i)", &wapi_debug_net}, {"cpu_ms", "F()", &wapi_cpu_ms},
                              {"on", "i(*iii)", &wapi_on},             {"deferred", "i(i)", &wapi_deferred},
                              {"claim_skill", "i(iiiFii)", &wapi_claim_skill},
                              {"damage_rule", "i(iiiiFiFi)", &wapi_damage_rule},
                              {"attack_rule", "i(iiiFi)", &wapi_attack_rule},
                              {"modifier", "i(iiiFFFi)", &wapi_modifier},
                              {"set_modifier", "i(iFF)", &wapi_set_modifier}, {"withdraw", "i(i)", &wapi_withdraw},
                              {"modifier_limits", "i(iFF)", &wapi_modifier_limits},
                              {"damage_rule_ex", "i(iiiiFiFiiF)", &wapi_damage_rule_ex},
                              {"attack_rule_ex", "i(iiFiFi)", &wapi_attack_rule_ex},
                              {"modifier_round", "i(ii)", &wapi_modifier_round},
                              {"claim_skill_character", "i(i*i)", &wapi_claim_skill_character},
                              {"rule_uses", "i(i)", &wapi_rule_uses},
                              {"body_override", "i(iii*i)", &wapi_body_override},
                              {"body_override_palette", "i(iii*i*i)", &wapi_body_override_palette},
                              {"body_override_tint", "i(iii*i*i*iF)", &wapi_body_override_tint},
                              {"get_num", "F(i*i)", &wapi_get_num},     {"heal", "i(iF)", &wapi_heal},
                              {"add_mastery", "i(iiii)", &wapi_add_mastery}, {"equip", "i(iii)", &wapi_equip},
                              {"drain_hp", "i(iF)", &wapi_drain_hp}, {"clear_enemy_shots", "i(iiii)", &wapi_clear_enemy_shots},
                              {"hurt_self", "i(iFii)", &wapi_hurt_self},
                              {"skill_power", "F(iiii)", &wapi_skill_power}, {"sprite", "i(*i)", &wapi_sprite},
                              {"sprite_ready", "i(i)", &wapi_sprite_ready}, {"frame_rect", "i(ii*)", &wapi_frame_rect},
                              {"draw", "i(iiFFFFFFii)", &wapi_draw},  {"draw_quads", "i(ii*ii)", &wapi_draw_quads},
                              {"texture", "i(*i*)", &wapi_texture},
                              {"draw_placed", "i(iiFFFFFFiiFi)", &wapi_draw_placed},
                              {"draw_quads_placed", "i(ii*iiFi)", &wapi_draw_quads_placed},
                              {"draw_layer", "i(iiFFFFFFiiFi)", &wapi_draw_layer},
                              {"draw_quads_layer", "i(ii*iiFi)", &wapi_draw_quads_layer},
                              {"draw_palette", "i(iiFFFFFFiiFii*i)", &wapi_draw_palette},
                              {"draw_quads_palette", "i(ii*iiFii*i)", &wapi_draw_quads_palette},
                              {"body_sprite", "i(i)", &wapi_body_sprite},
                              {"players", "i(*i)", &wapi_players},     {"spend_mp", "i(iF)", &wapi_spend_mp},
                              {"restore_mp", "i(iF)", &wapi_restore_mp}, {"floor_push", "F(FF)", &wapi_floor_push},
                              {"wall", "i(FF)", &wapi_wall},           {"stage_size", "i(*)", &wapi_stage_size},
                              {"camera", "i(*)", &wapi_camera},
                              {"bytes_len", "i(*i)", &wapi_bytes_len}, {"bytes_read", "i(*ii*i)", &wapi_bytes_read},
                              {"sound", "i(*iFF)", &wapi_sound}, {"sound_everywhere", "i(*i)", &wapi_sound_everywhere}, {"sound_bank", "i(*i*i)", &wapi_sound_bank},
                              {"sound_play", "i(*iFF)", &wapi_sound_play}, {"stop_sound", "i(i)", &wapi_stop_sound},   // (v0.45 small calls)
                              {"sound_playing", "i(i)", &wapi_sound_playing}, {"actors", "i(i*i)", &wapi_actors},
                              {"preload_shot", "i(ii)", &wapi_preload_shot},
                              {"music", "i(*i)", &wapi_music}, {"music_now", "i(*i)", &wapi_music_now},
                              {"voice_language", "i(*ii)", &wapi_voice_language},
                              {"stage", "i(*i)", &wapi_stage},
                              {"net_send", "i(i*ii)", &wapi_net_send}, {"strike", "i(iFFFFFiFiFi)", &wapi_strike},
                              {"strike_touched", "i(i)", &wapi_strike_touched},
                              {"guard_box", "i(i*)", &wapi_guard_box}, {"hurtbox", "i(iiFFFFFFFF)", &wapi_hurtbox}, {"hurtbox_touch", "i(iFFFFiF)", &wapi_hurtbox_touch}, {"nearest_enemy", "i(FFF*)", &wapi_nearest_enemy},
                              {"strike_target", "i(iFFFFFiFiFiF)", &wapi_strike_target},
                              {"strike_ex", "i(iFFFFFiFiFiF)", &wapi_strike_ex},   // (v0.73: status_seconds)
                              {"enemy_fill", "i(iiF)", &wapi_enemy_fill},   // (v0.72)
                              {"body_history", "i(ii*)", &wapi_body_history},
                              {"menu_text", "i(*i*i)", &wapi_menu_text},
                              {"weapon_clip", "i(iii)", &wapi_weapon_clip},
                              {"anchor", "i(iFFF)", &wapi_anchor},
                              {"item_text", "i(ii)", &wapi_item_text}, {"menu_footer", "i(iii)", &wapi_menu_footer},
                              {"item_name", "i(ii)", &wapi_item_name}, {"item_name_text", "i(i*i)", &wapi_item_name_text},
                              {"menu_value", "i(*iiii)", &wapi_menu_value},
                              {"menu_draw", "i(i*iiiFFiiFFFFiF)", &wapi_menu_draw}, {"menu_draw_clear", "i(i)", &wapi_menu_draw_clear},
                              {"menu_palette", "i(ii*i)", &wapi_menu_palette},
                              {"input_suppress", "i(iii)", &wapi_input_suppress},
                              {"input_history", "i(i*i)", &wapi_input_history},
                              {"input_inject", "i(iii)", &wapi_input_inject}, {"trace", "i(i*ii)", &wapi_trace},
                              {"input_hold_for", "i(iiiii*i)", &wapi_input_hold_for},
                              {"input_release", "i(i)", &wapi_input_release},
                              {"solid_box", "i(iFFFFi)", &wapi_solid_box}, {"solid_clear", "i(iFFFF)", &wapi_solid_clear},
                              {"solid_box_shape", "i(iFFFFii)", &wapi_solid_box_shape},
                              {"cell", "i(FF)", &wapi_cell},
                              {"ceiling_push", "F(FF)", &wapi_ceiling_push},   // (Lua/WASM parity, 2026-12-03)
                              {"key", "i(*i)", &wapi_key}, {"collision_boxes", "i(*i)", &wapi_collision_boxes},
                              {"cells", "i(FFFF*i*)", &wapi_cells}, {"cell_runs", "i(FFFF**i)", &wapi_cell_runs},
                              {"cell_mask", "i(FF*)", &wapi_cell_mask}, {"ray_cell", "i(FFFF*i*)", &wapi_ray_cell},
                              // (parity stage 2: the host-character calls; get_num reads host fields too)
                              {"set", "i(i*iF)", &wapi_char_set}, {"character", "i(i*i)", &wapi_character},
                              {"grounded", "i(i)", &wapi_grounded}, {"native_off", "i(i*ii)", &wapi_native_off},
                              {"motion_map", "i(i*i)", &wapi_motion_map},
                              {"mute_native_voice", "i(ii)", &wapi_mute_native_voice},
                              // (parity stage 3: the mod's own enemies and shots)
                              {"enemy_move", "i(iFF)", &wapi_enemy_move}, {"enemy_kill", "i(i)", &wapi_enemy_kill},
                              {"enemy_path", "i(iFi*)", &wapi_enemy_path},
                              {"enemy_boss_start", "i(i)", &wapi_enemy_boss_start},
                              {"enemy_shot", "i(iiiFFFii)", &wapi_enemy_shot},
                              {"enemy_sprite", "i(iiiiii)", &wapi_enemy_sprite},
                              {"shot_move", "i(iFF)", &wapi_shot_move}, {"shot_place", "i(iFF)", &wapi_shot_place},
                              {"shot_end", "i(ii)", &wapi_shot_end}, {"shot_mode", "i(ii)", &wapi_shot_mode},
                              {"shot_keep", "i(ii)", &wapi_shot_keep},
                              {"shot_sprite", "i(iiiiiFFF)", &wapi_shot_sprite},
                              {"spawn_shot", "i(iiiFFii)", &wapi_spawn_shot}, {"shot_owner", "i(i)", &wapi_shot_owner},
                              {"is_host", "i()", &wapi_is_host}, {"owns", "i(i)", &wapi_owns}, {"decl_id", "i(i*i)", &wapi_decl_id}, {"kind", "i(i)", &wapi_kind}, {"net_on", "i(*iii)", &wapi_net_on}, {"answer", "i(*iF)", &wapi_answer},
                              {"enemy_boxes", "i(FFFFi*i)", &wapi_enemy_boxes}, {"owned", "i(iii)", &wapi_owned}, {"saved_equip", "i(ii)", &wapi_saved_equip}, {"mastery", "i(iiii)", &wapi_mastery},
                              {"has_status", "i(ii)", &wapi_has_status}, {"cure_status", "i(ii)", &wapi_cure_status},
                              {"add_status", "i(iiF)", &wapi_add_status},
                              {"cast_skill", "i(iiiiFFi)", &wapi_cast_skill}, {"soul_orb", "i(iiFF)", &wapi_soul_orb},
                              {"exists", "i(i)", &wapi_exists},
                              {"store_ready", "i()", &wapi_store_ready}, {"store_get", "i(*i*i)", &wapi_store_get},
                              {"store_set", "i(*i*i)", &wapi_store_set}, {"store_keys", "i(*i)", &wapi_store_keys},
                              {"store_clear", "i()", &wapi_store_clear}, {"store_version", "i()", &wapi_store_version},
                              {"store_set_version", "i(i)", &wapi_store_set_version},
                              {"store_status", "i()", &wapi_store_status}, {"store_flush", "i()", &wapi_store_flush},
                              {"store_size", "i(*)", &wapi_store_size}, {"store_writable", "i()", &wapi_store_writable},
                              {"hod_state", "i(*iiiii)", &wapi_hod_state},   // (host characters, v0.23)
                              {"set_state", "i(i*ii)", &wapi_char_set_state},
                              {"play_motion", "i(i*i)", &wapi_char_play_motion}, {"facing", "i(ii)", &wapi_char_facing},
                              {"reset_attack", "i(i)", &wapi_char_reset_attack},   // (v0.61)
                              {"is_replay", "i()", &wapi_char_is_replay}, {"mirror", "i(iii)", &wapi_char_mirror}, {"stream", "i(ii)", &wapi_char_stream}, {"streamed", "i(i*)", &wapi_char_streamed},
                              {"mirrored", "i(i*)", &wapi_char_mirrored},
                              {"draw_pivot", "i(iiFFFFFFiiFii*iii)", &wapi_draw_pivot},   // (parity 2c)
                              {"on_miss", "i(*iiii)", &wapi_on_miss},   // (parity 2d)
#ifdef HOD_FORK_HOST
                              // (OpenHoD only: enemies spawned at run time, src/hod/behaviour/bh_spawn.h)
                              {"spawn_enemy", "i(*iFFii)", &wapi_spawn_enemy}, {"spawned", "i(i)", &wapi_spawned},
                              {"enemy_info", "i(i*i)", &wapi_enemy_info},   // (bh_enemyinfo.h)
                              {"grab", "i(iiiFFFFi)", &wapi_grab}, {"grab_offset", "i(iFF)", &wapi_grab_offset},   // (bh_grab.h)
                              {"throw_held", "i(i*i)", &wapi_throw_held}, {"release_held", "i(i)", &wapi_release_held},
                              {"held", "i(i*)", &wapi_held}, {"things", "i(FFFF*i)", &wapi_things},
                              // (script values, api 2: bh_values_api.h)
                              {"item", "i(*i)", &wapi_item}, {"character_value", "i(*i)", &wapi_character_value},
                              {"value_str", "i(i*i*i)", &wapi_value_str}, {"text", "i(*i)", &wapi_text},
                              {"stage_uuid", "i(*i)", &wapi_stage_uuid}, {"shot", "i(*i)", &wapi_shot},
                              {"item_text_str", "i(i*i)", &wapi_item_text_str},
                              {"net_send_num", "i(i*iF)", &wapi_net_send_num}, {"net_missed", "i()", &wapi_net_missed}, {"net_send_str", "i(i*i*i)", &wapi_net_send_str},
                              {"arg_type", "i(i)", &wapi_arg_type}, {"arg_num", "F(i)", &wapi_arg_num}, {"arg_str", "i(i*i)", &wapi_arg_str},
                              {"mirror_num", "i(iFF)", &wapi_char_mirror_num}, {"mirrored_num", "i(i*)", &wapi_char_mirrored_num},
                              {"stream_num", "i(iF)", &wapi_char_stream_num}, {"streamed_num", "i(i*)", &wapi_char_streamed_num},
                              {"shared_value", "i(*i)", &wapi_shared_value}, {"shared_set_value", "i(*ii)", &wapi_shared_set_value},
#endif
                              {"modify_item", "i(iiii)", &wapi_modify_item}};   // (v0.41 hod.modify_item)
  g_wasm_imps = kImps, g_wasm_nimps = (int)(sizeof kImps / sizeof kImps[0]);   // (the AOT tier's table, bh_wasm.h)
  for (const WasmImport& i : kImps) {
    M3Result r = m3_LinkRawFunction(wm->module, "hod", i.name, i.sig, i.fn);
    if (!r && (i.fn == &wapi_body_override || i.fn == &wapi_body_override_palette || i.fn == &wapi_body_override_tint))
      wm->mod->rules.wants_body = true;   // (it imports it: the draw hooks)
    if (!r && i.fn == &wapi_strike) g_wants_strikes.store(true);   // (the strike thunks and the collision lock)
    if (!r && i.fn == &wapi_strike_ex) g_wants_strikes.store(true);   // (v0.73: the same)
    if (!r && i.fn == &wapi_enemy_fill) g_wants_fill.store(true);   // (v0.72: the sprite draw hook at boot)
    if (!r && i.fn == &wapi_guard_box) g_wants_guard.store(true);
    if (!r && i.fn == &wapi_hurtbox) g_wants_hurtbox.store(true);
    if (!r && i.fn == &wapi_hurtbox_touch) g_wants_hurtbox.store(true), g_wants_colview.store(true);   // (the capture)   // (the box 0 row at 823C4C40, at boot)
    if (!r && i.fn == &wapi_nearest_enemy) g_wants_targets.store(true);
    if (!r && i.fn == &wapi_strike_target) g_wants_strikes.store(true), g_wants_boxes.store(true);   // (G11)
    if (!r && i.fn == &wapi_enemy_boxes) g_wants_boxes.store(true);   // (G3: the box table at 823C4C40)
#ifdef HOD_FORK_HOST
    if (!r && i.fn == &wapi_enemy_info) g_wants_boxes.store(true), g_wants_sizes.store(true);   // (its size)
    if (!r && i.fn == &wapi_grab)   // (its damage, and the size of what flies)
      g_wants_strikes.store(true), g_wants_boxes.store(true), g_wants_sizes.store(true);
#endif
    if (!r && i.fn == &wapi_collision_boxes) g_wants_colview.store(true);   // (the capture rows at boot, as Lua's)
    if (!r && i.fn == &wapi_body_history) g_wants_history.store(true);   // (G6: the player updates record)
    if (!r && i.fn == &wapi_weapon_clip) g_wants_wclip.store(true);   // (the clip hooks at boot)
    if (!r && i.fn == &wapi_menu_palette) g_wants_menupal.store(true);   // (the palette lookup hook at boot)
    if (!r && i.fn == &wapi_body_sprite) g_wants_body_art.store(true);   // (the owner-draw hook without a sprite file)
    if (!r && i.fn == &wapi_hurt_self) g_wants_self_hurt.store(true);   // (the HP clamp hook at boot)
    if (r && r != m3Err_functionLookupFailed) {
      snprintf(wm->last_error, sizeof wm->last_error, "hod.%s: %s", i.name, r);
      return false;
    }
  }
  return true;
}

}  // namespace bh
