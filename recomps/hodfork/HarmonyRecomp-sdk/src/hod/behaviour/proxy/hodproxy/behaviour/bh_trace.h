// bh_trace.h: hod.trace (spec v0.19, v0.20, v0.21 F; Behaviour API follow-up B), included by bh_api.h inside
// namespace bh after bh_debugdraw.h. Lua:
//   hod.trace{player = p, fields = {"hp", "state", ...}, state = true, next_state = true, ticks = n} -> true / false:
//     for p's next n updates (1-600, default 60; one per update of p, the input's "reads"), one log line each after
//     the update: "[info] <secs> t=<tick> p<n> trace -: hp=88 state=11 next_state=11". Fields (at most 16, `state` and
//     `next_state` count as fields): any of hod.get's player fields that are reads (not "int", "atk", "weapon_atk":
//     game calls), the mod's own host character's fields, and any field of the player's character module by its
//     template name (tools/charhost/templates: "state", "next_state", "previous_state", "motion", "time_in_state",
//     "air_mode", "air_jumps_used", "in_water"... and "grounded"), for native players too: their module is found by its
//     code's fingerprint, as the movement modifiers find it. A field it can't read now shows "nil" (a name no source
//     has shows "nil" on every line: check the spelling). Any player (remote copies too). One trace per mod and
//     player: a new call replaces it; ticks = 0 ends it. false: no room (16 traces at once). The lines go into the
//     mod's log (its cap applies: 64 KB, 1 MB in debug mode); the same any time, not only in debug mode.
// WASM: trace(p, names, len, ticks) -> 1 / 0: names comma-separated ("hp,state"), the same rules.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kTraceMax = 16, kTraceFields = 16, kTraceReads = 600, kTraceNameMax = 24;
struct TraceEntry {
  Mod* mod;         // (null: free)
  uint32_t guest;
  uint64_t h;       // the player handle (host fields)
  int32_t left;
  int nf;
  char f[kTraceFields][kTraceNameMax];
};
static TraceEntry g_trace[kTraceMax];
static SRWLOCK g_trace_lk = SRWLOCK_INIT;
static std::atomic<int> g_trace_n{0};

static void trace_clear(uint32_t guest, const Mod* mod) {   // (isup_clear's ends: stage, p's address, the mod's end)
  if (!g_trace_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_trace_lk);
  for (TraceEntry& e : g_trace)
    if (e.mod && (mod ? e.mod == mod : !guest || e.guest == guest)) e.mod = nullptr, g_trace_n.fetch_sub(1);
  ReleaseSRWLockExclusive(&g_trace_lk);
}

// A field name: 1-23 bytes of a-z 0-9 _ .
static bool trace_name_ok(const char* s, size_t n) {
  if (!n || n >= (size_t)kTraceNameMax) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '.')) return false;
  }
  return true;
}
// Adds a name to a field list (skips a repeat); "" when fine, else why
static const char* trace_add(char (*f)[kTraceNameMax], int* nf, const char* s, size_t n) {
  if (!trace_name_ok(s, n)) return "a field name is 1-23 of a-z 0-9 _ .";
  uint8_t ty = 0;
  int pf = player_field_of(s, n, true, &ty);
  if (pf >= 0 && field_is_call(pf)) return "int, atk, weapon_atk, str, def, lck, con and mnd are game calls, not reads: not traced";
  for (int i = 0; i < *nf; i++)
    if (strlen(f[i]) == n && !memcmp(f[i], s, n)) return "";
  if (*nf >= kTraceFields) return "at most 16 fields";
  memcpy(f[*nf], s, n);
  f[*nf][n] = 0;
  (*nf)++;
  return "";
}

static bool trace_set(Mod* mod, uint64_t h, uint32_t guest, int32_t ticks, char (*f)[kTraceNameMax], int nf) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_trace_lk);
  TraceEntry* e = nullptr;
  for (TraceEntry& t : g_trace)
    if (t.mod == mod && t.guest == guest) e = &t;
  if (ticks <= 0 || !nf) {
    if (e) e->mod = nullptr, g_trace_n.fetch_sub(1);
  } else {
    for (int i = 0; i < kTraceMax && !e; i++)
      if (!g_trace[i].mod) e = &g_trace[i], g_trace_n.fetch_add(1);
    if (e) {
      e->mod = mod, e->guest = guest, e->h = h, e->left = ticks, e->nf = nf;
      memcpy(e->f, f, sizeof e->f);
    } else {
      ok = false;
    }
  }
  ReleaseSRWLockExclusive(&g_trace_lk);
  return ok;
}

// One field's value as text into out (n bytes)
static void trace_value(Mod& m, uint64_t h, uint32_t g, const char* name, char* out, size_t n) {
  size_t len = strlen(name);
  double v = 0;
  int ty = -1;
  uint8_t pt = 0;
  int pf = player_field_of(name, len, true, &pt);
  if (pf >= 0) {
    if (!field_is_call(pf) && game_field(g, pf, &v)) ty = pt;
  } else {
    int r = char_field_get(m, h, name, len, &v, &ty);   // (the mod's own host character's fields)
    if (r == 0) ty = -1;
    if (r < 0 && !game_player_tmpl(g, name, len, &v, &ty)) ty = -1;   // (any player's module template)
  }
  if (ty < 0) snprintf(out, n, "nil");
  else if (ty == 1) snprintf(out, n, "%s", v != 0 ? "true" : "false");
  else if (ty == 2 || ty == 3) snprintf(out, n, "%lld", (long long)v);
  else snprintf(out, n, "%.4g", v);
}

// The end of player guest's update (bh_events.h ev_player_update, outside any mod's lock): each trace on it writes
// its line (under its mod's lock; a busy lock skips this update's line) and counts one update
static void trace_tick(uint32_t guest, int index) {
  if (!guest || !g_trace_n.load(std::memory_order_relaxed)) return;
  TraceEntry run[kTraceMax];
  int nrun = 0;
  AcquireSRWLockExclusive(&g_trace_lk);
  for (TraceEntry& e : g_trace) {
    if (!e.mod || e.guest != guest) continue;
    if (e.mod->off.load()) {
      e.mod = nullptr, g_trace_n.fetch_sub(1);
      continue;
    }
    run[nrun++] = e;
    if (--e.left <= 0) e.mod = nullptr, g_trace_n.fetch_sub(1);
  }
  ReleaseSRWLockExclusive(&g_trace_lk);
  unsigned t = (unsigned)g_frame_no.load(std::memory_order_relaxed);
  double secs = qpc_to_ms(qpc_now() - g_log_t0) / 1000.0;
  for (int i = 0; i < nrun; i++) {
    TraceEntry& e = run[i];
    Mod& m = *e.mod;
    if (modlock_acquire(m.lock, &m, WAIT_TRY) != LOCK_OK) continue;
    char line[16 * (kTraceNameMax + 28) + 64];
    size_t k = 0;
    line[0] = 0;
    for (int j = 0; j < e.nf && k + 1 < sizeof line; j++) {
      char val[32];
      trace_value(m, e.h, guest, e.f[j], val, sizeof val);
      int w = snprintf(line + k, sizeof line - k, "%s%s=%s", j ? " " : "", e.f[j], val);
      if (w < 0) break;
      k += (size_t)w < sizeof line - k ? (size_t)w : sizeof line - k - 1;
    }
    char who[8];
    if (index >= 0) snprintf(who, sizeof who, "p%d", index + 1);
    else snprintf(who, sizeof who, "-");
    mod_log_script(m, "[info] %.3f t=%u %s trace -: %s", secs, t, who, line);
    modlock_release(m.lock);
  }
}

// --- Lua ----------------------------------------------------------------------------------------------------------
static int api_trace(lua_State* L) {
  LuaMod* lm = lm_of(L);
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known keys: a typo is an error)
    static const char* const kKeys[] = {"player", "fields", "state", "next_state", "ticks"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known)
      return luaL_error(L, "hod.trace: unknown key '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  lua_getfield(L, 1, "player");
  uint64_t h = lm_to_handle(L, -1, K_PLAYER);
  lua_pop(L, 1);
  if (!h) return luaL_error(L, "hod.trace: player must be a player handle");
  lua_getfield(L, 1, "ticks");
  int isn = 1;
  lua_Integer ticks = lua_isnil(L, -1) ? 60 : lua_tointegerx(L, -1, &isn);
  lua_pop(L, 1);
  if (!isn || ticks < 0 || ticks > kTraceReads) return luaL_error(L, "hod.trace: ticks must be a whole number 0-600");
  char f[kTraceFields][kTraceNameMax];
  int nf = 0;
  const char* why = "";
  for (const char* k : {"state", "next_state"}) {
    lua_getfield(L, 1, k);
    bool on = lua_toboolean(L, -1);
    lua_pop(L, 1);
    if (on && *(why = trace_add(f, &nf, k, strlen(k)))) return luaL_error(L, "hod.trace: %s", why);
  }
  lua_getfield(L, 1, "fields");
  if (!lua_isnil(L, -1)) {
    if (!lua_istable(L, -1)) return luaL_error(L, "hod.trace: fields must be a list of names");
    lua_Integer n = (lua_Integer)lua_rawlen(L, -1);
    if (n > kTraceFields) return luaL_error(L, "hod.trace: at most 16 fields");
    for (lua_Integer i = 1; i <= n; i++) {
      lua_rawgeti(L, -1, i);
      size_t len = 0;
      const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &len) : nullptr;
      if (!s) return luaL_error(L, "hod.trace: fields must be names");
      if (*(why = trace_add(f, &nf, s, len))) return luaL_error(L, "hod.trace: %s ('%s')", why, s);
      lua_pop(L, 1);
    }
  }
  lua_pop(L, 1);
  if (!nf && ticks > 0) return luaL_error(L, "hod.trace: name at least one field (fields, state or next_state)");
  lm_charge(L, kGetCost + 2 * nf);
  uint32_t g = player_guest(h);
  bh_engine_enter(L);
  bool ok = g && trace_set(lm->mod, h, g, (int32_t)ticks, f, nf);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

// --- WASM ---------------------------------------------------------------------------------------------------------
m3ApiRawFunction(wapi_trace) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, names);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, ticks);
  if (!wh) m3ApiTrap("hod.trace: the first argument must be a player");
  if (len < 0 || len > kTraceFields * kTraceNameMax) m3ApiTrap("hod.trace: names at most 384 bytes");
  if (ticks < 0 || ticks > kTraceReads) m3ApiTrap("hod.trace: ticks must be 0-600");
  m3ApiCheckMem(names, (size_t)len);
  char f[kTraceFields][kTraceNameMax];
  int nf = 0;
  for (int32_t i = 0; i < len;) {
    int32_t j = i;
    while (j < len && names[j] != ',') j++;
    if (*trace_add(f, &nf, names + i, (size_t)(j - i))) m3ApiTrap("hod.trace: a field name is 1-23 of a-z 0-9 _ . (at most 16, no game calls)");
    i = j + 1;
  }
  if (!nf && ticks > 0) m3ApiTrap("hod.trace: name at least one field");
  if (!wm_pay(runtime, kGetCost + 2 * (uint64_t)nf)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  m3ApiReturn(g && trace_set(wm->mod, h, g, ticks, f, nf) ? 1 : 0);
}
