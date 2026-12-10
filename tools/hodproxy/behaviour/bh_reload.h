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
// item_use / pickup, body_override / draw_body, a hod.sprite path the start did not have) fails: the mod stays off
// until a new start.
// A reload that fails (a script error, hod_init failing) leaves the mod off, like a failed load; a later request may
// reload it again. Every outcome is one engine line "<mod>: reload <n>: ...", which the Mod Loader shows.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>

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
  bool strikes, guard, targets, boxes, colview, body_art, history, wclip, items, self_hurt, body, menupal, hurtbox;
};
static WantSnap wants_snap() {
  return {g_wants_strikes.load(), g_wants_guard.load(), g_wants_targets.load(), g_wants_boxes.load(),
          g_wants_colview.load(), g_wants_body_art.load(), g_wants_history.load(), g_wants_wclip.load(),
          g_wants_items.load(),   g_wants_self_hurt.load(), ev_draw_body_wanted(), g_wants_menupal.load(),
          g_wants_hurtbox.load()};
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
  flag(a.strikes, b.strikes, g_wants_strikes, "hod.strike");
  flag(a.guard, b.guard, g_wants_guard, "hod.guard_box");
  flag(a.targets, b.targets, g_wants_targets, "hod.nearest_enemy");
  flag(a.boxes, b.boxes, g_wants_boxes, "hod.enemy_boxes");
  flag(a.colview, b.colview, g_wants_colview, "hod.debug.collision_boxes");
  flag(a.body_art, b.body_art, g_wants_body_art, "hod.body_sprite");
  flag(a.history, b.history, g_wants_history, "hod.body_history");
  flag(a.wclip, b.wclip, g_wants_wclip, "hod.weapon_clip");
  flag(a.items, b.items, g_wants_items, "the item_use / pickup events");
  flag(a.menupal, b.menupal, g_wants_menupal, "hod.menu_palette");
  flag(a.self_hurt, b.self_hurt, g_wants_self_hurt, "hod.hurt_self");
  flag(a.hurtbox, b.hurtbox, g_wants_hurtbox, "hod.hurtbox");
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
  std::unique_ptr<Manifest, void (*)(void*)> ma((Manifest*)calloc(1, sizeof(Manifest)), &free),
      mb((Manifest*)calloc(1, sizeof(Manifest)), &free);
  char why[160];
  if (!ma || !mb) return "behaviour.txt";
  if (!manifest_parse(a, an, api, ma.get(), why, sizeof why) || !manifest_parse(b, bn, api, mb.get(), why, sizeof why))
    return "behaviour.txt (it no longer reads)";
  const Manifest &x = *ma, &y = *mb;
#define BH_SAME(n, arr) (x.n == y.n && !memcmp(x.arr, y.arr, sizeof x.arr[0] * (size_t)x.n))
  if (!BH_SAME(n, s)) return "its scripts";
  if (!BH_SAME(ndata, data)) return "its data files";
  if (!BH_SAME(nbin, bin)) return "its binary files";
  if (!BH_SAME(nrows, rows)) return "its added rows";
  if (!BH_SAME(nitems, items)) return "its item rows";
  if (!BH_SAME(nenemies, enemies)) return "its enemies and shots";
  if (!BH_SAME(nchars, chars)) return "its host characters";
  if (!BH_SAME(npure, pure)) return "its pure functions";
  if (!BH_SAME(nmotions, motions)) return "its base-module motions";
#undef BH_SAME
  if (strcmp(x.uuid, y.uuid) || x.nfrom != y.nfrom || memcmp(x.from, y.from, sizeof x.from) ||
      x.debug_store != y.debug_store || x.mod_version != y.mod_version)
    return "its store lines (uuid, store_from, debug_store, mod_version)";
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

enum ReloadResult { RL_DONE, RL_REFUSED, RL_FAILED, RL_BUSY, RL_NOT_NOW };

// What the mod's scripts made that lives outside its runtimes goes (under its lock): the fail-closed undo's part (rules
// and claims but its added rows, queued work, timers, handles, draws) and its menu rows, weapon clips, anchors, input
// masks and solid cells
static void reload_takeback(Mod& md) {
  ev_draws_clear(md);
  rules_undo(md.rules);
  defer_clear(md, md.defer);
  timers_init(md.timers);   // (their Lua references go with the state)
  sound_stops_queue(md);   // (its live cues: stopped at the next player update, bh_sound.h)
  handle_release_mod(g_handles, md.index, now_ms(), [](const HandleSlot&, uint64_t) {});
  menu_text_drop(&md);
  menu_items_drop(&md);
  wclip_clear(0, &md);
  anchor_clear(0, &md);
  hurtbox_clear(0, &md);
  isup_clear(0, &md);
  solid_clear(&md);
}

// One reload of lm (now: the "now" kind, inside a stage). why: the refusal or the failure
static ReloadResult reload_mod(LoadedMod* lm, bool now, int engine_api, char* why, size_t whyn) {
  Mod& md = lm->mod;
  if (g_net_role.load(std::memory_order_relaxed) != 0)
    return snprintf(why, whyn, "not while playing online"), RL_REFUSED;
  if (!md.debug) return snprintf(why, whyn, "only for a mod in debug mode (its Debug option, then a new start)"), RL_REFUSED;
  if (!lm->declared || !lm->manifest)
    return snprintf(why, whyn, "it did not get past its declarations at the start (see its first lines): a new start"),
           RL_REFUSED;
  if (md.nchars)
    return snprintf(why, whyn, "a mod with host characters reloads only with a new start (their states, motions and "
                               "commands are set up once)"), RL_REFUSED;
  if (!g_feature_dir[0]) return snprintf(why, whyn, "HOD_FEATURE_DATA not given"), RL_REFUSED;
  wchar_t dir[MAX_PATH + 64], path[MAX_PATH + 96];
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
  std::unique_ptr<Manifest, void (*)(void*)> man_p((Manifest*)calloc(1, sizeof(Manifest)), &free);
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
  if (!reload_lock(md, !now)) return RL_BUSY;
  // --- under the mod's lock: no entry of it runs ---
  md.off.store(true);   // (lock-free readers answer as withdrawn from here)
  md.undone = true;     // (ev_undo stays away: reload_takeback is the undo, and more)
  reload_takeback(md);
  WantSnap before = wants_snap();
  bool body_before = md.rules.wants_body;
  int nsprites_before = md.nsprites;
  LuaMod* old_lua = lm->lua;
  WasmMod* old_wasm[kMaxScripts] = {};
  int old_nwasm = lm->nwasm;
  lm_hollow(old_lua);   // (the struct stays in lm->lua until the new one replaces it: never a null there)
  for (int w = 0; w < old_nwasm; w++) {
    old_wasm[w] = lm->wasm[w];
    wm_hollow(old_wasm[w]);
    free(lm->wasm_bytes[w]);
    lm->wasm_bytes[w] = nullptr;
  }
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
  OwnerScope scope(-1, 0, false);   // (the scripts' top level and hod_init: no player's update)
  md.loading = true;
  md.off.store(false);   // (as at the start: the scripts' top level and hod_init run only for a mod that is on; hooks
                         //  wait for the lock, held until the load ends)
  bool ok = load_runtimes(lm, dir, *man_p, why, whyn) && !md.off.load();
  if (!ok && md.off.load() && !why[0]) snprintf(why, whyn, "turned off while loading");
  md.off.store(true);
  md.loading = false;
  WantSnap after = wants_snap();
  if (const char* hook = wants_new(before, after, md, body_before)) {
    snprintf(why, whyn, "it now uses %s, whose game hooks are installed only at a start: a new start", hook);
    ok = false;
  }
  int nwasm_man = 0;
  for (int i = 0; i < man_p->n; i++) nwasm_man += man_p->s[i].kind == SK_WASM;
  if (ok && lm->nwasm != nwasm_man) {   // (the same manifest loads the same modules: never, but the slots must hold)
    snprintf(why, whyn, "its WebAssembly modules did not all load");
    ok = false;
  }
  if (ok) {
    if (md.store) {   // (the store stays in memory, v0.20 H; the new scripts get store("loaded") again)
      AcquireSRWLockExclusive(&md.store->lk);
      if (md.store->loaded) md.store->deliver = true;
      bool d = md.store->deliver;
      ReleaseSRWLockExclusive(&md.store->lk);
      if (d) InterlockedExchange(&g_store.pending, 1);
    }
    md.undone = false;
    lm->reloads++;
  } else {
    reload_takeback(md);   // (what the failed load made goes too)
    md.nsprites = nsprites_before;   // (sprite ids the failed load asked for: not the mod's)
    shared_free(md.shared, md);
    // (the new runtimes close in place too; every slot the start had keeps a struct: hooks that checked the slot
    // before taking the lock find a module with no handlers, never a null)
    if (lm->lua != old_lua) lm_hollow(lm->lua);   // (lm_new failed: load_runtimes left the old closed state there)
    for (int w = 0; w < lm->nwasm; w++) wm_hollow(lm->wasm[w]);   // (a failed wm_load left the old closed one)
    for (int w = 0; w < kMaxScripts; w++) {   // (slots past the new count still hold the old closed modules)
      free(lm->wasm_bytes[w]);
      lm->wasm_bytes[w] = nullptr;
    }
    if (lm->nwasm < old_nwasm) lm->nwasm = old_nwasm;
  }
  if (ok) md.off.store(false);   // (on last: hooks see the new runtimes whole)
  modlock_release(md.lock);
  if (old_lua != lm->lua) grave_add(old_lua, false);
  for (int w = 0; w < old_nwasm; w++)
    if (old_wasm[w] && old_wasm[w] != lm->wasm[w]) grave_add(old_wasm[w], true);
  return ok ? RL_DONE : RL_FAILED;
}

// Reads reload.txt when it changed: new requests become the mods' reload_want
static void reload_read() {
  if (g_reload_on < 0) {
    g_reload_on = 0;
    for (int i = 0; i < g_nmods; i++) g_reload_on |= g_mods[i]->mod.debug ? 1 : 0;
  }
  if (!g_reload_on || !g_feature_dir[0]) return;
  wchar_t path[MAX_PATH + 32];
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

static void reload_run(LoadedMod* lm, bool now) {
  char why[200];
  why[0] = 0;
  unsigned seq = lm->reload_seq;
  ReloadResult r = reload_mod(lm, now, g_load_api, why, sizeof why);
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
      break;
    case RL_FAILED:
      mod_log(lm->mod, "reload %u: failed: %s: the mod is off until it reloads again or a new start", seq, why);
      break;
    case RL_DONE: {
      int nd = lm->mod.data ? lm->mod.data->nfiles : 0;
      mod_log(lm->mod, "reload %u: done %s (Lua %s, %d WebAssembly, %d data; reload %u of this start)", seq,
              now ? "now" : "at the stage start", lm->lua ? "yes" : "no", lm->nwasm, nd, lm->reloads);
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
