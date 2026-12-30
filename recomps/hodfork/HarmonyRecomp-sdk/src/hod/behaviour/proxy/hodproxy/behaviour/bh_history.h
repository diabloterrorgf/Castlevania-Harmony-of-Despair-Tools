// bh_history.h: DSS G6 `hod.body_history` (Pluto+3's shadow echo; spec §5.7 "a 48-frame body history"), included by
// bh_api.h inside namespace bh after bh_strike.h. Lua:
//   hod.body_history(p, n) -> x, y, frame, facing or nil: player p as its update n updates ago (0 = its latest update,
//     at most 47): the position the game draws it at (p.x, p.y), its body sprite's drawn frame (p.body.frame; nil when
//     that update could not read it) and its facing (1 right, -1 left). Fewer than n + 1 updates recorded (a new stage,
//     a new object): the oldest recorded (the compiled echo starts on the player: nathan_dss_combinations.h fills its
//     48 entries with the first). nil when none is recorded or p is a stale player (a non-player raises). Any player,
//     this machine's or a copy.
//     The compiled Pluto+3 draws (and hits from) the entry 8 updates before the latest: hod.body_history(p, 8).
// WASM: body_history(p, n, f64* dst4) -> i32 1 / 0 (x, y, frame (-1 unreadable), facing).
// Recorded at the end of each player update (bh_events.h ev_player_update, before its after_update handlers), only
// once a loaded mod names it (Lua source) or imports it (WASM); cleared at stage start and end.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kHistoryLen = 48, kHistoryPlayers = 16;
struct HistEntry {
  float x, y;
  int32_t frame;   // -1 unreadable
  int8_t facing;
};
struct HistRing {
  uint32_t guest;   // the player object (0 free)
  uint8_t at, n;    // the next entry written; how many are recorded (<= 48)
  HistEntry e[kHistoryLen];
};
static HistRing g_hist[kHistoryPlayers];
static SRWLOCK g_hist_lk = SRWLOCK_INIT;
static std::atomic<bool> g_wants_history{false};   // (set at load: a mod names or imports body_history)

// The player update's record (any worker; the player's own update thread)
static void hist_record(uint32_t guest, double x, double y, int32_t frame, int facing) {
  if (!guest || !g_wants_history.load(std::memory_order_relaxed)) return;
  if (!std::isfinite(x) || !std::isfinite(y)) return;   // (unreadable: nothing recorded this update)
  AcquireSRWLockExclusive(&g_hist_lk);
  HistRing* r = nullptr;
  for (HistRing& h : g_hist)
    if (h.guest == guest) r = &h;
  for (int i = 0; i < kHistoryPlayers && !r; i++)
    if (!g_hist[i].guest) r = &g_hist[i], r->guest = guest, r->at = 0, r->n = 0;
  if (r) {
    r->e[r->at] = {(float)x, (float)y, frame, (int8_t)(facing < 0 ? -1 : 1)};
    r->at = (uint8_t)((r->at + 1) % kHistoryLen);
    if (r->n < kHistoryLen) r->n++;
  }
  ReleaseSRWLockExclusive(&g_hist_lk);
}
// stage_start / stage_end, and a removed player object (its guest address may come back as another object)
static void hist_clear(uint32_t guest = 0) {
  AcquireSRWLockExclusive(&g_hist_lk);
  for (HistRing& h : g_hist)
    if (!guest || h.guest == guest) h.guest = 0, h.n = 0, h.at = 0;
  ReleaseSRWLockExclusive(&g_hist_lk);
}
// The entry n updates before the latest (the oldest when fewer are recorded); false when none
static bool hist_get(uint32_t guest, int n, HistEntry* out) {
  if (!guest || n < 0 || n >= kHistoryLen) return false;
  bool ok = false;
  AcquireSRWLockShared(&g_hist_lk);
  for (const HistRing& h : g_hist)
    if (h.guest == guest && h.n) {
      int back = n < h.n ? n : h.n - 1;
      *out = h.e[(h.at + kHistoryLen - 1 - back) % kHistoryLen];
      ok = true;
      break;
    }
  ReleaseSRWLockShared(&g_hist_lk);
  return ok;
}

static int api_body_history(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.body_history: the first argument must be a player");
  int isint = 0;
  lua_Integer n = lua_tointegerx(L, 2, &isint);
  if (!isint || n < 0 || n >= kHistoryLen) return luaL_error(L, "hod.body_history: n must be an integer from 0 to 47");
  lm_charge(L, kGetCost);
  HistEntry e;
  if (!hist_get(player_guest(h), (int)n, &e)) {
    lua_pushnil(L);
    return 1;
  }
  lua_pushnumber(L, e.x);
  lua_pushnumber(L, e.y);
  if (e.frame >= 0) lua_pushinteger(L, e.frame);
  else lua_pushnil(L);
  lua_pushinteger(L, e.facing);
  return 4;
}
m3ApiRawFunction(wapi_body_history) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArgMem(double*, dst);
  m3ApiCheckMem(dst, 32);
  if (!wh) m3ApiTrap("hod.body_history: the first argument must be a player");
  if (n < 0 || n >= kHistoryLen) m3ApiTrap("hod.body_history: n must be 0 to 47");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  HistEntry e;
  if (!h || !hist_get(player_guest(h), n, &e)) m3ApiReturn(0);
  double v[4] = {e.x, e.y, (double)e.frame, (double)e.facing};
  memcpy(dst, v, 32);
  m3ApiReturn(1);
}
