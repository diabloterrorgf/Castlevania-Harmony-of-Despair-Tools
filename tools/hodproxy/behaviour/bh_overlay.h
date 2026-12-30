// bh_overlay.h: hod.overlay, a script's draws on the proxy's own overlay layer (2026-12-12; ovl_list.h, drawn by
// ovl_d3d12.h at present time). Included by bh_api.h inside namespace bh after bh_debugdraw.h. Lua only (no WASM
// import yet). For debug overlays (the Hitbox overlay's collision and AI layers): lines and letters are drawn in back
// buffer pixels over the finished picture, so they stay sharp at every camera zoom and back buffer size, and never use
// the mod's sprites or its 512 draws a frame.
//   hod.overlay.ready() -> bool: the layer is drawn now (a D3D12 swap chain hooked and presenting, HOD_OVERLAY not 0);
//     false: draw with hod.draw / hod.draw_quads instead (an older proxy has no hod.overlay at all).
//   hod.overlay.quads(verts [, opts]) -> bool: solid quads, 4 vertices each (top-left, top-right, bottom-right,
//     bottom-left; any convex four corners), each {x, y, u, v, color} as hod.draw_quads' (u, v ignored) or {x, y,
//     color}; color 0xAARRGGBB (alpha 0 invisible; default opaque white). At most 16384 quads a frame in all.
//   hod.overlay.text(x, y, str [, opts]) -> bool: str (printable ASCII, at most 128 characters) with its top-left at
//     x, y. opts.color 0xRRGGBB or 0xAARRGGBB (default white), opts.size 0.25-16 (1280x720 screen pixels a 5x7 font
//     pixel, default 1; it never changes with the zoom), opts.style "collision" (default), "ai" or "panel": the font
//     and size percent the player chose for it (ovl_font.h, the Mod Loader's Settings), opts.outline true: a black
//     ring round the letters (the "outlined" font always has one). At most 1024 texts a frame in all.
//   hod.overlay.text_width(str [, opts]) -> width, line: str's width in 1280x720 screen pixels as text draws it
//     (opts.size, opts.style; a Windows font: from its advances, near enough for a layout) and the font's line to line
//     height in the same pixels (2026-12-12: a layout spaces its rows by it, a proportional font being taller for its
//     width than the pixel fonts).
//   opts.space (quads, text): "world" (default: stage pixels, y down) or "screen" (a 1280x720 view of this machine's
//     camera). World points are placed with the camera the game draws the frame with.
// Like every draw a call lasts one frame: call it each frame (any handler; the lists are by the engine's frame). The
// frame's list is drawn once a player's update ends (ovl::publish from ev_draws_publish); nothing for 2 frames, or no
// publish for 250 ms: the layer is empty.
#pragma once
// (ovl_list.h: included by bh_api.h before namespace bh)

static const int kOverlayTextCost = 16;   // (instructions a text: + 1 a character)

static bool ov_space(lua_State* L, int t, const char* fn) {
  bool screen = false;
  if (lua_getfield(L, t, "space") != LUA_TNIL) {
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(s, "screen")) screen = true;
    else if (strcmp(s, "world")) luaL_error(L, "%s: space is \"world\" or \"screen\"", fn);
  }
  lua_pop(L, 1);
  return screen;
}
static int ov_style(lua_State* L, int t, const char* fn) {
  int st = ovl::ST_COLLISION;
  if (lua_getfield(L, t, "style") != LUA_TNIL) {
    size_t n = 0;
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &n) : "";
    st = ovl::style_id(s, n);
    if (st < 0) luaL_error(L, "%s: style is \"collision\", \"ai\" or \"panel\"", fn);
  }
  lua_pop(L, 1);
  return st;
}
static uint32_t ov_color(lua_State* L, int idx, const char* fn) {
  int isint = 0;
  lua_Integer c = lua_tointegerx(L, idx, &isint);
  if (!isint || c < 0 || c > 0xFFFFFFFFll) luaL_error(L, "%s: color is 0xRRGGBB or 0xAARRGGBB", fn);
  return c > 0xFFFFFF ? (uint32_t)c : 0xFF000000u | (uint32_t)c;
}

static const char* const kOverlayFull = ovl::kListTexts == INT32_MAX ? "hod.overlay: no memory for more this frame: later ones refused"
    : "hod.overlay: the layer's list is full this frame (16384 quads, 1024 texts): later ones refused";

static int api_overlay_ready(lua_State* L) {
  lua_pushboolean(L, ovl::layer_live());
  return 1;
}

static int api_overlay_quads(lua_State* L) {
  const char* fn = "hod.overlay.quads";
  static const char* const kOk[] = {"space", nullptr};
  luaL_checktype(L, 1, LUA_TTABLE);
  bool screen = false;
  if (!lua_isnoneornil(L, 2)) {
    luaL_checktype(L, 2, LUA_TTABLE);
    rl_keys(L, 2, fn, kOk, nullptr);
    screen = ov_space(L, 2, fn);
  }
  lua_Integer n = luaL_len(L, 1);
  if (n % 4 || n > (lua_Integer)ovl::kListQuads * 4)
    return luaL_error(L, "%s: verts must hold 4, 8, ... vertices (at most %d)", fn, ovl::kListQuads * 4);
  if (!n) return lua_pushboolean(L, 1), 1;
  lm_charge(L, kDrawCost + 2 * (size_t)n);
  ovl::LQuad* q = (ovl::LQuad*)lua_newuserdatauv(L, sizeof(ovl::LQuad) * (size_t)(n / 4), 0);   // (the collector frees it)
  for (lua_Integer i = 1; i <= n; i++) {
    if (lua_geti(L, 1, i) != LUA_TTABLE) return luaL_error(L, "%s: vertex %d must be {x, y [, u, v], color}", fn, (int)i);
    lua_Integer len = luaL_len(L, -1);
    double e[2];
    for (int k = 0; k < 2; k++) {
      lua_geti(L, -1, k + 1);
      int isnum = 0;
      e[k] = lua_tonumberx(L, -1, &isnum);
      if (!isnum || !draw_finite(e[k], 1e7)) return luaL_error(L, "%s: vertex %d: x and y must be numbers", fn, (int)i);
      lua_pop(L, 1);
    }
    uint32_t col = 0xFFFFFFFFu;
    if (lua_geti(L, -1, len >= 5 ? 5 : len == 3 ? 3 : 0) != LUA_TNIL) {   // ({x, y, u, v}: no color, white)
      int isint = 0;
      lua_Integer cv = lua_tointegerx(L, -1, &isint);
      if (!isint || cv < 0 || cv > 0xFFFFFFFFll) return luaL_error(L, "%s: vertex %d: color 0xAARRGGBB", fn, (int)i);
      col = (uint32_t)cv;
    }
    lua_pop(L, 2);
    ovl::LQuad& d = q[(i - 1) / 4];
    int k = (int)((i - 1) % 4);
    d.x[k] = (float)e[0], d.y[k] = (float)e[1];
    if (k == 0) d.col = col, d.screen = screen ? 1 : 0;
  }
  bool ok = ovl::add_quads(g_frame_no.load(std::memory_order_relaxed), q, (int)(n / 4));
  if (!ok) mod_limit(*lm_of(L)->mod, LIM_DRAWS, kOverlayFull);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_overlay_text(lua_State* L) {
  const char* fn = "hod.overlay.text";
  static const char* const kOk[] = {"color", "size", "style", "outline", "space", nullptr};
  int nx = 0, ny = 0;
  double x = lua_tonumberx(L, 1, &nx), y = lua_tonumberx(L, 2, &ny);
  if (!nx || !ny || !draw_finite(x, 1e7) || !draw_finite(y, 1e7)) return luaL_error(L, "%s: x and y must be numbers", fn);
  size_t n = 0;
  const char* s = luaL_checklstring(L, 3, &n);
  ovl::LText t = {};
  t.x = (float)x, t.y = (float)y, t.size = 1, t.col = 0xFFFFFFFFu, t.style = ovl::ST_COLLISION;
  if (!lua_isnoneornil(L, 4)) {
    luaL_checktype(L, 4, LUA_TTABLE);
    rl_keys(L, 4, fn, kOk, nullptr);
    t.screen = ov_space(L, 4, fn) ? 1 : 0;
    t.style = (uint8_t)ov_style(L, 4, fn);
    double sz = 1;
    if (rl_num(L, 4, "size", 0.25, 16, fn, &sz)) t.size = (float)sz;
    if (lua_getfield(L, 4, "color") != LUA_TNIL) t.col = ov_color(L, -1, fn);
    lua_pop(L, 1);
    lua_getfield(L, 4, "outline");
    t.ring = lua_toboolean(L, -1) ? 1 : 0;
    lua_pop(L, 1);
  }
  if (n > (size_t)ovl::kTextMax) n = ovl::kTextMax;
  lm_charge(L, kOverlayTextCost + n);
  size_t k = 0;
  for (size_t i = 0; i < n; i++) {
    unsigned char c = (unsigned char)s[i];
    t.s[k++] = (char)(c >= 32 && c < 127 ? c : '?');
  }
  t.n = (uint8_t)k;
  bool ok = !k || ovl::add_text(g_frame_no.load(std::memory_order_relaxed), t);
  if (!ok) mod_limit(*lm_of(L)->mod, LIM_DRAWS, kOverlayFull);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_overlay_text_width(lua_State* L) {
  const char* fn = "hod.overlay.text_width";
  static const char* const kOk[] = {"size", "style", "outline", "color", "space", nullptr};
  size_t n = 0;
  const char* s = luaL_checklstring(L, 1, &n);
  double size = 1;
  int st = ovl::ST_COLLISION;
  if (!lua_isnoneornil(L, 2)) {
    luaL_checktype(L, 2, LUA_TTABLE);
    rl_keys(L, 2, fn, kOk, nullptr);
    st = ov_style(L, 2, fn);
    rl_num(L, 2, "size", 0.25, 16, fn, &size);
  }
  if (n > (size_t)ovl::kTextMax) n = ovl::kTextMax;
  lm_charge(L, kOverlayTextCost + n);
  double line = 0;
  lua_pushnumber(L, ovl::text_width_screen(ovl::styles()[st], size, s, n, ovl::g_bb_w.load(), ovl::g_bb_h.load(), &line));
  lua_pushnumber(L, line);
  return 2;
}

static void overlay_api_register(lua_State* L) {   // (the hod table on top)
  static const luaL_Reg kOverlay[] = {{"ready", api_overlay_ready}, {"quads", api_overlay_quads},
                                      {"text", api_overlay_text}, {"text_width", api_overlay_text_width},
                                      {nullptr, nullptr}};
  luaL_newlib(L, kOverlay);
  lua_setfield(L, -2, "overlay");
}
