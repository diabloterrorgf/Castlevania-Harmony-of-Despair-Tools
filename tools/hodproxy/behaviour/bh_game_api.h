// bh_game_api.h: the first character calls (spec §4 fields, §5.2; the proof's first part, spec step 3), included by
// bh_api.h inside namespace bh. Through the game bridge (bh_game.h).
// Lua:
//   hod.get(p, field) and the sugar p.<field> -> a player's field, nil when the handle is stale or the field can't be
//     read now: "hp", "hp_max", "mp" (numbers), "is_local", "alive" (booleans), "index" (the player number),
//     "x", "y" (the world position the game draws it at: its box's centre), "feet_x", "feet_y" (the middle of its
//     box's bottom edge, the point it stands on, the Level Editor's frame; y is above it by about half its
//     height), "box_left", "box_top", "box_right", "box_bottom" (that body box in world pixels, the same frame:
//     box_bottom = feet_y, x / y its middle), "facing" (1 right, -1 left), "scale_x", "scale_y" (its body sprite's scale: the cast art draws at
//     it, bh_draw_api.h),
//     "equip.0".."equip.14" (hod.get only: the item id in that equipment slot, 0 = empty), "guard" (the hand
//     guarding: 0, 1, or -1), "held" (this machine's player: its held game buttons, the input event's bits; 0 for
//     others), "int" (the INT total by the game's getter, int modifiers included: a game call, nil outside a scope),
//     "character" (the character id the game runs the player as: the select screen's number, a host seat's own id;
//     Familiars G9), "body.frame" (the frame the game drew the body sprite with last; nil right after its animation
//     restarted; Familiars G1). p.body is a table {frame = ...} (nil when the frame can't be read); hod.get takes
//     "body.frame". Players only in this engine build; an unknown field raises.
//   hod.players, hod.spend_mp, hod.restore_mp, hod.floor_push, hod.wall, hod.stage_size: the Shield Rod's calls
//     (SHIELD_ROD_BEHAVIOUR_PLAN.md part A; their rules above api_players).
//   hod.heal(p, hp) -> bool: the game's own recovery (green number, online sync) of hp HP (> 0, ≤ 1e6), deferred to
//     p's drain (the end of its update, after the game's); this machine's live players only (false otherwise, and
//     dropped at the drain if p died or went away meanwhile). The game's recovery drops fractions.
//   hod.add_mastery(p, kind, index, points) -> bool: points (1-16) mastery points of skill (kind, index) through the
//     game's own award (its rate, Master Ring), one call per point, deferred like heal; this machine's players only.
//   hod.skill_power(p, kind, index, level) -> number or nil: the game's power formula of skill (kind, index) at level
//     (0-based: 0 = level 1) for p (negative = a heal, as the game's), called now; nil outside a hook that runs game
//     code on this worker (a player's update, its frame/tick handlers, timers, a cast) or when p can't be read.
//   hod.equip(p, slot, item) -> bool (DSS G2, Card Swap's write): item id 1-8330 (0: the slot's default item, as the
//     equip menu's "remove"; OpenHoD: also a mod's extension item id, whose row the drain looks up first, bh_itemext.h)
//     into equipment slot 0-14, deferred to p's drain like heal; this machine's live player only
//     (false otherwise). At the drain the bridge does the equip menu's commit: item 0 = the slot's default, unchecked
//     (the menu's), any other item first the game's check 8245A000 (owned, the slot takes that item's kind, the
//     character may use it); then its setter 8245A400 (the slot, the skill preload, this machine's save-model loadout).
//     A refusal is logged (the first time, then at powers of two); the equip event sees the changed slot at the next
//     update (not checked in game yet).
//   Kinds: every cast kind 1-11 or a name of hod.cast_kinds (the launcher's table, Familiars G7b / audit A4);
//   add_mastery only the kinds the game's mastery counts (subweapon, glyph, spirit, beast). The deferred calls are
//   pending until the outermost entry ends (kept if it ended cleanly, v0.14).
// WASM: get_num, heal, add_mastery, skill_power (at the end of this file; the proof's third part), and part A's
// players, spend_mp, restore_mp, floor_push, wall, stage_size.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kGetCost = 8, kGameCallCost = 64;   // instructions per call
static const int kFieldInt = 250;   // "int": not a read but the game's INT getter (a game call: nil outside a scope)
static const int kFieldAtk = 251;   // "atk": the game's attack value of the weapon in equipment slot 0 (two game calls:
                                    //  its row, then 824519C8 with it, as Dana's MeleePower; nil outside a scope or
                                    //  with that slot empty; H5 Q3)
static const int kFieldWeaponAtk = 252;   // "weapon_atk" (DSS step 4): the same weapon's ATK alone, 8245D178 (the
                                          //  row's collection-scaled ATK, no STR share): magic power's P
// (v0.55) str, def, lck: the game's getters (GF_STR_TOTAL ...); (v0.58) mp_max a plain read (PF_MP_MAX); (v0.60) con
// and mnd: the player component's two virtual parts summed (GF_CON_TOTAL, GF_MND_TOTAL; no exe getter)
static const int kFieldStr = 245, kFieldDef = 246, kFieldLck = 247, kFieldCon = 248, kFieldMnd = 249;
static inline bool field_is_call(int field) {
  return field == kFieldInt || field == kFieldAtk || field == kFieldWeaponAtk || (field >= kFieldStr && field <= kFieldMnd);
}

struct PlayerFieldName {
  const char* name;
  uint8_t field, type;   // type: 0 number, 1 boolean, 2 integer, 3 handle (shots' owner)
};
static const PlayerFieldName kPlayerFields[] = {{"hp", PF_HP, 0},       {"hp_max", PF_HP_MAX, 0}, {"mp", PF_MP, 0},
                                                {"is_local", PF_LOCAL, 1}, {"alive", PF_ALIVE, 1}, {"index", PF_NUMBER, 2},
                                                {"x", PF_X, 0},          {"y", PF_Y, 0},           {"facing", PF_FACING, 2},
                                                {"scale_x", PF_SCALE_X, 0}, {"scale_y", PF_SCALE_Y, 0},
                                                {"guard", PF_GUARD, 2},  {"held", PF_HELD, 2},     {"int", kFieldInt, 0},
                                                {"atk", kFieldAtk, 0},   {"weapon_atk", kFieldWeaponAtk, 0},
                                                {"str", kFieldStr, 0},   {"def", kFieldDef, 0},    {"lck", kFieldLck, 0},
                                                {"character", PF_CHARACTER, 2},
                                                {"body.frame", PF_BODY_FRAME, 2}, {"body.anim", PF_BODY_ANIM, 2},
                                                {"playtime", PF_PLAYTIME, 2},
                                                {"feet_x", PF_FEET_X, 0}, {"feet_y", PF_FEET_Y, 0},
                                                {"box_left", PF_BOX_LEFT, 0}, {"box_top", PF_BOX_TOP, 0},
                                                {"box_right", PF_BOX_RIGHT, 0}, {"box_bottom", PF_BOX_BOTTOM, 0},
                                                {"mp_max", PF_MP_MAX, 0}, {"con", kFieldCon, 0},
                                                {"mnd", kFieldMnd, 0}};

// The field id of name (n bytes), or -1. equip: "equip.<0-14>" accepted
static int player_field_of(const char* name, size_t n, bool equip, uint8_t* type) {
  for (const auto& f : kPlayerFields)
    if (strlen(f.name) == n && !memcmp(f.name, name, n)) {
      *type = f.type;
      return f.field;
    }
  if (equip && n >= 7 && n <= 8 && !memcmp(name, "equip.", 6)) {
    int v = 0;
    for (size_t i = 6; i < n; i++) {
      if (name[i] < '0' || name[i] > '9') return -1;
      v = v * 10 + (name[i] - '0');
    }
    if ((n == 8 && name[6] == '0') || v > 14) return -1;
    *type = 2;
    return PF_EQUIP0 + v;
  }
  return -1;
}

// Phase 2: the live player object of h (0: stale or not a player)
static uint32_t player_guest(uint64_t h, int32_t* owner = nullptr) {
  HandleSlot hs;
  if (!h || !handle_get(g_handles, h, K_PLAYER, &hs)) return 0;
  if (owner) *owner = hs.owner;
  return (uint32_t)hs.ref;
}

// A player's field, or the INT total by the game's getter (outside the engine section: no engine lock across a call)
static bool player_field_read(uint32_t g, int field, double* v) {
  if (!field_is_call(field)) return game_field(g, field, v);
  if (field == kFieldInt || (field >= kFieldStr && field <= kFieldMnd)) {
    uint64_t args[1] = {g};
    GameFn fn = field == kFieldInt   ? GF_INT_TOTAL
                : field == kFieldStr ? GF_STR_TOTAL
                : field == kFieldDef ? GF_DEF_TOTAL
                : field == kFieldLck ? GF_LCK_TOTAL
                : field == kFieldCon ? GF_CON_TOTAL
                                     : GF_MND_TOTAL;
    return game_call(fn, args, 1, nullptr, nullptr, v) && std::isfinite(*v);
  }
  double id = 0;
  uint64_t a[2] = {0, 0}, row = 0;
  if (!game_field(g, PF_EQUIP0, &id) || !(id > 0 && id <= 4294967295.0)) return false;   // (an empty slot: no weapon)
#ifdef HOD_FORK_HOST   // (a mod's weapon has an extension id, above 65535; its row is the game's lookup's, too)
  if (id >= 65536 && !::bhfork::item_ext((int64_t)id)) return false;
#else
  if (id >= 65536) return false;
#endif
  a[0] = (uint64_t)(uint32_t)id;
  if (!game_call(GF_ITEM_ROW, a, 1, nullptr, &row) || (int32_t)(uint32_t)row < 0) return false;
  a[0] = g, a[1] = (uint32_t)row;
  return game_call(field == kFieldWeaponAtk ? GF_WEAPON_BASE_ATK : GF_WEAPON_ATK, a, 2, nullptr, nullptr, v) &&
         std::isfinite(*v);
}

#ifdef HOD_FORK_HOST
static bool player_char_id(uint64_t h, int64_t* id) {   // (bh_values_api.h)
  const uint32_t g = player_guest(h);
  double v = 0;
  if (!g || !game_field(g, PF_CHARACTER, &v)) return false;
  *id = (int64_t)v;
  return true;
}
#endif
static int push_player_field(lua_State* L, uint64_t h, int field, uint8_t type) {
  bh_engine_enter(L);
  uint32_t g = player_guest(h);
  double v = 0;
  bool ok = g && !field_is_call(field) && game_field(g, field, &v);
  bh_engine_leave(L);
  if (g && field_is_call(field)) ok = player_field_read(g, field, &v);
  if (!ok) lua_pushnil(L);
  else if (type == 1) lua_pushboolean(L, v != 0);
  else if (type == 2) lua_pushinteger(L, (lua_Integer)v);
  else lua_pushnumber(L, v);
  return 1;
}

// --- enemies' fields (any enemy: the exe stand-in's base-class fields) and the calls on a mod's own enemies -----------
static const PlayerFieldName kEnemyFields[] = {{"x", EF_X, 0},           {"y", EF_Y, 0},           {"vx", EF_VX, 0},
                                               {"vy", EF_VY, 0},         {"facing", EF_FACING, 2}, {"hp", EF_HP, 0},
                                               {"hp_max", EF_HP_MAX, 0}, {"alive", EF_ALIVE, 1},
                                               {"target_x", EF_TARGET_X, 0}, {"target_y", EF_TARGET_Y, 0},
                                               {"death_ticks", EF_DEATH_TICKS, 2},
                                               {"on_floor", EF_ON_FLOOR, 2}, {"wall_left", EF_WALL_LEFT, 2},
                                               {"wall_right", EF_WALL_RIGHT, 2}};
// The engine's own names first, then the catalogued fields of the enemy templates and base (spec v0.30 D: a field
// code; read only on a declared enemy whose template has the name)
static int enemy_field_of(const char* name, size_t n, uint8_t* type) {
  for (const auto& f : kEnemyFields)
    if (strlen(f.name) == n && !memcmp(f.name, name, n)) {
      *type = f.type;
      return f.field;
    }
  return tmpl_field_code(name, n, false, type);
}
// Phase 2: the live enemy object (the exe stand-in) of h (0: stale or not an enemy)
static uint32_t enemy_guest(uint64_t h) {
  HandleSlot hs;
  if (!h || !handle_get(g_handles, h, K_ENEMY, &hs)) return 0;
  return (uint32_t)hs.ref;
}
static int push_enemy_field(lua_State* L, uint64_t h, int field, uint8_t type) {
  bh_engine_enter(L);
  uint32_t g = enemy_guest(h);
  double v = 0;
  bool ok = g && game_enemy_field(g, field, &v);
  bh_engine_leave(L);
  if (!ok) lua_pushnil(L);
  else if (type == 1) lua_pushboolean(L, v != 0);
  else if (type == 2) lua_pushinteger(L, (lua_Integer)v);
  else lua_pushnumber(L, v);
  return 1;
}
// Phase 2: the stand-in of h when it is one of this mod's own declared enemies (0: not)
static uint32_t own_enemy_guest(lua_State* L, uint64_t h) {
  uint32_t g = enemy_guest(h);
  int d = g ? game_enemy_decl(g) : -1;
  return d >= 0 && d < g_nenemy_decls && g_enemy_decls[d].mod == lm_of(L)->mod->index ? g : 0;
}
// hod.enemy_move(e, vx, vy) -> bool: the velocity (px/s) of one of the mod's own enemies, alive or in its death sequence
static int api_enemy_move(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "hod.enemy_move: the first argument must be an enemy");
  double vx = luaL_checknumber(L, 2), vy = luaL_checknumber(L, 3);
  if (!std::isfinite(vx) || !std::isfinite(vy) || fabs(vx) > 1e5 || fabs(vy) > 1e5)
    return luaL_error(L, "hod.enemy_move: the speeds must be numbers from -100000 to 100000 (px/s)");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_enemy_guest(L, h);
  double alive = 0, seq = 0;   // (alive, or in its death sequence: part B, a sequence may move it, e.g. a sink)
  bool ok = g && ((game_enemy_field(g, EF_ALIVE, &alive) && alive == 1) || (game_enemy_field(g, EF_DEATH_TICKS, &seq) && seq > 0)) &&
            game_enemy_op(g, EO_MOVE, vx, vy);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
// The patrol path step (the HoD proxy's enemy paths, enemypaths.h path_step, set by hodproxy.cpp; a harness without
// the proxy has none, so hod.enemy_path answers nil): 1 moving (vx, vy px/s), 0 waiting, 2 a "once" path ended, -1 none
#ifdef BH_ENEMY_PATH_STEP
#define bh_path_step BH_ENEMY_PATH_STEP
#else
static int (*bh_path_step)(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy) = nullptr;
#endif
// one frame along the patrol path of one of the mod's own live enemies g (-1: none; the step's own codes otherwise)
static int enemy_path_step(uint32_t g, double speed, bool fly, double* vx, double* vy) {
  *vx = *vy = 0;
  double alive = 0;
  if (!g || !bh_path_step || !game_enemy_field(g, EF_ALIVE, &alive) || alive != 1) return -1;
  uint8_t* base = game_read_base();
  int k = base ? bh_path_step(base, g, speed, fly, vx, vy) : -1;
  if (k != 1 || !std::isfinite(*vx) || !std::isfinite(*vy)) *vx = *vy = 0;
  return k;
}
// hod.enemy_path(e [, speed [, flying]]) -> vx, vy, "walk"|"wait"|"end", or nil: one frame along the patrol path the
// level links to one of the mod's own live enemies (the Level Editor's Paths layer): the velocity (px/s) toward its
// next point, for hod.enemy_move. Call it once a frame (its think): each call is one frame of the path (its pauses
// count calls). speed px/s (0 or left out: the path's own); flying: toward the point in y too (else vy is 0). "wait":
// pausing at a point (vx, vy 0); "end": a "once" path is over. nil: no path, not its own or not alive
static int api_enemy_path(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "hod.enemy_path: the first argument must be an enemy");
  double sp = luaL_optnumber(L, 2, 0);
  bool fly = lua_toboolean(L, 3);
  if (!std::isfinite(sp) || sp < 0 || sp > 4800)
    return luaL_error(L, "hod.enemy_path: the speed must be a number from 0 to 4800 (px/s; 0: the path's own)");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  double vx = 0, vy = 0;
  int k = enemy_path_step(own_enemy_guest(L, h), sp, fly, &vx, &vy);
  bh_engine_leave(L);
  if (k < 0) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushnumber(L, vx);
  lua_pushnumber(L, vy);
  lua_pushstring(L, k == 1 ? "walk" : k == 2 ? "end" : "wait");
  return 3;
}
// hod.enemy_kill(e) -> bool: one of the mod's own live enemies dies by the game's own path (drops, kill count)
static int api_enemy_kill(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "hod.enemy_kill: the argument must be an enemy");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_enemy_guest(L, h);
  double alive = 0;
  bool ok = g && game_enemy_field(g, EF_ALIVE, &alive) && alive == 1 && game_enemy_op(g, EO_KILL);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

// --- enemy shots and declared shots (CotM plan parts C + D) ---------------------------------------------------------
//   hod.enemy_shot(e, {id = n, category = 11, x =, y =, power = 1, attributes = 0x40000000, marker = 0}) -> bool: one
//     shot request on one of the mod's own enemies (alive or in its death sequence), only from that enemy's own think or
//     dying handlers: the exe fires it at its next drain from the shot registry (category, id; a preload line loads
//     its art). x, y default to the enemy's position; power x its attack value; attributes: the touch word (whole
//     number 0..0xFFFFFFFF); marker: handed to the shot (its `marker` field). The enemy's template must be named
//     (option template bat|legion: the list grows with the template's allocator). false: not queued.
//   s.x, s.y, s.vx, s.vy, s.marker, s.owner (hod.get(s, name)): a declared shot's fields (nil for other shots)
//   hod.shot_move(s, vx, vy) -> bool: one of the mod's own shots' velocity (px/s; the exe moves it)
//   hod.shot_end(s) -> bool: one of the mod's own shots ends at its next think by its template's end (option template
//     legion_body)
//   hod.ceiling_push(x, y) -> integer or nil: the stage ceiling's push-out at (x, y) (non-zero: a ceiling there), a
//     game call as floor_push
// --- part D2: the souls' and spells' shots (the skill factory's, 82487EF8 -> 8248E1C8; shot lines cover them too) ---
//   s.owner: the enemy or player that owns the shot (a player only once the engine has seen it this stage), else nil
//   s.level (integer, module +0x204), s.struck (integer: changes when the game records a new contact on the shot),
//   s.ends (integer) with a template that has an end_now slot (zombie_soul), else nil
//   (spec v0.30 D) e.<name>, s.<name>, hod.get(h, "<name>"): the catalogued fields of the declaration's template and
//     base (tools/enemyhost/catalogue.json; hod.get also takes elements, "floor_probe[2]", "layer[0].shown") and the
//     templates' signs (zombie_soul's s.dir, 1/-1); nil when the template doesn't match or the bytes can't be read.
//     s.state, s.wall_left, s.wall_right and s.dir keep their names as catalogued fields and a sign
//   hod.shot_place(s, x, y) -> bool: one of the mod's own shots' position, now (pixels)
//   hod.shot_keep(s, on) -> bool: (template zombie_soul) while on, the template's "end now" (vtable s16, e.g. on a hit)
//     is swallowed and counted in s.ends; the script ends the shot itself (hod.shot_end)
//   hod.spawn_shot(s, {kind, id, x = s.x, y = s.y, dir = s.dir or 1, level = s.level}) -> shot or nil: a shot from the
//     game's skill factory (kind 0..11, id 0..0xFFFF), owned by s's owner (its hits are that player's or enemy's);
//     only from s's own shot_think handlers; a shot of a declared module thinks from the next frame
static const PlayerFieldName kShotFields[] = {{"x", SF_X, 0},          {"y", SF_Y, 0},           {"vx", SF_VX, 0},
                                              {"vy", SF_VY, 0},        {"marker", SF_MARKER, 2}, {"owner", SF_OWNER, 3},
                                              {"level", SF_LEVEL, 2},  {"struck", SF_STRUCK, 2}, {"ends", SF_ENDS, 2}};
static int shot_field_of(const char* name, size_t n, uint8_t* type) {
  for (const auto& f : kShotFields)
    if (strlen(f.name) == n && !memcmp(f.name, name, n)) {
      *type = f.type;
      return f.field;
    }
  return tmpl_field_code(name, n, true, type);
}
// Phase 2: the live shot object (the exe wrapper) of h (0: stale or not a shot)
static uint32_t shot_guest(uint64_t h) {
  HandleSlot hs;
  if (!h || !handle_get(g_handles, h, K_SHOT, &hs)) return 0;
  return (uint32_t)hs.ref;
}
static int push_shot_field(lua_State* L, uint64_t h, int field, uint8_t type) {
  bh_engine_enter(L);
  uint32_t g = shot_guest(h);
  double v = 0;
  bool ok = g && game_shot_decl(g) >= 0 && game_shot_field(g, field, &v);
  uint64_t owner = 0;
  if (ok && type == 3) {   // (the owner enemy's handle, made as its think would; else a player the engine has seen)
    uint32_t e = v > 0 && v <= 4294967295.0 ? (uint32_t)v : 0;
    owner = e ? obj_get(e, K_ENEMY) : 0;
    double cv = 0;
    if (!owner && game_shot_field(g, SF_CASTER, &cv) && cv > 0 && cv <= 4294967295.0) {
      Kind have = K_NONE;
      uint64_t ph = obj_find((uint32_t)cv, &have);
      owner = have == K_PLAYER ? ph : 0;
    }
  }
  bh_engine_leave(L);
  if (!ok || (type == 3 && !owner)) lua_pushnil(L);
  else if (type == 3) lm_push_handle(L, owner);
  else if (type == 2) lua_pushinteger(L, (lua_Integer)v);
  else lua_pushnumber(L, v);
  return 1;
}
// Phase 2: the wrapper of h when it is one of this mod's own declared shots (0: not)
static uint32_t own_shot_guest(lua_State* L, uint64_t h) {
  uint32_t g = shot_guest(h);
  int d = g ? game_shot_decl(g) : -1;
  return d >= 0 && d < g_nenemy_decls && g_enemy_decls[d].shot && g_enemy_decls[d].mod == lm_of(L)->mod->index ? g : 0;
}
// An optional number field of table idx (absent: def); false: there but not a finite number in [lo, hi]
static bool opt_num(lua_State* L, int idx, const char* k, double def, double lo, double hi, double* out) {
  int t = lua_getfield(L, idx, k);
  bool ok = true;
  if (t == LUA_TNIL) *out = def;
  else {
    int isnum = 0;
    double v = lua_tonumberx(L, -1, &isnum);
    ok = t == LUA_TNUMBER && isnum && std::isfinite(v) && v >= lo && v <= hi;
    *out = v;
  }
  lua_pop(L, 1);
  return ok;
}
// An optional whole-number field (absent: def); false: there but not an integer in [lo, hi]
static bool opt_int(lua_State* L, int idx, const char* k, lua_Integer def, lua_Integer lo, lua_Integer hi, lua_Integer* out) {
  int t = lua_getfield(L, idx, k);
  bool ok = true;
  if (t == LUA_TNIL) *out = def;
  else {
    int isint = 0;
    lua_Integer v = lua_tointegerx(L, -1, &isint);
    ok = t == LUA_TNUMBER && isint && v >= lo && v <= hi;
    *out = v;
  }
  lua_pop(L, 1);
  return ok;
}
static int api_enemy_shot(lua_State* L) {
  bool named = false;   // (its id is a shot's the request named, not a number)
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) named = lua_item_table(L, 2, "hod.enemy_shot", "category", "id", true, true, true);   // (api 2: item = ..., shot = ...)
#endif
  const char* fn = "hod.enemy_shot";
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "%s: the first argument must be an enemy", fn);
  luaL_checktype(L, 2, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 2)) {   // (only known names: a typo is an error, not a silent default)
    const char* k = lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : nullptr;
    if (!k || (strcmp(k, "id") && strcmp(k, "category") && strcmp(k, "x") && strcmp(k, "y") && strcmp(k, "power") &&
               strcmp(k, "attributes") && strcmp(k, "marker")))
      return luaL_error(L, "%s: unknown request field '%s'", fn, k ? k : "?");
    lua_pop(L, 1);
  }
  lua_Integer id = 0, cat = 0, attrs = 0, marker = 0;
  double x = 0, y = 0, power = 0;
  bool has_id = lua_getfield(L, 2, "id") != LUA_TNIL;
  lua_pop(L, 1);
  if (!has_id) return luaL_error(L, "%s: the request needs an id", fn);
  if (!opt_int(L, 2, "id", 0, 0, named ? 0xFFFFFFFFll : kMaxShotId, &id)) return luaL_error(L, "%s: id must be a whole number 0..0xFFFF", fn);
  if (!opt_int(L, 2, "category", 11, 0, kMaxShotCategory, &cat)) return luaL_error(L, "%s: category must be 0..11", fn);
  if (!opt_int(L, 2, "attributes", 0x40000000, 0, 0xFFFFFFFFll, &attrs) || !opt_int(L, 2, "marker", 0, 0, 0xFFFFFFFFll, &marker))
    return luaL_error(L, "%s: attributes and marker must be whole numbers 0..0xFFFFFFFF", fn);
  if (!opt_num(L, 2, "power", 1, 0, 1000, &power)) return luaL_error(L, "%s: power must be a number 0..1000", fn);
  bool has_x = lua_getfield(L, 2, "x") != LUA_TNIL;
  lua_pop(L, 1);
  bool has_y = lua_getfield(L, 2, "y") != LUA_TNIL;
  lua_pop(L, 1);
  if (!opt_num(L, 2, "x", 0, -2e9, 2e9, &x) || !opt_num(L, 2, "y", 0, -2e9, 2e9, &y))
    return luaL_error(L, "%s: x and y must be numbers (at most 2e9 away)", fn);
  lm_charge(L, kGameCallCost);
  bh_engine_enter(L);
  uint32_t g = own_enemy_guest(L, h);
  double alive = 0, seq = 0, ex = 0, ey = 0;
  bool ok = g && ((game_enemy_field(g, EF_ALIVE, &alive) && alive == 1) || (game_enemy_field(g, EF_DEATH_TICKS, &seq) && seq > 0));
  if (ok && !has_x) ok = game_enemy_field(g, EF_X, &ex), x = ex;
  if (ok && !has_y) ok = game_enemy_field(g, EF_Y, &ey), y = ey;
  bh_engine_leave(L);
  if (ok) {   // (a game call: outside the engine's own locks)
    EnemyShotReq r = {(uint32_t)cat, (uint32_t)id, x, y, power, (uint32_t)attrs, (uint32_t)marker};
    ok = game_enemy_shot(g, r);
  }
  lua_pushboolean(L, ok);
  return 1;
}
static int api_shot_move(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "hod.shot_move: the first argument must be a shot");
  double vx = luaL_checknumber(L, 2), vy = luaL_checknumber(L, 3);
  if (!std::isfinite(vx) || !std::isfinite(vy) || fabs(vx) > 1e5 || fabs(vy) > 1e5)
    return luaL_error(L, "hod.shot_move: the speeds must be numbers from -100000 to 100000 (px/s)");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  bool ok = g && game_shot_op(g, SO_MOVE, vx, vy);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_shot_end(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "hod.shot_end: the argument must be a shot");
  const char* how = lua_isnoneornil(L, 2) ? nullptr : luaL_checkstring(L, 2);
  if (how && strcmp(how, "die")) return luaL_error(L, "hod.shot_end: the second argument must be \"die\" or nil");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  bool ok = g && game_shot_op(g, SO_END, how ? 1 : 0);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

// --- part E: sprites, the boss start, a shot's own mode ----------------------------------------------------------------
//   hod.enemy_sprite(e, {anim, flip, shown, palette}) -> bool: one of the mod's own enemies (template bat: its sprite
//     +0x2B8; legion: layer 0 of +0x2C8); only the keys given change; anim restarts the animation (send changes only)
//   hod.shot_sprite(s, {anim, flip, shown, rotation, scale_x, scale_y, hide_layers}) -> bool: one of the mod's own shots
//     (template legion_body or zombie_soul: the body sprite +0x258); anim is applied only when it differs;
//     hide_layers = true hides the setup's extra layers (+0x268..+0x26C)
//   hod.enemy_boss_start(e) -> bool: the stand-in's boss mark (+62 = 1: the fight and its music start), alive only
//   hod.shot_mode(s, "beside"|"instead"|nil) -> bool: this shot's think mode from its next think (nil: its line's)
//   hod.shot_end(s, "die") (template legion_body): the body's death spray (state 2) instead of gone at once (4)
static int sprite_table(lua_State* L, const char* fn, bool shot, SpriteSet* out) {
  luaL_checktype(L, 2, LUA_TTABLE);
  *out = SpriteSet{};
  lua_pushnil(L);
  while (lua_next(L, 2)) {
    const char* k = lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : nullptr;
    int t = lua_type(L, -1);
    auto bad = [&](const char* what) { return luaL_error(L, "%s: %s must be %s", fn, k, what); };
    if (!k) return luaL_error(L, "%s: the keys must be names", fn);
    if (!strcmp(k, "anim") || (!shot && !strcmp(k, "palette"))) {
      int isint = 0;
      lua_Integer v = lua_tointegerx(L, -1, &isint);
      if (t != LUA_TNUMBER || !isint || v < 0 || v > 0xFFFF) return bad("a whole number 0..0xFFFF");
      if (k[0] == 'a') out->has |= SS_ANIM, out->anim = (uint32_t)v;
      else out->has |= SS_PALETTE, out->palette = (uint16_t)v;
    } else if (!strcmp(k, "flip") || !strcmp(k, "shown") || (shot && !strcmp(k, "hide_layers"))) {
      if (t != LUA_TBOOLEAN) return bad("a boolean");
      bool v = lua_toboolean(L, -1);
      if (k[0] == 'f') out->has |= SS_FLIP, out->flip = v;
      else if (k[0] == 's') out->has |= SS_SHOWN, out->shown = v;
      else if (v) out->has |= SS_HIDE_LAYERS;
    } else if (shot && (!strcmp(k, "rotation") || !strcmp(k, "scale_x") || !strcmp(k, "scale_y"))) {
      double v = t == LUA_TNUMBER ? lua_tonumber(L, -1) : NAN;
      bool rot = k[0] == 'r';
      if (!std::isfinite(v) || (rot ? fabs(v) > 1000 : (v < 0 || v > 100)))
        return bad(rot ? "a number from -1000 to 1000 (radians)" : "a number 0..100");
      if (rot) out->has |= SS_ROT, out->rot = (float)v;
      else if (k[6] == 'x') out->has |= SS_SX, out->sx = (float)v;
      else out->has |= SS_SY, out->sy = (float)v;
    } else {
      return luaL_error(L, "%s: unknown key '%s'", fn, k);
    }
    lua_pop(L, 1);
  }
  return 0;
}
static int api_enemy_sprite(lua_State* L) {
  const char* fn = "hod.enemy_sprite";
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "%s: the first argument must be an enemy", fn);
  SpriteSet s;
  sprite_table(L, fn, false, &s);
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_enemy_guest(L, h);
  bool ok = g && game_enemy_sprite(g, s);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_shot_sprite(lua_State* L) {
  const char* fn = "hod.shot_sprite";
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "%s: the first argument must be a shot", fn);
  SpriteSet s;
  sprite_table(L, fn, true, &s);
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  bool ok = g && game_shot_sprite(g, s);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_enemy_boss_start(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "hod.enemy_boss_start: the argument must be an enemy");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_enemy_guest(L, h);
  double alive = 0;
  bool ok = g && game_enemy_field(g, EF_ALIVE, &alive) && alive == 1 && game_enemy_op(g, EO_BOSS_START);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_shot_mode(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "hod.shot_mode: the first argument must be a shot");
  const char* m = lua_isnoneornil(L, 2) ? nullptr : luaL_checkstring(L, 2);
  int mode = !m ? 0 : !strcmp(m, "beside") ? 1 : !strcmp(m, "instead") ? 2 : -1;
  if (mode < 0) return luaL_error(L, "hod.shot_mode: the mode must be \"beside\", \"instead\" or nil");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  bool ok = g && game_shot_op(g, SO_MODE, mode);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_shot_place(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "hod.shot_place: the first argument must be a shot");
  double x = luaL_checknumber(L, 2), y = luaL_checknumber(L, 3);
  if (!std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9)
    return luaL_error(L, "hod.shot_place: x and y must be numbers (at most 2e9 away)");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  bool ok = g && game_shot_op(g, SO_PLACE, x, y);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_shot_keep(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "hod.shot_keep: the first argument must be a shot");
  luaL_checktype(L, 2, LUA_TBOOLEAN);
  bool on = lua_toboolean(L, 2);
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  bool ok = g && game_shot_op(g, SO_KEEP, on ? 1 : 0);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_spawn_shot(lua_State* L) {
  bool named = false;   // (as enemy_shot's)
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) named = lua_item_table(L, 2, "hod.spawn_shot", "kind", "id", true, false, true);   // (api 2: item = ..., shot = ...)
#endif
  const char* fn = "hod.spawn_shot";
  uint64_t h = lm_to_handle(L, 1, K_SHOT);
  if (!h) return luaL_error(L, "%s: the first argument must be a shot", fn);
  luaL_checktype(L, 2, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 2)) {   // (only known names)
    const char* k = lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : nullptr;
    if (!k || (strcmp(k, "kind") && strcmp(k, "id") && strcmp(k, "x") && strcmp(k, "y") && strcmp(k, "dir") && strcmp(k, "level")))
      return luaL_error(L, "%s: unknown field '%s'", fn, k ? k : "?");
    lua_pop(L, 1);
  }
  bool has_kind = lua_getfield(L, 2, "kind") != LUA_TNIL;
  lua_pop(L, 1);
  bool has_id = lua_getfield(L, 2, "id") != LUA_TNIL;
  lua_pop(L, 1);
  if (!has_kind || !has_id) return luaL_error(L, "%s: kind and id are needed", fn);
  lua_Integer kind = 0, id = 0, dir = 0, level = -1;
  double x = 0, y = 0;
  if (!opt_int(L, 2, "kind", 0, 0, kMaxShotCategory, &kind)) return luaL_error(L, "%s: kind must be 0..11", fn);
  if (!opt_int(L, 2, "id", 0, 0, named ? 0xFFFFFFFFll : kMaxShotId, &id)) return luaL_error(L, "%s: id must be a whole number 0..0xFFFF", fn);
#ifdef HOD_FORK_HOST
  if (named && !own_shot_spawns((uint32_t)kind, (uint32_t)id)) return luaL_error(L, "%s ({item = \"<name>\"})", kSpawnByItem);
#endif
  if (!opt_int(L, 2, "dir", 0, -1, 1, &dir) || (lua_getfield(L, 2, "dir") != LUA_TNIL && dir == 0))
    return luaL_error(L, "%s: dir must be 1 or -1", fn);
  lua_pop(L, 1);
  if (!opt_int(L, 2, "level", -1, 0, 98, &level)) return luaL_error(L, "%s: level must be a whole number 0..98", fn);
  bool has_x = lua_getfield(L, 2, "x") != LUA_TNIL;
  lua_pop(L, 1);
  bool has_y = lua_getfield(L, 2, "y") != LUA_TNIL;
  lua_pop(L, 1);
  if (!opt_num(L, 2, "x", 0, -2e9, 2e9, &x) || !opt_num(L, 2, "y", 0, -2e9, 2e9, &y))
    return luaL_error(L, "%s: x and y must be numbers (at most 2e9 away)", fn);
  lm_charge(L, kGameCallCost);
  bh_engine_enter(L);
  uint32_t g = own_shot_guest(L, h);
  double v = 0;
  bool ok = g != 0;
  if (ok && !has_x) ok = game_shot_field(g, SF_X, &v), x = v;
  if (ok && !has_y) ok = game_shot_field(g, SF_Y, &v), y = v;
  uint8_t dt = 0;
  int dir_code = tmpl_field_code("dir", 3, true, &dt);   // (the template's `dir` sign, if it has one)
  if (ok && !dir) dir = dir_code >= 0 && game_shot_field(g, dir_code, &v) && v < 0 ? -1 : 1;
  if (ok && level < 0) level = game_shot_field(g, SF_LEVEL, &v) && v >= 0 && v <= 98 ? (lua_Integer)v : 0;
  bh_engine_leave(L);
  uint32_t w = 0;
  if (ok) {   // (a game call: outside the engine's own locks)
    ShotSpawn r = {(uint32_t)kind, (uint32_t)id, x, y, (int32_t)dir, (uint32_t)level};
    w = game_spawn_shot(g, r);
  }
  uint64_t nh = 0;
  if (w) {
    bh_engine_enter(L);
    nh = obj_get_early(w, K_SHOT);   // (its spawn event, drained later, adopts this handle)
    bh_engine_leave(L);
  }
  if (nh) lm_push_handle(L, nh);
  else lua_pushnil(L);
  return 1;
}

// --- the enemy and shot calls as WASM imports (Lua/WASM parity, user 2026-12-03) ---------------------------------------
// The same rules as the Lua calls above (the mod's own enemies and shots; enemy_shot only from the enemy's own think or
// dying handlers, spawn_shot from the shot's own shot_think). Tables become arguments; NaN or -1 is "not given":
//   enemy_move(e, vx, vy), enemy_kill(e), enemy_boss_start(e) -> i32 (1 done, 0 not)
//   enemy_shot(e, id, category, x, y, power, attributes, marker) -> i32: x, y NaN = the enemy's position
//   enemy_sprite(e, has, anim, flip, shown, palette) -> i32: has = bits 1 anim, 2 flip, 4 shown, 8 palette
//   shot_move(s, vx, vy), shot_place(s, x, y), shot_end(s, die 0/1), shot_mode(s, 0 its line's / 1 beside /
//     2 instead), shot_keep(s, on 0/1) -> i32
//   shot_sprite(s, has, anim, flip, shown, rotation, scale_x, scale_y) -> i32: has = bits 1 anim, 2 flip, 4 shown,
//     16 rotation, 32 scale_x, 64 scale_y, 128 hide_layers
//   spawn_shot(s, kind, id, x, y, dir, level) -> the new shot, 0 nil: x, y NaN = s's; dir 0 = s's; level -1 = s's
//   shot_owner(s) -> the owner enemy or player, 0 nil (get_num can't return a handle)
//   decl_id(h, dst, cap) -> i32: the id of the mod's own enemy or shot line h is (a WASM think, dying or shot_think
//     handler gets every declaration of its mod: Lua's {enemy = id} / {shot = id} filters), its length (copied when it
//     fits), 0 for anything else
static uint32_t own_enemy_guest_m(const Mod& m, uint64_t h) {
  uint32_t g = enemy_guest(h);
  int d = g ? game_enemy_decl(g) : -1;
  return d >= 0 && d < g_nenemy_decls && g_enemy_decls[d].mod == m.index ? g : 0;
}
static uint32_t own_shot_guest_m(const Mod& m, uint64_t h) {
  uint32_t g = shot_guest(h);
  int d = g ? game_shot_decl(g) : -1;
  return d >= 0 && d < g_nenemy_decls && g_enemy_decls[d].shot && g_enemy_decls[d].mod == m.index ? g : 0;
}
// The live handle of kind k that WASM i32 w names; 0 when it is stale or another kind (the call answers 0)
static uint64_t wg_kind_handle(int32_t w, Kind k) {
  uint64_t h = w ? handle_of_wasm(w) : 0;
  return h && handle_kind(h) == k ? h : 0;
}
static bool enemy_live_or_dying(uint32_t g) {
  double alive = 0, seq = 0;
  return (game_enemy_field(g, EF_ALIVE, &alive) && alive == 1) || (game_enemy_field(g, EF_DEATH_TICKS, &seq) && seq > 0);
}
#define BH_WMOD ((WasmMod*)m3_GetUserData(runtime))->mod
#define BH_WPAY(c) \
  if (!wm_pay(runtime, (c))) m3ApiTrap(wm_pay_trap(runtime))
m3ApiRawFunction(wapi_enemy_move) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(double, vx);
  m3ApiGetArg(double, vy);
  if (!we) m3ApiTrap("hod.enemy_move: the first argument must be an enemy");
  if (!std::isfinite(vx) || !std::isfinite(vy) || fabs(vx) > 1e5 || fabs(vy) > 1e5)
    m3ApiTrap("hod.enemy_move: the speeds must be numbers from -100000 to 100000 (px/s)");
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(we, K_ENEMY);
  uint32_t g = h ? own_enemy_guest_m(*BH_WMOD, h) : 0;
  m3ApiReturn(g && enemy_live_or_dying(g) && game_enemy_op(g, EO_MOVE, vx, vy) ? 1 : 0);
}
// enemy_path(e, speed, flying, dst) -> 1 walk, 0 wait, 2 end, -1 none: Lua's hod.enemy_path; vx, vy (f64 px/s) at dst
m3ApiRawFunction(wapi_enemy_path) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(double, sp);
  m3ApiGetArg(int32_t, fly);
  m3ApiGetArgMem(double*, dst);
  if (!we) m3ApiTrap("hod.enemy_path: the first argument must be an enemy");
  if (!std::isfinite(sp) || sp < 0 || sp > 4800)
    m3ApiTrap("hod.enemy_path: the speed must be a number from 0 to 4800 (px/s; 0: the path's own)");
  m3ApiCheckMem(dst, 2 * sizeof(double));
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(we, K_ENEMY);
  double v[2] = {0, 0};
  int k = enemy_path_step(h ? own_enemy_guest_m(*BH_WMOD, h) : 0, sp, fly != 0, &v[0], &v[1]);
  memcpy(dst, v, sizeof v);
  m3ApiReturn(k);
}
m3ApiRawFunction(wapi_enemy_kill) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  if (!we) m3ApiTrap("hod.enemy_kill: the argument must be an enemy");
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(we, K_ENEMY);
  uint32_t g = h ? own_enemy_guest_m(*BH_WMOD, h) : 0;
  double alive = 0;
  m3ApiReturn(g && game_enemy_field(g, EF_ALIVE, &alive) && alive == 1 && game_enemy_op(g, EO_KILL) ? 1 : 0);
}
m3ApiRawFunction(wapi_enemy_boss_start) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  if (!we) m3ApiTrap("hod.enemy_boss_start: the argument must be an enemy");
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(we, K_ENEMY);
  uint32_t g = h ? own_enemy_guest_m(*BH_WMOD, h) : 0;
  double alive = 0;
  m3ApiReturn(g && game_enemy_field(g, EF_ALIVE, &alive) && alive == 1 && game_enemy_op(g, EO_BOSS_START) ? 1 : 0);
}
m3ApiRawFunction(wapi_enemy_shot) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, cat);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, power);
  m3ApiGetArg(uint32_t, attrs);
  m3ApiGetArg(uint32_t, marker);
  if (!we) m3ApiTrap("hod.enemy_shot: the first argument must be an enemy");
  bool named = false;   // (its id is a shot value's, not a number)
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (api 2: (item value, 0); or (id, 11), the game's own enemy shots, which are no items)
    if (bhfork::wasm_is_item(id) || bhfork::wasm_is_shot(id)) {
      int32_t k2 = id;
      BH_WSHOT_CAST("hod.enemy_shot", k2, id, named, 0);
      cat = k2;
    } else if (cat != 11) {
      m3ApiTrap("hod.enemy_shot: an item is a value of the import item, not a number");
    }
  }
#endif
  if (!named && (id < 0 || (uint32_t)id > kMaxShotId)) m3ApiTrap("hod.enemy_shot: id must be 0..0xFFFF");
  if (cat < 0 || (uint32_t)cat > kMaxShotCategory) m3ApiTrap("hod.enemy_shot: category must be 0..11");
  if (!(power >= 0 && power <= 1000)) m3ApiTrap("hod.enemy_shot: power must be a number 0..1000");
  bool has_x = !std::isnan(x), has_y = !std::isnan(y);
  if ((has_x && !(fabs(x) <= 2e9)) || (has_y && !(fabs(y) <= 2e9)))
    m3ApiTrap("hod.enemy_shot: x and y must be numbers (at most 2e9 away; NaN: the enemy's)");
  BH_WPAY(kGameCallCost);
  uint64_t h = wg_kind_handle(we, K_ENEMY);
  uint32_t g = h ? own_enemy_guest_m(*BH_WMOD, h) : 0;
  double ex = 0, ey = 0;
  bool ok = g && enemy_live_or_dying(g);
  if (ok && !has_x) ok = game_enemy_field(g, EF_X, &ex), x = ex;
  if (ok && !has_y) ok = game_enemy_field(g, EF_Y, &ey), y = ey;
  if (ok) {
    EnemyShotReq r = {(uint32_t)cat, (uint32_t)id, x, y, power, attrs, marker};
    ok = game_enemy_shot(g, r);
  }
  m3ApiReturn(ok ? 1 : 0);
}
m3ApiRawFunction(wapi_enemy_sprite) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(int32_t, has);
  m3ApiGetArg(int32_t, anim);
  m3ApiGetArg(int32_t, flip);
  m3ApiGetArg(int32_t, shown);
  m3ApiGetArg(int32_t, palette);
  if (!we) m3ApiTrap("hod.enemy_sprite: the first argument must be an enemy");
  if (has & ~(SS_ANIM | SS_FLIP | SS_SHOWN | SS_PALETTE)) m3ApiTrap("hod.enemy_sprite: has is bits 1 anim, 2 flip, 4 shown, 8 palette");
  if (((has & SS_ANIM) && (anim < 0 || anim > 0xFFFF)) || ((has & SS_PALETTE) && (palette < 0 || palette > 0xFFFF)))
    m3ApiTrap("hod.enemy_sprite: anim and palette are 0..0xFFFF");
  if (((has & SS_FLIP) && flip != 0 && flip != 1) || ((has & SS_SHOWN) && shown != 0 && shown != 1))
    m3ApiTrap("hod.enemy_sprite: flip and shown are 0 or 1");
  BH_WPAY(kGetCost);
  SpriteSet s{};
  s.has = (uint16_t)has, s.anim = (uint32_t)anim, s.flip = flip != 0, s.shown = shown != 0, s.palette = (uint16_t)palette;
  uint64_t h = wg_kind_handle(we, K_ENEMY);
  uint32_t g = h ? own_enemy_guest_m(*BH_WMOD, h) : 0;
  m3ApiReturn(g && game_enemy_sprite(g, s) ? 1 : 0);
}
m3ApiRawFunction(wapi_shot_move) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, ws);
  m3ApiGetArg(double, vx);
  m3ApiGetArg(double, vy);
  if (!ws) m3ApiTrap("hod.shot_move: the first argument must be a shot");
  if (!std::isfinite(vx) || !std::isfinite(vy) || fabs(vx) > 1e5 || fabs(vy) > 1e5)
    m3ApiTrap("hod.shot_move: the speeds must be numbers from -100000 to 100000 (px/s)");
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(ws, K_SHOT);
  uint32_t g = h ? own_shot_guest_m(*BH_WMOD, h) : 0;
  m3ApiReturn(g && game_shot_op(g, SO_MOVE, vx, vy) ? 1 : 0);
}
m3ApiRawFunction(wapi_shot_place) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, ws);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!ws) m3ApiTrap("hod.shot_place: the first argument must be a shot");
  if (!std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9)
    m3ApiTrap("hod.shot_place: x and y must be numbers (at most 2e9 away)");
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(ws, K_SHOT);
  uint32_t g = h ? own_shot_guest_m(*BH_WMOD, h) : 0;
  m3ApiReturn(g && game_shot_op(g, SO_PLACE, x, y) ? 1 : 0);
}
// shot_end, shot_mode, shot_keep: one small integer argument each
#define BH_SHOT_OP(fnname, what, op, lo, hi, msg)                     \
  m3ApiRawFunction(fnname) {                                          \
    m3ApiReturnType(int32_t);                                         \
    m3ApiGetArg(int32_t, ws);                                         \
    m3ApiGetArg(int32_t, v);                                          \
    if (!ws) m3ApiTrap(what ": the first argument must be a shot");   \
    if (v < (lo) || v > (hi)) m3ApiTrap(what ": " msg);               \
    BH_WPAY(kGetCost);                                                \
    uint64_t h = wg_kind_handle(ws, K_SHOT);                          \
    uint32_t g = h ? own_shot_guest_m(*BH_WMOD, h) : 0;               \
    m3ApiReturn(g && game_shot_op(g, op, v) ? 1 : 0);                 \
  }
BH_SHOT_OP(wapi_shot_end, "hod.shot_end", SO_END, 0, 1, "the second argument is 1 (\"die\") or 0")
BH_SHOT_OP(wapi_shot_mode, "hod.shot_mode", SO_MODE, 0, 2, "the mode is 0 (its line's), 1 (beside) or 2 (instead)")
BH_SHOT_OP(wapi_shot_keep, "hod.shot_keep", SO_KEEP, 0, 1, "on is 1 or 0")
#undef BH_SHOT_OP
m3ApiRawFunction(wapi_shot_sprite) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, ws);
  m3ApiGetArg(int32_t, has);
  m3ApiGetArg(int32_t, anim);
  m3ApiGetArg(int32_t, flip);
  m3ApiGetArg(int32_t, shown);
  m3ApiGetArg(double, rot);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  if (!ws) m3ApiTrap("hod.shot_sprite: the first argument must be a shot");
  if (has & ~(SS_ANIM | SS_FLIP | SS_SHOWN | SS_ROT | SS_SX | SS_SY | SS_HIDE_LAYERS))
    m3ApiTrap("hod.shot_sprite: has is bits 1 anim, 2 flip, 4 shown, 16 rotation, 32 scale_x, 64 scale_y, 128 hide_layers");
  if ((has & SS_ANIM) && (anim < 0 || anim > 0xFFFF)) m3ApiTrap("hod.shot_sprite: anim is 0..0xFFFF");
  if (((has & SS_FLIP) && flip != 0 && flip != 1) || ((has & SS_SHOWN) && shown != 0 && shown != 1))
    m3ApiTrap("hod.shot_sprite: flip and shown are 0 or 1");
  if ((has & SS_ROT) && !(fabs(rot) <= 1000)) m3ApiTrap("hod.shot_sprite: rotation is -1000 to 1000 (radians)");
  if (((has & SS_SX) && !(sx >= 0 && sx <= 100)) || ((has & SS_SY) && !(sy >= 0 && sy <= 100)))
    m3ApiTrap("hod.shot_sprite: scale_x and scale_y are 0..100");
  BH_WPAY(kGetCost);
  SpriteSet s{};
  s.has = (uint16_t)has, s.anim = (uint32_t)anim, s.flip = flip != 0, s.shown = shown != 0;
  s.rot = (float)rot, s.sx = (float)sx, s.sy = (float)sy;
  uint64_t h = wg_kind_handle(ws, K_SHOT);
  uint32_t g = h ? own_shot_guest_m(*BH_WMOD, h) : 0;
  m3ApiReturn(g && game_shot_sprite(g, s) ? 1 : 0);
}
m3ApiRawFunction(wapi_spawn_shot) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, ws);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(int32_t, dir);
  m3ApiGetArg(int32_t, level);
  if (!ws) m3ApiTrap("hod.spawn_shot: the first argument must be a shot");
  bool named = false;   // (as enemy_shot's)
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) BH_WSHOT_CAST("hod.spawn_shot", kind, id, named, 0);   // (api 2: (item value or shot, 0) where (kind, id) was)
  if (named && !own_shot_spawns((uint32_t)kind, (uint32_t)id)) m3ApiTrap(kSpawnByItem);
#endif
  if (kind < 0 || (uint32_t)kind > kMaxShotCategory) m3ApiTrap("hod.spawn_shot: kind must be 0..11");
  if (!named && (id < 0 || (uint32_t)id > kMaxShotId)) m3ApiTrap("hod.spawn_shot: id must be 0..0xFFFF");
  if (dir < -1 || dir > 1) m3ApiTrap("hod.spawn_shot: dir is 1, -1 or 0 (the shot's)");
  if (level < -1 || level > 98) m3ApiTrap("hod.spawn_shot: level is 0..98 or -1 (the shot's)");
  bool has_x = !std::isnan(x), has_y = !std::isnan(y);
  if ((has_x && !(fabs(x) <= 2e9)) || (has_y && !(fabs(y) <= 2e9)))
    m3ApiTrap("hod.spawn_shot: x and y must be numbers (at most 2e9 away; NaN: the shot's)");
  BH_WPAY(kGameCallCost);
  uint64_t h = wg_kind_handle(ws, K_SHOT);
  uint32_t g = h ? own_shot_guest_m(*BH_WMOD, h) : 0;
  double v = 0;
  bool ok = g != 0;
  if (ok && !has_x) ok = game_shot_field(g, SF_X, &v), x = v;
  if (ok && !has_y) ok = game_shot_field(g, SF_Y, &v), y = v;
  uint8_t dt = 0;
  int dir_code = tmpl_field_code("dir", 3, true, &dt);   // (as Lua's: the template's `dir` sign, if it has one)
  if (ok && !dir) dir = dir_code >= 0 && game_shot_field(g, dir_code, &v) && v < 0 ? -1 : 1;
  if (ok && level < 0) level = game_shot_field(g, SF_LEVEL, &v) && v >= 0 && v <= 98 ? (int32_t)v : 0;
  uint32_t w = 0;
  if (ok) {
    ShotSpawn r = {(uint32_t)kind, (uint32_t)id, x, y, dir, (uint32_t)level};
    w = game_spawn_shot(g, r);
  }
  uint64_t nh = w ? obj_get_early(w, K_SHOT) : 0;   // (its spawn event, drained later, adopts this handle)
  m3ApiReturn(nh ? wasm_handle(nh) : 0);
}
m3ApiRawFunction(wapi_shot_owner) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, ws);
  if (!ws) m3ApiTrap("hod.shot_owner: the argument must be a shot");
  BH_WPAY(kGetCost);
  uint64_t h = wg_kind_handle(ws, K_SHOT);
  uint32_t g = h ? shot_guest(h) : 0;
  double v = 0;
  uint64_t owner = 0;
  if (g && game_shot_decl(g) >= 0 && game_shot_field(g, SF_OWNER, &v)) {   // (as push_shot_field's owner)
    uint32_t e = v > 0 && v <= 4294967295.0 ? (uint32_t)v : 0;
    owner = e ? obj_get(e, K_ENEMY) : 0;
    double cv = 0;
    if (!owner && game_shot_field(g, SF_CASTER, &cv) && cv > 0 && cv <= 4294967295.0) {
      Kind have = K_NONE;
      uint64_t ph = obj_find((uint32_t)cv, &have);
      owner = have == K_PLAYER ? ph : 0;
    }
  }
  m3ApiReturn(owner ? wasm_handle(owner) : 0);
}
m3ApiRawFunction(wapi_decl_id) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, w);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  if (cap < 0) m3ApiTrap("hod.decl_id: negative buffer length");
  m3ApiCheckMem(dst, (size_t)cap);
  BH_WPAY(kGetCost);
  uint64_t h = w ? handle_of_wasm(w) : 0;
  Kind k = h ? handle_kind(h) : K_NONE;
  uint32_t g = k == K_ENEMY ? own_enemy_guest_m(*BH_WMOD, h) : k == K_SHOT ? own_shot_guest_m(*BH_WMOD, h) : 0;
  int d = !g ? -1 : k == K_ENEMY ? game_enemy_decl(g) : game_shot_decl(g);
  if (d < 0 || d >= g_nenemy_decls) m3ApiReturn(0);
  size_t len = strlen(g_enemy_decls[d].id);
  if (len <= (size_t)cap) memcpy(dst, g_enemy_decls[d].id, len);
  m3ApiReturn((int32_t)len);
}
// kind(h): 1 player, 2 enemy, 3 actor, 4 shot, 0 nil or gone (parity stage 4: WASM's spawn, remove and death
// handlers have no `kind` filter, so they ask)
m3ApiRawFunction(wapi_kind) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, w);
  BH_WPAY(kGetCost);
#ifdef HOD_FORK_HOST   // (api 2: 5 an item value, 6 a character value)
  if (const uint64_t v = wasm_api2(runtime) ? value_of_wasm(w) : 0) m3ApiReturn(handle_kind(v) == K_ITEM ? 5 : 6);
#endif
  uint64_t h = w ? handle_of_wasm(w) : 0;
  Kind k = h ? handle_kind(h) : K_NONE;
  m3ApiReturn(k == K_PLAYER ? 1 : k == K_ENEMY ? 2 : k == K_ACTOR ? 3 : k == K_SHOT ? 4 : 0);
}
#undef BH_WPAY
#undef BH_WMOD

#ifdef HOD_FORK_HOST
// api 2's player fields that are values: "character", "equip.<slot name or 0-14>". A PF_ code, -1: not one, -2: "seat"
static int player_value_field(const char* name, size_t n) {
  if (n == 4 && !memcmp(name, "seat", 4)) return -2;
  if (n > 6 && !memcmp(name, "equip.", 6))
    for (int i = 0; i < kSlots; i++)
      if (strlen(kSlotNames[i]) == n - 6 && !memcmp(kSlotNames[i], name + 6, n - 6)) return PF_EQUIP0 + i;
  uint8_t type = 0;
  const int f = player_field_of(name, n, true, &type);
  return f == PF_CHARACTER || (f >= PF_EQUIP0 && f < PF_EQUIP0 + kSlots) ? f : -1;
}
static const char kSeatGone[] = "seat is a number of this start: use the field character";
// Reads one (0: none now, an empty slot, or no item)
static uint64_t player_value(Mod& m, uint64_t h, int field, const char* name, size_t n) {
  const uint32_t g = h ? player_guest(h) : 0;
  double v = 0;
  const bool ok = g && game_field(g, field, &v);
  rec_read(m, h, name, n, ok ? 2 : -1, v);
  return !ok ? 0 : field == PF_CHARACTER ? char_value_of_id((int64_t)v) : item_value_of_id((int64_t)v);
}
static bool api2_player_field(lua_State* L, uint64_t h, const char* name, size_t n) {
  const int f = player_value_field(name, n);
  if (f == -2) luaL_error(L, "%s", kSeatGone);
  if (f < 0) return false;
  lm_charge(L, kGetCost + kValueCost);
  bh_engine_enter(L);
  const uint64_t v = player_value(*lm_of(L)->mod, h, f, name, n);
  bh_engine_leave(L);
  lm_push_handle(L, v);
  return true;
}
#endif
static int api_get(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_NONE);
  size_t n = 0;
  const char* name = lua_type(L, 2) == LUA_TSTRING ? lua_tolstring(L, 2, &n) : nullptr;
  if (!h) return luaL_error(L, "hod.get: the first argument must be a handle");
  if (!name) return luaL_error(L, "hod.get: the field must be a name");
#ifdef HOD_FORK_HOST
  if (value_kind(handle_kind(h))) {
    lm_charge(L, kGetCost);
    return push_value_field(L, h, name, n) ? 1 : luaL_error(L, "hod.get: unknown field '%s' of %s", name, kKindNames[handle_kind(h)]);
  }
#endif
  if (handle_kind(h) == K_ENEMY) {
    uint8_t type = 0;
    int field = enemy_field_of(name, n, &type);
    if (field < 0) return luaL_error(L, "hod.get: unknown enemy field '%s'", name);
    lm_charge(L, kGetCost);
    return push_enemy_field(L, h, field, type);
  }
  if (handle_kind(h) == K_SHOT) {
    uint8_t type = 0;
    int field = shot_field_of(name, n, &type);
    if (field < 0) return luaL_error(L, "hod.get: unknown shot field '%s'", name);
    lm_charge(L, kGetCost);
    return push_shot_field(L, h, field, type);
  }
  if (handle_kind(h) != K_PLAYER) return luaL_error(L, "hod.get: only players', enemies' and shots' fields are in this engine build");
#ifdef HOD_FORK_HOST
  if (lua_api2(L) && api2_player_field(L, h, name, n)) return 1;
#endif
  uint8_t type = 0;
  int field = player_field_of(name, n, true, &type);
  if (field < 0) {   // (a host character's fields: bh_character.h)
    lm_charge(L, kGetCost);
    int r = char_get_field(L, h, name, n);
    if (r >= 0) return rec_read_top(L, h, name, n), r;   // (hod.debug.record: the read, bh_record.h)
    return luaL_error(L, "hod.get: unknown player field '%s'", name);
  }
  lm_charge(L, kGetCost);
  int r = push_player_field(L, h, field, type);
  rec_read_top(L, h, name, n);
  return r;
}

// p.<field>: the handles' shared resolver (nil for anything it doesn't know: other kinds, other names)
static int handle_field_get(lua_State* L, uint64_t h, const char* key, size_t n, int) {
  uint8_t type = 0;
#ifdef HOD_FORK_HOST
  if (value_kind(handle_kind(h))) {
    lm_charge(L, kGetCost);
    if (!push_value_field(L, h, key, n)) lua_pushnil(L);
    return 1;
  }
#endif
  if (handle_kind(h) == K_ENEMY) {
    int ef = memchr(key, '[', n) ? -1 : enemy_field_of(key, n, &type);
    if (ef < 0) {
      lua_pushnil(L);
      return 1;
    }
    lm_charge(L, kGetCost);
    return push_enemy_field(L, h, ef, type);
  }
  if (handle_kind(h) == K_SHOT) {
    int sf = memchr(key, '[', n) ? -1 : shot_field_of(key, n, &type);
    if (sf < 0) {
      lua_pushnil(L);
      return 1;
    }
    lm_charge(L, kGetCost);
    return push_shot_field(L, h, sf, type);
  }
  if (handle_kind(h) == K_PLAYER && n == 4 && !memcmp(key, "body", 4)) {   // (p.body: {frame = ..., anim = ...}, G1)
    lm_charge(L, kGetCost);
    push_player_field(L, h, PF_BODY_FRAME, 2);
    if (lua_isnil(L, -1)) return 1;
    lua_createtable(L, 0, 2);
    lua_insert(L, -2);
    lua_setfield(L, -2, "frame");
    push_player_field(L, h, PF_BODY_ANIM, 2);   // (v0.75; nil when unreadable)
    lua_setfield(L, -2, "anim");
    return 1;
  }
#ifdef HOD_FORK_HOST
  if (handle_kind(h) == K_PLAYER && lua_api2(L)) {
    if (n == 5 && !memcmp(key, "equip", 5)) {   // (p.equip: {<slot name> = item}, an empty slot is nil)
      uint64_t v[kSlots];
      lm_charge(L, kGetCost + kValueCost * kSlots);
      bh_engine_enter(L);
      for (int i = 0; i < kSlots; i++) v[i] = player_value(*lm_of(L)->mod, h, PF_EQUIP0 + i, key, n);
      bh_engine_leave(L);
      lua_createtable(L, 0, kSlots);
      for (int i = 0; i < kSlots; i++)
        if (v[i]) lm_push_handle(L, v[i]), lua_setfield(L, -2, kSlotNames[i]);
      return 1;
    }
    if (!memchr(key, '.', n) && api2_player_field(L, h, key, n)) return 1;
  }
#endif
  int field = handle_kind(h) == K_PLAYER ? player_field_of(key, n, false, &type) : -1;
  if (field < 0) {
    lua_pushnil(L);
    return 1;
  }
  lm_charge(L, kGetCost);
  int r = push_player_field(L, h, field, type);
  rec_read_top(L, h, key, n);
  return r;
}

// --- the deferred character actions (run at the player's drain, no mod lock held) -----------------------------------
// (CO_CURE: Familiars G6, index the status; CO_EQUIP: DSS G2, index the slot, points the item id)
// (CO_DRAIN: hod.drain_hp, amount the HP; CO_CLEAR: hod.clear_enemy_shots, amount the radius, index / points dx / dy)
// (CO_STATUS: hod.add_status, index the status, amount the seconds (0: the game's own time))
// (CO_GRANT: hod.modify_item, index the item id, points the change -9..9)
// (CO_HURT: hod.hurt_self, amount the damage, index the opts (kHurtReaction ...), points the element bits)
enum CharOp : uint8_t { CO_HEAL = 0, CO_MASTERY, CO_MP, CO_CURE, CO_EQUIP, CO_DRAIN, CO_CLEAR, CO_STATUS, CO_GRANT, CO_HURT };
// hod.add_status: 8244DCA0's add path (flag 1) is the one the game's incoming damage (8244BF10) calls for a hit's status
// bits; f1 there is the hit's amount, read only by stone's sign test, so a positive 1 as a hit. Inside, the game's own
// checks: the component's vt+168 / vt+156 refusals, the armour ability 38 + status (immunity), stone's ground and state
// checks; then the timers (player +2812 poison 30 s, +2816 curse 10 s, TU2 constants 821BFA84 / 82103B00; counted down
// by 8244DF80 in seconds, the status cured at 0; stone has no timer), the effect, the voice and the component's set.
// Stone's slot +2820 is counted down too (below 0 while stone: game-tested 2026-12-04) but the game never cures stone
// there: the player mashes out. So stone with seconds (hod.add_status(p, "stone", n)) writes +2820 = n and arms the
// player's stone end below, which cures it by the Remedy call (flag 0) once +2820 reaches 0: the game's own clock and
// cure path. Withdrawn when the stone ends first (mashing, a cure), and at stage start / end or when the mod goes off.
static const uint32_t kStatusTimerAt = 2812;   // (+ 4 x status, a float in seconds: poison 0, curse 1, stone 2)
struct StoneEnd { uint32_t guest, stage; Mod* mod; };   // (per player number: armed while guest != 0)
static StoneEnd g_stone_end[kOwnerGlobal];   // (only its own player's update touches a slot: the drain and the tick)
// At the end of player `owner`'s update (after its drain; bh_events.h ev_player_update): ends an armed stone at 0
static void stone_end_tick(int owner, uint32_t guest) {
  if (owner < 0 || owner >= kOwnerGlobal || !g_stone_end[owner].guest) return;
  StoneEnd& s = g_stone_end[owner];
  if (s.guest != guest || s.stage != g_stage_gen.load() || !s.mod || s.mod->off.load()) return (void)(s = {});
  uint64_t q[2] = {guest, 2}, r3 = 0;
  if (!game_call(GF_HAS_STATUS, q, 2, nullptr, &r3)) return;   // (no game call now: the next update tries again)
  double left = 0;
  if (!(r3 & 0xFF) || !game_host_rd(guest, ::charhost::FO_ENTITY, kStatusTimerAt + 8, ::charhost::FT_F32, &left))
    return (void)(s = {});   // (stone already ended: withdrawn)
  if (left > 0) return;
  uint64_t args[3] = {guest, 2, 0};
  double zero = 0;
  if (game_call(GF_CURE_STATUS, args, 3, &zero)) s = {};   // (no call now: the next update tries again)
}
struct CharAction {
  uint64_t player;
  double amount;   // heal, drain: HP; clear: the radius
  int32_t gkind, index, points;
  uint8_t op;
};
static_assert(sizeof(CharAction) <= kDeferPayload, "CharAction fits a deferred payload");

// An item in a line of the mod's log: its number, or for an api 2 mod, which knows no numbers, its UUID
static const char* action_item_label(const Mod& m, int32_t id, char (&b)[40]) {
#ifdef HOD_FORK_HOST
  if (m.api >= 2 && bhfork::g_uuid_of_item && bhfork::g_uuid_of_item((uint32_t)id, b)) return b;
#else
  (void)m;
#endif
  snprintf(b, sizeof b, "%d", (int)id);
  return b;
}
static void char_action_run(Mod& m, int owner, void* payload, bool run) {
  if (!run) return;   // (nothing held)
  CharAction a;
  memcpy(&a, payload, sizeof a);
  uint32_t g = player_guest(a.player);
  double local = 0, alive = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || local != 1 || !game_field(g, PF_ALIVE, &alive) || alive != 1) return;
  if (a.op == CO_HEAL) {
    uint64_t args[1] = {g};
    game_call(GF_RECOVER, args, 1, &a.amount);
  } else if (a.op == CO_CURE) {   // (only a status p has: the Remedy call, as familiars.h's Faerie cure)
    uint64_t q[2] = {g, (uint64_t)(uint32_t)a.index}, r3 = 0;
    if (!game_call(GF_HAS_STATUS, q, 2, nullptr, &r3) || !(r3 & 0xFF)) return;
    uint64_t args[3] = {g, (uint64_t)(uint32_t)a.index, 0};
    double zero = 0;
    game_call(GF_CURE_STATUS, args, 3, &zero);
  } else if (a.op == CO_STATUS) {   // (the game's add path; then, if asked and the status took, its timer)
    uint64_t args[3] = {g, (uint64_t)(uint32_t)a.index, 1};
    double hit = 1;
    if (!game_call(GF_CURE_STATUS, args, 3, &hit) || !(a.amount > 0) || a.index < 0 || a.index > 2) return;
    uint64_t q[2] = {g, (uint64_t)(uint32_t)a.index}, r3 = 0;
    if (!game_call(GF_HAS_STATUS, q, 2, nullptr, &r3) || !(r3 & 0xFF) ||
        !game_host_wr(g, ::charhost::FO_ENTITY, kStatusTimerAt + 4u * (uint32_t)a.index, ::charhost::FT_F32, a.amount))
      return;
    if (a.index == 2 && owner >= 0 && owner < kOwnerGlobal)   // (stone: armed; a later timed add re-arms it)
      g_stone_end[owner] = {g, g_stage_gen.load(), &m};
  } else if (a.op == CO_DRAIN) {
    uint64_t args[1] = {g};
    game_call(GF_DRAIN_HP, args, 1, &a.amount);
  } else if (a.op == CO_CLEAR) {
    uint64_t args[4] = {g, (uint64_t)(uint32_t)a.amount, (uint64_t)(uint32_t)a.index, (uint64_t)(uint32_t)a.points};
    game_call(GF_CLEAR_SHOTS, args, 4);
  } else if (a.op == CO_HURT) {   // (the game's incoming damage; its result shows in the hurt / hit events and HP)
    uint64_t args[3] = {g, (uint64_t)(uint32_t)a.index, (uint64_t)(uint32_t)a.points};
    game_call(GF_HURT_SELF, args, 3, &a.amount);
  } else if (a.op == CO_MP) {
    uint64_t args[4] = {g, 0, 0, 1};   // (no popup source, muted: shieldrod.h's leech)
    game_call(GF_HEARTS, args, 4, &a.amount);
  } else if (a.op == CO_EQUIP) {   // (the menu's checks and setter, by the bridge; a refusal is logged, rarely)
    double id = 0;
    uint64_t r3 = 0;
    bool asked = game_field(g, PF_CHARACTER, &id) && char_saves_ok((int64_t)id, 15);
    if (asked) {
      uint64_t args[4] = {g, (uint64_t)id, (uint64_t)(uint32_t)a.index, (uint64_t)(uint32_t)a.points};
      asked = game_call(GF_EQUIP, args, 4, nullptr, &r3);
    }
    if (!asked || !(r3 & 0xFF)) {
      static std::atomic<uint32_t> refused{0};
      uint32_t k = refused.fetch_add(1, std::memory_order_relaxed) + 1;
      char label[40];
      if (!(k & (k - 1)))   // (the first time, then at each power of two)
        mod_log(m, "hod.equip: item %s not equipped in slot %d (%s; %u time(s) this run)", action_item_label(m, a.points, label), (int)a.index,
                asked ? "the game refused it: not owned, not that slot's kind, or not this character's" :
                        "no game call here, or no character id 1-15" BH_OR_MOD_CHAR, (unsigned)k);
    }
  } else if (a.op == CO_GRANT) {   // (the chest's give or the consumable's take, by the bridge; a refusal is logged)
    double id = 0;
    uint64_t r3 = 0;
    bool asked = game_field(g, PF_CHARACTER, &id) && char_saves_ok((int64_t)id, 15);
    if (asked) {
      uint64_t args[4] = {g, (uint64_t)id, (uint64_t)(uint32_t)a.index, (uint64_t)(uint32_t)a.points};
      asked = game_call(GF_MODIFY_ITEM, args, 4, nullptr, &r3);
    }
    if (!asked || !(r3 & 0xFF)) {
      static std::atomic<uint32_t> refused{0};
      uint32_t k = refused.fetch_add(1, std::memory_order_relaxed) + 1;
      char label[40];
      if (!(k & (k - 1)))   // (the first time, then at each power of two)
        mod_log(m, "hod.modify_item: item %s change %+d not made (%s; %u time(s) this run)", action_item_label(m, a.index, label), (int)a.points,
                asked ? (a.points > 0 ? "already full, or the game holds none of it (its maximum is 0)" :
                                        "none owned to take") :
                        "no game call here, or no character id 1-15" BH_OR_MOD_CHAR, (unsigned)k);
    }
  } else {
    double eh = 0;
    if (!game_field(g, PF_HANDLE, &eh) || !(eh > 0)) return;
    uint64_t args[3] = {(uint64_t)eh, (uint64_t)(uint32_t)a.gkind, (uint64_t)(uint32_t)a.index};
    for (int i = 0; i < a.points; i++)
      if (!game_call(GF_ADD_MASTERY, args, 3)) break;
  }
}

// Heal / add_mastery: queued for p's own drain when p is this machine's live player. pending: a Lua entry's (kept or
// dropped when its outermost entry ends, v0.14); a WASM entry's are queued settled: its only stop is a trap, which turns
// the mod off, and the drain drops an off mod's actions
static bool char_action_put(Mod& m, const CharAction& a, bool pending) {
  int32_t owner = -1;
  uint32_t g = player_guest(a.player, &owner);
  double local = 0, alive = 0;
  return g && owner >= 0 && owner < kOwnerGlobal && game_field(g, PF_LOCAL, &local) && local == 1 &&
         game_field(g, PF_ALIVE, &alive) && alive == 1 &&
         defer_action(m.defer, owner, char_action_run, &a, sizeof a, pending, g_stage_gen.load());
}
// Phase 2 of the Lua calls
static bool char_action_queue(lua_State* L, const CharAction& a) {
  LuaMod* lm = lm_of(L);
  bh_engine_enter(L);
  bool ok = char_action_put(*lm->mod, a, true);
  bh_engine_leave(L);
  return ok;
}

static int skill_kind_arg(lua_State* L, int idx, const char* fn) {
  int kind = cast_kind_of(L, idx);
  if (!kind) luaL_error(L, "%s: kind must be a cast kind (1-11 or a name of hod.cast_kinds)", fn);
  int gk = game_skill_kind(kind);
  if (gk < 0) luaL_error(L, "%s: kind %d has no game skill kind", fn, kind);
  return gk;
}
static int32_t int_arg(lua_State* L, int idx, lua_Integer lo, lua_Integer hi, const char* fn, const char* what) {
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (!isint || v < lo || v > hi) luaL_error(L, "%s: %s must be a whole number from %d to %d", fn, what, (int)lo, (int)hi);
  return (int32_t)v;
}

static int api_heal(lua_State* L) {
  const char* fn = "hod.heal";
  CharAction a = {};
  a.op = CO_HEAL;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  int isnum = 0;
  a.amount = lua_tonumberx(L, 2, &isnum);
  if (!isnum || !(a.amount > 0 && a.amount <= 1e6)) return luaL_error(L, "%s: hp must be a number above 0, at most 1e6", fn);
  lm_charge(L, kGameCallCost);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

// hod.drain_hp(p, hp) -> bool (DSS step 4, Jupiter + Black Dog): p's HP lowered by hp at p's drain, never below 1 (no
// popup, no hurt event, no death); this machine's live player only
static int api_drain_hp(lua_State* L) {
  const char* fn = "hod.drain_hp";
  CharAction a = {};
  a.op = CO_DRAIN;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  int isnum = 0;
  a.amount = lua_tonumberx(L, 2, &isnum);
  if (!isnum || !(a.amount > 0 && a.amount <= 1e6)) return luaL_error(L, "%s: hp must be a number above 0, at most 1e6", fn);
  lm_charge(L, kGameCallCost);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

// hod.hurt_self (spec "v0.46: hod.hurt_self"): queued for p's drain like drain_hp, where the proxy calls the game's
// incoming damage with no attacker (features.h behaviour_hurt_self). Two guards against loops: inside the hurt / hit /
// death handlers of a self-hurt (the mark on this thread) the call answers false, logged once per power of two; and
// at most kHurtSelfPerUpdate asks per player per frame are queued (more answer false)
static const int kHurtSelfPerUpdate = 4;
static std::atomic<uint64_t> g_hurt_rate[kOwnerGlobal];   // (frame number << 8 | asks this frame)
static std::atomic<uint32_t> g_hurt_loop_refused{0};
static bool hurt_self_put(Mod& m, const CharAction& a, bool pending) {
  if (self_hurt_on()) {
    uint32_t k = g_hurt_loop_refused.fetch_add(1, std::memory_order_relaxed) + 1;
    if (!(k & (k - 1)))   // (the first time, then at each power of two)
      mod_log(m, "hod.hurt_self: refused inside the hurt / hit / death handlers of a self-hurt (a loop guard; %u "
                 "time(s) this run)", (unsigned)k);
    return false;
  }
  int32_t owner = -1;
  if (!player_guest(a.player, &owner) || owner < 0 || owner >= kOwnerGlobal) return false;
  const uint64_t f = g_frame_no.load(std::memory_order_relaxed);
  uint64_t cur = g_hurt_rate[owner].load(std::memory_order_relaxed), next;
  do {
    uint64_t n = (cur >> 8) == f ? (cur & 0xFF) : 0;
    if (n >= (uint64_t)kHurtSelfPerUpdate) return false;
    next = f << 8 | (n + 1);
  } while (!g_hurt_rate[owner].compare_exchange_weak(cur, next, std::memory_order_relaxed));
  return char_action_put(m, a, pending);
}
// opts.elements: a mask of element bits (0x1FE0) or a table of element names; a status bit or name, or an unknown
// name, raises (statuses are hod.add_status's)
static uint32_t hurt_elements_arg(lua_State* L, int idx, const char* fn) {
  idx = lua_absindex(L, idx);
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (isint) {
    if (v < 0 || ((uint64_t)v & ~(uint64_t)kElementMask))
      luaL_error(L, "%s: elements must be element bits (0x1FE0) or element names", fn);
    return (uint32_t)v;
  }
  if (lua_type(L, idx) != LUA_TTABLE) luaL_error(L, "%s: elements must be a table of element names or a mask", fn);
  uint32_t bits = 0;
  lua_Integer n = (lua_Integer)lua_rawlen(L, idx);
  for (lua_Integer i = 1; i <= n && i <= 32; i++) {
    uint32_t bit = 0;
    if (lua_rawgeti(L, idx, i) == LUA_TSTRING)
      for (const auto& e : kElementBits)
        if (!strcmp(lua_tostring(L, -1), e.name)) bit = e.bit;
    lua_pop(L, 1);
    if (!bit || (bit & ~kElementMask))
      luaL_error(L, "%s: elements[%d] is not an element name (slash ... dark; statuses are hod.add_status's)", fn, (int)i);
    bits |= bit;
  }
  return bits;
}
// hod.hurt_self(p, amount [, opts]) -> bool: p's HP lowered through the game's own damage path at p's drain (the
// number, and with reaction the flinch, knock-back, i-frames, DEF and armour abilities; the hurt / hit events with
// source == p). opts: {reaction = true, lethal = false, elements = names or mask, from = "front" | "back"}; the
// earlier form (p, amount [, reaction [, lethal]]) too. This machine's live player only; false when not queued
static int api_hurt_self(lua_State* L) {
  const char* fn = "hod.hurt_self";
  CharAction a = {};
  a.op = CO_HURT;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  int isnum = 0;
  a.amount = lua_tonumberx(L, 2, &isnum);
  if (!isnum || !(a.amount >= 1 && a.amount <= 1e6)) return luaL_error(L, "%s: amount must be a number from 1 to 1e6", fn);
  bool reaction = true, lethal = false, back = false;
  uint32_t elements = 0;
  auto flag = [&](int idx, const char* what, bool* out) {
    if (lua_isnoneornil(L, idx)) return;
    if (!lua_isboolean(L, idx)) luaL_error(L, "%s: %s must be true or false", fn, what);
    *out = lua_toboolean(L, idx) != 0;
  };
  if (lua_type(L, 3) == LUA_TTABLE) {
    static const char* const kOk[] = {"reaction", "lethal", "elements", "from", nullptr};
    rl_keys(L, 3, fn, kOk, nullptr);
    lua_getfield(L, 3, "reaction");
    flag(-1, "opts.reaction", &reaction);
    lua_getfield(L, 3, "lethal");
    flag(-1, "opts.lethal", &lethal);
    if (lua_getfield(L, 3, "elements") != LUA_TNIL) elements = hurt_elements_arg(L, -1, fn);
    if (lua_getfield(L, 3, "from") != LUA_TNIL) {
      const char* f = lua_tostring(L, -1);
      if (lua_type(L, -1) != LUA_TSTRING || (strcmp(f, "front") && strcmp(f, "back")))
        return luaL_error(L, "%s: opts.from must be \"front\" or \"back\"", fn);
      back = !strcmp(f, "back");
    }
    lua_pop(L, 4);
  } else if (!lua_isnoneornil(L, 3) || !lua_isnoneornil(L, 4)) {   // (the earlier form: reaction, lethal)
    flag(3, "reaction", &reaction);
    flag(4, "lethal", &lethal);
  }
  if (lethal && !reaction) return luaL_error(L, "%s: lethal needs reaction", fn);
  a.index = (int32_t)((reaction ? kHurtReaction : 0) | (lethal ? kHurtLethal : 0) | (back ? kHurtFromBack : 0));
  a.points = (int32_t)elements;
  lm_charge(L, kGameCallCost);
  LuaMod* lm = lm_of(L);
  bool ok = false;
  if (!lm_is_replay(L)) {   // (a replay: a remote copy's state or input, never this machine's player)
    bh_engine_enter(L);
    ok = hurt_self_put(*lm->mod, a, true);
    bh_engine_leave(L);
  }
  lua_pushboolean(L, ok);
  return 1;
}

// hod.clear_enemy_shots(p, radius [, dx, dy]) -> bool (DSS step 4, Jupiter + Unicorn's holy barrier): at p's drain,
// every enemy shot within radius (1-256 px) of p's position + (dx, dy) (each -256..256) is ended as the compiled
// barrier ends them (its +0x17 byte); this machine's live player only
static int api_clear_enemy_shots(lua_State* L) {
  const char* fn = "hod.clear_enemy_shots";
  CharAction a = {};
  a.op = CO_CLEAR;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  a.amount = int_arg(L, 2, 1, 256, fn, "radius");
  a.index = lua_isnoneornil(L, 3) ? 0 : int_arg(L, 3, -256, 256, fn, "dx");
  a.points = lua_isnoneornil(L, 4) ? 0 : int_arg(L, 4, -256, 256, fn, "dy");
  lm_charge(L, kGameCallCost);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

#ifdef HOD_FORK_HOST
// api 2: hod.add_mastery(p, item, points)
static int api2_add_mastery(lua_State* L) {
  const char* fn = "hod.add_mastery";
  CharAction a = {};
  a.op = CO_MASTERY;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  const bhfork::ItemArg item = lua_item(L, 2, fn);
  a.gkind = bhfork::game_kind_of_type(item.type);
  if (!game_mastery_kind(a.gkind)) return luaL_error(L, "%s: that kind earns no mastery (subweapon, glyph, spirit, beast)", fn);
  a.index = (int32_t)item.index;
  a.points = int_arg(L, 3, 1, 16, fn, "points");
  lm_charge(L, kGameCallCost * a.points + kValueCost);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}
#endif
static int api_add_mastery(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_add_mastery(L);
#endif
  const char* fn = "hod.add_mastery";
  CharAction a = {};
  a.op = CO_MASTERY;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  a.gkind = skill_kind_arg(L, 2, fn);
  if (!game_mastery_kind(a.gkind)) return luaL_error(L, "%s: that kind earns no mastery (subweapon, glyph, spirit, beast)", fn);
  a.index = int_arg(L, 3, 0, 65535, fn, "index");
  a.points = int_arg(L, 4, 1, 16, fn, "points");
  lm_charge(L, kGameCallCost * a.points);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

// hod.equip(p, slot, item) -> bool (DSS G2: Card Swap's write; the read half is hod.owned / hod.get(p, "equip.N"))
static const int32_t kMaxItemId = 0x208A;   // (the save's item bytes: ids 1-8330, as hod.owned)
// An item id the item calls take: lo-8330; on OpenHoD a mod's extension id too (src/hod/behaviour/bh_itemext.h: the
// id's shape here; hod.equip's drain looks up its row before any other game function sees it)
static bool item_id_ok(lua_Integer v, lua_Integer lo) {
  if (v >= lo && v <= kMaxItemId) return true;
#ifdef HOD_FORK_HOST
  return ::bhfork::item_ext(v);
#else
  return false;
#endif
}
#ifdef HOD_FORK_HOST
static const char kItemIdMore[] = " or a mod's extension item id";
#else
static const char kItemIdMore[] = "";
#endif
static int32_t item_arg(lua_State* L, int idx, lua_Integer lo, const char* fn) {
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (!isint || !item_id_ok(v, lo))
    luaL_error(L, "%s: item must be a whole number from %d to %d%s", fn, (int)lo, (int)kMaxItemId, kItemIdMore);
  return (int32_t)v;
}
#ifdef HOD_FORK_HOST
// api 2: hod.equip(p, slot, item | nil): nil empties the slot (the slot's default, as the menu's "remove")
static int api2_equip(lua_State* L) {
  const char* fn = "hod.equip";
  CharAction a = {};
  a.op = CO_EQUIP;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  a.index = lua_slot(L, 2, fn);
  if (lua_isnone(L, 3)) return luaL_error(L, "%s: the third argument is an item, or nil to empty the slot", fn);
  a.points = lua_isnil(L, 3) ? 0 : (int32_t)lua_item_id(L, 3, fn);
  lm_charge(L, kGameCallCost * 3 + kValueCost);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}
#endif
static int api_equip(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_equip(L);
#endif
  const char* fn = "hod.equip";
  CharAction a = {};
  a.op = CO_EQUIP;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  a.index = int_arg(L, 2, 0, 14, fn, "slot");
  a.points = item_arg(L, 3, 0, fn);
  lm_charge(L, kGameCallCost * 3);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

// --- hod.modify_item (spec v0.41): gives or takes a mod's declared items through the game's own inventory calls -------
// The declared items are the Mod Loader's `items` data file ({local name: {kind, type, index, id, cast, uuid}}, the
// block's behaviour.items with this start's numbers; a mod's own data can't use the name). Read at each load and
// reload, after the data is parsed (bh_loader.h load_runtimes). Never refuses the mod: `items` is also read by scripts
// (hod.data), and a file of an older Mod Loader or a test may lack `type` / `index`; an entry of another shape is simply
// not grantable (modify_item then raises "not one of this mod's behaviour.items"). The older proxy: the first kMaxGrants.
static bool grants_config(Mod& m, char* why, size_t whyn) {
  (void)why, (void)whyn;
  m.ngrants = 0;
  m.grants.n = 0;
  const DataSet* ds = m.data;
  int f = ds ? ds_file(ds, "items", 5) : -1;
  if (f < 0) return true;   // (no `items` file: the mod declares no items and grants nothing)
  uint32_t root = ds->files[f].root;
  if (dn_type(ds->nodes[root]) != DT_OBJ) return true;
  const DNode& r = ds->nodes[root];
  for (uint32_t k = 0; k < r.u.b; k++) {
    uint32_t e = ds->kids[r.u.a + k];
    uint32_t kn = 0;
    const char* key = ds_str(ds, ds->nodes[e].key, &kn);
    static const char* const kKeys[3] = {"type", "index", "id"};
    // (type 0: `hodtools test`'s offline numbers, items without a kind: modtest.py _block; the Mod Loader writes 1-15)
    static const int64_t kLo[3] = {0, 0, 1}, kHi[3] = {kItemKindMax, 0xFFFF, kMaxItemId};
    (void)key;
    int64_t v[3] = {};
    bool good = true;
    for (int i = 0; i < 3 && good; i++) {
      uint32_t x = dn_type(ds->nodes[e]) == DT_OBJ ? ds_obj_get(ds, e, kKeys[i], strlen(kKeys[i])) : kNoNode;
      good = x != kNoNode && dn_type(ds->nodes[x]) == DT_INT && ds->nodes[x].i >= kLo[i] && ds->nodes[x].i <= kHi[i];
      if (good) v[i] = ds->nodes[x].i;
    }
    if (!good) continue;   // (not grantable; the mod still loads)
    Grant* g = m.grants.add();
    if (!g) break;   // (the older proxy's count, or no memory)
    *g = {(uint16_t)v[2], (uint16_t)v[1], (uint8_t)v[0]};
    m.ngrants++;
  }
  return true;
}
// The declared entry for an item id (type < 0) or a type and index; null when the mod did not declare it
static const Grant* grant_find(const Mod& m, int type, int index) {
  for (int i = 0; i < m.ngrants; i++)
    if (type < 0 ? m.grants[i].id == index : m.grants[i].type == type && m.grants[i].index == index) return &m.grants[i];
  return nullptr;
}
// The checks both runtimes share: null and *err on a call that raises (traps)
static const char kGrantUndeclared[] = "the item is not one of this mod's behaviour.items",
                  kGrantNotHeld[] = "money and hearts (kinds 1 and 2) are not inventory items";
static const Grant* grant_check(const Mod& m, int type, int index, const char** err) {
  const Grant* gr = grant_find(m, type, index);
  if (!gr) *err = kGrantUndeclared;
  else if (gr->type == 1 || gr->type == 2) *err = kGrantNotHeld, gr = nullptr;
  return gr;
}
//   hod.modify_item(p, item, change) / hod.modify_item(p, kind, index, change) -> bool: change -9..9 (above 0 gives, below
//   0 takes, clamped by the game to 0..its maximum; 0 does nothing: false); queued for p's drain (this machine's live
//   player: true), as hod.equip
#ifdef HOD_FORK_HOST
// api 2: hod.modify_item(p, item, change): one of the mod's own items, as a value or a name. nullptr: it may be given and
// taken, else why not (both runtimes)
static const char* modify_item_refusal(const Mod& m, const bhfork::ItemArg& item) {
  if (!item_is_mods_own(m, item.id)) return "hod.modify_item: the item is not one of this mod's own";
  return item.type == 1 || item.type == 2 ? "hod.modify_item: money and hearts are not inventory items" : nullptr;
}
static int api2_modify_item(lua_State* L) {
  const char* fn = "hod.modify_item";
  CharAction a = {};
  a.op = CO_GRANT;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  const bhfork::ItemArg item = lua_item(L, 2, fn);
  a.points = int_arg(L, 3, -9, 9, fn, "change");
  if (const char* why = modify_item_refusal(*lm_of(L)->mod, item)) return luaL_error(L, "%s", why);
  a.index = (int32_t)item.id;
  lm_charge(L, kGameCallCost * 4 + kValueCost);
  lua_pushboolean(L, a.points != 0 && char_action_queue(L, a));
  return 1;
}
#endif
static int api_modify_item(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_modify_item(L);
#endif
  const char* fn = "hod.modify_item";
  CharAction a = {};
  a.op = CO_GRANT;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  int type = -1, index = 0, at = 3;
  if (lua_gettop(L) >= 4) {   // (p, kind, index, change)
    if (!(type = item_kind_of(L, 2))) return luaL_error(L, "%s: kind must be 1..15 or a name in hod.item_kinds", fn);
    index = int_arg(L, 3, 0, 0xFFFF, fn, "index");
    at = 4;
  } else {   // (p, item id, change)
    index = int_arg(L, 2, 1, kMaxItemId, fn, "item");
  }
  a.points = int_arg(L, at, -9, 9, fn, "change");
  const char* err = nullptr;
  const Grant* gr = grant_check(*lm_of(L)->mod, type, index, &err);
  if (!gr) {
    if (type < 0) return luaL_error(L, "%s: item %d: %s", fn, index, err);
    return luaL_error(L, "%s: kind %d index %d: %s", fn, type, index, err);
  }
  a.index = gr->id;
  lm_charge(L, kGameCallCost * 4);
  lua_pushboolean(L, a.points != 0 && char_action_queue(L, a));
  return 1;
}

#ifdef HOD_FORK_HOST
// api 2: hod.skill_power(p, item, level) -> number or nil. (No engine lock is held across the game's call)
static bool skill_power_now(uint32_t g, int gk, int64_t index, int32_t level, double* power) {
  double eh = 0;
  if (!g || !game_field(g, PF_HANDLE, &eh) || !(eh > 0)) return false;
  uint64_t args[4] = {(uint64_t)(uint32_t)gk, (uint64_t)index, (uint64_t)eh, (uint64_t)(uint32_t)level}, r3 = 0;
  return game_call(GF_SKILL_POWER, args, 4, nullptr, &r3, power) && std::isfinite(*power);
}
static int api2_skill_power(lua_State* L) {
  const char* fn = "hod.skill_power";
  const uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "%s: the first argument must be a player", fn);
  int gk = 0;
  int64_t index = 0;
  if (!item_cast(lua_item(L, 2, fn), true, &gk, &index)) return luaL_error(L, "%s: %s", fn, kNoCast);
  const int32_t level = int_arg(L, 3, 0, 255, fn, "level");
  lm_charge(L, kGameCallCost + kValueCost);
  bh_engine_enter(L);
  const uint32_t g = player_guest(h);
  bh_engine_leave(L);
  double power = 0;
  if (skill_power_now(g, gk, index, level, &power)) lua_pushnumber(L, power);
  else lua_pushnil(L);
  return 1;
}
#endif
static int api_skill_power(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_skill_power(L);
#endif
  const char* fn = "hod.skill_power";
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "%s: the first argument must be a player", fn);
  int gk = skill_kind_arg(L, 2, fn);
  int32_t index = int_arg(L, 3, 0, 65535, fn, "index"), level = int_arg(L, 4, 0, 255, fn, "level");
  lm_charge(L, kGameCallCost);
  bh_engine_enter(L);
  uint32_t g = player_guest(h);
  double eh = 0, power = 0;
  bool ok = g && game_field(g, PF_HANDLE, &eh) && eh > 0;
  bh_engine_leave(L);
  if (ok) {   // (the game call outside the engine section: no engine lock is held across it)
    uint64_t args[4] = {(uint64_t)(uint32_t)gk, (uint64_t)(uint32_t)index, (uint64_t)eh, (uint64_t)(uint32_t)level};
    uint64_t r3 = 0;
    ok = game_call(GF_SKILL_POWER, args, 4, nullptr, &r3, &power) && std::isfinite(power);
  }
  if (ok) lua_pushnumber(L, power);
  else lua_pushnil(L);
  return 1;
}

// --- Shield Rod's calls (SHIELD_ROD_BEHAVIOUR_PLAN.md part A) ----------------------------------------------------------
//   hod.players() -> {p, ...}: the stage's live players the engine has seen (its handles; the game's player list)
//   hod.spend_mp(p, mp) -> bool: inside p's own update (its handlers there, not deferred: hod.deferred(p) false), for
//     this machine's live player with at least mp MP: MP -= mp now (true); otherwise nothing (false). mp > 0, ≤ 1e6
//   hod.restore_mp(p, mp) -> bool: the game's MP gain (hearts, muted) of mp, deferred to p's drain like heal
//   hod.floor_push(x, y) -> integer or nil: the stage floor's push-out at (x, y) (< 0: the floor is that far up; the
//     game's movers' probe); hod.wall(x, y) -> bool or nil: a wall at (x, y); both game calls (nil outside a hook that
//     runs game code here, or without a stage)
//   hod.stage_size() -> w, h (pixels) or nil; hod.camera() -> x0, y0, x1, y1 (stage pixels, this machine's view) or nil
static bool api_is_deferred(uint64_t h);   // (bh_api.h)
static const int kMaxListPlayers = 16;
static uint32_t players_now(uint64_t* out) {   // (phase 2: the player list read, each object's engine handle)
  uint32_t g[kMaxListPlayers];
  int n = game_players(g, kMaxListPlayers), m = 0;
  for (int i = 0; i < n; i++) {
    Kind k = K_NONE;
    uint64_t h = obj_find(g[i], &k);
    if (h && k == K_PLAYER) out[m++] = h;
  }
  return (uint32_t)m;
}
static int api_players(lua_State* L) {
  lm_charge(L, kGetCost * 6);
  uint64_t h[kMaxListPlayers];
  bh_engine_enter(L);
  uint32_t n = players_now(h);
  bh_engine_leave(L);
  lua_createtable(L, (int)n, 0);
  for (uint32_t i = 0; i < n; i++) {
    lm_push_handle(L, h[i]);
    lua_rawseti(L, -2, (lua_Integer)i + 1);
  }
  return 1;
}

// --- v0.45 small calls ------------------------------------------------------------------------------------------------
//   hod.actors{kind = "enemy" | "shot" | "actor" | "player", max = 96} -> {h, ...} (possibly empty), or nil with no
//     stage: the live objects of that kind in the game's own handle table (features.h behaviour_game_actors), each as
//     the handle its object events give it (an object whose spawn event is still queued gets the handle that event will
//     carry). Also the objects made while the stage loaded, before stage_start. A read: any handler, any time. The
//     order is the game's table's and differs between machines: never keep machines in step by it or by the count.
//   hod.preload_shot(category, id) -> true / false / nil: the game's per-request shot preload 8248A690 for this stage
//     (category 0-11, the skill factory's kinds: a number, or a cast kind name of hod.cast_kinds turned into it as
//     hod.cast_skill does; id 0..0xFFFF). Asynchronous: hod.cast_skill / hod.spawn_shot may still answer nil for a few
//     frames. true: asked (or already asked this stage by this mod: once per stage); false: 16 different asks this
//     stage already (logged once; OpenHoD: never); nil: no stage, or no game call possible now (outside a hook that runs game code).
// WASM: actors(i32 kind (1 player, 2 enemy, 3 actor, 4 shot), i32* dst, i32 cap 0-96; OpenHoD 0-65536) -> i32 the count written, -1 no
//   stage (a bad kind or cap traps); preload_shot(i32 category 0-11, i32 id 0..0xFFFF) -> i32 1 asked / 0 cap / -1 not
//   now (out of range traps).
#ifdef HOD_FORK_HOST
static const int kMaxActors = 65536;   // (OpenHoD: every object there can be: the game's handles name a 16-bit row)
#define BH_ACTORS_MAX "65536"
#else
static const int kMaxActors = 96;
#define BH_ACTORS_MAX "96"
#endif
static const int kActorsStack = 96;   // (as many without memory of their own)
// actors' phase 2: the game's table read, a handle per object (-1 no stage); *walked the entries read (the charge)
// g: room for max of the game's addresses
// *full: as many as max were found, so there may be more
static int actors_now(Kind k, uint64_t* out, uint32_t* g, int max, uint32_t* walked, bool* full = nullptr) {
  int n = game_actors((int)k, g, max, walked), m = 0;
  if (full) *full = n >= max;
  for (int i = 0; i < n; i++) {
    // (the early mark: a spawn event still queued for it adopts this handle instead of taking it for a lost remove's;
    //  every listed kind gets spawn and remove events. A player's handle is adopted by its spawn anyway)
    uint64_t h = k == K_PLAYER ? obj_get(g[i], k) : obj_get_early(g[i], k);
    if (h) out[m++] = h;   // (0: the registry is full: left out)
  }
  return n < 0 ? -1 : m;
}
// How many of kind there are, at most max (0 too when there is no memory to count them in, or no stage)
static int actors_count(Kind k, int max, uint32_t* walked) {
  uint32_t* g = static_cast<uint32_t*>(malloc((size_t)max * sizeof(uint32_t)));
  int n = g ? game_actors((int)k, g, max, walked) : 0;
  free(g);
  return n < 0 ? 0 : n;
}
static int api_actors(lua_State* L) {
  const char* fn = "hod.actors";
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known names: a typo is an error)
    const char* k = lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : nullptr;
    bool known = k && (!strcmp(k, "kind") || !strcmp(k, "max"));
    lua_pop(L, 1);
    if (!known) return luaL_error(L, "%s: unknown field '%s'", fn, k ? k : "?");
  }
  lua_getfield(L, 1, "kind");
  Kind k = lua_type(L, -1) == LUA_TSTRING ? obj_kind_of_name(lua_tostring(L, -1)) : K_NONE;
  lua_pop(L, 1);
  if (k == K_NONE) return luaL_error(L, "%s: kind must be \"enemy\", \"shot\", \"actor\" or \"player\"", fn);
  lua_Integer max = 0;
  if (!opt_int(L, 1, "max", kMaxActors, 1, kMaxActors, &max)) return luaL_error(L, "%s: max must be a whole number 1-" BH_ACTORS_MAX, fn);
  lm_charge(L, kGameCallCost);
  uint64_t few[kActorsStack], *h = few;
  uint32_t gfew[kActorsStack], *g = gfew, walked = 0;
  bool full = false;
  bh_engine_enter(L);
  int n = actors_now(k, h, g, (int)max < kActorsStack ? (int)max : kActorsStack, &walked, &full);
  bh_engine_leave(L);
  if (n >= 0 && max > kActorsStack && full) {   // (perhaps more than the stack holds: counted, then read into the state's memory)
    uint32_t w = 0;
    bh_engine_enter(L);
    const int all = actors_count(k, (int)max, &w);
    bh_engine_leave(L);
    if (all > kActorsStack) {
      lm_charge(L, w / 256 + w / 256);
      h = static_cast<uint64_t*>(lua_newuserdatauv(L, (size_t)all * (sizeof(uint64_t) + sizeof(uint32_t)), 0));
      g = reinterpret_cast<uint32_t*>(h + all);
      bh_engine_enter(L);
      n = actors_now(k, h, g, all, &w);
      bh_engine_leave(L);
    }
  }
  lm_charge(L, walked / 256);
  if (n < 0) {
    lua_pushnil(L);
    return 1;
  }
  lua_createtable(L, n, 0);
  for (int i = 0; i < n; i++) {
    lm_push_handle(L, h[i]);
    lua_rawseti(L, -2, (lua_Integer)i + 1);
  }
  return 1;
}
m3ApiRawFunction(wapi_actors) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArgMem(int32_t*, dst);
  m3ApiGetArg(int32_t, cap);
  if (kind < K_PLAYER || kind > K_SHOT) m3ApiTrap("hod.actors: kind 1 player, 2 enemy, 3 actor or 4 shot");
  if (cap < 0 || cap > kMaxActors) m3ApiTrap("hod.actors: cap 0-" BH_ACTORS_MAX);
  m3ApiCheckMem(dst, (size_t)cap * 4);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t few[kActorsStack], *h = few;
  uint32_t gfew[kActorsStack], *g = gfew, walked = 0;
  if (cap > kActorsStack) {
    h = static_cast<uint64_t*>(malloc((size_t)cap * (sizeof(uint64_t) + sizeof(uint32_t))));
    if (!h) m3ApiTrap("hod.actors: no memory");
    g = reinterpret_cast<uint32_t*>(h + cap);
  }
  int n = actors_now((Kind)kind, h, g, cap, &walked);
  for (int i = 0; i < n; i++) {
    int32_t w = wasm_handle(h[i]);
    memcpy(dst + i, &w, 4);
  }
  if (h != few) free(h);
  if (!wm_pay(runtime, walked / 256)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(n);
}

// preload_shot's phase 2 (under the mod's lock: m.preloads): 1 asked (or already this stage), 0 the 16 taken, -1 not now
static int preload_shot_now(Mod& m, uint32_t category, uint32_t id) {
  char stage[8];
  if (!game_stage_name(stage, sizeof stage)) return -1;
  const uint32_t gen = g_stage_gen.load(std::memory_order_relaxed);
  const uint64_t key = (uint64_t)category << 32 | id;
  ModPreloads& p = m.preloads;
  if (p.gen != gen) p.gen = gen, p.key.n = 0;
  for (uint64_t k : p.key)
    if (k == key) return 1;
#ifndef HOD_FORK_HOST
  if (p.key.n >= (uint32_t)kMaxModPreloads) {
    if (!p.cap_said) p.cap_said = true, mod_log(m, "hod.preload_shot: 16 shots asked this stage: no more until the next");
    return 0;
  }
#endif
  int r = game_shot_preload(category, id);   // (game code: a handler of this mod may ask for another shot in it)
  if (r != 1) return -1;
  if (uint64_t* one = p.key.add()) *one = key;   // (no memory: asked again at the next call)
  return 1;
}
#ifdef HOD_FORK_HOST
// api 2: hod.preload_shot(item), or {shot = "<name>"}, one of the mod's own, or {item = item}
static int api2_preload_shot(lua_State* L) {
  const char* fn = "hod.preload_shot";
  int gk = 0;
  int64_t index = 0;
  if (lua_type(L, 1) == LUA_TTABLE) {
    lua_settop(L, 1);
    for (lua_pushnil(L); lua_next(L, 1); lua_pop(L, 1))
      if (lua_type(L, -2) != LUA_TSTRING || (strcmp(lua_tostring(L, -2), "shot") && strcmp(lua_tostring(L, -2), "item")))
        return luaL_error(L, "%s: the table takes shot or item alone", fn);
    lua_item_table(L, 1, fn, "category", "id", true, false, true);
    lua_getfield(L, 1, "category"), lua_getfield(L, 1, "id");
    gk = (int)lua_tointeger(L, -2), index = (int64_t)lua_tointeger(L, -1);
  } else if (!item_cast(lua_item(L, 1, fn), true, &gk, &index)) {
    return luaL_error(L, "%s: %s", fn, kNoCast);
  }
  lm_charge(L, kGameCallCost + kValueCost);
  const int r = preload_shot_now(*lm_of(L)->mod, (uint32_t)gk, (uint32_t)index);
  if (r < 0) lua_pushnil(L);
  else lua_pushboolean(L, r);
  return 1;
}
#endif
static int api_preload_shot(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_preload_shot(L);
#endif
  const char* fn = "hod.preload_shot";
  int category = -1;
  if (lua_type(L, 1) == LUA_TSTRING) {
    int ck = cast_kind_of(L, 1);
    category = ck ? game_skill_kind(ck) : -1;
  } else {
    int isint = 0;
    lua_Integer v = lua_tointegerx(L, 1, &isint);
    if (isint && v >= 0 && v <= (lua_Integer)kMaxShotCategory) category = (int)v;
  }
  if (category < 0) return luaL_error(L, "%s: category must be 0-11 or a cast kind name of hod.cast_kinds", fn);
  int isint = 0;
  lua_Integer id = lua_tointegerx(L, 2, &isint);
  if (!isint || id < 0 || id > (lua_Integer)kMaxShotId) return luaL_error(L, "%s: id must be a whole number 0..0xFFFF", fn);
  lm_charge(L, kGameCallCost);
  int r = preload_shot_now(*lm_of(L)->mod, (uint32_t)category, (uint32_t)id);
  if (r < 0) lua_pushnil(L);
  else lua_pushboolean(L, r);
  return 1;
}
m3ApiRawFunction(wapi_preload_shot) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, category);
  m3ApiGetArg(int32_t, id);
  bool named = false;   // (as enemy_shot's)
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) BH_WSHOT_CAST("hod.preload_shot", category, id, named, -1);   // (api 2: preload_shot(item value or shot, 0))
#endif
  if (category < 0 || category > (int32_t)kMaxShotCategory) m3ApiTrap("hod.preload_shot: category 0-11");
  if (!named && (id < 0 || id > (int32_t)kMaxShotId)) m3ApiTrap("hod.preload_shot: id 0..0xFFFF");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(preload_shot_now(*((WasmMod*)m3_GetUserData(runtime))->mod, (uint32_t)category, (uint32_t)id));
}

// Phase 2 of spend_mp: p's own live local player, in its own update, with the MP
static bool spend_mp_now(uint64_t h, double mp) {
  if (api_is_deferred(h)) return false;
  uint32_t g = player_guest(h);
  double local = 0, alive = 0, have = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || local != 1 || !game_field(g, PF_ALIVE, &alive) || alive != 1 ||
      !game_field(g, PF_MP, &have) || !(have >= mp))
    return false;
  return game_set_mp(g, have - mp);
}
static double mp_arg(lua_State* L, int idx, const char* fn) {
  int isnum = 0;
  double v = lua_tonumberx(L, idx, &isnum);
  if (!isnum || !(v > 0 && v <= 1e6)) luaL_error(L, "%s: mp must be a number above 0, at most 1e6", fn);
  return v;
}
static int api_spend_mp(lua_State* L) {
  const char* fn = "hod.spend_mp";
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "%s: the first argument must be a player", fn);
  double mp = mp_arg(L, 2, fn);
  lm_charge(L, kGetCost * 4);
  bh_engine_enter(L);
  bool ok = spend_mp_now(h, mp);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
static int api_restore_mp(lua_State* L) {
  const char* fn = "hod.restore_mp";
  CharAction a = {};
  a.op = CO_MP;
  if (!(a.player = lm_to_handle(L, 1, K_PLAYER))) return luaL_error(L, "%s: the first argument must be a player", fn);
  a.amount = mp_arg(L, 2, fn);
  lm_charge(L, kGameCallCost);
  lua_pushboolean(L, char_action_queue(L, a));
  return 1;
}

// The stage probes (x, y as the game's ints; false: no call now)
static bool probe_xy(double x, double y, uint64_t* a) {
  if (!std::isfinite(x) || !std::isfinite(y) || std::fabs(x) > 2e9 || std::fabs(y) > 2e9) return false;
  a[0] = (uint32_t)(int32_t)std::floor(x), a[1] = (uint32_t)(int32_t)std::floor(y), a[2] = 0, a[3] = 0;
  return true;
}
static bool floor_push_now(double x, double y, int32_t* out) {
  uint64_t a[4], r3 = 0;
  if (!probe_xy(x, y, a) || !game_call(GF_FLOOR_PUSH, a, 4, nullptr, &r3)) return false;
  *out = (int32_t)(uint32_t)r3;
  return true;
}
static bool ceiling_push_now(double x, double y, int32_t* out) {
  uint64_t a[4], r3 = 0;
  if (!probe_xy(x, y, a) || !game_call(GF_CEILING_PUSH, a, 4, nullptr, &r3)) return false;
  *out = (int32_t)(uint32_t)r3;
  return true;
}
static bool wall_now(double x, double y, bool* out) {
  uint64_t a[4], r3 = 0, r3b = 0;
  if (!probe_xy(x, y, a) || !game_call(GF_WALL_LEFT, a, 4, nullptr, &r3)) return false;
  if ((uint32_t)r3) return *out = true, true;
  if (!game_call(GF_WALL_RIGHT, a, 4, nullptr, &r3b)) return false;
  *out = (uint32_t)r3b != 0;
  return true;
}
static void xy_args(lua_State* L, const char* fn, double* x, double* y) {
  int nx = 0, ny = 0;
  *x = lua_tonumberx(L, 1, &nx), *y = lua_tonumberx(L, 2, &ny);
  if (!nx || !ny || !std::isfinite(*x) || !std::isfinite(*y) || std::fabs(*x) > 2e9 || std::fabs(*y) > 2e9)
    luaL_error(L, "%s: x and y must be numbers (at most 2e9 away)", fn);
}
static int api_floor_push(lua_State* L) {
  double x, y;
  xy_args(L, "hod.floor_push", &x, &y);
  lm_charge(L, kGameCallCost);
  int32_t v = 0;
  if (floor_push_now(x, y, &v)) lua_pushinteger(L, v);
  else lua_pushnil(L);
  return 1;
}
static int api_ceiling_push(lua_State* L) {
  double x, y;
  xy_args(L, "hod.ceiling_push", &x, &y);
  lm_charge(L, kGameCallCost);
  int32_t v = 0;
  if (ceiling_push_now(x, y, &v)) lua_pushinteger(L, v);
  else lua_pushnil(L);
  return 1;
}
static int api_wall(lua_State* L) {
  double x, y;
  xy_args(L, "hod.wall", &x, &y);
  lm_charge(L, kGameCallCost * 2);
  bool v = false;
  if (wall_now(x, y, &v)) lua_pushboolean(L, v);
  else lua_pushnil(L);
  return 1;
}
static int api_stage_size(lua_State* L) {
  lm_charge(L, kGetCost);
  double w = 0, h = 0;
  if (!game_stage_size(&w, &h)) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushnumber(L, w);
  lua_pushnumber(L, h);
  return 2;
}
// hod.camera() -> x0, y0, x1, y1 (stage pixels, y down: this machine's view) or nil (Dana's request 7b)
static int api_camera(lua_State* L) {
  lm_charge(L, kGetCost);
  double r[4];
  if (!game_camera(r)) {
    lua_pushnil(L);
    return 1;
  }
  for (int i = 0; i < 4; i++) lua_pushnumber(L, r[i]);
  return 4;
}

// --- WebAssembly (the same rules; players are WASM handles, kinds the cast kinds: glyph 6) -----------------------------
//   get_num(h, name ptr, len) -> f64: hod.get's field of a player, an enemy or a shot (booleans 1/0; spec v0.30 D:
//     the catalogued template fields too), NaN when the handle is stale or the field can't be read now; an unknown
//     name traps
//   heal(p, f64 hp) -> i32; add_mastery(p, kind, index, points) -> i32: 1 queued (deferred to p's drain, as Lua's), 0 not
//   skill_power(p, kind, index, level) -> f64: NaN outside a hook that runs game code here, or when p can't be read
// A non-player, a kind without a game skill kind or a value out of range traps. Deferred actions from a WASM entry are
// queued settled (char_action_put).

static uint64_t wg_player(int32_t wh) {
  uint64_t h = wh ? handle_of_wasm(wh) : 0;
  return h && handle_kind(h) == K_PLAYER ? h : 0;
}

m3ApiRawFunction(wapi_get_num) {
  m3ApiReturnType(double);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, len);
  if (len < 1 || len > 48) m3ApiTrap("hod.get_num: a field name of 1-48 bytes");
  m3ApiCheckMem(name, (size_t)len);
  uint64_t h = wh ? handle_of_wasm(wh) : 0;
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (a value's i32 as a number; NaN: none)
    const int vf = player_value_field(name, (size_t)len);
    if (vf == -2) m3ApiTrap("hod.get_num: seat is a number of this start: use the field character");
    if (vf >= 0 && (h ? handle_kind(h) == K_PLAYER : wh != 0)) {
      if (!wm_pay(runtime, kGetCost + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
      const uint64_t v2 = player_value(*((WasmMod*)m3_GetUserData(runtime))->mod, h, vf, name, (size_t)len);
      m3ApiReturn(v2 ? (double)value_to_wasm(v2) : std::nan(""));
    }
  }
#endif
  if (wh && !h) {   // (stale: nil, as Lua's; the name must still be a field of some kind)
    uint8_t t = 0;
    if (player_field_of(name, (size_t)len, true, &t) < 0 && enemy_field_of(name, (size_t)len, &t) < 0 &&
        shot_field_of(name, (size_t)len, &t) < 0 &&
        !char_field_known(*((WasmMod*)m3_GetUserData(runtime))->mod, name, (size_t)len))
      m3ApiTrap("hod.get_num: unknown field");
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(std::nan(""));
  }
  Kind kind = h ? handle_kind(h) : K_NONE;
  if (kind != K_PLAYER && kind != K_ENEMY && kind != K_SHOT)
    m3ApiTrap("hod.get_num: the first argument must be a player, an enemy or a shot");
  uint8_t type = 0;
  int field = kind == K_PLAYER ? player_field_of(name, (size_t)len, true, &type)
              : kind == K_ENEMY ? enemy_field_of(name, (size_t)len, &type)
                                : shot_field_of(name, (size_t)len, &type);
  if (field < 0 && kind == K_PLAYER) {   // (a host character's fields, as hod.get: bh_character_api.h)
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    double hv = 0;
    int hty = 0, r = char_field_get(*((WasmMod*)m3_GetUserData(runtime))->mod, h, name, (size_t)len, &hv, &hty);
    if (r < 0) m3ApiTrap("hod.get_num: unknown player field");
    rec_read(*((WasmMod*)m3_GetUserData(runtime))->mod, h, name, (size_t)len, r ? hty : -1, hv);   // (hod.debug.record)
    m3ApiReturn(r ? hv : std::nan(""));
  }
  if (field < 0) m3ApiTrap(kind == K_PLAYER ? "hod.get_num: unknown player field"
                           : kind == K_ENEMY ? "hod.get_num: unknown enemy field" : "hod.get_num: unknown shot field");
  if (kind == K_SHOT && field == SF_OWNER) m3ApiTrap("hod.get_num: owner is a handle (Lua only)");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  double v = 0;
  if (kind == K_ENEMY) {
    uint32_t g = enemy_guest(h);
    if (!g || !game_enemy_field(g, field, &v)) m3ApiReturn(std::nan(""));
    if (type == 1) v = v != 0 ? 1 : 0;
    m3ApiReturn(v);
  }
  if (kind == K_SHOT) {
    uint32_t g = shot_guest(h);
    if (!g || game_shot_decl(g) < 0 || !game_shot_field(g, field, &v)) m3ApiReturn(std::nan(""));
    m3ApiReturn(v);
  }
  uint32_t g = player_guest(h);
  bool got = g && player_field_read(g, field, &v);
  rec_read(*((WasmMod*)m3_GetUserData(runtime))->mod, h, name, (size_t)len, got ? type : -1, v);   // (hod.debug.record)
  if (!got) m3ApiReturn(std::nan(""));
  if (type == 1) v = v != 0 ? 1 : 0;
  m3ApiReturn(v);
}

static int wg_kind(int32_t kind) { return kind >= 1 && kind <= kCastKindMax ? game_skill_kind(kind) : -1; }

m3ApiRawFunction(wapi_heal) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, hp);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_HEAL;
  a.amount = hp;
  if (!(hp > 0 && hp <= 1e6)) m3ApiTrap("hod.heal: hp must be above 0, at most 1e6");
  if (!wh) m3ApiTrap("hod.heal: the first argument must be a player");
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);   // (stale)
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
}

// drain_hp(p, f64 hp) -> i32; clear_enemy_shots(p, radius, dx, dy) -> i32 (DSS step 4): 1 queued, 0 not (a remote copy,
// a dead player or a stale handle); bad ranges trap
m3ApiRawFunction(wapi_drain_hp) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, hp);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_DRAIN;
  a.amount = hp;
  if (!(hp > 0 && hp <= 1e6)) m3ApiTrap("hod.drain_hp: hp must be above 0, at most 1e6");
  if (!wh) m3ApiTrap("hod.drain_hp: the first argument must be a player");
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);   // (stale)
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
}
// hurt_self(p, f64 amount, i32 opts, i32 elements) -> i32: 1 queued, 0 not (a remote copy, a dead player, a stale
// handle, a replay, the loop guard or the per-update cap). opts bit 0 reaction, 1 lethal, 2 from back; another bit,
// lethal without reaction, elements outside 0x1FE0 or an amount outside 1-1e6 trap
m3ApiRawFunction(wapi_hurt_self) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, amount);
  m3ApiGetArg(int32_t, opts);
  m3ApiGetArg(int32_t, elements);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_HURT;
  a.amount = amount;
  if (!(amount >= 1 && amount <= 1e6)) m3ApiTrap("hod.hurt_self: amount must be from 1 to 1e6");
  if ((uint32_t)opts & ~kHurtOpts) m3ApiTrap("hod.hurt_self: opts has bits other than reaction, lethal and from back");
  if (((uint32_t)opts & kHurtLethal) && !((uint32_t)opts & kHurtReaction)) m3ApiTrap("hod.hurt_self: lethal needs reaction");
  if ((uint32_t)elements & ~kElementMask) m3ApiTrap("hod.hurt_self: elements must be element bits (0x1FE0)");
  if (!wh) m3ApiTrap("hod.hurt_self: the first argument must be a player");
  a.index = opts, a.points = elements;
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);   // (stale)
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  if (wm_is_replay(wm)) m3ApiReturn(0);   // (a replay)
  m3ApiReturn(hurt_self_put(*wm->mod, a, false) ? 1 : 0);
}
m3ApiRawFunction(wapi_clear_enemy_shots) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, radius);
  m3ApiGetArg(int32_t, dx);
  m3ApiGetArg(int32_t, dy);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_CLEAR;
  a.amount = radius;
  a.index = dx;
  a.points = dy;
  if (radius < 1 || radius > 256 || dx < -256 || dx > 256 || dy < -256 || dy > 256)
    m3ApiTrap("hod.clear_enemy_shots: radius 1-256, dx and dy -256..256");
  if (!wh) m3ApiTrap("hod.clear_enemy_shots: the first argument must be a player");
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);   // (stale)
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
}

m3ApiRawFunction(wapi_add_mastery) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, index);
  m3ApiGetArg(int32_t, points);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_MASTERY;
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (api 2: add_mastery(p, item value, 0, points))
    bhfork::ItemArg item;
    BH_WITEM("hod.add_mastery", kind, item);
    a.gkind = bhfork::game_kind_of_type(item.type), a.index = (int32_t)item.index, a.points = points;
    if (!game_mastery_kind(a.gkind)) m3ApiTrap("hod.add_mastery: that kind earns no mastery (subweapon, glyph, spirit, beast)");
    if (points < 1 || points > 16) m3ApiTrap("hod.add_mastery: points 1-16");
    if (!wh) m3ApiTrap("hod.add_mastery: the first argument must be a player");
    if (!(a.player = wg_player(wh))) m3ApiReturn(0);
    if (!wm_pay(runtime, (uint64_t)kGameCallCost * (uint64_t)points + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
  }
#endif
  a.gkind = wg_kind(kind);
  a.index = index;
  a.points = points;
  if (a.gkind < 0 || !game_mastery_kind(a.gkind)) m3ApiTrap("hod.add_mastery: kind must earn mastery (cast kind 2, 6, 7, 8)");
  if (index < 0 || index > 65535 || points < 1 || points > 16) m3ApiTrap("hod.add_mastery: index 0-65535, points 1-16");
  if (!wh) m3ApiTrap("hod.add_mastery: the first argument must be a player");
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);
  if (!wm_pay(runtime, (uint64_t)kGameCallCost * (uint64_t)points)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
}

// equip(p, slot, item) -> i32: 1 queued (deferred to p's drain, as Lua's), 0 not (stale, a remote copy, dead)
m3ApiRawFunction(wapi_equip) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, slot);
  m3ApiGetArg(int32_t, item);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_EQUIP;
  a.index = slot;
  a.points = item;
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (api 2: equip(p, slot, item value or 0 for none))
    if (slot < 0 || slot >= kSlots) m3ApiTrap("hod.equip: slot 0-14");
    bhfork::ItemArg it;
    if (item) BH_WITEM("hod.equip", item, it);
    a.points = (int32_t)it.id;
    if (!wh) m3ApiTrap("hod.equip: the first argument must be a player");
    if (!(a.player = wg_player(wh))) m3ApiReturn(0);
    if (!wm_pay(runtime, kGameCallCost * 3 + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
  }
#endif
  if (slot < 0 || slot > 14 || !item_id_ok(item, 0))
    m3ApiTrap(kItemIdMore[0] ? "hod.equip: slot 0-14, item 0-8330 or a mod's extension item id"
                             : "hod.equip: slot 0-14, item 0-8330");
  if (!wh) m3ApiTrap("hod.equip: the first argument must be a player");
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost * 3)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
}

// modify_item(p, kind, index, change) -> i32: kind 1-15 and its index, or kind -1 and the item id; change -9..9.
// 1 queued (deferred to p's drain, as Lua's), 0 not (a change of 0, stale, a remote copy, dead); traps where Lua raises
m3ApiRawFunction(wapi_modify_item) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, index);
  m3ApiGetArg(int32_t, change);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
#ifdef HOD_FORK_HOST   // (api 2: modify_item(p, item, 0, change))
  if (wasm_api2(runtime)) {
    bhfork::ItemArg item;
    BH_WITEM("hod.modify_item", kind, item);
    if (change < -9 || change > 9) m3ApiTrap("hod.modify_item: change -9..9");
    if (const char* why = modify_item_refusal(*wm->mod, item)) m3ApiTrap(why);
    if (!wh) m3ApiTrap("hod.modify_item: the first argument must be a player");
    CharAction act = {};
    act.op = CO_GRANT, act.index = (int32_t)item.id, act.points = change;
    if (!(act.player = wg_player(wh))) m3ApiReturn(0);
    if (!wm_pay(runtime, kGameCallCost * 4 + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(change != 0 && char_action_put(*wm->mod, act, false) ? 1 : 0);
  }
#endif
  if (kind == -1 ? !(index >= 1 && index <= kMaxItemId) : !(kind >= 1 && kind <= kItemKindMax && index >= 0 && index <= 0xFFFF))
    m3ApiTrap("hod.modify_item: bad kind or index");
  if (change < -9 || change > 9) m3ApiTrap("hod.modify_item: change -9..9");
  const char* err = nullptr;
  const Grant* gr = grant_check(*wm->mod, kind == -1 ? -1 : kind, index, &err);
  if (!gr)
    m3ApiTrap(err == kGrantUndeclared ? "hod.modify_item: the item is not one of this mod's behaviour.items"
                                      : "hod.modify_item: money and hearts (kinds 1 and 2) are not inventory items");
  if (!wh) m3ApiTrap("hod.modify_item: the first argument must be a player");
  CharAction a = {};
  a.op = CO_GRANT;
  a.index = gr->id;
  a.points = change;
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(change != 0 && char_action_put(*wm->mod, a, false) ? 1 : 0);
}

m3ApiRawFunction(wapi_skill_power) {
  m3ApiReturnType(double);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, index);
  m3ApiGetArg(int32_t, level);
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (api 2: skill_power(p, item value, 0, level))
    bhfork::ItemArg item;
    BH_WITEM("hod.skill_power", kind, item);
    int k2 = 0;
    int64_t i2 = 0;
    if (!item_cast(item, true, &k2, &i2)) m3ApiTrap("hod.skill_power: no skill, shot or weapon belongs to an item of that kind");
    if (level < 0 || level > 255) m3ApiTrap("hod.skill_power: level 0-255");
    if (!wh) m3ApiTrap("hod.skill_power: the first argument must be a player");
    if (!wm_pay(runtime, kGameCallCost + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    const uint64_t ph = wg_player(wh);
    double p2 = 0;
    m3ApiReturn(skill_power_now(ph ? player_guest(ph) : 0, k2, i2, level, &p2) ? p2 : std::nan(""));
  }
#endif
  int gk = wg_kind(kind);
  if (gk < 0) m3ApiTrap("hod.skill_power: kind must be a cast kind 1-11");
  if (index < 0 || index > 65535 || level < 0 || level > 255) m3ApiTrap("hod.skill_power: index 0-65535, level 0-255");
  if (!wh) m3ApiTrap("hod.skill_power: the first argument must be a player");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  double eh = 0, power = 0;
  if (!g || !game_field(g, PF_HANDLE, &eh) || !(eh > 0)) m3ApiReturn(std::nan(""));
  uint64_t args[4] = {(uint64_t)(uint32_t)gk, (uint64_t)(uint32_t)index, (uint64_t)eh, (uint64_t)(uint32_t)level};
  uint64_t r3 = 0;
  if (!game_call(GF_SKILL_POWER, args, 4, nullptr, &r3, &power) || !std::isfinite(power)) m3ApiReturn(std::nan(""));
  m3ApiReturn(power);
}

// Part A's imports (SHIELD_ROD_BEHAVIOUR_PLAN.md):
//   players(i32* dst, max) -> i32: up to max player handles written at dst (the count)
//   spend_mp(p, f64 mp) -> i32 1 spent / 0 not; restore_mp(p, f64 mp) -> i32 1 queued / 0 not (mp > 0, ≤ 1e6: else a
//   trap); floor_push(f64 x, f64 y) -> f64 (NaN: no call now); wall(f64 x, f64 y) -> i32 1 / 0, -1 no call now;
//   stage_size(f64* dst) -> i32 1 (w, h written) / 0; camera(f64* dst) -> i32 1 (x0, y0, x1, y1 written) / 0
m3ApiRawFunction(wapi_players) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(int32_t*, dst);
  m3ApiGetArg(int32_t, max);
  if (max < 0 || max > kMaxListPlayers) m3ApiTrap("hod.players: max 0-16");
  m3ApiCheckMem(dst, (size_t)max * 4);
  if (!wm_pay(runtime, kGetCost * 6)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h[kMaxListPlayers];
  uint32_t n = players_now(h);
  int32_t m = 0;
  for (uint32_t i = 0; i < n && m < max; i++) {
    int32_t w = wasm_handle(h[i]);
    memcpy(dst + m++, &w, 4);
  }
  m3ApiReturn(m);
}
m3ApiRawFunction(wapi_spend_mp) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, mp);
  if (!(mp > 0 && mp <= 1e6)) m3ApiTrap("hod.spend_mp: mp must be above 0, at most 1e6");
  if (!wh) m3ApiTrap("hod.spend_mp: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGetCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(spend_mp_now(h, mp) ? 1 : 0);
}
m3ApiRawFunction(wapi_restore_mp) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, mp);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  CharAction a = {};
  a.op = CO_MP;
  a.amount = mp;
  if (!(mp > 0 && mp <= 1e6)) m3ApiTrap("hod.restore_mp: mp must be above 0, at most 1e6");
  if (!wh) m3ApiTrap("hod.restore_mp: the first argument must be a player");
  if (!(a.player = wg_player(wh))) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(char_action_put(*wm->mod, a, false) ? 1 : 0);
}
m3ApiRawFunction(wapi_floor_push) {
  m3ApiReturnType(double);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  int32_t v = 0;
  m3ApiReturn(floor_push_now(x, y, &v) ? (double)v : std::nan(""));
}
m3ApiRawFunction(wapi_ceiling_push) {   // (NaN for nil, as floor_push)
  m3ApiReturnType(double);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  int32_t v = 0;
  m3ApiReturn(ceiling_push_now(x, y, &v) ? (double)v : std::nan(""));
}
m3ApiRawFunction(wapi_wall) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!wm_pay(runtime, kGameCallCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  bool v = false;
  m3ApiReturn(wall_now(x, y, &v) ? (v ? 1 : 0) : -1);
}
m3ApiRawFunction(wapi_stage_size) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(double*, dst);
  m3ApiCheckMem(dst, 16);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  double w = 0, h = 0;
  if (!game_stage_size(&w, &h)) m3ApiReturn(0);
  memcpy(dst, &w, 8);
  memcpy(dst + 1, &h, 8);
  m3ApiReturn(1);
}
// camera(f64* dst) -> i32 1 (x0, y0, x1, y1 written) / 0 (Dana's request 7b)
m3ApiRawFunction(wapi_camera) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(double*, dst);
  m3ApiCheckMem(dst, 32);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  double r[4];
  if (!game_camera(r)) m3ApiReturn(0);
  memcpy(dst, r, 32);
  m3ApiReturn(1);
}
