// bh_menupal.h: hod.menu_palette (spec "v0.43: hod.menu_palette", MENU_PALETTE_PLAN.md), included by bh_api.h inside
// namespace bh after bh_character_api.h. Which row of a host character's own palette bank (its c_*.col, as the
// package built it) its body sprite uses in this machine's menus, per costume. Lua:
//   hod.menu_palette(costume, row [, character]) -> true: costume 0-7 (the game's costume index: the row the menus draw
//     the body with), row 0-255 (nil: withdrawn, the game's own row), character a name from the mod's `character`
//     lines (left out: the mod's only host character). Retained: callable at any time (load, stage_start, a `menu`
//     handler, any event). Raises for a mod with no host character, a character that is none of the mod's or left out
//     when it has several, a costume or row that is not a whole number in range.
//   The character data entry's "menu_palettes": {"0": 40, ...} (costume -> row) fills the same table at load.
// WASM: menu_palette(costume, row, character*, character_len) -> i32 1 (row -1: withdrawn; character_len 0: the mod's
//   only host character; anything else bad traps).
// The game side (features.h behaviour_palette_lookup, the palette lookup 823D7170, and behaviour_select_draw's preview
// capture): while no stage runs, a body sprite of a host seat (by its name hash at +8, or Character Select's preview
// sprite of the record under the cursor) with a set row for its costume (+0x55) gets that row's V coordinate. Nothing
// is written to the sprite or the save; nothing is sent. A mod that goes off: the game's rows again (reads only).
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kMenuPalCostumes = 8;
#ifndef HOD_FORK_HOST
// Per seat (12-15), per costume: the row + 1 (0: the game's own); the mod that set them (one mod per seat: the loader
// refuses a seat two mods name)
static std::atomic<uint16_t> g_menupal_rows[kMaxHostChars][kMenuPalCostumes];
static std::atomic<const Mod*> g_menupal_mod[kMaxHostChars];
#endif
static std::atomic<bool> g_menupal_any{false};      // (a row was ever set: the hook's fast path)
static std::atomic<bool> g_wants_menupal{false};    // (set at load: a mod names or imports menu_palette, or has the
                                                    //  data form; the palette lookup hook is installed at boot)

// FNV-1 as the game's name hash (825BFF28)
static uint32_t menupal_fnv1(const char* s) {
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
  return h;
}
#ifdef HOD_FORK_HOST
// OpenHoD: a UUID character's body is data/opd/player/c/p_c<TAG>.opd (chars/modules.cpp NamesOf; the tag its voice tag
// without the "C"): the stem and "c/<stem>", as for the seats below. Only the characters with rows are listed here, at
// the first one set. Read lock-free by the palette lookup, so in blocks that never move (bh_stable.h); any number.
struct MenuPalBody {
  std::atomic<HostChar*> c;   // (null: free)
  std::atomic<uint32_t> h[2];
};
static Stable<MenuPalBody> g_menupal_body;
static std::atomic<uint32_t> g_menupal_nbody{0};   // (elements made; a freed one is used again)
static void menupal_uuid_body(HostChar& c) {
  char tag[10], a[16], b[24];
  bhfork::voice_tag(c.uuid, tag);
  snprintf(a, sizeof a, "p_c%s", tag + 1);
  snprintf(b, sizeof b, "c/%s", a);
  static SRWLOCK lk = SRWLOCK_INIT;
  AcquireSRWLockExclusive(&lk);
  MenuPalBody* e = nullptr;
  bool have = false;
  const uint32_t n = g_menupal_nbody.load(std::memory_order_relaxed);
  for (uint32_t i = 0; i < n; i++) {
    MenuPalBody& x = g_menupal_body[i];
    const HostChar* o = x.c.load(std::memory_order_acquire);
    have = have || o == &c;
    if (!o && !e) e = &x;
  }
  const bool fresh = !have && !e;
  if (fresh) e = g_menupal_body.at(n);
  if (!have && e) {
    e->h[0].store(menupal_fnv1(a)), e->h[1].store(menupal_fnv1(b));
    e->c.store(&c, std::memory_order_release);
    if (fresh) g_menupal_nbody.store(n + 1, std::memory_order_release);
  }
  ReleaseSRWLockExclusive(&lk);
}
static int menupal_uuid_seat_of_hash(uint32_t h) {
  for (uint32_t i = 0, n = g_menupal_nbody.load(std::memory_order_acquire); i < n; i++) {
    MenuPalBody& e = g_menupal_body[i];
    const HostChar* c = e.c.load(std::memory_order_acquire);
    if (c && (h == e.h[0].load() || h == e.h[1].load()) && c->seat) return c->seat;
  }
  return -1;
}
#endif
// The seat whose host body sprite has this name hash, or -1: the stem "p_ch<seat>" (chost<seat>/p_ch<seat>.opd).
// [unchecked] whether +8 hashes the stem or "chost<seat>/p_ch<seat>": both are matched (Nathan's p_nathan is the stem)
static int menupal_seat_of_hash(uint32_t h) {
  static uint32_t hashes[kMaxHostChars][2];
  static std::atomic<bool> ready{false};
  if (!ready.load(std::memory_order_acquire)) {   // (the same values from any thread: a race writes them twice)
    for (int i = 0; i < kMaxHostChars; i++) {
      char a[16], b[24];
      snprintf(a, sizeof a, "p_ch%d", kFirstHostSeat + i);
      snprintf(b, sizeof b, "chost%d/p_ch%d", kFirstHostSeat + i, kFirstHostSeat + i);
      hashes[i][0] = menupal_fnv1(a), hashes[i][1] = menupal_fnv1(b);
    }
    ready.store(true, std::memory_order_release);
  }
  for (int i = 0; i < kMaxHostChars; i++)
    if (h == hashes[i][0] || h == hashes[i][1]) return kFirstHostSeat + i;
#ifdef HOD_FORK_HOST
  return menupal_uuid_seat_of_hash(h);
#else
  return -1;
#endif
}

#ifdef HOD_FORK_HOST
// OpenHoD: the rows are the character's own (HostChar::menupal), not its seat's: a UUID character may have no seat yet
// when its mod loads, and any number of characters have rows.
static_assert(sizeof HostChar::menupal / sizeof(std::atomic<uint16_t>) == kMenuPalCostumes, "HostChar::menupal");
struct LoadedMod;
static HostChar* char_of_seat(int seat, LoadedMod** out);   // (bh_character.h)
static bool char_seat_off(int seat);
static void menu_palette_put(const Mod*, HostChar& c, int costume, int row) {
  if (costume < 0 || costume >= kMenuPalCostumes) return;
  c.menupal[costume].store(row < 0 ? 0 : (uint16_t)(row + 1), std::memory_order_release);
  if (row < 0) return;
  if (c.uuid[0]) menupal_uuid_body(c);
  g_menupal_any.store(true, std::memory_order_release);
}
static void menu_palette_drop(const Mod* mod) {   // (a mod record going for good: its characters with it)
  for (uint32_t k = 0, n = g_menupal_nbody.load(std::memory_order_acquire); k < n; k++) {
    MenuPalBody& e = g_menupal_body[k];
    const HostChar* c = e.c.load(std::memory_order_acquire);
    for (int i = 0; c && i < mod->nchars; i++)
      if (c == &mod->chars[i]) e.c.store(nullptr, std::memory_order_release);
  }
}
#else
// Sets (row 0-255) or withdraws (row -1) mod's row for a seat's costume
static void menu_palette_set(const Mod* mod, int seat, int costume, int row) {
  if (seat < kFirstHostSeat || seat >= kFirstHostSeat + kMaxHostChars || costume < 0 || costume >= kMenuPalCostumes)
    return;
  int s = seat - kFirstHostSeat;
  if (g_menupal_mod[s].load(std::memory_order_acquire) != mod) {   // (a seat that was another mod record's: its rows go)
    for (auto& r : g_menupal_rows[s]) r.store(0, std::memory_order_relaxed);
    g_menupal_mod[s].store(mod, std::memory_order_release);
  }
  g_menupal_rows[s][costume].store(row < 0 ? 0 : (uint16_t)(row + 1), std::memory_order_release);
  if (row >= 0) g_menupal_any.store(true, std::memory_order_release);
}
// A mod record going for good (bh_loader.h loaded_free): its seats' rows
static void menu_palette_drop(const Mod* mod) {
  for (int s = 0; s < kMaxHostChars; s++)
    if (g_menupal_mod[s].load(std::memory_order_acquire) == mod) {
      for (auto& r : g_menupal_rows[s]) r.store(0, std::memory_order_relaxed);
      g_menupal_mod[s].store(nullptr, std::memory_order_release);
    }
}
static void menu_palette_put(const Mod* mod, HostChar& c, int costume, int row) {
  menu_palette_set(mod, c.seat, costume, row);
}
#endif
// The hook's fast path: has any mod ever set a row
static bool menu_palette_on() { return g_menupal_any.load(std::memory_order_acquire); }
// The lookup hook's first test: a row was set and no stage runs (two atomic loads)
static bool menu_palette_live() { return menu_palette_on() && !g_stage_live.load(std::memory_order_acquire); }
// The row for a seat's costume: the owning mod on, a row set; false: the game's own
static bool menu_palette_row(int seat, int costume, int* row) {
#ifdef HOD_FORK_HOST
  const HostChar* c = costume >= 0 && costume < kMenuPalCostumes ? char_of_seat(seat, nullptr) : nullptr;
  uint16_t v = c ? c->menupal[costume].load(std::memory_order_acquire) : 0;
  if (!v || char_seat_off(seat)) return false;
#else
  if (seat < kFirstHostSeat || seat >= kFirstHostSeat + kMaxHostChars || costume < 0 || costume >= kMenuPalCostumes)
    return false;
  int s = seat - kFirstHostSeat;
  const Mod* m = g_menupal_mod[s].load(std::memory_order_acquire);
  if (!m || m->off.load()) return false;
  uint16_t v = g_menupal_rows[s][costume].load(std::memory_order_acquire);
  if (!v) return false;
#endif
  *row = v - 1;
  return true;
}
// The palette lookup's answer (features.h behaviour_palette_lookup): a sprite whose name hash is a host seat's body,
// or Character Select's captured preview (preview_seat, -1: not the preview), in costume (its +0x55); never while a
// stage runs (the stage body keeps hod.body_override's rules). false: the game's own row
static bool menu_palette_answer(uint32_t name_hash, int preview_seat, uint32_t costume, int* row) {
  if (!menu_palette_live() || costume >= (uint32_t)kMenuPalCostumes)
    return false;
  int seat = preview_seat >= 0 ? preview_seat : menupal_seat_of_hash(name_hash);
  return seat >= 0 && menu_palette_row(seat, (int)costume, row);
}
// Has the seat any row set (Character Select's preview capture: only then)
static bool menu_palette_seat_set(int seat) {
#ifdef HOD_FORK_HOST
  const HostChar* c = menu_palette_on() ? char_of_seat(seat, nullptr) : nullptr;
  if (!c || char_seat_off(seat)) return false;
  for (const auto& r : c->menupal)
    if (r.load(std::memory_order_relaxed)) return true;
  return false;
#else
  if (!menu_palette_on() || seat < kFirstHostSeat || seat >= kFirstHostSeat + kMaxHostChars) return false;
  int s = seat - kFirstHostSeat;
  const Mod* m = g_menupal_mod[s].load(std::memory_order_acquire);
  if (!m || m->off.load()) return false;
  for (const auto& r : g_menupal_rows[s])
    if (r.load(std::memory_order_relaxed)) return true;
  return false;
#endif
}

// The character entry's "menu_palettes" {"<costume 0-7>": row 0-255, ...} (char_config, at load): false and *why on a
// shape the Mod Loader never writes
static bool char_menu_palettes(Mod& m, HostChar& c, uint32_t mp, char* why, size_t whyn) {
  const DataSet* ds = m.data;
  if (dn_type(ds->nodes[mp]) == DT_NULL) return true;
  bool ok = dn_type(ds->nodes[mp]) == DT_OBJ;
  int rows[kMenuPalCostumes];
  for (int& r : rows) r = -1;
  for (uint32_t k = 0; ok && k < ds->nodes[mp].u.b; k++) {
    uint32_t x = ds->kids[ds->nodes[mp].u.a + k], kn = 0;
    const char* ks = ds_str(ds, ds->nodes[x].key, &kn);
    double v;
    ok = kn == 1 && ks[0] >= '0' && ks[0] < '0' + kMenuPalCostumes && ds_number_of(ds, x, &v) && v == std::floor(v) &&
         v >= 0 && v <= 255;
    if (ok) rows[ks[0] - '0'] = (int)v;
  }
  if (!ok) {
    snprintf(why, whyn, "character %s: \"menu_palettes\" must be {\"<costume 0-7>\": <row 0-255>, ...}", c.name);
    return false;
  }
  for (int k = 0; k < kMenuPalCostumes; k++)
    if (rows[k] >= 0) menu_palette_put(&m, c, k, rows[k]);
  g_wants_menupal.store(true);
  return true;
}

// The mod's host character named s (n bytes; n 0: its only one), or null and *why
static HostChar* menupal_char(Mod& m, const char* s, size_t n, const char** why) {
  if (!m.nchars) return *why = "this mod has no host character (behaviour.txt character lines)", nullptr;
  if (!n) {
    if (m.nchars == 1) return &m.chars[0];
    return *why = "this mod has several host characters: name one", nullptr;
  }
  for (int i = 0; i < m.nchars; i++)
    if (strlen(m.chars[i].name) == n && !memcmp(m.chars[i].name, s, n)) return &m.chars[i];
  return *why = "not one of this mod's host characters", nullptr;
}

static int api_menu_palette(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L) && !lua_isnoneornil(L, 3)) lua_own_char_name(L, 3, "hod.menu_palette");   // (api 2: a value or a name)
#endif
  Mod& m = *lm_of(L)->mod;
  int isint = 0;
  lua_Integer costume = lua_type(L, 1) == LUA_TNUMBER ? lua_tointegerx(L, 1, &isint) : 0;
  if (!isint || costume < 0 || costume >= kMenuPalCostumes)
    return luaL_error(L, "hod.menu_palette: costume must be a whole number 0-7");
  lua_Integer row = -1;
  if (!lua_isnoneornil(L, 2)) {
    row = lua_type(L, 2) == LUA_TNUMBER ? lua_tointegerx(L, 2, &isint) : 0;
    if (!isint || row < 0 || row > 255) return luaL_error(L, "hod.menu_palette: row must be a whole number 0-255 or nil");
  }
  size_t n = 0;
  const char* s = nullptr;
  if (!lua_isnoneornil(L, 3)) {
    if (lua_type(L, 3) != LUA_TSTRING) return luaL_error(L, "hod.menu_palette: character must be a name string");
    s = lua_tolstring(L, 3, &n);
    if (!n) return luaL_error(L, "hod.menu_palette: '' is not one of this mod's host characters");
  }
  const char* why = nullptr;
  HostChar* c = menupal_char(m, s, n, &why);
  if (!c) return s ? luaL_error(L, "hod.menu_palette: '%s' is %s", s, why) : luaL_error(L, "hod.menu_palette: %s", why);
  lm_charge(L, kGetCost);
  menu_palette_put(&m, *c, (int)costume, (int)row);
  lua_pushboolean(L, 1);
  return 1;
}
m3ApiRawFunction(wapi_menu_palette) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, costume);
  m3ApiGetArg(int32_t, row);
  m3ApiGetArgMem(const char*, s);
  m3ApiGetArg(int32_t, sn);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (costume < 0 || costume >= kMenuPalCostumes) m3ApiTrap("hod.menu_palette: costume must be 0-7");
  if (row < -1 || row > 255) m3ApiTrap("hod.menu_palette: row must be 0-255 (-1: withdrawn)");
  if (sn < 0 || sn > 40) m3ApiTrap("hod.menu_palette: not one of this mod's host characters");
  if (sn) m3ApiCheckMem(s, (size_t)sn);
  const char* why = nullptr;
  HostChar* c = menupal_char(*wm->mod, s, (size_t)sn, &why);
  if (!c) m3ApiTrap(!wm->mod->nchars ? "hod.menu_palette: this mod has no host character"
                    : sn ? "hod.menu_palette: not one of this mod's host characters"
                         : "hod.menu_palette: this mod has several host characters: name one");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  menu_palette_put(wm->mod, *c, costume, row);
  m3ApiReturn(1);
}
