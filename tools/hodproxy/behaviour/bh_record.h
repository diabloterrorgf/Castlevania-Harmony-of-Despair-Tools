// bh_record.h: hod.debug.record (spec v0.20 F, v0.21 F; Behaviour API follow-up B part 6), included by bh_api.h
// inside namespace bh after bh_trace.h. Debug mode only (off debug mode a no-op that returns false). Lua:
//   hod.debug.record{player = p, events = {"input", "tick", ...}, ticks = n} -> true / false:
//     records what the mod's handlers get for player p over p's next n updates (1-600, default 60: the "reads" of
//     v0.21 F): each event delivered to the mod (one of `events`; every event when left out) whose arguments hold p's
//     handle or no player at all (the global frame and tick, the stage events), with its arguments, the fields of p
//     its handlers read (hod.get, p.<field>, WASM get_num: the catalogue's player fields and the mod's own host
//     character's fields; at most 32 names a step), and for input and hurt the answer the game got after the chain.
//     player: the event's player (its first argument) when left out. One recording per mod: a new call replaces it
//     (that one ends "replaced"); ticks = 0 ends it. false: off debug mode, or no room (8 recordings at once).
//   The recording goes into the mod's log (so into the Mod Loader's logs folder, inside the 1 MB debug log cap), one
//   JSON object per line after "record <n>: " (n counts recordings this start, every mod):
//     {"begin": 1, "player": 1, "character": 13, "local": true, "ticks": 60, "events": ["input", "tick"] | "all"}
//     {"u": 0, "ev": "input", "args": ["p", 16, 16, 0], "reads": {"state": 14, "grounded": false},
//      "answer": {"held": 16, "pressed": 0, "released": 0, "consume": false}}
//     {"end": "ticks" | "bytes" | "replaced" | "ended" | "stage" | "player" | "off", "updates": 60, "bytes": 18234}
//   u: p's update the step came in (0 the first); args: the event's arguments ("p" p's handle, "h:<kind>" another
//   handle, a string argument as its text, null nil; an api 2 mod's items and characters "item:<uuid>", "character:<uuid>"). Repeats of one event with the same arguments in one update are one
//   step (several handlers of the mod; also a frame's ticks with the same dt). Caps (v0.21 F): 600 updates, 256 KB of
//   lines per recording (it then ends "bytes"). It ends "ended" on ticks = 0, "stage" at a stage start or end (the
//   handles die), "player" when p's object is made anew, "off" when the mod goes off or reloads (no end line when its
//   lock is busy then: a reader takes a missing end as cut). hodlib/modtest.py
//   (`hodtools test <mod> --from-log <log>`) turns a recording into a test the offline runner replays.
// WASM: debug_record(p, events, len, ticks) -> 1 / 0: events comma-separated ("" every event), the same rules.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kRecMax = 8, kRecReads = 600, kRecStepReads = 32, kRecNameMax = 24, kRecArgs = 8;
static const size_t kRecBytes = 256u << 10, kRecLineMax = 2560;
struct RecRead {
  char name[kRecNameMax];
  double v;
  int8_t ty;   // -1 nil, 0 number, 1 boolean, 2 integer
};
struct RecEntry {
  Mod* mod;   // (null: free)
  uint32_t guest;
  uint64_t h;
  int index;
  uint64_t mask;   // the events recorded (bit per EventId)
  int32_t ticks, updates;
  size_t bytes;
  uint32_t num;
  bool pending, open;   // a step waits to be written; a handler of it runs now (reads go into it)
  uint8_t ev;
  int nargs;
  EmitArg args[kRecArgs];
  int32_t u;
  int nreads;
  RecRead reads[kRecStepReads];
  char answer[128];   // ("" none)
};
static RecEntry g_rec[kRecMax];
static SRWLOCK g_rec_lk = SRWLOCK_INIT;
static std::atomic<int> g_rec_n{0};
static std::atomic<uint32_t> g_rec_num{0};   // (recording numbers: one count per start, every mod)

// printf into out at *k (n bytes), kept terminated
static void rec_put(char* out, size_t n, size_t* k, const char* fmt, ...) {
  if (*k + 1 >= n) return;
  va_list ap;
  va_start(ap, fmt);
  int w = vsnprintf(out + *k, n - *k, fmt, ap);
  va_end(ap);
  if (w < 0) return;
  *k += (size_t)w < n - *k ? (size_t)w : n - *k - 1;
}
static void rec_num(char* out, size_t n, size_t* k, double v, int ty) {
  if (ty < 0 || !std::isfinite(v)) rec_put(out, n, k, "null");
  else if (ty == 1) rec_put(out, n, k, "%s", v != 0 ? "true" : "false");
  else if (ty == 2) rec_put(out, n, k, "%lld", (long long)v);
  else rec_put(out, n, k, "%.17g", v);
}

#ifdef HOD_FORK_HOST
// An item or character value: "item:<uuid>", "character:<uuid>" (null: it has none)
static void rec_value(char* out, size_t n, size_t* k, uint64_t v) {
  const bool item = handle_kind(v) == K_ITEM;
  char u[37];
  if (item ? bhfork::g_uuid_of_item && bhfork::g_uuid_of_item(handle_gen(v), u) : bhfork::char_uuid_of_place((int)handle_gen(v), u))
    rec_put(out, n, k, "\"%s:%s\"", item ? "item" : "character", u);
  else rec_put(out, n, k, "null");
}
#endif
// One line of e's recording into its mod's log (the mod's lock held by this thread); false: the 256 KB cap is reached
static bool rec_line(RecEntry& e, const char* json, bool counted = true) {
  size_t len = strlen(json) + 64;   // (with the line's head)
  if (counted && e.bytes + len > kRecBytes) return false;
  e.bytes += len;
  unsigned t = (unsigned)g_frame_no.load(std::memory_order_relaxed);
  double secs = qpc_to_ms(qpc_now() - g_log_t0) / 1000.0;
  char who[8];
  if (e.index >= 0 && e.index < 64) snprintf(who, sizeof who, "p%d", e.index + 1);
  else snprintf(who, sizeof who, "-");
  mod_log_script(*e.mod, "[info] %.3f t=%u %s record %u: %s", secs, t, who, e.num, json);
  return true;
}
static void rec_end_line(RecEntry& e, const char* why) {
  char j[160];
  snprintf(j, sizeof j, "{\"end\": \"%s\", \"updates\": %d, \"bytes\": %zu}", why, (int)e.updates, e.bytes);
  rec_line(e, j, false);   // (the end line always goes, past the cap)
}
// The pending step as a line (the mod's lock held); false when the 256 KB cap ends the recording
static bool rec_flush(RecEntry& e) {
  if (!e.pending) return true;
  e.pending = e.open = false;
  char j[kRecLineMax];
  size_t k = 0;
  rec_put(j, sizeof j, &k, "{\"u\": %d, \"ev\": \"%s\", \"args\": [", (int)e.u, kEventNames[e.ev < EV_COUNT ? e.ev : 0]);
#ifdef HOD_FORK_HOST
  EmitArg vals[kEvArgs];
  const EmitArg* args = e.mod->api >= 2 ? api2_emit_args(e.ev, e.args, e.nargs, vals) : e.args;   // (no number of this start)
#else
  const EmitArg* args = e.args;
#endif
  for (int i = 0; i < e.nargs; i++) {
    const EmitArg& a = args[i];
    if (i) rec_put(j, sizeof j, &k, ", ");
    switch (a.t) {
      case EmitArg::INT: rec_put(j, sizeof j, &k, "%lld", (long long)a.i); break;
      case EmitArg::NUM: rec_num(j, sizeof j, &k, a.d, 0); break;
      case EmitArg::BOOL: rec_put(j, sizeof j, &k, "%s", a.b ? "true" : "false"); break;
      case EmitArg::HANDLE:
        if (a.h == e.h) rec_put(j, sizeof j, &k, "\"p\"");
#ifdef HOD_FORK_HOST
        else if (value_kind(handle_kind(a.h))) rec_value(j, sizeof j, &k, a.h);
#endif
        else {
          Kind kd = handle_kind(a.h);
          rec_put(j, sizeof j, &k, "\"h:%s\"", kd == K_PLAYER ? "player" : kd == K_ENEMY ? "enemy" : kd == K_SHOT ? "shot"
                                              : kd == K_ACTOR ? "actor" : "other");
        }
        break;
      case EmitArg::STR:
        if (a.i >= 0 && a.i < (int64_t)(sizeof kEmitStrings / sizeof kEmitStrings[0]))
          rec_put(j, sizeof j, &k, "\"%s\"", kEmitStrings[a.i]);
        else rec_put(j, sizeof j, &k, "null");
        break;
      default: rec_put(j, sizeof j, &k, "null"); break;   // (nil; a script state's id: not kept)
    }
  }
  rec_put(j, sizeof j, &k, "]");
  if (e.nreads) {
    rec_put(j, sizeof j, &k, ", \"reads\": {");
    for (int i = 0; i < e.nreads; i++) {
      rec_put(j, sizeof j, &k, "%s\"%s\": ", i ? ", " : "", e.reads[i].name);
      rec_num(j, sizeof j, &k, e.reads[i].v, e.reads[i].ty);
    }
    rec_put(j, sizeof j, &k, "}");
  }
  if (e.answer[0]) rec_put(j, sizeof j, &k, ", \"answer\": %s", e.answer);
  rec_put(j, sizeof j, &k, "}");
  return rec_line(e, j);
}
// Ends e (g_rec_lk held; the mod's lock held when lock, else no line is written)
static void rec_finish(RecEntry& e, const char* why, bool lock) {
  if (lock) {
    rec_flush(e);
    rec_end_line(e, why);
  }
  e.mod = nullptr;
  g_rec_n.fetch_sub(1);
}

// The ends hod.trace has (bh_inputsup.h isup_clear: a stage start or end, p's object made anew, the mod's end): "stage",
// "player" or "off". A line only when the mod's lock can be had now.
static void rec_clear(uint32_t guest, const Mod* mod) {
  if (!g_rec_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec) {
    if (!e.mod || !(mod ? e.mod == mod : !guest || e.guest == guest)) continue;
    Mod& m = *e.mod;
    bool lk = !m.off.load() && modlock_acquire(m.lock, &m, WAIT_TRY) == LOCK_OK;
    rec_finish(e, mod ? "off" : guest ? "player" : "stage", lk);
    if (lk) modlock_release(m.lock);
  }
  ReleaseSRWLockExclusive(&g_rec_lk);
}

// Starts (ticks > 0) or ends (0) mod's recording of player h (its mod's lock held: the API call)
static bool rec_set(Mod* mod, uint64_t h, uint32_t guest, int index, int32_t ticks, uint64_t mask, const char* names) {
  if (!mod->debug) return false;
  bool ok = true;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec)
    if (e.mod == mod) rec_finish(e, ticks > 0 ? "replaced" : "ended", true);
  if (ticks > 0) {
    RecEntry* e = nullptr;
    for (int i = 0; i < kRecMax && !e; i++)
      if (!g_rec[i].mod) e = &g_rec[i];
    if (e) {
      memset(e, 0, sizeof *e);
      e->mod = mod, e->h = h, e->guest = guest, e->index = index, e->ticks = ticks, e->mask = mask;
      e->num = g_rec_num.fetch_add(1) + 1;
      g_rec_n.fetch_add(1);
      double ch = 0, loc = 0;
      bool has_ch = game_field(guest, PF_CHARACTER, &ch), has_loc = game_field(guest, PF_LOCAL, &loc);
      char j[kRecLineMax];
      size_t k = 0;
      rec_put(j, sizeof j, &k, "{\"begin\": 1, \"player\": %d", index >= 0 ? index + 1 : 0);
      if (has_ch) rec_put(j, sizeof j, &k, ", \"character\": %d", (int)ch);
      if (has_loc) rec_put(j, sizeof j, &k, ", \"local\": %s", loc != 0 ? "true" : "false");
      rec_put(j, sizeof j, &k, ", \"ticks\": %d, \"events\": %s}", (int)ticks, names);
      rec_line(*e, j);
    } else {
      ok = false;
    }
  }
  ReleaseSRWLockExclusive(&g_rec_lk);
  return ok;
}

static bool rec_args_same(const RecEntry& e, uint8_t ev, const EmitArg* a, int n) {
  if (e.ev != ev || e.nargs != (n < kRecArgs ? n : kRecArgs)) return false;
  for (int i = 0; i < e.nargs; i++)
    if (e.args[i].t != a[i].t || e.args[i].h != a[i].h) return false;   // (the union's 8 bytes)
  return true;
}

// A handler run of mod m for event ev begins (lm_emit_run, ev_wasm_run; the mod's lock held): a recorded event of the
// player opens its step (a repeat of the pending one joins it), any other closes the step to reads
static void rec_event(Mod& m, uint8_t ev, const EmitArg* a, int n) {
  if (!g_rec_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec) {
    if (e.mod != &m) continue;
    e.open = false;
    if (ev >= EV_COUNT || !(e.mask >> ev & 1)) break;
    bool mine = false, other = false;
    for (int i = 0; i < n; i++)
      if (a[i].t == EmitArg::HANDLE && handle_kind(a[i].h) == K_PLAYER) (a[i].h == e.h ? mine : other) = true;
    if (!mine && other) break;   // (another player's event)
    if (e.pending && e.u == e.updates && rec_args_same(e, ev, a, n)) {
      e.open = true;
      break;
    }
    if (!rec_flush(e)) {
      rec_finish(e, "bytes", true);
      break;
    }
    e.pending = e.open = true;
    e.ev = ev;
    e.nargs = n < kRecArgs ? n : kRecArgs;
    for (int i = 0; i < e.nargs; i++) e.args[i] = a[i];
    e.u = e.updates;
    e.nreads = 0;
    e.answer[0] = 0;
    break;
  }
  ReleaseSRWLockExclusive(&g_rec_lk);
}
static void rec_event_end(Mod& m) {
  if (!g_rec_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec)
    if (e.mod == &m) e.open = false;
  ReleaseSRWLockExclusive(&g_rec_lk);
}

// A read of field name of player h by mod m's handler (ty: -1 nil, 0 number, 1 boolean, 2 integer); the first read of
// a name in a step is kept
static void rec_read(Mod& m, uint64_t h, const char* name, size_t n, int ty, double v) {
  if (!g_rec_n.load(std::memory_order_relaxed) || !n || n >= (size_t)kRecNameMax) return;
  for (size_t i = 0; i < n; i++)   // (catalogue names only: they go into JSON as they are)
    if (!((name[i] >= 'a' && name[i] <= 'z') || (name[i] >= '0' && name[i] <= '9') || name[i] == '_' || name[i] == '.'))
      return;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec) {
    if (e.mod != &m || !e.open || e.h != h) continue;
    bool have = false;
    for (int i = 0; i < e.nreads && !have; i++) have = strlen(e.reads[i].name) == n && !memcmp(e.reads[i].name, name, n);
    if (!have && e.nreads < kRecStepReads) {
      RecRead& r = e.reads[e.nreads++];
      memcpy(r.name, name, n);
      r.name[n] = 0;
      r.v = v, r.ty = (int8_t)ty;
    }
  }
  ReleaseSRWLockExclusive(&g_rec_lk);
}
// The value a Lua read just pushed (the stack's top) as a read
static void rec_read_top(lua_State* L, uint64_t h, const char* name, size_t n) {
  if (!g_rec_n.load(std::memory_order_relaxed)) return;
  int t = lua_type(L, -1);
  if (t == LUA_TBOOLEAN) rec_read(*lm_of(L)->mod, h, name, n, 1, lua_toboolean(L, -1));
  else if (t == LUA_TNUMBER) rec_read(*lm_of(L)->mod, h, name, n, lua_isinteger(L, -1) ? 2 : 0, lua_tonumber(L, -1));
  else if (t == LUA_TNIL) rec_read(*lm_of(L)->mod, h, name, n, -1, 0);
}

// The game's answer after event ev's chain for player h (input: ev_input; hurt: ev_hurt), JSON: kept on each
// recording of h whose pending step is that event of this update
static void rec_answer(uint64_t h, uint8_t ev, const char* json) {
  if (!g_rec_n.load(std::memory_order_relaxed) || !h) return;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec)
    if (e.mod && e.h == h && e.pending && e.ev == ev && e.u == e.updates) snprintf(e.answer, sizeof e.answer, "%s", json);
  ReleaseSRWLockExclusive(&g_rec_lk);
}

// The end of player guest's update (bh_events.h ev_player_update, after trace_tick; no mod lock held): each recording
// of it writes its pending step (under its mod's lock; a busy lock keeps it for the next point) and counts one update
static void rec_tick(uint32_t guest) {
  if (!guest || !g_rec_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_rec_lk);
  for (RecEntry& e : g_rec) {
    if (!e.mod || e.guest != guest) continue;
    Mod& m = *e.mod;
    if (m.off.load()) {
      rec_finish(e, "off", false);
      continue;
    }
    bool lk = modlock_acquire(m.lock, &m, WAIT_TRY) == LOCK_OK;
    if (lk && !rec_flush(e)) rec_finish(e, "bytes", true);
    else if (++e.updates >= e.ticks) {
      if (lk) rec_finish(e, "ticks", true);
      else e.ticks = e.updates + 1;   // (busy: ends at the next update, its lines written then)
    }
    if (lk) modlock_release(m.lock);
  }
  ReleaseSRWLockExclusive(&g_rec_lk);
}

// The event names of a list (Lua table or "a,b" text) as a mask; false: an unknown name
static bool rec_event_bit(const char* s, size_t n, uint64_t* mask) {
  for (int i = 1; i < EV_COUNT; i++)
    if (strlen(kEventNames[i]) == n && !memcmp(kEventNames[i], s, n) && i != EV_NET) return *mask |= 1ull << i, true;
  return false;
}
// The begin line's "events": ["a", "b"] or "all"
static void rec_names(uint64_t mask, char* out, size_t n) {
  size_t k = 0;
  if (!mask || mask == ~0ull) {
    snprintf(out, n, "\"all\"");
    return;
  }
  rec_put(out, n, &k, "[");
  bool first = true;
  for (int i = 1; i < EV_COUNT; i++)
    if (mask >> i & 1) rec_put(out, n, &k, "%s\"%s\"", first ? "" : ", ", kEventNames[i]), first = false;
  rec_put(out, n, &k, "]");
}

// --- Lua ----------------------------------------------------------------------------------------------------------
static int api_debug_record(lua_State* L) {
  LuaMod* lm = lm_of(L);
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known keys: a typo is an error)
    static const char* const kKeys[] = {"player", "events", "ticks"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known)
      return luaL_error(L, "hod.debug.record: unknown key '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  lua_getfield(L, 1, "ticks");
  int isn = 1;
  lua_Integer ticks = lua_isnil(L, -1) ? 60 : lua_tointegerx(L, -1, &isn);
  lua_pop(L, 1);
  if (!isn || ticks < 0 || ticks > kRecReads) return luaL_error(L, "hod.debug.record: ticks must be a whole number 0-600");
  uint64_t mask = 0;
  lua_getfield(L, 1, "events");
  if (!lua_isnil(L, -1)) {
    if (!lua_istable(L, -1)) return luaL_error(L, "hod.debug.record: events must be a list of event names");
    lua_Integer n = (lua_Integer)lua_rawlen(L, -1);
    if (n > EV_COUNT) return luaL_error(L, "hod.debug.record: too many event names");
    for (lua_Integer i = 1; i <= n; i++) {
      lua_rawgeti(L, -1, i);
      size_t len = 0;
      const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &len) : nullptr;
      if (!s || !rec_event_bit(s, len, &mask))
        return luaL_error(L, "hod.debug.record: '%s' is not an event", s ? s : "?");
      lua_pop(L, 1);
    }
  }
  lua_pop(L, 1);
  if (!mask) mask = ~0ull;
  lua_getfield(L, 1, "player");
  uint64_t h = lua_isnil(L, -1) ? 0 : lm_to_handle(L, -1, K_PLAYER);
  bool given = !lua_isnil(L, -1);
  lua_pop(L, 1);
  if (given && !h) return luaL_error(L, "hod.debug.record: player must be a player handle");
  if (!h && lm->emit_nargs > 0 && lm->emit_args) {   // (the event's player: its first argument)
    const EmitArg* a = (const EmitArg*)lm->emit_args;
    if (a[0].t == EmitArg::HANDLE && handle_kind(a[0].h) == K_PLAYER) h = a[0].h;
  }
  if (!h && ticks > 0) return luaL_error(L, "hod.debug.record: name the player (player = p): this event has none");
  lm_charge(L, kGetCost);
  if (!lm->mod->debug) {   // (debug only: a no-op off debug mode)
    lua_pushboolean(L, 0);
    return 1;
  }
  int32_t owner = -1;
  uint32_t g = h ? player_guest(h, &owner) : 0;
  char names[EV_COUNT * 18];
  rec_names(mask, names, sizeof names);
  bh_engine_enter(L);
  bool ok = ticks == 0 ? rec_set(lm->mod, 0, 0, -1, 0, 0, names) : g && rec_set(lm->mod, h, g, owner, (int32_t)ticks, mask, names);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

// --- WASM ---------------------------------------------------------------------------------------------------------
m3ApiRawFunction(wapi_debug_record) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, names);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArg(int32_t, ticks);
  if (len < 0 || len > 512) m3ApiTrap("hod.debug_record: event names at most 512 bytes");
  if (ticks < 0 || ticks > kRecReads) m3ApiTrap("hod.debug_record: ticks must be 0-600");
  m3ApiCheckMem(names, (size_t)len);
  uint64_t mask = 0;
  for (int32_t i = 0; i < len;) {
    int32_t j = i;
    while (j < len && names[j] != ',') j++;
    if (!rec_event_bit(names + i, (size_t)(j - i), &mask)) m3ApiTrap("hod.debug_record: not an event name");
    i = j + 1;
  }
  if (!mask) mask = ~0ull;
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->mod->debug) m3ApiReturn(0);
  if (!ticks) m3ApiReturn(rec_set(wm->mod, 0, 0, -1, 0, 0, "\"all\"") ? 1 : 0);
  if (!wh) m3ApiTrap("hod.debug_record: the first argument must be a player");
  uint64_t h = wg_player(wh);
  int32_t owner = -1;
  uint32_t g = h ? player_guest(h, &owner) : 0;
  char nm[EV_COUNT * 18];
  rec_names(mask, nm, sizeof nm);
  m3ApiReturn(g && rec_set(wm->mod, h, g, owner, ticks, mask, nm) ? 1 : 0);
}
