// bh_values_events.h: an api 2 mod's events (OpenHoD only; docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md sections 3 and 6),
// included by bh_api.h inside namespace bh after bh_values_api.h.
//
// The events that carry an item or a character give one table beside the player, so a script never sees a number of this
// start. api 1 handlers get what they always got: the engine's own arguments don't change, only what the trampoline
// hands on.
//   cast          (p, {item, kind, level})                cast_preload  (p, {item, kind})
//   cast_fire     (p, {item, kind, level, x, y, dir})     mastery       (p, {item, kind, points})
//   item_use      (p, {item, kind, how})                  pickup        (p, {item, kind, x, y, src})
//   equip         (p, {slot, item}), slot by its name     subweapon_cost (p, {item, cost})
//   menu          ({screen, character}), screen by its name
//   item: the item value, nil for what is no item: money, hearts, "other" (item type 15) and the game's fixed moves,
//   "weapon_skill" and "union", which have e.index, as claim_skill takes them. kind: a name in hod.cast_kinds (cast,
//   cast_preload, cast_fire, mastery) or hod.item_kinds (item_use, pickup)
//   WebAssembly keeps its signatures: (kind, index) is (item value, kind), or (9 or 11, index) for a fixed move, or
//   (0, kind); an item id is an item value (0: none), menu's character a character value
// Filters: {item = value or name}, {kind = "<name>"}, {kind = "weapon_skill" or "union", index = n}. A filter left empty
// raises (hod.item gives nil for a name nothing has, and {item = nil} would hear everything).
//
// Whose a handler is: one made in a script that characters list in their `scripts` hears a player's events only while the
// player is one of them. The script is the file the hod.on call is written in, whoever calls the function; a script no
// character lists hears everyone, as in api 1, and so does a call without a Lua caller (pcall(hod.on, ...)). A written
// {character = "<own name>"} wins, and {character = "any"} asks for everyone. A WebAssembly module is a script too.
// A cast, use or pickup of an item the mod itself adds is heard whoever plays: without its script's answer the game refuses
// a consumable (bh_rules.h's added item rows), so another character could never use it. A written character still wins. An
// added skill row's claims keep their own rule: a mod with host characters refuses other characters' casts (ev_claims).
#pragma once

// --- names ------------------------------------------------------------------------------------------------------------------
static const char* cast_kind_name(int kind) {
  for (const auto& k : kCastKindNames)
    if (k.kind == kind) return k.name;
  return nullptr;
}
static inline bool ev_is_cast(uint8_t ev) { return ev == EV_CAST || ev == EV_CAST_PRELOAD || ev == EV_CAST_FIRE; }
static inline bool ev_is_item(uint8_t ev) { return ev == EV_ITEM_USE || ev == EV_PICKUP; }
// The item value of an event's (kind, index), 0: none
static uint64_t event_item(uint8_t ev, int64_t kind, int64_t index) {
  const int type = ev_is_item(ev) ? (int)kind : bhfork::type_of_cast_kind((int)kind);
  uint32_t id = 0;
  return type >= 3 && type <= 14 && bhfork::item_of_index(type, index, &id) ? item_value(id) : 0;
}

// --- Lua: the table -----------------------------------------------------------------------------------------------------------
// The handler's arguments, 1 .. the top, as the engine pushed them: inside the protected call (a table may be made here)
static void api2_event_args(lua_State* L, uint8_t ev) {
  const int n = lua_gettop(L);
  const int at = ev == EV_MENU ? 1 : 2;   // (where the table goes)
  if (!(ev_is_cast(ev) || ev_is_item(ev) || ev == EV_MASTERY || ev == EV_EQUIP || ev == EV_SUBWEAPON_COST || ev == EV_MENU) ||
      n <= at - 1)
    return;
  lm_charge(L, kValueCost);
  lua_createtable(L, 0, 7);
  const int e = n + 1;
  auto keep = [&](int arg, const char* key) {
    if (arg <= n) lua_pushvalue(L, arg), lua_setfield(L, e, key);
  };
  auto item = [&](uint64_t v) {
    if (v) lm_push_handle(L, v), lua_setfield(L, e, "item");
  };
  auto name = [&](const char* s, const char* key) {
    if (s) lua_pushstring(L, s), lua_setfield(L, e, key);
  };
  if (ev == EV_MENU) {
    const lua_Integer s = lua_tointeger(L, 1);
    name(s >= 0 && s < MS_COUNT ? kMenuScreens[s] : nullptr, "screen");
    if (n >= 2 && !lua_isnil(L, 2)) {
      if (const uint64_t c = char_value_of_id(lua_tointeger(L, 2))) lm_push_handle(L, c), lua_setfield(L, e, "character");
    }
  } else if (ev == EV_EQUIP) {
    const lua_Integer s = lua_tointeger(L, 2);
    name(s >= 0 && s < kSlots ? kSlotNames[s] : nullptr, "slot");
    item(item_value_of_id(lua_tointeger(L, 3)));
  } else if (ev == EV_SUBWEAPON_COST) {
    item(item_value_of_id(lua_tointeger(L, 2)));
    keep(3, "cost");
  } else {
    const lua_Integer kind = lua_tointeger(L, 2);
    item(event_item(ev, kind, lua_tointeger(L, 3)));
    name(ev_is_item(ev) ? item_kind_name((int)kind) : cast_kind_name((int)kind), "kind");
    if (!ev_is_item(ev) && fixed_cast_kind((int)kind)) keep(3, "index");
    if (ev == EV_MASTERY) keep(4, "points");
    if (ev == EV_ITEM_USE) keep(4, "how");
    if (ev == EV_CAST || ev == EV_CAST_FIRE) keep(4, "level");
    if (ev == EV_PICKUP) keep(4, "x"), keep(5, "y"), keep(6, "src");
    if (ev == EV_CAST_FIRE) keep(5, "x"), keep(6, "y"), keep(7, "dir");
  }
  lua_replace(L, at);
  lua_settop(L, at);
}

// --- the same as engine arguments: WebAssembly, the recorder, a traceback ---------------------------------------------------
static const int kEvArgs = 8;   // (ev_wasm_run's and the recorder's own most)
// a's arguments with values in the numbers' places, into out (kEvArgs of them) -> out, or a when the event has none
static const EmitArg* api2_emit_args(uint8_t ev, const EmitArg* a, int n, EmitArg* out) {
  const bool pair = ev_is_cast(ev) || ev_is_item(ev) || ev == EV_MASTERY;
  const int id_at = ev == EV_EQUIP ? 2 : ev == EV_SUBWEAPON_COST || ev == EV_MENU ? 1 : -1;
  if ((!pair && id_at < 0) || n > kEvArgs || n < (pair ? 3 : id_at + 1)) return a;
  for (int i = 0; i < n; i++) out[i] = a[i];
  auto put = [&](int i, uint64_t v) {
    out[i] = {v ? EmitArg::HANDLE : EmitArg::NIL, {}};
    out[i].h = v;
  };
  if (pair) {
    if (!ev_is_item(ev) && fixed_cast_kind((int)a[1].i)) return a;   // (a fixed move: its kind and index, as the calls take)
    put(1, event_item(ev, a[1].i, a[2].i));
    out[2] = a[1];
  } else if (a[id_at].t == EmitArg::INT) {
    put(id_at, ev == EV_MENU ? char_value_of_id(a[id_at].i) : item_value_of_id(a[id_at].i));
  }
  return out;
}

// --- whose a handler is -------------------------------------------------------------------------------------------------------
// A player's character is one of o's. unknown: the answer when the player's character can't be told (it left the stage)
static bool owners_play(const bhfork::Owners* o, uint64_t player) {
  int64_t id = 0;
  const int place = player_char_id(player, &id) ? bhfork::char_place_of_id(id) : 0;
  return place ? bhfork::owners_have(*o, place) : !o->written;   // (its scripts' own rule: rather once too often)
}
static inline bool is_player(const EmitArg& a) { return a.t == EmitArg::HANDLE && a.h && handle_kind(a.h) == K_PLAYER; }
// Whether (kind, index) of a cast or item event is a row mod `mod` (its load index) adds
static bool own_row(uint8_t ev, int mod, int64_t kind, int64_t index) {
  return (ev_is_item(ev) ? item_row_owner((int32_t)kind, (int32_t)index) : ev_is_cast(ev) ? rules_row_owner((int32_t)kind, (int32_t)index) : -1) == mod;
}
// The same for a busy mod's declared miss of the event
static bool miss_hears(const bhfork::Owners* o, uint8_t ev, int mod, uint64_t player, int32_t kind, int32_t index) {
  return !o || owners_play(o, player) || (!o->written && own_row(ev, mod, kind, index));
}
// Whether a handler of o's (null: everyone's) in mod `mod` hears the event. a: the engine's own arguments. Its player is the first argument; of a hit, the attacker or
// the target. An event without a player goes to everyone's handler and to a listed script's, not past a written character
static bool owners_hear(const bhfork::Owners* o, uint8_t ev, const EmitArg* a, int n, int mod) {
  if (!o || ev == EV_NET) return true;   // (a message's sender is another machine's player: its name says whose it is)
  bool any = false;
  for (int i = 0; i < (ev == EV_HIT ? 2 : 1) && i < n; i++) {
    if (!is_player(a[i])) continue;
    if (owners_play(o, a[i].h)) return true;
    any = true;
  }
  if (o->written) return false;
  return !any || ((ev_is_cast(ev) || ev_is_item(ev)) && n >= 3 && own_row(ev, mod, a[1].i, a[2].i));
}
// The events a written `character` works with in api 2 beside those api 1 has it for (filter_key_ok)
static bool ev_has_player(uint8_t ev) {
  switch (ev) {
    case EV_CAST: case EV_CAST_PRELOAD: case EV_CAST_FIRE: case EV_ITEM_USE: case EV_PICKUP: case EV_SPAWN: case EV_REMOVE:
    case EV_DEATH: case EV_REVIVE: case EV_HIT: case EV_MP_GAIN: case EV_ROOM_CHANGED: case EV_GRABBED: case EV_THROWN:
    case EV_THROW_LAND: case EV_THROW_HIT: case EV_GRAB_END: return true;
    default: return false;
  }
}
// The characters that list script `id`, from the Mod Loader's `characters` data file ({local name: {"uuid", "scripts": [script
// ids], ...}}): null when none does. *failed: no memory for them
static const bhfork::Owners* script_owners(const Mod& m, const char* id, bool* failed) {
  const DataSet* ds = m.data;
  const int f = ds ? ds_file(ds, "characters", 10) : -1;
  if (f < 0 || dn_type(ds->nodes[ds->files[f].root]) != DT_OBJ) return nullptr;
  auto text = [&](uint32_t x, uint32_t* n) { return x != kNoNode && dn_type(ds->nodes[x]) == DT_STR ? ds_str(ds, ds->nodes[x].u.a, n) : nullptr; };
  const DNode& root = ds->nodes[ds->files[f].root];
  const bhfork::Owners* o = nullptr;
  for (uint32_t k = 0; k < root.u.b; k++) {
    const uint32_t e = ds->kids[root.u.a + k];
    const uint32_t list = dn_type(ds->nodes[e]) == DT_OBJ ? ds_obj_get(ds, e, "scripts", 7) : kNoNode;
    if (list == kNoNode || dn_type(ds->nodes[list]) != DT_ARR) continue;
    uint32_t n = 0;
    bool has = false;
    for (uint32_t j = 0; j < ds->nodes[list].u.b && !has; j++) {
      const char* s = text(ds_arr_get(ds, list, j), &n);
      has = s && n == strlen(id) && !memcmp(s, id, n);
    }
    if (!has) continue;
    int place = 0;
    char u[37];
    const char* s = text(ds_obj_get(ds, e, "uuid", 4), &n);
    if (s && bhfork::uuid_text(s, n, u)) {
      place = bhfork::char_place_of_uuid(u);
    } else {   // (a seat line's character: the mod's own, by its local name)
      const char* name = ds_str(ds, ds->nodes[e].key, &n);
      for (int i = 0; i < m.nchars; i++)
        if (strlen(m.chars[i].name) == n && !memcmp(m.chars[i].name, name, n)) place = host_char_place(m.chars[i]);
    }
    if (!(o = bhfork::owners_with(o, place, false))) return *failed = true, nullptr;   // (place 0, not in the game: no player's
  }                                                                                    //  events, and not everybody's)
  return o;
}
// The same for the script the hod.on call at the running function is written in. A Lua function's source is "=<script id>"
static const bhfork::Owners* caller_owners(lua_State* L) {
  lua_Debug ar;
  if (!lua_getstack(L, 1, &ar) || !lua_getinfo(L, "S", &ar) || *ar.what == 'C' || *ar.source != '=') return nullptr;
  bool failed = false;
  const bhfork::Owners* o = script_owners(*lm_of(L)->mod, ar.source + 1, &failed);
  if (failed) luaL_error(L, "hod.on: no memory");
  return o;
}

// --- hod.on's options -----------------------------------------------------------------------------------------------------------
static void lua_copy_table(lua_State* L, int from) {   // (pushes it; raw: no metamethod runs)
  lua_newtable(L);
  lua_pushnil(L);
  while (lua_next(L, from)) lua_pushvalue(L, -2), lua_insert(L, -2), lua_rawset(L, -4);
}
// api 2's options at index 3: a copy takes the table's place in which the filter's `item` and `kind` are the numbers the
// call's own lines read and its `character` a local name. -> whose the handler is (null: everyone's). The script's own
// tables are not touched
static const bhfork::Owners* api2_on_options(lua_State* L, uint8_t ev, const char* name) {
  const bhfork::Owners* who = nullptr;
  bool written = false;
  lua_settop(L, 3);
  if (lua_type(L, 3) == LUA_TTABLE && lua_getfield(L, 3, "filter") == LUA_TTABLE) {
    lua_copy_table(L, 4);
    const int f = 5;
    lua_pushnil(L);
    if (!lua_next(L, f)) luaL_error(L, "hod.on('%s'): the filter is empty. hod.item and hod.character give nil for a name nothing has", name);
    lua_settop(L, f);
    const bool cast = ev_is_cast(ev), item_ev = ev_is_item(ev);
    if (cast || item_ev) {
      const bool item = lua_getfield(L, f, "item") != LUA_TNIL, kind = lua_getfield(L, f, "kind") != LUA_TNIL,   // 6, 7
                 index = lua_getfield(L, f, "index") != LUA_TNIL;                                               // 8
      if (item) {
        if (kind || index) luaL_error(L, "hod.on('%s'): item alone names it: no kind or index beside it in the filter", name);
        char fn[48];
        snprintf(fn, sizeof fn, "hod.on('%s'): filter", name);
        const bhfork::ItemArg a = lua_item(L, 6, fn);
        int k = a.type;
        int64_t n = a.index;
        if (cast && !item_cast(a, false, &k, &n)) luaL_error(L, "%s: %s", fn, kNoCast);
        lua_pushinteger(L, k), lua_setfield(L, f, "kind");
        lua_pushinteger(L, (lua_Integer)n), lua_setfield(L, f, "index");
        lua_pushnil(L), lua_setfield(L, f, "item");
      } else if (kind || index) {
        const bool text = lua_type(L, 7) == LUA_TSTRING;
        const int k = !text ? 0 : cast ? cast_kind_of(L, 7) : !strcmp(lua_tostring(L, 7), kOtherKind) ? 15 : item_kind_of(L, 7);
        if (!k || (index && !(cast && fixed_cast_kind(k))))
          luaL_error(L, "hod.on('%s'): the filter names an item as {item = \"<name>\"} or a kind as {kind = \"<name>\"}, a name in hod.%s%s",
                     name, cast ? "cast_kinds" : "item_kinds", cast ? "; only \"weapon_skill\" and \"union\" take an index" : "");
        lua_pushinteger(L, k), lua_setfield(L, f, "kind");
      }
      lua_settop(L, f);
    }
    if (lua_getfield(L, f, "character") != LUA_TNIL && (ev_has_player(ev) || filter_key_ok(ev, "character"))) {
      written = true;
      const Mod& m = *lm_of(L)->mod;
      const bool any = lua_type(L, 6) == LUA_TSTRING && !strcmp(lua_tostring(L, 6), "any");
      if (any) {
        for (int i = 0; i < m.nchars; i++)
          if (!strcmp(m.chars[i].name, "any")) luaL_error(L, "hod.on('%s'): \"any\" means every character: give the character with that id another", name);
      } else {
        char fn[48];
        snprintf(fn, sizeof fn, "hod.on('%s'): filter", name);
        const HostChar* c = lua_own_char(L, 6, fn);
        if (!c) luaL_error(L, "%s: the character is not one of this mod's own", fn);
        lua_pushstring(L, c->name), lua_setfield(L, f, "character");
        const int place = host_char_place(*c);
        if (ev_has_player(ev) && !place) luaL_error(L, "%s: the character is not in the game this start", fn);
        if (ev_has_player(ev) && !(who = bhfork::owners_with(nullptr, place, true))) luaL_error(L, "hod.on: no memory");
      }
      if (any || who) lua_pushnil(L), lua_setfield(L, f, "character");   // (else the event's own filter test has it)
      if (any && filter_key_ok(ev, "player") && lua_getfield(L, f, "player") == LUA_TNIL)
        lua_pushboolean(L, 1), lua_setfield(L, f, "player");   // (every player's own frame, tick, ...)
      lua_settop(L, f);
      lua_pushnil(L);
      if (!lua_next(L, f)) lua_pushnil(L), lua_replace(L, f);   // (nothing else in it: no filter)
      lua_settop(L, f);
    }
    lua_settop(L, f);
    lua_copy_table(L, 3);
    lua_pushvalue(L, f);
    lua_setfield(L, f + 1, "filter");
    lua_replace(L, 3);
  }
  lua_settop(L, 3);
  return written ? who : caller_owners(L);
}
