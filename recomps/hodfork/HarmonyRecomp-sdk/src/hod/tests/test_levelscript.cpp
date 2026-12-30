// OpenHoD offline test (T-recomp-fork-level-scripts): a level's script runs only in its own chapter.
// Compiles the real behaviour/bh_levelscript.h (level_boot, level_stage_start, level_stage_end,
// level_wake, level_sleep, level_close) against small stand-ins for the engine pieces it calls (the mod struct, the
// reload steps, the locks). The stand-ins count what the real steps would do: a script "runs" while its runtimes are
// loaded (level_awake and not off), and every wake is one fresh load.
//   - at the start every level script sleeps (off, runtimes closed); an ordinary mod (chapter -1) is untouched;
//   - a stage of chapter 5 wakes only the scripts of chapter 5 (loaded fresh), never those of chapter 7;
//   - the stage's end puts it to sleep again; a second stage of the chapter loads it fresh again (two loads);
//   - a stage of another chapter wakes none; a stage that ended without stage_end leaves none awake at the next start;
//   - a chapter the stage list does not have (-1): nothing wakes (when the chapter is known: test_stagestart.cpp);
//   - a script that failed at the start (off or not declared) never wakes; one whose load fails stays asleep;
//   - no level script loaded (g_level_any false): the stage edges do nothing;
//   - the events a script hears (heard_publish) are published while it is off: after its runtimes closed and before the
//     fresh ones are switched on, so a sleeping script hears nothing and an awake one hears its own.
#include <windows.h>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>

static int g_fail, g_pass;
#define CHECK(c, what)                                              \
  do {                                                              \
    if (c) {                                                        \
      g_pass++;                                                     \
    } else {                                                        \
      g_fail++;                                                     \
      std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, what);     \
    }                                                               \
  } while (0)

namespace bh {

enum { EV_DRAW_BODY = 3 };
static const int kMaxScripts = 4, kMaxMods = 16;

struct Store {
  SRWLOCK lk = SRWLOCK_INIT;
  bool loaded = false, deliver = false;
};
struct Rules { bool wants_body = false; };
struct Mod {
  char id[41] = {};
  std::atomic<bool> off{false};
  std::atomic<bool> asleep{false};
  bool undone = false;
  Rules rules;
  int nsprites = 0;
  Store* store = nullptr;
  int lock = 0;   // stand-in for the mod lock
};
struct LuaMod { uint64_t event_mask = 0; };
struct WasmMod {};
struct LoadedMod {
  Mod mod;
  LuaMod* lua = nullptr;
  int nwasm = 0;
  WasmMod* wasm[kMaxScripts] = {};
  uint8_t* wasm_bytes[kMaxScripts] = {};
  char* manifest = nullptr;
  uint32_t manifest_len = 0;
  bool declared = true;
  int32_t level_chapter = -1;
  bool level_awake = false;
};
struct Manifest { int dummy; };
struct WantSnap { int dummy; };
struct ReloadSeen { int dummy; };
struct Carry { bool none; };
struct ThreadState { void* held_mod = nullptr; };
struct Store2 { volatile LONG pending = 0; };

static LoadedMod* g_mods[kMaxMods];
static int g_nmods;
static wchar_t g_feature_dir[MAX_PATH] = L"C:\\x";
static int g_load_api = 1;
static SRWLOCK g_reload_lk = SRWLOCK_INIT;
static Store2 g_store;
static ThreadState g_ts;
static ThreadState* ts() { return &g_ts; }

// what the real steps would do, counted
static int g_loads[kMaxMods];
static bool g_fail_load[kMaxMods], g_lock_busy;
static int index_of(const LoadedMod* lm) {
  for (int i = 0; i < g_nmods; i++) if (g_mods[i] == lm) return i;
  return -1;
}
static bool g_rt[kMaxMods], g_heard[kMaxMods];   // its runtimes are loaded; what heard_publish last saw of that
static int g_heard_on;                           // publishes while the script was on (must stay 0)
static void heard_publish(LoadedMod* lm) {
  g_heard[index_of(lm)] = g_rt[index_of(lm)];
  if (!lm->mod.off.load()) g_heard_on++;
}
static void mod_log(Mod&, const char*, ...) {}
static bool ev_wasm_has(LoadedMod*, int) { return false; }
static void reload_takeback(Mod& md) {
  for (int i = 0; i < g_nmods; i++) if (&g_mods[i]->mod == &md) g_rt[i] = false;
}
static void seen_slots(ReloadSeen&, LoadedMod*) {}
static void seen_bury(ReloadSeen&, LoadedMod*) {}
static void lm_hollow(LuaMod*) {}
static void wm_hollow(WasmMod*) {}
static bool reload_lock(Mod&, bool) { return !g_lock_busy; }
static void modlock_release(int&) {}
static WantSnap wants_snap() { return {}; }
static bool manifest_parse(const char*, uint32_t, int, Manifest*, char*, size_t) { return true; }
static void manifest_delete(void* p) { free(p); }
static bool reload_attempt(LoadedMod* lm, const wchar_t*, const Manifest&, Carry&, const WantSnap&, bool, char* why,
                           size_t whylen) {
  int i = index_of(lm);
  if (g_fail_load[i]) { snprintf(why, whylen, "stand-in load failure"); return false; }
  g_loads[i]++;
  g_rt[i] = true;
  return true;
}
static void reload_undo_attempt(LoadedMod*, int, int) {}
static void src_commit(LoadedMod*, bool) {}
static void stage_objects_here(int32_t) {}

}  // namespace bh

#include "../behaviour/bh_levelscript.h"

using namespace bh;

static LoadedMod g_pool[kMaxMods];
static char g_manifest[] = "chapter 5\n";

static LoadedMod* add(const char* id, int32_t chapter, bool declared = true) {
  LoadedMod* lm = &g_pool[g_nmods];
  new (lm) LoadedMod();
  snprintf(lm->mod.id, sizeof lm->mod.id, "%s", id);
  lm->declared = declared;
  lm->level_chapter = chapter;
  lm->manifest = g_manifest;
  lm->manifest_len = (uint32_t)strlen(g_manifest);
  lm->level_awake = false;
  g_mods[g_nmods++] = lm;
  return lm;
}
// "runs": its runtimes are loaded and it is on for the hooks
static bool runs(const LoadedMod* lm) {
  bool on = lm->level_awake && !lm->mod.off.load();
  CHECK(g_heard[index_of(lm)] == on && g_heard_on == 0, "it hears its events exactly while it runs, published while off");
  return on;
}

static void reset() {
  g_nmods = 0;
  memset(g_loads, 0, sizeof g_loads);
  memset(g_rt, 0, sizeof g_rt);
  memset(g_heard, 0, sizeof g_heard);
  g_heard_on = 0;
  memset(g_fail_load, 0, sizeof g_fail_load);
  g_lock_busy = false;
  g_level_any = false;
  g_level_stage_chapter.store(-1);
}

int main() {
  // --- start: every level script sleeps, an ordinary mod stays on
  reset();
  LoadedMod* a5 = add("level-a5", 5);
  LoadedMod* b7 = add("level-b7", 7);
  LoadedMod* ord = add("ordinary", -1);
  LoadedMod* dead = add("level-dead", 5, false);   // (its declarations failed at the start)
  dead->mod.off.store(true);
  for (int i = 0; i < 2; i++) g_mods[i]->level_awake = g_rt[i] = g_heard[i] = true;   // (set so that level_boot's own close is exercised)
  // (an ordinary mod never has level_awake: only level_boot and level_wake set it)
  level_boot(nullptr);
  CHECK(g_level_any, "boot: level scripts found");
  CHECK(!runs(a5) && !runs(b7), "boot: the level scripts sleep");
  CHECK(a5->mod.off.load() && b7->mod.off.load(), "boot: they are off for the hooks");
  CHECK(!ord->mod.off.load() && !ord->level_awake, "boot: an ordinary mod is untouched");
  CHECK(dead->level_chapter == kLevelDead, "boot: a script that failed at the start is dead");
  CHECK(mod_here(ord) && mod_here(a5) && mod_here(b7) && !mod_here(dead) && !mod_here(nullptr),
        "boot: a sleeping level script counts as one of this start's mods (the other PCs are told of it), a dead one doesn't");

  // --- a stage of chapter 5: only chapter 5's script wakes, fresh
  level_stage_start(5);
  CHECK(runs(a5) && g_loads[0] == 1, "stage of chapter 5: its script runs, loaded once");
  CHECK(!runs(b7) && g_loads[1] == 0, "stage of chapter 5: the chapter 7 script does not");
  CHECK(!runs(dead) && g_loads[3] == 0, "stage of chapter 5: a dead script never wakes");
  CHECK(!ord->level_awake && !ord->mod.off.load(), "stage of chapter 5: the ordinary mod is untouched");
  CHECK(g_level_stage_chapter.load() == 5, "the running chapter is kept");
  level_stage_end();
  CHECK(!runs(a5) && a5->mod.off.load(), "stage end: it sleeps again");
  CHECK(g_level_stage_chapter.load() == -1, "stage end: no running chapter");

  // --- the next stage of the chapter loads it fresh; a stage of chapter 7 wakes only b7
  level_stage_start(5);
  CHECK(runs(a5) && g_loads[0] == 2, "second stage of chapter 5: loaded fresh again");
  level_stage_end();
  level_stage_start(7);
  CHECK(runs(b7) && g_loads[1] == 1 && !runs(a5) && g_loads[0] == 2, "stage of chapter 7: only its script wakes");
  level_stage_end();
  level_stage_start(9);
  CHECK(!runs(a5) && !runs(b7) && g_loads[0] == 2 && g_loads[1] == 1, "stage of chapter 9: no level script runs");
  level_stage_end();

  // --- a stage that ended without stage_end: the next stage start puts the awake script to sleep first
  level_stage_start(5);
  CHECK(runs(a5), "unended stage: a5 runs");
  level_stage_start(7);
  CHECK(!runs(a5) && runs(b7), "next stage start: a5 sleeps before chapter 7's script wakes");
  level_stage_end();

  // --- a stage whose entry the stage list does not have: nothing wakes
  level_stage_start(-1);
  CHECK(!runs(a5) && !runs(b7), "unknown chapter: nothing wakes");
  level_stage_end();

  // --- a load that fails: it stays asleep, the other chapter is unaffected
  g_fail_load[0] = true;
  level_stage_start(5);
  CHECK(!runs(a5) && a5->mod.off.load(), "a failed load: the script stays asleep");
  level_stage_end();
  g_fail_load[0] = false;
  level_stage_start(5);
  CHECK(runs(a5), "the next start of the chapter tries again");
  level_stage_end();

  // --- a busy lock at the stage end: it sleeps at the next stage edge, never runs in another chapter's stage
  level_stage_start(5);
  g_lock_busy = true;
  level_stage_end();
  g_lock_busy = false;
  CHECK(a5->level_awake, "busy lock at the end: it is still loaded (retried at the next edge)");
  level_stage_start(7);
  CHECK(!runs(a5) && runs(b7), "the next edge puts it to sleep, chapter 7's script wakes");
  level_stage_end();

  // --- no level script at all: the stage edges do nothing
  reset();
  LoadedMod* o = add("ordinary2", -1);

  level_boot(nullptr);
  CHECK(!g_level_any, "no level script: nothing to run");
  level_stage_start(5);
  level_stage_end();
  CHECK(!o->level_awake && !o->mod.off.load(), "no level script: an ordinary mod is untouched");

  std::printf("level scripts: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
