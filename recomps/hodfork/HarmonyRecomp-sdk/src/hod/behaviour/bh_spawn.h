// bh_spawn.h: enemies spawned at run time for Lua and WebAssembly (OpenHoD only; T-recomp-fork-spawn-enemy, HoD Tools
// docs/research/OPENHOD_SPAWN_ENEMY.md §4). Included by bh_host.cpp after features.h; bh_api.h declares and registers
// the functions under HOD_FORK_HOST.
//
//   Lua:  hod.spawn_enemy(kind, x, y [, {facing = 1|-1, param = 0}]) -> ticket | nil, why
//         hod.spawned(ticket) -> enemy handle | false, why | nil (pending: the next stage-update drain answers it)
//   WASM: spawn_enemy(kind_ptr, kind_len, x f64, y f64, facing i32, param i32) -> i32 ticket (> 0) or -Why
//         spawned(ticket i32) -> i32 enemy handle (wasm_handle, > 0 when its slot is not 0), 0 pending, or -Why
//         (-kStageEnded .. as spawn::Why; -100 unknown ticket, -101 the enemy is gone)
//
// The call only queues (hod::spawn::Push: checks and a ticket, any thread); the game's spawn runs at the stage task's
// update in state 11 (spawn_game.cpp), never on the handler's thread. Online only the host may ask (guests: "not
// host"); every PC makes the host's spawns with the same net ids.
#pragma once

#include <cmath>
#include <new>
#include <string>
#include <utility>
#include <vector>

#include "../api/model/model.h"
#include "../api/model/model_game.h"   // (Live: the entity table)
#include "../spawn/spawn.h"

namespace bh {

// The start's loads ended (bh_loader.h load_mods, after level_boot): every loaded mod's `spawn` lines to the spawn
// core. An ordinary mod's lines count in every mod chapter; a level script's (`chapter <n>`) in its chapter only. A mod
// that failed at the start (refused, off, or a level script level_boot marked dead) declares nothing.
static void spawn_lines_publish() {
  std::vector<std::pair<int32_t, std::string>> kinds;
  try {
    for (int i = 0; i < g_nmods; i++) {
      const LoadedMod* lm = g_mods[i];
      if (!lm || !lm->declared || !lm->nspawn) continue;
      if (lm->level_chapter < -1) continue;                       // (kLevelDead)
      if (lm->level_chapter == -1 && lm->mod.off.load()) continue;   // (an ordinary mod that is off)
      for (int k = 0; k < lm->nspawn; k++) kinds.emplace_back(lm->level_chapter, std::string(lm->spawn[k].s));
    }
  } catch (...) {
    kinds.clear();
  }
  const size_t n = kinds.size();
  ::hod::spawn::SetModKinds(std::move(kinds));
  if (n) logf("behaviour: %zu spawn line(s) declare kinds for hod.spawn_enemy", n);
}

static constexpr int32_t kSpawnUnknownTicket = 100;   // (WASM: -100)
static constexpr int32_t kSpawnGone = 101;            // (WASM: -101)

// Phase 2 (plain C, no raise): the ticket's answer as an enemy handle of this engine. 0 with *state / *why else.
// (A done answer names the entity handle the game gave and the object it named then: the handle is the enemy's while
//  the entity table still maps it to that object; a dead enemy's slot is reused under a new handle.)
static uint64_t spawn_answer_handle(uint32_t ticket, ::hod::spawn::State* state, int32_t* why) {
  namespace sp = ::hod::spawn;
  const sp::Answer a = sp::Query(ticket);
  *state = a.state;
  *why = 0;
  if (a.state == sp::State::kUnknown) {
    *why = kSpawnUnknownTicket;
    return 0;
  }
  if (a.state == sp::State::kPending) return 0;
  if (a.state == sp::State::kRefused) {
    *why = (int32_t)a.why;
    return 0;
  }
  const uint32_t obj = a.handle ? ::hod::api::model::Live().EntityOf(a.handle) : 0;
  const uint64_t h = obj && obj == a.obj ? obj_get_early(obj, K_ENEMY) : 0;
  if (!h) *why = kSpawnGone;
  return h;
}

static const char* spawn_why_text(int32_t why) {
  if (why == kSpawnUnknownTicket) return "unknown ticket";
  if (why == kSpawnGone) return "the enemy is gone";
  return ::hod::spawn::WhyText((::hod::spawn::Why)why);
}

// Push, without letting an allocation failure leave as a C++ exception (a Lua C function must not throw)
static uint32_t spawn_push(const char* kind, size_t n, double x, double y, int facing, uint32_t param,
                           ::hod::spawn::Why* why) {
  try {
    return ::hod::spawn::Push(std::string(kind, n), (int32_t)std::lround(x), (int32_t)std::lround(y), facing, param,
                              why);
  } catch (...) {
    *why = ::hod::spawn::Why::kFailed;
    return 0;
  }
}

// x, y: stage pixels the spawn's int32 words hold (anything else is refused as outside the map)
static bool spawn_xy_ok(double x, double y) {
  return std::isfinite(x) && std::isfinite(y) && std::fabs(x) < 1e9 && std::fabs(y) < 1e9;
}

static int api_spawn_enemy(lua_State* L) {
  // phase 1: the arguments (may raise)
  size_t n = 0;
  const char* kind = luaL_checklstring(L, 1, &n);
  const double x = luaL_checknumber(L, 2), y = luaL_checknumber(L, 3);
  lua_Integer facing = 1, param = 0;
  if (!lua_isnoneornil(L, 4)) {
    luaL_checktype(L, 4, LUA_TTABLE);
    lua_getfield(L, 4, "facing");
    if (!lua_isnil(L, -1)) {
      int ok = 0;
      facing = lua_tointegerx(L, -1, &ok);
      if (!ok || (facing != 1 && facing != -1)) return luaL_error(L, "hod.spawn_enemy: facing must be 1 or -1");
    }
    lua_pop(L, 1);
    lua_getfield(L, 4, "param");
    if (!lua_isnil(L, -1)) {
      int ok = 0;
      param = lua_tointegerx(L, -1, &ok);
      if (!ok || param < 0 || param > 0xFFFFFFFFll)
        return luaL_error(L, "hod.spawn_enemy: param must be an integer 0 .. 4294967295");
    }
    lua_pop(L, 1);
  }
  lm_charge(L, kGetCost);
  // phase 2: the queue (plain C)
  ::hod::spawn::Why why = ::hod::spawn::Why::kOutside;
  bh_engine_enter(L);
  const uint32_t ticket = spawn_xy_ok(x, y) ? spawn_push(kind, n, x, y, (int)facing, (uint32_t)param, &why) : 0;
  bh_engine_leave(L);
  // phase 3
  if (ticket) {
    lua_pushinteger(L, (lua_Integer)ticket);
    return 1;
  }
  lua_pushnil(L);
  lua_pushstring(L, ::hod::spawn::WhyText(why));
  return 2;
}

static int api_spawned(lua_State* L) {
  const lua_Integer t = luaL_checkinteger(L, 1);
  lm_charge(L, kGetCost);
  ::hod::spawn::State st = ::hod::spawn::State::kUnknown;
  int32_t why = kSpawnUnknownTicket;
  uint64_t h = 0;
  bh_engine_enter(L);
  if (t > 0 && t <= 0xFFFFFFFFll) h = spawn_answer_handle((uint32_t)t, &st, &why);
  bh_engine_leave(L);
  if (h) {
    lm_push_handle(L, h);
    return 1;
  }
  if (st == ::hod::spawn::State::kPending) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushboolean(L, 0);
  lua_pushstring(L, spawn_why_text(why));
  return 2;
}

m3ApiRawFunction(wapi_spawn_enemy) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, kind);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(int32_t, facing);
  m3ApiGetArg(int32_t, param);
  if (len < 0 || len > 64) m3ApiTrap("hod.spawn_enemy: the kind is 0 .. 64 bytes");
  m3ApiCheckMem(kind, (size_t)len);
  if (facing != 1 && facing != -1) m3ApiTrap("hod.spawn_enemy: facing must be 1 or -1");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  ::hod::spawn::Why why = ::hod::spawn::Why::kOutside;
  const uint32_t ticket =
      spawn_xy_ok(x, y) ? spawn_push(kind, (size_t)len, x, y, facing, (uint32_t)param, &why) : 0;
  if (ticket && ticket <= 0x7FFFFFFFu) m3ApiReturn((int32_t)ticket);
  m3ApiReturn(ticket ? -(int32_t)::hod::spawn::Why::kFailed : -(int32_t)why);
}

m3ApiRawFunction(wapi_spawned) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, t);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  ::hod::spawn::State st = ::hod::spawn::State::kUnknown;
  int32_t why = kSpawnUnknownTicket;
  uint64_t h = t > 0 ? spawn_answer_handle((uint32_t)t, &st, &why) : 0;
  if (h) m3ApiReturn(wasm_handle(h));
  if (st == ::hod::spawn::State::kPending) m3ApiReturn(0);
  m3ApiReturn(-why);
}

}  // namespace bh
