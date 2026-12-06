// Tests of bh_tiertime.h (B5 in game, 2026-12-01): HOD_BH_TIMING's per-tier handler timing. Off by default and for
// unusable values; on, every N stage frames one "timing:" line per mod and tier that ran, with the window's frames,
// the counted entries, and their own CPU (a heavy handler measures heavier than a light one); the WASM line names the
// tier the module runs on (wasm3, or aot in the AOT build with a compiled .aot). Run from tools\hodproxy\tests\harness (opens
// out\defmod.wasm, writes out\timing_tmp). The AOT variant: build_aot.cmd timing, run_aot.sh timing.
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"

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

static std::string g_log;
static void sink(const char* line) {
  if (!strncmp(line, "[aot]", 5) || strstr(line, "AOT (dev)")) printf("[aot] %s\n", line);   // (run_aot.sh counts)
  g_log += line;
  g_log += "\n";
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }
static std::string g_root;
static void write_file(const std::string& path, const void* d, size_t n) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(d, 1, n, f);
  fclose(f);
}
static void write_text(const std::string& path, const std::string& s) { write_file(path, s.data(), s.size()); }
static std::string mod_dir(const char* id) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
}
static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}
static LoadedMod* find(const char* id) {
  for (int i = 0; i < g_nmods; i++)
    if (!strcmp(g_mods[i]->mod.id, id)) return g_mods[i];
  return nullptr;
}
static int count(const char* s) {
  int n = 0;
  for (size_t at = g_log.find(s); at != std::string::npos; at = g_log.find(s, at + 1)) n++;
  return n;
}
// A number after `key` in the first line that starts with `prefix` (-1: none)
static double field(const char* prefix, const char* key) {
  size_t at = g_log.find(prefix);
  if (at == std::string::npos) return -1;
  size_t eol = g_log.find('\n', at);
  std::string line = g_log.substr(at, eol == std::string::npos ? std::string::npos : eol - at);
  size_t k = line.find(key);
  return k == std::string::npos ? -1 : atof(line.c_str() + k + strlen(key));
}
static void frames(int n) {
  for (int i = 0; i < n; i++) {
    ev_frame_mark();
    ev_player_update(1.0 / 60, 0x1000, 0);
  }
}

static const char kLuaHeavy[] = R"(
  hf, x = 0, 0
  hod.on('frame', function() hf = hf + 1 for i = 1, 20000 do x = x + i end end)
)";
static const char kLuaLight[] = R"(
  lf = 0
  hod.on('frame', function() lf = lf + 1 end)
  hod.on('stage_start', function() for i = 1, 20000 do lf = lf + 0 end end)
)";

static void test_env() {
  struct { const char* v; uint32_t want; } cases[] = {{"5", 5}, {"36000", 36000}, {"0", 0}, {"36001", 0}, {"abc", 0},
                                                     {"5x", 0}, {"", 0}, {"-3", 0}};
  for (auto& c : cases) {
    SetEnvironmentVariableA("HOD_BH_TIMING", c.v);
    char what[64];
    snprintf(what, sizeof what, "env: HOD_BH_TIMING=\"%s\" -> %u", c.v, c.want);
    CHECK(timing_read_env(0) == c.want && g_timing_every == c.want, what);
  }
  SetEnvironmentVariableA("HOD_BH_TIMING", nullptr);
  CHECK(timing_read_env(7) == 0 && g_timing_every == 0, "env: unset is off");
  CHECK(g_timing_from == 8, "env: the window starts at the next frame");
  CHECK(!timing_due(100), "due: never while off");
}

static void test_engine() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\timing_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  std::string h = mod_dir("theavy"), l = mod_dir("tlight"), w = mod_dir("tw");
  write_text(h + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(h + "\\main.lua", kLuaHeavy);
  write_text(l + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(l + "\\main.lua", kLuaLight);
  FILE* f = fopen("out\\defmod.wasm", "rb");
  std::vector<uint8_t> wb(65536);
  size_t n = f ? fread(wb.data(), 1, wb.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "setup: out\\defmod.wasm");
  write_file(w + "\\tw.wasm", wb.data(), n);
  write_text(w + "\\behaviour.txt", "api 1\nwasm tw\n");

  // off (no variable): no line, no counting
  SetEnvironmentVariableA("HOD_BH_TIMING", nullptr);
  CHECK(run("theavy,tlight,tw") == 3, "off: three mods load");
  ev_stage_start();
  frames(12);
  ev_stage_end();
  CHECK(!logged("timing") && find("theavy")->mod.timing.t[TT_LUA].calls.load() == 0, "off: no timing line, nothing counted");

  // on, every 5 frames
  SetEnvironmentVariableA("HOD_BH_TIMING", "5");
  CHECK(run("theavy,tlight,tw") == 3, "on: three mods load");
  CHECK(logged("behaviour: handler timing on (HOD_BH_TIMING=5): a \"timing:\" line per mod and tier every 5 stage frames"),
        "on: the load line");
  bool aot = false;
#if HOD_WASM_AOT
  LoadedMod* mw = find("tw");
  aot = mw && mw->nwasm && mw->wasm[0]->aot_inst;
#endif
  printf("WASM tier: %s\n", aot ? "aot" : "wasm3");
  ev_stage_start();   // (tlight's stage_start loop: a load-budget entry, not counted)
  frames(5);
  CHECK(!logged(": timing: "), "on: nothing before the window is complete (the next frame's mark)");
  frames(1);
  CHECK(logged("theavy: timing: tier=lua frames=1-5 calls=5 cpu_us=") && logged("tlight: timing: tier=lua frames=1-5 calls=5 "),
        "on: one Lua line per mod for frames 1-5, five handler entries (the stage_start entry not counted)");
  CHECK(logged(aot ? "tw: timing: tier=aot frames=1-5 calls=5 " : "tw: timing: tier=wasm3 frames=1-5 calls=5 "),
        "on: the WASM line names its tier");
  CHECK(!logged("theavy: timing: tier=wasm3") && !logged("tw: timing: tier=lua") && !logged(aot ? "tier=wasm3" : "tier=aot"),
        "on: no line for a tier that didn't run");
  CHECK(count(": timing: ") == 3, "on: exactly three lines");
  double hc = field("theavy: timing:", " per_call_us="), lc = field("tlight: timing:", " per_call_us=");
  double hcy = field("theavy: timing:", " cycles="), lcy = field("tlight: timing:", " cycles=");
  printf("heavy %.2f us/call (%.0f cycles), light %.2f us/call (%.0f cycles)\n", hc, hcy, lc, lcy);
  CHECK(hc > 0 && lc > 0 && hcy > 0 && lcy > 0, "on: CPU and cycles measured");
  CHECK(hcy > 5 * lcy, "on: a 20,000-step handler measures far heavier than an empty one");
  double cpu = field("theavy: timing:", " cpu_us="), pf = field("theavy: timing:", " per_frame_us=");
  CHECK(cpu > 0 && pf > 0 && pf > cpu / 5 * 0.99 && pf < cpu / 5 * 1.01, "on: per_frame_us = cpu_us / 5 frames");
  double mx = field("theavy: timing:", " max_call_us="), wall = field("theavy: timing:", " wall_us=");
  CHECK(mx >= hc * 0.99 && mx <= cpu * 1.01, "on: the costliest call is between the mean and the total");
  CHECK(wall > 0, "on: wall time measured");
  CHECK(find("theavy")->mod.timing.t[TT_LUA].calls.load() == 1, "on: the counters start again after a line (frame 6's call)");

  // the next windows: 6-10, 11-15
  g_log.clear();
  frames(10);
  CHECK(logged("theavy: timing: tier=lua frames=6-10 calls=5 ") && logged("theavy: timing: tier=lua frames=11-15 calls=5 "),
        "window: the next two windows, each its own frames");
  CHECK(count(": timing: ") == 6, "window: three lines per window");

  // a mod that went off stops adding (its line goes once its counters are empty)
  find("theavy")->mod.off.store(true);
  frames(5);   // (16-20: frame 16's call ran before it went off)
  g_log.clear();
  frames(5);
  CHECK(!logged("theavy: timing:") && logged("tlight: timing: tier=lua frames=21-25 calls=5 "),
        "off mod: no line for it, the others go on");
  ev_stage_end();

  // the cap: 256 KB of lines per mod, then one notice
  LoadedMod* ml = find("tlight");
  ml->mod.timing.logged = kTimingLogCap - 10;
  g_log.clear();
  ev_stage_start();
  frames(10);
  CHECK(count("tlight: timing lines capped (256 KB) this start") == 1 && !logged("tlight: timing: tier"),
        "cap: one notice past 256 KB, then nothing");
  CHECK(logged("tw: timing: tier="), "cap: per mod (the other mod still logs)");
  ev_stage_end();
  SetEnvironmentVariableA("HOD_BH_TIMING", nullptr);
  reset();
  g_timing_every = 0;
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  test_env();
  test_engine();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
