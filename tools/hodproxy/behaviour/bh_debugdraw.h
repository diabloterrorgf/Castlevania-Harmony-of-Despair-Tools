// bh_debugdraw.h: on-screen debug draws (spec v0.20 C; v0.21 J follow-up 3), included by bh_api.h inside namespace bh
// after bh_draw_api.h. Debug mode only: with the mod's Debug switch off every call is a cheap no-op that returns false
// (so a mod can ship with them left in). Lua:
//   hod.debug.box(box [, color [, opts]]) or hod.debug.box(x, y, w, h [, color [, opts]]) -> bool: a rectangle's
//     outline (opts.fill 0-255: also a see-through fill of that alpha; opts.width 1-16 px, default 1). box: a table
//     {x0=, y0=, x1=, y1=} (hod.collision_boxes' boxes), {x=, y=, w=, h=} or {x, y, w, h}.
//   hod.debug.line(x1, y1, x2, y2 [, color [, opts]]) -> bool (opts.width as box's)
//   hod.debug.point(x, y [, color [, opts]]) -> bool: a 3x3 square (opts.size 1-32 px)
//   hod.debug.text(x, y, str [, opts]) -> bool: str (printable ASCII, at most 128 characters; lower case is drawn as
//     upper case) with its top-left at x, y; opts.color, opts.scale 0.25-8 (default 1: 5x7 pixel letters, 6 apart)
//   hod.debug.watch(name, value) -> bool: "name: value" in this mod's column of the screen's top-left table (up to 32
//     names, in the order first watched; a value prints as hod.log prints it, at most 48 characters). Call it each
//     frame: like every draw it lasts one frame. Its value is kept in the script debug panel's row too (v0.71).
//   hod.watch(name, value) -> bool (v0.71, not under hod.debug; any handler): only keeps the value as the script debug
//     panel's row (bh_panel.h; no draw); false unless the panel shows this Debug mod now. WASM watch (below).
//   color: 0xRRGGBB (opaque) or 0xAARRGGBB (any value past 0xFFFFFF; alpha 0 then means invisible); default white.
//   opts.space: "world" (default: stage pixels, y down, as p.x / p.y) or "screen" (a 1280x720 view of this machine's
//     camera: 0, 0 its top-left). Drawn over the game (the highest list and depth a mod draw may ask for), this frame
//     only, from the player's own update as every draw (elsewhere: false). At most 256 debug draws a frame per player
//     (each text one), within the draw list's 512 draws and 2048 quad corners; past them false and one limit line.
// The art: the debug-font-art sprite (data/opd/skill/dbg/p_dbg00.opd: an 8x8 white block, a 5x7 font), which the Mod
// Loader serves whenever a script mod that is on has its Debug switch on (hodmods.py add_debug_art). The engine takes
// it at the mod's load as one of its sprites (bh_loader.h); until the stage has it loaded, the calls return false.
// WASM: debug_box(f64 x, y, w, h, i32 color, i32 flags, f64 width) / debug_line(f64 x1, y1, x2, y2, i32 color,
//   i32 flags, f64 width) / debug_point(f64 x, y, i32 color, i32 flags, f64 size) / debug_text(f64 x, y, ptr, len,
//   i32 color, i32 flags, f64 scale) / debug_watch(name ptr, len, text ptr, len) -> i32 (1 drawn): flags bit 0 screen
//   space, bits 8-15 box's fill alpha; color as Lua's (0: white); width / size / scale 0 = the default. Bad lengths trap.
#pragma once

static const char kDebugArtPath[] = "data/opd/skill/dbg/p_dbg00.opd";
static const int kDebugDrawsPerFrame = 256, kDebugTextMax = 128, kWatchMax = 32, kWatchValueMax = 48;
static const int kDebugDrawCost = 16;   // instructions per debug draw (text: + 4 a character)

// Where a debug draw's coordinates live: world = o + k * v (screen space: 1280x720 in the view, bh_screenfit.h)
struct DdSpace {
  double ox, oy, k;
};
static bool dd_space(bool screen, DdSpace& s) {
  s = {0, 0, 1};
  if (!screen) return true;
  double r[4];
  if (!game_camera(r) || !(r[2] > r[0])) return false;
  const ScreenArea a = screen_area(r[2] - r[0], r[3] - r[1]);
  s = {r[0] + a.ox, r[1] + a.oy, a.k};
  return std::isfinite(s.k) && s.k > 0;
}
static uint32_t dd_color(int64_t c) { return c > 0xFFFFFF ? (uint32_t)c : 0xFF000000u | (uint32_t)c; }

// The art's engine index for mod m, or -1 (no art, not loaded this stage, or no player's update here)
static int dd_art(Mod& m) {
  int g = m.dbg_art > 0 ? sprite_of(m, m.dbg_art) : -1;
  return g >= 0 && sprite_ready_now(g) ? g : -1;
}
// One debug draw's room this frame for the running player (counted; false: the cap, once logged)
static bool dd_take(Mod& m, int owner) {
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  if (m.dd_frame[owner] != f) m.dd_frame[owner] = f, m.dd_n[owner] = 0;
  if (m.dd_n[owner] >= kDebugDrawsPerFrame) {
    mod_limit(m, LIM_DEBUG_DRAWS, "hod.debug draws: 256 a frame per player: later ones refused");
    return false;
  }
  m.dd_n[owner]++;
  return true;
}
// Over everything a mod may draw on: the highest list, the deepest depth (G2: never below the body's own)
static DrawCmd dd_cmd(int g, uint32_t frame) {
  DrawCmd c = draw_cmd(g, frame, 0, 0);
  c.list = (uint8_t)kMaxDrawList;
  c.depth = 1e6f;
  return c;
}
// A quad of the block (frame 0) from four world corners (top-left, top-right, bottom-right, bottom-left)
static void dd_quad(QuadVert* v, double ax, double ay, double bx, double by, double cx, double cy, double dx, double dy,
                    uint32_t col) {
  v[0] = {(float)ax, (float)ay, 0, 0, col};
  v[1] = {(float)bx, (float)by, 1, 0, col};
  v[2] = {(float)cx, (float)cy, 1, 1, col};
  v[3] = {(float)dx, (float)dy, 0, 1, col};
}
static bool dd_rect(QuadVert* v, double x0, double y0, double x1, double y1, uint32_t col) {
  dd_quad(v, x0, y0, x1, y0, x1, y1, x0, y1, col);
  return true;
}

// The draws themselves (world coordinates already; phase 2: plain C, under the mod's lock as every draw)
static bool dd_box(Mod& m, DrawList* d, int g, double x0, double y0, double x1, double y1, uint32_t col, double width,
                   int fill) {
  if (x1 < x0) std::swap(x0, x1);
  if (y1 < y0) std::swap(y0, y1);
  QuadVert v[20];
  int n = 0;
  double w = (std::min)(width, (std::min)(x1 - x0, y1 - y0) / 2);
  if (w <= 0) w = width;
  if (fill > 0) dd_rect(v + 4 * n++, x0, y0, x1, y1, (col & 0x00FFFFFFu) | ((uint32_t)fill << 24));
  dd_rect(v + 4 * n++, x0, y0, x1, y0 + w, col);   // (top, bottom, left, right: the sides without the corners twice)
  dd_rect(v + 4 * n++, x0, y1 - w, x1, y1, col);
  dd_rect(v + 4 * n++, x0, y0 + w, x0 + w, y1 - w, col);
  dd_rect(v + 4 * n++, x1 - w, y0 + w, x1, y1 - w, col);
  return draw_queue(m, d, dd_cmd(g, 0), v, (uint32_t)(4 * n));
}
static bool dd_line(Mod& m, DrawList* d, int g, double x1, double y1, double x2, double y2, uint32_t col, double width) {
  double dx = x2 - x1, dy = y2 - y1, len = std::hypot(dx, dy);
  double nx = len > 0 ? -dy / len * width / 2 : 0, ny = len > 0 ? dx / len * width / 2 : width / 2;
  if (len <= 0) {   // (a point-long line: a square of its width)
    QuadVert v[4];
    dd_rect(v, x1 - width / 2, y1 - width / 2, x1 + width / 2, y1 + width / 2, col);
    return draw_queue(m, d, dd_cmd(g, 0), v, 4);
  }
  QuadVert v[4];
  dd_quad(v, x1 + nx, y1 + ny, x2 + nx, y2 + ny, x2 - nx, y2 - ny, x1 - nx, y1 - ny, col);
  return draw_queue(m, d, dd_cmd(g, 0), v, 4);
}
static bool dd_point(Mod& m, DrawList* d, int g, double x, double y, uint32_t col, double size) {
  QuadVert v[4];
  dd_rect(v, x - size / 2, y - size / 2, x + size / 2, y + size / 2, col);
  return draw_queue(m, d, dd_cmd(g, 0), v, 4);
}
// Text: one sprite draw a letter (the font's frame = the ASCII code, tinted; the frame's own alpha: opaque letters)
static bool dd_text(Mod& m, DrawList* d, int g, double x, double y, const char* s, size_t n, uint32_t col, double scale) {
  bool ok = true;
  for (size_t i = 0; i < n && ok; i++) {
    unsigned char ch = (unsigned char)s[i];
    if (ch >= 'a' && ch <= 'z') ch = (unsigned char)(ch - 32);
    if (ch <= 32 || ch >= 127) continue;   // (a space, or nothing the font has)
    DrawCmd c = dd_cmd(g, ch);
    c.x = (float)(x + (double)i * 6 * scale), c.y = (float)y;
    c.scale_x = c.scale_y = (float)scale;
    c.tint = 0xFF000000u | (col & 0xFFFFFFu);
    c.opacity = (float)((col >> 24) / 255.0);
    ok = draw_queue(m, d, c);
  }
  return ok;
}
// The watch row of name (first use takes the next row), or -1 when 32 are in use
static int dd_watch_row(Mod& m, const char* name, size_t n) {
  if (n > sizeof m.watch[0] - 1) n = sizeof m.watch[0] - 1;
  for (int i = 0; i < m.nwatch; i++)
    if (!strncmp(m.watch[i], name, n) && !m.watch[i][n]) return i;
  if (m.nwatch >= kWatchMax) {
    mod_limit(m, LIM_WATCH, "hod.watch / hod.debug.watch: 32 names: later names not shown");
    return -1;
  }
  memcpy(m.watch[m.nwatch], name, n);
  m.watch[m.nwatch][n] = 0;
  return m.nwatch++;
}
// "name: text" at its row of the mod's column (screen space: 8 px in, 10 px a row, a column a mod in load order)
static bool dd_watch(Mod& m, DrawList* d, int g, const char* name, size_t nn, const char* text, size_t tn) {
  int row = dd_watch_row(m, name, nn);
  if (row >= 0) dstats_watch_keep(m.dstats, row, text, tn);   // (the script debug panel's row too, v0.71)
  DdSpace s;
  if (row < 0 || !dd_space(true, s)) return false;
  char line[sizeof m.watch[0] + 2 + kWatchValueMax + 1];
  int k = snprintf(line, sizeof line, "%s: ", m.watch[row]);
  if (k < 0) return false;
  size_t room = sizeof line - (size_t)k - 1, len = tn < room ? tn : room;
  memcpy(line + k, text, len);
  line[k + len] = 0;
  double x = 8 + (m.index % 4) * 316.0, y = 8 + row * 10.0;
  return dd_text(m, d, g, s.ox + x * s.k, s.oy + y * s.k, line, strlen(line), 0xFFFFFFFFu, s.k);
}

// The engine's own on-screen line for a survivable CPU time stop (T-api-stop-overlay; Gunner feedback item 3): stops 1
// and 2 of 3 (lm_call writes m.stop_note; the 3rd turns the mod off and its lists go), for 5 s after the stop. Debug
// mode only: the font art is served only then. Called by ev_draws_publish (bh_events.h) at the end of a player's update,
// the mod's lock held, so the line goes into that player's list just before it is published; the first player's list
// of a frame takes it (one line a frame). Screen space, bottom-left, one row per mod (load order), yellow. Not counted
// in the mod's 256 debug draws, and skipped (no limit line) when the list hasn't room. false: nothing drawn.
static bool dd_stop_note_due(const Mod& m, uint32_t frame, uint64_t now) {
  return m.debug && m.stop_note_until && now < m.stop_note_until && m.stop_note_frame != frame;
}
static bool dd_stop_note(Mod& m, DrawList& d, uint32_t frame, uint64_t now) {
  if (m.stop_note_until && now >= m.stop_note_until) m.stop_note_until = 0;   // (over: the publish stops asking)
  if (!dd_stop_note_due(m, frame, now)) return false;
  int g = dd_art(m);
  DdSpace s;
  if (g < 0 || !dd_space(true, s)) return false;
  size_t n = strnlen(m.stop_note, sizeof m.stop_note - 1);
  DrawBuf* b = drawlist_back(d, frame);
  if (!b || b->ncmd + n > kMaxDraws) return false;
  m.stop_note_frame = frame;
  double y = 720 - 16 - 10.0 * (m.index % 8);
  return dd_text(m, &d, g, s.ox + 8 * s.k, s.oy + y * s.k, m.stop_note, n, 0xFFFFD040u, s.k);
}

// --- Lua ------------------------------------------------------------------------------------------------------------

// Phase 0 of every call: debug mode, the art, a player's update and the frame's room; null with false pushed
static DrawList* dd_lua_begin(lua_State* L, int* g) {
  Mod& m = *lm_of(L)->mod;
  int o = ts()->owner_scope;
  DrawList* d = m.debug ? draw_list_here(m) : nullptr;
  *g = d ? dd_art(m) : -1;
  if (!d || *g < 0 || !dd_take(m, o)) return nullptr;
  return d;
}
static uint32_t dd_lua_color(lua_State* L, int idx, const char* fn) {
  if (lua_isnoneornil(L, idx)) return 0xFFFFFFFFu;
  int isint = 0;
  lua_Integer c = lua_tointegerx(L, idx, &isint);
  if (!isint || c < 0 || c > 0xFFFFFFFFll) luaL_error(L, "%s: color is 0xRRGGBB or 0xAARRGGBB", fn);
  return dd_color(c);
}
// The opts table at idx (or none): space, and the named number (width / size / scale) within lo..hi
static bool dd_lua_opts(lua_State* L, int idx, const char* fn, const char* const* ok, DdSpace& sp, const char* num,
                        double lo, double hi, double* v, lua_Integer* fill, uint32_t* color) {
  bool screen = false;
  if (!lua_isnoneornil(L, idx)) {
    luaL_checktype(L, idx, LUA_TTABLE);
    rl_keys(L, idx, fn, ok, nullptr);
    if (lua_getfield(L, idx, "space") != LUA_TNIL) {
      const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
      if (!strcmp(s, "screen")) screen = true;
      else if (strcmp(s, "world")) luaL_error(L, "%s: space is \"world\" or \"screen\"", fn);
    }
    lua_pop(L, 1);
    if (num) rl_num(L, idx, num, lo, hi, fn, v);
    if (fill) rl_int(L, idx, "fill", 0, 255, fn, fill);
    if (color && lua_getfield(L, idx, "color") != LUA_TNIL) *color = dd_lua_color(L, -1, fn);
    if (color) lua_pop(L, 1);
  }
  return dd_space(screen, sp);
}
static double dd_lua_num(lua_State* L, int idx, const char* fn) {
  int isnum = 0;
  double v = lua_tonumberx(L, idx, &isnum);
  if (!isnum || !draw_finite(v, 1e7)) luaL_error(L, "%s: coordinates must be numbers", fn);
  return v;
}
static double dd_field(lua_State* L, int t, const char* k, int i, bool* have) {
  int ty = k ? lua_getfield(L, t, k) : lua_geti(L, t, i);
  int isnum = 0;
  double v = lua_tonumberx(L, -1, &isnum);
  lua_pop(L, 1);
  *have = ty != LUA_TNIL && isnum && draw_finite(v, 1e7);
  return v;
}

static int api_debug_box(lua_State* L) {
  const char* fn = "hod.debug.box";
  int g;
  DrawList* d = dd_lua_begin(L, &g);
  if (!d) return lua_pushboolean(L, 0), 1;
  double x0, y0, x1, y1;
  int next;
  if (lua_type(L, 1) == LUA_TTABLE) {
    bool a, b, c, e;
    x0 = dd_field(L, 1, "x0", 0, &a), y0 = dd_field(L, 1, "y0", 0, &b), x1 = dd_field(L, 1, "x1", 0, &c),
    y1 = dd_field(L, 1, "y1", 0, &e);
    if (!(a && b && c && e)) {
      double w, h;
      x0 = dd_field(L, 1, "x", 0, &a), y0 = dd_field(L, 1, "y", 0, &b), w = dd_field(L, 1, "w", 0, &c),
      h = dd_field(L, 1, "h", 0, &e);
      if (!(a && b && c && e))
        x0 = dd_field(L, 1, nullptr, 1, &a), y0 = dd_field(L, 1, nullptr, 2, &b), w = dd_field(L, 1, nullptr, 3, &c),
        h = dd_field(L, 1, nullptr, 4, &e);
      if (!(a && b && c && e)) return luaL_error(L, "%s: box is {x0=, y0=, x1=, y1=}, {x=, y=, w=, h=} or {x, y, w, h}", fn);
      x1 = x0 + w, y1 = y0 + h;
    }
    next = 2;
  } else {
    x0 = dd_lua_num(L, 1, fn), y0 = dd_lua_num(L, 2, fn);
    x1 = x0 + dd_lua_num(L, 3, fn), y1 = y0 + dd_lua_num(L, 4, fn);
    next = 5;
  }
  uint32_t col = dd_lua_color(L, next, fn);
  static const char* const kOk[] = {"space", "width", "fill", nullptr};
  DdSpace s;
  double width = 1;
  lua_Integer fill = 0;
  if (!dd_lua_opts(L, next + 1, fn, kOk, s, "width", 1, 16, &width, &fill, nullptr)) return lua_pushboolean(L, 0), 1;
  lm_charge(L, kDebugDrawCost);
  bh_engine_enter(L);
  bool ok = dd_box(*lm_of(L)->mod, d, g, s.ox + x0 * s.k, s.oy + y0 * s.k, s.ox + x1 * s.k, s.oy + y1 * s.k, col,
                   width * s.k, (int)fill);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_debug_line(lua_State* L) {
  const char* fn = "hod.debug.line";
  int g;
  DrawList* d = dd_lua_begin(L, &g);
  if (!d) return lua_pushboolean(L, 0), 1;
  double x1 = dd_lua_num(L, 1, fn), y1 = dd_lua_num(L, 2, fn), x2 = dd_lua_num(L, 3, fn), y2 = dd_lua_num(L, 4, fn);
  uint32_t col = dd_lua_color(L, 5, fn);
  static const char* const kOk[] = {"space", "width", nullptr};
  DdSpace s;
  double width = 1;
  if (!dd_lua_opts(L, 6, fn, kOk, s, "width", 1, 16, &width, nullptr, nullptr)) return lua_pushboolean(L, 0), 1;
  lm_charge(L, kDebugDrawCost);
  bh_engine_enter(L);
  bool ok = dd_line(*lm_of(L)->mod, d, g, s.ox + x1 * s.k, s.oy + y1 * s.k, s.ox + x2 * s.k, s.oy + y2 * s.k, col,
                    width * s.k);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_debug_point(lua_State* L) {
  const char* fn = "hod.debug.point";
  int g;
  DrawList* d = dd_lua_begin(L, &g);
  if (!d) return lua_pushboolean(L, 0), 1;
  double x = dd_lua_num(L, 1, fn), y = dd_lua_num(L, 2, fn);
  uint32_t col = dd_lua_color(L, 3, fn);
  static const char* const kOk[] = {"space", "size", nullptr};
  DdSpace s;
  double size = 3;
  if (!dd_lua_opts(L, 4, fn, kOk, s, "size", 1, 32, &size, nullptr, nullptr)) return lua_pushboolean(L, 0), 1;
  lm_charge(L, kDebugDrawCost);
  bh_engine_enter(L);
  bool ok = dd_point(*lm_of(L)->mod, d, g, s.ox + x * s.k, s.oy + y * s.k, col, size * s.k);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_debug_text(lua_State* L) {
  const char* fn = "hod.debug.text";
  int g;
  DrawList* d = dd_lua_begin(L, &g);
  if (!d) return lua_pushboolean(L, 0), 1;
  double x = dd_lua_num(L, 1, fn), y = dd_lua_num(L, 2, fn);
  size_t n = 0;
  const char* str = lua_type(L, 3) == LUA_TSTRING || lua_type(L, 3) == LUA_TNUMBER ? lua_tolstring(L, 3, &n) : nullptr;
  if (!str) return luaL_error(L, "%s: the text must be a string", fn);
  if (n > (size_t)kDebugTextMax) n = kDebugTextMax;
  static const char* const kOk[] = {"space", "scale", "color", nullptr};
  DdSpace s;
  double scale = 1;
  uint32_t col = 0xFFFFFFFFu;
  if (!dd_lua_opts(L, 4, fn, kOk, s, "scale", 0.25, 8, &scale, nullptr, &col)) return lua_pushboolean(L, 0), 1;
  lm_charge(L, kDebugDrawCost + 4 * n);
  bh_engine_enter(L);
  bool ok = dd_text(*lm_of(L)->mod, d, g, s.ox + x * s.k, s.oy + y * s.k, str, n, col, scale * s.k);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_debug_watch(lua_State* L) {
  const char* fn = "hod.debug.watch";
  int g;
  DrawList* d = dd_lua_begin(L, &g);
  if (!d) return lua_pushboolean(L, 0), 1;
  size_t nn = 0;
  const char* name = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, &nn) : nullptr;
  if (!name || !nn) return luaL_error(L, "%s: the name must be a string", fn);
  char val[kWatchValueMax + 8];   // (as hod.log formats a value: never a metamethod)
  const char* s = val;
  size_t vn = 0;
  switch (lua_type(L, 2)) {
    case LUA_TSTRING: s = lua_tolstring(L, 2, &vn); break;
    case LUA_TNUMBER:
      vn = (size_t)(lua_isinteger(L, 2) ? snprintf(val, sizeof val, "%lld", (long long)lua_tointeger(L, 2))
                                        : snprintf(val, sizeof val, "%.6g", lua_tonumber(L, 2)));
      break;
    case LUA_TBOOLEAN: s = lua_toboolean(L, 2) ? "true" : "false"; vn = strlen(s); break;
    case LUA_TNONE:
    case LUA_TNIL: s = "nil"; vn = 3; break;
    default: vn = (size_t)snprintf(val, sizeof val, "<%s>", lua_typename(L, lua_type(L, 2))); break;
  }
  if (vn > (size_t)kWatchValueMax) vn = kWatchValueMax;
  lm_charge(L, kDebugDrawCost + 4 * (nn + vn));
  bh_engine_enter(L);
  bool ok = dd_watch(*lm_of(L)->mod, d, g, name, nn, s, vn);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

// hod.watch(name, value) -> bool (spec v0.71, the script debug panel): keep value as the panel's row name (no draw;
// rows shared with hod.debug.watch). Any handler; false past the name check unless the mod is in debug mode and the
// panel shows it now (bh_panel.h). The mod's lock is held (an entry), as for its watch names.
static const int kWatchCost = 8;   // (+ 4 a character when kept)
static bool watch_shown(const Mod& m) { return m.debug && m.dstats.panel_shown.load(std::memory_order_relaxed); }
static bool watch_keep(Mod& m, const char* name, size_t nn, const char* v, size_t vn) {
  int row = dd_watch_row(m, name, nn);
  if (row < 0) return false;
  dstats_watch_keep(m.dstats, row, v, vn);
  return true;
}
static int api_watch(lua_State* L) {
  size_t nn = 0;
  const char* name = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, &nn) : nullptr;
  if (!name || nn < 1 || nn > 23) return luaL_error(L, "hod.watch: the name is a string of 1-23 bytes");
  lm_charge(L, kWatchCost);
  Mod& m = *lm_of(L)->mod;
  if (!watch_shown(m)) return lua_pushboolean(L, 0), 1;
  char val[kWatchValueMax + 8];   // (as hod.log formats a value: never a metamethod)
  const char* s = val;
  size_t vn = 0;
  switch (lua_type(L, 2)) {
    case LUA_TSTRING: s = lua_tolstring(L, 2, &vn); break;
    case LUA_TNUMBER:
      vn = (size_t)(lua_isinteger(L, 2) ? snprintf(val, sizeof val, "%lld", (long long)lua_tointeger(L, 2))
                                        : snprintf(val, sizeof val, "%.6g", lua_tonumber(L, 2)));
      break;
    case LUA_TBOOLEAN: s = lua_toboolean(L, 2) ? "true" : "false"; vn = strlen(s); break;
    case LUA_TNONE:
    case LUA_TNIL: s = "nil"; vn = 3; break;
    default: vn = (size_t)snprintf(val, sizeof val, "<%s>", lua_typename(L, lua_type(L, 2))); break;
  }
  if (vn > (size_t)kWatchValueMax) vn = kWatchValueMax;
  lm_charge(L, 4 * (nn + vn));
  lua_pushboolean(L, watch_keep(m, name, nn, s, vn));
  return 1;
}

// --- WebAssembly ----------------------------------------------------------------------------------------------------

static DrawList* dd_wasm_begin(IM3Runtime runtime, int* g) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  Mod& m = *wm->mod;
  DrawList* d = m.debug ? draw_list_here(m) : nullptr;
  *g = d ? dd_art(m) : -1;
  if (!d || *g < 0 || !dd_take(m, ts()->owner_scope)) return nullptr;
  return d;
}
static bool dd_wasm_num(double v) { return draw_finite(v, 1e7); }
static bool dd_wasm_off(IM3Runtime runtime) { return !((WasmMod*)m3_GetUserData(runtime))->mod->debug; }

m3ApiRawFunction(wapi_debug_box) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, w);
  m3ApiGetArg(double, h);
  m3ApiGetArg(int32_t, color);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, width);
  if (dd_wasm_off(runtime)) m3ApiReturn(0);   // (off debug mode: nothing, whatever the arguments)
  if (!dd_wasm_num(x) || !dd_wasm_num(y) || !dd_wasm_num(w) || !dd_wasm_num(h) || !(width >= 0 && width <= 16))
    m3ApiTrap("hod.debug_box: numbers out of range");
  if (!wm_pay(runtime, kDebugDrawCost)) m3ApiTrap(wm_pay_trap(runtime));
  int g;
  DrawList* d = dd_wasm_begin(runtime, &g);
  DdSpace s;
  if (!d || !dd_space(flags & 1, s)) m3ApiReturn(0);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint32_t col = color ? dd_color((uint32_t)color) : 0xFFFFFFFFu;
  m3ApiReturn(dd_box(*wm->mod, d, g, s.ox + x * s.k, s.oy + y * s.k, s.ox + (x + w) * s.k, s.oy + (y + h) * s.k, col,
                     (width > 0 ? width : 1) * s.k, (flags >> 8) & 0xFF) ? 1 : 0);
}

m3ApiRawFunction(wapi_debug_line) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  m3ApiGetArg(double, x2);
  m3ApiGetArg(double, y2);
  m3ApiGetArg(int32_t, color);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, width);
  if (dd_wasm_off(runtime)) m3ApiReturn(0);   // (off debug mode: nothing, whatever the arguments)
  if (!dd_wasm_num(x1) || !dd_wasm_num(y1) || !dd_wasm_num(x2) || !dd_wasm_num(y2) || !(width >= 0 && width <= 16))
    m3ApiTrap("hod.debug_line: numbers out of range");
  if (!wm_pay(runtime, kDebugDrawCost)) m3ApiTrap(wm_pay_trap(runtime));
  int g;
  DrawList* d = dd_wasm_begin(runtime, &g);
  DdSpace s;
  if (!d || !dd_space(flags & 1, s)) m3ApiReturn(0);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint32_t col = color ? dd_color((uint32_t)color) : 0xFFFFFFFFu;
  m3ApiReturn(dd_line(*wm->mod, d, g, s.ox + x1 * s.k, s.oy + y1 * s.k, s.ox + x2 * s.k, s.oy + y2 * s.k, col,
                      (width > 0 ? width : 1) * s.k) ? 1 : 0);
}

m3ApiRawFunction(wapi_debug_point) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(int32_t, color);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, size);
  if (dd_wasm_off(runtime)) m3ApiReturn(0);   // (off debug mode: nothing, whatever the arguments)
  if (!dd_wasm_num(x) || !dd_wasm_num(y) || !(size >= 0 && size <= 32)) m3ApiTrap("hod.debug_point: numbers out of range");
  if (!wm_pay(runtime, kDebugDrawCost)) m3ApiTrap(wm_pay_trap(runtime));
  int g;
  DrawList* d = dd_wasm_begin(runtime, &g);
  DdSpace s;
  if (!d || !dd_space(flags & 1, s)) m3ApiReturn(0);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint32_t col = color ? dd_color((uint32_t)color) : 0xFFFFFFFFu;
  m3ApiReturn(dd_point(*wm->mod, d, g, s.ox + x * s.k, s.oy + y * s.k, col, (size > 0 ? size : 3) * s.k) ? 1 : 0);
}

m3ApiRawFunction(wapi_debug_text) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, color);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, scale);
  if (dd_wasm_off(runtime)) m3ApiReturn(0);   // (off debug mode: nothing, whatever the arguments)
  if (len < 0 || len > kDebugTextMax) m3ApiTrap("hod.debug_text: at most 128 bytes");
  m3ApiCheckMem(p, (size_t)len);
  if (!dd_wasm_num(x) || !dd_wasm_num(y) || !(scale == 0 || (scale >= 0.25 && scale <= 8)))
    m3ApiTrap("hod.debug_text: numbers out of range");
  if (!wm_pay(runtime, kDebugDrawCost + 4 * (uint64_t)len)) m3ApiTrap(wm_pay_trap(runtime));
  int g;
  DrawList* d = dd_wasm_begin(runtime, &g);
  DdSpace s;
  if (!d || !dd_space(flags & 1, s)) m3ApiReturn(0);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint32_t col = color ? dd_color((uint32_t)color) : 0xFFFFFFFFu;
  m3ApiReturn(dd_text(*wm->mod, d, g, s.ox + x * s.k, s.oy + y * s.k, p, (size_t)len, col, (scale > 0 ? scale : 1) * s.k)
                  ? 1 : 0);
}

m3ApiRawFunction(wapi_debug_watch) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, nlen);
  m3ApiGetArgMem(const char*, vp);
  m3ApiGetArg(int32_t, vlen);
  if (dd_wasm_off(runtime)) m3ApiReturn(0);   // (off debug mode: nothing, whatever the arguments)
  if (nlen < 1 || nlen > 23 || vlen < 0 || vlen > 4096) m3ApiTrap("hod.debug_watch: a name of 1-23 bytes, a text of at most 4 KB");
  m3ApiCheckMem(np, (size_t)nlen);
  m3ApiCheckMem(vp, (size_t)vlen);
  if (!wm_pay(runtime, kDebugDrawCost + 4 * (uint64_t)(nlen + (vlen < kWatchValueMax ? vlen : kWatchValueMax))))
    m3ApiTrap(wm_pay_trap(runtime));
  int g;
  DrawList* d = dd_wasm_begin(runtime, &g);
  if (!d) m3ApiReturn(0);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  m3ApiReturn(dd_watch(*wm->mod, d, g, np, (size_t)nlen, vp, vlen < kWatchValueMax ? (size_t)vlen : kWatchValueMax) ? 1 : 0);
}

// hod.watch's WASM form (v0.71): watch(name ptr, len, text ptr, len) -> i32 1 kept, 0 not (the lengths trap first)
m3ApiRawFunction(wapi_watch) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, nlen);
  m3ApiGetArgMem(const char*, vp);
  m3ApiGetArg(int32_t, vlen);
  if (nlen < 1 || nlen > 23 || vlen < 0 || vlen > 4096) m3ApiTrap("hod.watch: a name of 1-23 bytes, a text of at most 4 KB");
  m3ApiCheckMem(np, (size_t)nlen);
  m3ApiCheckMem(vp, (size_t)vlen);
  if (!wm_pay(runtime, kWatchCost)) m3ApiTrap(wm_pay_trap(runtime));
  Mod& m = *((WasmMod*)m3_GetUserData(runtime))->mod;
  if (!watch_shown(m)) m3ApiReturn(0);
  size_t vn = vlen < kWatchValueMax ? (size_t)vlen : (size_t)kWatchValueMax;
  if (!wm_pay(runtime, 4 * (uint64_t)((size_t)nlen + vn))) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(watch_keep(m, np, (size_t)nlen, vp, vn) ? 1 : 0);
}
