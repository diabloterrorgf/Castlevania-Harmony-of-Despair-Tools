// Tests of the engine's entry notes (bh_dbgstats.h EntryNotes; T-recomp-fork-crash-context): a host that sets
// g_entry_notes gets begin/end around each outermost entry into a Lua mod's code (bh_lua.h lm_call), with the mod id
// and the entry's label; nested entries and an unset host note nothing. Build: build_entry_notes.cmd.
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_api.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static void sink(const char*) {}

struct Note {
  char runtime;
  std::string mod, label;
  bool ended;
};
static std::vector<Note> g_notes;
static int g_open = 0, g_max_open = 0;

static uint32_t note_begin(char runtime, const char* mod_id, const char* label) {
  g_notes.push_back({runtime, mod_id ? mod_id : "", label ? label : "", false});
  if (++g_open > g_max_open) g_max_open = g_open;
  return (uint32_t)g_notes.size();
}
static void note_end(uint32_t token) {
  if (token >= 1 && token <= g_notes.size()) g_notes[token - 1].ended = true;
  g_open--;
}

int main() {
  thread_init();
  if (!clock_calibrate()) return printf("no clock\n"), 2;
  g_lm_open_api = api_open_lua;
  // unset (the HoD proxy): entries run, nothing noted
  {
    Mod mod;
    mod_init(mod, "plain", 0, sink);
    LuaMod* lm = lm_new(&mod);
    const char* src = "x = 1\nhod.on('frame', function() x = x + 1 end)\n";
    ScriptSrc s = {"main", src, strlen(src)};
    CHECK(lm && lm_load(lm, &s, 1), "a mod loads with no notes set");
    lm_emit(lm, EV_FRAME, nullptr, 0, nullptr, nullptr, nullptr);
    CHECK(g_notes.empty(), "unset: nothing noted");
    lm_close(lm);
  }

  g_entry_notes = {&note_begin, &note_end};
  Mod mod;
  mod_init(mod, "ninja-mod", 0, sink);
  LuaMod* lm = lm_new(&mod);
  const char* src =
      "n = 0\n"
      "hod.on('frame', function() n = n + 1 end)\n"
      "hod.on('tick', function() error('boom') end)\n";
  ScriptSrc s = {"main", src, strlen(src)};
  CHECK(lm && lm_load(lm, &s, 1), "the mod loads");
  bool loads_ok = !g_notes.empty();   // (the load's entries: "load" when the loader sets mod.loading, "engine" here)
  for (const Note& n : g_notes) loads_ok = loads_ok && n.runtime == 'L' && n.mod == "ninja-mod" && n.ended;
  CHECK(loads_ok, "the load's entries are noted with the mod id, and ended");
  const size_t after_load = g_notes.size();
  lm_emit(lm, EV_FRAME, nullptr, 0, nullptr, nullptr, nullptr);
  CHECK(g_notes.size() == after_load + 1, "one handler entry, one note");
  if (g_notes.size() == after_load + 1) {
    const Note& n = g_notes.back();
    CHECK(n.runtime == 'L' && n.mod == "ninja-mod" && n.label == "frame" && n.ended, "frame: its event's label, ended");
  }
  lm_emit(lm, EV_TICK, nullptr, 0, nullptr, nullptr, nullptr);   // (the handler raises: the entry still ends)
  CHECK(!g_notes.empty() && g_notes.back().label == "tick" && g_notes.back().ended, "an entry that errors still ends");
  CHECK(g_open == 0 && g_max_open == 1, "every note ended; no nesting noted");
  lm_close(lm);
  g_entry_notes = {nullptr, nullptr};

  printf("test_entry_notes: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
