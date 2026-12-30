// bh_reload.h: reload a behaviour mod without restarting the game (spec v0.20 F, v0.21 F "Debug (round 2 minors)").
//
// The Mod Loader's Reload writes the mod's new scripts and data into HOD_FEATURE_DATA\behaviour\<id>\ (behaviour.txt is
// left as the start wrote it) and then a request into HOD_FEATURE_DATA\behaviour\reload.txt: one line per mod,
//   <mod id> <request number> <stage|now>
// (the whole file replaced at once; a number other than the last one read for that mod is a new request). The engine
// reads the file at each stage start and, while a stage runs, every 30 global frames (only when some mod of this start
// is in debug mode: no file look otherwise).
// A request is done under the mod's own lock, so no entry of the mod runs meanwhile:
//   - the record stays (game threads hold Mod* and LoadedMod*): its added rows, item rows, host seats, enemies, motion
//     lines, sprites and store are the start's;
//   - the mod goes off, then what a fail-closed undo takes back is taken (rules and claims, queued work, timers,
//     handles, draws), and its menu rows, weapon clips, anchors, input masks and solid cells;
//   - its Lua state and WASM runtimes are closed in place (their structs stay readable for hooks that look at them
//     without the lock, and are freed a few seconds later), its data and binary files freed;
//   - the runtimes and data load again from the folder (bh_loader.h load_runtimes: hod_init and the scripts' top level
//     run with the load budgets); the mod is on again, with store("loaded") delivered again when its store is loaded.
// "stage" requests run at the next stage start (before stage_start's handlers); "now" ones at the next global frame,
// for a mod whose block says `reload: "now"` (the Mod Loader writes "now" only then).
// Refused with a log line (the running scripts stay): an online game (hod.is_host's role known), a mod not in debug
// mode, a mod that never got past its declarations at the start, a changed behaviour.txt (scripts, data files, rows,
// items, enemies, characters, motions, pure functions, store or debug lines: a new start), a mod with host
// characters (their states, motions and commands are set up once per start) or pure functions (baked once per start),
// a mod with motion lines that failed at the start (they were dropped then).
// "now" is refused for a mod with base-module motions (made at module load / player creation) or host characters'
// state hooks (spec v0.21 F; slot and condition checks are not in this engine): it reloads at the next stage start.
// A reload whose new scripts load uses game hooks that were not installed at the start (the word search and the WASM
// imports: strike, guard_box, nearest_enemy, enemy_boxes, collision_boxes, body_sprite, body_history, weapon_clip,
// item_use / pickup, body_override / draw_body, a hod.sprite path the start did not have) fails, and the last good
// version starts again (below).
// Hot reload (spec v0.70): before anything goes, the new scripts compile, the data parses and the modules validate
// (reload_precheck: a failure is a refusal, the old version never stopped). The old Lua scripts' on_unload() result is
// copied out (Carry) and handed to the new scripts' on_reload(old_state). A version that fails while starting (an
// error in the top level, hod_init or on_reload; a new hook need) is undone, its store changes too (one store
// transaction per attempt), and the last good version (LoadedMod::src_good, kept by bh_loader.h for Debug mods) starts
// again from memory: "failed: ...: the last good version runs again". Only when that fails too is the mod off until a
// later request or a new start. Every outcome is one engine line "<mod>: reload <n>: ...", which the Mod Loader shows,
// and 5 s on the stop-overlay line (debug mode).
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdarg>

namespace bh {

enum { RW_NONE = 0, RW_STAGE = 1, RW_NOW = 2 };
static const size_t kReloadFileMax = 16u << 10;
static const uint32_t kReloadPollFrames = 30;
static const uint64_t kGraveMs = 3000;   // (a closed runtime's struct is freed this long after the reload)

// The structs of closed runtimes (their Lua state / wasm3 runtime already gone), freed once no hook can still be
// reading them: a hook that looks at a mod without its lock (ev_chain's busy branch) holds the pointer for microseconds
struct Grave {
  void* p;
  bool wasm;
  uint64_t at;
  Grave* next;
};
static Grave* g_graves;
static SRWLOCK g_graves_lk = SRWLOCK_INIT;
static uint32_t g_reload_frames;
static FILETIME g_reload_seen;   // (reload.txt's last write time and size read)
static DWORD g_reload_size;
static int8_t g_reload_on = -1;   // (some mod of this start is in debug mode: -1 not known yet)
static SRWLOCK g_reload_lk = SRWLOCK_INIT;   // (the stage thread and the global frame's worker: one at a time)

// A Lua state closed in place: nothing runs in it again; hooks that read its handler list find it empty
static void lm_hollow(LuaMod* lm) {
  if (!lm) return;
  lm->event_mask = 0;
  lm->nhandlers = 0;
  InterlockedExchange(&lm->ncast_misses, 0);
  if (lm->L) lua_close(lm->L);
  lm->L = nullptr;
}
// The same for a WASM module (wm_close without the struct's free)
static void wm_hollow(WasmMod* wm) {
  if (!wm) return;
  wm->event_mask = 0;
  wm->nhandlers = 0;
  InterlockedExchange(&wm->nmisses, 0);   // (on_miss's table: a gone module never answers a busy chain)
  if (wm->pages_booked) wm->mod->mem.total.fetch_sub(wm->pages_booked);
  wm->pages_booked = 0;
#if HOD_WASM_AOT
  wm_aot_release(wm);
#endif
  wm_srcmap_free(wm->srcmap);
  wm->srcmap = nullptr;
  if (wm->rt) m3_FreeRuntime(wm->rt);
  else if (wm->module) m3_FreeModule(wm->module);
  if (wm->env) m3_FreeEnvironment(wm->env);
  wm->rt = nullptr, wm->module = nullptr, wm->env = nullptr;
}
static void grave_add(void* p, bool wasm) {
  if (!p) return;
  Grave* g = (Grave*)malloc(sizeof(Grave));
  if (!g) return;   // (no memory for the note: the small struct stays, never freed)
  *g = {p, wasm, now_ms(), nullptr};
  AcquireSRWLockExclusive(&g_graves_lk);
  g->next = g_graves;
  g_graves = g;
  ReleaseSRWLockExclusive(&g_graves_lk);
}
// Frees the graves older than kGraveMs (all: the tests' reset)
static void graves_sweep(bool all = false) {
  uint64_t now = now_ms();
  AcquireSRWLockExclusive(&g_graves_lk);
  for (Grave** pp = &g_graves; *pp;) {
    Grave* g = *pp;
    if (!all && now - g->at < kGraveMs) {
      pp = &g->next;
      continue;
    }
    *pp = g->next;
    if (g->wasm) wm_close((WasmMod*)g->p);
    else lm_close((LuaMod*)g->p);
    free(g);
  }
  ReleaseSRWLockExclusive(&g_graves_lk);
}

// The hooks a load may ask for, which the proxy installs only at a start
struct WantSnap {
  bool strikes, guard, targets, boxes, colview, body_art, history, wclip, items, self_hurt, body, menupal, hurtbox, fill;
};
static WantSnap wants_snap() {
  return {g_wants_strikes.load(), g_wants_guard.load(), g_wants_targets.load(), g_wants_boxes.load(),
          g_wants_colview.load(), g_wants_body_art.load(), g_wants_history.load(), g_wants_wclip.load(),
          g_wants_items.load(),   g_wants_self_hurt.load(), ev_draw_body_wanted(), g_wants_menupal.load(),
          g_wants_hurtbox.load(), g_wants_fill.load()};
}
// The first hook the reload asked for that the start did not have (null: none); the flags it set go back
static const char* wants_new(const WantSnap& a, const WantSnap& b, Mod& m, bool body_before) {
  const char* what = nullptr;
  auto flag = [&](bool before, bool now, std::atomic<bool>& g, const char* name) {
    if (!before && now) {
      g.store(false);
      if (!what) what = name;
    }
  };
#ifdef HOD_FORK_HOST
  flag(a.strikes, b.strikes, g_wants_strikes, "hod.strike / hod.grab");
#else
  flag(a.strikes, b.strikes, g_wants_strikes, "hod.strike");
#endif
  flag(a.guard, b.guard, g_wants_guard, "hod.guard_box");
  flag(a.targets, b.targets, g_wants_targets, "hod.nearest_enemy");
#ifdef HOD_FORK_HOST   // (g_wants_sizes needs no hook of its own: a reload may turn it on)
  flag(a.boxes, b.boxes, g_wants_boxes, "hod.enemy_boxes / hod.enemy_info / hod.grab");
#else
  flag(a.boxes, b.boxes, g_wants_boxes, "hod.enemy_boxes");
#endif
  flag(a.colview, b.colview, g_wants_colview, "hod.debug.collision_boxes");
  flag(a.body_art, b.body_art, g_wants_body_art, "hod.body_sprite");
  flag(a.history, b.history, g_wants_history, "hod.body_history");
  flag(a.wclip, b.wclip, g_wants_wclip, "hod.weapon_clip");
  flag(a.items, b.items, g_wants_items, "the item_use / pickup events");
  flag(a.menupal, b.menupal, g_wants_menupal, "hod.menu_palette");
  flag(a.self_hurt, b.self_hurt, g_wants_self_hurt, "hod.hurt_self");
  flag(a.hurtbox, b.hurtbox, g_wants_hurtbox, "hod.hurtbox");
  flag(a.fill, b.fill, g_wants_fill, "hod.enemy_fill");
  if (!a.body && b.body) {
    m.rules.wants_body = body_before;
    if (!what) what = "hod.body_override / the draw_body event";
  }
  for (int k = 0; k < m.nsprites && !what; k++)   // (the proxy sizes its art table once, at boot: a new one never draws)
    if (m.sprites[k] >= g_start_nsprites) what = "hod.sprite with a sprite path the start did not have";
  return what;
}

// What changed between two behaviour.txt texts, for the refusal (both parse; text: "" when one doesn't)
static const char* manifest_change(const char* a, size_t an, const char* b, size_t bn, int api) {
  std::unique_ptr<Manifest, void (*)(void*)> ma((Manifest*)calloc(1, sizeof(Manifest)), &manifest_delete),
      mb((Manifest*)calloc(1, sizeof(Manifest)), &manifest_delete);
  char why[160];
  if (!ma || !mb) return "behaviour.txt";
  if (!manifest_parse(a, an, api, ma.get(), why, sizeof why) || !manifest_parse(b, bn, api, mb.get(), why, sizeof why))
    return "behaviour.txt (it no longer reads)";
  const Manifest &x = *ma, &y = *mb;
#define BH_SAME(n, arr) (x.n == y.n && !memcmp(x.arr, y.arr, sizeof x.arr[0] * (size_t)x.n))
  if (!BH_SAME(n, s.p)) return "its scripts";
  if (!BH_SAME(ndata, data.p)) return "its data files";
  if (!BH_SAME(nbin, bin.p)) return "its binary files";
  if (!BH_SAME(nrows, rows.p)) return "its added rows";
  if (!BH_SAME(nitems, items.p)) return "its item rows";
  auto same_enemies = [&] {   // (its field lines stand beside it: their bytes, not where they are)
    for (int i = 0; i < x.nenemies; i++) {
      EnemyDecl p, q;
      memcpy(&p, &x.enemies[i], sizeof p), memcpy(&q, &y.enemies[i], sizeof q);
      p.fields = q.fields = nullptr, p.fields_cap = q.fields_cap = 0;
      if (memcmp(&p, &q, sizeof p) ||
          (p.nfields && memcmp(x.enemies[i].fields, y.enemies[i].fields, sizeof(FieldLine) * (size_t)p.nfields)))
        return false;
    }
    return true;
  };
  if (x.nenemies != y.nenemies || !same_enemies() || !BH_SAME(npreloads, preloads)) return "its enemies and shots";
  if (!BH_SAME(nchars, chars.p)) return "its host characters";
  if (!BH_SAME(npure, pure.p)) return "its pure functions";
  if (!BH_SAME(nmotions, motions.p)) return "its base-module motions";
#undef BH_SAME
  if (strcmp(x.uuid, y.uuid) || x.nfrom != y.nfrom || memcmp(x.from, y.from, sizeof x.from) ||
      x.debug_store != y.debug_store || x.mod_version != y.mod_version)
    return "its store lines (uuid, store_from, debug_store, mod_version)";
#ifdef HOD_FORK_HOST
  if (strcmp(x.mod_uuid, y.mod_uuid)) return "its mod_uuid line";
#endif
  if (x.debug != y.debug) return "its debug line";
  if (x.api != y.api) return "its api line";
  return "behaviour.txt (comments or spacing)";
}

static bool reload_lock(Mod& m, bool wait) {
  int64_t end = qpc_now() + (int64_t)(100.0 * g_clock.qpc_per_ms);
  for (;;) {
    LockResult r = modlock_acquire(m.lock, &m, WAIT_TRY);
    if (r == LOCK_OK) return true;
    if (!wait || r != LOCK_BUSY || qpc_now() >= end) return false;
    SwitchToThread();
  }
}

enum ReloadResult { RL_DONE, RL_REFUSED, RL_FAILED, RL_BUSY, RL_NOT_NOW, RL_ROLLED };

// What the mod's scripts made that lives outside its runtimes goes (under its lock): the fail-closed undo's part (rules
// and claims but its added rows, queued work, timers, handles, draws) and its menu rows, weapon clips, anchors, input
// masks and solid cells
static void reload_takeback(Mod& md) {
  ev_draws_clear(md);
  rules_undo(md.rules);
  rules_reload(md);
  defer_clear(md, md.defer);
  timers_free(md.timers, md.mem);   // (their Lua references go with the state)
  sound_stops_queue(md);   // (its live cues: stopped at the next player update, bh_sound.h)
  handle_release_mod(g_handles, md.index, now_ms(), [](const HandleSlot&, uint64_t) {});
  menu_text_drop(&md);
  menu_items_drop(&md);
  wclip_clear(0, &md);
  anchor_clear(0, &md);
  fill_clear(&md);   // (bh_fill.h: its enemy fills)
  hurtbox_clear(0, &md);
  isup_clear(0, &md);
  solid_clear(&md);
}

// --- carried state (spec v0.70): the old scripts' on_unload() result, copied into the new scripts' on_reload -------
// A blob of tagged values in C memory (never the Lua heaps): nil, false, true, an integer, a number, a string (u32
// length), a table (u32 count, then count key/value pairs). Nested tables at most 32 deep, 65,536 entries, 1 MB.
enum CarryTag : uint8_t { CT_NIL = 0, CT_FALSE, CT_TRUE, CT_INT, CT_NUM, CT_STR, CT_TABLE };
static const uint32_t kCarryMaxBytes = 1u << 20, kCarryMaxEntries = 65536;
static const int kCarryMaxDepth = 32;
struct Carry {
  uint8_t* p;
  uint32_t n, cap, entries;
  bool none;               // (the old scripts have no on_unload)
  const char* err;         // (set: no state carries; errbuf holds the text)
  char errbuf[120];
  const void* path[kCarryMaxDepth + 1];   // (the tables on the current path: a table met again there is a cycle)
};
static void carry_free(Carry& c) {
  free(c.p);
  c.p = nullptr;
  c.n = c.cap = c.entries = 0;
}
static bool carry_fail(Carry& c, const char* fmt, const char* a = "") {
  if (!c.err) {
    snprintf(c.errbuf, sizeof c.errbuf, fmt, a);
    c.err = c.errbuf;
  }
  return false;
}
static bool carry_bytes(Carry& c, const void* d, uint32_t k) {
  if (c.err) return false;
  if (c.n + (uint64_t)k > kCarryMaxBytes) return carry_fail(c, "it is over 1 MB");
  if (c.n + k > c.cap) {
    uint32_t cap = c.cap ? c.cap : 256;
    while (cap < c.n + k) cap *= 2;
    uint8_t* p = (uint8_t*)realloc(c.p, cap);
    if (!p) return carry_fail(c, "no memory for it");
    c.p = p, c.cap = cap;
  }
  memcpy(c.p + c.n, d, k);
  c.n += k;
  return true;
}
static bool carry_tag(Carry& c, CarryTag t) { return carry_bytes(c, &t, 1); }
// The value at idx (absolute) of the old state, inside its protected call: reads only (lua_next on a plain table, the
// to* calls on their own types), so nothing here allocates in the Lua heap
static bool carry_put(lua_State* L, int idx, Carry& c, int depth, bool key) {
  int t = lua_type(L, idx);
  switch (t) {
    case LUA_TNIL:
      if (key || depth) return carry_fail(c, "a nil inside a table");   // (never: lua_next gives no nil)
      return carry_tag(c, CT_NIL);
    case LUA_TBOOLEAN: return carry_tag(c, lua_toboolean(L, idx) ? CT_TRUE : CT_FALSE);
    case LUA_TNUMBER: {
      if (lua_isinteger(L, idx)) {
        int64_t v = (int64_t)lua_tointeger(L, idx);
        return carry_tag(c, CT_INT) && carry_bytes(c, &v, 8);
      }
      double v = (double)lua_tonumber(L, idx);
      return carry_tag(c, CT_NUM) && carry_bytes(c, &v, 8);
    }
    case LUA_TSTRING: {
      size_t n = 0;
      const char* s = lua_tolstring(L, idx, &n);   // (a string already: no conversion)
      if (n > kCarryMaxBytes) return carry_fail(c, "it is over 1 MB");
      uint32_t n32 = (uint32_t)n;
      return carry_tag(c, CT_STR) && carry_bytes(c, &n32, 4) && carry_bytes(c, s, n32);
    }
    case LUA_TTABLE: {
      if (key) return carry_fail(c, "a table used as a key (keys are strings, numbers or booleans)");
      if (depth >= kCarryMaxDepth) return carry_fail(c, "tables nested more than 32 deep");
      const void* me = lua_topointer(L, idx);
      for (int i = 0; i < depth; i++)
        if (c.path[i] == me) return carry_fail(c, "a table that holds itself (a cycle)");
      c.path[depth] = me;
      if (!lua_checkstack(L, 3)) return carry_fail(c, "the Lua stack is full");
      if (!carry_tag(c, CT_TABLE)) return false;
      uint32_t at = c.n, count = 0;
      if (!carry_bytes(c, &count, 4)) return false;
      lua_pushnil(L);
      while (lua_next(L, idx)) {   // (raw: a metatable's __pairs is not used, and metatables are not copied)
        int top = lua_gettop(L);
        if (++c.entries > kCarryMaxEntries) {
          lua_pop(L, 2);
          return carry_fail(c, "it has more than 65,536 entries");
        }
        if (!carry_put(L, top - 1, c, depth + 1, true) || !carry_put(L, top, c, depth + 1, false)) {
          lua_pop(L, 2);
          return false;
        }
        count++;
        lua_pop(L, 1);
      }
      memcpy(c.p + at, &count, 4);
      return true;
    }
    default: return carry_fail(c, "a %s (only nil, booleans, numbers, strings and tables carry over)", lua_typename(L, t));
  }
}
// Pushes the value at *at of the blob onto the new state (inside its protected call: allocation errors raise there)
static void carry_push(lua_State* L, const uint8_t* b, uint32_t len, uint32_t* at) {
  luaL_checkstack(L, 4, "on_reload: old_state too deep");
  if (*at >= len) return lua_pushnil(L);
  CarryTag t = (CarryTag)b[(*at)++];
  switch (t) {
    case CT_FALSE: lua_pushboolean(L, 0); return;
    case CT_TRUE: lua_pushboolean(L, 1); return;
    case CT_INT: {
      int64_t v = 0;
      if (len - *at >= 8) memcpy(&v, b + *at, 8);
      *at += 8;
      lua_pushinteger(L, (lua_Integer)v);
      return;
    }
    case CT_NUM: {
      double v = 0;
      if (len - *at >= 8) memcpy(&v, b + *at, 8);
      *at += 8;
      lua_pushnumber(L, v);
      return;
    }
    case CT_STR: {
      uint32_t n = 0;
      if (len - *at >= 4) memcpy(&n, b + *at, 4);
      *at += 4;
      if (n > len - *at) n = len - *at;
      lua_pushlstring(L, (const char*)b + *at, n);
      *at += n;
      return;
    }
    case CT_TABLE: {
      uint32_t n = 0;
      if (len - *at >= 4) memcpy(&n, b + *at, 4);
      *at += 4;
      lua_createtable(L, 0, n < 1024 ? (int)n : 1024);
      for (uint32_t i = 0; i < n && *at < len; i++) {
        carry_push(L, b, len, at);
        carry_push(L, b, len, at);
        if (lua_isnil(L, -2)) lua_pop(L, 2);   // (never: a broken blob)
        else lua_rawset(L, -3);
      }
      return;
    }
    default: lua_pushnil(L); return;
  }
}
// The old state's on_unload (arg 1: the Carry): its error or stop is the Carry's, never the mod's (an inner pcall)
static int carry_unload_tramp(lua_State* L) {
  Carry* c = (Carry*)lua_touserdata(L, 1);
  lua_settop(L, 0);
  if (lua_getglobal(L, "on_unload") != LUA_TFUNCTION) {
    c->none = true;
    return 0;
  }
  if (lua_pcall(L, 0, 1, 0) != LUA_OK) {
    const char* m = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "an error object";
    snprintf(c->errbuf, sizeof c->errbuf, "it failed: %s", m);
    c->err = c->errbuf;
    return 0;
  }
  carry_put(L, lua_gettop(L), *c, 0, false);
  return 0;
}
// The new state's on_reload(old_state) (arg 1: the Carry), when it has one
static int carry_reload_tramp(lua_State* L) {
  const Carry* c = (const Carry*)lua_touserdata(L, 1);
  lua_settop(L, 0);
  if (lua_getglobal(L, "on_reload") != LUA_TFUNCTION) return 0;
  uint32_t at = 0;
  if (c && c->p && c->n && !c->err) carry_push(L, c->p, c->n, &at);
  else lua_pushnil(L);
  lua_call(L, 1, 0);
  return 0;
}
// Before anything goes (under the mod's lock, the mod still on): the old Lua scripts' on_unload into c
static void carry_unload(LoadedMod* lm, Carry& c) {
  c.none = true;
  if (!lm->lua || !lm->lua->L || lm->mod.off.load()) return;
  c.none = false;
  OwnerScope scope(-1, 0, false);   // (as the scripts' top level: no player's update)
  lua_pushcfunction(lm->lua->L, carry_unload_tramp);
  lua_pushlightuserdata(lm->lua->L, &c);
  EntryResult r = lm_call(lm->lua, 1, 0, kLoadBudget, kLoadCpuMs);
  if (r != ENTRY_OK && !c.err) carry_fail(c, "it was stopped: %s", stop_text(lm->lua->why));
  if (c.err) carry_free(c);
}
// After the new version's top level and hod_init (the mod on, loading): its on_reload; false: it failed (why)
static bool carry_reload(LoadedMod* lm, const Carry& c, char* why, size_t whyn) {
  if (!lm->lua || !lm->lua->L) return true;
  lm->lua->last_error[0] = 0;
  lua_pushcfunction(lm->lua->L, carry_reload_tramp);
  lua_pushlightuserdata(lm->lua->L, (void*)&c);
  if (lm_call(lm->lua, 1, 0, kLoadBudget, kLoadCpuMs) == ENTRY_OK) return true;
  snprintf(why, whyn, "on_reload failed: %s", lm->lua->last_error[0] ? lm->lua->last_error : "stopped");
  return false;
}

// The pre-check's throwaway state: zeroed blocks (its extra space reads as no mod: lm_charge does nothing there)
static void* precheck_alloc(void*, void* p, size_t, size_t nsize) {
  if (!nsize) {
    free(p);
    return nullptr;
  }
  return p ? realloc(p, nsize) : calloc(1, nsize);
}

// --- the pre-check (spec v0.70): the new files compile and parse, before anything of the running version goes ------
static bool reload_precheck(LoadedMod* lm, const wchar_t* dir, const Manifest& man, char* why, size_t whyn) {
  wchar_t path[1300];
  uint8_t* buf = nullptr;
  size_t len = 0;
  for (int i = 0; i < man.ndata; i++) {
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.json", dir, man.data[i].s) < 0)
      return snprintf(why, whyn, "the mod's folder path is too long"), false;
    ReadResult rr = read_file(path, kDataMaxBytes, &buf, &len);
    if (rr != READ_OK) return snprintf(why, whyn, "%s.json %s", man.data[i].s, read_text(rr)), false;
    DataSet* t = data_new(&lm->mod);
    char w[120];
    snprintf(w, sizeof w, "no memory");
    bool ok = t && data_add(t, man.data[i].s, buf, len, w, sizeof w);
    data_free(t);
    free(buf);
    if (!ok) return snprintf(why, whyn, "%s.json: %s", man.data[i].s, w), false;
  }
  lua_State* T = nullptr;
  for (int i = 0; i < man.n; i++) {
    if (man.s[i].kind != SK_LUA && man.s[i].kind != SK_WASM) continue;
    bool lua = man.s[i].kind == SK_LUA;
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, lua ? L"%s\\%S.lua" : L"%s\\%S.wasm", dir, man.s[i].id) < 0) {
      if (T) lua_close(T);
      return snprintf(why, whyn, "the mod's folder path is too long"), false;
    }
    ReadResult rr = read_file(path, lua ? kLuaMaxBytes : kWasmMaxBytes, &buf, &len);
    if (rr != READ_OK) {
      if (T) lua_close(T);
      return snprintf(why, whyn, "%s.%s %s", man.s[i].id, lua ? "lua" : "wasm", read_text(rr)), false;
    }
    bool ok = true;
    if (lua) {   // (compiled, not run, in a throwaway state with the C heap: the mod's own state is not touched)
      if (!T && (T = lua_newstate(precheck_alloc, nullptr)) != nullptr) *(void**)lua_getextraspace(T) = nullptr;
      if (!T) {
        free(buf);
        return snprintf(why, whyn, "no memory to check the scripts"), false;
      }
      char name[64];
      snprintf(name, sizeof name, "=%s", man.s[i].id);   // (the chunk name lm_require gives: the same error text)
      if (luaL_loadbufferx(T, (const char*)buf, len, name, "t") != LUA_OK) {
        const char* m = lua_type(T, -1) == LUA_TSTRING ? lua_tostring(T, -1) : "it does not compile";
        snprintf(why, whyn, "%s.lua does not compile: %s", man.s[i].id, m);
        ok = false;
      }
      lua_settop(T, 0);
    } else {   // (the pre-validator and wasm3's parse: no runtime, nothing linked or run)
      char pre[96];
      if (!wasm_precheck(buf, (uint32_t)len, pre, sizeof pre)) {
        snprintf(why, whyn, "%s.wasm: %s", man.s[i].id, pre);
        ok = false;
      } else if (IM3Environment env = m3_NewEnvironment()) {
        IM3Module mod = nullptr;
        M3Result r = m3_ParseModule(env, &mod, buf, (uint32_t)len);
        if (r) {
          snprintf(why, whyn, "%s.wasm: %s", man.s[i].id, r);
          ok = false;
        }
        if (mod) m3_FreeModule(mod);
        m3_FreeEnvironment(env);
      }
    }
    free(buf);
    if (!ok) {
      if (T) lua_close(T);
      return false;
    }
  }
  if (T) lua_close(T);
  return true;
}

// What a version's load makes starts empty (under the lock, the old or failed runtimes already closed in place)
static void reload_clear(LoadedMod* lm) {
  Mod& md = lm->mod;
  shared_free(md.shared, md);
  data_free(md.data);
  md.data = nullptr;
  bins_free(md.bins);
  md.bins = nullptr;
  md.nhandlers = 0;
  md.nbanks = 0;
  md.rec_args_said = false;
  md.logged = 0, md.log_capped = false;   // (fresh log caps for the new scripts and the engine's lines about them:
  md.engine_logged = 0, md.engine_capped = false, md.must_logged = 0;   //  the reload answers must reach the Mod Loader)
  md.limits_said.store(0);
  md.draw_owner = -1;
  memset(md.dd_frame, 0, sizeof md.dd_frame);
  memset(md.dd_n, 0, sizeof md.dd_n);
  md.nwatch = 0;
  memset(md.watch, 0, sizeof md.watch);
  dstats_reset(md.dstats);   // (hod.debug.stats / measure: the new scripts' own counts)
  lm->nwasm = 0;   // (its slots keep the closed modules until the load puts new ones there)
}

// One start of a version (the folder's, or the last good copy's when lm->src_from is set), under the lock, the mod off:
// its runtimes, data, on_reload and the checks. Its store changes are one transaction, kept only when it starts.
static bool reload_attempt(LoadedMod* lm, const wchar_t* dir, const Manifest& man, const Carry& carry,
                           const WantSnap& before, bool body_before, char* why, size_t whyn) {
  Mod& md = lm->mod;
  reload_clear(lm);
  OwnerScope scope(-1, 0, false);   // (the scripts' top level and hod_init: no player's update)
  why[0] = 0;
  md.loading = true;
  md.reloading = true;
  store_tx_begin(md);
  md.off.store(false);   // (as at the start: the scripts' top level and hod_init run only for a mod that is on; hooks
                         //  wait for the lock, held until the load ends)
  bool ok = load_runtimes(lm, dir, man, why, whyn) && !md.off.load();
  if (ok && !carry_reload(lm, carry, why, whyn)) ok = false;
  if (ok && md.off.load()) ok = false;
  if (!ok && md.off.load() && !why[0]) snprintf(why, whyn, "turned off while loading");
  md.off.store(true);
  WantSnap after = wants_snap();
  if (const char* hook = wants_new(before, after, md, body_before)) {
    snprintf(why, whyn, "it now uses %s, whose game hooks are installed only at a start: a new start", hook);
    ok = false;
  }
  int nwasm_man = 0;
  for (int i = 0; i < man.n; i++) nwasm_man += man.s[i].kind == SK_WASM;
  if (ok && lm->nwasm != nwasm_man) {   // (the same manifest loads the same modules: never, but the slots must hold)
    snprintf(why, whyn, "its WebAssembly modules did not all load");
    ok = false;
  }
  store_tx_end(md, ok);   // (after every check: a version refused here keeps none of its store writes)
  md.reloading = false;
  md.loading = false;
  return ok;
}
// A start that failed: what it made goes, its runtimes close in place (every slot keeps a struct: hooks that checked
// the slot before taking the lock find a module with no handlers, never a null)
static void reload_undo_attempt(LoadedMod* lm, int old_nwasm, int nsprites_before) {
  Mod& md = lm->mod;
  reload_takeback(md);
  md.nsprites = nsprites_before;   // (sprite ids the failed load asked for: not the mod's)
  shared_free(md.shared, md);
  lm_hollow(lm->lua);   // (lm_new failed: the old closed state is there; closing it again does nothing)
  for (int w = 0; w < lm->nwasm; w++) wm_hollow(lm->wasm[w]);   // (a failed wm_load left the old closed one)
  for (int w = 0; uint8_t** b = lm->wasm_bytes.get((size_t)w); w++) {   // (every slot made: those past the new count
    free(*b);                                                           //  still hold the old closed modules)
    *b = nullptr;
  }
  if (lm->nwasm < old_nwasm) lm->nwasm = old_nwasm;
}

// The runtime structs one reload saw: those no slot holds at its end go to the graves (each once)
struct SeenRuntime {
  void* p;
  bool wasm;
};
struct ReloadSeen {   // (seen_bury frees the list)
  Grow<SeenRuntime, INT32_MAX> r;
};
static void seen_add(ReloadSeen& s, void* p, bool wasm) {
  if (!p) return;
  for (const SeenRuntime& x : s.r)
    if (x.p == p) return;
  if (SeenRuntime* x = s.r.add()) *x = {p, wasm};   // (no memory for the note: the small struct stays, never freed)
}
static void seen_slots(ReloadSeen& s, LoadedMod* lm) {
  seen_add(s, lm->lua, false);
  for (int w = 0; WasmMod** m = lm->wasm.get((size_t)w); w++) seen_add(s, *m, true);
}
static void seen_bury(ReloadSeen& s, LoadedMod* lm) {
  for (const SeenRuntime& x : s.r) {
    bool held = x.p == lm->lua;
    for (int w = 0; !held; w++) {
      WasmMod** m = lm->wasm.get((size_t)w);
      if (!m) break;
      held = x.p == *m;
    }
    if (!held) grave_add(x.p, x.wasm);
  }
  s.r.release();
}

// One reload of lm (now: the "now" kind, inside a stage). why: the refusal or the failure
static ReloadResult reload_mod(LoadedMod* lm, bool now, int engine_api, char* why, size_t whyn) {
  Mod& md = lm->mod;
  if (g_net_role.load(std::memory_order_relaxed) != 0)
    return snprintf(why, whyn, "not while playing online"), RL_REFUSED;
  if (!md.debug) return snprintf(why, whyn, "only for a mod in debug mode (its Debug option, then a new start)"), RL_REFUSED;
#ifdef HOD_FORK_HOST
  if (lm->level_chapter != -1)   // (bh_levelscript.h: it loads from its folder at every start of its chapter)
    return snprintf(why, whyn, "a level script loads its folder's version at the next start of its chapter"), RL_REFUSED;
#endif
  if (!lm->declared || !lm->manifest)
    return snprintf(why, whyn, "it did not get past its declarations at the start (see its first lines): a new start"),
           RL_REFUSED;
  if (md.nchars)
    return snprintf(why, whyn, "a mod with host characters reloads only with a new start (their states, motions and "
                               "commands are set up once)"), RL_REFUSED;
  if (!g_feature_dir[0]) return snprintf(why, whyn, "HOD_FEATURE_DATA not given"), RL_REFUSED;
  wchar_t dir[1300], path[1300];
  if (_snwprintf_s(dir, _countof(dir), _TRUNCATE, L"%s\\behaviour\\%S", g_feature_dir, md.id) < 0 ||
      _snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\behaviour.txt", dir) < 0)
    return snprintf(why, whyn, "the mod's folder path is too long"), RL_REFUSED;
  uint8_t* buf = nullptr;
  size_t len = 0;
  ReadResult rr = read_file(path, kManifestMaxBytes, &buf, &len);
  if (rr != READ_OK) return snprintf(why, whyn, "behaviour.txt %s", read_text(rr)), RL_REFUSED;
  if (len != lm->manifest_len || memcmp(buf, lm->manifest, len)) {
    const char* what = manifest_change(lm->manifest, lm->manifest_len, (const char*)buf, len, engine_api);
    free(buf);
    return snprintf(why, whyn, "behaviour.txt changed (%s): that needs a new start", what), RL_REFUSED;
  }
  std::unique_ptr<Manifest, void (*)(void*)> man_p((Manifest*)calloc(1, sizeof(Manifest)), &manifest_delete);
  bool parsed = man_p && manifest_parse((const char*)buf, len, engine_api, man_p.get(), why, whyn);
  free(buf);
  if (!parsed) {
    if (!man_p) snprintf(why, whyn, "no memory for the manifest");
    return RL_REFUSED;
  }
  if (man_p->npure) return snprintf(why, whyn, "its pure functions are baked once per start: a new start"), RL_REFUSED;
  if (lm->motions_dropped)
    return snprintf(why, whyn, "its base-module motions were dropped when it failed at the start: a new start"),
           RL_REFUSED;
  if (now && man_p->nmotions) {
    snprintf(why, whyn, "not now: it changes base-module motions (made when a player is created)");
    return RL_NOT_NOW;
  }
  if (ts()->held_mod) return RL_BUSY;   // (inside another mod's entry: never here, but never wait for a lock there)
  if (!reload_precheck(lm, dir, *man_p, why, whyn)) return RL_REFUSED;   // (nothing touched: the old version runs)
  if (!reload_lock(md, !now)) return RL_BUSY;
  // --- under the mod's lock: no entry of it runs ---
  Carry carry = {};
  md.reloading = true;   // (a stop in on_unload is the reload's, not the start's)
  carry_unload(lm, carry);   // (the old scripts' state, while they are still on)
  md.reloading = false;
  if (carry.err)
    mod_log(md, "reload %u: on_unload: %s: old_state is nil", lm->reload_seq, carry.err);
  md.off.store(true);   // (lock-free readers answer as withdrawn from here)
  md.undone = true;     // (ev_undo stays away: reload_takeback is the undo, and more)
  reload_takeback(md);
  WantSnap before = wants_snap();
  bool body_before = md.rules.wants_body;
  int nsprites_before = md.nsprites;
  ReloadSeen seen = {};
  seen_slots(seen, lm);
  int old_nwasm = lm->nwasm;
  lm_hollow(lm->lua);   // (the struct stays in lm->lua until the new one replaces it: never a null there)
  for (int w = 0; w < old_nwasm; w++) {
    wm_hollow(lm->wasm[w]);
    free(lm->wasm_bytes[w]);
    lm->wasm_bytes[w] = nullptr;
  }
  bool ok = reload_attempt(lm, dir, *man_p, carry, before, body_before, why, whyn);
  bool rolled = false;
  if (!ok) {
    seen_slots(seen, lm);
    reload_undo_attempt(lm, old_nwasm, nsprites_before);
    if (lm->src_good) {   // (the last good version again, from memory, with the same carried state)
      char why2[160];
      lm->src_from = lm->src_good;
      rolled = reload_attempt(lm, dir, *man_p, carry, before, body_before, why2, sizeof why2);
      lm->src_from = nullptr;
      if (!rolled) {
        seen_slots(seen, lm);
        reload_undo_attempt(lm, old_nwasm, nsprites_before);
        size_t k = strlen(why);
        if (k + 8 < whyn) snprintf(why + k, whyn - k, "; the last good version failed too: %s", why2);
      }
    }
  }
  heard_publish(lm);   // (before it is on: the events of the version that runs now, none after a failure)
  src_commit(lm, ok);   // (the folder's version that started is the last good one now; a rollback's load made none)
  if (ok || rolled) {
    if (md.store) {   // (the store stays in memory, v0.20 H; the new scripts get store("loaded") again)
      AcquireSRWLockExclusive(&md.store->lk);
      if (md.store->loaded) md.store->deliver = true;
      bool d = md.store->deliver;
      ReleaseSRWLockExclusive(&md.store->lk);
      if (d) InterlockedExchange(&g_store.pending, 1);
    }
    md.undone = false;
    if (ok) lm->reloads++;
    md.off.store(false);   // (on last: hooks see the new runtimes whole)
  }
  modlock_release(md.lock);
  seen_bury(seen, lm);
  carry_free(carry);
  return ok ? RL_DONE : rolled ? RL_ROLLED : RL_FAILED;
}

// Reads reload.txt when it changed: new requests become the mods' reload_want
static void reload_read() {
  if (g_reload_on < 0) {
    g_reload_on = 0;
    for (int i = 0; i < g_nmods; i++) g_reload_on |= g_mods[i]->mod.debug ? 1 : 0;
  }
  if (!g_reload_on || !g_feature_dir[0]) return;
  wchar_t path[1300];
  if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\behaviour\\reload.txt", g_feature_dir) < 0) return;
  WIN32_FILE_ATTRIBUTE_DATA fa;
  DWORD err = GetLastError();
  BOOL have = GetFileAttributesExW(path, GetFileExInfoStandard, &fa);
  SetLastError(err);
  if (!have || (fa.ftLastWriteTime.dwLowDateTime == g_reload_seen.dwLowDateTime &&
                fa.ftLastWriteTime.dwHighDateTime == g_reload_seen.dwHighDateTime && fa.nFileSizeLow == g_reload_size))
    return;   // (no new import: the times compared as they are)
  uint8_t* buf = nullptr;
  size_t len = 0;
  ReadResult rr = read_file(path, kReloadFileMax, &buf, &len);
  SetLastError(err);
  if (rr != READ_OK) return;   // (being replaced: read again at the next look)
  g_reload_seen = fa.ftLastWriteTime, g_reload_size = fa.nFileSizeLow;
  for (size_t p = 0; p < len;) {
    size_t e = p;
    while (e < len && buf[e] != '\n') e++;
    char line[128];
    size_t n = e - p < sizeof line - 1 ? e - p : sizeof line - 1;
    memcpy(line, buf + p, n);
    line[n] = 0;
    p = e + 1;
    char id[48], mode[8];
    unsigned long seq = 0;
    if (sscanf(line, "%47s %lu %7s", id, &seq, mode) != 3 || !seq) continue;
    for (int i = 0; i < g_nmods; i++) {
      LoadedMod* lm = g_mods[i];
      if (strcmp(lm->mod.id, id) || lm->reload_seq == (uint32_t)seq) continue;
      lm->reload_seq = (uint32_t)seq;
      lm->reload_want = !strcmp(mode, "now") ? RW_NOW : RW_STAGE;
    }
  }
  free(buf);
}

// The outcome on the engine's stop-overlay line for 5 s (debug mode: bh_debugdraw.h dd_stop_note), under the mod's
// lock when it is free now (else only the log line)
static void reload_note(Mod& md, const char* fmt, ...) {
  if (modlock_acquire(md.lock, &md, WAIT_TRY) != LOCK_OK) return;
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(md.stop_note, sizeof md.stop_note, fmt, ap);
  va_end(ap);
  md.stop_note_until = now_ms() + 5000;
  md.stop_note_frame = 0xFFFFFFFFu;
  modlock_release(md.lock);
}

static void reload_run(LoadedMod* lm, bool now) {
  char why[400];
  why[0] = 0;
  unsigned seq = lm->reload_seq;
  ReloadResult r = reload_mod(lm, now, g_load_api, why, sizeof why);
  Mod& md = lm->mod;
  switch (r) {
    case RL_BUSY:
      if (!now) {   // (a stage start: its lock was busy for 100 ms; the next stage start tries again)
        mod_log(lm->mod, "reload %u: its lock was busy: tried again at the next stage start", seq);
        lm->reload_want = RW_STAGE;
      }
      return;   // ("now": the next global frame)
    case RL_NOT_NOW:
      mod_log(lm->mod, "reload %u: %s; it reloads at the next stage start", seq, why);
      lm->reload_want = RW_STAGE;
      return;
    case RL_REFUSED:
      mod_log(lm->mod, "reload %u: refused: %s (the running scripts stay)", seq, why);
      reload_note(md, "%s: reload %u refused: %s", md.id, seq, why);
      break;
    case RL_ROLLED:
      mod_log(lm->mod, "reload %u: failed: %s: the last good version runs again", seq, why);
      reload_note(md, "%s: reload %u failed, old version runs: %s", md.id, seq, why);
      break;
    case RL_FAILED:
      mod_log(lm->mod, "reload %u: failed: %s: the mod is off until it reloads again or a new start", seq, why);
      break;
    case RL_DONE: {
      int nd = lm->mod.data ? lm->mod.data->nfiles : 0;
      mod_log(lm->mod, "reload %u: done %s (Lua %s, %d WebAssembly, %d data; reload %u of this start)", seq,
              now ? "now" : "at the stage start", lm->lua ? "yes" : "no", lm->nwasm, nd, lm->reloads);
      reload_note(md, "%s: reload %u done", md.id, seq);
      break;
    }
  }
  lm->reload_want = RW_NONE;
}

// stage start (the stage task's thread, before the store event and stage_start's handlers)
static void reload_stage_start() {
  graves_sweep();
  AcquireSRWLockExclusive(&g_reload_lk);
  reload_read();
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i]->reload_want != RW_NONE) reload_run(g_mods[i], false);
  ReleaseSRWLockExclusive(&g_reload_lk);
}
// the global frame (under g_global_lk, no mod lock held): "now" requests, a look at the file every 30 frames
static void reload_frame() {
  if (g_reload_on == 0 || !TryAcquireSRWLockExclusive(&g_reload_lk)) return;   // (a stage start's reloads: next frame)
  if (++g_reload_frames % kReloadPollFrames == 0) {
    graves_sweep();
    reload_read();
  }
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i]->reload_want == RW_NOW) reload_run(g_mods[i], true);
  ReleaseSRWLockExclusive(&g_reload_lk);
}
// (the tests' reset)
static void reload_reset() {
  graves_sweep(true);
  g_reload_frames = 0;
  g_reload_seen = {};
  g_reload_size = 0;
  g_reload_on = -1;
}

}  // namespace bh
