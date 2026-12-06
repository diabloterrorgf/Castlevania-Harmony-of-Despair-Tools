// bh_menudraw.h: the mods' own sprites on the menus (spec §5.9 `menu_draw`, v0.9 B / "Menus fully retained";
// spec v0.42 `menu_draw`, part 1: Character Select), included by bh_api.h inside namespace bh after bh_menuitems.h.
// Lua:
//   hod.menu_draw(sprite, frame, x, y, {screen, name, depth, scale_x, scale_y, angle, opacity, flip, tint, blend,
//                                       palette, pivot_x, pivot_y}) -> true / false
//     A retained row keyed by (mod, screen, name): drawn by the proxy each frame of that screen until it is withdrawn,
//     the mod goes off or its record is freed; a second call with the same key replaces it. Callable at any time
//     (load, stage_start, any event, the `menu` handler: animate by re-setting the row each `menu` event).
//     screen (required): a hod.menu_screens name or code. This build draws on "select" (Character Select) only: the
//     other screens raise ("not in this engine build"; part 2), "select-confirm" raises (an event, not a screen).
//     name: 1-31 bytes 0x21-0x7E, default "1". sprite: a hod.sprite value (hod.body_sprite's raise: no players in
//     menus). frame 0-65535 within the file's count. x, y: the menu's own pixels (integer, rounded as the game's own
//     menu draws pass them; origin top left, y down, 1920 x 1080 [unchecked: game check G1]). The options mean what
//     hod.draw's mean, same ranges (bh_draw_api.h lua_draw_opts); depth (-1e6..1e6) is added to the menu's own
//     sprite depth (it may go below it); list, relative, palette_of and layer raise (the row keeps the menu's own UI
//     render list).
//     false: the table is full (64 rows over the mods that are on; an off mod's rows are reused). Bad arguments raise.
//   hod.menu_draw(nil, {screen, name}) -> true: that row withdrawn (none there: true too).
//   hod.menu_draw_clear([screen]) -> count: this mod's rows withdrawn (on that screen, or on every screen).
//   hod.sprite_ready(sprite) answers for the menus too: the proxy loads a sprite that has a row on the shown screen
//   with the game's resource preload, as it does with the stage (features.h behaviour_menu_art).
// Any mod (not host-only); this machine's menus only, nothing is sent (the menus are not synchronised state).
// WASM: menu_draw(screen, name*, name_len, sprite, frame, f64 x, f64 y, flags, tint, f64 scale_x, f64 scale_y,
//   f64 angle, f64 opacity, palette, f64 depth) -> i32 (flags: bit 0 additive, bit 1 flipped; tint 0xRRGGBB; palette
//   -1 or 0-255; name_len 0: "1"; sprite < 0 withdraws the row; 1 / 0, a bad value traps);
//   menu_draw_clear(screen) -> i32 (screen -1: every screen; the count withdrawn).
#pragma once
// (included by bh_api.h inside namespace bh, after bh_menuitems.h)

static const int kMenuDrawMax = 64, kMenuDrawNameBytes = 31;
static const int kMenuDrawCost = 16;
struct MenuDrawRow {
  const Mod* mod;   // (null: free)
  uint8_t screen;
  char name[kMenuDrawNameBytes + 1];
  int8_t sprite;    // the engine index (bh_draw_api.h g_sprites)
  uint16_t frame;
  float x, y, scale_x, scale_y, angle, opacity, depth;   // (depth: added to the menu's own sprite depth)
  uint32_t tint;    // 0xRRGGBB
  int16_t pivot_x, pivot_y;
  int16_t palette;  // -1: row 0
  uint8_t blend, flip;
};
static MenuDrawRow g_mdraw[kMenuDrawMax];
static SRWLOCK g_mdraw_lk = SRWLOCK_INIT;
static std::atomic<int> g_mdraw_n{0};   // (rows in use: the menu hooks' quick out)

// The screens this build draws on (part 1: Character Select)
static bool menu_draw_screen_drawn(int s) { return s == MS_SELECT; }
static bool menu_draw_name_ok(const char* s, size_t n) {
  if (n < 1 || n > (size_t)kMenuDrawNameBytes) return false;
  for (size_t i = 0; i < n; i++)
    if ((uint8_t)s[i] < 0x21 || (uint8_t)s[i] > 0x7E) return false;
  return true;
}

// Set (r: the row's values; its mod, screen and name are the key) or withdraw. false: the table is full
static bool menu_draw_set(const MenuDrawRow& r, bool withdraw) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_mdraw_lk);
  MenuDrawRow* e = nullptr;
  for (MenuDrawRow& m : g_mdraw)
    if (m.mod == r.mod && m.screen == r.screen && !strcmp(m.name, r.name)) e = &m;
  if (withdraw) {
    if (e) e->mod = nullptr, g_mdraw_n.fetch_sub(1);
  } else {
    bool fresh = !e;
    for (int i = 0; i < kMenuDrawMax && !e; i++)
      if (!g_mdraw[i].mod) e = &g_mdraw[i];
    for (int i = 0; i < kMenuDrawMax && !e; i++)   // (full: a row of a mod that is off is never drawn again)
      if (g_mdraw[i].mod->off.load()) e = &g_mdraw[i], fresh = false;
    if (e) {
      if (fresh) g_mdraw_n.fetch_add(1);
      *e = r;
    } else {
      ok = false;
    }
  }
  ReleaseSRWLockExclusive(&g_mdraw_lk);
  return ok;
}
// This mod's rows on screen (-1: every screen) withdrawn: the count
static int menu_draw_clear(const Mod* mod, int screen) {
  int n = 0;
  AcquireSRWLockExclusive(&g_mdraw_lk);
  for (MenuDrawRow& m : g_mdraw)
    if (m.mod == mod && (screen < 0 || m.screen == screen)) m.mod = nullptr, g_mdraw_n.fetch_sub(1), n++;
  ReleaseSRWLockExclusive(&g_mdraw_lk);
  return n;
}
// A mod record going for good (bh_loader.h loaded_free)
static void menu_draws_drop(const Mod* mod) { menu_draw_clear(mod, -1); }

// The draw hook's copy of screen's rows of the mods that are on, in load order (a row's order among one mod's rows:
// the table's): the count, or -1 when a writer holds the table this instant (the hook then draws its last copy: it
// never waits on a mod)
static int menu_draw_snapshot(int screen, MenuDrawRow* out, int cap) {
  if (!g_mdraw_n.load(std::memory_order_relaxed)) return 0;
  if (!TryAcquireSRWLockShared(&g_mdraw_lk)) return -1;
  int n = 0;
  for (const MenuDrawRow& m : g_mdraw)
    if (m.mod && m.screen == screen && !m.mod->off.load() && n < cap) out[n++] = m;
  // (insertion sort by load order: a later mod draws later, over an earlier one. Under the lock: it reads each row's
  //  mod, which menu_draws_drop's exclusive take keeps alive until then; out's mod pointers are not read after this)
  for (int i = 1; i < n; i++)
    for (int k = i; k > 0 && out[k - 1].mod->index > out[k].mod->index; k--) std::swap(out[k - 1], out[k]);
  ReleaseSRWLockShared(&g_mdraw_lk);
  return n;
}

// --- Lua -----------------------------------------------------------------------------------------------------------------

// The screen of option table t (required): a hod.menu_screens name or code
static int lua_menu_draw_screen(lua_State* L, int t, const char* fn) {
  int s = -1;
  lua_getfield(L, t, "screen");
  if (lua_type(L, -1) == LUA_TSTRING) {
    s = menu_screen_of(lua_tostring(L, -1));
  } else if (lua_type(L, -1) == LUA_TNUMBER) {
    int isint = 0;
    lua_Integer v = lua_tointegerx(L, -1, &isint);
    s = isint && v >= 0 && v < MS_COUNT ? (int)v : -1;
  } else if (lua_isnil(L, -1)) {
    luaL_error(L, "%s: screen is required (a hod.menu_screens name or code)", fn);
  }
  lua_pop(L, 1);
  if (s < 0) luaL_error(L, "%s: screen must be a hod.menu_screens name or code", fn);
  if (s == MS_SELECT_CONFIRM) luaL_error(L, "%s: \"select-confirm\" is an event, not a screen", fn);
  return s;
}
// The row name of option table t into out (default "1")
static void lua_menu_draw_name(lua_State* L, int t, const char* fn, char* out) {
  out[0] = '1', out[1] = 0;
  if (lua_getfield(L, t, "name") != LUA_TNIL) {
    size_t n = 0;
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &n) : nullptr;
    if (!s || !menu_draw_name_ok(s, n)) luaL_error(L, "%s: name must be 1-31 bytes 0x21-0x7E", fn);
    memcpy(out, s, n);
    out[n] = 0;
  }
  lua_pop(L, 1);
}

static int api_menu_draw(lua_State* L) {
  const char* fn = "hod.menu_draw";
  Mod* mod = lm_of(L)->mod;
  MenuDrawRow r = {};
  r.mod = mod;
  if (lua_isnil(L, 1)) {   // (withdraw: menu_draw(nil, {screen, name}))
    luaL_checktype(L, 2, LUA_TTABLE);
    static const char* const kOk[] = {"screen", "name", nullptr};
    rl_keys(L, 2, fn, kOk, nullptr);
    r.screen = (uint8_t)lua_menu_draw_screen(L, 2, fn);
    lua_menu_draw_name(L, 2, fn, r.name);
    lm_charge(L, kGetCost);
    lua_pushboolean(L, menu_draw_set(r, true));
    return 1;
  }
  static const char* const kOk[] = {"screen", "name", "depth", "scale_x", "scale_y", "angle", "opacity", "flip", "tint",
                                    "blend", "palette", "pivot_x", "pivot_y", "list", "relative", "palette_of", "layer",
                                    nullptr};
  int isint = 0, nx = 0, ny = 0;
  lua_Integer id = lua_tointegerx(L, 1, &isint);
  if (isint && id >= kBodySpriteId && id < kBodySpriteId + kDrawOwners)
    return luaL_error(L, "%s: a body sprite can't be drawn on a menu (there are no players there)", fn);
  int g = isint ? sprite_of(*mod, id) : -1;
  if (g < 0) return luaL_error(L, "%s: not one of this mod's sprites (hod.sprite's result)", fn);
  lua_Integer f = lua_tointegerx(L, 2, &isint);
  if (!isint || !draw_frame_ok(g, f)) return luaL_error(L, "%s: frame must be one of the sprite's frames", fn);
  double x = lua_tonumberx(L, 3, &nx), y = lua_tonumberx(L, 4, &ny);
  if (!nx || !ny || !draw_finite(x, 1e7) || !draw_finite(y, 1e7)) return luaL_error(L, "%s: x and y must be numbers", fn);
  luaL_checktype(L, 5, LUA_TTABLE);   // (screen is required)
  rl_keys(L, 5, fn, kOk, nullptr);
  static const char* const kNot[] = {"list", "relative", "palette_of", "layer", nullptr};
  for (const char* const* k = kNot; *k; k++) {
    if (lua_getfield(L, 5, *k) != LUA_TNIL) luaL_error(L, "%s: '%s' is not for menus", fn, *k);
    lua_pop(L, 1);
  }
  int s = lua_menu_draw_screen(L, 5, fn);
  if (!menu_draw_screen_drawn(s))
    return luaL_error(L, "%s: screen \"%s\" is not in this engine build (only \"select\")", fn, kMenuScreens[s]);
  lua_menu_draw_name(L, 5, fn, r.name);
  DrawCmd c = draw_cmd(g, (uint32_t)f, x, y);
  lua_draw_opts(L, 5, fn, c, false);   // (hod.draw's options and ranges; list / relative / palette_of raised above)
  r.screen = (uint8_t)s;
  r.sprite = (int8_t)g;
  r.frame = (uint16_t)f;
  r.x = c.x, r.y = c.y, r.scale_x = c.scale_x, r.scale_y = c.scale_y, r.angle = c.angle, r.opacity = c.opacity;
  r.depth = std::isfinite(c.depth) ? c.depth : 0;
  r.tint = c.tint & 0xFFFFFF;
  r.pivot_x = (int16_t)c.pivot_x, r.pivot_y = (int16_t)c.pivot_y;
  r.palette = (int16_t)c.palette;
  r.blend = c.blend, r.flip = c.flip;
  lm_charge(L, kMenuDrawCost);
  lua_pushboolean(L, menu_draw_set(r, false));
  return 1;
}

static int api_menu_draw_clear(lua_State* L) {
  const char* fn = "hod.menu_draw_clear";
  int s = -1;
  if (lua_type(L, 1) == LUA_TSTRING) {
    s = menu_screen_of(lua_tostring(L, 1));
  } else if (lua_type(L, 1) == LUA_TNUMBER) {
    int isint = 0;
    lua_Integer v = lua_tointegerx(L, 1, &isint);
    s = isint && v >= 0 && v < MS_COUNT ? (int)v : -1;
  } else if (lua_isnoneornil(L, 1)) {
    s = -2;   // (every screen)
  }
  if (s == -1 || s == MS_SELECT_CONFIRM) return luaL_error(L, "%s: screen must be a hod.menu_screens screen or nil", fn);
  lm_charge(L, kGetCost);
  lua_pushinteger(L, menu_draw_clear(lm_of(L)->mod, s < 0 ? -1 : s));
  return 1;
}

// --- WebAssembly ---------------------------------------------------------------------------------------------------------

m3ApiRawFunction(wapi_menu_draw) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, screen);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, nlen);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(int32_t, tint);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  m3ApiGetArg(double, angle);
  m3ApiGetArg(double, opacity);
  m3ApiGetArg(int32_t, palette);
  m3ApiGetArg(double, depth);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (screen < 0 || screen >= MS_COUNT || screen == MS_SELECT_CONFIRM) m3ApiTrap("hod.menu_draw: not a menu screen");
  if (nlen < 0 || nlen > kMenuDrawNameBytes) m3ApiTrap("hod.menu_draw: name must be 1-31 bytes 0x21-0x7E");
  MenuDrawRow r = {};
  r.mod = wm->mod;
  r.screen = (uint8_t)screen;
  if (nlen) {
    m3ApiCheckMem(np, (size_t)nlen);
    if (!menu_draw_name_ok(np, (size_t)nlen)) m3ApiTrap("hod.menu_draw: name must be 1-31 bytes 0x21-0x7E");
    memcpy(r.name, np, (size_t)nlen);
  } else {
    r.name[0] = '1';
  }
  if (id < 0) {   // (withdraw)
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(menu_draw_set(r, true) ? 1 : 0);
  }
  if (id >= kBodySpriteId && id < kBodySpriteId + kDrawOwners)
    m3ApiTrap("hod.menu_draw: a body sprite can't be drawn on a menu");
  int g = sprite_of(*wm->mod, id);
  if (g < 0 || !draw_frame_ok(g, frame)) m3ApiTrap("hod.menu_draw: not one of this mod's sprites and frames");
  if (!menu_draw_screen_drawn(screen)) m3ApiTrap("hod.menu_draw: that screen is not in this engine build (only select)");
  if (!draw_finite(x, 1e7) || !draw_finite(y, 1e7) || !(sx >= 1.0 / 64 && sx <= 64) || !(sy >= 1.0 / 64 && sy <= 64) ||
      !draw_finite(angle, 1e6) || !(opacity >= 0 && opacity <= 1) || (flags & ~3) || tint < 0 || tint > 0xFFFFFF ||
      !draw_finite(depth, 1e6) || palette < -1 || palette > 255)
    m3ApiTrap("hod.menu_draw: a value out of range");
  if (!wm_pay(runtime, kMenuDrawCost)) m3ApiTrap(wm_pay_trap(runtime));
  r.sprite = (int8_t)g;
  r.frame = (uint16_t)frame;
  r.x = (float)x, r.y = (float)y, r.scale_x = (float)sx, r.scale_y = (float)sy, r.angle = (float)angle;
  r.opacity = (float)opacity, r.depth = (float)depth;
  r.tint = (uint32_t)tint;
  r.palette = (int16_t)palette;
  r.blend = flags & 1, r.flip = (flags >> 1) & 1;
  m3ApiReturn(menu_draw_set(r, false) ? 1 : 0);
}

m3ApiRawFunction(wapi_menu_draw_clear) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, screen);
  if (screen < -1 || screen >= MS_COUNT || screen == MS_SELECT_CONFIRM)
    m3ApiTrap("hod.menu_draw_clear: not a menu screen (-1: every screen)");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(menu_draw_clear(wm->mod, screen));
}
