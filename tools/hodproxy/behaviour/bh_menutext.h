// bh_menutext.h: retained menu text (spec §5.9 `hod.menu_text`, v0.9 "Menus fully retained"; DSS G7: the Martial
// Arts page's input rows first), included by bh_api.h inside namespace bh after bh_history.h. Lua:
//   hod.menu_text(slot, text) -> true / false: sets this mod's text for a menu slot until it is changed (text nil:
//     withdrawn). Retained: callable at any time (load, stage_start, a `menu` handler, any event); the game's own draw
//     of that slot shows it while the mod is on. false: the table is full (256 entries over all mods that are on; OpenHoD: any number).
//   Slots in this build: "martial.<art>" (art 0-63, decimal, no leading zeros): the input row of the Martial Arts page
//     entry of item 0x8AD + art (Dana's Tackle: art 11), set on the row's two text widgets after the page's own update
//     823ED2E0 (features.h behaviour_martial_rows). Text: at most 16 bytes, each 0x20-0x7E; "{attack}" is one byte, the
//     glyph of the button the save has for attack (the compiled row "345{attack}": the page font draws 3/4/5 as
//     down / down-forward / forward). A '{' that does not start "{attack}" raises; so do a longer text, another slot
//     name or a non-string.
//   Several mods setting one slot: the latest in load order that is on wins; a mod turned off stops showing its text.
// WASM: menu_text(slot*, slot_len, text*, text_len) -> i32 1 / 0 (text_len < 0: withdrawn; bad slot or text traps).
// OpenHoD, an api 2 mod: hod.menu_text(item, text), item a martial art (a value or a name), any art the mod can name;
// WASM: the slot is the art's name ("game:martial/<name>", a UUID or the mod's own; a value's: value_str(v, "uuid")).
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kMenuTextMax = 256, kMenuTextBytes = 16, kMartialArts = 64;
static const uint8_t kMenuTokAttack = 0x01;   // (stored for "{attack}")
static const uint16_t kMenuSlotMartial = 0x100;   // (slot ids: family << 8 | index)
#ifdef HOD_FORK_HOST   // (OpenHoD: an art past 63, or an extension item: art = its item id - 0x8AD, whatever the id)
typedef uint32_t MenuSlot;
#else
typedef uint16_t MenuSlot;
#endif
struct MenuTextEntry {
  const Mod* mod;   // (null: free)
  MenuSlot slot;
  uint8_t len;
  uint8_t text[kMenuTextBytes];
};
static Grow<MenuTextEntry, kMenuTextMax> g_mtext;   // (kMenuTextMax: the older proxy's; OpenHoD: any number)
static SRWLOCK g_mtext_lk = SRWLOCK_INIT;

// "martial.<art>" -> its slot id, or -1
static int menu_slot_of(const char* s, size_t n) {
  if (n < 9 || n > 10 || memcmp(s, "martial.", 8)) return -1;
  if (s[8] < '0' || s[8] > '9' || (n == 10 && (s[8] == '0' || s[9] < '0' || s[9] > '9'))) return -1;
  int art = n == 9 ? s[8] - '0' : (s[8] - '0') * 10 + (s[9] - '0');
  return art < kMartialArts ? kMenuSlotMartial + art : -1;
}
// The text with its tokens folded; the stored length, or -1 (a bad byte, a lone '{', more than 16)
static int menu_text_fold(const char* s, size_t n, uint8_t out[kMenuTextBytes]) {
  int len = 0;
  for (size_t i = 0; i < n; i++) {
    uint8_t c = (uint8_t)s[i];
    if (c == '{') {
      if (n - i < 8 || memcmp(s + i, "{attack}", 8)) return -1;
      c = kMenuTokAttack, i += 7;
    } else if (c < 0x20 || c > 0x7E) {
      return -1;
    }
    if (len == kMenuTextBytes) return -1;
    out[len++] = c;
  }
  return len;
}
// Sets (text) or withdraws (null) mod's text for slot; false when the table is full
static bool menu_text_set(const Mod* mod, MenuSlot slot, const uint8_t* text, int len) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_mtext_lk);
  MenuTextEntry* e = nullptr;
  for (MenuTextEntry& m : g_mtext)
    if (m.mod == mod && m.slot == slot) e = &m;
  if (!text) {
    if (e) e->mod = nullptr;
  } else {
    for (uint32_t i = 0; i < g_mtext.n && !e; i++)
      if (!g_mtext[i].mod) e = &g_mtext[i];
    if (!e) e = g_mtext.add();
    for (uint32_t i = 0; i < g_mtext.n && !e; i++)   // (full: a row of a mod that is off is never shown again)
      if (g_mtext[i].mod->off.load()) e = &g_mtext[i];
    if (e) {
      e->mod = mod, e->slot = slot, e->len = (uint8_t)len;
      memcpy(e->text, text, (size_t)len);
    } else {
      ok = false;
    }
  }
  ReleaseSRWLockExclusive(&g_mtext_lk);
  return ok;
}
// A mod record going for good (bh_loader.h loaded_free): its entries
static void menu_text_drop(const Mod* mod) {
  AcquireSRWLockExclusive(&g_mtext_lk);
  for (MenuTextEntry& m : g_mtext)
    if (m.mod == mod) m.mod = nullptr;
  ReleaseSRWLockExclusive(&g_mtext_lk);
}
// The Martial Arts row text for art (the latest mod in load order that is on), "{attack}" as attack_glyph,
// NUL-ended in out[17]; false when no mod has one
static bool menu_martial_text(int art, uint8_t attack_glyph, char out[kMenuTextBytes + 1]) {
#ifdef HOD_FORK_HOST   // (no end: only an api 2 mod has rows past 63)
  if (art < 0) return false;
#else
  if (art < 0 || art >= kMartialArts) return false;
#endif
  const MenuTextEntry* best = nullptr;
  MenuTextEntry copy;
  AcquireSRWLockShared(&g_mtext_lk);
  for (const MenuTextEntry& m : g_mtext)
    if (m.mod && m.slot == (MenuSlot)(kMenuSlotMartial + art) && !m.mod->off.load() && (!best || m.mod->index > best->mod->index))
      best = &m;
  if (best) copy = *best;
  ReleaseSRWLockShared(&g_mtext_lk);
  if (!best) return false;
  for (int i = 0; i < copy.len; i++) out[i] = copy.text[i] == kMenuTokAttack ? (char)attack_glyph : (char)copy.text[i];
  out[copy.len] = 0;
  return true;
}

#ifdef HOD_FORK_HOST
static const int kMartialType = 12;                // (the game's item type, kItemKindNames)
static const uint32_t kMartialFirstItem = 0x8AD;   // (its first id: features.h kBhMartialItem0)
// hod.menu_text(item, text): the row of a martial art, kept with api 1's "martial.<art>" rows (the same art: one row)
static int api2_menu_text(lua_State* L) {
  const char* fn = "hod.menu_text";
  const bhfork::ItemArg item = lua_item(L, 1, fn);
  if (item.type != kMartialType) return luaL_error(L, "%s: the item must be a martial art", fn);
  uint8_t text[kMenuTextBytes];
  int len = 0;
  const bool withdraw = lua_isnoneornil(L, 2);
  if (!withdraw) {
    if (lua_type(L, 2) != LUA_TSTRING) return luaL_error(L, "%s: the text must be a string or nil", fn);
    size_t n = 0;
    const char* s = lua_tolstring(L, 2, &n);
    len = menu_text_fold(s, n, text);
    if (len < 0) return luaL_error(L, "%s: the text is at most 16 bytes 0x20-0x7E ('{' only in \"{attack}\")", fn);
  }
  lm_charge(L, kGetCost + kValueCost);
  lua_pushboolean(L, menu_text_set(lm_of(L)->mod, kMenuSlotMartial + (item.id - kMartialFirstItem), withdraw ? nullptr : text, len));
  return 1;
}
#endif
static int api_menu_text(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_menu_text(L);
#endif
  size_t sn = 0, tn = 0;
  const char* s = luaL_checklstring(L, 1, &sn);
  int slot = menu_slot_of(s, sn);
  if (slot < 0) return luaL_error(L, "hod.menu_text: unknown slot '%s' (this build: \"martial.<art>\", art 0-63)", s);
  uint8_t text[kMenuTextBytes];
  int len = 0;
  if (!lua_isnoneornil(L, 2)) {
    if (lua_type(L, 2) != LUA_TSTRING) return luaL_error(L, "hod.menu_text: the text must be a string or nil");
    const char* t = lua_tolstring(L, 2, &tn);
    len = menu_text_fold(t, tn, text);
    if (len < 0)
      return luaL_error(L, "hod.menu_text: the text is at most 16 bytes 0x20-0x7E ('{' only in \"{attack}\")");
  }
  lm_charge(L, kGetCost);
  lua_pushboolean(L, menu_text_set(lm_of(L)->mod, (uint16_t)slot, lua_isnoneornil(L, 2) ? nullptr : text, len));
  return 1;
}
m3ApiRawFunction(wapi_menu_text) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, sn);
  m3ApiGetArgMem(const char*, t);
  m3ApiGetArg(int32_t, tn);
#ifdef HOD_FORK_HOST   // (api 2: the slot is a martial art's name)
  if (wasm_api2(runtime)) {
    if (sn < 0) m3ApiTrap("hod.menu_text: negative name length");
    m3ApiCheckMem(s, (size_t)sn);
    WasmMod* wm2 = (WasmMod*)m3_GetUserData(runtime);
    const uint32_t id = item_named(*wm2->mod, s, (size_t)sn);
    if (!id) m3ApiTrap("hod.menu_text: no item has that name");
    bhfork::ItemArg item;
    if (!bhfork::item_arg_of(id, &item)) m3ApiTrap("hod.menu_text: the game's item table can't be read now");
    if (item.type != kMartialType) m3ApiTrap("hod.menu_text: the item must be a martial art");
    uint8_t folded[kMenuTextBytes];
    int n = 0;
    if (tn >= 0) {
      m3ApiCheckMem(t, (size_t)tn);
      n = menu_text_fold(t, (size_t)tn, folded);
      if (n < 0) m3ApiTrap("hod.menu_text: bad text");
    }
    if (!wm_pay(runtime, kGetCost + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(menu_text_set(wm2->mod, kMenuSlotMartial + (id - kMartialFirstItem), tn >= 0 ? folded : nullptr, n) ? 1 : 0);
  }
#endif
  if (sn < 0 || sn > 16) m3ApiTrap("hod.menu_text: unknown slot");
  m3ApiCheckMem(s, (size_t)sn);
  int slot = menu_slot_of(s, (size_t)sn);
  if (slot < 0) m3ApiTrap("hod.menu_text: unknown slot");
  uint8_t text[kMenuTextBytes];
  int len = 0;
  if (tn >= 0) {
    if (tn > 128) m3ApiTrap("hod.menu_text: bad text");
    m3ApiCheckMem(t, (size_t)tn);
    len = menu_text_fold(t, (size_t)tn, text);
    if (len < 0) m3ApiTrap("hod.menu_text: bad text");
  }
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_text_set(wm->mod, (uint16_t)slot, tn >= 0 ? text : nullptr, len) ? 1 : 0);
}
