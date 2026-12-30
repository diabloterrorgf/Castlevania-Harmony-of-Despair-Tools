// bh_things.h: a level's own things for scripts (OpenHoD only, Lua; feature "maker-objects"; HoD Tools
// docs/research/OPENHOD_GRAB_OBJECTS.md). Included by bh_host.cpp behind bh_enemyinfo.h; bh_api.h declares and registers the
// functions under HOD_FORK_HOST.
//
//   hod.pick_up_hint(p) -> "shown" | "busy" | nil   the game's own button prompt with "Pick up" at this PC's player (things.h):
//         ask every update, else it goes. "busy": a chest's, a mirror's or a switch's stands there. nil: not now (the player
//         can't act), or no handler that may call the game
//   hod.break_thing(e) -> boolean                    a thing (hod.enemy_info's "object") breaks at its next frame, as if its
//         health were gone: its last pictures, its sound, its drops, and the death event. No blow, so no number is shown.
//         Online its owner's PC asks for it, the others hear of the end as of any enemy's. false: no thing, or broken already
#pragma once

#include "../scriptenemy/standins.h"
#include "../things/things.h"

namespace bh {

static int api_pick_up_hint(lua_State* L) {
  const uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.pick_up_hint: the argument must be a player");
  lm_charge(L, kGetCost * 4);
  bh_engine_enter(L);
  const uint32_t g = player_guest(h);
  ThreadState* t = ts();
  auto shown = ::hod::things::Prompt::kNo;
  if (g && t->game_ctx && t->game_base) shown = ::hod::things::ShowPickUp(*static_cast<PPCContext*>(t->game_ctx), t->game_base, g);
  bh_engine_leave(L);
  if (shown == ::hod::things::Prompt::kNo) lua_pushnil(L);
  else lua_pushstring(L, shown == ::hod::things::Prompt::kShown ? "shown" : "busy");
  return 1;
}
static int api_break_thing(lua_State* L) {
  const uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "hod.break_thing: the argument must be an enemy");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  const uint32_t g = enemy_guest(h);
  const bool ok = g && ::hod::scriptenemy::BreakObject(g);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

}  // namespace bh
