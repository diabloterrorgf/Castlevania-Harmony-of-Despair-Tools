// bh_values_api.h: script values in the engine (OpenHoD only; docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md), included by
// bh_api.h inside namespace bh under HOD_FORK_HOST. What an item or character value is: src/hod/behaviour/bh_values.h.
//
// A mod's own `api` line picks the form (Mod.api): an `api 2` mod's scripts take and get values, never a number of this
// start; an `api 1` mod's calls run as they always did. Every call that differs tests lua_api2 / wasm_api2 first and
// leaves today's lines as they are.
//   Lua:  hod.item(name | value) -> value or nil; hod.character(name | value | player) -> value or nil
//         a name: the mod's own local name, a UUID, or "game:<kind>/<name>"
//         v.name (in the game's language, nil when it can't be read now), v.uuid, v.kind (an item's, as in
//         hod.item_kinds), v.official, v.id (the mod's own local name, or nil); == and table keys compare the thing
//         hod.text("<key>") -> a text, or nil: the mod's own `text_keys` entry, for hod.item_text and hod.item_name
//   WASM: item(ptr, len) -> i32, character_value(ptr, len) -> i32 (0: nothing has that name)
//         value_str(value, field ptr, len, buf, cap) -> i32   "name", "uuid", "kind" or "id": its bytes (written when
//         they fit), -1 for nil. Imports keep their signatures in api 2: where api 1 takes (kind, index), an api 2
//         module gives (item value, 0)
//         stage_uuid(buf, cap) -> i32: hod.stage_uuid()'s bytes (written when they fit), 0 for nil
//         shot(name ptr, len) -> i32: one of the mod's own shots (its `shot` line's id), where enemy_shot and spawn_shot
//         take an item value; 0: no such shot, or the game doesn't have it now. Lua: {shot = "<name>"}
//         text(key ptr, len) -> i32: the same text for item_text and item_name, -1 (their "the game's own"): no such key
// (included by bh_api.h inside namespace bh, after the kind lists)
#pragma once

// An item type's name: hod.item_kinds', and "other" for type 15 (ids 8321-8330: the game never gives one; api 1 has no name)
static const char kOtherKind[] = "other";
static const char* item_kind_name(int type) {
  for (const auto& k : kItemKindNames)
    if (k.kind == type) return k.name;
  return type == 15 ? kOtherKind : nullptr;
}

static inline bool lua_api2(lua_State* L) {
  const LuaMod* lm = lm_of(L);
  return lm && lm->mod->api >= 2;
}
static inline bool wasm_api2(IM3Runtime rt) { return ((const WasmMod*)m3_GetUserData(rt))->mod->api >= 2; }

static inline uint64_t item_value(uint32_t id) { return id ? handle_pack(K_ITEM, 1, id) : 0; }
static inline uint64_t char_value(int place) { return place > 0 ? handle_pack(K_CHARACTER, 1, (uint32_t)place) : 0; }
static inline bool value_kind(Kind k) { return k == K_ITEM || k == K_CHARACTER || k == K_TEXT; }
// A number the game gives a character (1-16 or a run id) as a value; 0: none
static inline uint64_t char_value_of_id(int64_t id) { return char_value(bhfork::char_place_of_id(id)); }
// An item id the game gives (a save's or a player's equipment word) as a value; 0: no item (an empty slot, or a word that
// is no item's id)
static inline uint64_t item_value_of_id(int64_t id) {
  bhfork::ItemArg a;
  return id > 0 && id <= 0x01FFFFFF && bhfork::item_arg_of((uint32_t)id, &a) ? item_value(a.id) : 0;
}
// A value as WebAssembly holds it, and back (0: not a value's bits)
static int32_t value_to_wasm(uint64_t v) {
  const Kind k = v ? handle_kind(v) : K_NONE;
  return k == K_ITEM ? bhfork::wasm_of_item(handle_gen(v)) : k == K_CHARACTER ? bhfork::wasm_of_char((int)handle_gen(v)) : 0;
}
static uint64_t value_of_wasm(int32_t w) {
  if (bhfork::wasm_is_item(w)) return item_value(bhfork::wasm_item_id(w));
  return bhfork::wasm_is_char(w) && bhfork::char_place_ok(bhfork::wasm_char_place(w)) ? char_value(bhfork::wasm_char_place(w)) : 0;
}

// --- names ----------------------------------------------------------------------------------------------------------------
static const char kGamePrefix[] = "game:";
static const size_t kGamePrefixLen = sizeof kGamePrefix - 1;

// The mod's `items` data file ({local name: {..., "id": this start's number}}: the Mod Loader writes it), or kNoNode
static uint32_t items_root(const Mod& m) {
  const int f = ds_file(m.data, "items", 5);
  return f >= 0 && dn_type(m.data->nodes[m.data->files[f].root]) == DT_OBJ ? m.data->files[f].root : kNoNode;
}
static uint32_t items_entry_id(const DataSet* ds, uint32_t e) {
  const uint32_t x = dn_type(ds->nodes[e]) == DT_OBJ ? ds_obj_get(ds, e, "id", 2) : kNoNode;
  return x != kNoNode && dn_type(ds->nodes[x]) == DT_INT && ds->nodes[x].i > 0 && ds->nodes[x].i <= 0x01FFFFFF
             ? (uint32_t)ds->nodes[x].i
             : 0;
}
// A UUID's text from a UUID or a "game:" name. 1: out is it; 0: neither form (a local name); -1: no such game: name
static int name_uuid(const char* s, size_t n, char out[37]) {
  if (bhfork::uuid_text(s, n, out)) return 1;
  if (n <= kGamePrefixLen || memcmp(s, kGamePrefix, kGamePrefixLen)) return 0;
  return bhfork::game_name_uuid({s + kGamePrefixLen, n - kGamePrefixLen}, out) ? 1 : -1;
}
// The item a name stands for, 0: none
static uint32_t item_named(const Mod& m, const char* s, size_t n) {
  char u[37];
  uint32_t id = 0;
  const int r = name_uuid(s, n, u);
  if (r) return r > 0 && bhfork::g_item_of_uuid && bhfork::g_item_of_uuid(u, &id) ? id : 0;
  const uint32_t root = items_root(m), e = root == kNoNode ? kNoNode : ds_obj_get(m.data, root, s, n);
  return e == kNoNode ? 0 : items_entry_id(m.data, e);
}
// One of the mod's own characters as a place in the character list
static int host_char_place(const HostChar& c) {
  if (c.uuid[0]) return bhfork::char_place_of_uuid(c.uuid);
  return c.fork_home >= 1 && c.fork_home <= bhfork::kOfficialChars ? c.fork_home : bhfork::char_place_of_id(c.seat);
}
// Whether the mod's own items (its `items` data file) have this one: the only items hod.modify_item gives or takes. The
// file itself is asked, so there is no limit on their number or on an item's id (api 1's Grant table has both)
static bool item_is_mods_own(const Mod& m, uint32_t id) {
  const uint32_t root = items_root(m);
  if (root == kNoNode) return false;
  const DNode& r = m.data->nodes[root];
  for (uint32_t k = 0; k < r.u.b; k++)
    if (items_entry_id(m.data, m.data->kids[r.u.a + k]) == id) return true;
  return false;
}
// The character a name stands for, 0: none. A UUID: an official one, one of this mod's, or an installed package's
static int char_named(const Mod& m, const char* s, size_t n) {
  char u[37];
  const int r = name_uuid(s, n, u);
  if (r < 0) return 0;
  for (int i = 0; i < m.nchars; i++) {
    const HostChar& c = m.chars[i];
    if (r ? !strcmp(c.uuid, u) : strlen(c.name) == n && !memcmp(c.name, s, n)) return host_char_place(c);
  }
  if (!r) return 0;
  const bool known = (bhfork::g_char_official && bhfork::g_char_official(u)) || (bhfork::g_char_installed && bhfork::g_char_installed(u));
  return known ? bhfork::char_place_of_uuid(u) : 0;
}

// --- the mod's own texts (hod.text) ------------------------------------------------------------------------------------------
// A `text_keys` entry's text id is 0xFFFE0000 | its row (src/hod/textkeys.h: the Mod Loader writes the rows to
// kinds\text_keys.txt, the game's text lookup answers them in the game's language). So the id carries its own tag, and a
// WebAssembly module holds it as it is. mod: the mod's UUID, 36 characters, lower case. 0: no such key this start.
// bh_host.cpp sets it, as g_entry_notes; a test: its fake
static uint32_t (*g_text_key_id)(const char* mod, const char* key, size_t n) = nullptr;
static bool (*g_text_of_mod)(const char* mod, uint32_t id) = nullptr;   // (whether the row is the mod's own)
static inline bool is_mod_text(uint32_t id) { return (id & 0xFFFF0000u) == kModTextTag; }   // (bh_handles.h)
static void mod_uuid_text(const Mod& m, char (&mod)[37]) {
  const char* u = m.uuid;
  snprintf(mod, sizeof mod, "%.8s-%.4s-%.4s-%.4s-%.12s", u, u + 8, u + 12, u + 16, u + 20);
}
// A text as WebAssembly holds it: one that the import text gave this mod, not any number with the tag
static bool wasm_text_ok(const Mod& m, uint32_t id) {
  char mod[37];
  if (!is_mod_text(id) || !m.uuid[0] || !g_text_of_mod) return false;
  mod_uuid_text(m, mod);
  return g_text_of_mod(mod, id);
}
// The mod's UUID is its behaviour.txt's `mod_uuid` line (Mod.uuid): without one it has no key
static uint32_t mod_text_id(Mod& m, const char* key, size_t n) {
  if (!m.uuid[0]) {
    mod_log(m, "hod.text: no text: the mod has no UUID this start");
    return 0;
  }
  char mod[37];
  mod_uuid_text(m, mod);
  const uint32_t id = g_text_key_id ? g_text_key_id(mod, key, n) : 0;
  if (is_mod_text(id)) return id;
  mod_log(m, "hod.text: no text_keys entry \"%.*s\" this start", (int)(n < 64 ? n : 64), key);   // (a key: at most 64)
  return 0;
}
// A text a script writes itself: one byte or more, whole UTF-8 characters, no control character but a line end (what a
// text_keys entry may hold, at any length: the game's lookup cuts it to its caller's buffer)
static bool own_text_ok(const char* s, size_t n) {
  for (size_t i = 0; i < n;) {
    const uint8_t c = (uint8_t)s[i];
    const size_t len = c < 0x80 ? 1 : c >= 0xC2 && c < 0xE0 ? 2 : (c >> 4) == 14 ? 3 : c >= 0xF0 && c < 0xF5 ? 4 : 0;
    if (!len || len > n - i || (c < 0x20 && c != '\n') || c == 0x7F) return false;
    for (size_t k = 1; k < len; k++)
      if (((uint8_t)s[i + k] & 0xC0) != 0x80) return false;
    i += len;
  }
  return n > 0;
}

// --- arguments ------------------------------------------------------------------------------------------------------------
// What was given where a value belongs, for an error (the string stays on the stack: the caller raises)
static const char* lua_given(lua_State* L, int idx) {
  if (lua_type(L, idx) == LUA_TNUMBER) return lua_pushfstring(L, "a number (got %s)", luaL_tolstring(L, idx, nullptr));
  const uint64_t h = lm_to_handle(L, idx, K_NONE);
  if (h) return lua_pushfstring(L, "a %s", kKindNames[handle_kind(h)]);
  return lua_pushfstring(L, "a %s", luaL_typename(L, idx));
}
// The item id at idx: an item value or a name; raises. (An item value's item can be looked at without the type table)
static uint32_t lua_item_id(lua_State* L, int idx, const char* fn) {
  idx = lua_absindex(L, idx);
  if (const uint64_t h = lm_to_handle(L, idx, K_ITEM)) return handle_gen(h);
  if (lua_type(L, idx) == LUA_TSTRING) {
    size_t n = 0;
    const char* s = lua_tolstring(L, idx, &n);
    const uint32_t id = item_named(*lm_of(L)->mod, s, n);
    if (!id) luaL_error(L, "%s: no item named \"%s\"", fn, s);
    return id;
  }
  luaL_error(L, "%s: an item is a value or a name, not %s. Use hod.item(\"<name>\")", fn, lua_given(L, idx));
  return 0;
}
static bhfork::ItemArg lua_item(lua_State* L, int idx, const char* fn) {
  const uint32_t id = lua_item_id(L, idx, fn);
  bhfork::ItemArg a;
  if (!bhfork::item_arg_of(id, &a)) luaL_error(L, "%s: the game's item table can't be read now", fn);
  return a;
}
// The character at idx, as a place in the list: a character value or a name; raises
static int lua_character(lua_State* L, int idx, const char* fn) {
  idx = lua_absindex(L, idx);
  if (const uint64_t h = lm_to_handle(L, idx, K_CHARACTER)) return (int)handle_gen(h);
  if (lua_type(L, idx) == LUA_TSTRING) {
    size_t n = 0;
    const char* s = lua_tolstring(L, idx, &n);
    const int place = char_named(*lm_of(L)->mod, s, n);
    if (!place) luaL_error(L, "%s: no character named \"%s\"", fn, s);
    return place;
  }
  luaL_error(L, "%s: a character is a value or a name, not %s. Use hod.character(\"<name>\")", fn, lua_given(L, idx));
  return 0;
}
static bool player_char_id(uint64_t h, int64_t* id);   // (bh_game_api.h: the number the game runs the player as)
// `who` at idx: a player, a character value or a name; raises. The number the game knows the character by now (1-16 or a
// run id), 0: it isn't there now, and the call answers as for a character that isn't
static int lua_who(lua_State* L, int idx, const char* fn) {
  if (const uint64_t p = lm_to_handle(L, idx, K_PLAYER)) {
    int64_t id = 0;
    return player_char_id(p, &id) && bhfork::char_place_of_id(id) ? (int)id : 0;
  }
  return bhfork::char_id_of_place(lua_character(L, idx, fn));
}
// The game's equipment slots by name, in its order (tools/hodlib/hodmod2.py SLOTS: test_hodmod2.py compares the two)
static const char* const kSlotNames[] = {"main_hand", "off_hand", "head", "body", "arms", "feet", "accessory_1", "accessory_2",
                                         "skill", "skill_2", "skill_3", "skill_4", "special", "enchanted", "item"};
static const int kSlots = (int)(sizeof kSlotNames / sizeof *kSlotNames);
// An equipment slot at idx: its name, or its number (the game's own, so it stays a number in api 2 too); raises
static int lua_slot(lua_State* L, int idx, const char* fn) {
  if (lua_type(L, idx) == LUA_TSTRING) {
    const char* s = lua_tostring(L, idx);
    for (int i = 0; i < kSlots; i++)
      if (!strcmp(s, kSlotNames[i])) return i;
    luaL_error(L, "%s: no equipment slot named \"%s\"", fn, s);
  }
  int isint = 0;
  const lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (!isint || v < 0 || v >= kSlots) luaL_error(L, "%s: slot must be a slot's name or 0..%d", fn, kSlots - 1);
  return (int)v;
}
// A WebAssembly argument that must be an item value: traps in the calling import (m3ApiTrap)
#define BH_WITEM(fn, w, out)                                                                              \
  {                                                                                                       \
    if (!bhfork::wasm_is_item(w)) m3ApiTrap(fn ": an item is a value of the import item, not a number");  \
    if (!bhfork::item_arg_of(bhfork::wasm_item_id(w), &(out))) m3ApiTrap(fn ": no such item now");        \
  }
#define BH_WCHAR(fn, w, place)                                                                            \
  {                                                                                                       \
    if (!bhfork::wasm_is_char(w) || !bhfork::char_place_ok(bhfork::wasm_char_place(w)))                   \
      m3ApiTrap(fn ": a character is a value of the import character_value, not a number");               \
    (place) = bhfork::wasm_char_place(w);                                                                 \
  }

// An item as the calls of a cast pass it on: the cast kind (claims, hod.on) or the game's own kind (shots, powers), and its
// index within the kind, which counts on past the stock items. false: nothing casts an item of that type
static bool item_cast(const bhfork::ItemArg& a, bool game_kind, int* kind, int64_t* index) {
  *kind = game_kind ? bhfork::game_kind_of_type(a.type) : bhfork::cast_kind_of_type(a.type);
  *index = a.index;
  return game_kind ? *kind >= 0 : *kind > 0;
}
static const char kNoCast[] = "no skill, shot or weapon belongs to an item of that kind";
// The game's own fixed moves (weapon skills, unions) are no items: the only (kind, index) left in api 2, the kind by name
static bool fixed_cast_kind(int cast) { return cast == 9 || cast == 11; }
// One of the mod's own characters at idx: a character value or a name; nullptr when it's another's; raises for neither
static HostChar* lua_own_char(lua_State* L, int idx, const char* fn) {
  Mod& m = *lm_of(L)->mod;
  if (lua_type(L, idx) == LUA_TSTRING)   // (a local name first, as api 1: it needs no place in the list)
    for (int i = 0; i < m.nchars; i++)
      if (!strcmp(m.chars[i].name, lua_tostring(L, idx))) return &m.chars[i];
  const int place = lua_character(L, idx, fn);
  for (int i = 0; i < m.nchars; i++)
    if (host_char_place(m.chars[i]) == place) return &m.chars[i];
  return nullptr;
}
// Puts the local name of the mod's own character at idx in its place; raises when it isn't this mod's
static void lua_own_char_name(lua_State* L, int idx, const char* fn) {
  const HostChar* c = lua_own_char(L, idx, fn);
  if (!c) luaL_error(L, "%s: the character is not one of this mod's own", fn);
  lua_pushstring(L, c->name);
  lua_replace(L, idx);
}
// One of the mod's own shots by its `shot` line's id: its declaration, or -1
static int own_shot_decl(const Mod& m, const char* s, size_t n) {
  char name[41];
  if (!n || n >= sizeof name || memchr(s, 0, n)) return -1;
  memcpy(name, s, n), name[n] = 0;
  return enemy_decl_of_id(m.index, name, true);
}
static bool own_shot_now(int d, uint32_t* category, uint32_t* id) {   // (false before the game's memory is known)
  uint8_t* base = game_read_base();
  return base && enemy_shot_key(base, d, category, id);
}
// The category and id the game's shot list has it under (a module line's id is a key above kMaxShotId, good for this start
// alone: no script sees it). 1: found; 0: the mod has no such shot; -1: the game doesn't have it now (its module isn't loaded)
static int own_shot_named(const Mod& m, const char* s, size_t n, uint32_t* category, uint32_t* id) {
  const int d = own_shot_decl(m, s, n);
  if (d < 0) return 0;
  return own_shot_now(d, category, id) ? 1 : -1;
}
// The same for a WebAssembly shot value (bh_values.h). A module line's value is its declaration's place, which stays through
// a reload (one that changes the enemy and shot lines is refused) and is checked here: 0 for another mod's or none's
static int own_shot_value(const Mod& m, int32_t v, uint32_t* category, uint32_t* id) {
  if (!bhfork::wasm_is_own_shot(v)) return *category = (uint32_t)v >> 16 & 0xF, *id = (uint32_t)v & 0xFFFF, 1;
  const uint32_t d = bhfork::wasm_own_shot_decl(v);
  if (d >= (uint32_t)g_nenemy_decls.load() || !g_enemy_decls[d].shot || g_enemy_decls[d].mod != m.index) return 0;
  return own_shot_now((int)d, category, id) ? 1 : -1;
}
static const char kSpawnByItem[] = "hod.spawn_shot: the game looks up a skill's shot by its item: name the item, not the shot";
// hod.spawn_shot's shot, by name. The shot factory also reads a row of the item tables by (category, id) (82533088, 82533878,
// 82533C60) for every category but 11, whose branch never looks at the id: a key is fine there only
static bool own_shot_spawns(uint32_t category, uint32_t id) { return category == kMaxShotCategory || id <= kMaxShotId; }
// api 2's option table at idx (hod.cast_skill, claim_skill, spawn_shot, enemy_shot): a copy takes its place in which `item`
// (a value or a name) is the two numbers the call's own lines read, and `character` a local name. A (kind, index) that
// names an item raises; the script's table is not touched. plain_index: the index alone stays (the game's enemy shots).
// shots: the call makes a shot, so {shot = "<name>"}, one of the mod's own, stands where item does. True: it did, and the
// index is what the game calls it, which may lie above a script's own numbers (kMaxShotId)
static bool lua_item_table(lua_State* L, int idx, const char* fn, const char* kind_key, const char* index_key, bool game_kind,
                           bool plain_index = false, bool shots = false) {
  if (lua_type(L, idx) != LUA_TTABLE) return false;   // (the call itself raises)
  lua_newtable(L);
  lua_pushnil(L);
  while (lua_next(L, idx)) lua_pushvalue(L, -2), lua_insert(L, -2), lua_rawset(L, -4);
  lua_replace(L, idx);
  if (shots && lua_getfield(L, idx, "shot") != LUA_TNIL) {
    for (const char* k : {"item", kind_key, index_key})
      if (lua_getfield(L, idx, k) != LUA_TNIL) luaL_error(L, "%s: shot alone names the shot: no %s beside it", fn, k);
    size_t n = 0;
    const char* s = lua_type(L, -4) == LUA_TSTRING ? lua_tolstring(L, -4, &n) : nullptr;
    if (!s) luaL_error(L, "%s: shot is the name of one of the mod's own shots, not %s", fn, lua_given(L, -4));
    uint32_t category = 0, id = 0;
    const int r = own_shot_named(*lm_of(L)->mod, s, n, &category, &id);
    if (r <= 0) luaL_error(L, r ? "%s: the game doesn't have the shot \"%s\" now" : "%s: the mod has no shot named \"%s\"", fn, s);
    lua_pop(L, 4);
    lua_pushinteger(L, (lua_Integer)category), lua_setfield(L, idx, kind_key);
    lua_pushinteger(L, (lua_Integer)id), lua_setfield(L, idx, index_key);
    lua_pushnil(L), lua_setfield(L, idx, "shot");
    return true;
  }
  if (shots) lua_pop(L, 1);
  const bool kind = lua_getfield(L, idx, kind_key) != LUA_TNIL, index = lua_getfield(L, idx, index_key) != LUA_TNIL;
  const bool item = lua_getfield(L, idx, "item") != LUA_TNIL;
  int k = 0;
  if (item) {
    if (kind || index) luaL_error(L, "%s: item alone names the skill: no %s or %s beside it", fn, kind_key, index_key);
    int64_t n = 0;
    if (!item_cast(lua_item(L, -1, fn), game_kind, &k, &n)) luaL_error(L, "%s: %s", fn, kNoCast);
    lua_pushinteger(L, (lua_Integer)n);
    lua_setfield(L, idx, index_key);
    lua_pushnil(L);
    lua_setfield(L, idx, "item");
  } else if (kind) {
    const int ck = lua_type(L, -3) == LUA_TSTRING ? cast_kind_of(L, -3) : 0;
    if (!fixed_cast_kind(ck))
      luaL_error(L, "%s: an item is given as item = \"<name>\"; %s takes only \"weapon_skill\" and \"union\"", fn, kind_key);
    k = game_kind ? game_skill_kind(ck) : ck;
  } else if (!plain_index) {
    luaL_error(L, "%s: item (a value or a name) is needed", fn);
  }
  if (item || kind) lua_pushinteger(L, k), lua_setfield(L, idx, kind_key);
  if (lua_getfield(L, idx, "character") != LUA_TNIL)
    lua_own_char_name(L, lua_gettop(L), fn), lua_setfield(L, idx, "character"), lua_pushnil(L);
  lua_pop(L, 4);
  return false;
}
// The same for a WebAssembly call's (kind, index), kept as (item value, 0): the two numbers take their place
#define BH_WITEM_CAST(fn, kind, index, game)                                                                        \
  {                                                                                                                 \
  if (bhfork::wasm_is_item(kind)) {                                                                                 \
    bhfork::ItemArg wi;                                                                                             \
    BH_WITEM(fn, kind, wi);                                                                                         \
    int wk = 0;                                                                                                     \
    int64_t wn = 0;                                                                                                 \
    if (!item_cast(wi, game, &wk, &wn)) m3ApiTrap(fn ": no skill, shot or weapon belongs to an item of that kind"); \
    (kind) = wk, (index) = (int32_t)wn;                                                                             \
  } else if ((kind) != ((game) ? game_skill_kind(9) : 9) && (kind) != ((game) ? game_skill_kind(11) : 11)) {        \
    m3ApiTrap(fn ": an item is a value of the import item, not a number");                                          \
  }                                                                                                                 \
  }

// The three calls that make or load a shot take the import shot's answer as well. named: it was one (its index may lie above
// kMaxShotId); none: the call's answer while the game doesn't have that shot
#define BH_WSHOT_CAST(fn, kind, index, named, none)                                     \
  {                                                                                     \
    if (bhfork::wasm_is_shot(kind)) {                                                   \
      uint32_t wc = 0, wn = 0;                                                          \
      const int wr = own_shot_value(*((WasmMod*)m3_GetUserData(runtime))->mod, kind, &wc, &wn); \
      if (!wr) m3ApiTrap(fn ": the shot is not one of this mod's");                     \
      if (wr < 0) {   /* (paid for as the call itself) */                               \
        if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));           \
        m3ApiReturn(none);                                                              \
      }                                                                                 \
      (kind) = (int32_t)wc, (index) = (int32_t)wn, (named) = true;                      \
    } else {                                                                            \
      BH_WITEM_CAST(fn, kind, index, true);                                             \
    }                                                                                   \
  }

// --- a value in hod.store (bh_store_api.h) ------------------------------------------------------------------------------------
// The text "hoditem:<uuid>" or "hodchar:<uuid>" (lower case): the thing itself, whatever its number is at another start.
static const char kStoreItem[] = "hoditem:", kStoreChar[] = "hodchar:";
static const size_t kStoreWord = 8, kStoreValueLen = kStoreWord + 36;
static bool store_value_word(const char* s, size_t n) {
  return n >= kStoreWord && (!memcmp(s, kStoreItem, kStoreWord) || !memcmp(s, kStoreChar, kStoreWord));
}
static bool store_value_whole(const char* s, size_t n) {
  char u[37];
  return n == kStoreValueLen && store_value_word(s, n) && bhfork::uuid_text(s + kStoreWord, 36, u) && !memcmp(u, s + kStoreWord, 36);
}
static bool store_value_text(uint64_t h, char (&out)[kStoreValueLen + 1]) {
  const bool item = handle_kind(h) == K_ITEM;
  if (!item && handle_kind(h) != K_CHARACTER) return false;
  memcpy(out, item ? kStoreItem : kStoreChar, kStoreWord);
  return item ? bhfork::g_uuid_of_item && bhfork::g_uuid_of_item(handle_gen(h), out + kStoreWord)
              : bhfork::char_uuid_of_place((int)handle_gen(h), out + kStoreWord);
}
// The value of a whole text; 0: not installed this start
static uint64_t store_value_of(const Mod& m, const char* s) {
  if (memcmp(s, kStoreItem, kStoreWord)) return char_value(char_named(m, s + kStoreWord, 36));
  return item_value(item_named(m, s + kStoreWord, 36));
}
// A module's canonical value text (store_set): each string value that begins with one of the words is a whole one
static bool store_values_ok(const char* s, size_t n) {
  for (size_t i = 0; i < n; i++) {
    if (s[i] != '"') continue;
    const size_t at = ++i;
    while (i < n && s[i] != '"') i += s[i] == '\\' ? 2 : 1;
    const bool key = i + 1 < n && s[i + 1] == ':';
    if (!key && i <= n && store_value_word(s + at, i - at) && !store_value_whole(s + at, i - at)) return false;
  }
  return true;
}

// --- fields ---------------------------------------------------------------------------------------------------------------
static const size_t kValueNameBytes = 512;   // (a name's buffer: the game's own text reads use one of this size)
// A value's text field into b. 1: there; 0: nil; -1: no such field
static int value_text(const Mod& m, uint64_t v, const char* key, size_t n, char* b, size_t cap) {
  const bool item = handle_kind(v) == K_ITEM;
  const uint32_t id = handle_gen(v);
  auto is = [&](const char* k) { return strlen(k) == n && !memcmp(k, key, n); };
  b[0] = 0;
  if (is("uuid"))
    return item ? bhfork::g_uuid_of_item && bhfork::g_uuid_of_item(id, b) : bhfork::char_uuid_of_place((int)id, b);
  if (is("name")) {
    if (item) return bhfork::g_item_name && bhfork::g_item_name(id, b, cap);
    const int cid = bhfork::char_id_of_place((int)id);
    return cid && bhfork::g_char_name && bhfork::g_char_name(cid, b, cap);
  }
  if (is("kind")) {
    bhfork::ItemArg a;
    if (!item || !bhfork::item_arg_of(id, &a)) return 0;
    const char* k = item_kind_name(a.type);
    return k ? (snprintf(b, cap, "%s", k), 1) : 0;
  }
  if (is("id")) {
    if (!item) {
      for (int i = 0; i < m.nchars; i++)
        if (host_char_place(m.chars[i]) == (int)id) return snprintf(b, cap, "%s", m.chars[i].name), 1;
      return 0;
    }
    const uint32_t root = items_root(m);
    if (root == kNoNode) return 0;
    const DNode& r = m.data->nodes[root];
    for (uint32_t k = 0; k < r.u.b; k++) {
      const uint32_t e = m.data->kids[r.u.a + k];
      if (items_entry_id(m.data, e) != id) continue;
      uint32_t len = 0;
      const char* s = ds_str(m.data, m.data->nodes[e].key, &len);
      if (len >= cap) return 0;
      memcpy(b, s, len), b[len] = 0;
      return 1;
    }
    return 0;
  }
  return -1;
}
// Pushes field `key` of a value. false: no such field (nothing pushed)
static bool push_value_field(lua_State* L, uint64_t v, const char* key, size_t n) {
  if (handle_kind(v) == K_TEXT) return false;   // (it has none)
  if (n == 8 && !memcmp(key, "official", 8)) {
    const uint32_t id = handle_gen(v);
    lua_pushboolean(L, handle_kind(v) == K_ITEM ? bhfork::g_item_official && bhfork::g_item_official(id)
                                                : id <= 11 || id == 16);   // (12-15: the old index's seat lines)
    return true;
  }
  char b[kValueNameBytes];
  const int r = value_text(*lm_of(L)->mod, v, key, n, b, sizeof b);   // (may ask the game: no engine section)
  if (r < 0) return false;
  if (r) lua_pushstring(L, b);
  else lua_pushnil(L);
  return true;
}

// --- the calls ------------------------------------------------------------------------------------------------------------
static const int kValueCost = 8;   // instructions per lookup or field

// hod.item(name | value) -> value, or nil when nothing installed has that name
static int api2_item(lua_State* L) {
  lm_charge(L, kValueCost);
  if (lm_to_handle(L, 1, K_ITEM)) return lua_settop(L, 1), 1;
  if (lua_type(L, 1) != LUA_TSTRING) return luaL_error(L, "hod.item: the argument must be a name, not %s", lua_given(L, 1));
  size_t n = 0;
  const char* s = lua_tolstring(L, 1, &n);
  lm_push_handle(L, item_value(item_named(*lm_of(L)->mod, s, n)));
  return 1;
}
// hod.character(name | value | player) -> value or nil
static int api2_character(lua_State* L) {
  lm_charge(L, kValueCost);
  if (lm_to_handle(L, 1, K_CHARACTER)) return lua_settop(L, 1), 1;
  if (const uint64_t p = lm_to_handle(L, 1, K_PLAYER)) {
    int64_t id = 0;
    lm_push_handle(L, player_char_id(p, &id) ? char_value_of_id(id) : 0);
    return 1;
  }
  if (lua_type(L, 1) != LUA_TSTRING)
    return luaL_error(L, "hod.character: the argument must be a name or a player, not %s", lua_given(L, 1));
  size_t n = 0;
  const char* s = lua_tolstring(L, 1, &n);
  lm_push_handle(L, char_value(char_named(*lm_of(L)->mod, s, n)));
  return 1;
}
// hod.text(key) -> the mod's own text, or nil when its text_keys has no such key this start
static int api2_text(lua_State* L) {
  lm_charge(L, kValueCost);
  if (lua_type(L, 1) != LUA_TSTRING)
    return luaL_error(L, "hod.text: the argument must be a key of the mod's text_keys, not %s", lua_given(L, 1));
  size_t n = 0;
  const char* s = lua_tolstring(L, 1, &n);
  const uint32_t id = mod_text_id(*lm_of(L)->mod, s, n);
  lm_push_handle(L, id ? handle_pack(K_TEXT, 1, id) : 0);
  return 1;
}
// hod.stage_uuid() -> the running stage's UUID (its chapter's), or nil: no stage, or a chapter without one
static bool game_stage_uuid(char* out, size_t cap) {
  uint8_t* base = game_read_base();
  return cap >= 37 && base && bhfork::g_stage_uuid && bhfork::g_stage_uuid(base, out);
}
static int api2_stage_uuid(lua_State* L) {
  lm_charge(L, kValueCost);
  char u[37];
  if (game_stage_uuid(u, sizeof u)) lua_pushstring(L, u);
  else lua_pushnil(L);
  return 1;
}
// What api 2 changes in the hod table (on top of the stack): the rest is shared
static void values_open_lua(lua_State* L) {
  static const luaL_Reg kFns2[] = {{"item", api2_item}, {"character", api2_character}, {"text", api2_text},
                                   {"stage_uuid", api2_stage_uuid}, {nullptr, nullptr}};
  if (lua_api2(L)) luaL_setfuncs(L, kFns2, 0);
}
// hod.data's two files that hold numbers of this start
static bool values_data_name(const char* s, size_t n) {
  return (n == 5 && !memcmp(s, "items", 5)) || (n == 10 && !memcmp(s, "characters", 10));
}

m3ApiRawFunction(wapi_item) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, n);
  if (n < 0) m3ApiTrap("hod.item: negative name length");
  m3ApiCheckMem(s, (size_t)n);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.item: for api 2 mods");
  if (!wm_pay(runtime, kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(value_to_wasm(item_value(item_named(*((WasmMod*)m3_GetUserData(runtime))->mod, s, (size_t)n))));
}
m3ApiRawFunction(wapi_character_value) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, n);
  if (n < 0) m3ApiTrap("hod.character_value: negative name length");
  m3ApiCheckMem(s, (size_t)n);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.character_value: for api 2 mods");
  if (!wm_pay(runtime, kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(value_to_wasm(char_value(char_named(*((WasmMod*)m3_GetUserData(runtime))->mod, s, (size_t)n))));
}
m3ApiRawFunction(wapi_value_str) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, w);
  m3ApiGetArgMem(const char*, f);
  m3ApiGetArg(int32_t, fn);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  if (fn < 0 || cap < 0) m3ApiTrap("hod.value_str: negative length");
  m3ApiCheckMem(f, (size_t)fn);
  m3ApiCheckMem(dst, (size_t)cap);
  const uint64_t v = wasm_api2(runtime) ? value_of_wasm(w) : 0;
  if (!v) m3ApiTrap("hod.value_str: the first argument must be an item or character value");
  if (!wm_pay(runtime, kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
  char b[kValueNameBytes];
  const int r = value_text(*((WasmMod*)m3_GetUserData(runtime))->mod, v, f, (size_t)fn, b, sizeof b);
  if (r < 0) m3ApiTrap("hod.value_str: the field is \"name\", \"uuid\", \"kind\" or \"id\"");
  if (!r) m3ApiReturn(-1);
  const size_t len = strlen(b);
  if (len <= (size_t)cap) memcpy(dst, b, len);
  m3ApiReturn((int32_t)len);
}
m3ApiRawFunction(wapi_text) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, n);
  if (n < 0) m3ApiTrap("hod.text: negative key length");
  m3ApiCheckMem(s, (size_t)n);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.text: for api 2 mods");
  if (!wm_pay(runtime, kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
  const uint32_t id = mod_text_id(*((WasmMod*)m3_GetUserData(runtime))->mod, s, (size_t)n);
  m3ApiReturn(id ? (int32_t)id : -1);
}
m3ApiRawFunction(wapi_stage_uuid) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  if (cap < 0) m3ApiTrap("hod.stage_uuid: negative buffer length");
  m3ApiCheckMem(dst, (size_t)cap);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.stage_uuid: for api 2 mods");
  if (!wm_pay(runtime, kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
  char u[37];
  if (!game_stage_uuid(u, sizeof u)) m3ApiReturn(0);
  if (cap >= 36) memcpy(dst, u, 36);
  m3ApiReturn(36);
}
m3ApiRawFunction(wapi_shot) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, n);
  if (n < 0) m3ApiTrap("hod.shot: negative name length");
  m3ApiCheckMem(s, (size_t)n);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.shot: for api 2 mods");
  if (!wm_pay(runtime, kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t category = 0, id = 0;
  const int d = own_shot_decl(*((WasmMod*)m3_GetUserData(runtime))->mod, s, (size_t)n);
  if (d < 0 || !own_shot_now(d, &category, &id)) m3ApiReturn(0);
  m3ApiReturn(g_enemy_decls[d].module[0] ? bhfork::wasm_of_own_shot((uint32_t)d) : bhfork::wasm_of_shot(category, id));
}
