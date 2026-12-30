// bh_anchor.h: `hod.anchor` (spec §5.2; DSS step 5, Uranus's summons: Dana's AnchorSummon), included by bh_api.h inside
// namespace bh after bh_weaponclip.h. Lua:
//   hod.anchor(p, x, y, seconds) -> true / false: holds this machine's player p with its body's middle at (x, y) (world
//     pixels, p.x / p.y: +0x8EC / +0x8F0) for `seconds` (0 < s <= 600) of its updates: after each native update (before
//     after_update and the body history), features.h behaviour_anchor sets the middle to (x, y) and the position
//     (+0x8D4 / +0x8D8) and its copy (+0x8DC / +0x8E0) to (x, y) minus (middle - position) as that update left them, so
//     the native movement, gravity and knock-back of that update do not move it. An entry with `still` (hod.grab's ride)
//     holds the position itself (x, y) and moves the middle with it. x, y nil: where p
//     is now. hod.anchor(p, nil): released at once. A later call replaces the anchor (any mod; the latest call wins).
//     false: p is a remote copy (its machine moves it), or no memory is left for the table (one entry per anchored
//     player, as many as there are: no fixed count, T-recomp-fork-nolimit-script-tables e). Ends when the time is used,
//     the stage ends, another object takes p's address, or the mod that set it goes off.
// WASM: anchor(p, x, y, seconds) -> i32 1 / 0 (seconds <= 0: release; x or y NaN: where p is now).
#pragma once
// (included by bh_api.h inside namespace bh, after bh_weaponclip.h)

static const double kAnchorMaxSeconds = 600;
struct AnchorEntry {
  uint32_t guest;   // the player object (0 free)
  const Mod* mod;
  float x, y;
  double left;      // seconds of updates left
  bool still;       // the player's own speed goes to 0 too, and x, y is the position, not the middle (OpenHoD hod.grab's ride)
};
// One entry per anchored player, grown (realloc) as players are anchored; every access under g_anchor_lk, no pointer
// into it kept past the lock. Freed entries (guest 0) are used again first.
static AnchorEntry* g_anchor;
static int g_anchor_cap;
static SRWLOCK g_anchor_lk = SRWLOCK_INIT;
static std::atomic<int> g_anchor_n{0};

// Sets (seconds > 0) or releases (seconds <= 0) the guest player's anchor; false when no memory is left for it
static bool anchor_set(uint32_t guest, const Mod* mod, float x, float y, double seconds, bool still = false) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_anchor_lk);
  AnchorEntry* e = nullptr;
  for (int i = 0; i < g_anchor_cap && !e; i++)
    if (g_anchor[i].guest == guest) e = &g_anchor[i];
  if (!(seconds > 0)) {
    if (e) e->guest = 0, g_anchor_n.fetch_sub(1);
  } else {
    for (int i = 0; i < g_anchor_cap && !e; i++)
      if (!g_anchor[i].guest) e = &g_anchor[i], g_anchor_n.fetch_add(1);
    if (!e) {   // (every entry held: room for twice as many players)
      int cap = g_anchor_cap ? 2 * g_anchor_cap : 4;
      auto* n = cap > g_anchor_cap ? static_cast<AnchorEntry*>(realloc(g_anchor, sizeof(AnchorEntry) * (size_t)cap)) : nullptr;
      if (n) {
        for (int i = g_anchor_cap; i < cap; i++) n[i] = {};
        e = &n[g_anchor_cap], g_anchor = n, g_anchor_cap = cap, g_anchor_n.fetch_add(1);
      }
    }
    if (e) *e = {guest, mod, x, y, seconds, still};
    else ok = false;
  }
  ReleaseSRWLockExclusive(&g_anchor_lk);
  return ok;
}
// stage_start / stage_end (guest 0: all), another object at a player's address, a mod record going for good
static void anchor_clear(uint32_t guest = 0, const Mod* mod = nullptr) {
  if (!g_anchor_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_anchor_lk);
  for (int i = 0; i < g_anchor_cap; i++) {
    AnchorEntry& a = g_anchor[i];
    if (a.guest && (mod ? a.mod == mod : !guest || a.guest == guest)) a.guest = 0, g_anchor_n.fetch_sub(1);
  }
  ReleaseSRWLockExclusive(&g_anchor_lk);
}
// Releases the player's anchor when it is a ride's (a hod.anchor made since stays)
static void anchor_still_end(uint32_t guest) {
  if (!g_anchor_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_anchor_lk);
  for (int i = 0; i < g_anchor_cap; i++)
    if (g_anchor[i].guest == guest && g_anchor[i].still) g_anchor[i].guest = 0, g_anchor_n.fetch_sub(1);
  ReleaseSRWLockExclusive(&g_anchor_lk);
}
// The player update's (features.h, after the native update): the position to hold this update, and uses dt of its
// time; false when none (or it just ran out, or its mod is off: then it goes)
static bool anchor_take(uint32_t guest, double dt, float* x, float* y, bool* still = nullptr) {
  if (!guest || !g_anchor_n.load(std::memory_order_relaxed)) return false;
  bool hold = false;
  AcquireSRWLockExclusive(&g_anchor_lk);
  for (int i = 0; i < g_anchor_cap; i++) {
    AnchorEntry& a = g_anchor[i];
    if (a.guest != guest) continue;
    if (a.mod->off.load() || !(a.left > 0)) {
      a.guest = 0, g_anchor_n.fetch_sub(1);
      break;
    }
    *x = a.x, *y = a.y, hold = true;
    if (still) *still = a.still;
    a.left -= (dt > 0 && dt < 1) ? dt : 1.0 / 60;
    break;
  }
  ReleaseSRWLockExclusive(&g_anchor_lk);
  return hold;
}

// x / y from the call, or where p is now (NaN: unreadable)
static bool anchor_where(uint32_t g, double x, double y, float* fx, float* fy) {
  double cx = x, cy = y;
  if (!std::isfinite(cx) && !(game_field(g, PF_X, &cx) && std::isfinite(cx))) return false;
  if (!std::isfinite(cy) && !(game_field(g, PF_Y, &cy) && std::isfinite(cy))) return false;
  if (std::fabs(cx) > 1e6 || std::fabs(cy) > 1e6) return false;
  *fx = (float)cx, *fy = (float)cy;
  return true;
}

static int api_anchor(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.anchor: the first argument must be a player");
  bool release = lua_isnoneornil(L, 2) && lua_isnoneornil(L, 3) && lua_isnoneornil(L, 4);
  double x = NAN, y = NAN, s = 0;
  if (!release) {
    if (!lua_isnil(L, 2)) x = luaL_checknumber(L, 2);
    if (!lua_isnil(L, 3)) y = luaL_checknumber(L, 3);
    s = luaL_checknumber(L, 4);
    if (!std::isfinite(x) && !lua_isnil(L, 2)) return luaL_error(L, "hod.anchor: x must be a number or nil");
    if (!std::isfinite(y) && !lua_isnil(L, 3)) return luaL_error(L, "hod.anchor: y must be a number or nil");
    if (!(s > 0 && s <= kAnchorMaxSeconds)) return luaL_error(L, "hod.anchor: seconds must be more than 0, at most 600");
  }
  lm_charge(L, kGetCost);
  uint32_t g = player_guest(h);
  double local = 0;
  bool ok = false;
  bh_engine_enter(L);
  if (g && game_field(g, PF_LOCAL, &local) && local != 0) {
    float fx = 0, fy = 0;
    ok = release ? (anchor_set(g, lm->mod, 0, 0, 0), true)
                 : anchor_where(g, x, y, &fx, &fy) && anchor_set(g, lm->mod, fx, fy, s);
  }
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
m3ApiRawFunction(wapi_anchor) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, s);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wh) m3ApiTrap("hod.anchor: the first argument must be a player");
  if (std::isinf(x) || std::isinf(y) || std::isnan(s) || s > kAnchorMaxSeconds) m3ApiTrap("hod.anchor: bad x, y or seconds");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  double local = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || local == 0) m3ApiReturn(0);
  if (!(s > 0)) {
    anchor_set(g, wm->mod, 0, 0, 0);
    m3ApiReturn(1);
  }
  float fx = 0, fy = 0;
  m3ApiReturn(anchor_where(g, x, y, &fx, &fy) && anchor_set(g, wm->mod, fx, fy, s) ? 1 : 0);
}
