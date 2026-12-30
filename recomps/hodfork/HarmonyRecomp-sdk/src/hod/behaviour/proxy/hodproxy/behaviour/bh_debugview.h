// bh_debugview.h: the debug view (HITBOX_OVERLAY_DESIGN.md §2), included by bh_api.h inside namespace bh after
// bh_solid.h. Generic calls for mods and tools that show what the game is doing; nothing here knows what a script draws
// or which keys it uses. Lua calls below; the same calls as WASM imports at the end of the file:
//   hod.key(name) -> bool: the key (or pad button) is held now, or a key was tapped since the last read (a tap
//     shorter than a frame; GetAsyncKeyState's low bit, best effort: shared by every reader in the process, and
//     ignored when that key's last read is over 250 ms old), and, for a key, the game's window is in front (the
//     foreground window belongs to this process); false otherwise. Keys: F1-F24, A-Z, 0-9, NUM0-NUM9, SHIFT, CTRL, ALT,
//     SPACE, TAB, ENTER, ESC, BACKSPACE, INSERT, DELETE, HOME, END, PAGEUP, PAGEDOWN, UP, DOWN, LEFT, RIGHT. Pad buttons
//     (xinput1_4 loaded at the first pad name; no window focus needed: the pads this copy reads, padmap::reads: with
//     the pad option HOD_PAD=<n> only pad <n> (with "<n>f" only while the window is in front or the owner block names
//     this copy), without it any XInput pad 0-3): PAD_A, PAD_B, PAD_X, PAD_Y, PAD_LB, PAD_RB, PAD_LS,
//     PAD_RS (the stick clicks), PAD_BACK, PAD_START, PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT. An unknown name raises.
//     User32's GetAsyncKeyState and GetForegroundWindow, found at the first call (no hook, no window procedure).
//     A host's own test start may add test keys (g_dv_test_key): those count without the window in front.
//   hod.collision_boxes() -> array (<= 1024): the collision shapes the game registered (823C4C40) or queried with
//     (823C5098) in the last complete frame, each {kind = "rect" | "circle" | "quad", x0, y0, x1, y1 (bounds), cx, cy
//     (centre), r (circle), quad = {x1, y1, ..., x4, y4} (quad), flags (the request's raw flags word), list (its byte),
//     query (true: an attacker's query), owner = "player" | "enemy" | "other"}. Each call keeps the capture on for
//     0.5 s (bh_colview.h); the first call after a pause returns an empty array.
//   hod.cells(x0, y0, x1, y1) -> codes, cx, cy, w, h: the 16 px stage cells covering that area, clamped to the map
//     (<= 16384 cells; a larger area is cut at its bottom rows), codes one byte per cell, row-major: the cell read's
//     code (the overlay layer over the grid's low byte, as hod.cell). nil: no stage map, or nothing of the area on it.
//   hod.cell_runs(x0, y0, x1, y1, classes) -> runs or nil: the same cells merged into row runs by the script's class
//     table (a 256-byte string, the class of each code: 0 left out, 1-127 consecutive equal classes merge, 128-255
//     one run per cell): a flat array {cx, cy, n, code, ...} (<= 4096 runs; code the run's first cell's).
//   hod.cell_mask(x, y) -> kind, water, rows or nil: a collision_shapes cell's kind ("solid", "platform", "hazard",
//     "hazard-platform"), water (bool) and 16 row masks (rows[1] the top row; bit x = a body pixel at column x); nil
//     for a stock cell or no shape table.
// The hook rows (colview.h) are installed at boot only when a mod's Lua names collision_boxes or its WASM imports it
// (g_wants_colview).
#pragma once
// (included by bh_api.h inside namespace bh)

static std::atomic<bool> g_wants_colview{false};   // (set at load: the capture hook rows at 823C4C40 / 823C5098)
// The shape-mask bridge (colview.h sets it): 1 and rows / kind / water for a shape cell, 0 a stock cell, -1 no map
static int (*g_cell_mask)(uint8_t* base, int32_t cx, int32_t cy, uint16_t rows[16], int* kind, int* water) = nullptr;
static const int kMaxCellsCall = 16384;

// ---- keys
struct DvKey {
  const char* name;
  int vk;     // a virtual-key code, or (pad) 0x10000 | the XInput button bit
};
static const DvKey kDvKeys[] = {
    {"SHIFT", 0x10}, {"CTRL", 0x11}, {"ALT", 0x12}, {"SPACE", 0x20}, {"TAB", 0x09}, {"ENTER", 0x0D},
    {"ESC", 0x1B}, {"BACKSPACE", 0x08}, {"INSERT", 0x2D}, {"DELETE", 0x2E}, {"HOME", 0x24}, {"END", 0x23},
    {"PAGEUP", 0x21}, {"PAGEDOWN", 0x22}, {"UP", 0x26}, {"DOWN", 0x28}, {"LEFT", 0x25}, {"RIGHT", 0x27},
    {"PAD_UP", 0x10001}, {"PAD_DOWN", 0x10002}, {"PAD_LEFT", 0x10004}, {"PAD_RIGHT", 0x10008},
    {"PAD_START", 0x10010}, {"PAD_BACK", 0x10020}, {"PAD_LS", 0x10040}, {"PAD_RS", 0x10080},
    {"PAD_LB", 0x10100}, {"PAD_RB", 0x10200}, {"PAD_A", 0x11000}, {"PAD_B", 0x12000}, {"PAD_X", 0x14000},
    {"PAD_Y", 0x18000},
};
// The key's code, -1 for an unknown name
static int dv_key_code(const char* s) {
  size_t n = strlen(s);
  if (n == 1 && ((s[0] >= 'A' && s[0] <= 'Z') || (s[0] >= '0' && s[0] <= '9'))) return s[0];
  if (n >= 2 && n <= 3 && s[0] == 'F' && s[1] >= '1' && s[1] <= '9' && (n == 2 || (s[2] >= '0' && s[2] <= '9'))) {
    int k = n == 2 ? s[1] - '0' : (s[1] - '0') * 10 + (s[2] - '0');
    return k >= 1 && k <= 24 ? 0x70 + k - 1 : -1;
  }
  if (n == 4 && !memcmp(s, "NUM", 3) && s[3] >= '0' && s[3] <= '9') return 0x60 + (s[3] - '0');
  for (const DvKey& k : kDvKeys)
    if (!strcmp(k.name, s)) return k.vk;
  return -1;
}
typedef SHORT(WINAPI* DvAsyncKey)(int);
typedef HWND(WINAPI* DvForeground)();
typedef DWORD(WINAPI* DvThreadPid)(HWND, LPDWORD);
struct DvPadState {   // (XINPUT_STATE)
  DWORD packet;
  WORD buttons;
  BYTE lt, rt;
  SHORT lx, ly, rx, ry;
};
typedef DWORD(WINAPI* DvPadGet)(DWORD, DvPadState*);
static std::atomic<int> g_dv_user32{0};   // 0 not looked up, 1 found, -1 missing
static DvAsyncKey g_dv_async;
static DvForeground g_dv_fore;
static DvThreadPid g_dv_pid;
static std::atomic<int> g_dv_xinput{0};
static DvPadGet g_dv_pad;
static SRWLOCK g_dv_lk = SRWLOCK_INIT;

static bool dv_user32() {
  int s = g_dv_user32.load(std::memory_order_acquire);
  if (s) return s > 0;
  AcquireSRWLockExclusive(&g_dv_lk);
  if (!g_dv_user32.load()) {
    HMODULE u = GetModuleHandleW(L"user32.dll");
    if (u) {
      g_dv_async = (DvAsyncKey)(void*)GetProcAddress(u, "GetAsyncKeyState");
      g_dv_fore = (DvForeground)(void*)GetProcAddress(u, "GetForegroundWindow");
      g_dv_pid = (DvThreadPid)(void*)GetProcAddress(u, "GetWindowThreadProcessId");
    }
    g_dv_user32.store(g_dv_async && g_dv_fore && g_dv_pid ? 1 : -1, std::memory_order_release);
  }
  ReleaseSRWLockExclusive(&g_dv_lk);
  return g_dv_user32.load() > 0;
}
static bool dv_xinput() {
  int s = g_dv_xinput.load(std::memory_order_acquire);
  if (s) return s > 0;
  AcquireSRWLockExclusive(&g_dv_lk);
  if (!g_dv_xinput.load()) {
    HMODULE x = GetModuleHandleW(L"xinput1_4.dll");
    if (!x) x = LoadLibraryW(L"xinput1_4.dll");
    if (!x) x = GetModuleHandleW(L"xinput9_1_0.dll");
    g_dv_pad = x ? (DvPadGet)(void*)GetProcAddress(x, "XInputGetState") : nullptr;
    g_dv_xinput.store(g_dv_pad ? 1 : -1, std::memory_order_release);
  }
  ReleaseSRWLockExclusive(&g_dv_lk);
  return g_dv_xinput.load() > 0;
}
// The game's window is in front: the foreground window's process is this one
static bool dv_focused() {
  if (!dv_user32()) return false;
  HWND w = g_dv_fore();
  DWORD pid = 0;
  return w && g_dv_pid(w, &pid) && pid == GetCurrentProcessId();
}
// Test keys (a host sets it in a test start only, never for players; null otherwise): the key is held by a test, or,
// with `tap`, was tapped and not read yet. Asked beside the system's key state; no window focus needed.
typedef bool (*DvTestKey)(int vk, bool tap);
static std::atomic<DvTestKey> g_dv_test_key{nullptr};
static bool dv_test_key(int vk, bool tap) {
  DvTestKey f = g_dv_test_key.load(std::memory_order_acquire);
  return f && f(vk, tap);
}
static std::atomic<uint64_t> g_dv_last_read[256];   // (GetTickCount64 of each key's last read, by virtual-key code)
static bool dv_key_down(int code) {
  if (code < 0x10000) {   // (held, or tapped since the last read: a key sent or tapped between two frames)
    if (dv_test_key(code, true)) return true;
    if (!dv_user32()) return false;
    SHORT s = g_dv_async(code);   // (read before the focus test: a tap made in another window is used up, not kept)
    // (a tap counts only when the last keyboard read was recent: after a pause, a load or time away, a stale one doesn't)
    uint64_t now = GetTickCount64(), last = g_dv_last_read[code & 0xFF].exchange(now, std::memory_order_relaxed);
    bool tap = (s & 1) != 0 && now - last <= 250;
    return dv_focused() && ((s & 0x8000) != 0 || tap);
  }
  // (pads: no window focus needed. The pads this copy's game reads: with the pad option, HOD_PAD=<n>, only pad <n>,
  // and with "<n>f" only while this copy's window is in front or its owner block names it; without it, any pad 0-3,
  // like the game itself, which reads pads in the background too: padmap.h)
  if (!dv_xinput()) return false;
  for (DWORD i = 0; i < 4; i++) {
    if (!::padmap::reads(i)) continue;
    DvPadState st = {};
    if (g_dv_pad(i, &st) == 0 && (st.buttons & (code & 0xFFFF))) return true;
  }
  return false;
}
static int api_key(lua_State* L) {
  const char* s = luaL_checkstring(L, 1);
  int code = dv_key_code(s);
  if (code < 0) return luaL_error(L, "hod.key: unknown key '%s'", s);
  lm_charge(L, kGetCost * (code >= 0x10000 ? 4 : 1));
  bh_engine_enter(L);
  bool down = dv_key_down(code);
  bh_engine_leave(L);
  lua_pushboolean(L, down);
  return 1;
}

// ---- collision boxes
static int api_collision_boxes(lua_State* L) {
  bhcv::ask(GetTickCount64());
  // (scratch as a userdata under the result: a raise while the table is built leaks nothing)
  const uint32_t frame = g_frame_no.load(std::memory_order_relaxed);
  int n = bhcv::count(frame);
  bhcv::Rec* got = (bhcv::Rec*)lua_newuserdatauv(L, sizeof(bhcv::Rec) * (size_t)(n ? n : 1), 0);
  n = bhcv::take(frame, got, n);
  lm_charge(L, kGetCost * (2 + 2 * (size_t)n));
  static const char* const kKind[] = {"", "rect", "circle", "quad"};
  static const char* const kOwner[] = {"other", "player", "enemy"};
  lua_createtable(L, n, 0);
  for (int i = 0; i < n; i++) {
    const bhcv::Rec& r = got[i];
    lua_createtable(L, 0, 12);
    lua_pushstring(L, kKind[r.kind]), lua_setfield(L, -2, "kind");
    lua_pushnumber(L, r.bx0), lua_setfield(L, -2, "x0");
    lua_pushnumber(L, r.by0), lua_setfield(L, -2, "y0");
    lua_pushnumber(L, r.bx1), lua_setfield(L, -2, "x1");
    lua_pushnumber(L, r.by1), lua_setfield(L, -2, "y1");
    lua_pushnumber(L, r.kind == 2 ? r.v[0] : (r.bx0 + r.bx1) * .5), lua_setfield(L, -2, "cx");
    lua_pushnumber(L, r.kind == 2 ? r.v[1] : (r.by0 + r.by1) * .5), lua_setfield(L, -2, "cy");
    if (r.kind == 2) lua_pushnumber(L, r.v[2]), lua_setfield(L, -2, "r");
    if (r.kind == 3) {
      lua_createtable(L, 8, 0);
      for (int k = 0; k < 8; k++) lua_pushnumber(L, r.v[k]), lua_rawseti(L, -2, k + 1);
      lua_setfield(L, -2, "quad");
    }
    lua_pushinteger(L, (lua_Integer)r.flags), lua_setfield(L, -2, "flags");
    lua_pushinteger(L, r.list), lua_setfield(L, -2, "list");
    lua_pushboolean(L, r.query), lua_setfield(L, -2, "query");
    lua_pushstring(L, kOwner[r.owner <= 2 ? r.owner : 0]), lua_setfield(L, -2, "owner");
    lua_rawseti(L, -2, i + 1);
  }
  return 1;
}

// ---- cells
// The cell rectangle covering x0..x1, y0..y1 (stage pixels), clamped to the map and to kMaxCellsCall cells (its bottom
// rows cut): false with no stage map or nothing of it on the map
struct DvCells {
  uint8_t* base;
  int32_t cx0, cy0, w, h;
};
static CellReader dv_reader(uint8_t* base, SolidOp op, int32_t step) { return {g_game.cell, g_game.cell_row, base, op, step}; }
// (a: x0, y0, x1, y1, finite and within 1e7; maxcells >= 1)
static bool dv_cells_rect(const double a[4], int32_t maxcells, DvCells* c) {
  int32_t cx0 = solid_div((std::min)(a[0], a[2])), cy0 = solid_div((std::min)(a[1], a[3]));
  int32_t cx1 = solid_div((std::max)(a[0], a[2])), cy1 = solid_div((std::max)(a[1], a[3]));
  double sw = 0, sh = 0;
  c->base = game_read_base();
  if (!c->base || !g_game.cell || !g_game.stage_size || !g_game.stage_size(c->base, &sw, &sh) || !(sw >= 16) ||
      !(sh >= 16) || sw > 1e6 || sh > 1e6)
    return false;
  cx0 = (std::max)(cx0, 0), cy0 = (std::max)(cy0, 0);
  cx1 = (std::min)(cx1, (int32_t)(sw / 16) - 1), cy1 = (std::min)(cy1, (int32_t)(sh / 16) - 1);
  if (cx0 > cx1 || cy0 > cy1) return false;
  int32_t w = cx1 - cx0 + 1, h = cy1 - cy0 + 1;
  if (w > maxcells) w = maxcells;
  if ((int64_t)w * h > maxcells) h = maxcells / w;
  c->cx0 = cx0, c->cy0 = cy0, c->w = w, c->h = h;
  return true;
}
static bool dv_cells_args(lua_State* L, const char* fn, DvCells* c) {
  double a[4];
  for (int i = 0; i < 4; i++) {
    int isnum = 0;
    a[i] = lua_tonumberx(L, i + 1, &isnum);
    if (!isnum || !std::isfinite(a[i]) || fabs(a[i]) > 1e7)
      luaL_error(L, "%s: x0, y0, x1, y1 must be numbers (stage pixels)", fn);
  }
  return dv_cells_rect(a, kMaxCellsCall, c);
}
static int api_cells(lua_State* L) {
  DvCells c;
  if (!dv_cells_args(L, "hod.cells", &c)) {
    lua_pushnil(L);
    return 1;
  }
  size_t n = (size_t)c.w * (size_t)c.h;
  lm_charge(L, kGetCost + n / 8);
  luaL_Buffer buf;
  char* out = luaL_buffinitsize(L, &buf, n);
  bh_engine_enter(L);
  CellReader read = dv_reader(c.base, SOLID_READ, CellReader::kMost);
  for (int32_t y = 0; y < c.h; y++)
    for (int32_t x = 0; x < c.w; x++) {
      int v = read(c.cx0 + x, c.cy0 + y);
      out[(size_t)y * c.w + x] = (char)(v < 0 ? 0 : v);
    }
  bh_engine_leave(L);
  luaL_pushresultsize(&buf, n);
  lua_pushinteger(L, c.cx0);
  lua_pushinteger(L, c.cy0);
  lua_pushinteger(L, c.w);
  lua_pushinteger(L, c.h);
  return 5;
}
static const int kMaxCellRuns = 4096;
// Row runs of the cells (dv_cells_args' rectangle) by the script's 256-byte class table: consecutive cells of one
// row whose classes are equal and in 1-127 make one run; class 0 is left out; 128-255 is one run per cell. Out: up to
// max runs as (cx, cy, n, code of the run's first cell). Plain function: the tests drive it with a fake cell reader.
template <class Read>
static int dv_cell_runs(int32_t cx0, int32_t cy0, int32_t w, int32_t h, const uint8_t cls[256], Read read,
                        int32_t (*out)[4], int max) {
  int n = 0;
  for (int32_t y = 0; y < h && n < max; y++) {
    int32_t start = 0, code = 0;
    int cur = 0;
    for (int32_t x = 0; x <= w && n < max; x++) {
      int v = x < w ? read(cx0 + x, cy0 + y) : -1;
      int k = v < 0 ? 0 : cls[v & 0xFF];
      if (cur && (k != cur || cur >= 128)) {
        out[n][0] = cx0 + start, out[n][1] = cy0 + y, out[n][2] = x - start, out[n][3] = code;
        if (++n >= max) break;
        cur = 0;
      }
      if (k && !cur) cur = k, start = x, code = v & 0xFF;
    }
  }
  return n;
}
static int api_cell_runs(lua_State* L) {
  size_t len = 0;
  const char* cls = lua_tolstring(L, 5, &len);
  if (!cls || lua_type(L, 5) != LUA_TSTRING || len != 256)
    return luaL_error(L, "hod.cell_runs: classes must be a string of 256 bytes (a class for each cell code)");
  DvCells c;
  if (!dv_cells_args(L, "hod.cell_runs", &c)) {
    lua_pushnil(L);
    return 1;
  }
  int32_t (*runs)[4] = (int32_t(*)[4])lua_newuserdatauv(L, sizeof(int32_t) * 4 * kMaxCellRuns, 0);
  uint8_t table[256];
  memcpy(table, cls, 256);
  lm_charge(L, kGetCost + (size_t)c.w * (size_t)c.h / 8);
  bh_engine_enter(L);
  uint8_t* base = c.base;
  int n = dv_cell_runs(c.cx0, c.cy0, c.w, c.h, table,
                       dv_reader(base, SOLID_READ, CellReader::kMost),
                       runs, kMaxCellRuns);
  bh_engine_leave(L);
  lm_charge(L, (size_t)n * 4);
  lua_createtable(L, n * 4, 0);
  for (int i = 0; i < n; i++)
    for (int k = 0; k < 4; k++) lua_pushinteger(L, runs[i][k]), lua_rawseti(L, -2, i * 4 + k + 1);
  return 1;
}
// ---- rooms (the AI view overlay, AI_VIEW_OVERLAY_DESIGN.md §2): the grid word's room byte, as the game's room of a
// point sub_823C3150 reads it (enemy AI compares rooms: e.g. Menace's target pick takes only players in his room).
// Row runs of equal non-zero room bytes over dv_cells_args' rectangle: (cx, cy, n, room), up to max. Plain function:
// the tests drive it with a fake reader.
template <class Read>
static int dv_room_runs(int32_t cx0, int32_t cy0, int32_t w, int32_t h, Read read, int32_t (*out)[4], int max) {
  int n = 0;
  for (int32_t y = 0; y < h && n < max; y++) {
    int32_t start = 0, cur = 0;
    for (int32_t x = 0; x <= w && n < max; x++) {
      int v = x < w ? read(cx0 + x, cy0 + y) : 0;
      if (v < 0) v = 0;
      if (cur && v != cur) {
        out[n][0] = cx0 + start, out[n][1] = cy0 + y, out[n][2] = x - start, out[n][3] = cur;
        if (++n >= max) break;
        cur = 0;
      }
      if (v && !cur) cur = v, start = x;
    }
  }
  return n;
}
// The room at cell (cx, cy) and its extent along that cell row and column (stage pixels; stage_room_rect's rule in
// hodproxy.cpp): 0 when the cell has no room. w, h: the map's size in cells (reads outside it are not made).
template <class Read>
static int dv_room_at(int32_t cx, int32_t cy, int32_t w, int32_t h, Read read, double r[4]) {
  if (cx < 0 || cy < 0 || cx >= w || cy >= h) return 0;
  const int rm = read(cx, cy);
  if (rm <= 0) return 0;
  int32_t a = cx, c = cx, u = cy, d = cy;
  while (a > 0 && read(a - 1, cy) == rm) a--;
  while (c < w - 1 && read(c + 1, cy) == rm) c++;
  while (u > 0 && read(cx, u - 1) == rm) u--;
  while (d < h - 1 && read(cx, d + 1) == rm) d++;
  r[0] = a * 16.0, r[1] = u * 16.0, r[2] = (c + 1) * 16.0, r[3] = (d + 1) * 16.0;
  return rm;
}
//   hod.rooms(x0, y0, x1, y1) -> runs or nil: the stage cells' room bytes over that area as row runs, a flat array
//     {cx, cy, n, room, ...} (consecutive cells of one room merged; room 0 left out; <= 4096 runs; the cells read
//     capped as hod.cells'). nil: no stage map, or nothing of the area on it.
//   hod.room_at(x, y) -> room, x0, y0, x1, y1 or nil: the room byte at that point and its extent along that cell row
//     and column (stage pixels); nil: no stage map, off the map, or a cell with no room (0).
static int api_rooms(lua_State* L) {
  DvCells c;
  if (!dv_cells_args(L, "hod.rooms", &c)) {
    lua_pushnil(L);
    return 1;
  }
  int32_t (*runs)[4] = (int32_t(*)[4])lua_newuserdatauv(L, sizeof(int32_t) * 4 * kMaxCellRuns, 0);
  lm_charge(L, kGetCost + (size_t)c.w * (size_t)c.h / 8);
  bh_engine_enter(L);
  uint8_t* base = c.base;
  int n = dv_room_runs(c.cx0, c.cy0, c.w, c.h,
                       dv_reader(base, SOLID_ROOM, CellReader::kMost),
                       runs, kMaxCellRuns);
  bh_engine_leave(L);
  lm_charge(L, (size_t)n * 4);
  lua_createtable(L, n * 4, 0);
  for (int i = 0; i < n; i++)
    for (int k = 0; k < 4; k++) lua_pushinteger(L, runs[i][k]), lua_rawseti(L, -2, i * 4 + k + 1);
  return 1;
}
static int api_room_at(lua_State* L) {
  int okx = 0, oky = 0;
  const double x = lua_tonumberx(L, 1, &okx), y = lua_tonumberx(L, 2, &oky);
  if (!okx || !oky || !std::isfinite(x) || !std::isfinite(y) || fabs(x) > 1e7 || fabs(y) > 1e7)
    return luaL_error(L, "hod.room_at: x, y must be numbers (stage pixels)");
  lm_charge(L, kGetCost * 4);
  double sw = 0, sh = 0;
  uint8_t* base = game_read_base();
  if (!base || !g_game.cell || !g_game.stage_size || !g_game.stage_size(base, &sw, &sh) || !(sw >= 16) || !(sh >= 16) ||
      sw > 1e6 || sh > 1e6) {
    lua_pushnil(L);
    return 1;
  }
  double r[4];
  bh_engine_enter(L);
  const int rm = dv_room_at(solid_div(x), solid_div(y), (int32_t)(sw / 16), (int32_t)(sh / 16),
                            dv_reader(base, SOLID_ROOM, 32),
                            r);
  bh_engine_leave(L);
  if (rm <= 0) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushinteger(L, rm);
  for (int i = 0; i < 4; i++) lua_pushnumber(L, r[i]);
  return 5;
}
//   hod.ai_view() -> array (<= 64): what the proxy's own enemy code decided about the room in the last complete
//     frame, one record per enemy it ran for (bh_aiview.h): {x, y, who, handle (the game's), room = {x0, y0, x1, y1},
//     stock = {x0, y0, x1, y1} (boss copies: the stock room their values were made for), shapes = {{label, kind =
//     "rect" | "point" | "line", x0, y0, x1, y1}, ...} (<= 16), src = "room" (the room code: boss copies) | "engine"
//     (the AI engine's senses: TARGET, SIGHT / NO SIGHT, WALL / NO WALL, LEDGE / NO LEDGE, PATROL)}; room / stock
//     left out when unknown. Each call keeps
//     the capture on for 0.5 s; the first call after a pause returns an empty array.
static void dv_push_rect(lua_State* L, const float* v, const char* name) {
  lua_createtable(L, 0, 4);
  lua_pushnumber(L, v[0]), lua_setfield(L, -2, "x0");
  lua_pushnumber(L, v[1]), lua_setfield(L, -2, "y0");
  lua_pushnumber(L, v[2]), lua_setfield(L, -2, "x1");
  lua_pushnumber(L, v[3]), lua_setfield(L, -2, "y1");
  lua_setfield(L, -2, name);
}
static int api_ai_view(lua_State* L) {
  bhav::ask(GetTickCount64());
  // (scratch as a userdata under the result: a raise while the table is built leaks nothing)
  bhav::Rec* got = (bhav::Rec*)lua_newuserdatauv(L, sizeof(bhav::Rec) * bhav::kRecs, 0);
  const int n = bhav::take(g_frame_no.load(std::memory_order_relaxed), got, bhav::kRecs);
  size_t shapes = 0;
  for (int i = 0; i < n; i++) shapes += got[i].n;
  lm_charge(L, kGetCost * (2 + 4 * (size_t)n + 2 * shapes));
  static const char* const kKind[] = {"", "rect", "point", "line"};
  lua_createtable(L, n, 0);
  for (int i = 0; i < n; i++) {
    const bhav::Rec& r = got[i];
    lua_createtable(L, 0, 8);
    lua_pushnumber(L, r.x), lua_setfield(L, -2, "x");
    lua_pushnumber(L, r.y), lua_setfield(L, -2, "y");
    lua_pushlstring(L, r.who, strnlen(r.who, sizeof r.who)), lua_setfield(L, -2, "who");
    lua_pushinteger(L, (lua_Integer)r.handle), lua_setfield(L, -2, "handle");
    lua_pushstring(L, r.src == 1 ? "engine" : "room"), lua_setfield(L, -2, "src");
    if (r.has_room) dv_push_rect(L, r.room, "room");
    if (r.has_stock) dv_push_rect(L, r.stock, "stock");
    lua_createtable(L, r.n, 0);
    for (int k = 0; k < r.n && k < bhav::kShapes; k++) {
      const bhav::Shape& s = r.s[k];
      lua_createtable(L, 0, 6);
      lua_pushlstring(L, s.label, strnlen(s.label, sizeof s.label)), lua_setfield(L, -2, "label");
      lua_pushstring(L, kKind[s.kind <= 3 ? s.kind : 0]), lua_setfield(L, -2, "kind");
      lua_pushnumber(L, s.v[0]), lua_setfield(L, -2, "x0");
      lua_pushnumber(L, s.v[1]), lua_setfield(L, -2, "y0");
      lua_pushnumber(L, s.v[2]), lua_setfield(L, -2, "x1");
      lua_pushnumber(L, s.v[3]), lua_setfield(L, -2, "y1");
      lua_rawseti(L, -2, k + 1);
    }
    lua_setfield(L, -2, "shapes");
    lua_rawseti(L, -2, i + 1);
  }
  return 1;
}
//   hod.debug_feed(name [, stamp [, max]]) -> shapes, stamp: the shapes an outside tool wrote to
//     <exe folder>\hodmods\debug\<name>.txt (bh_feed.h: name 1-32 of A-Z a-z 0-9 _ -, a bad name raises), {{kind =
//     "rect" | "point" | "line", x0,
//     y0, x1, y1, color = 0xRRGGBB (left out for "-"), label}, ...} (<= 4096), and the feed's stamp; given the stamp of
//     the shapes the script already has: false, stamp while it is the same (nothing built). nil: no such file (or too
//     big). max (1-4096, default 4096): at most that many of the first shapes built (a frame handler's budget). The
//     file is looked at again at most once a second and read again only when it changed.
static int api_debug_feed(lua_State* L) {
  size_t nlen = 0;
  const char* name = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, &nlen) : nullptr;
  if (!name || !bhfeed::name_ok(name, nlen))
    return luaL_error(L, "hod.debug_feed: name must be 1-32 of A-Z a-z 0-9 _ -");
  int okh = 0;
  const lua_Integer have = lua_isnoneornil(L, 2) ? -1 : lua_tointegerx(L, 2, &okh);
  if (!lua_isnoneornil(L, 2) && !okh) return luaL_error(L, "hod.debug_feed: stamp must be an integer");
  int okm = 1;
  const lua_Integer mx = lua_isnoneornil(L, 3) ? bhfeed::kLines : lua_tointegerx(L, 3, &okm);
  if (!okm || mx < 1 || mx > bhfeed::kLines) return luaL_error(L, "hod.debug_feed: max must be an integer 1-4096");
  lm_charge(L, kGetCost * 4);
  const uint32_t h = have >= 0 && have <= 0xFFFFFFFF ? (uint32_t)have : 0;
  uint32_t stamp = 0;
  bool copied = false;
  int n = bhfeed::get(name, nlen, GetTickCount64(), h, nullptr, &stamp, &copied);   // (first: changed at all?)
  if (n < 0) {
    lua_pushnil(L);
    return 1;
  }
  if (have >= 0 && stamp == h) {
    lua_pushboolean(L, 0);
    lua_pushinteger(L, (lua_Integer)stamp);
    return 2;
  }
  // (scratch as a userdata under the result, only max shapes: a raise while the table is built leaks nothing)
  bhfeed::Shape* got = (bhfeed::Shape*)lua_newuserdatauv(L, sizeof(bhfeed::Shape) * (size_t)mx, 0);
  n = bhfeed::get(name, nlen, GetTickCount64(), h, got, &stamp, &copied, (int)mx);
  if (n < 0 || !copied) {   // (gone, or the same again, between the two looks)
    if (n < 0) lua_pushnil(L);
    else lua_pushboolean(L, 0), lua_pushinteger(L, (lua_Integer)stamp);
    return n < 0 ? 1 : 2;
  }
  if (n > mx) n = (int)mx;
  lm_charge(L, kGetCost * (2 + 2 * (size_t)n));
  static const char* const kKind[] = {"", "rect", "point", "line"};
  lua_createtable(L, n, 0);
  for (int i = 0; i < n; i++) {
    const bhfeed::Shape& q = got[i];
    lua_createtable(L, 0, 7);
    lua_pushstring(L, kKind[q.kind <= 3 ? q.kind : 0]), lua_setfield(L, -2, "kind");
    lua_pushnumber(L, q.v[0]), lua_setfield(L, -2, "x0");
    lua_pushnumber(L, q.v[1]), lua_setfield(L, -2, "y0");
    lua_pushnumber(L, q.v[2]), lua_setfield(L, -2, "x1");
    lua_pushnumber(L, q.v[3]), lua_setfield(L, -2, "y1");
    if (q.rgb != bhfeed::kNoColor) lua_pushinteger(L, (lua_Integer)q.rgb), lua_setfield(L, -2, "color");
    lua_pushlstring(L, q.label, strnlen(q.label, sizeof q.label)), lua_setfield(L, -2, "label");
    lua_rawseti(L, -2, i + 1);
  }
  lua_pushinteger(L, (lua_Integer)stamp);
  return 2;
}
// ---- ray_cell (spec v0.56): the first stopping cell along a segment
static const int32_t kMaxRayCells = 4096;
// The default stop rule: the wall / ceiling bit (0x02) of a non-slope code (< 0x40): full and half solid blocks
// (0x03, 0x23, 0x33, 0x07, 0x0B ...) and off the map (0x03); ledges, platforms, water and slopes let the ray on
static inline bool dv_ray_stops_default(int code) { return code >= 0 && code < 0x40 && (code & 0x02); }
// Walks the 16 px cells the segment (x0, y0) -> (x1, y1) crosses, in order from the start's cell (grid traversal; at
// an exact corner the x neighbour first, so a ray never slips between two diagonal cells), until a cell stops it (cls:
// class != 0, else the default rule), the end's cell is passed, or kMaxRayCells cells. 1: hit, out_c = cx, cy, code,
// out_p = where the segment enters that cell (the start for the start's cell); 0: none; -1: the reader failed (no
// stage). Plain function: the tests drive it with a fake reader.
template <class Read>
static int dv_ray(double x0, double y0, double x1, double y1, const uint8_t* cls, Read read, int32_t out_c[3],
                  double out_p[2], int32_t* walked = nullptr) {
  int32_t cx = solid_div(x0), cy = solid_div(y0), ex = solid_div(x1), ey = solid_div(y1);
  double dx = x1 - x0, dy = y1 - y0, inf = HUGE_VAL;
  int sx = dx > 0 ? 1 : dx < 0 ? -1 : 0, sy = dy > 0 ? 1 : dy < 0 ? -1 : 0;
  double tmx = sx ? ((sx > 0 ? (cx + 1) * 16.0 : cx * 16.0) - x0) / dx : inf, tdx = sx ? 16.0 / fabs(dx) : inf;
  double tmy = sy ? ((sy > 0 ? (cy + 1) * 16.0 : cy * 16.0) - y0) / dy : inf, tdy = sy ? 16.0 / fabs(dy) : inf;
  double t = 0;
  for (int32_t n = 0; n < kMaxRayCells; n++) {
    if (walked) *walked = n + 1;
    int v = read(cx, cy);
    if (v < 0) return -1;
    if (cls ? cls[v & 0xFF] != 0 : dv_ray_stops_default(v)) {
      out_c[0] = cx, out_c[1] = cy, out_c[2] = v & 0xFF;
      out_p[0] = x0 + dx * t, out_p[1] = y0 + dy * t;
      return 1;
    }
    if ((cx == ex && cy == ey) || (!sx && !sy)) return 0;
    double ax = cx == ex ? inf : tmx, ay = cy == ey ? inf : tmy;   // (an axis at the end's column / row stays: a
    if (ax == inf && ay == inf) return 0;                           //  segment ending on a corner keeps its end cell)
    if (ax <= ay) t = tmx, cx += sx, tmx += tdx;
    else t = tmy, cy += sy, tmy += tdy;
    if (t > 1) return 0;   // (rounding past the end)
  }
  return 0;
}
static int api_ray_cell(lua_State* L) {
  double a[4];
  for (int i = 0; i < 4; i++) {
    int isnum = 0;
    a[i] = lua_tonumberx(L, i + 1, &isnum);
    if (!isnum || !std::isfinite(a[i]) || fabs(a[i]) > 1e7)
      return luaL_error(L, "hod.ray_cell: x0, y0, x1, y1 must be numbers (stage pixels)");
  }
  uint8_t table[256];
  bool use_cls = !lua_isnoneornil(L, 5);
  if (use_cls) {
    size_t len = 0;
    const char* cls = lua_type(L, 5) == LUA_TSTRING ? lua_tolstring(L, 5, &len) : nullptr;
    if (!cls || len != 256)
      return luaL_error(L, "hod.ray_cell: classes must be a string of 256 bytes (non-zero: that code stops the ray) or nil");
    memcpy(table, cls, 256);
  }
  uint8_t* base = game_read_base();
  if (!base || !g_game.cell) {
    lm_charge(L, kGetCost);
    lua_pushnil(L);
    return 1;
  }
  int32_t c[3] = {0, 0, 0}, walked = 0;
  double p[2] = {0, 0};
  bh_engine_enter(L);
  int r = dv_ray(a[0], a[1], a[2], a[3], use_cls ? table : nullptr,
                 dv_reader(base, SOLID_READ, 32), c, p, &walked);
  bh_engine_leave(L);
  lm_charge(L, kGetCost + (size_t)walked / 8);
  if (r < 0) {
    lua_pushnil(L);
    return 1;
  }
  if (r == 0) {
    lua_pushboolean(L, 0);
    return 1;
  }
  lua_pushinteger(L, c[0]);
  lua_pushinteger(L, c[1]);
  lua_pushinteger(L, c[2]);
  lua_pushnumber(L, p[0]);
  lua_pushnumber(L, p[1]);
  return 5;
}
static int api_cell_mask(lua_State* L) {
  double x, y;
  xy_args(L, "hod.cell_mask", &x, &y);
  lm_charge(L, kGetCost * 2);
  uint16_t rows[16] = {};
  int kind = 0, water = 0, r = -1;
  uint8_t* base = game_read_base();
  bh_engine_enter(L);
  if (base && g_cell_mask) r = g_cell_mask(base, solid_div(x), solid_div(y), rows, &kind, &water);
  bh_engine_leave(L);
  static const char* const kKinds[] = {"solid", "platform", "hazard", "hazard-platform"};
  if (r != 1 || kind < 0 || kind > 3) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushstring(L, kKinds[kind]);
  lua_pushboolean(L, water != 0);
  lua_createtable(L, 16, 0);
  for (int i = 0; i < 16; i++) lua_pushinteger(L, rows[i]), lua_rawseti(L, -2, i + 1);
  return 3;
}

// ---- WASM imports (the same calls; parity with Lua, user 2026-12-03). Buffers are the caller's, as the other imports.
//   key(name, len) -> i32: 1 held (and the game in front), 0 not; an unknown name traps.
//   collision_boxes(dst, max) -> i32 n: up to max boxes (<= 1024), kDvBoxDoubles f64 each: kind (1 rect, 2 circle,
//     3 quad), x0, y0, x1, y1 (bounds), cx, cy, r (circle, else 0), flags, list, query (0/1), owner (0 other,
//     1 player, 2 enemy), then the quad's x1, y1 .. x4, y4 (else 0). Keeps the capture on, as the Lua call.
//   cells(x0, y0, x1, y1, dst, max, rect) -> i32: the cell codes (one byte each, row-major) of the area clamped to the
//     map and to max cells (<= 16384; its bottom rows cut), rect i32[4] = cx, cy, w, h; the count w * h, or -1 (nil).
//   cell_runs(x0, y0, x1, y1, classes, dst, max) -> i32: the Lua call's runs, classes 256 bytes, dst i32[4] per run
//     (cx, cy, n, code), up to max runs (<= 4096); the count, or -1 (nil).
//   cell_mask(x, y, rows) -> i32: 0 nil (a stock cell or no shape table), else kind + 1 (1 solid, 2 platform,
//     3 hazard, 4 hazard-platform) | 0x100 when water; rows i32[16] the row masks (rows[0] the top row).
static const int kDvBoxDoubles = 20;
static bool dv_area_ok(double x0, double y0, double x1, double y1) {
  const double a[4] = {x0, y0, x1, y1};
  for (double v : a)
    if (!std::isfinite(v) || fabs(v) > 1e7) return false;
  return true;
}
m3ApiRawFunction(wapi_key) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  if (len < 1 || len > 15) m3ApiTrap("hod.key: unknown key");
  m3ApiCheckMem(p, (size_t)len);
  char name[16];
  memcpy(name, p, (size_t)len);
  name[len] = 0;
  int code = dv_key_code(name);
  if (code < 0) m3ApiTrap("hod.key: unknown key");
  if (!wm_pay(runtime, kGetCost * (code >= 0x10000 ? 4 : 1))) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(dv_key_down(code) ? 1 : 0);
}
m3ApiRawFunction(wapi_collision_boxes) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(double*, dst);
  m3ApiGetArg(int32_t, max);
#ifdef HOD_FORK_HOST
  if (max < 0) m3ApiTrap("hod.collision_boxes: max is 0 or more");
#else
  if (max > bhcv::kRecs || max < 0) m3ApiTrap("hod.collision_boxes: max is 0-1024");
#endif
  if (max) m3ApiCheckMem(dst, (size_t)max * kDvBoxDoubles * sizeof(double));
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  bhcv::ask(GetTickCount64());
  max = (std::min)(max, bhcv::count(g_frame_no.load(std::memory_order_relaxed)));
  if (!max) m3ApiReturn(0);
  bhcv::Rec* got = (bhcv::Rec*)malloc(sizeof(bhcv::Rec) * (size_t)max);
  if (!got) m3ApiReturn(0);
  int n = bhcv::take(g_frame_no.load(std::memory_order_relaxed), got, max);
  if (!wm_pay(runtime, kGetCost * 2 * (uint64_t)n)) {
    free(got);
    m3ApiTrap(wm_pay_trap(runtime));
  }
  for (int i = 0; i < n; i++) {
    const bhcv::Rec& r = got[i];
    double v[kDvBoxDoubles] = {(double)r.kind, r.bx0, r.by0, r.bx1, r.by1,
                               r.kind == 2 ? r.v[0] : (r.bx0 + r.bx1) * .5,
                               r.kind == 2 ? r.v[1] : (r.by0 + r.by1) * .5, r.kind == 2 ? r.v[2] : 0.0,
                               (double)r.flags, (double)r.list, (double)(r.query ? 1 : 0),
                               (double)(r.owner <= 2 ? r.owner : 0)};
    if (r.kind == 3)
      for (int k = 0; k < 8; k++) v[12 + k] = r.v[k];
    memcpy(dst + (size_t)i * kDvBoxDoubles, v, sizeof v);
  }
  free(got);
  m3ApiReturn(n);
}
m3ApiRawFunction(wapi_cells) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x0);
  m3ApiGetArg(double, y0);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  m3ApiGetArgMem(uint8_t*, dst);
  m3ApiGetArg(int32_t, max);
  m3ApiGetArgMem(int32_t*, rect);
  if (!dv_area_ok(x0, y0, x1, y1)) m3ApiTrap("hod.cells: x0, y0, x1, y1 must be numbers (stage pixels)");
  if (max < 1 || max > kMaxCellsCall) m3ApiTrap("hod.cells: max is 1-16384");
  m3ApiCheckMem(dst, (size_t)max);
  m3ApiCheckMem(rect, 16);
  const double a[4] = {x0, y0, x1, y1};
  DvCells c;
  if (!dv_cells_rect(a, max, &c)) {
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(-1);
  }
  size_t n = (size_t)c.w * (size_t)c.h;
  if (!wm_pay(runtime, kGetCost + n / 8)) m3ApiTrap(wm_pay_trap(runtime));
  CellReader read = dv_reader(c.base, SOLID_READ, CellReader::kMost);
  for (int32_t y = 0; y < c.h; y++)
    for (int32_t x = 0; x < c.w; x++) {
      int v = read(c.cx0 + x, c.cy0 + y);
      dst[(size_t)y * c.w + x] = (uint8_t)(v < 0 ? 0 : v);
    }
  const int32_t r4[4] = {c.cx0, c.cy0, c.w, c.h};
  memcpy(rect, r4, sizeof r4);
  m3ApiReturn((int32_t)n);
}
// ray_cell(x0, y0, x1, y1, classes, use_classes, out) -> 1 hit (out f64[5] = cx, cy, code, hx, hy), 0 none, -1 no stage
m3ApiRawFunction(wapi_ray_cell) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x0);
  m3ApiGetArg(double, y0);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  m3ApiGetArgMem(const uint8_t*, cls);
  m3ApiGetArg(int32_t, use_cls);
  m3ApiGetArgMem(double*, out);
  if (!dv_area_ok(x0, y0, x1, y1)) m3ApiTrap("hod.ray_cell: x0, y0, x1, y1 must be numbers (stage pixels)");
  if (use_cls != 0 && use_cls != 1) m3ApiTrap("hod.ray_cell: use_classes is 0 or 1");
  if (use_cls) m3ApiCheckMem(cls, 256);
  m3ApiCheckMem(out, 5 * sizeof(double));
  uint8_t table[256];
  if (use_cls) memcpy(table, cls, 256);
  uint8_t* base = game_read_base();
  if (!base || !g_game.cell) {
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(-1);
  }
  int32_t c[3] = {0, 0, 0}, walked = 0;
  double p[2] = {0, 0};
  int r = dv_ray(x0, y0, x1, y1, use_cls ? table : nullptr,
                 dv_reader(base, SOLID_READ, 32), c, p, &walked);
  if (!wm_pay(runtime, kGetCost + walked / 8)) m3ApiTrap(wm_pay_trap(runtime));
  if (r == 1) {
    const double o[5] = {(double)c[0], (double)c[1], (double)c[2], p[0], p[1]};
    memcpy(out, o, sizeof o);
  }
  m3ApiReturn(r);
}
m3ApiRawFunction(wapi_cell_runs) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x0);
  m3ApiGetArg(double, y0);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  m3ApiGetArgMem(const uint8_t*, cls);
  m3ApiGetArgMem(int32_t*, dst);
  m3ApiGetArg(int32_t, max);
  if (!dv_area_ok(x0, y0, x1, y1)) m3ApiTrap("hod.cell_runs: x0, y0, x1, y1 must be numbers (stage pixels)");
  if (max < 0 || max > kMaxCellRuns) m3ApiTrap("hod.cell_runs: max is 0-4096");
  m3ApiCheckMem(cls, 256);
  if (max) m3ApiCheckMem(dst, (size_t)max * 16);
  const double a[4] = {x0, y0, x1, y1};
  DvCells c;
  if (!dv_cells_rect(a, kMaxCellsCall, &c)) {
    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(-1);
  }
  if (!wm_pay(runtime, kGetCost + (size_t)c.w * (size_t)c.h / 8)) m3ApiTrap(wm_pay_trap(runtime));
  if (!max) m3ApiReturn(0);
  uint8_t table[256];
  memcpy(table, cls, 256);
  int32_t(*runs)[4] = (int32_t(*)[4])malloc(sizeof(int32_t) * 4 * (size_t)max);
  if (!runs) m3ApiReturn(0);
  uint8_t* base = c.base;
  int n = dv_cell_runs(c.cx0, c.cy0, c.w, c.h, table,
                       dv_reader(base, SOLID_READ, CellReader::kMost),
                       runs, max);
  memcpy(dst, runs, sizeof(int32_t) * 4 * (size_t)n);
  free(runs);
  if (!wm_pay(runtime, (uint64_t)n)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(n);
}
m3ApiRawFunction(wapi_cell_mask) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArgMem(int32_t*, out);
  if (!std::isfinite(x) || !std::isfinite(y) || fabs(x) > 2e9 || fabs(y) > 2e9)
    m3ApiTrap("hod.cell_mask: x and y must be numbers (at most 2e9 away)");
  m3ApiCheckMem(out, 64);
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  uint16_t rows[16] = {};
  int kind = 0, water = 0, r = -1;
  uint8_t* base = game_read_base();
  if (base && g_cell_mask) r = g_cell_mask(base, solid_div(x), solid_div(y), rows, &kind, &water);
  if (r != 1 || kind < 0 || kind > 3) m3ApiReturn(0);
  int32_t w[16];
  for (int i = 0; i < 16; i++) w[i] = rows[i];
  memcpy(out, w, sizeof w);
  m3ApiReturn((kind + 1) | (water ? 0x100 : 0));
}
