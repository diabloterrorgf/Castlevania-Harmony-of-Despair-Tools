// bh_fill.h: `hod.enemy_fill` (spec v0.72), included by bh_api.h inside namespace bh after bh_strike.h. Lua:
//   hod.enemy_fill(e, colour, seconds) -> bool: any enemy e (hod.nearest_enemy, hod.enemy_boxes, events) drawn as a
//     flat silhouette in colour 0xRRGGBB for `seconds` (0-3600; the game's alpha kept, so fades still fade): the game's
//     own constant-colour pixel shader (sprite +92 = 3, the heal / poison / curse flashes' 8222C8F8 / 8222D398) and the
//     colour in the draw's vertex colour (823D2648's r8), set around each draw of e's part sprites and put back after
//     it (features.h behaviour_frame_draw; nothing lasting is written). Draw-only and this machine only (send a `net:`
//     message for other machines to show it too). colour nil, or seconds 0: removed. The latest call for an enemy wins
//     (any mod). false: a stale enemy, or the mod's 64 live fills (256 for all mods; OpenHoD: any number). Ends when the time is used (the
//     PC's clock, as strikes'), the enemy goes, the stage starts or ends, or the mod goes off.
// WASM: enemy_fill(i32 enemy, i32 colour, f64 seconds) -> i32 1 / 0 (colour < 0 or seconds 0: removed; a colour above
//   0xFFFFFF or seconds outside 0-3600 traps; enemy 0 traps).
// The hook (823D2648, the game's hottest function) is installed only for mods whose Lua source names enemy_fill (or
// whose WASM imports it), at boot; so are the one-cell draws' (823D5008, 823D5BE8: an enemy's cells drawn apart, e.g.
// the Skeleton's death pieces, B-api-enemy-fill-death).
#pragma once
// (included by bh_api.h inside namespace bh, after bh_strike.h)

static const int kMaxFills = 256;   // (the older proxy; OpenHoD: any number)
#ifdef HOD_FORK_HOST
static const int kFillsPerMod = INT32_MAX;
#else
static const int kFillsPerMod = 64;
#endif
static const double kFillMaxSeconds = 3600;
struct FillSlot {
  uint64_t h;          // the enemy's K_ENEMY handle (its generation: a gone enemy reads stale)
  uint32_t rgb;        // 0xRRGGBB
  uint64_t until_ms;   // drawn until
  const Mod* modp;
  uint16_t mod;
  bool used;
};
static Grow<FillSlot, kMaxFills> g_fills;
static SRWLOCK g_fill_lk = SRWLOCK_INIT;
static std::atomic<int> g_fill_n{0};          // (used slots: the gather's quick skip)
static std::atomic<bool> g_wants_fill{false};   // (set at load: the draw hook at boot)

static void fill_count_locked() {
  int n = 0;
  for (const FillSlot& f : g_fills) n += f.used;
  g_fill_n.store(n, std::memory_order_relaxed);
}
// Sets (rgb 0..0xFFFFFF, seconds > 0) or removes (rgb < 0 or seconds 0) e's fill. false: a stale enemy, or full
static bool fill_set(Mod& m, uint64_t h, int64_t rgb, double seconds, uint64_t now) {
  if (!enemy_guest(h)) return false;
  bool remove = rgb < 0 || !(seconds > 0), limit = false, ok = true;
  AcquireSRWLockExclusive(&g_fill_lk);
  int at = -1, free_at = -1, mine = 0;
  for (int i = 0; i < (int)g_fills.n; i++) {
    FillSlot& f = g_fills[i];
    if (f.used && (now >= f.until_ms || !f.modp || f.modp->off.load(std::memory_order_relaxed))) f.used = false;
    if (f.used && f.h == h) at = i;
    if (f.used && f.mod == m.index) mine++;
    if (!f.used && free_at < 0) free_at = i;
  }
  if (remove) {
    if (at >= 0) g_fills[at].used = false;
  } else {
    bool takes_new = at < 0 || g_fills[at].mod != m.index;   // (another mod's fill of e: the latest call wins)
    if (takes_new && mine >= kFillsPerMod) ok = false, limit = true;
    else if (at < 0 && free_at < 0) {
      if (g_fills.add()) free_at = (int)g_fills.n - 1;
      else ok = false;
    }
    if (ok)
      g_fills[at >= 0 ? at : free_at] = {h, (uint32_t)rgb, now + (uint64_t)std::ceil(seconds * 1000), &m, m.index, true};
  }
  fill_count_locked();
  ReleaseSRWLockExclusive(&g_fill_lk);
  if (limit && !(m.limits_said.fetch_or(1u << 30, std::memory_order_relaxed) & (1u << 30)))
    mod_log(m, "limit: enemy_fill: 64 live per mod (256 for all mods): later fills refused (logged once per start)");
  return ok;
}
// The live fills now (the gather, features.h, a local player's update): expired ones, stale enemies and those of mods
// that are off go first. Returns how many, with the enemy's guest object and colour
struct FillLive {
  uint32_t guest, rgb;
};
static int fill_live(Grow<FillLive, kMaxFills>& out, uint64_t now) {
  out.n = 0;
  if (!g_fill_n.load(std::memory_order_relaxed)) return 0;
  AcquireSRWLockExclusive(&g_fill_lk);
  for (FillSlot& f : g_fills) {
    if (!f.used) continue;
    uint32_t g = 0;
    if (now >= f.until_ms || !f.modp || f.modp->off.load(std::memory_order_relaxed) || !(g = enemy_guest(f.h))) {
      f.used = false;
      continue;
    }
    if (FillLive* o = out.add()) *o = {g, f.rgb};
  }
  fill_count_locked();
  ReleaseSRWLockExclusive(&g_fill_lk);
  return (int)out.n;
}
// stage_start / stage_end (mod nullptr: all), a mod record going for good or reloaded (its own)
static void fill_clear(const Mod* mod = nullptr) {
  if (!g_fill_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_fill_lk);
  for (FillSlot& f : g_fills)
    if (f.used && (!mod || f.modp == mod)) f.used = false;
  fill_count_locked();
  ReleaseSRWLockExclusive(&g_fill_lk);
}

static int api_enemy_fill(lua_State* L) {
  const char* fn = "hod.enemy_fill";
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "%s: the first argument must be an enemy", fn);
  int64_t rgb = -1;
  double seconds = 0;
  if (!lua_isnoneornil(L, 2)) {
    int isint = 0;
    lua_Integer c = lua_tointegerx(L, 2, &isint);
    if (!isint || c < 0 || c > 0xFFFFFF) return luaL_error(L, "%s: colour must be an integer 0xRRGGBB (0 to 0xFFFFFF) or nil", fn);
    int isnum = 0;
    seconds = lua_tonumberx(L, 3, &isnum);
    if (!isnum || !(seconds >= 0 && seconds <= kFillMaxSeconds))
      return luaL_error(L, "%s: seconds must be a number from 0 to 3600", fn);
    rgb = c;
  }
  lm_charge(L, kGetCost * 2);
  bh_engine_enter(L);
  bool ok = fill_set(*lm_of(L)->mod, h, rgb, seconds, now_ms());
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
m3ApiRawFunction(wapi_enemy_fill) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(int32_t, colour);
  m3ApiGetArg(double, seconds);
  if (colour > 0xFFFFFF || !(seconds >= 0 && seconds <= kFillMaxSeconds))
    m3ApiTrap("hod.enemy_fill: colour 0xRRGGBB (or < 0: remove), seconds 0-3600");
  uint64_t eh = we ? handle_of_wasm(we) : 0;
  if (!we || (eh && handle_kind(eh) != K_ENEMY)) m3ApiTrap("hod.enemy_fill: the first argument must be an enemy");
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  if (!eh) m3ApiReturn(0);
  m3ApiReturn(fill_set(*((WasmMod*)m3_GetUserData(runtime))->mod, eh, colour < 0 ? -1 : colour, seconds, now_ms()) ? 1 : 0);
}
