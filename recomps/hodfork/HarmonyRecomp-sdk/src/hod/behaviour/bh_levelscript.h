// OpenHoD: level scripts (HoD Map Editor docs/research/OPENHOD_LEVEL_SCRIPTS.md; row T-recomp-fork-level-scripts).
//
// A level made in the Level Editor may carry its own Lua/WASM script. The Mod Loader turns it into a behaviour mod of
// this start whose behaviour.txt has a `chapter <n>` line (n: the number the level's chapter got this start). Such a
// mod is a level script:
//   - at the start it loads like every mod (its declarations, its game hooks and sprites are made then, as for a
//     reload), then sleeps at once: its runtimes close, it is off for every hook (Mod::off), its store stays in memory;
//   - at the start of a stage of chapter n (bh_stagestart.h, before stage_start's handlers) it loads again
//     from its folder, fresh: new Lua state and WASM modules, top level and hod_init with the load budgets, then
//     on_reload(nil) if it has one (bh_reload.h reload_attempt), and its stage_start handlers run;
//   - at that stage's end (after stage_end's handlers) what it made goes (bh_reload.h reload_takeback) and it sleeps.
// So nothing of it runs outside its chapter, and every stage of the chapter starts from a clean state (hod.store keeps
// what must last). A level script may have only script, data, bin, debug and store lines (bh_loader.h manifest_parse).
// Online both machines run the same steps at the same stage edges (the Mod Loader gives both the same level scripts).
// The Mod Loader's Reload of a level script is refused: the next start of its chapter loads the folder's version.
//
// The running chapter comes from bh_host.cpp (levelrules lr_mem.h StageChapter: the stage list's running entry) when
// sub_82593438 has written it, in the stage task's state 2: not at the task's enter, where the manager still has -1 or
// the stage before's (bh_stagestart.h).
//
// Included at the end of bh_events.h (after bh_reload.h), only with HOD_FORK_HOST.
#pragma once

namespace bh {

static const int32_t kLevelDead = -2;   // level_chapter of a level script that failed at the start: never wakes
static std::atomic<int32_t> g_level_stage_chapter{-1};   // the running stage's chapter (-1: none)
static bool g_level_any;                                  // some level script loaded at the start

// The runtimes close in place, as reload_mod does before a new version (lock held by the caller, the mod on)
static void level_close(LoadedMod* lm) {
  Mod& md = lm->mod;
  // (a draw_body handler lives in the event masks that the hollowing clears: the wish is kept in rules.wants_body, so
  //  ev_draw_body_wanted still answers yes while it sleeps (the draw hooks are installed at boot) and a wake's
  //  wants_snap before/after agree; ev_draw_body still runs only registered handlers)
  bool body = (lm->lua && (lm->lua->event_mask & (1ull << EV_DRAW_BODY))) || ev_wasm_has(lm, EV_DRAW_BODY) ||
              md.rules.wants_body;
  md.asleep.store(true);   // (before off: its store is loaded and started new with the others')
  md.off.store(true);   // (lock-free readers answer as withdrawn from here)
  md.undone = true;     // (ev_undo stays away: reload_takeback is the undo)
  reload_takeback(md);
  md.rules.wants_body = body;
  ReloadSeen seen = {};
  seen_slots(seen, lm);
  lm_hollow(lm->lua);   // (the struct stays in lm->lua until a wake replaces it: never a null there)
  for (int w = 0; w < lm->nwasm; w++) {
    wm_hollow(lm->wasm[w]);
    free(lm->wasm_bytes[w]);
    lm->wasm_bytes[w] = nullptr;
  }
  seen_bury(seen, lm);   // (every struct is still held by its slot: buried at the wake that replaces it)
  lm->level_awake = false;
  heard_publish(lm);   // (bh_loader.h: it hears nothing while it sleeps)
}

static void level_sleep(LoadedMod* lm, const char* when) {
  Mod& md = lm->mod;
  if (!lm->level_awake) return;
  if (!reload_lock(md, true)) {   // (100 ms: a handler of it still running; it stays on until the next stage edge)
    mod_log(md, "level script: its lock was busy %s: it sleeps at the next stage edge", when);
    return;
  }
  level_close(lm);
  modlock_release(md.lock);
}

// Loads lm again from its folder (a stage of its chapter starts). False: it stays asleep (logged)
static bool level_wake(LoadedMod* lm) {
  Mod& md = lm->mod;
  if (lm->level_awake || lm->level_chapter < 0 || !lm->declared || !lm->manifest) return false;
  char why[400];
  why[0] = 0;
  wchar_t dir[1300];
  if (!g_feature_dir[0] ||
      _snwprintf_s(dir, _countof(dir), _TRUNCATE, L"%s\\behaviour\\%S", g_feature_dir, md.id) < 0) {
    mod_log(md, "level script: no folder (HOD_FEATURE_DATA): it does not run");
    return false;
  }
  std::unique_ptr<Manifest, void (*)(void*)> man_p((Manifest*)calloc(1, sizeof(Manifest)), &manifest_delete);
  if (!man_p || !manifest_parse(lm->manifest, lm->manifest_len, g_load_api, man_p.get(), why, sizeof why)) {
    mod_log(md, "level script: its manifest: %s", man_p ? why : "no memory");
    return false;
  }
  if (ts()->held_mod) return false;   // (inside another mod's entry: never at a stage edge, but never wait there)
  if (!reload_lock(md, true)) {
    mod_log(md, "level script: its lock was busy: it does not run in this stage");
    return false;
  }
  WantSnap before = wants_snap();
  bool body_before = md.rules.wants_body;
  int nsprites_before = md.nsprites;
  int old_nwasm = lm->nwasm;
  ReloadSeen seen = {};
  seen_slots(seen, lm);
  Carry carry = {};   // (nothing carried: on_reload gets nil; hod.store is what lasts between stages)
  carry.none = true;
  bool ok = reload_attempt(lm, dir, *man_p, carry, before, body_before, why, sizeof why);
  if (!ok) {
    seen_slots(seen, lm);
    reload_undo_attempt(lm, old_nwasm, nsprites_before);
  }
  heard_publish(lm);   // (before it is on)
  src_commit(lm, ok);
  if (ok) {
    if (md.store) {   // (the store stayed in memory: the fresh scripts get store("loaded") again, as after a reload)
      AcquireSRWLockExclusive(&md.store->lk);
      if (md.store->loaded) md.store->deliver = true;
      bool d = md.store->deliver;
      ReleaseSRWLockExclusive(&md.store->lk);
      if (d) InterlockedExchange(&g_store.pending, 1);
    }
    md.undone = false;
    lm->level_awake = true;
    md.off.store(false);   // (on last: hooks see the new runtimes whole)
    md.asleep.store(false);
  }
  modlock_release(md.lock);
  seen_bury(seen, lm);
  if (!ok) mod_log(md, "level script: failed to load for chapter %d: %s (it sleeps; the next start of the chapter tries "
                       "again)", lm->level_chapter, why);
  return ok;
}

// The start's loads ended (bh_loader.h load_mods): every level script sleeps until a stage of its chapter
static void level_boot(void (*sink)(const char*)) {
  g_level_any = false;
  g_level_stage_chapter.store(-1);
  for (int i = 0; i < g_nmods; i++) {
    LoadedMod* lm = g_mods[i];
    if (!lm || lm->level_chapter < 0) continue;
    if (lm->mod.off.load() || !lm->declared) {   // (it failed at the start: its line is logged; it never runs)
      lm->level_chapter = kLevelDead;
      continue;
    }
    g_level_any = true;
    lm->level_awake = true;   // (loaded now: level_sleep closes it)
    if (reload_lock(lm->mod, true)) {
      level_close(lm);
      modlock_release(lm->mod.lock);
    } else {   // (never at the start: nothing else runs yet; its runtimes stay open, so it never wakes)
      lm->mod.off.store(true);
      lm->level_awake = false;
      lm->level_chapter = kLevelDead;
    }
    if (sink) {
      char line[160];
      snprintf(line, sizeof line, "behaviour: %s is a level script of chapter %d: it runs only in that chapter's stages",
               lm->mod.id, lm->level_chapter);
      sink(line);
    }
  }
}

// This start has lm: it is on, or it is a level script that waits for a stage of its chapter (off until then)
static bool mod_here(const LoadedMod* lm) { return lm && (!lm->mod.off.load() || lm->level_chapter >= 0); }

static void level_wake_chapter(int32_t chapter) {
  AcquireSRWLockExclusive(&g_reload_lk);   // (the reloads' steps: one at a time with the global frame's worker)
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i] && g_mods[i]->level_chapter >= 0 && g_mods[i]->level_chapter == chapter) level_wake(g_mods[i]);
  ReleaseSRWLockExclusive(&g_reload_lk);
}

// The stage's start (bh_events.h ev_stage_start, before stage_start's handlers). chapter: the running stage's chapter,
// -1 when the stage list has no such entry (no level script runs)
static void level_stage_start(int32_t chapter) {
  if (!g_level_any) return;
  AcquireSRWLockExclusive(&g_reload_lk);
  for (int i = 0; i < g_nmods; i++)   // (a stage that ended without stage_end leaves none awake)
    if (g_mods[i] && g_mods[i]->level_awake) level_sleep(g_mods[i], "at the stage start");
  ReleaseSRWLockExclusive(&g_reload_lk);
  g_level_stage_chapter.store(chapter);
  if (chapter >= 0) level_wake_chapter(chapter);
  if (chapter >= 0) stage_objects_here(chapter);   // (bh_stageorder.h: what this level's script names)
}

// The stage's end (after stage_end's handlers): every awake level script sleeps
static void level_stage_end() {
  if (!g_level_any) return;
  g_level_stage_chapter.store(-1);
  AcquireSRWLockExclusive(&g_reload_lk);
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i] && g_mods[i]->level_awake) level_sleep(g_mods[i], "at the stage end");
  ReleaseSRWLockExclusive(&g_reload_lk);
}

}  // namespace bh
