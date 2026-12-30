// bh_survivalend.h: a level's script ends the Survival round (OpenHoD only, feature survival-end; HoD Tools
// T-recomp-fork-survival-end; what happens then: ../quitstage/quitstage.h). Lua only. Included by bh_host.cpp after features.h;
// bh_api.h declares and registers it under HOD_FORK_HOST.
//
//   hod.end_survival() -> true | nil, why             the players' scores decide, as when the time is up
//   hod.end_survival(p)                               this player wins (1 point, the others none)
//   hod.end_survival({[p.index] = points, ...})       the most points win; a player left out has none; nobody has any, or {}: a draw
// Online the host's call ends it for everyone; elsewhere: nil, "online: only the host does this". No player has to be alive.
#pragma once

#include <vector>

#include "../quitstage/quitstage_game.h"

namespace bh {

static int api_end_survival(lua_State* L) {
  namespace qs = ::hod::quitstage;
  const char* fn = "hod.end_survival";
  // phase 1: the arguments (may raise: nothing that needs freeing lives here)
  qs::Points got[255];
  int n = 0;
  const bool given = !lua_isnoneornil(L, 1);
  uint64_t h = 0;
  if (given && lua_type(L, 1) == LUA_TTABLE) {
    for (lua_pushnil(L); lua_next(L, 1); lua_pop(L, 1)) {
      int ok = 0, okp = 0;
      const lua_Integer member = lua_isinteger(L, -2) ? lua_tointegerx(L, -2, &ok) : 0, points = lua_tointegerx(L, -1, &okp);
      if (!ok || member < 1 || member > 255) return luaL_error(L, "%s: a key must be a player's p.index", fn);
      if (!okp || points < 0 || points > qs::kMostPoints) return luaL_error(L, "%s: points are whole numbers 0 .. %d", fn, (int)qs::kMostPoints);
      got[n++] = {(uint8_t)member, (uint32_t)points};
    }
  } else if (given) {
    h = lm_to_handle(L, 1, K_PLAYER);
    if (!h) return luaL_error(L, "%s: a player, or a table {[p.index] = points}", fn);
  }
  lm_charge(L, kGetCost);
  // phase 2 (no raise)
  bh_engine_enter(L);
  double number = 0;
  bool gone = false;
  if (h) {
    const uint32_t g = player_guest(h);
    gone = !g || !game_field(g, PF_NUMBER, &number) || number < 1 || number > 255;
    if (!gone) got[n++] = {(uint8_t)number, 1};
  }
  const qs::Why w = gone ? qs::Why::kOk : qs::EndSurvival(given, qs::PointList(got, got + n));
  bh_engine_leave(L);
  if (!gone && w == qs::Why::kOk) {
    lua_pushboolean(L, 1);
    return 1;
  }
  lua_pushnil(L);
  lua_pushstring(L, gone ? "the player is gone" : qs::WhyText(w));
  return 2;
}

}  // namespace bh
