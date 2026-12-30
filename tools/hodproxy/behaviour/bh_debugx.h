// bh_debugx.h: hod.debug.fields, hooks, stats, mark / measure and net (spec v0.20 D, E, G; v0.21 C caps; Behaviour API
// follow-up B part 7), included by bh_api.h inside namespace bh after bh_record.h. The counters: bh_dbgstats.h.
// Lua:
//   hod.debug.fields(h) -> {{name = "hp", value = 100, writable = false}, ...}: every catalogue field of h's kind that
//     hod.get reads, in catalogue order, with its value now (nil: not readable now) and whether hod.set may write it
//     for this mod now. A player: the player fields, equip.0-14, and for this mod's own host character its template's
//     fields and velocity.x/y, grounded, crouching, seat, move.* (writable: owner_write fields and velocity / move.*, on
//     this machine's player, until the character falls). An enemy or shot: the engine's names, then the catalogued
//     fields of its kind's base and of its declaration's template (arrays: the first 4 elements; runs of bytes: the
//     first 8), and the template's signs. An actor: {}. Not a debug-only call. At most 128 fields (256 nodes, v0.21 C).
//   hod.debug.hooks(base) -> {base = "host:simon", module = "seat 13" | "player module" | "not in memory", entries =
//     {{name = "constructor", status = "ok" | "missing" | "unchecked"}, ...}} or nil (no such base on this build).
//     base: "host:<template>", "<template>" or the module's file "dll<Name>.dll" (any case). The entries are the
//     template's fingerprinted functions (constructor, try_hurt, no_floor, martial_query, voice_silent, start_motion,
//     slot_accept; one the template lacks is left out), checked against a module of it in memory: a host seat's clone
//     first, else a base-game player's module this start met; "unchecked" (module "not in memory") when there is none.
//     A base module is met by an air_jumps / can_kick / air_backdash modifier, a template field read (hod.trace,
//     hod.input.hold_for's `when`) or base-module motions on a player of it. On a title-update base module (Soma,
//     Charlotte, Shanoa, Jonathan, Alucard, Axe Armor) only constructor and try_hurt have fingerprints: the others are
//     "unchecked".
//     hod.debug.hooks() -> the list of bases. Not a debug-only call.
//   hod.debug.stats() -> {handlers = {{name, runtime, calls, last, max, total, cpu_last, cpu_max}, ...}, memory =
//     {used, cap}, limits = {handlers = {used, max}, timers = ..., watches = ..., measures = ...}, queue = {queued,
//     evicted, refused, dropped}, overruns = n, limits_hit = {"draws", ...}}: per handler (name: its event, "#2" for the
//     second handler of an event, "timer", "hod_init" ...; runtime "lua" / "wasm"; instructions in the budget's units:
//     Lua instructions, WASM ops = gas / 50; CPU in ms), counted for the start (bh_dbgstats.h). Not a debug-only call.
//   hod.debug.mark(name) -> bool (debug): a point in this handler entry. hod.debug.measure(name) -> instructions,
//     cpu_ms or nil (debug): the span since name's mark in the same entry (the mark is then closed); each kept for
//     the stage's report: "<mod>: measure <name>: n=.. instructions min/avg/max a/b/c, cpu ms x/y/z" at stage end.
//     16 names a mod (1-23 characters); a 17th logs the limit once and returns false / nil.
//   hod.debug.net([on = true]) -> bool (debug): log the mod's net sends and receives (bh_net.h); off debug mode false.
//   In debug mode each stage end also logs "<mod>: stats: ..." (entries, the three costliest handlers, memory).
// WASM (results as JSON, written only when it fits: the return is its full size, as hod.data):
//   debug_fields(h, dst, cap) -> i32   [{"name":"hp","value":100,"writable":false},...] (4 KB; a cut list ends "...")
//   debug_hooks(base, len, dst, cap) -> i32   {"base":..,"module":..,"entries":[{"name":..,"status":..}]}; len 0: the
//     bases ["host:simon",...]; -1: no such base
//   debug_stats(dst, cap) -> i32   the Lua table's fields as JSON (16 KB; handlers last, "cut":true when cut)
//   debug_mark(name, len) -> i32 1 / 0;   debug_measure(name, len) -> f64 ops (NaN: no mark, or off debug mode)
//   debug_net(on) -> i32 the state (0 off debug mode)
// Costs (v0.21 C): 8 instructions a node (a field, an entry, a row), 1 per 16 output bytes, a field read as hod.get.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kDxFieldsMax = 128;
static const size_t kDxJsonMax = 4096, kDxStatsJsonMax = 16384;
static const char* const kHookNames[7] = {"constructor", "try_hurt", "no_floor", "martial_query", "voice_silent",
                                          "start_motion", "slot_accept"};

// --- fields ---------------------------------------------------------------------------------------------------------
enum DxSrc : uint8_t { DX_PLAYER = 0, DX_EQUIP, DX_HOST, DX_ENEMY, DX_SHOT };
struct DxField {
  char name[40];
  DxSrc src;
  int code;          // player / enemy / shot field id or code (DX_EQUIP: PF_EQUIP0 + k)
  uint8_t type;      // 0 number, 1 boolean, 2 integer, 3 handle
  bool writable;
  int8_t ty;         // the value read: -1 nil, else type
  double v;
  uint64_t hv;       // a handle value (shots' owner)
};

static void dx_add(DxField* f, int* n, int max, const char* name, DxSrc src, int code, uint8_t type, bool w = false) {
  if (*n >= max) return;
  DxField& d = f[(*n)++];
  snprintf(d.name, sizeof d.name, "%s", name);
  d.src = src, d.code = code, d.type = type, d.writable = w, d.ty = -1, d.v = 0, d.hv = 0;
}
// The catalogued template fields of one kind's rows (base and the declaration's template), by the forms reads take
static void dx_add_tmpl(DxField* f, int* n, int max, int t, bool shot) {
  if (t < 0 || t >= bhtmpl::kNumTemplates) return;
  const bhtmpl::EnemyTemplateGen& T = bhtmpl::kTemplates[t];
  for (int i = T.first_field; i < T.first_field + T.nfields; i++) {
    const bhtmpl::EnemyFieldGen& fd = bhtmpl::kFields[i];
    char nm[64];
    int k = fd.array_count ? (fd.array_count < 4 ? fd.array_count : 4) : fd.count > 1 ? (fd.count < 8 ? fd.count : 8) : 1;
    for (int e = 0; e < k; e++) {
      if (fd.array_count) {
        const char* dot = strchr(fd.name, '.');
        if (!dot) break;
        snprintf(nm, sizeof nm, "%.*s[%d]%s", (int)(dot - fd.name), fd.name, e, dot);
      } else if (fd.count > 1) {
        snprintf(nm, sizeof nm, "%s[%d]", fd.name, e);
      } else {
        snprintf(nm, sizeof nm, "%s", fd.name);
      }
      uint8_t ty = 0;
      int code = tmpl_field_code(nm, strlen(nm), shot, &ty);
      if (code >= 0) dx_add(f, n, max, nm, shot ? DX_SHOT : DX_ENEMY, code, ty);
    }
  }
  for (int i = 0; i < bhtmpl::kNumSigns; i++)
    if (bhtmpl::kSigns[i].tmpl == t) {
      uint8_t ty = 0;
      int code = tmpl_field_code(bhtmpl::kSigns[i].name, strlen(bhtmpl::kSigns[i].name), shot, &ty);
      if (code >= 0) dx_add(f, n, max, bhtmpl::kSigns[i].name, shot ? DX_SHOT : DX_ENEMY, code, ty);
    }
}
// Whether hod.set may write host field name of player h for mod m now (char_field_set's rules, values aside)
static bool dx_host_writable(Mod& m, uint64_t h, const char* name, size_t n) {
  uint32_t g = 0;
  HostChar* c = m.nchars ? char_of_player(m, h, &g) : nullptr;
  const charhost::Template* t = c ? char_template(*c) : nullptr;
  if (!t || c->fallen.load() || !char_owner(g)) return false;
  if (const charhost::Field* f = charhost::field_named(*t, name, n)) return f->access == charhost::FA_OWNER_WRITE;
  int x = char_extra_of(name, n);
  return x == CX_VX || x == CX_VY || (x >= CX_WALK && x <= CX_GRAVITY) || x == CX_AIR_JUMPS;
}
// The names of h's catalogue (plain reads of the game for the declaration and the host character); the count
static int dx_fields_list(Mod& m, uint64_t h, DxField* f, int max) {
  int n = 0;
  Kind k = h ? handle_kind(h) : K_NONE;
  if (k == K_PLAYER) {
    for (const auto& pf : kPlayerFields) dx_add(f, &n, max, pf.name, DX_PLAYER, pf.field, pf.type);
    for (int e = 0; e < 15; e++) {
      char nm[12];
      snprintf(nm, sizeof nm, "equip.%d", e);
      dx_add(f, &n, max, nm, DX_EQUIP, PF_EQUIP0 + e, 2);
    }
    uint32_t g = 0;
    HostChar* c = m.nchars ? char_of_player(m, h, &g) : nullptr;
    const charhost::Template* t = c ? char_template(*c) : nullptr;
    if (t) {
      static const char* const kExtra[] = {"velocity.x", "velocity.y", "grounded", "crouching", "seat",
                                           "move.walk_speed", "move.jump_velocity", "move.gravity_scale",
                                           "move.air_jumps_max"};
      for (int i = 0; i < t->nfields; i++)
        dx_add(f, &n, max, t->fields[i].name, DX_HOST, 0, 0,
               dx_host_writable(m, h, t->fields[i].name, strlen(t->fields[i].name)));
      for (const char* x : kExtra) dx_add(f, &n, max, x, DX_HOST, 0, 0, dx_host_writable(m, h, x, strlen(x)));
    }
  } else if (k == K_ENEMY) {
    for (const auto& ef : kEnemyFields) dx_add(f, &n, max, ef.name, DX_ENEMY, ef.field, ef.type);
    uint32_t g = enemy_guest(h);
    int d = g ? game_enemy_decl(g) : -1;
    dx_add_tmpl(f, &n, max, bhtmpl::kBaseEnemy, false);
    if (d >= 0 && d < g_nenemy_decls && g_enemy_decls[d].o.tmpl >= 2) dx_add_tmpl(f, &n, max, g_enemy_decls[d].o.tmpl, false);
  } else if (k == K_SHOT) {
    for (const auto& sf : kShotFields) dx_add(f, &n, max, sf.name, DX_SHOT, sf.field, sf.type);
    uint32_t g = shot_guest(h);
    int d = g ? game_shot_decl(g) : -1;
    dx_add_tmpl(f, &n, max, bhtmpl::kBaseShot, true);
    if (d >= 0 && d < g_nenemy_decls && g_enemy_decls[d].o.tmpl >= 2) dx_add_tmpl(f, &n, max, g_enemy_decls[d].o.tmpl, true);
  }
  return n;
}
// The shots' owner field as a handle (push_shot_field's rule)
static uint64_t dx_shot_owner(uint32_t g, double v) {
  uint32_t e = v > 0 && v <= 4294967295.0 ? (uint32_t)v : 0;
  uint64_t owner = e ? obj_get(e, K_ENEMY) : 0;
  double cv = 0;
  if (!owner && game_shot_field(g, SF_CASTER, &cv) && cv > 0 && cv <= 4294967295.0) {
    Kind have = K_NONE;
    uint64_t ph = obj_find((uint32_t)cv, &have);
    owner = have == K_PLAYER ? ph : 0;
  }
  return owner;
}
// The values (calls: only the fields that are game calls, int / atk / weapon_atk, which run outside the engine section;
// else every other field)
static void dx_fields_read(Mod& m, uint64_t h, DxField* f, int n, bool calls) {
  for (int i = 0; i < n; i++) {
    DxField& d = f[i];
    bool is_call = d.src == DX_PLAYER && field_is_call(d.code);
    if (is_call != calls) continue;
    double v = 0;
    bool ok = false;
    if (d.src == DX_PLAYER || d.src == DX_EQUIP) {
      uint32_t g = player_guest(h);
      ok = g && (is_call ? player_field_read(g, d.code, &v) : game_field(g, d.code, &v));
    } else if (d.src == DX_HOST) {
      int ty = 0;
      ok = char_field_get(m, h, d.name, strlen(d.name), &v, &ty) == 1;
      if (ok) d.type = (uint8_t)ty;
    } else if (d.src == DX_ENEMY) {
      uint32_t g = enemy_guest(h);
      ok = g && game_enemy_field(g, d.code, &v);
    } else {
      uint32_t g = shot_guest(h);
      ok = g && game_shot_decl(g) >= 0 && game_shot_field(g, d.code, &v);
      if (ok && d.type == 3) {
        d.hv = dx_shot_owner(g, v);
        ok = d.hv != 0;
      }
    }
    if (!ok || (d.type != 3 && !std::isfinite(v))) continue;
    d.ty = (int8_t)d.type;
    d.v = d.type == 1 ? (v != 0) : v;
  }
}

// --- JSON out (WASM) ---------------------------------------------------------------------------------------------
struct DxJson {
  char* buf;
  size_t cap, n;
};
static void dxj_put(DxJson& j, const char* fmt, ...) {
  if (j.n >= j.cap) return;
  va_list ap;
  va_start(ap, fmt);
  int w = vsnprintf(j.buf + j.n, j.cap - j.n, fmt, ap);
  va_end(ap);
  if (w < 0) return;
  j.n += (size_t)w < j.cap - j.n ? (size_t)w : j.cap - j.n - 1;
}
static void dxj_value(DxJson& j, const DxField& d) {
  if (d.ty < 0) dxj_put(j, "null");
  else if (d.ty == 3) dxj_put(j, "%d", (int)wasm_handle(d.hv));
  else if (d.ty == 1) dxj_put(j, "%s", d.v != 0 ? "true" : "false");
  else if (d.ty == 2) dxj_put(j, "%lld", (long long)d.v);
  else dxj_put(j, "%.17g", d.v);
}
// Appends piece (len bytes) when it fits under limit with `tail` bytes to spare; false: it didn't (j unchanged)
static bool dxj_try(DxJson& j, const char* piece, size_t len, size_t limit, size_t tail) {
  if (j.n + len + tail > limit) return false;
  memcpy(j.buf + j.n, piece, len);
  j.n += len;
  j.buf[j.n] = 0;
  return true;
}

// --- hooks ----------------------------------------------------------------------------------------------------------
// The host template a base names ("host:<t>", "<t>", "dll<T>.dll", any case), or -1
static int dx_hook_base(const char* s, size_t n) {
  char low[64];
  if (n == 0 || n >= sizeof low) return -1;
  for (size_t i = 0; i < n; i++) low[i] = (char)(s[i] >= 'A' && s[i] <= 'Z' ? s[i] + 32 : s[i]);
  low[n] = 0;
  const char* name = low;
  size_t nn = n;
  if (nn > 5 && !memcmp(low, "host:", 5)) name += 5, nn -= 5;
  else if (nn > 7 && !memcmp(low, "dll", 3) && !memcmp(low + nn - 4, ".dll", 4)) name += 3, nn -= 7;
  for (int i = 0; i < charhost::kNumTemplates; i++)
    if (strlen(charhost::kTemplates[i].name) == nn && !memcmp(charhost::kTemplates[i].name, name, nn)) return i;
  return -1;
}
static const char* dx_hook_status(int where, int8_t st) {   // (st: 1 ok, 0 missing, -2 unchecked, -1 not there)
  return !where || st == -2 ? "unchecked" : st > 0 ? "ok" : "missing";
}
static void dx_hook_module(int where, char* out, size_t n) {
  if (seat_ok(where)) snprintf(out, n, "seat %d", where);
  else snprintf(out, n, "%s", where ? "player module" : "not in memory");
}

// --- mark / measure -------------------------------------------------------------------------------------------------
static MeasureSlot* dx_measure_slot(Mod& m, const char* name, size_t n, bool make) {
  DebugStats& d = m.dstats;
  for (int i = 0; i < d.nmeasure; i++)
    if (strlen(d.measure[i].name) == n && !memcmp(d.measure[i].name, name, n)) return &d.measure[i];
  if (!make) return nullptr;
  if (d.nmeasure >= kMeasureMax) {
    mod_limit(m, LIM_MEASURE, "hod.debug.mark: 16 names (further names are not measured)");
    return nullptr;
  }
  MeasureSlot& s = d.measure[d.nmeasure++];
  s = {};
  memcpy(s.name, name, n);
  return &s;
}
static void dx_mark(Mod& m, MeasureSlot& s, int64_t instr) {
  s.mark_entry = m.dstats.entry_no;
  s.mark_instr = instr;
  s.mark_cycles = cycles_now();
}
// The span since s's mark in this entry (false: no mark open in it); kept for the stage's report, the mark closed
static bool dx_measure(Mod& m, MeasureSlot& s, int64_t instr, int64_t* di, double* dc) {
  if (!s.mark_entry || s.mark_entry != m.dstats.entry_no) return false;
  s.mark_entry = 0;
  *di = instr - s.mark_instr;
  if (*di < 0) *di = 0;
  *dc = cycles_to_ms(cycles_now() - s.mark_cycles);
  if (!s.n || *di < s.imin) s.imin = *di;
  if (!s.n || *di > s.imax) s.imax = *di;
  if (!s.n || *dc < s.cmin) s.cmin = *dc;
  if (!s.n || *dc > s.cmax) s.cmax = *dc;
  s.isum += *di, s.csum += *dc, s.n++;
  return true;
}

// At stage end (the mod's lock held), debug mode only: the measures (then cleared) and a stats line
static void dx_stage_report(Mod& m) {
  if (!m.debug) return;
  DebugStats& d = m.dstats;
  for (int i = 0; i < d.nmeasure; i++) {
    MeasureSlot& s = d.measure[i];
    if (s.n)
      mod_log(m, "measure %s: n=%u instructions min/avg/max %lld/%lld/%lld, cpu ms %.3f/%.3f/%.3f", s.name,
              (unsigned)s.n, (long long)s.imin, (long long)(s.isum / s.n), (long long)s.imax, s.cmin, s.csum / s.n, s.cmax);
    s.n = 0, s.imin = s.imax = s.isum = 0, s.cmin = s.cmax = s.csum = 0, s.mark_entry = 0;
  }
  int top[3] = {-1, -1, -1};
  uint64_t entries = 0;
  for (int i = 0; i < d.nrows; i++) {
    entries += d.rows[i].calls;
    for (int k = 0; k < 3; k++)
      if (top[k] < 0 || d.rows[i].max > d.rows[top[k]].max) {
        for (int j = 2; j > k; j--) top[j] = top[j - 1];
        top[k] = i;
        break;
      }
  }
  if (!entries) return;
  char tops[256];
  size_t k = 0;
  tops[0] = 0;
  for (int i = 0; i < 3 && top[i] >= 0; i++) {
    const HandlerStat& r = d.rows[top[i]];
    int w = snprintf(tops + k, sizeof tops - k, "%s%s (%s) max %lld cpu %.3f ms", i ? ", " : "", r.label,
                     r.rt == 0 ? "lua" : r.rt == 1 ? "wasm" : "-", (long long)r.max, (double)r.cpu_max);
    if (w < 0 || (size_t)w >= sizeof tops - k) break;
    k += (size_t)w;
  }
  mod_log(m, "stats: %llu entries this start; costliest: %s; memory %zu KB of %zu KB", (unsigned long long)entries, tops,
          m.mem.total.load(std::memory_order_relaxed) >> 10, m.mem.cap >> 10);
}

// The handler row's name: its label, "#k" for the k-th handler of an event (k > 1)
static void dx_row_name(const HandlerStat& r, char* out, size_t n) {
  uint32_t rank = r.key != kStatNoKey ? stat_rank(r.key) : 0;
  uint32_t module = r.key != kStatNoKey && r.rt == 1 ? stat_module(r.key) : 0;
  char pre[12] = "";
  if (module) snprintf(pre, sizeof pre, "wasm%u:", (unsigned)module + 1);
  if (rank) snprintf(out, n, "%s%s#%u", pre, r.label, (unsigned)rank + 1);
  else snprintf(out, n, "%s%s", pre, r.label);
}
static int dx_timers_live(const TimerSet& t) {
  int n = 0;
  for (int i = 0; i < t.cap; i++) n += t.t[i].kind != TK_FREE && !t.t[i].dead;
  return n;
}
static const char* const kLimitNames[] = {"draws", "draw_frame", "strikes", "debug_draws", "watch", "trace",
                                                   "measure", "sound_time"};
static_assert(sizeof kLimitNames / sizeof *kLimitNames == LIM_COUNT, "kLimitNames: a name for every ModLimit (a missing one pushes nil / prints (null))");
static int dx_overruns(Mod& m) { return (int)m.dstats.overruns; }   // (Lua's survivable time stops this start)

// --- Lua ------------------------------------------------------------------------------------------------------------
static int api_debug_fields(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_NONE);   // (a stale handle: its names, every value nil)
  if (!h) return luaL_error(L, "hod.debug.fields: the argument must be a handle");
  LuaMod* lm = lm_of(L);
  DxField* f = (DxField*)lua_newuserdatauv(L, sizeof(DxField) * kDxFieldsMax, 0);   // (scratch in the heap)
  bh_engine_enter(L);
  int n = dx_fields_list(*lm->mod, h, f, kDxFieldsMax);
  dx_fields_read(*lm->mod, h, f, n, false);
  bh_engine_leave(L);
  dx_fields_read(*lm->mod, h, f, n, true);   // (the game-call fields, outside the engine section)
  lm_charge(L, (size_t)n * (kLogNodeCost + kGetCost));
  lua_createtable(L, n, 0);
  for (int i = 0; i < n; i++) {
    const DxField& d = f[i];
    lua_createtable(L, 0, 3);
    lua_pushstring(L, d.name);
    lua_setfield(L, -2, "name");
    if (d.ty == 1) lua_pushboolean(L, d.v != 0);
    else if (d.ty == 2) lua_pushinteger(L, (lua_Integer)d.v);
    else if (d.ty == 3) lm_push_handle(L, d.hv);
    else if (d.ty == 0) lua_pushnumber(L, d.v);
    else lua_pushnil(L);
    lua_setfield(L, -2, "value");
    lua_pushboolean(L, d.writable);
    lua_setfield(L, -2, "writable");
    lua_rawseti(L, -2, i + 1);
  }
  return 1;
}

static int api_debug_hooks(lua_State* L) {
  if (lua_isnoneornil(L, 1)) {   // (the bases this build has)
    lm_charge(L, (size_t)charhost::kNumTemplates * kLogNodeCost);
    lua_createtable(L, charhost::kNumTemplates, 0);
    for (int i = 0; i < charhost::kNumTemplates; i++) {
      lua_pushstring(L, charhost::kTemplates[i].base);
      lua_rawseti(L, -2, i + 1);
    }
    return 1;
  }
  size_t n = 0;
  const char* s = luaL_checklstring(L, 1, &n);
  int t = dx_hook_base(s, n);
  lm_charge(L, 8 * kLogNodeCost);
  if (t < 0) return lua_pushnil(L), 1;
  int8_t st[7] = {0, 0, 0, 0, 0, 0, 0};
  bh_engine_enter(L);
  int where = game_hooks(t, st, 7);
  bh_engine_leave(L);
  const charhost::Template& T = charhost::kTemplates[t];
  const charhost::Sig* sigs[7] = {&T.ctor, &T.tryhurt, &T.nofloor, &T.command, &T.voice_silent, &T.start_motion, &T.slot_accept};
  char mod[24];
  dx_hook_module(where, mod, sizeof mod);
  lua_createtable(L, 0, 3);
  lua_pushstring(L, T.base);
  lua_setfield(L, -2, "base");
  lua_pushstring(L, mod);
  lua_setfield(L, -2, "module");
  lua_createtable(L, 7, 0);
  int k = 0;
  for (int i = 0; i < 7; i++) {
    if (!sigs[i]->rva || (where && st[i] == -1)) continue;
    lua_createtable(L, 0, 2);
    lua_pushstring(L, kHookNames[i]);
    lua_setfield(L, -2, "name");
    lua_pushstring(L, dx_hook_status(where, st[i]));
    lua_setfield(L, -2, "status");
    lua_rawseti(L, -2, ++k);
  }
  lua_setfield(L, -2, "entries");
  return 1;
}

static void dx_lua_pair(lua_State* L, const char* key, lua_Integer used, lua_Integer max) {
  lua_createtable(L, 0, 2);
  lua_pushinteger(L, used);
  lua_setfield(L, -2, "used");
  if (max != INT32_MAX) {   // (OpenHoD has no most for some: no max then)
    lua_pushinteger(L, max);
    lua_setfield(L, -2, "max");
  }
  lua_setfield(L, -2, key);
}
static int api_debug_stats(lua_State* L) {
  Mod& m = *lm_of(L)->mod;
  DebugStats& d = m.dstats;
  lm_charge(L, (size_t)(d.nrows * 9 + 20) * kLogNodeCost);
  lua_createtable(L, 0, 6);
  lua_createtable(L, d.nrows, 0);
  for (int i = 0; i < d.nrows; i++) {
    const HandlerStat& r = d.rows[i];
    char nm[40];
    dx_row_name(r, nm, sizeof nm);
    lua_createtable(L, 0, 8);
    lua_pushstring(L, nm);
    lua_setfield(L, -2, "name");
    lua_pushstring(L, r.rt == 0 ? "lua" : r.rt == 1 ? "wasm" : "-");
    lua_setfield(L, -2, "runtime");
    lua_pushinteger(L, r.calls);
    lua_setfield(L, -2, "calls");
    lua_pushinteger(L, r.last);
    lua_setfield(L, -2, "last");
    lua_pushinteger(L, r.max);
    lua_setfield(L, -2, "max");
    lua_pushinteger(L, r.total);
    lua_setfield(L, -2, "total");
    lua_pushnumber(L, r.cpu_last);
    lua_setfield(L, -2, "cpu_last");
    lua_pushnumber(L, r.cpu_max);
    lua_setfield(L, -2, "cpu_max");
    lua_rawseti(L, -2, i + 1);
  }
  lua_setfield(L, -2, "handlers");
  lua_createtable(L, 0, 2);
  lua_pushinteger(L, (lua_Integer)m.mem.total.load(std::memory_order_relaxed));
  lua_setfield(L, -2, "used");
  lua_pushinteger(L, (lua_Integer)m.mem.cap);
  lua_setfield(L, -2, "cap");
  lua_setfield(L, -2, "memory");
  lua_createtable(L, 0, 4);
  dx_lua_pair(L, "handlers", m.nhandlers, kMaxHandlers);
  dx_lua_pair(L, "timers", dx_timers_live(m.timers), kMaxTimers);
  dx_lua_pair(L, "watches", m.nwatch, 32);
  dx_lua_pair(L, "measures", d.nmeasure, kMeasureMax);
  lua_setfield(L, -2, "limits");
  AcquireSRWLockShared(&m.defer.lk);
  uint32_t ev_n = m.defer.evicted, rf = m.defer.refused, dr = m.defer.dropped;
  ReleaseSRWLockShared(&m.defer.lk);
  lua_createtable(L, 0, 4);
  lua_pushinteger(L, m.defer.nqueued.load(std::memory_order_relaxed));
  lua_setfield(L, -2, "queued");
  lua_pushinteger(L, ev_n);
  lua_setfield(L, -2, "evicted");
  lua_pushinteger(L, rf);
  lua_setfield(L, -2, "refused");
  lua_pushinteger(L, dr);
  lua_setfield(L, -2, "dropped");
  lua_setfield(L, -2, "queue");
  lua_pushinteger(L, dx_overruns(m));
  lua_setfield(L, -2, "overruns");
  uint32_t said = m.limits_said.load(std::memory_order_relaxed);
  lua_createtable(L, 4, 0);
  int k = 0;
  for (int i = 0; i < LIM_COUNT; i++)
    if (said >> i & 1) lua_pushstring(L, kLimitNames[i]), lua_rawseti(L, -2, ++k);
  if (said >> 31 & 1) lua_pushstring(L, "memory"), lua_rawseti(L, -2, ++k);
  lua_setfield(L, -2, "limits_hit");
  return 1;
}

// The instructions the running Lua entry has spent so far (its charges and the hook step in progress)
static int64_t dx_lua_instr(lua_State* L) { return lm_of(L)->charged_total + lm_partial_step(L); }
static const char* dx_name_arg(lua_State* L, const char* fn, size_t* n) {
  const char* s = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, n) : nullptr;
  if (!s || *n < 1 || *n >= (size_t)kMeasureName) luaL_error(L, "%s: the name must be a string of 1-23 characters", fn);
  return s;
}
static int api_debug_mark(lua_State* L) {
  size_t n = 0;
  const char* s = dx_name_arg(L, "hod.debug.mark", &n);
  LuaMod* lm = lm_of(L);
  lm_charge(L, kLogNodeCost);
  if (!lm->mod->debug) return lua_pushboolean(L, 0), 1;
  MeasureSlot* ms = dx_measure_slot(*lm->mod, s, n, true);
  if (ms) dx_mark(*lm->mod, *ms, dx_lua_instr(L));
  lua_pushboolean(L, ms != nullptr);
  return 1;
}
static int api_debug_measure(lua_State* L) {
  size_t n = 0;
  const char* s = dx_name_arg(L, "hod.debug.measure", &n);
  LuaMod* lm = lm_of(L);
  int64_t at = dx_lua_instr(L);   // (before this call's own charge)
  lm_charge(L, kLogNodeCost);
  MeasureSlot* ms = lm->mod->debug ? dx_measure_slot(*lm->mod, s, n, false) : nullptr;
  int64_t di = 0;
  double dc = 0;
  if (!ms || !dx_measure(*lm->mod, *ms, at, &di, &dc)) return lua_pushnil(L), 1;
  lua_pushinteger(L, di);
  lua_pushnumber(L, dc);
  return 2;
}
// hod.cpu_ms() (spec v0.57): this handler entry's script CPU so far (ms), the clock the 20 ms time guard reads (lock
// waits and the game's sound calls left out). Debug mode only: nil otherwise, and outside an entry (a script that
// branched on its own speed would play differently on a slower PC and drift from the other machines online)
static int api_cpu_ms(lua_State* L) {
  LuaMod* lm = lm_of(L);
  lm_charge(L, kGetCost);
  if (!lm->mod->debug || !lm->active) return lua_pushnil(L), 1;
  lua_pushnumber(L, guard_cpu_ms(lm->guard));
  return 1;
}
static int api_debug_net(lua_State* L) {
  bool on = lua_isnone(L, 1) || lua_toboolean(L, 1);
  Mod& m = *lm_of(L)->mod;
  if (!m.debug) return lua_pushboolean(L, 0), 1;
  m.dstats.net_on = on;
  lua_pushboolean(L, on);
  return 1;
}

// --- WASM -----------------------------------------------------------------------------------------------------------
static WasmMod* dx_wm(IM3Runtime rt) { return (WasmMod*)m3_GetUserData(rt); }
// Writes j's text to dst when it fits in cap; the full size
static int32_t dx_out(const DxJson& j, char* dst, int32_t cap) {
  if (j.n <= (size_t)cap) memcpy(dst, j.buf, j.n);
  return (int32_t)j.n;
}

m3ApiRawFunction(wapi_debug_fields) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  if (cap < 0) m3ApiTrap("hod.debug_fields: negative buffer length");
  m3ApiCheckMem(dst, (size_t)cap);
  uint64_t h = wh ? handle_of_wasm(wh) : 0;
  if (!wh) m3ApiTrap("hod.debug_fields: the first argument must be a handle");
  if (!h) {   // (its object has gone: an empty list; it must not turn the mod off, as Lua's doesn't)
    if (cap >= 2) memcpy(dst, "[]", 2);
    m3ApiReturn(2);
  }
  WasmMod* wm = dx_wm(runtime);
  DxField f[kDxFieldsMax];
  int n = dx_fields_list(*wm->mod, h, f, kDxFieldsMax);
  dx_fields_read(*wm->mod, h, f, n, false);
  dx_fields_read(*wm->mod, h, f, n, true);
  char buf[kDxJsonMax + 1];
  DxJson j = {buf, sizeof buf, 0};
  buf[0] = 0;
  dxj_put(j, "[");
  int shown = 0;
  for (int i = 0; i < n; i++) {   // (each entry whole, or none: a cut list ends "...")
    char e[160];
    DxJson ej = {e, sizeof e, 0};
    dxj_put(ej, "%s{\"name\":\"%s\",\"value\":", shown ? "," : "", f[i].name);
    dxj_value(ej, f[i]);
    dxj_put(ej, ",\"writable\":%s}", f[i].writable ? "true" : "false");
    if (!dxj_try(j, e, ej.n, kDxJsonMax, 8)) {
      dxj_put(j, "%s\"...\"", shown ? "," : "");
      break;
    }
    shown++;
  }
  dxj_put(j, "]");
  if (!wm_pay(runtime, (uint64_t)n * (kLogNodeCost + kGetCost) + j.n / 16)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(dx_out(j, dst, cap));
}

m3ApiRawFunction(wapi_debug_hooks) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, bp);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  if (len < 0 || len > 63 || cap < 0) m3ApiTrap("hod.debug_hooks: a base of at most 63 bytes, a buffer length >= 0");
  m3ApiCheckMem(bp, (size_t)len);
  m3ApiCheckMem(dst, (size_t)cap);
  char buf[kDxJsonMax + 1];
  DxJson j = {buf, sizeof buf, 0};
  buf[0] = 0;
  if (!len) {
    dxj_put(j, "[");
    for (int i = 0; i < charhost::kNumTemplates; i++) dxj_put(j, "%s\"%s\"", i ? "," : "", charhost::kTemplates[i].base);
    dxj_put(j, "]");
  } else {
    int t = dx_hook_base(bp, (size_t)len);
    if (t < 0) {
      if (!wm_pay(runtime, kLogNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
      m3ApiReturn(-1);
    }
    int8_t st[7] = {0, 0, 0, 0, 0, 0, 0};
    int where = game_hooks(t, st, 7);
    const charhost::Template& T = charhost::kTemplates[t];
    const charhost::Sig* sigs[7] = {&T.ctor, &T.tryhurt, &T.nofloor, &T.command, &T.voice_silent, &T.start_motion, &T.slot_accept};
    char mod[24];
    dx_hook_module(where, mod, sizeof mod);
    dxj_put(j, "{\"base\":\"%s\",\"module\":\"%s\",\"entries\":[", T.base, mod);
    int k = 0;
    for (int i = 0; i < 7; i++) {
      if (!sigs[i]->rva || (where && st[i] == -1)) continue;
      dxj_put(j, "%s{\"name\":\"%s\",\"status\":\"%s\"}", k++ ? "," : "", kHookNames[i], dx_hook_status(where, st[i]));
    }
    dxj_put(j, "]}");
  }
  if (!wm_pay(runtime, 8 * (uint64_t)kLogNodeCost + j.n / 16)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(dx_out(j, dst, cap));
}

// hod.debug.stats as JSON into j (at most limit bytes: the handlers come last and a cut list ends with "cut": true);
// the rows walked (for the charge). WASM's debug_stats and the offline runner's report (tools/hodmodtest)
static int dx_stats_json(Mod& m, DxJson& j, size_t limit) {
  DebugStats& d = m.dstats;
  AcquireSRWLockShared(&m.defer.lk);
  uint32_t ev_n = m.defer.evicted, rf = m.defer.refused, dr = m.defer.dropped;
  ReleaseSRWLockShared(&m.defer.lk);
  dxj_put(j, "{\"memory\":{\"used\":%zu,\"cap\":%zu},", m.mem.total.load(std::memory_order_relaxed), m.mem.cap);
  dxj_put(j, "\"limits\":{");
  auto pair = [&](const char* key, int used, int max) {   // (as dx_lua_pair)
    dxj_put(j, "%s\"%s\":{\"used\":%d", !strcmp(key, "handlers") ? "" : ",", key, used);
    if (max != INT32_MAX) dxj_put(j, ",\"max\":%d", max);
    dxj_put(j, "}");
  };
  pair("handlers", m.nhandlers, kMaxHandlers);
  pair("timers", dx_timers_live(m.timers), kMaxTimers);
  pair("watches", m.nwatch, 32);
  pair("measures", d.nmeasure, kMeasureMax);
  dxj_put(j, "},");
  dxj_put(j, "\"queue\":{\"queued\":%d,\"evicted\":%u,\"refused\":%u,\"dropped\":%u},\"overruns\":%d,\"limits_hit\":[",
          m.defer.nqueued.load(std::memory_order_relaxed), ev_n, rf, dr, dx_overruns(m));
  uint32_t said = m.limits_said.load(std::memory_order_relaxed);
  int k = 0;
  for (int i = 0; i < LIM_COUNT; i++)
    if (said >> i & 1) dxj_put(j, "%s\"%s\"", k++ ? "," : "", kLimitNames[i]);
  if (said >> 31 & 1) dxj_put(j, "%s\"memory\"", k ? "," : "");
  dxj_put(j, "],\"handlers\":[");
  bool cut = false;
  for (int i = 0; i < d.nrows; i++) {
    const HandlerStat& r = d.rows[i];
    char nm[40], e[256];
    dx_row_name(r, nm, sizeof nm);
    int w = snprintf(e, sizeof e, "%s{\"name\":\"%s\",\"runtime\":\"%s\",\"calls\":%u,\"last\":%lld,\"max\":%lld,"
                     "\"total\":%lld,\"cpu_last\":%.4f,\"cpu_max\":%.4f}", i ? "," : "", nm,
                     r.rt == 0 ? "lua" : r.rt == 1 ? "wasm" : "-", (unsigned)r.calls, (long long)r.last,
                     (long long)r.max, (long long)r.total, (double)r.cpu_last, (double)r.cpu_max);
    if (w < 0 || (size_t)w >= sizeof e || !dxj_try(j, e, (size_t)w, limit, 16)) {
      cut = true;
      break;
    }
  }
  dxj_put(j, cut ? "],\"cut\":true}" : "]}");
  return d.nrows;
}

m3ApiRawFunction(wapi_debug_stats) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(char*, dst);
  m3ApiGetArg(int32_t, cap);
  if (cap < 0) m3ApiTrap("hod.debug_stats: negative buffer length");
  m3ApiCheckMem(dst, (size_t)cap);
  char buf[kDxStatsJsonMax + 1];
  DxJson j = {buf, sizeof buf, 0};
  buf[0] = 0;
  int rows = dx_stats_json(*dx_wm(runtime)->mod, j, kDxStatsJsonMax);
  if (!wm_pay(runtime, (uint64_t)(rows * 9 + 20) * kLogNodeCost + j.n / 16)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(dx_out(j, dst, cap));
}

// The ops the running WASM entry has spent so far, as a count that grows (gas left falls)
static int64_t dx_wasm_instr(WasmMod* wm) { return -(int64_t)(wm_gas_left(wm) / kWasmUnitsPerInstr); }
m3ApiRawFunction(wapi_debug_mark) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, len);
  if (len < 1 || len >= kMeasureName) m3ApiTrap("hod.debug_mark: a name of 1-23 bytes");
  m3ApiCheckMem(np, (size_t)len);
  WasmMod* wm = dx_wm(runtime);
  if (!wm_pay(runtime, kLogNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  if (!wm->mod->debug) m3ApiReturn(0);
  MeasureSlot* ms = dx_measure_slot(*wm->mod, np, (size_t)len, true);
  if (ms) dx_mark(*wm->mod, *ms, dx_wasm_instr(wm));
  m3ApiReturn(ms ? 1 : 0);
}
m3ApiRawFunction(wapi_debug_measure) {
  m3ApiReturnType(double);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, len);
  if (len < 1 || len >= kMeasureName) m3ApiTrap("hod.debug_measure: a name of 1-23 bytes");
  m3ApiCheckMem(np, (size_t)len);
  WasmMod* wm = dx_wm(runtime);
  int64_t at = dx_wasm_instr(wm);   // (before this call's own charge)
  if (!wm_pay(runtime, kLogNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  MeasureSlot* ms = wm->mod->debug ? dx_measure_slot(*wm->mod, np, (size_t)len, false) : nullptr;
  int64_t di = 0;
  double dc = 0;
  if (!ms || !dx_measure(*wm->mod, *ms, at, &di, &dc)) m3ApiReturn(std::nan(""));
  m3ApiReturn((double)di);
}
m3ApiRawFunction(wapi_cpu_ms) {   // (v0.57: as hod.cpu_ms; NaN outside debug mode or an entry)
  m3ApiReturnType(double);
  WasmMod* wm = dx_wm(runtime);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  if (!wm->mod->debug || !wm->active) m3ApiReturn(std::nan(""));
  m3ApiReturn(guard_cpu_ms(wm->guard));
}
m3ApiRawFunction(wapi_debug_net) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, on);
  Mod& m = *dx_wm(runtime)->mod;
  if (!m.debug) m3ApiReturn(0);
  m.dstats.net_on = on != 0;
  m3ApiReturn(on != 0 ? 1 : 0);
}
