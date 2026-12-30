// bh_menuitems.h: retained item rows of the menus (spec §5.9 `item_text` and the footer, v0.9 "Menus fully retained";
// DSS gap 6: Nathan's card descriptions by pair and the "LV. n  MP n" footer), included by bh_api.h inside namespace bh
// after bh_menutext.h. Lua:
//   hod.item_text(item, text_id) -> true / false: the item's description in every menu that shows one (the item
//     description 823C90C0's answer) is the game text `text_id` (a whole number 0-0xFFFFFFFE: the game's text id,
//     category << 22 | table << 16 | index, e.g. a row the mod's package added) until changed; nil: the game's own.
//   hod.menu_footer(item, lv, mp) -> true / false: the item's menu footer (823E4AB0) shows "LV. <lv>" on the left and
//     "MP <mp>" on the right (the game's layout 1, as the compiled DSS cards; whole numbers 0-99999; nil hides that
//     side); both nil: the game's own footer.
//   hod.item_name(item, name) -> true / false (spec v0.33): the item's name wherever the game shows one (the item
//     name 823C8D50's answer: menus, shops, the pickup popup) is `name`: a game text id as item_text's, or a string
//     of 1-63 characters 0x20-0x7E (every game font has them), shown as it is in every language; nil: the game's own.
//     A string row answers 823C8D50 with the text id kNameTextBase | its row, which the text lookup 825B3890 hook
//     (features.h behaviour_text_lookup) fills from the row into the caller's own buffer.
//   All three: item 0-8330; retained (callable at any time); this machine's menus only (nothing is sent); the latest
//   mod in load order that is on wins; false: no memory (OpenHoD: rows and texts count in the mod's 16 MB), or 65536 strings of mods that are on (a text id's index).
//   hod.menu_value(name, value [, character]) -> true / false (spec v0.38): a number the status summary 8245D9A0 hands
//     the status pages (features.h behaviour_status_summary): name one of kMenuValueNames; value a whole number or
//     {set = n} (show n), {add = n} (the game's number + n), nil (withdraw); n -99999..99999; character 1-16 or nil
//     (every character). Retained, this machine only, false when there is no memory; rows stack (menu_value_apply).
// WASM: item_text(item, text_id) -> i32 (text_id -1: the game's own); menu_footer(item, lv, mp) -> i32 (-1 hides a
// side; both -1: the game's own); item_name(item, text_id) -> i32 (-1: the game's own); item_name_text(item, name*,
// name_len) -> i32 (name_len < 0: the game's own; a bad name traps); menu_value(name*, name_len, mode, value,
// character) -> i32 (below).
// OpenHoD, an api 2 mod: the item is a value or a name, extension items too (WASM: an item value). item_text and item_name
// take a text of any length (UTF-8, a line end allowed, no other control character; the game's lookup cuts it to the
// caller's buffer) or what hod.text("<key>") gives, never a text id number (WASM: item_text and item_name take the import
// text's answer or -1; item_name_text the string).
#pragma once
// (included by bh_api.h inside namespace bh, after bh_menutext.h)

static const uint32_t kMenuItemLast = 0x208A, kFooterMax = 99999;
// A name string's text id: category 0x3FF, table 0x3F (text file 63, past every TXRC the game loads), index = the row
static const uint32_t kNameTextBase = 0xFFFF0000u;
static const int kItemNameBytes = 63;
enum MenuItemKind : uint8_t { MI_TEXT = 1, MI_FOOTER, MI_NAME, MI_VALUE };
#ifdef HOD_FORK_HOST
typedef uint32_t MenuItemKey;   // (OpenHoD: MI_VALUE's character may be a run id, 0x120 up)
#else
typedef uint16_t MenuItemKey;
#endif
struct MenuItemEntry {
  const Mod* mod;   // (null: free)
  uint8_t kind;
  MenuItemKey item;
  uint32_t next;    // (the next row of its chain, or of the free ones: its number + 1, 0 the end)
  int32_t a, b;     // MI_TEXT / MI_NAME: a = the text id (MI_NAME b = 1: the string in name); MI_FOOTER: a = lv, b = mp;
                    // MI_VALUE: item = character (0 every one, 1-16) << 8 | the name's index, a = the value, b = the mode
  char name[kItemNameBytes + 1];   // (MI_NAME with b = 1: NUL-terminated)
#ifdef HOD_FORK_HOST
  std::string own;   // (an api 2 mod's own text, "" none: then a = kNameTextBase | this row and b = 0)
  size_t booked = 0;   // (bytes counted in mod->mem: the row and its text)
#endif
};
// The rows: as many as the mods ask for. A row never moves and keeps its number (the number is part of a text id), a
// freed one is used again. Only a row with a string of its own needs a text id, whose index has 16 bits (the game's
// text id format): those rows are numbers 0-65535, the others any. g_mitems_head finds (kind, item) without a walk over
// every row: each head starts a chain through next (a row's number + 1, 0 the end).
static const size_t kMenuTextRows = 0x10000, kMenuHeads = 4096;
static std::deque<MenuItemEntry> g_mitems;
static uint32_t g_mitems_head[kMenuHeads], g_mitems_free;   // (a row's number + 1, 0 none)
static SRWLOCK g_mitems_lk = SRWLOCK_INIT;
static std::atomic<int> g_mitems_n{0};   // (rows in use: the menu hooks' quick out)

static uint32_t& menu_head(uint8_t kind, uint32_t item) {
  return g_mitems_head[(item * 4u + kind) * 0x9E3779B1u >> 20];
}
static_assert(kMenuHeads == 1u << (32 - 20), "menu_head's shift");
// f(row number, row) for every row of (kind, item); under the lock
template <class F>
static void menu_rows_of(uint8_t kind, uint32_t item, F f) {
  for (uint32_t i = menu_head(kind, item); i;) {
    MenuItemEntry& m = g_mitems[i - 1];
    const uint32_t next = m.next;   // (f may free the row)
    if (m.kind == kind && m.item == item) f(i - 1, m);
    i = next;
  }
}
// The row of (kind, item) that counts: the latest mod in load order that is on; null: none. Under the lock
static const MenuItemEntry* menu_row_best(uint8_t kind, uint32_t item, uint32_t* row = nullptr) {
  const MenuItemEntry* best = nullptr;
  menu_rows_of(kind, item, [&](uint32_t i, MenuItemEntry& m) {
    if (m.mod->off.load() || (best && m.mod->index <= best->mod->index)) return;
    best = &m;
    if (row) *row = i;
  });
  return best;
}
static void menu_row_free(uint32_t row) {
  MenuItemEntry& m = g_mitems[row];
  uint32_t* at = &menu_head(m.kind, m.item);
  while (*at != row + 1) at = &g_mitems[*at - 1].next;
  *at = m.next;
#ifdef HOD_FORK_HOST
  if (m.mod) const_cast<Mod*>(m.mod)->mem.total.fetch_sub(m.booked);
  m.booked = 0;
#endif
  m.mod = nullptr, m.next = g_mitems_free, g_mitems_free = row + 1;
  g_mitems_n.fetch_sub(1);
#ifdef HOD_FORK_HOST
  std::string().swap(m.own);
#endif
}
// A row for (kind, item), a freed one or a new one, in its chain; text: one whose number fits a text id. False: no
// memory, or text and all 65536 are in use by mods that are on
static bool menu_row_new(uint8_t kind, MenuItemKey item, bool text, uint32_t* row) {
  for (int pass = 0; pass < 2; pass++) {
    uint32_t* at = &g_mitems_free;
    while (*at && text && *at > kMenuTextRows) at = &g_mitems[*at - 1].next;
    if (*at) {
      *row = *at - 1, *at = g_mitems[*row].next;
    } else if (!text || g_mitems.size() < kMenuTextRows) {
      try {
        g_mitems.emplace_back();
      } catch (...) {
        return false;
      }
      *row = (uint32_t)g_mitems.size() - 1;
    } else if (pass == 0) {   // (a row of a mod that is off is never shown again)
      for (uint32_t i = 0; i < kMenuTextRows; i++)
        if (g_mitems[i].mod && g_mitems[i].mod->off.load()) menu_row_free(i);
      continue;
    } else {
      return false;
    }
    MenuItemEntry& m = g_mitems[*row];
    uint32_t& head = menu_head(kind, item);
    m.kind = kind, m.item = item, m.next = head, head = *row + 1;
    g_mitems_n.fetch_add(1);
    return true;
  }
  return false;
}

static bool menu_item_set(const Mod* mod, uint8_t kind, MenuItemKey item, bool withdraw, int32_t a, int32_t b,
                          const char* name = nullptr, size_t name_n = 0
#ifdef HOD_FORK_HOST
                          , std::string* own = nullptr   // (its text is taken over: no memory is asked for under the lock)
#endif
                          ) {
  bool ok = true, text = kind == MI_NAME && b;
#ifdef HOD_FORK_HOST
  text = text || own;
#endif
  AcquireSRWLockExclusive(&g_mitems_lk);
  uint32_t row = 0;
  bool have = false;
  menu_rows_of(kind, item, [&](uint32_t i, MenuItemEntry& m) {
    if (m.mod == mod) row = i, have = true;
  });
#ifdef HOD_FORK_HOST
  // (rows count in the mod's 16 MB, text and all: item numbers have no end here, so nothing else would stop them)
  const size_t want = sizeof(MenuItemEntry) + (own ? own->size() : 0), had = have ? g_mitems[row].booked : 0;
  if (!withdraw && want > had && mod->mem.total.load() + (want - had) > mod->mem.cap) {
    ReleaseSRWLockExclusive(&g_mitems_lk);
    return false;   // (what the item had stays)
  }
#endif
  if (have && (withdraw || (text && row >= kMenuTextRows))) menu_row_free(row), have = false;
  if (!withdraw) {
    ok = have || menu_row_new(kind, item, text, &row);
    if (ok) {
      MenuItemEntry& e = g_mitems[row];
#ifdef HOD_FORK_HOST
      ModMem& mm = const_cast<Mod*>(mod)->mem;
      mm.total.fetch_add(want);
      mm.total.fetch_sub(e.booked);
      e.booked = want;
#endif
      e.mod = mod, e.a = a, e.b = b;
      size_t n = name && name_n <= (size_t)kItemNameBytes ? name_n : 0;
      if (n) memcpy(e.name, name, n);
      e.name[n] = 0;
#ifdef HOD_FORK_HOST
      if (own) e.own.swap(*own), e.a = (int32_t)(kNameTextBase | row);
      else std::string().swap(e.own);
#endif
    }
  }
  ReleaseSRWLockExclusive(&g_mitems_lk);
  return ok;
}
// A mod record going for good (bh_loader.h loaded_free)
static void menu_items_drop(const Mod* mod) {
  AcquireSRWLockExclusive(&g_mitems_lk);
  for (uint32_t i = 0; i < g_mitems.size(); i++)
    if (g_mitems[i].mod == mod) menu_row_free(i);
  ReleaseSRWLockExclusive(&g_mitems_lk);
}
// Whether an item id can have a row (OpenHoD: a mod's extension item can, by an api 2 mod: no end)
static inline bool menu_item_in_range(uint32_t item) {
#ifdef HOD_FORK_HOST
  return item != 0xFFFFFFFFu;   // (the game's "no item")
#else
  return item <= kMenuItemLast;
#endif
}
// The row for (kind, item) of the latest mod in load order that is on; false: none
static bool menu_item_get(uint8_t kind, uint32_t item, int32_t* a, int32_t* b) {
  if (!menu_item_in_range(item) || !g_mitems_n.load(std::memory_order_relaxed)) return false;
  AcquireSRWLockShared(&g_mitems_lk);
  const MenuItemEntry* best = menu_row_best(kind, item);
  if (best) *a = best->a, *b = best->b;
  ReleaseSRWLockShared(&g_mitems_lk);
  return best != nullptr;
}

// The item name 823C8D50's answer for item: a row's text id, or a string row's kNameTextBase | row; false: none
static bool menu_item_name(uint32_t item, uint32_t* id) {
  if (!menu_item_in_range(item) || !g_mitems_n.load(std::memory_order_relaxed)) return false;
  uint32_t row = 0;
  AcquireSRWLockShared(&g_mitems_lk);
  const MenuItemEntry* best = menu_row_best(MI_NAME, item, &row);
  if (best) *id = best->b ? kNameTextBase | row : (uint32_t)best->a;
  ReleaseSRWLockShared(&g_mitems_lk);
  return best != nullptr;
}
// The text of a name string's text id (category 0x3FF, table 0x3F, index row) into out (cap bytes with the NUL): its
// length, or 0 when the row is no longer a string row of a mod that is on (a widget that kept the id: empty)
static size_t menu_name_text(uint32_t row, char* out, size_t cap) {
  size_t n = 0;
  if (!cap) return 0;
  AcquireSRWLockShared(&g_mitems_lk);
  if (row < g_mitems.size()) {
    const MenuItemEntry& m = g_mitems[row];
    if (m.mod && m.kind == MI_NAME && m.b && !m.mod->off.load()) {
      n = strnlen(m.name, kItemNameBytes);
      if (n + 1 > cap) n = 0;
      memcpy(out, m.name, n);
    }
  }
  ReleaseSRWLockShared(&g_mitems_lk);
  out[n] = 0;
  return n;
}
#ifdef HOD_FORK_HOST
// An api 2 mod's own text of row `row` (hod.item_text, hod.item_name) into out, cut to room - 1 bytes at a whole
// character; false: the row has none, or its mod is off
static bool menu_own_text(uint32_t row, size_t room, std::string* out) {
  bool ok = false;
  AcquireSRWLockShared(&g_mitems_lk);
  if (row < g_mitems.size() && room) {
    const MenuItemEntry& m = g_mitems[row];
    if (m.mod && !m.own.empty() && !m.mod->off.load()) {
      size_t n = m.own.size();
      if (n > room - 1)
        for (n = room - 1; n && ((uint8_t)m.own[n] & 0xC0) == 0x80;) n--;
      try {
        out->assign(m.own, 0, n), ok = true;
      } catch (...) {   // (no memory: as a row without a text)
      }
    }
  }
  ReleaseSRWLockShared(&g_mitems_lk);
  return ok;
}
// Sets an api 2 mod's own text for an item. false: as menu_row_new's
static bool menu_own_set(const Mod* mod, uint8_t kind, uint32_t item, const char* s, size_t n) {
  try {
    std::string own(s, n);
    return menu_item_set(mod, kind, item, false, 0, 0, nullptr, 0, &own);
  } catch (...) {
    return false;
  }
}
#endif
// A free name: 1-63 bytes, each 0x20-0x7E
static bool item_name_ok(const char* s, size_t n) {
  if (n < 1 || n > (size_t)kItemNameBytes) return false;
  for (size_t i = 0; i < n; i++)
    if ((uint8_t)s[i] < 0x20 || (uint8_t)s[i] > 0x7E) return false;
  return true;
}

static uint16_t menu_item_arg(lua_State* L, const char* fn) {
  int isint = 0;
  lua_Integer item = lua_tointegerx(L, 1, &isint);
  if (!isint || item < 0 || item > (lua_Integer)kMenuItemLast)
    luaL_error(L, "%s: item must be a whole number 0-8330", fn);
  return (uint16_t)item;
}
#ifdef HOD_FORK_HOST
// hod.item_text(item, text) and hod.item_name(item, text): a string, what hod.text gives, or nil (the game's own)
static int api2_item_label(lua_State* L, uint8_t kind, const char* fn) {
  const uint32_t item = lua_item_id(L, 1, fn);
  const Mod* mod = lm_of(L)->mod;
  if (lua_type(L, 2) == LUA_TSTRING) {
    size_t n = 0;
    const char* s = lua_tolstring(L, 2, &n);
    if (!own_text_ok(s, n))
      return luaL_error(L, "%s: a text is one character or more, UTF-8, with no control character but a line end", fn);
    lm_charge(L, kGetCost + n / 16);
    lua_pushboolean(L, menu_own_set(mod, kind, item, s, n));
    return 1;
  }
  const bool withdraw = lua_isnoneornil(L, 2);
  const uint64_t text = lm_to_handle(L, 2, K_TEXT);
  if (!withdraw && !text)
    return luaL_error(L, "%s: a text is a string or what hod.text(\"<key>\") gives, not %s", fn, lua_given(L, 2));
  lm_charge(L, kGetCost);
  lua_pushboolean(L, menu_item_set(mod, kind, item, withdraw, withdraw ? 0 : (int32_t)handle_gen(text), 0));
  return 1;
}
// hod.menu_footer(item, lv, mp): as api 1's but for the item
static int api2_menu_footer(lua_State* L) {
  const char* fn = "hod.menu_footer";
  const uint32_t item = lua_item_id(L, 1, fn);
  int32_t v[2] = {-1, -1};
  for (int k = 0; k < 2; k++) {
    if (lua_isnoneornil(L, 2 + k)) continue;
    int isint = 0;
    const lua_Integer n = lua_tointegerx(L, 2 + k, &isint);
    if (!isint || n < 0 || n > (lua_Integer)kFooterMax)
      return luaL_error(L, "%s: lv and mp must be whole numbers 0-99999 or nil", fn);
    v[k] = (int32_t)n;
  }
  lm_charge(L, kGetCost);
  lua_pushboolean(L, menu_item_set(lm_of(L)->mod, MI_FOOTER, item, v[0] < 0 && v[1] < 0, v[0], v[1]));
  return 1;
}
// (an item value's id without the type table: a row only compares it)
#define BH_WITEM_ID(fn, w, out)                                                                           \
  {                                                                                                       \
    if (!bhfork::wasm_is_item(w)) m3ApiTrap(fn ": an item is a value of the import item, not a number");  \
    (out) = bhfork::wasm_item_id(w);                                                                      \
  }
#endif
static int api_item_text(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_item_label(L, MI_TEXT, "hod.item_text");
#endif
  uint16_t item = menu_item_arg(L, "hod.item_text");
  bool withdraw = lua_isnoneornil(L, 2);
  int isint = 0;
  lua_Integer id = withdraw ? 0 : lua_tointegerx(L, 2, &isint);
  if (!withdraw && (!isint || id < 0 || id > 0xFFFFFFFELL))
    return luaL_error(L, "hod.item_text: text_id must be a whole number 0-0xFFFFFFFE or nil");
  lm_charge(L, kGetCost);
  lua_pushboolean(L, menu_item_set(lm_of(L)->mod, MI_TEXT, item, withdraw, (int32_t)(uint32_t)id, 0));
  return 1;
}
static int api_item_name(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_item_label(L, MI_NAME, "hod.item_name");
#endif
  uint16_t item = menu_item_arg(L, "hod.item_name");
  if (lua_isnoneornil(L, 2)) {
    lm_charge(L, kGetCost);
    lua_pushboolean(L, menu_item_set(lm_of(L)->mod, MI_NAME, item, true, 0, 0));
    return 1;
  }
  if (lua_type(L, 2) == LUA_TSTRING) {
    size_t n = 0;
    const char* s = lua_tolstring(L, 2, &n);
    if (!item_name_ok(s, n))
      return luaL_error(L, "hod.item_name: a name string must be 1-63 characters, each 0x20-0x7E");
    lm_charge(L, kGetCost);
    lua_pushboolean(L, menu_item_set(lm_of(L)->mod, MI_NAME, item, false, 0, 1, s, n));
    return 1;
  }
  int isint = 0;
  lua_Integer id = lua_type(L, 2) == LUA_TNUMBER ? lua_tointegerx(L, 2, &isint) : 0;
  if (!isint || id < 0 || id > 0xFFFFFFFELL)
    return luaL_error(L, "hod.item_name: name must be a text id 0-0xFFFFFFFE, a string or nil");
  lm_charge(L, kGetCost);
  lua_pushboolean(L, menu_item_set(lm_of(L)->mod, MI_NAME, item, false, (int32_t)(uint32_t)id, 0));
  return 1;
}
static int api_menu_footer(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_menu_footer(L);
#endif
  uint16_t item = menu_item_arg(L, "hod.menu_footer");
  int32_t v[2] = {-1, -1};
  for (int k = 0; k < 2; k++) {
    if (lua_isnoneornil(L, 2 + k)) continue;
    int isint = 0;
    lua_Integer n = lua_tointegerx(L, 2 + k, &isint);
    if (!isint || n < 0 || n > (lua_Integer)kFooterMax)
      return luaL_error(L, "hod.menu_footer: lv and mp must be whole numbers 0-99999 or nil");
    v[k] = (int32_t)n;
  }
  lm_charge(L, kGetCost);
  bool withdraw = v[0] < 0 && v[1] < 0;
  lua_pushboolean(L, menu_item_set(lm_of(L)->mod, MI_FOOTER, item, withdraw, v[0], v[1]));
  return 1;
}
m3ApiRawFunction(wapi_item_text) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, item);
  m3ApiGetArg(int32_t, id);
#ifdef HOD_FORK_HOST   // (api 2: an item value, and the import text's answer or -1)
  if (wasm_api2(runtime)) {
    uint32_t it;
    BH_WITEM_ID("hod.item_text", item, it);
    if (id != -1 && !wasm_text_ok(*((WasmMod*)m3_GetUserData(runtime))->mod, (uint32_t)id)) m3ApiTrap("hod.item_text: a text is what the import text gives, or -1, not a number");
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
    m3ApiReturn(wm_keep(wm, [&] { return menu_item_set(wm->mod, MI_TEXT, it, id == -1, id, 0); }) ? 1 : 0);
  }
#endif
  if (item < 0 || (uint32_t)item > kMenuItemLast) m3ApiTrap("hod.item_text: item must be 0-8330");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_item_set(wm->mod, MI_TEXT, (uint16_t)item, id == -1, id, 0) ? 1 : 0);
}
#ifdef HOD_FORK_HOST
m3ApiRawFunction(wapi_item_text_str) {   // (api 2: item_text with a string, as Lua's hod.item_text; a negative length: the game's own)
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, item);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, sn);
  if (!wasm_api2(runtime)) m3ApiTrap("hod.item_text_str: for api 2 mods");
  uint32_t it;
  BH_WITEM_ID("hod.item_text_str", item, it);
  const size_t n = sn < 0 ? 0 : (size_t)sn;
  if (sn >= 0) {
    m3ApiCheckMem(s, n);
    if (!own_text_ok(s, n))
      m3ApiTrap("hod.item_text_str: a text is one character or more, UTF-8, with no control character but a line end");
  }
  if (!wm_pay(runtime, kGetCost + n / 16)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(wm_keep(wm, [&] { return sn < 0 ? menu_item_set(wm->mod, MI_TEXT, it, true, 0, 0) : menu_own_set(wm->mod, MI_TEXT, it, s, n); }) ? 1 : 0);
}
#endif
m3ApiRawFunction(wapi_menu_footer) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, item);
  m3ApiGetArg(int32_t, lv);
  m3ApiGetArg(int32_t, mp);
#ifdef HOD_FORK_HOST   // (api 2: an item value)
  if (wasm_api2(runtime)) {
    uint32_t it;
    BH_WITEM_ID("hod.menu_footer", item, it);
    if (lv < -1 || lv > (int32_t)kFooterMax || mp < -1 || mp > (int32_t)kFooterMax)
      m3ApiTrap("hod.menu_footer: lv and mp must be 0-99999 (-1 hidden)");
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
    m3ApiReturn(wm_keep(wm, [&] { return menu_item_set(wm->mod, MI_FOOTER, it, lv < 0 && mp < 0, lv, mp); }) ? 1 : 0);
  }
#endif
  if (item < 0 || (uint32_t)item > kMenuItemLast) m3ApiTrap("hod.menu_footer: item must be 0-8330");
  if (lv < -1 || lv > (int32_t)kFooterMax || mp < -1 || mp > (int32_t)kFooterMax)
    m3ApiTrap("hod.menu_footer: lv and mp must be 0-99999 (-1 hidden)");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_item_set(wm->mod, MI_FOOTER, (uint16_t)item, lv < 0 && mp < 0, lv, mp) ? 1 : 0);
}
m3ApiRawFunction(wapi_item_name) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, item);
  m3ApiGetArg(int32_t, id);
#ifdef HOD_FORK_HOST   // (api 2: an item value, and the import text's answer or -1)
  if (wasm_api2(runtime)) {
    uint32_t it;
    BH_WITEM_ID("hod.item_name", item, it);
    if (id != -1 && !wasm_text_ok(*((WasmMod*)m3_GetUserData(runtime))->mod, (uint32_t)id)) m3ApiTrap("hod.item_name: a text is what the import text gives, or -1, not a number");
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
    m3ApiReturn(wm_keep(wm, [&] { return menu_item_set(wm->mod, MI_NAME, it, id == -1, id, 0); }) ? 1 : 0);
  }
#endif
  if (item < 0 || (uint32_t)item > kMenuItemLast) m3ApiTrap("hod.item_name: item must be 0-8330");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_item_set(wm->mod, MI_NAME, (uint16_t)item, id == -1, id, 0) ? 1 : 0);
}
m3ApiRawFunction(wapi_item_name_text) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, item);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, sn);
#ifdef HOD_FORK_HOST   // (api 2: an item value; a string as Lua's hod.item_name)
  if (wasm_api2(runtime)) {
    uint32_t it;
    BH_WITEM_ID("hod.item_name_text", item, it);
    const size_t n = sn < 0 ? 0 : (size_t)sn;
    if (sn >= 0) {
      m3ApiCheckMem(s, n);
      if (!own_text_ok(s, n))
        m3ApiTrap("hod.item_name_text: a name is one character or more, UTF-8, with no control character but a line end");
    }
    if (!wm_pay(runtime, kGetCost + n / 16)) m3ApiTrap(wm_pay_trap(runtime));
    WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
    m3ApiReturn(wm_keep(wm, [&] { return sn < 0 ? menu_item_set(wm->mod, MI_NAME, it, true, 0, 0) : menu_own_set(wm->mod, MI_NAME, it, s, n); }) ? 1 : 0);
  }
#endif
  if (item < 0 || (uint32_t)item > kMenuItemLast) m3ApiTrap("hod.item_name_text: item must be 0-8330");
  if (sn >= 0) {
    if (sn > kItemNameBytes) m3ApiTrap("hod.item_name_text: a name must be 1-63 characters 0x20-0x7E");
    m3ApiCheckMem(s, (size_t)sn);
    if (!item_name_ok(s, (size_t)sn)) m3ApiTrap("hod.item_name_text: a name must be 1-63 characters 0x20-0x7E");
  }
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_item_set(wm->mod, MI_NAME, (uint16_t)item, sn < 0, 0, sn >= 0, sn >= 0 ? s : nullptr,
                            sn >= 0 ? (size_t)sn : 0) ? 1 : 0);
}

// ---- hod.menu_value (spec v0.38): the numbers of the status summary 8245D9A0's out block (0x60 bytes of floats,
// docs: work/api_plans_1206/MENU_VALUE_PLAN.md §2.1). Its callers (all menu code) show them on the status pages,
// clamped by the game (stats 0..999, resistances -999..999, HP/MP max 0..9999)
static const int32_t kMenuValueMax = 99999;
static const uint32_t kMenuValueChars = 16;
static const int kMenuValueWords = 24;   // (the block's words; word 23 (+0x5C, a 12th resistance) is never written)
enum MenuValueMode : int32_t { MV_SET = 0, MV_ADD = 1 };
struct MenuValueName {
  const char* name;
  uint8_t at, at2;   // the out block's word (offset / 4); at2: a second word (atk: both hands), 0xFF none
};
// Word 4 / 5 (+0x10 / +0x14): the getter 823E4348 returns +0x14 for hand 0 and +0x10 for hand 1; which is the right
// hand is not known [unchecked], so the names say "first / second slot". Resistances +0x30 + 4i in the enemy stats row's
// element order; poison (+0x50) and curse (+0x54) may be swapped [unchecked: kElementBits has curse before poison].
// INT +0x20 / CON +0x24 [unchecked in game: the status page draws +0x1C, +0x24, +0x20, +0x28, +0x2C as STR, CON, INT,
// MND, LCK].
static const MenuValueName kMenuValueNames[] = {
    {"hp", 0, 0xFF},           {"mp", 1, 0xFF},
    {"hp_max", 2, 0xFF},       {"mp_max", 3, 0xFF},
    {"atk", 4, 5},             {"atk1", 4, 0xFF},
    {"atk2", 5, 0xFF},         {"def", 6, 0xFF},
    {"str", 7, 0xFF},          {"int", 8, 0xFF},
    {"con", 9, 0xFF},          {"mnd", 10, 0xFF},
    {"lck", 11, 0xFF},         {"resist.slash", 12, 0xFF},
    {"resist.strike", 13, 0xFF}, {"resist.pierce", 14, 0xFF},
    {"resist.fire", 15, 0xFF}, {"resist.ice", 16, 0xFF},
    {"resist.lightning", 17, 0xFF}, {"resist.holy", 18, 0xFF},
    {"resist.dark", 19, 0xFF}, {"resist.poison", 20, 0xFF},
    {"resist.curse", 21, 0xFF}, {"resist.stone", 22, 0xFF},
};
static const int kMenuValueNameN = (int)(sizeof kMenuValueNames / sizeof kMenuValueNames[0]);
static_assert(kMenuValueNameN == 24 && kMenuValueChars << 8 < 0x10000, "menu_value rows' item packing");

// The name's index, -1 unknown
static int menu_value_name_of(const char* s, size_t n) {
  for (int i = 0; s && i < kMenuValueNameN; i++)
    if (strlen(kMenuValueNames[i].name) == n && !memcmp(kMenuValueNames[i].name, s, n)) return i;
  return -1;
}
static bool menu_value_set(const Mod* mod, uint32_t character, int name, bool withdraw, int32_t mode, int32_t value) {
  return menu_item_set(mod, MI_VALUE, (MenuItemKey)(character << 8 | (uint32_t)name), withdraw, value, mode);
}
// Applies the rows for character 1-16 to the block's words w (host floats), in load order (the lowest mod->index
// first; inside a mod the any-character row, then this character's; inside those by name, so "atk" goes before
// "atk1" / "atk2"): set replaces the number so far, add adds to it. Rows of mods that are off are skipped. *touched
// gets a bit per word written (a word that is not finite is left alone). false: nothing written.
static bool menu_value_apply(uint32_t character, float w[kMenuValueWords], uint32_t* touched) {
  *touched = 0;
  if (!char_num_ok(character, (int)kMenuValueChars) || !g_mitems_n.load(std::memory_order_relaxed)) return false;
  struct Row {
    uint32_t key;   // mod index << 16 | (own row) << 8 | name
    int32_t value, mode;
  };
  std::vector<Row> r;
  bool room = true;
  AcquireSRWLockShared(&g_mitems_lk);
  try {
    for (uint32_t own = 0; own < 2; own++)
      for (uint32_t name = 0; name < (uint32_t)kMenuValueNameN; name++)
        menu_rows_of(MI_VALUE, (own ? character : 0) << 8 | name, [&](uint32_t, MenuItemEntry& m) {
          if (!m.mod->off.load()) r.push_back({(uint32_t)m.mod->index << 16 | own << 8 | name, m.a, m.b});
        });
  } catch (...) {   // (no memory: the game's numbers)
    room = false;
  }
  ReleaseSRWLockShared(&g_mitems_lk);
  if (!room) return false;
  std::sort(r.begin(), r.end(), [](const Row& x, const Row& y) { return x.key < y.key; });
  for (size_t i = 0; i < r.size(); i++) {
    const MenuValueName& nm = kMenuValueNames[r[i].key & 0xFF];
    for (uint8_t at : {nm.at, nm.at2}) {
      if (at >= kMenuValueWords || !std::isfinite(w[at])) continue;
      w[at] = (float)(r[i].mode == MV_ADD ? (double)w[at] + r[i].value : (double)r[i].value);
      *touched |= 1u << at;
    }
  }
  return *touched != 0;
}

// A whole number -99999..99999 at idx (a Lua number only: a string is refused)
static bool menu_value_int(lua_State* L, int idx, int32_t* v) {
  int isint = 0;
  lua_Integer x = lua_type(L, idx) == LUA_TNUMBER ? lua_tointegerx(L, idx, &isint) : 0;
  if (!isint || x < -kMenuValueMax || x > kMenuValueMax) return false;
  *v = (int32_t)x;
  return true;
}
static int api_menu_value(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L) && !lua_isnoneornil(L, 3)) {   // (api 2: the third argument is who)
    const int id = lua_who(L, 3, "hod.menu_value");
    if (!id) return lm_charge(L, kGetCost), lua_pushboolean(L, 0), 1;   // (not there now: 0 would mean every character)
    lua_pushinteger(L, id);
    lua_replace(L, 3);
  }
#endif
  size_t sn = 0;
  const char* s = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, &sn) : nullptr;
  int name = menu_value_name_of(s, sn);
  if (name < 0)
    return luaL_error(L, "hod.menu_value: name must be one of hp, mp, hp_max, mp_max, atk, atk1, atk2, def, str, int, "
                         "con, mnd, lck, resist.<slash|strike|pierce|fire|ice|lightning|holy|dark|poison|curse|stone>");
  uint32_t character = 0;
  if (!lua_isnoneornil(L, 3)) {
    int isint = 0;
    lua_Integer ch = lua_type(L, 3) == LUA_TNUMBER ? lua_tointegerx(L, 3, &isint) : 0;
    if (!isint || !char_num_ok(ch, (int)kMenuValueChars))
      return luaL_error(L, "hod.menu_value: character must be a whole number 1-16" BH_OR_MOD_CHAR " or nil");
    character = (uint32_t)ch;
  }
  bool withdraw = lua_isnoneornil(L, 2), ok = withdraw;
  int32_t mode = MV_SET, value = 0;
  if (lua_type(L, 2) == LUA_TNUMBER) {
    ok = menu_value_int(L, 2, &value);
  } else if (lua_type(L, 2) == LUA_TTABLE) {
    lua_getfield(L, 2, "set");
    lua_getfield(L, 2, "add");
    bool has_set = !lua_isnil(L, -2), has_add = !lua_isnil(L, -1);
    if (has_set != has_add) mode = has_add ? MV_ADD : MV_SET, ok = menu_value_int(L, has_add ? -1 : -2, &value);
    lua_pop(L, 2);
  }
  if (!ok)
    return luaL_error(L, "hod.menu_value: value must be a whole number -99999..99999, {set = n}, {add = n} or nil");
  lm_charge(L, kGetCost);
  lua_pushboolean(L, menu_value_set(lm_of(L)->mod, character, name, withdraw, mode, value));
  return 1;
}
// WASM menu_value(name*, name_len, mode, value, character) -> i32: mode 0 set, 1 add, -1 withdraw (value ignored);
// character 0 every one, 1-16 one; 1 written, 0 no memory. A bad name, mode, value or character traps.
m3ApiRawFunction(wapi_menu_value) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, sn);
  m3ApiGetArg(int32_t, mode);
  m3ApiGetArg(int32_t, value);
  m3ApiGetArg(int32_t, ch);
  if (sn < 1 || sn > 32) m3ApiTrap("hod.menu_value: unknown name");
  m3ApiCheckMem(s, (size_t)sn);
  int name = menu_value_name_of(s, (size_t)sn);
  if (name < 0) m3ApiTrap("hod.menu_value: unknown name");
  if (mode < -1 || mode > 1) m3ApiTrap("hod.menu_value: mode must be 0 (set), 1 (add) or -1 (withdraw)");
  if (mode >= 0 && (value < -kMenuValueMax || value > kMenuValueMax))
    m3ApiTrap("hod.menu_value: value must be -99999..99999");
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime) && ch) {   // (api 2: ch is a character value; 0 every one)
    int place = 0;
    BH_WCHAR("hod.menu_value", ch, place);
    if (!(ch = bhfork::char_id_of_place(place))) {
      if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
      m3ApiReturn(0);
    }
  }
#endif
  if (ch && !char_num_ok(ch, (int)kMenuValueChars))
    m3ApiTrap("hod.menu_value: character must be 0 (every one) or 1-16" BH_OR_MOD_CHAR);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_value_set(wm->mod, (uint32_t)ch, name, mode < 0, mode < 0 ? MV_SET : mode, mode < 0 ? 0 : value)
                  ? 1 : 0);
}
