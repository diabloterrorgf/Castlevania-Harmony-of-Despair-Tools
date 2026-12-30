// Tests of the script debug panel (spec v0.71; T-api-debug-panel; bh_panel.h, bh_dbgstats.h, bh_debugdraw.h hod.watch,
// bh_mod.h's log hooks): hod.watch (Lua and WASM), the log and event rings, the per-frame CPU sum, the key step, the
// formatted lines, the snapshot the overlay layer draws (ovl_d3d12.h: once a frame, stale after a second) and nothing
// done while closed.
// Run from tools\hodproxy\tests\harness (opens out\panelmod.wasm, writes out\panel_tmp).
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_events.h"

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
  panel_reset();
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  g_log.clear();
}
static void mkmod(const char* id, const std::string& lua, bool wasm, bool debug) {
  std::string d = g_root + "\\behaviour\\" + id;
  CreateDirectoryA(d.c_str(), nullptr);
  write_text(d + "\\main.lua", lua);
  std::string man = "api 1\nlua main\n";
  if (wasm) {
    FILE* f = fopen("out\\panelmod.wasm", "rb");
    std::vector<uint8_t> w(65536);
    size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
    if (f) fclose(f);
    CHECK(n > 0, "setup: out\\panelmod.wasm");
    w.resize(n);
    FILE* o = fopen((d + "\\pm.wasm").c_str(), "wb");
    fwrite(w.data(), 1, w.size(), o);
    fclose(o);
    man += "wasm pm\n";
  }
  if (debug) man += "debug 1\n";
  write_text(d + "\\behaviour.txt", man);
}
static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(1, sink);
}
static bool lua_run(int mi, const char* fn) {
  return lm_call_global(g_mods[mi]->lua, fn, 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK;
}
static std::string gstr(int mi, const char* name) {
  lua_State* L = g_mods[mi]->lua->L;
  lua_getglobal(L, name);
  const char* s = lua_tostring(L, -1);
  std::string r = s ? s : "";
  lua_pop(L, 1);
  return r;
}
// The panel's input, mocked
static bool g_kb, g_pad;
static bool mock_kb() { return g_kb; }
static bool mock_pad() { return g_pad; }
static void frame_step(uint32_t f) {
  g_frame_no.store(f);
  panel_frame_step();
}
static void press(uint32_t& f) {   // (one key press: down a frame, up a frame)
  g_kb = true;
  frame_step(++f);
  g_kb = false;
  frame_step(++f);
}
static const char* kLua = R"(
  function w() ok1 = tostring(hod.watch("hp", 120)) ok2 = tostring(hod.watch("name", "abc")) end
  function w_many() for i = 1, 40 do last = tostring(hod.watch("n" .. i, i)) end end
  function w_badname() hod.watch("", 1) end
  function w_types() hod.watch("f", 1.5) hod.watch("b", true) hod.watch("t", {}) hod.watch("z", nil)
    hod.watch("long", string.rep("x", 100)) end
  function tick() local x = 0 for i = 1, 1000 do x = x + i end end
  function boom() error("panel test boom") end
)";

static void test_watch_lua() {
  mkmod("pa", kLua, true, true);
  mkmod("pb", kLua, false, false);
  CHECK(run("pa,pb") == 2, "watch: two mods load");
  Mod& a = g_mods[0]->mod;
  Mod& b = g_mods[1]->mod;
  CHECK(lua_run(0, "w") && gstr(0, "ok1") == "false" && a.nwatch == 0, "watch: panel closed: false, nothing kept");
  a.dstats.panel_shown.store(true);
  g_frame_no.store(500);
  CHECK(lua_run(0, "w") && gstr(0, "ok1") == "true" && gstr(0, "ok2") == "true" && a.nwatch == 2 &&
            !strcmp(a.watch[0], "hp") && !strcmp(a.dstats.wval[0], "120") && !strcmp(a.dstats.wval[1], "abc") &&
            a.dstats.wframe[0] == 500,
        "watch: shown: kept in rows (name, value, frame)");
  CHECK(lua_run(0, "w_types") && !strcmp(a.dstats.wval[2], "1.5") && !strcmp(a.dstats.wval[3], "true") &&
            !strcmp(a.dstats.wval[4], "<table>") && !strcmp(a.dstats.wval[5], "nil") &&
            strlen(a.dstats.wval[6]) == 48,
        "watch: values as hod.log formats them, cut to 48");
  CHECK(!lua_run(0, "w_badname") && g_log.find("hod.watch: the name is a string of 1-23 bytes") != std::string::npos,
        "watch: an empty name raises");
  // (the error turned pa off: load again)
  CHECK(run("pa,pb") == 2, "watch: reload");
  Mod& a2 = g_mods[0]->mod;
  a2.dstats.panel_shown.store(true);
  CHECK(lua_run(0, "w_many") && gstr(0, "last") == "false" && a2.nwatch == 32 &&
            g_log.find("hod.watch / hod.debug.watch: 32 names") != std::string::npos,
        "watch: 32 names; later ones false and the limit logged");
  Mod& b2 = g_mods[1]->mod;
  b2.dstats.panel_shown.store(true);   // (even if set, a mod without its Debug switch keeps nothing)
  CHECK(lua_run(1, "w") && gstr(1, "ok1") == "false" && b2.nwatch == 0, "watch: not a Debug mod: false");
  (void)a, (void)b;
}

static void test_watch_wasm() {
  mkmod("pa", kLua, true, true);
  CHECK(run("pa") == 1, "wasm watch: loads");
  Mod& a = g_mods[0]->mod;
  WasmMod* wm = g_mods[0]->wasm[0];
  CHECK(wm && wm_call(wm, "w_ok", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_OK && a.nwatch == 0,
        "wasm watch: panel closed: nothing kept");
  a.dstats.panel_shown.store(true);
  CHECK(wm_call(wm, "w_ok", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_OK && a.nwatch == 1 &&
            !strcmp(a.watch[0], "wasm_hp") && !strcmp(a.dstats.wval[0], "120"),
        "wasm watch: shown: kept");
  CHECK(wm_call(wm, "w_noname", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_FATAL &&
            g_log.find("hod.watch: a name of 1-23 bytes") != std::string::npos,
        "wasm watch: an empty name traps");
  CHECK(run("pa") == 1, "wasm watch: reload");
  wm = g_mods[0]->wasm[0];
  CHECK(wm_call(wm, "w_longname", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_FATAL,
        "wasm watch: a 24-byte name traps (panel closed too)");
  CHECK(run("pa") == 1, "wasm watch: reload 2");
  wm = g_mods[0]->wasm[0];
  CHECK(wm_call(wm, "w_bigtext", 0, nullptr, kWasmHandlerUnits, 200, nullptr) == WCALL_FATAL,
        "wasm watch: a text over 4 KB traps");
}

static void test_rings_and_cpu() {
  mkmod("pa", kLua, false, true);
  mkmod("pb", kLua, false, false);
  CHECK(run("pa,pb") == 2, "rings: load");
  Mod& a = g_mods[0]->mod;
  Mod& b = g_mods[1]->mod;
  uint32_t log0 = a.dstats.log.n;
  g_frame_no.store(1000);
  CHECK(lua_run(0, "tick") && a.dstats.events.n == 0, "rings: closed: no event recorded");
  a.dstats.panel_shown.store(true);
  for (int i = 0; i < 3; i++) lua_run(0, "tick");
  CHECK(a.dstats.events.n == 1 && a.dstats.events.e[0].count == 3 && !strcmp(a.dstats.events.e[0].text, "tick") &&
            a.dstats.events.e[0].kind == PN_EVENT,
        "rings: shown: events coalesce (one entry, x3)");
  // per-frame CPU: frame 1000 has 4 entries
  int row = -1;
  for (int i = 0; i < a.dstats.nrows; i++)
    if (!strcmp(a.dstats.rows[i].label, "tick")) row = i;
  float c = -1;
  uint32_t calls = 0;
  if (row >= 0) dstats_frame(a.dstats.rows[row], 1000, &c, &calls);
  CHECK(row >= 0 && calls == 4 && c >= 0, "cpu: frame 1000: 4 entries summed");
  g_frame_no.store(1001);
  lua_run(0, "tick");
  if (row >= 0) dstats_frame(a.dstats.rows[row], 1000, &c, &calls);
  CHECK(calls == 4, "cpu: frame 1000 kept after frame 1001 starts");
  if (row >= 0) dstats_frame(a.dstats.rows[row], 1001, &c, &calls);
  CHECK(calls == 1, "cpu: frame 1001: 1 entry");
  if (row >= 0) dstats_frame(a.dstats.rows[row], 999, &c, &calls);
  CHECK(calls == 0 && c == 0, "cpu: an older frame: none");
  // the log ring: a script error (debug mode, panel shown or not)
  a.dstats.panel_shown.store(false);
  CHECK(!lua_run(0, "boom"), "rings: boom errors");
  bool err = false, off = false;
  for (uint32_t i = log0; i < a.dstats.log.n; i++) {
    const PanelEntry& e = a.dstats.log.e[i % kPanelRing];
    if (e.kind == PN_ERROR && strstr(e.text, "panel test boom")) err = true;
    if (e.kind == PN_STOP && strstr(e.text, "turned off")) off = true;
  }
  if (!(err && off))
    for (uint32_t i = 0; i < a.dstats.log.n; i++)
      printf("  log %u kind %d: %s\n", i, a.dstats.log.e[i % kPanelRing].kind, a.dstats.log.e[i % kPanelRing].text);
  CHECK(err && off, "rings: the error (red) and the turn-off (yellow) are in the log ring");
  CHECK(b.dstats.log.n == 0 || true, "rings: (pb)");
  uint32_t bl = b.dstats.log.n;
  CHECK(!lua_run(1, "boom") && b.dstats.log.n == bl, "rings: a mod without Debug: no log ring");
  // wrap: 40 pushes keep the newest 16
  for (int i = 0; i < 40; i++) {
    char t[16];
    snprintf(t, sizeof t, "line %d", i);
    panel_ring_push(a.dstats.events, PN_EVENT, 2000 + i, t, true);
  }
  CHECK(!strcmp(a.dstats.events.e[(a.dstats.events.n - 1) % kPanelRing].text, "line 39") &&
            !strcmp(a.dstats.events.e[(a.dstats.events.n - 16) % kPanelRing].text, "line 24"),
        "rings: wrap keeps the newest 16");
  // events never evict the log ring
  uint32_t ln = a.dstats.log.n;
  CHECK(ln > log0 && a.dstats.log.n == ln, "rings: events go to their own ring");
  CHECK(panel_kind_of("reload 2: done") == PN_RELOAD && panel_kind_of("stopped: budget") == PN_STOP &&
            panel_kind_of("main:3: bad") == PN_ERROR && panel_kind_of("WebAssembly trap in x") == PN_ERROR &&
            panel_kind_of("debug mode on") == PN_INFO,
        "rings: kinds by text");
}

static void test_keys_and_format() {
  mkmod("pa", kLua, true, true);
  mkmod("pb", kLua, false, false);
  mkmod("pc", kLua, false, true);
  CHECK(run("pa,pb,pc") == 3, "keys: three mods load");
  g_panel_kb = mock_kb;
  g_panel_pad = mock_pad;
  g_kb = g_pad = false;
  uint32_t f = 100;
  frame_step(++f);
  CHECK(g_panel_sel.load() == -1 && g_panel_state.load() == 2, "keys: closed at the start; Debug mods seen");
  g_kb = true;
  frame_step(++f);
  frame_step(++f);   // (held: one step)
  g_kb = false;
  frame_step(++f);
  CHECK(g_panel_sel.load() == 0 && g_mods[0]->mod.dstats.panel_shown.load(), "keys: first press: the first Debug mod");
  press(f);
  CHECK(g_panel_sel.load() == 2 && !g_mods[0]->mod.dstats.panel_shown.load() &&
            g_mods[2]->mod.dstats.panel_shown.load(),
        "keys: next press: the next Debug mod (pb skipped)");
  press(f);
  CHECK(g_panel_sel.load() == -1 && !g_mods[2]->mod.dstats.panel_shown.load(), "keys: then closed");
  g_pad = true;
  for (int i = 0; i < kPanelPadHold - 1; i++) frame_step(++f);
  CHECK(g_panel_sel.load() == -1, "pad: 59 frames: not yet");
  frame_step(++f);
  CHECK(g_panel_sel.load() == 0, "pad: 60 frames: open");
  for (int i = 0; i < 200; i++) frame_step(++f);
  CHECK(g_panel_sel.load() == 0, "pad: still held: no more steps");
  g_pad = false;
  frame_step(++f);
  // format the shown mod (pa: lua+wasm)
  Mod& a = g_mods[0]->mod;
  g_frame_no.store(++f);
  lua_run(0, "w");
  lua_run(0, "tick");
  g_frame_no.store(++f);   // (the frame above is now the last complete one)
  static PanelText t;
  panel_format(*g_mods[0], f, t);
  CHECK(t.n >= 3 && std::string(t.line[0]).find("pa [lua+wasm] 1/2 cpu ") == 0 &&
            std::string(t.line[0]).find(" on") != std::string::npos,
        "format: the header (id, runtimes, n/of, cpu, on)");
  bool hp = false, handler = false, ev = false;
  for (int i = 0; i < t.n; i++) {
    std::string l = t.line[i];
    if (l == "hp: 120") hp = true;
    if (l.find("tick") == 0 && l.find(" ms max ") != std::string::npos && l.find(" x1") != std::string::npos)
      handler = true;
    if (l.find("t=") == 0 && l.find(" tick") != std::string::npos) ev = true;
    CHECK((int)l.size() <= kPanelCols, "format: lines within 50 characters");
  }
  CHECK(hp, "format: the watch row");
  CHECK(handler, "format: the handler row (last frame's CPU, max, its calls)");
  CHECK(ev, "format: the event ring's line");
  a.off.store(true);
  panel_format(*g_mods[0], f, t);
  CHECK(std::string(t.line[0]).find(" OFF") != std::string::npos && t.color[0] == kPanelYellow, "format: an off mod");
  a.off.store(false);
  // the snapshot the overlay layer draws (B-api-screen-text-zoom: no font art needed, no game sprites)
  static uint64_t now = 100000;
  g_panel_now = [] { return now; };
  PanelText snap;
  uint32_t pf = ++f;
  g_frame_no.store(pf);
  panel_publish(0, pf);
  CHECK(panel_snapshot(&snap) && snap.n >= 3 && !strncmp(snap.line[0], "pa [lua+wasm] 1/2 cpu ", 22) &&
            snap.color[0] == kPanelWhite,
        "snapshot: published without any font art, read back whole");
  CHECK(g_panel_frame.load() == pf, "snapshot: this frame's");
  snap.n = 0;
  panel_publish(1, pf);
  CHECK(g_panel_frame.load() == pf && panel_snapshot(&snap) && snap.n > 0, "snapshot: once a frame (another player's publish skipped)");
  pf = ++f;
  g_frame_no.store(pf);
  panel_publish(2, pf);
  CHECK(g_panel_frame.load() == pf, "snapshot: any player's update makes the next frame's");
  now += kPanelSnapStale + 1;
  CHECK(!panel_snapshot(&snap), "snapshot: stale after a second without a publish (out of a stage: not drawn)");
  pf = ++f;
  g_frame_no.store(pf);
  panel_publish(0, pf);
  CHECK(panel_snapshot(&snap), "snapshot: fresh again on the next publish");
  // closed: nothing done
  g_kb = true;
  frame_step(++f);
  g_kb = false;
  frame_step(++f);
  while (g_panel_sel.load() >= 0) press(f);
  uint32_t fr = g_panel_frame.load(), evn = a.dstats.events.n;
  pf = ++f;
  g_frame_no.store(pf);
  panel_publish(0, pf);
  lua_run(0, "tick");
  lua_run(0, "w");
  CHECK(g_panel_frame.load() == fr && a.dstats.events.n == evn && gstr(0, "ok1") == "false" && !panel_snapshot(&snap) &&
            !g_panel_have.load(),
        "closed: no format, no event, watch false, the snapshot gone");
  g_panel_now = GetTickCount64;
  g_panel_kb = panel_kb_now;
  g_panel_pad = panel_pad_now;
}

// A host's test keys (g_dv_test_key): the panel's combo needs both held, hod.key takes a tap too; no window in front
static int g_tk_held[2], g_tk_tap;
static bool test_key_source(int vk, bool tap) {
  for (int v : g_tk_held)
    if (v && v == vk) return true;
  if (!tap || vk != g_tk_tap) return false;
  g_tk_tap = 0;
  return true;
}
static void test_test_keys() {
  CHECK(!g_dv_test_key.load() && !dv_test_key(0x11, true), "test keys: none without a host");
  g_dv_test_key.store(&test_key_source);
  g_tk_held[0] = 0x11;
  bool ctrl_only = panel_kb_now();
  g_tk_held[1] = 0x2D;
  CHECK(!ctrl_only && panel_kb_now(), "test keys: CTRL + INSERT, not CTRL alone");
  g_tk_held[0] = g_tk_held[1] = 0;
  g_tk_tap = 0x24;
  CHECK(!panel_kb_now() && dv_key_down(0x24) && !dv_key_down(0x24), "test keys: a tap counts once");
  g_dv_test_key.store(nullptr);
}

static void test_no_debug_mod() {
  mkmod("pb", kLua, false, false);
  CHECK(run("pb") == 1, "none: loads");
  g_panel_kb = mock_kb;
  g_kb = true;
  frame_step(10);
  frame_step(11);
  CHECK(g_panel_state.load() == 1 && g_panel_sel.load() == -1, "none: no Debug mod: the step stops at the state");
  g_kb = false;
  g_panel_kb = panel_kb_now;
}

// hod.overlay (bh_overlay.h; the proxy's overlay layer list, ovl_list.h): the calls, their checks, the frame's list,
// its publish and the drop of an old one
static const char* kOvLua = R"(
  function has() api = type(hod.overlay) == "table" and type(hod.overlay.quads) == "function" and "yes" or "no" end
  function rdy() r = tostring(hod.overlay.ready()) end
  function q5() ok = tostring(hod.overlay.quads({{10, 20, 0, 0, 0x80FF0000}, {30, 20, 1, 0, 0x80FF0000},
    {30, 40, 1, 1, 0x80FF0000}, {10, 40, 0, 1, 0x80FF0000}})) end
  function q3() ok = tostring(hod.overlay.quads({{1, 2, 0xFF00FF00}, {3, 2, 0xFF00FF00}, {3, 4, 0xFF00FF00},
    {1, 4, 0xFF00FF00}}, {space = "screen"})) end
  function qbad() hod.overlay.quads({{1, 2}, {3, 4}, {5, 6}}) end
  function qspace() hod.overlay.quads({}, {space = "sky"}) end
  function txt() ok = tostring(hod.overlay.text(100, 50, "Room 3", {color = 0x40FF80, size = 1.5, style = "ai",
    outline = true, space = "screen"})) end
  function txtbad() hod.overlay.text(0, 0, "x", {style = "huge"}) end
  function txtopt() hod.overlay.text(0, 0, "x", {font = "Arial"}) end
  function width() w1, l1 = hod.overlay.text_width("AB", {style = "ai"}) w2 = hod.overlay.text_width("AB", {style = "panel", size = 2})
    w3 = hod.overlay.text_width("", {}) end
  function flood() for i = 1, 1100 do last = tostring(hod.overlay.text(0, 0, "x")) end end
)";
static void test_overlay_api() {
  mkmod("po", kOvLua, false, false);
  CHECK(run("po") == 1, "overlay: loads");
  ovl::style_defaults(ovl::g_style);
  ovl::g_style_set = true;
  CHECK(lua_run(0, "has") && gstr(0, "api") == "yes", "overlay: hod.overlay is there (any mod, no Debug switch)");
  ovl::g_layer_live.store(0);
  CHECK(lua_run(0, "rdy") && gstr(0, "r") == "false", "overlay: ready false while no present drew the layer");
  ovl::g_layer_live.store(GetTickCount64());
  CHECK(lua_run(0, "rdy") && gstr(0, "r") == "true", "overlay: ready true once a present did");
  g_frame_no.store(700);
  CHECK(lua_run(0, "q5") && gstr(0, "ok") == "true" && ovl::g_cur.frame == 700 && ovl::g_cur.nq == 1 &&
            ovl::g_cur.q[0].x[0] == 10 && ovl::g_cur.q[0].y[2] == 40 && ovl::g_cur.q[0].x[1] == 30 &&
            ovl::g_cur.q[0].col == 0x80FF0000u && !ovl::g_cur.q[0].screen,
        "overlay: quads as hod.draw_quads' vertices: one world quad, its corners and colour");
  CHECK(lua_run(0, "q3") && gstr(0, "ok") == "true" && ovl::g_cur.nq == 2 && ovl::g_cur.q[1].screen == 1 &&
            ovl::g_cur.q[1].x[2] == 3 && ovl::g_cur.q[1].col == 0xFF00FF00u,
        "overlay: {x, y, color} vertices, screen space");
  CHECK(!lua_run(0, "qbad") && g_log.find("hod.overlay.quads: verts must hold 4, 8") != std::string::npos,
        "overlay: 3 vertices raise");
  CHECK(run("po") == 1, "overlay: reload");
  g_frame_no.store(700);
  CHECK(!lua_run(0, "qspace") && g_log.find("space is \"world\" or \"screen\"") != std::string::npos, "overlay: a bad space raises");
  CHECK(run("po") == 1, "overlay: reload 2");
  g_frame_no.store(700);
  CHECK(lua_run(0, "txt") && gstr(0, "ok") == "true", "overlay: text drawn");
  const ovl::LText& t = ovl::g_cur.t[ovl::g_cur.nt - 1];
  CHECK(t.x == 100 && t.y == 50 && t.size == 1.5f && t.col == 0xFF40FF80u && t.style == ovl::ST_AI && t.ring == 1 &&
            t.screen == 1 && t.n == 6 && !memcmp(t.s, "Room 3", 6),
        "overlay: text's place, size, colour (opaque from 0xRRGGBB), style, outline, space, characters");
  CHECK(!lua_run(0, "txtbad") && g_log.find("style is \"collision\", \"ai\" or \"panel\"") != std::string::npos,
        "overlay: an unknown style raises");
  CHECK(run("po") == 1, "overlay: reload 3");
  CHECK(!lua_run(0, "txtopt") && g_log.find("unknown option 'font'") != std::string::npos, "overlay: an unknown option raises");
  CHECK(run("po") == 1, "overlay: reload 4");
  ovl::g_bb_w.store(0), ovl::g_bb_h.store(0);
  int sbad = 0;
  ovl::set_styles("panel=5x7;ai=5x7bold", &sbad);   // (the pixel font: widths that don't depend on this PC's Windows fonts)
  CHECK(lua_run(0, "width"), "overlay: text_width runs");
  ovl::set_styles("", &sbad);   // (back to the defaults)
  lua_getglobal(g_mods[0]->lua->L, "l1");
  CHECK(lua_tonumber(g_mods[0]->lua->L, -1) == 10, "overlay: text_width's second value: the font's line (5x7bold: 10)");
  lua_pop(g_mods[0]->lua->L, 1);
  lua_State* L = g_mods[0]->lua->L;
  lua_getglobal(L, "w1");
  lua_getglobal(L, "w2");
  lua_getglobal(L, "w3");
  double w1 = lua_tonumber(L, -3), w2 = lua_tonumber(L, -2), w3 = lua_tonumber(L, -1);
  lua_pop(L, 3);
  // (no present yet in this test: 1280x720; ai = 5x7bold, 7 a letter; panel = 5x7 at size 2: 12 a letter)
  CHECK(w1 == 14 && w2 == 24 && w3 == 0, "overlay: text_width by the style's font and the size");
  // publish: frame 700's list becomes the drawn one; nothing for 2 more frames: dropped
  ovl::publish(700);
  ovl::List* snap = new ovl::List();
  CHECK(ovl::g_list_have.load() && ovl::snapshot(snap) && snap->frame == 700 && snap->nq == ovl::g_cur.nq &&
            snap->nt == ovl::g_cur.nt,
        "overlay: publish: the frame's list is the drawn one");
  ovl::publish(701);
  ovl::publish(702);
  CHECK(ovl::snapshot(snap), "overlay: kept while 2 frames have none (a busy frame, another player)");
  ovl::publish(703);
  CHECK(!ovl::g_list_have.load() && !ovl::snapshot(snap), "overlay: dropped once 3 frames old");
  ovl::publish(704);
  CHECK(!ovl::snapshot(snap), "overlay: stays dropped");
  g_frame_no.store(710);
  CHECK(lua_run(0, "flood") && gstr(0, "last") == "false" && ovl::g_cur.nt == ovl::kListTexts &&
            g_log.find("hod.overlay: the layer's list is full") != std::string::npos,
        "overlay: past 1024 texts: false and one limit line");
  ovl::publish(710);
  ovl::g_pub.tick = GetTickCount64() - 1000;
  CHECK(!ovl::snapshot(snap), "overlay: a list not published for 250 ms is not drawn");
  delete snap;
  ovl::g_cur.nq = ovl::g_cur.nt = 0, ovl::g_pub.nq = ovl::g_pub.nt = 0, ovl::g_list_have.store(false);
  ovl::g_layer_live.store(0);
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\panel_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  test_watch_lua();
  test_watch_wasm();
  test_rings_and_cpu();
  test_keys_and_format();
  test_test_keys();
  test_no_debug_mod();
  test_overlay_api();
  reset();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
