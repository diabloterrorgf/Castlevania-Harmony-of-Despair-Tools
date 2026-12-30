// bh_solid.h: script-made solid terrain (spec "Solid cells", Dana's request 1: Order of Ecclesia's Cubus as a script
// mod), included by bh_api.h inside namespace bh after bh_inputsup.h. Lua:
//   hod.solid_box(owner, x0, y0, x1, y1, ticks [, shape]) -> n: every 16x16 stage cell the box [x0, x1) x [y0, y1)
//     (world pixels) covers is made solid for every walker (players, enemies, items: the game's own push-out,
//     landing, wall and head-bump rules) for `ticks` stage frames (1-3600), by the game's own terrain overlay layer
//     (stage + 24, a byte per cell that the cell read 823C31D8 answers before the main grid); only cells the stage
//     leaves empty (main attribute 0, overlay 0) are filled, so real terrain is never weakened. A cell this owner
//     already holds gets the new time (a refresh). n: the cells of the box this owner now holds (0 for a stale owner,
//     no stage, every cell taken or the cap reached). owner: a player, enemy, actor or shot handle, or nil (the mod
//     itself); its cells go when it does. At most 64 cells per box (OpenHoD: 6,249). shape: "full" (default: attribute 0x03, the whole
//     cell) or "bottom" (0x33, the stock bottom half block: rows 8-15 solid, its top 8 px into the cell), so a block
//     resting on a half ledge (0x21 / 0x31, also 8 px in) can stand flush on it. Asking for a cell this owner holds in
//     the other shape changes it. An older proxy ignores the argument and makes full cells: a script can tell by
//     reading the cell back with hod.cell. Bodies can walk along a bottom row and off it: the game's walk check stops
//     on any 0x33 in the body's lowest rows (a stock 0x33 traps a player standing on it), so the cell read answers
//     0x00 in a script 0x33's rows 0-7 to every caller but the four probes, and to the walk check only while the body
//     stands on that cell (features.h behaviour_cell_read).
//   hod.solid_clear(owner [, x0, y0, x1, y1]) -> n: this mod's cells of that owner (nil: the mod's own), all or those
//     in the box, made empty again; n cleared.
//   hod.cell(x, y) -> code, script or nil: what the cell read answers at (x, y) (the overlay byte when non-zero, else
//     the main grid's low byte; 0x03 off the grid) and whether a script's solid cell is there; nil without a stage.
// WASM: solid_box(owner, x0, y0, x1, y1, ticks) -> i32 n; solid_box_shape(owner, x0, y0, x1, y1, ticks, shape) -> i32 n
//   (shape 0 full, 1 bottom; another value traps); solid_clear(owner, x0, y0, x1, y1) -> i32 n (a NaN x0: all);
//   cell(x, y) -> i32 code | 0x100 when a script cell, -1 without a stage. owner 0: the mod itself.
// Cells go: when their time is used, their owner's handle goes stale or their mod goes off (the sweep at each stage
// frame mark), at stage start and stage end, on the mod's unload, and on hod.solid_clear. A clear writes 0 only when
// the byte still holds the fill's code (0x03 or 0x33) and the stage still has the overlay the fill wrote into (no
// write into another map's).
// Caps: 64 cells per mod, 256 in all, 64 a box; OpenHoD: any number of cells (memory), a box as large as one handler's
// script budget pays for (kSolidBoxMax). Each machine runs its own scripts, so each fills its own cells: nothing is synced
// (the game's own terrain queries answer locally for every walker, as Dana's compiled Cubus).
// Locks: one SRW leaf lock (g_solid_lk); under it only plain guest byte reads and writes (the bridge's cell op) and
// the handle table's own leaf lock (the owners' liveness), never a game call or any lock that waits on another, so it
// can never join the collision lock's wait cycle (KNOWN_BUGS.md).
#pragma once
// (included by bh_api.h inside namespace bh, after bh_inputsup.h)

static const int kSolidMaxTicks = 3600;
#ifdef HOD_FORK_HOST
static const int kSolidMax = INT32_MAX, kSolidPerMod = INT32_MAX;
// A cell costs 4 * kGetCost instructions: a whole handler's budget pays for no more than these
static const int kSolidBoxMax = 6249;
static_assert((int64_t)kGetCost * (1 + 4 * (int64_t)kSolidBoxMax) <= kHandlerBudget, "a solid box within one handler's budget");
#define BH_SOLID_BOX_MAX "6249"
#else
static const int kSolidMax = 256, kSolidPerMod = 64, kSolidBoxMax = 64;
#define BH_SOLID_BOX_MAX "64"
#endif
static const int kSolidStatMods = 0x10000;   // (every mod index: bh_loader.h's kMaxMods)
// The cell codes a script may fill, by shape (0 full, 1 bottom): COLLISION_SHAPES_SCOPE.md 1, 0x20 = a half cell and
// 0x10 its bottom half, game-tested. The bridge takes the code in op's bits 8-15 (solid_op; 0 there means 0x03).
static const uint8_t kSolidCodes[] = {0x03, 0x33};
static const int kSolidShapes = (int)(sizeof(kSolidCodes) / sizeof(kSolidCodes[0]));
static inline int solid_op(int op, uint8_t code) { return op | (int)code << 8; }
struct SolidCell {
  uint32_t key;       // solid_key(cx, cy); 0: an empty place of the map
  const Mod* mod;     // null: no cell here any more
  uint64_t owner;     // the object handle, 0 = the mod itself
  int32_t cx, cy;     // the cell
  uint32_t stamp;     // the overlay the fill wrote into (stage + 24)
  uint32_t until;     // the stage frame mark (g_frame_no) it goes at
  uint8_t code;       // the byte the fill wrote (kSolidCodes)
};
// By cell (bh_livemap.h), so that the cell read's question (solid_at, for every probe while a cell lives) costs the same
// with thousands of them. Under g_solid_lk; a dropped cell's place is used again or goes at the next rebuild
static LiveMap<SolidCell, &SolidCell::key> g_solid;
// A grid cell's key, 0 outside any grid (a stage is at most 4,095 cells a side)
static inline uint32_t solid_key(int32_t cx, int32_t cy) {
  return cx < 0 || cy < 0 || cx >= 0xFFFF || cy >= 0xFFFF ? 0 : (uint32_t)(cx + 1) << 16 | (uint32_t)(cy + 1);
}
static int g_solid_used;   // live entries
static SRWLOCK g_solid_lk = SRWLOCK_INIT;
static std::atomic<int> g_solid_n{0};   // (the sweep's quick test)
struct SolidStats {
  uint32_t made, refused_taken, refused_cap;
};
static SolidStats g_solid_stats[kSolidStatMods];   // (this stage's, per mod index; under g_solid_lk)

static inline int32_t solid_div(double v) { return (int32_t)std::floor(v / 16.0); }

// Under g_solid_lk: makes entry c free, and its cell empty again when it still holds the fill's byte
static void solid_drop(SolidCell& c, uint8_t* base) {
  if (!c.mod) return;
  if (base && g_game.cell) {
    uint32_t st = c.stamp;
    g_game.cell(base, solid_op(SOLID_CLEAR, c.code), c.cx, c.cy, &st);
  }
  c.mod = nullptr;
  g_solid_used--;
  g_solid_n.store(g_solid_used, std::memory_order_relaxed);
}

static bool solid_owner_live(uint64_t owner) {
  if (!owner) return true;
  Kind k = handle_kind(owner);
  return (k == K_PLAYER || k == K_ENEMY || k == K_ACTOR || k == K_SHOT) && handle_get(g_handles, owner, k, nullptr);
}

// The box's cell range; false when the box is empty or past the limits (why: the error text)
static bool solid_range(double x0, double y0, double x1, double y1, int32_t r[4], const char** why) {
  for (double v : {x0, y0, x1, y1})
    if (!std::isfinite(v) || std::fabs(v) > 1e6) return *why = "x0, y0, x1 and y1 must be numbers (at most 1e6 away)", false;
  if (!(x1 > x0) || !(y1 > y0)) return *why = "the box must have x1 > x0 and y1 > y0", false;
  r[0] = solid_div(x0), r[1] = solid_div(y0);
  r[2] = (int32_t)std::ceil(x1 / 16.0) - 1, r[3] = (int32_t)std::ceil(y1 / 16.0) - 1;
  if ((int64_t)(r[2] - r[0] + 1) * (int64_t)(r[3] - r[1] + 1) > kSolidBoxMax)
    return *why = "the box covers more than " BH_SOLID_BOX_MAX " cells", false;
  return true;
}

// hod.solid_box's work: the cells of range r this owner holds after the call (shape: kSolidCodes' index)
static int solid_fill(const Mod* mod, uint64_t owner, const int32_t r[4], int ticks, int shape = 0) {
  uint8_t* base = game_read_base();
  uint8_t code = kSolidCodes[shape >= 0 && shape < kSolidShapes ? shape : 0];
  if (!base || !g_game.cell || !solid_owner_live(owner)) return 0;
  uint32_t until = g_frame_no.load(std::memory_order_relaxed) + (uint32_t)ticks;
  int held = 0;
  AcquireSRWLockExclusive(&g_solid_lk);
  SolidStats* st = &g_solid_stats[mod->index];
  int mine = 0;
#ifndef HOD_FORK_HOST
  g_solid.each([&](const SolidCell& c) { mine += c.mod == mod; });
#endif
  for (int32_t cy = r[1]; cy <= r[3]; cy++)
    for (int32_t cx = r[0]; cx <= r[2]; cx++) {
      const uint32_t key = solid_key(cx, cy);
      SolidCell* have = key ? g_solid.find(key) : nullptr;
      uint32_t stamp = 0;
      if (have && have->mod) {   // (a script cell already: this owner's gets the new time; another's stays as it is)
        SolidCell& c = *have;
        if (c.mod != mod || c.owner != owner) {
          st->refused_taken++;
          continue;
        }
        stamp = c.stamp;
        if (c.code == code && g_game.cell(base, solid_op(SOLID_HELD, code), cx, cy, &stamp) == 1) {
          c.until = until;
          held++;
          continue;
        }
        solid_drop(c, base);   // (the other shape asked, the byte changed under it, or another map: filled afresh)
        mine--;
      }
      SolidCell* slot = nullptr;
      if (key && mine < kSolidPerMod && g_solid_used < kSolidMax)
        slot = g_solid.put(key, [](const SolidCell& c) { return c.mod != nullptr; });
      if (key && !slot) {
        st->refused_cap++;
        continue;
      }
      if (!key || g_game.cell(base, solid_op(SOLID_FILL, code), cx, cy, &stamp) != 1) {   // (stage terrain there, off the grid, or no stage)
        st->refused_taken++;
        continue;
      }
      *slot = {key, mod, owner, cx, cy, stamp, until, code};
      g_solid_used++, mine++, held++;
      st->made++;
    }
  g_solid_n.store(g_solid_used, std::memory_order_relaxed);
  ReleaseSRWLockExclusive(&g_solid_lk);
  return held;
}

// hod.solid_clear's work (r null: every cell of that owner); the cells cleared
static int solid_clear_owner(const Mod* mod, uint64_t owner, const int32_t* r) {
  if (!g_solid_n.load(std::memory_order_relaxed)) return 0;
  uint8_t* base = game_read_base();
  int n = 0;
  AcquireSRWLockExclusive(&g_solid_lk);
  g_solid.each([&](SolidCell& c) {
    if (c.mod != mod || c.owner != owner) return;
    if (r && (c.cx < r[0] || c.cx > r[2] || c.cy < r[1] || c.cy > r[3])) return;
    solid_drop(c, base);
    n++;
  });
  ReleaseSRWLockExclusive(&g_solid_lk);
  return n;
}

// Every cell (mod null), or a mod's: stage start / end, the mod's unload
static void solid_clear(const Mod* mod = nullptr) {
  if (!g_solid_n.load(std::memory_order_relaxed)) return;
  uint8_t* base = game_read_base();
  AcquireSRWLockExclusive(&g_solid_lk);
  g_solid.each([&](SolidCell& c) {
    if (!mod || c.mod == mod) solid_drop(c, base);
  });
  if (!g_solid_used) g_solid.clear();   // (its memory too)
  ReleaseSRWLockExclusive(&g_solid_lk);
}

// Each stage frame mark (bh_events.h ev_frame_mark): the cells whose time is used, whose owner went or whose mod is off
static void solid_sweep(uint32_t now) {
  if (!g_solid_n.load(std::memory_order_relaxed)) return;
  uint8_t* base = game_read_base();
  AcquireSRWLockExclusive(&g_solid_lk);
  g_solid.each([&](SolidCell& c) {
    if (c.mod && ((int32_t)(now - c.until) >= 0 || c.mod->off.load() || !solid_owner_live(c.owner))) solid_drop(c, base);
  });
  ReleaseSRWLockExclusive(&g_solid_lk);
}

// Whether a script cell is at (cx, cy)
static bool solid_at(int32_t cx, int32_t cy) {
  if (!g_solid_n.load(std::memory_order_relaxed)) return false;
  const uint32_t key = solid_key(cx, cy);
  if (!key) return false;
  AcquireSRWLockShared(&g_solid_lk);
  const SolidCell* c = g_solid.find(key);
  const bool yes = c && c->mod;
  ReleaseSRWLockShared(&g_solid_lk);
  return yes;
}

// stage_end (bh_events.h): one line per mod that made or was refused cells this stage, then fresh counters
static void solid_report(Mod& md) {
  AcquireSRWLockExclusive(&g_solid_lk);
  SolidStats s = g_solid_stats[md.index];
  g_solid_stats[md.index] = {};
  ReleaseSRWLockExclusive(&g_solid_lk);
  if (s.made || s.refused_taken || s.refused_cap)
#ifdef HOD_FORK_HOST
    mod_log(md, "solid cells this stage: %u made, %u refused (not empty), %u refused (no memory)",
#else
    mod_log(md, "solid cells this stage: %u made, %u refused (not empty), %u refused (the cap of 64 per mod, 256 in all)",
#endif
            s.made, s.refused_taken, s.refused_cap);
}

// hod.cell's work: the code (-1: no stage) at a world point
static int solid_code(double x, double y) {
  uint8_t* base = game_read_base();
  if (!base || !g_game.cell) return -1;
  uint32_t st = 0;
  return g_game.cell(base, SOLID_READ, solid_div(x), solid_div(y), &st);
}

// --- Lua ----------------------------------------------------------------------------------------------------------------
// The owner argument: a live object handle, nil (the mod), or an error; *ok false: not an object handle
static uint64_t solid_owner_arg(lua_State* L, int idx, const char* fn) {
  if (lua_isnoneornil(L, idx)) return 0;
  uint64_t h = lm_to_handle(L, idx, K_NONE);
  Kind k = h ? handle_kind(h) : K_NONE;
  if (!(k == K_PLAYER || k == K_ENEMY || k == K_ACTOR || k == K_SHOT))
    luaL_error(L, "%s: the owner must be a player, enemy, actor or shot handle, or nil", fn);
  return h;
}
static bool solid_box_args(lua_State* L, int idx, int32_t r[4], const char* fn) {
  double v[4];
  for (int i = 0; i < 4; i++) {
    int isnum = 0;
    v[i] = lua_tonumberx(L, idx + i, &isnum);
    if (!isnum) luaL_error(L, "%s: x0, y0, x1 and y1 must be numbers", fn);
  }
  const char* why = nullptr;
  if (!solid_range(v[0], v[1], v[2], v[3], r, &why)) luaL_error(L, "%s: %s", fn, why);
  return true;
}
static int api_solid_box(lua_State* L) {
  const char* fn = "hod.solid_box";
  uint64_t owner = solid_owner_arg(L, 1, fn);
  int32_t r[4];
  solid_box_args(L, 2, r, fn);
  int isnum = 0;
  lua_Integer t = lua_tointegerx(L, 6, &isnum);
  if (!isnum || t < 1 || t > kSolidMaxTicks) return luaL_error(L, "%s: ticks must be a whole number from 1 to 3600", fn);
  int shape = 0;
  if (!lua_isnoneornil(L, 7)) {
    const char* s = lua_type(L, 7) == LUA_TSTRING ? lua_tostring(L, 7) : nullptr;
    if (s && !strcmp(s, "bottom")) shape = 1;
    else if (!s || strcmp(s, "full")) return luaL_error(L, "%s: shape must be \"full\" or \"bottom\"", fn);
  }
  lm_charge(L, kGetCost * (1 + 4 * (r[2] - r[0] + 1) * (r[3] - r[1] + 1)));
  bh_engine_enter(L);
  int n = solid_fill(lm_of(L)->mod, owner, r, (int)t, shape);
  bh_engine_leave(L);
  lua_pushinteger(L, n);
  return 1;
}
static int api_solid_clear(lua_State* L) {
  const char* fn = "hod.solid_clear";
  uint64_t owner = solid_owner_arg(L, 1, fn);
  int32_t r[4];
  bool box = !lua_isnoneornil(L, 2);
  if (box) solid_box_args(L, 2, r, fn);
  lm_charge(L, kGetCost * 4);
  bh_engine_enter(L);
  int n = solid_clear_owner(lm_of(L)->mod, owner, box ? r : nullptr);
  bh_engine_leave(L);
  lua_pushinteger(L, n);
  return 1;
}
static int api_cell(lua_State* L) {
  double x, y;
  xy_args(L, "hod.cell", &x, &y);
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  int code = solid_code(x, y);
  bool script = code >= 0 && solid_at(solid_div(x), solid_div(y));
  bh_engine_leave(L);
  if (code < 0) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushinteger(L, code);
  lua_pushboolean(L, script);
  return 2;
}

// --- WebAssembly --------------------------------------------------------------------------------------------------------
static bool wsolid_owner(int32_t wh, uint64_t* out) {   // (false: not an object handle; a stale one: 0 cells)
  *out = 0;
  if (!wh) return true;
  uint64_t h = handle_of_wasm(wh);
  if (!h) return *out = ~0ull, true;   // (stale: matches no live owner; solid_fill refuses it, solid_clear finds none)
  Kind k = handle_kind(h);
  if (!(k == K_PLAYER || k == K_ENEMY || k == K_ACTOR || k == K_SHOT)) return false;
  *out = h;
  return true;
}
// solid_box and solid_box_shape: n (>= 0), or a trap's text in *trap
static int32_t wsolid_box(IM3Runtime runtime, int32_t wh, double x0, double y0, double x1, double y1, int32_t ticks,
                          int32_t shape, const char** trap) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint64_t owner = 0;
  if (!wsolid_owner(wh, &owner)) return *trap = "hod.solid_box: the owner must be a player, enemy, actor or shot handle, or 0", 0;
  int32_t r[4];
  const char* why = nullptr;
  if (!solid_range(x0, y0, x1, y1, r, &why)) return *trap = "hod.solid_box: a bad box (x1 > x0, y1 > y0, at most " BH_SOLID_BOX_MAX " cells)", 0;
  if (ticks < 1 || ticks > kSolidMaxTicks) return *trap = "hod.solid_box: ticks must be from 1 to 3600", 0;
  if (shape < 0 || shape >= kSolidShapes) return *trap = "hod.solid_box: shape must be 0 (full) or 1 (bottom)", 0;
  if (!wm_pay(runtime, kGetCost * (1 + 4 * (r[2] - r[0] + 1) * (r[3] - r[1] + 1)))) return *trap = wm_pay_trap(runtime), 0;
  return owner == ~0ull ? 0 : solid_fill(wm->mod, owner, r, ticks, shape);
}
m3ApiRawFunction(wapi_solid_box) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x0);
  m3ApiGetArg(double, y0);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  m3ApiGetArg(int32_t, ticks);
  const char* trap = nullptr;
  int32_t n = wsolid_box(runtime, wh, x0, y0, x1, y1, ticks, 0, &trap);
  if (trap) m3ApiTrap(trap);
  m3ApiReturn(n);
}
m3ApiRawFunction(wapi_solid_box_shape) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x0);
  m3ApiGetArg(double, y0);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  m3ApiGetArg(int32_t, ticks);
  m3ApiGetArg(int32_t, shape);
  const char* trap = nullptr;
  int32_t n = wsolid_box(runtime, wh, x0, y0, x1, y1, ticks, shape, &trap);
  if (trap) m3ApiTrap(trap);
  m3ApiReturn(n);
}
m3ApiRawFunction(wapi_solid_clear) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x0);
  m3ApiGetArg(double, y0);
  m3ApiGetArg(double, x1);
  m3ApiGetArg(double, y1);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint64_t owner = 0;
  if (!wsolid_owner(wh, &owner)) m3ApiTrap("hod.solid_clear: the owner must be a player, enemy, actor or shot handle, or 0");
  int32_t r[4];
  const char* why = nullptr;
  bool box = !std::isnan(x0);
  if (box && !solid_range(x0, y0, x1, y1, r, &why)) m3ApiTrap("hod.solid_clear: a bad box (x1 > x0, y1 > y0, at most " BH_SOLID_BOX_MAX " cells)");
  if (!wm_pay(runtime, kGetCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(owner == ~0ull ? 0 : solid_clear_owner(wm->mod, owner, box ? r : nullptr));
}
m3ApiRawFunction(wapi_cell) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!std::isfinite(x) || !std::isfinite(y) || std::fabs(x) > 2e9 || std::fabs(y) > 2e9)
    m3ApiTrap("hod.cell: x and y must be numbers (at most 2e9 away)");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  int code = solid_code(x, y);
  m3ApiReturn(code < 0 ? -1 : (code | (solid_at(solid_div(x), solid_div(y)) ? 0x100 : 0)));
}
