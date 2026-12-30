// bh_skill_api.h: status, skill and liveness calls (Familiars G6, G7, G8; FAMILIARS_BEHAVIOUR_PLAN.md §2; spec section
// "Familiars G6, G7, G7b, G8" at the end of BEHAVIOUR_API_SPEC.md). Generic: any mod may query or cure a player's
// status, make a base skill object for a player, send the game's soul orb, or ask whether an object still exists.
//   hod.has_status(p, status) -> bool, or nil outside a hook that runs game code here: the player component's own
//     query (vtable +328); any player. status: "poison", "curse", "stone" or 0..2 (the game's numbers)
//   hod.cure_status(p, status) -> bool: queued for p's drain like hod.heal (this machine's live player only); there the
//     status is queried and, if p has it, cured by the Remedy item's call 8244DCA0
//   hod.add_status(p, status [, seconds or {seconds = n}]) -> bool: queued for p's drain the same way; there the game's
//     own add path (8244DCA0 flag 1, as a hit's status bits) runs with its immunity checks (ability 38-40, stone's
//     ground / state checks), effect and voice; seconds (1/60 s-1 hour) then sets the timer if the status took (nil:
//     the game's 30 s / 10 s; stone: none, the player mashes out). Stone with seconds: the engine cures it with the
//     Remedy call when its timer +2820 reaches 0 (withdrawn if it ends first, dropped at the stage's end). Enemies: a
//     hit's status bits (attack_rule, strike), not this call
//   hod.cast_skill{player = p, kind, index, level = 0, x = p.x, y = p.y, dir = p.facing} -> handle or nil: the skill
//     object the game's factory 82487EF8 makes for p (kind: a cast kind, 1-11 or a name of hod.cast_kinds, turned into
//     the game's kind as the launcher does (bh_game.h game_skill_kind); index 0..0xFFFF; level 0-based 0..98; dir 1 or
//     -1): no cast pose, no MP, no cast event. Only from p's own update on this machine (its handlers); nil when the
//     factory makes nothing (an index it has no object for, or the skill's resources not loaded here).
//     kind "martial_art" (10, v0.39) -> true or nil, no object: p's character performs its own martial art `index`
//     through the game's command path (martial_cast below; level, x, y, dir unused); any handler with a game scope
//     on this machine's live player
//   hod.soul_orb(from, to, x, y) -> handle or nil: the game's soul-steal orb (8253D6D0) from enemy `from` to player
//     `to`, starting at (x, y); a game effect, not a heal. Only from `to`'s own update on this machine
//   hod.exists(h) -> bool: h is live, and for a game object (player, enemy, actor, shot) the game's handle table still
//     names it (an orb that arrived, a shot that ended: false); a read, any time
// WASM: has_status(p, status) -> i32 1 / 0, -1 no call now; cure_status(p, status) -> i32 1 queued / 0;
//   add_status(p, status, f64 seconds (0: the game's)) -> i32 1 queued / 0;
//   cast_skill(p, cast kind, index, level, f64 x, f64 y, dir) -> i32 handle or 0 (kind 10: 1 requested / 0, the last
//   four unused and unchecked); soul_orb(enemy, p, f64 x, f64 y)
//   -> i32 handle or 0; exists(h) -> i32 1 / 0. A bad argument traps.
#pragma once
// (included by bh_api.h inside namespace bh)

static const struct {
  const char* name;
  int status;
} kStatusNames[] = {{"poison", 0}, {"curse", 1}, {"stone", 2}};
static const int kStatusMax = 2;
static int status_of(lua_State* L, int idx) {   // (-1: neither a status name nor 0..kStatusMax)
  if (lua_type(L, idx) == LUA_TSTRING) {
    for (const auto& s : kStatusNames)
      if (!strcmp(lua_tostring(L, idx), s.name)) return s.status;
    return -1;
  }
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  return isint && v >= 0 && v <= kStatusMax ? (int)v : -1;
}

// has_status phase 2: the game call (outside the engine section); -1 no call now
static int status_now(uint32_t g, int status) {
  uint64_t args[2] = {g, (uint64_t)(uint32_t)status}, r3 = 0;
  if (!g || !game_call(GF_HAS_STATUS, args, 2, nullptr, &r3)) return -1;
  return (r3 & 0xFF) ? 1 : 0;
}
static int api_has_status(lua_State* L) {
  const char* fn = "hod.has_status";
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "%s: the first argument must be a player", fn);
  int status = status_of(L, 2);
  if (status < 0) return luaL_error(L, "%s: status must be \"poison\", \"curse\", \"stone\" or 0-%d", fn, kStatusMax);
  lm_charge(L, kGameCallCost);
  bh_engine_enter(L);
  uint32_t g = player_guest(h);
  bh_engine_leave(L);
  int r = status_now(g, status);
  if (r < 0) lua_pushnil(L);
  else lua_pushboolean(L, r);
  return 1;
}
static int api_cure_status(lua_State* L) {
  const char* fn = "hod.cure_status";
  CharAction a = {};
  a.op = CO_CURE;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  if ((a.index = status_of(L, 2)) < 0)
    return luaL_error(L, "%s: status must be \"poison\", \"curse\", \"stone\" or 0-%d", fn, kStatusMax);
  lm_charge(L, kGameCallCost * 2);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}
// hod.add_status(p, status [, seconds or {seconds = n}]): seconds 1/60 s to 1 hour; nil: the game's own time (poison
// 30 s, curse 10 s, stone none: the player mashes out). Stone with seconds also ends by itself (bh_game_api.h).
static const double kStatusSecondsMax = 3600;
static bool status_seconds_ok(double s) { return std::isfinite(s) && s >= 1.0 / 60 && s <= kStatusSecondsMax; }
static int api_add_status(lua_State* L) {
  const char* fn = "hod.add_status";
  CharAction a = {};
  a.op = CO_STATUS;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  if ((a.index = status_of(L, 2)) < 0)
    return luaL_error(L, "%s: status must be \"poison\", \"curse\", \"stone\" or 0-%d", fn, kStatusMax);
  int t = lua_type(L, 3);
  if (t == LUA_TTABLE) {
    static const char* const kOk[] = {"seconds", nullptr};
    rl_keys(L, 3, fn, kOk, nullptr);
    lua_getfield(L, 3, "seconds");
    lua_replace(L, 3);
    t = lua_type(L, 3);
  }
  if (t != LUA_TNIL && t != LUA_TNONE) {
    if (t != LUA_TNUMBER || !status_seconds_ok(lua_tonumber(L, 3)))
      return luaL_error(L, "%s: seconds must be a number from 1/60 to %d", fn, (int)kStatusSecondsMax);
    a.amount = lua_tonumber(L, 3);
  }
  lm_charge(L, kGameCallCost * 2);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

// cast_skill phase 2: p's position and facing for the defaults, then the factory (outside the engine section)
static uint32_t cast_skill_now(uint64_t h, ShotSpawn r, bool has_x, bool has_y) {
  int32_t owner = -1;
  uint32_t g = player_guest(h, &owner);
  double v = 0, local = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || local != 1) return 0;
  if (!has_x && !(game_field(g, PF_X, &v) && std::isfinite(v) && (r.x = v, true))) return 0;
  if (!has_y && !(game_field(g, PF_Y, &v) && std::isfinite(v) && (r.y = v, true))) return 0;
  if (!r.dir) r.dir = game_field(g, PF_FACING, &v) && v < 0 ? -1 : 1;
  return game_cast_skill(g, owner, r);
}
// The martial-art launcher (v0.39; work/api_plans_1206/MARTIAL_LAUNCHER_PLAN.md): cast kind 10 makes no object but asks
// p's character for one of its own martial arts through the game's command path (bh_game.h GF_MARTIAL). The call checks
// now (this machine's live player, a type-10 command of the character answers the art, the art usable, no request
// pending, MP >= the art's cost) and leaves one request per player; the input hook (features.h behaviour_input) places
// it right before the think's own matcher, where a pressed command's goes, and the game's starter then makes its own
// checks (a state that may be cancelled, can-act, MP) and pays the cost. A request not placed within kMartialFrames
// stage frames, or from another stage, is dropped.
struct MartialReq {
  uint32_t gen, frame, player;   // (the stage generation and frame mark it was made in; the player object)
  int32_t art;
};
static const uint32_t kMartialFrames = 2;
static SRWLOCK g_martial_lk = SRWLOCK_INIT;
static MartialReq g_martial[16];   // (by owner index 0..15; gen 0: none, g_stage_gen starts at 1)
static bool martial_live(const MartialReq& r) {
  return r.gen && r.gen == g_stage_gen.load(std::memory_order_relaxed) &&
         g_frame_no.load(std::memory_order_relaxed) - r.frame <= kMartialFrames;
}
static bool martial_put(int32_t owner, uint32_t player, int32_t art) {
  if (owner < 0 || owner >= 16) return false;
  AcquireSRWLockExclusive(&g_martial_lk);
  MartialReq& r = g_martial[owner];
  bool free = !martial_live(r) || r.player != player;
  if (free) r = {g_stage_gen.load(std::memory_order_relaxed), g_frame_no.load(std::memory_order_relaxed), player, art};
  ReleaseSRWLockExclusive(&g_martial_lk);
  return free;
}
// The input hook's step (features.h behaviour_input, its game scope open): p's pending request, if any, placed through
// the command path; true when the game took it
static bool martial_take(uint32_t player, int32_t owner) {
  if (!player || owner < 0 || owner >= 16) return false;
  AcquireSRWLockExclusive(&g_martial_lk);
  MartialReq r = g_martial[owner];
  bool have = martial_live(r) && r.player == player;
  if (r.gen && (have || !martial_live(r))) g_martial[owner] = {};
  ReleaseSRWLockExclusive(&g_martial_lk);
  if (!have) return false;
  uint64_t a[3] = {player, 1, (uint64_t)(uint32_t)r.art}, r3 = 0;
  return game_call(GF_MARTIAL, a, 3, nullptr, &r3) && r3 == 1;
}
// The call's checks and the request: true when left for the input hook. No mod lock, no engine section (game calls).
static bool martial_cast(uint64_t h, int32_t art) {
  int32_t owner = -1;
  uint32_t g = player_guest(h, &owner);
  double local = 0, mp = 0, cost = 0;
  if (!g || art < 0 || !game_field(g, PF_LOCAL, &local) || local != 1) return false;
  uint64_t a[3] = {g, 0, (uint64_t)(uint32_t)art}, r3 = 0;
  if (!game_call(GF_MARTIAL, a, 3, nullptr, &r3, &cost) || (int64_t)r3 < 0) return false;
  if (!game_field(g, PF_MP, &mp) || !(mp >= cost)) return false;   // (the starter would refuse it: nothing pays)
  return martial_put(owner, g, art);
}

// The engine's handle of a new game object, of the kind its object events give it (a skill object: a shot), adopted
// by its spawn event; an object of none of their kinds (no spawn or remove event) gets an actor handle without the
// mark, which hod.exists drops once the object is gone. 0 when it is already gone.
static uint64_t new_object_handle(uint32_t o) {
  int k = o ? game_object_kind(o) : -1;
  if (k < 0) return 0;
  return obj_kind_ok((Kind)k) ? obj_get_early(o, (Kind)k) : obj_get(o, K_ACTOR, -1, 2);
}
static int api_cast_skill(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) lua_item_table(L, 1, "hod.cast_skill", "kind", "index", false);   // (api 2: item = ...)
#endif
  const char* fn = "hod.cast_skill";
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known names: a typo is an error)
    static const char* const kKeys[] = {"player", "kind", "index", "level", "x", "y", "dir"};
    bool known = false;
    const char* k = lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : nullptr;
    for (const char* n : kKeys) known = known || (k && !strcmp(k, n));
    lua_pop(L, 1);
    if (!known) return luaL_error(L, "%s: unknown field '%s'", fn, k ? k : "?");
  }
  lua_getfield(L, 1, "player");
  uint64_t h = lm_to_handle(L, -1, K_PLAYER);
  lua_pop(L, 1);
  if (!h) return luaL_error(L, "%s: player must be a player", fn);
  lua_Integer kind = 0, index = 0, level = 0, dir = 0;
  lua_getfield(L, 1, "kind");
  bool has_kind = !lua_isnil(L, -1);
  lua_pop(L, 1);
  lua_getfield(L, 1, "index");
  bool has_index = !lua_isnil(L, -1);
  lua_pop(L, 1);
  if (!has_kind || !has_index) return luaL_error(L, "%s: kind and index are needed", fn);
  lua_getfield(L, 1, "kind");
  int ck = cast_kind_of(L, -1);
  lua_pop(L, 1);
  if (!ck || game_skill_kind(ck) < 0) return luaL_error(L, "%s: kind must be a cast kind (1-11 or a name of hod.cast_kinds)", fn);
  kind = game_skill_kind(ck);
  if (!opt_int(L, 1, "index", 0, 0, kMaxShotId, &index)) return luaL_error(L, "%s: index must be a whole number 0..0xFFFF", fn);
  if (!opt_int(L, 1, "level", 0, 0, 98, &level)) return luaL_error(L, "%s: level must be a whole number 0..98", fn);
  if (!opt_int(L, 1, "dir", 0, -1, 1, &dir)) return luaL_error(L, "%s: dir must be 1 or -1", fn);
  lua_getfield(L, 1, "x");
  bool has_x = !lua_isnil(L, -1);
  lua_pop(L, 1);
  lua_getfield(L, 1, "y");
  bool has_y = !lua_isnil(L, -1);
  lua_pop(L, 1);
  double x = 0, y = 0;
  if (!opt_num(L, 1, "x", 0, -2e9, 2e9, &x) || !opt_num(L, 1, "y", 0, -2e9, 2e9, &y))
    return luaL_error(L, "%s: x and y must be numbers (at most 2e9 away)", fn);
  lm_charge(L, kGameCallCost);
  if (ck == 10) {   // (martial arts: a state request, not an object; level, x, y and dir are not used)
    if (martial_cast(h, (int32_t)index)) lua_pushboolean(L, 1);
    else lua_pushnil(L);
    return 1;
  }
  ShotSpawn r = {(uint32_t)kind, (uint32_t)index, x, y, (int32_t)dir, (uint32_t)level};
  bh_engine_enter(L);
  bool ok = player_guest(h) != 0;
  bh_engine_leave(L);
  uint32_t o = ok ? cast_skill_now(h, r, has_x, has_y) : 0;
  uint64_t nh = 0;
  if (o) {
    bh_engine_enter(L);
    nh = new_object_handle(o);
    bh_engine_leave(L);
  }
  if (nh) lm_push_handle(L, nh);
  else lua_pushnil(L);
  return 1;
}

static uint32_t soul_orb_now(uint32_t enemy, uint64_t ph, double x, double y) {
  int32_t owner = -1;
  uint32_t g = player_guest(ph, &owner);
  double local = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || local != 1) return 0;
  return game_soul_orb(enemy, g, owner, x, y);
}
static int api_soul_orb(lua_State* L) {
  const char* fn = "hod.soul_orb";
  uint64_t eh = lm_to_handle(L, 1, K_ENEMY), ph = lm_to_handle(L, 2, K_PLAYER);
  if (!eh) return luaL_error(L, "%s: the first argument must be an enemy", fn);
  if (!ph) return luaL_error(L, "%s: the second argument must be a player", fn);
  int isx = 0, isy = 0;
  double x = lua_tonumberx(L, 3, &isx), y = lua_tonumberx(L, 4, &isy);
  if (!isx || !isy || !std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9)
    return luaL_error(L, "%s: x and y must be numbers (at most 2e9 away)", fn);
  lm_charge(L, kGameCallCost);
  bh_engine_enter(L);
  uint32_t e = enemy_guest(eh);
  bh_engine_leave(L);
  uint32_t o = e ? soul_orb_now(e, ph, x, y) : 0;
  uint64_t nh = 0;
  if (o) {
    bh_engine_enter(L);
    nh = new_object_handle(o);
    bh_engine_leave(L);
  }
  if (nh) lm_push_handle(L, nh);
  else lua_pushnil(L);
  return 1;
}

// exists: h live in the engine's table and, for a game object, in the game's; a game object found gone that gets no
// remove event (an actor handle of an object of no event kind) is dropped here
static bool exists_now(uint64_t h) {
  HandleSlot hs;
#ifdef HOD_FORK_HOST   // (an item or character value: nothing that can go away)
  if (h && value_kind(handle_kind(h))) return true;
#endif
  if (!h || !handle_get(g_handles, h, K_NONE, &hs)) return false;
  if (!obj_kind_ok(handle_kind(h))) return true;
  uint32_t g = (uint32_t)hs.ref;
  int k = game_object_kind(g);
  if (k >= 0) return true;
  // (only a handle new_object_handle made for an object that gets no remove event: a gimmick's own remove, maybe still
  //  queued, releases its handle at the drain; its script variables are left to the stage end's purge: no other mod's
  //  lock is taken from inside a call)
  if (handle_kind(h) == K_ACTOR && obj_forget_eventless(g, h)) handle_release(g_handles, h, now_ms());
  return false;
}
static int api_exists(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_NONE);
  if (!h && !lua_isnil(L, 1) && lua_type(L, 1) != LUA_TLIGHTUSERDATA)
    return luaL_error(L, "hod.exists: the argument must be a handle");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  bool yes = exists_now(h);
  bh_engine_leave(L);
  lua_pushboolean(L, yes);
  return 1;
}

// --- WASM ----------------------------------------------------------------------------------------------------------------
m3ApiRawFunction(wapi_has_status) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, status);
  if (status < 0 || status > kStatusMax) m3ApiTrap("hod.has_status: status 0-2");
  if (!wh) m3ApiTrap("hod.has_status: the first argument must be a player");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  m3ApiReturn(status_now(h ? player_guest(h) : 0, status));
}
m3ApiRawFunction(wapi_cure_status) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, status);
  if (status < 0 || status > kStatusMax) m3ApiTrap("hod.cure_status: status 0-2");
  if (!wh) m3ApiTrap("hod.cure_status: the first argument must be a player");
  if (!wm_pay(runtime, kGameCallCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  CharAction a = {};
  a.op = CO_CURE;
  a.player = wg_player(wh);
  a.index = status;
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(a.player && char_action_put(*wm->mod, a, false) ? 1 : 0);
}
m3ApiRawFunction(wapi_add_status) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, status);
  m3ApiGetArg(double, seconds);
  if (status < 0 || status > kStatusMax) m3ApiTrap("hod.add_status: status 0-2");
  if (!wh) m3ApiTrap("hod.add_status: the first argument must be a player");
  if (seconds != 0 && !status_seconds_ok(seconds))
    m3ApiTrap("hod.add_status: seconds 0 (the game's), or 1/60 s to 1 hour");
  if (!wm_pay(runtime, kGameCallCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  CharAction a = {};
  a.op = CO_STATUS;
  a.player = wg_player(wh);
  a.index = status;
  a.amount = seconds;
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(a.player && char_action_put(*wm->mod, a, false) ? 1 : 0);
}
m3ApiRawFunction(wapi_cast_skill) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, index);
  m3ApiGetArg(int32_t, level);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(int32_t, dir);
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) BH_WITEM_CAST("hod.cast_skill", kind, index, false);   // (api 2: (item value, 0))
#endif
  int gk = kind >= 1 && kind <= kCastKindMax ? game_skill_kind(kind) : -1;
  if (kind == 10 && index >= 0 && index <= (int32_t)kMaxShotId) {   // (martial arts: 1 requested / 0; the rest unused)
    if (!wh) m3ApiTrap("hod.cast_skill: the first argument must be a player");
    if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
    uint64_t mh = wg_player(wh);
    m3ApiReturn(mh && martial_cast(mh, index) ? 1 : 0);
  }
  if (gk < 0 || index < 0 || index > (int32_t)kMaxShotId || level < 0 || level > 98 ||
      (dir != 1 && dir != -1) || !std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9)
    m3ApiTrap("hod.cast_skill: kind a cast kind 1-11, index 0-0xFFFF, level 0-98, dir 1 or -1, x and y finite");
  if (!wh) m3ApiTrap("hod.cast_skill: the first argument must be a player");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  ShotSpawn r = {(uint32_t)gk, (uint32_t)index, x, y, dir, (uint32_t)level};
  uint32_t o = h ? cast_skill_now(h, r, true, true) : 0;
  uint64_t nh = o ? new_object_handle(o) : 0;
  m3ApiReturn(nh ? wasm_handle(nh) : 0);
}
m3ApiRawFunction(wapi_soul_orb) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9) m3ApiTrap("hod.soul_orb: x and y finite");
  uint64_t eh = we ? handle_of_wasm(we) : 0, ph = wg_player(wh);
  if (we && eh && handle_kind(eh) != K_ENEMY) m3ApiTrap("hod.soul_orb: the first argument must be an enemy");
  if (!we || !wh) m3ApiTrap("hod.soul_orb: an enemy and a player");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t e = eh ? enemy_guest(eh) : 0;
  uint32_t o = e && ph ? soul_orb_now(e, ph, x, y) : 0;
  uint64_t nh = o ? new_object_handle(o) : 0;
  m3ApiReturn(nh ? wasm_handle(nh) : 0);
}
m3ApiRawFunction(wapi_exists) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime) && value_of_wasm(wh)) m3ApiReturn(1);
#endif
  m3ApiReturn(exists_now(wh ? handle_of_wasm(wh) : 0) ? 1 : 0);
}
