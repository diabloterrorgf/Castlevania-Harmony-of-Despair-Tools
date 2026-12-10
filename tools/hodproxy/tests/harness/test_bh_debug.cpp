// Tests of debug mode (bh_api.h, bh_lua.h, bh_loader.h, bh_mod.h): the `debug 1` manifest line, hod.log("debug"),
// the 1 MB log cap, hod.debug.on/dump/assert, engine-built tracebacks (frames, the event's arguments, the 4 KB
// buffer, made after a memory or budget stop too), WASM debug_on/debug_assert and debug log lines.
// Run from tools\hodproxy\tests\harness (opens out\debugmod.wasm, writes out\debug_tmp).
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_loader.h"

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
  g_log += line;
  g_log += "\n";
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

struct T {
  Mod mod;
  LuaMod* lm;
  bool ok;
};
static T* mk(const char* script, bool debug, std::vector<std::pair<std::string, std::string>> more = {}) {
  T* t = new T();
  mod_init(t->mod, "t", 0, sink);
  t->mod.debug = debug;
  t->mod.data = data_new(&t->mod);
  data_add(t->mod.data, "cfg", (const uint8_t*)"{\"a\": [1, {\"b~/c\": 2}]}", 23, nullptr, 0);
  g_lm_open_api = api_open_lua;
  t->lm = lm_new(&t->mod);
  std::vector<ScriptSrc> src = {{"main", script, strlen(script)}};
  for (auto& m : more) src.push_back({m.first.c_str(), m.second.c_str(), m.second.size()});
  g_log.clear();
  t->ok = t->lm && lm_load(t->lm, src.data(), (int)src.size());
  return t;
}
static void rm(T* t) {
  lm_close(t->lm);
  data_free(t->mod.data);
  shared_free(t->mod.shared, t->mod);
  delete t;
}
static std::string gstr(T* t, const char* name) {
  lua_getglobal(t->lm->L, name);
  const char* s = lua_tostring(t->lm->L, -1);
  std::string r = s ? s : "";
  lua_pop(t->lm->L, 1);
  return r;
}

static void test_log_and_on() {
  T* t = mk("hod.log('debug', 'dbg line') on = tostring(hod.debug.on()) hod.debug.assert(false, 'x') after = 1", false);
  CHECK(t->ok && !logged("dbg line") && gstr(t, "on") == "false" && gstr(t, "after") == "1",
        "off: debug lines dropped, on() false, assert a no-op");
  rm(t);
  t = mk("hod.log('debug', 'dbg line') on = tostring(hod.debug.on())", true);
  CHECK(t->ok && logged("[debug]") && logged("dbg line") && gstr(t, "on") == "true", "on: debug lines logged, on() true");
  rm(t);
  // the log cap: 64 KB off, 1 MB on
  const char* spam = "for i = 1, 300 do hod.log('info', string.rep('x', 3000)) end";
  t = mk(spam, false);
  CHECK(logged("log cap (64 KB) reached"), "cap: 64 KB off debug mode");
  rm(t);
  t = mk(spam, true);
  CHECK(!logged("log cap") && g_log.size() > (1u << 20) / 2, "cap: 300 x 3 KB fits debug mode's 1 MB");
  rm(t);
}

static void test_dump() {
  T* t = mk(R"(
    local t = {1, "two", x = {y = {z = {w = {v = 1}}}}, f = print, b = true}
    t.self = t
    s1 = hod.debug.dump(t, 4)
    s2 = hod.debug.dump({x = {y = 1}}, 0)
    s3 = hod.debug.dump("a\nb")
    s4 = hod.debug.dump(hod.data("cfg").a[2])
    s5 = hod.debug.dump(setmetatable({}, {__index = function() error("ran") end, __pairs = function() error("ran") end}))
    local big = {} for i = 1, 1000 do big[i] = i end
    s6 = hod.debug.dump(big)
    local wide = {} for i = 1, 300 do wide[i] = {i} end
    s7 = hod.debug.dump(wide, 1)
    s8 = hod.debug.dump(nil) .. " " .. hod.debug.dump(1.5) .. " " .. hod.debug.dump(hod.vars(P))
    s9 = hod.debug.dump(hod.data("cfg"))
  )", false);
  CHECK(!t->ok, "dump: (P is nil at load: the vars line fails)");
  rm(t);
  // run it as a function with P set
  t = mk(R"(
    function go()
      local t = {1, "two", x = {y = {z = {w = {v = 1}}}}, b = true}
      t.self = t
      s1 = hod.debug.dump(t, 4)
      s2 = hod.debug.dump({x = {y = 1}}, 0)
      s3 = hod.debug.dump("a\nb")
      s4 = hod.debug.dump(hod.data("cfg").a[2])
      s5 = hod.debug.dump(setmetatable({k = 1}, {__index = function() error("ran") end, __pairs = function() error("ran") end}))
      local big = {} for i = 1, 1000 do big[i] = i end
      s6 = hod.debug.dump(big)
      s8 = hod.debug.dump(nil) .. " " .. hod.debug.dump(1.5) .. " " .. hod.debug.dump(hod.vars(P)) .. " " .. hod.debug.dump(P)
      s9 = hod.debug.dump(hod.data("cfg"))
      s10 = hod.debug.dump(print)
    end
  )", false);
  lua_pushlightuserdata(t->lm->L, (void*)(uintptr_t)handle_pack(K_PLAYER, 7, 3));
  lua_setglobal(t->lm->L, "P");
  CHECK(t->ok && lm_call_global(t->lm, "go", 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK, "dump: runs");
  std::string s1 = gstr(t, "s1");
  CHECK(s1.find("[1] = 1") != std::string::npos && s1.find("[2] = \"two\"") != std::string::npos &&
            s1.find("self = <cycle>") != std::string::npos && s1.find("w = {...}") != std::string::npos &&
            s1.find("b = true") != std::string::npos,
        "dump: values, a cycle, depth 4 cut");
  if (s1.find("w = {...}") == std::string::npos) printf("  s1: %s\n", s1.c_str());
  CHECK(gstr(t, "s2") == "{...}", "dump: depth 0");
  CHECK(gstr(t, "s3") == "\"a b\"", "dump: control characters become spaces");
  CHECK(gstr(t, "s4") == "<data cfg/a/1>", "dump: a data view as its JSON path");
  CHECK(gstr(t, "s9") == "<data cfg>", "dump: the top view");
  CHECK(gstr(t, "s5") == "{k = 1}", "dump: no metamethod runs (raw)");
  std::string s6 = gstr(t, "s6");
  CHECK(s6.find(", ...") != std::string::npos && s6.find("[64] = 64") != std::string::npos &&
            s6.find("[65] =") == std::string::npos,
        "dump: 64 entries per table");
  CHECK(gstr(t, "s8") == "nil 1.5 <vars of <player #7 gen=3>> <player #7 gen=3>", "dump: nil, float, vars, handle");
  if (gstr(t, "s8") != "nil 1.5 <vars of <player #7 gen=3>> <player #7 gen=3>") printf("  s8: %s\n", gstr(t, "s8").c_str());
  CHECK(gstr(t, "s10") == "<function>", "dump: a function by type");
  rm(t);
  // the caps: 256 nodes, 4 KB
  t = mk("local w = {} for i = 1, 60 do w[i] = {i, i, i, i, i} end s = hod.debug.dump(w, 2)"
         " local l = {} for i = 1, 60 do l[i] = string.rep('y', 200) end s2 = hod.debug.dump(l)", false);
  CHECK(t->ok && gstr(t, "s").size() < 4200 && gstr(t, "s").substr(gstr(t, "s").size() - 3) == "...",
        "dump: 256 nodes then ...");
  CHECK(gstr(t, "s2").size() <= 4099 && gstr(t, "s2").substr(gstr(t, "s2").size() - 3) == "...", "dump: 4 KB then ...");
  rm(t);
}

static void test_traceback() {
  T* t = mk("local function inner() error('deep') end\nlocal function outer() inner() end\n"
            "hod.on('frame', function(p, dt) outer() end)", false);
  EmitArg args[2] = {{EmitArg::NIL, {}}, {EmitArg::NUM, {}}};
  args[1].d = 0.016;
  g_log.clear();
  lm_emit(t->lm, EV_FRAME, args, 2, nullptr, nullptr, nullptr);
  CHECK(t->mod.off.load() && logged("deep") && logged("traceback:") && logged("in event frame(nil, 0.016)") &&
            logged("at main:1 in") && logged("at main:2 in") && logged("at main:3 in"),
        "traceback: frames and the event's arguments");
  if (!logged("at main:2 in")) printf("  log: %s\n", g_log.c_str());
  rm(t);
  // a budget stop gets one too
  t = mk("function spin() local x = 0 while true do x = x + 1 end end", false);
  g_log.clear();
  lm_call_global(t->lm, "spin", 0, 0, kHandlerBudget, 1000);
  if (getenv("TBDBG")) printf("  tb_len %zu tb [%s]\n", t->lm->tb_len, t->lm->tb);
  CHECK(t->mod.off.load() && logged("instruction budget") && logged("traceback:") && logged("at main:1 in"),
        "traceback: after a budget stop");
  if (!logged("traceback:")) printf("  log: %s\n", g_log.c_str());
  rm(t);
  // a memory stop gets one too (built outside the Lua heap)
  t = mk("function hog() local t = {} for i = 1, 1e9 do t[i] = string.rep('m', 1000) .. i end end", false);
  g_log.clear();
  lm_call_global(t->lm, "hog", 0, 0, 1000000000000LL, 5000);
  CHECK(t->mod.off.load() && logged("memory cap") && logged("traceback:"), "traceback: after a memory stop");
  if (!logged("traceback:")) printf("  log: %s\n", g_log.c_str());
  rm(t);
  // a deep recursion: 16 frames at most, the buffer never overflows
  t = mk("local function r(n) if n == 0 then error('bottom') end return r(n - 1) + 1 end function go() r(200) end", false);
  g_log.clear();
  lm_call_global(t->lm, "go", 0, 0, kHandlerBudget, kHandlerCpuMs);
  size_t frames = 0;
  for (size_t p = 0; (p = g_log.find("  at ", p)) != std::string::npos; p++) frames++;
  CHECK(t->mod.off.load() && frames >= 10 && frames <= 16, "traceback: at most 16 frames");
  rm(t);
  // an error caught by the script's own pcall makes no traceback and keeps the mod on
  t = mk("ok = tostring(pcall(error, 'caught'))", false);
  CHECK(t->ok && !t->mod.off.load() && !logged("traceback:") && gstr(t, "ok") == "false", "traceback: none for pcall");
  rm(t);
  // assert in debug mode: fails the mod closed with the message and a traceback
  t = mk("function chk(v) hod.debug.assert(v > 1, 'v too small') end", true);
  g_log.clear();
  lua_pushinteger(t->lm->L, 5);
  CHECK(lm_call_global(t->lm, "chk", 1, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK && !t->mod.off.load(),
        "assert: a true condition passes");
  lua_pushinteger(t->lm->L, 0);
  lm_call_global(t->lm, "chk", 1, 0, kHandlerBudget, kHandlerCpuMs);
  CHECK(t->mod.off.load() && logged("hod.debug.assert: v too small") && logged("traceback:") && logged("at main:1 in"),
        "assert: a false condition fails the mod closed with a traceback");
  rm(t);
  // assert can't be caught by the script's pcall: the mod is off anyway
  t = mk("function chk() pcall(hod.debug.assert, false, 'caught?') end", true);
  lm_call_global(t->lm, "chk", 0, 0, kHandlerBudget, kHandlerCpuMs);
  CHECK(t->mod.off.load(), "assert: a pcall around it still leaves the mod off");
  rm(t);
}

// --- WASM and the loader ----------------------------------------------------------------------------------------------

static std::string g_root;
static void write_text(const std::string& path, const std::string& s) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(s.data(), 1, s.size(), f);
  fclose(f);
}
static void reset() {
  for (int i = 0; i < g_nmods; i++) {
    loaded_free(g_mods[i]);
  }
  g_nmods = 0;
  g_log.clear();
}
static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}

static void test_wasm_loader() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\debug_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  std::string d = g_root + "\\behaviour\\dbg";
  CreateDirectoryA(d.c_str(), nullptr);
  FILE* f = fopen("out\\debugmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "wasm: out\\debugmod.wasm");
  w.resize(n);
  FILE* o = fopen((d + "\\dm.wasm").c_str(), "wb");
  fwrite(w.data(), 1, w.size(), o);
  fclose(o);
  write_text(d + "\\main.lua", "on = hod.debug.on() hod.log('debug', 'lua debug line')");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nwasm dm\ndebug 1\n");
  CHECK(run("dbg") == 1 && logged("debug mode on") && logged("lua debug line") && logged("wasm: wasm debug line") &&
            logged("wasm debug_on 1"),
        "loader: debug 1 turns it on for Lua and WASM");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nwasm dm\ndebug 0\n");
  CHECK(run("dbg") == 1 && !logged("debug mode on") && !logged("lua debug line") && !logged("wasm debug line") &&
            logged("wasm debug_on 0"),
        "loader: debug 0 leaves it off");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndebug 2\n");
  CHECK(run("dbg") == 0 && logged("debug is 0 or 1"), "loader: debug 2 refused");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndebug 1\ndebug 1\n");
  CHECK(run("dbg") == 0 && logged("debug given twice"), "loader: debug twice refused");
  // WASM assert: traps in debug mode only
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nwasm dm\ndebug 1\n");
  run("dbg");
  WasmMod* wm = g_mods[0]->wasm[0];
  CHECK(wm_call(wm, "fail_assert", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_FATAL &&
            logged("hod.debug.assert: wasm says no") && g_mods[0]->mod.off.load(),
        "wasm: debug_assert traps with its message in debug mode");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nwasm dm\n");
  run("dbg");
  wm = g_mods[0]->wasm[0];
  CHECK(wm_call(wm, "fail_assert", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_OK && !g_mods[0]->mod.off.load(),
        "wasm: debug_assert a no-op off debug mode");
  reset();
}

// T-api-stop-overlay: a survivable time stop leaves the mod's on-screen line (debug mode), which dd_stop_note draws
// into a player's list (screen space, bottom-left) once a frame for 5 s
static bool mock_camera(uint8_t*, double* r) {
  r[0] = 1000, r[1] = 500, r[2] = 2280, r[3] = 1220;   // (a 1280x720 view: k = 1)
  return true;
}
static void test_stop_note() {
  T* t = mk("function slow() local x = 0 for i = 1, 1e12 do x = x + 1 end end\nhod.on('frame', slow)", true);
  CHECK(t->ok, "stop note: loads");
  lua_pushcfunction(t->lm->L, lm_tramp_handler);
  t->lm->call_handler = 0;
  t->lm->emit_ctx = nullptr;
  t->lm->cur_event = EV_FRAME;
  EntryResult r = lm_call(t->lm, 0, 1, 1ll << 40, 1.0);   // (a 1 ms CPU guard: a time stop)
  uint64_t now = now_ms();
  CHECK(r == ENTRY_STOP_TIME && !t->mod.off.load(), "stop note: a survivable time stop (setup)");
  CHECK(std::string(t->mod.stop_note).find("t: stopped by the CPU time guard (1 of 3): ") == 0 &&
            t->mod.stop_note_until >= now + 4900 && t->mod.stop_note_until <= now + 5000,
        "stop note: the line and its 5 s");
  DrawList& d = t->mod.draws[0];
  CHECK(!dd_stop_note(t->mod, d, 7, now), "stop note: no font art: nothing drawn");
  int id = sprite_add(t->mod, kDebugArtPath, strlen(kDebugArtPath), nullptr, 0);
  int g = sprite_of(t->mod, id);
  sprite_set_state(g, true, 128);
  sprite_set_ready(g, true);
  t->mod.dbg_art = (int8_t)id;
  static uint8_t fake_base[16];
  g_game_base.store(fake_base);
  g_game.camera = &mock_camera;
  g_frame_no.store(7);
  CHECK(dd_stop_note(t->mod, d, 7, now) && d.writing >= 0, "stop note: drawn");
  const DrawBuf* b = d.writing >= 0 ? d.buf[d.writing] : nullptr;
  size_t letters = 0;
  for (const char* p = t->mod.stop_note; *p; p++) letters += *p != ' ';
  CHECK(b && b->ncmd == letters && b->cmd[0].frame == 'T' && b->cmd[0].x == 1008 && b->cmd[0].y == 500 + 704 &&
            b->cmd[0].tint == 0xFFFFD040u && b->cmd[0].list == kMaxDrawList,
        "stop note: one letter a draw, screen bottom-left, yellow, over the game");
  CHECK(!dd_stop_note(t->mod, d, 7, now), "stop note: once a frame (a second player's list that frame: none)");
  g_frame_no.store(8);
  CHECK(dd_stop_note(t->mod, d, 8, now + 1000), "stop note: the next frame again");
  g_frame_no.store(9);
  t->mod.debug = false;
  CHECK(!dd_stop_note(t->mod, d, 9, now + 1000), "stop note: debug mode off: none");
  t->mod.debug = true;
  CHECK(!dd_stop_note(t->mod, d, 9, now + 5001) && t->mod.stop_note_until == 0, "stop note: past 5 s: none, and cleared");
  g_game.camera = nullptr;
  g_game_base.store(nullptr);
  rm(t);
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  test_log_and_on();
  test_dump();
  test_traceback();
  test_wasm_loader();
  test_stop_note();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
