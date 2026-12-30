// Tests of the behaviour mod loader (tools/hodproxy/behaviour/bh_loader.h): HOD_BEHAVIOUR parsing, the manifest,
// Lua and WASM scripts from HOD_FEATURE_DATA\behaviour\<mod id>\, refusals and their memory going back.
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

static std::string g_root;   // out\loader_tmp (absolute)

static void write_file(const std::string& path, const void* data, size_t n) {
  FILE* f = fopen(path.c_str(), "wb");
  if (!f) {
    printf("cannot write %s\n", path.c_str());
    exit(2);
  }
  fwrite(data, 1, n, f);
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
  for (int i = 0; i < g_nmods; i++) {
    loaded_free(g_mods[i]);
  }
  g_nmods = 0;
  g_log.clear();
}

static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", (g_root + "\\").c_str());
  return load_mods(1, sink);
}

static LoadedMod* find(const char* id) {
  for (int i = 0; i < g_nmods; i++)
    if (!strcmp(g_mods[i]->mod.id, id)) return g_mods[i];
  return nullptr;
}

// (func) exported as hod_init with the given body (locals vector + code + end)
static std::vector<uint8_t> init_module(std::vector<uint8_t> body) {
  std::vector<uint8_t> m = {0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x04, 0x01, 0x60, 0x00, 0x00,
                            0x03, 0x02, 0x01, 0x00, 0x07, 0x0c, 0x01, 0x08, 'h',  'o',  'd',  '_',  'i',  'n',
                            'i',  't',  0x00, 0x00, 0x0a};
  m.push_back((uint8_t)(body.size() + 2));
  m.push_back(0x01);
  m.push_back((uint8_t)body.size());
  m.insert(m.end(), body.begin(), body.end());
  return m;
}

static void test_list() {
  CHECK(run("") == 0 && g_nmods == 0, "empty list loads nothing");
  CHECK(run("boot-check") == 0 && g_nmods == 0 && g_log.empty(), "boot-check alone loads nothing, says nothing");
  std::string d = mod_dir("plain");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run(" plain , boot-check,plain,Bad_Id,") == 1 && g_nmods == 1, "list: trimmed, duplicate once, bad id skipped");
  CHECK(logged("plain listed twice") && logged("\"Bad_Id\" is not a mod id"), "list: the skips are logged");
  CHECK(logged("plain loaded (Lua yes, 0 WebAssembly)") && logged("1 of 1 mods loaded"), "list: loaded line");
  CHECK(run("nosuchmod") == 0 && find("nosuchmod") && find("nosuchmod")->mod.off.load() &&
            logged("nosuchmod: not loaded: behaviour.txt missing"),
        "missing folder: off, logged");
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", "plain");
  SetEnvironmentVariableA("HOD_FEATURE_DATA", nullptr);
  CHECK(load_mods(1, sink) == 0 && logged("HOD_FEATURE_DATA not given"), "no data folder: nothing loads");
}

static void test_manifest() {
  Manifest m;
  char why[160];
  auto parse = [&](const char* t) { return manifest_parse(t, strlen(t), 1, &m, why, sizeof why); };
  CHECK(parse("# c\r\n\r\napi 1\r\n  lua a  \r\nwasm b\r\nlua c") && m.n == 3 && m.s[1].kind == SK_WASM &&
            !strcmp(m.s[0].id, "a") && !strcmp(m.s[2].id, "c"),
        "manifest: CRLF, comments, spaces, order");
  CHECK(!parse("lua a\napi 1\n") && strstr(why, "first line"), "manifest: api first");
  CHECK(!parse("api 2\nlua a\n") && strstr(why, "update the tools"), "manifest: newer api refused");
  CHECK(!parse("api 0\nlua a\n") && !parse("api x\nlua a\n") && !parse("api 1x\nlua a\n") && !parse("api\nlua a"),
        "manifest: bad api numbers");
  CHECK(!parse("api 99999999999999999999\nlua a\n"), "manifest: huge api number");
  CHECK(!parse("api 1\n") && strstr(why, "no scripts"), "manifest: no scripts");
  CHECK(!parse("") && strstr(why, "empty"), "manifest: empty");
  CHECK(!parse("api 1\nlua a\nlua a\n") && strstr(why, "twice"), "manifest: duplicate id");
  CHECK(!parse("api 1\nlua a\nwasm a\n"), "manifest: duplicate id across kinds");
  CHECK(!parse("api 1\nlua ../x\n") && !parse("api 1\nlua A\n") && !parse("api 1\nlua -a\n") &&
            !parse("api 1\nlua a.b\n") && !parse("api 1\nlua a b\n") && !parse("api 1\nlua\n"),
        "manifest: bad ids");
  CHECK(!parse("api 1\nlua aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"), "manifest: 41-char id");
  CHECK(parse("api 1\nlua aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"), "manifest: 40-char id");
  CHECK(!parse("api 1\njs a\n") && strstr(why, "unknown line"), "manifest: unknown kind");
  CHECK(!parse("api 1\nlua a\x01\n"), "manifest: control character");
  std::string many = "api 1\n";
  for (int i = 0; i < 16; i++) many += "lua s" + std::to_string(i) + "\n";
  CHECK(parse(many.c_str()) && m.n == 16, "manifest: 16 scripts");
  many += "lua s16\n";
#ifdef HOD_FORK_HOST
  for (int i = 17; i < 500; i++) many += "wasm s" + std::to_string(i) + "\n";
  CHECK(parse(many.c_str()) && m.n == 500 && m.s[499].kind == SK_WASM && !strcmp(m.s[499].id, "s499"), "manifest: 500 scripts (OpenHoD)");
#else
  CHECK(!parse(many.c_str()) && strstr(why, "more than 16"), "manifest: 17 scripts");
#endif
  std::string nul = "api 1\nlua a\n";
  nul[6] = 0;
  CHECK(parse("api 1\ncharacter hero 12 simon\ncharacter b-2 15 soma2\nlua a\n") && m.nchars == 2 &&
            !strcmp(m.chars[0].name, "hero") && m.chars[0].seat == 12 && !strcmp(m.chars[0].tmpl, "simon") &&
            m.chars[1].seat == 15 && !strcmp(m.chars[1].tmpl, "soma2"),
        "manifest: character lines (v0.23 B)");
  CHECK(!parse("api 1\ncharacter hero 11 simon\nlua a\n") && !parse("api 1\ncharacter hero 16 simon\nlua a\n") &&
            !parse("api 1\ncharacter Hero 12 simon\nlua a\n") && !parse("api 1\ncharacter hero 12 Simon\nlua a\n") &&
            !parse("api 1\ncharacter hero 12 1simon\nlua a\n") && !parse("api 1\ncharacter hero 12\nlua a\n") &&
            !parse("api 1\ncharacter hero 12 simon x\nlua a\n") && !parse("api 1\ncharacter hero 012 simon\nlua a\n") &&
            !parse("api 1\ncharacter hero +12 simon\nlua a\n") && !parse("api 1\ncharacter hero 12abc\nlua a\n") &&
            !parse("api 1\ncharacter hero 12 simonsimonsimonsi\nlua a\n"),
        "manifest: bad character lines (seat 12-15, names, template rule, extra words)");
  CHECK(!parse("api 1\ncharacter hero 12 simon\ncharacter hero 13 simon\nlua a\n") &&
            !parse("api 1\ncharacter a 12 simon\ncharacter b 12 simon\nlua a\n"),
        "manifest: a character name or seat twice");
  CHECK(!manifest_parse(nul.data(), nul.size(), 1, &m, why, sizeof why), "manifest: a NUL byte");
  // nocompile <id> (the manifest's "compile": "never", WASM_LOADTIME_COMPILE.md §13): a wasm line above it
  CHECK(parse("api 1\nlua a\nwasm b\nwasm c\nnocompile c\n") && m.n == 3 && !m.s[0].nocompile && !m.s[1].nocompile &&
            m.s[2].nocompile,
        "manifest: nocompile marks only its wasm script");
  CHECK(parse("api 1\nwasm b\n") && !m.s[0].nocompile, "manifest: no nocompile line: compiled tier allowed");
  CHECK(!parse("api 1\nlua a\nnocompile a\n") && strstr(why, "nocompile"), "manifest: nocompile on a Lua script");
  CHECK(!parse("api 1\nnocompile b\nwasm b\n") && strstr(why, "nocompile"), "manifest: nocompile before its wasm line");
  CHECK(!parse("api 1\nwasm b\nnocompile x\n") && !parse("api 1\nwasm b\nnocompile\n") &&
            !parse("api 1\nwasm b\nnocompile B\n") && !parse("api 1\nwasm b\nnocompile b c\n"),
        "manifest: nocompile naming no script, nothing, a bad id or two ids");
  CHECK(parse("api 1\nwasm b\nnocompile b\nnocompile b\n") && m.s[0].nocompile, "manifest: nocompile twice is harmless");
}

static void test_lua() {
  std::string d = mod_dir("two");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nlua util\n");
  write_text(d + "\\main.lua", "local u = require('util')\nresult = u.f(20)\n");
  write_text(d + "\\util.lua", "return {f = function(x) return x + 1 end}\n");
  CHECK(run("two") == 1, "lua: entry requires the second script");
  LoadedMod* m = find("two");
  bool ok = false;
  if (m && m->lua) {
    lua_State* L = m->lua->L;
    lua_getglobal(L, "result");
    ok = lua_tointeger(L, -1) == 21;
    lua_pop(L, 1);
  }
  CHECK(ok, "lua: the scripts ran");

  d = mod_dir("syntax");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "x = = 1\n");
  CHECK(run("syntax") == 0 && find("syntax")->mod.off.load() && logged("syntax: not loaded: a Lua script failed"),
        "lua: syntax error refused");
  CHECK(find("syntax")->lua == nullptr && find("syntax")->mod.mem.total.load() == 0, "lua: refusal frees the state");

  d = mod_dir("loop");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "while true do end\n");
  CHECK(run("loop") == 0 && find("loop")->mod.off.load(), "lua: endless load stopped and refused");

  d = mod_dir("missing");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nlua gone\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run("missing") == 0 && logged("gone.lua missing"), "lua: missing script file");

  d = mod_dir("binary");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", std::string("\x1bLua\x54\x00", 6));
  CHECK(run("binary") == 0 && find("binary")->mod.off.load(), "lua: precompiled chunk refused (text only)");

  d = mod_dir("big");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  std::string big(kLuaMaxBytes + 1, ' ');
  write_text(d + "\\main.lua", big);
  CHECK(run("big") == 0 && logged("main.lua too big"), "lua: over 1 MB refused");
  big.resize(kLuaMaxBytes);
  write_text(d + "\\main.lua", big);
  CHECK(run("big") == 1, "lua: exactly 1 MB loads");
}

static void test_wasm() {
  std::string d = mod_dir("wasmok");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\nlua main\n");
  write_text(d + "\\main.lua", "x = 1\n");
  std::vector<uint8_t> w = init_module({0x00, 0x0b});
  write_file(d + "\\beam.wasm", w.data(), w.size());
  CHECK(run("wasmok") == 1 && find("wasmok")->nwasm == 1 && logged("wasmok loaded (Lua yes, 1 WebAssembly)"),
        "wasm: module with hod_init + Lua loads");

  d = mod_dir("wasmtrap");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  w = init_module({0x00, 0x00, 0x0b});   // unreachable
  write_file(d + "\\beam.wasm", w.data(), w.size());
  CHECK(run("wasmtrap") == 0 && logged("hod_init failed"), "wasm: a trap in hod_init refuses the mod");
  CHECK(find("wasmtrap")->nwasm == 0 && find("wasmtrap")->mod.mem.total.load() == 0, "wasm: refusal frees it");

  // follow-up B: <id>.wasm.map is read (hod_init's trap then has a traceback naming file:line); a bad one is ignored
  d = mod_dir("wasmmap");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  write_file(d + "\\beam.wasm", w.data(), w.size());
  write_text(d + "\\beam.wasm.map", "{\"version\":3,\"sources\":[\"src/beam.c\"],\"mappings\":\"AAAA\"}");
  CHECK(run("wasmmap") == 0 && logged("beam.wasm.map: 1 rows, 1 files") && logged("traceback:") &&
            logged("beam.c:1"), "wasm: the source map names file:line in hod_init's traceback");
  d = mod_dir("wasmmapbad");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  std::vector<uint8_t> ok = init_module({0x00, 0x0b});
  write_file(d + "\\beam.wasm", ok.data(), ok.size());
  write_text(d + "\\beam.wasm.map", "not a map");
  CHECK(run("wasmmapbad") == 1 && logged("beam.wasm.map ignored: not JSON"), "wasm: a bad map is ignored, the mod loads");

  d = mod_dir("wasmloop");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  w = init_module({0x00, 0x03, 0x40, 0x0c, 0x00, 0x0b, 0x0b});   // loop br 0 end
  write_file(d + "\\beam.wasm", w.data(), w.size());
  CHECK(run("wasmloop") == 0 && logged("hod_init failed"), "wasm: endless hod_init stopped (gas or time)");

  d = mod_dir("wasmbad");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  w = init_module({0x00, 0x0b});
  w[4] = 0x02;   // version 2
  write_file(d + "\\beam.wasm", w.data(), w.size());
  CHECK(run("wasmbad") == 0 && logged("beam.wasm refused"), "wasm: invalid module refused");

  d = mod_dir("wasmnoinit");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  static const uint8_t add[] = {0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x07, 0x01, 0x60, 0x02, 0x7f,
                                0x7f, 0x01, 0x7f, 0x03, 0x02, 0x01, 0x00, 0x07, 0x07, 0x01, 0x03, 0x61, 0x64, 0x64,
                                0x00, 0x00, 0x0a, 0x09, 0x01, 0x07, 0x00, 0x20, 0x00, 0x20, 0x01, 0x6a, 0x0b};
  write_file(d + "\\beam.wasm", add, sizeof add);
  CHECK(run("wasmnoinit") == 1, "wasm: no hod_init is fine");

  d = mod_dir("wasmsig");
  write_text(d + "\\behaviour.txt", "api 1\nwasm beam\n");
  {   // hod_init(i32, i32) -> i32
    std::vector<uint8_t> m = {0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x07, 0x01, 0x60, 0x02,
                              0x7f, 0x7f, 0x01, 0x7f, 0x03, 0x02, 0x01, 0x00, 0x07, 0x0c, 0x01, 0x08, 'h',
                              'o',  'd',  '_',  'i',  'n',  'i',  't',  0x00, 0x00, 0x0a, 0x09, 0x01, 0x07,
                              0x00, 0x20, 0x00, 0x20, 0x01, 0x6a, 0x0b};
    write_file(d + "\\beam.wasm", m.data(), m.size());
  }
  CHECK(run("wasmsig") == 0 && logged("hod_init must take and return nothing"), "wasm: wrong hod_init signature");

  // a refused mod doesn't stop the next one
  CHECK(run("wasmtrap,two,wasmok") == 2 && logged("2 of 3 mods loaded"), "later mods load after a refusal");
  CHECK(find("two")->mod.index == 1 && find("wasmok")->mod.index == 2, "load order = list order");
}

// mod_init on memory that isn't zero, as the boot self-check's Mod on the stack (bh_engine.h self_check)
static void test_init_dirty() {
  Mod* m = static_cast<Mod*>(malloc(sizeof(Mod)));
  if (!m) return;
  memset(static_cast<void*>(m), 0xCC, sizeof(Mod));
  mod_init(*m, "dirty", 0, nullptr);
  CHECK(!m->nchars && !m->chars && !m->char_seats && !m->ngrants && !m->grants.p && !m->grants.n && !m->preloads.key.p,
        "init: characters, grants and preloads empty on dirty memory");
  if (!m->nchars) {
    LuaMod* lm = lm_new(m);
    CHECK(lm && lm->L, "init: a Lua state for it");
    lm_close(lm);
  }
  free(m);
}

static void test_motions() {
  Manifest m;
  char why[256];
  auto parse = [&](const char* t) { return manifest_parse(t, strlen(t), 1, &m, why, sizeof why); };
  CHECK(parse("api 1\nlua a\nmotion charlotte 45 53\nmotion charlotte 46 54\n") && m.nmotions == 2 &&
            !strcmp(m.motions[1].tmpl, "charlotte") && m.motions[1].action == 46 && m.motions[1].anim == 54,
        "motions: two lines");
  CHECK(!parse("api 1\nlua a\nmotion charlotte 45 53\nmotion charlotte 45 16\n") && strstr(why, "twice"),
        "motions: an action twice");
  CHECK(parse("api 1\nlua a\nmotion charlotte 45 53\nmotion yoko 45 40\n"), "motions: one action, two templates");
  const char* bad[] = {"motion charlotte 45\n", "motion charlotte 45 53 9\n", "motion Charlotte 45 53\n",
                       "motion charlotte -1 53\n", "motion charlotte 1024 53\n", "motion charlotte 45 65536\n",
                       "motion charlotte 0x2D 53\n", "motion charlotte 45 +53\n", "motion 45 53\n"};
  for (const char* b : bad) {
    std::string t = std::string("api 1\nlua a\n") + b;
    CHECK(!parse(t.c_str()) && strstr(why, "motion"), b);
  }
  std::string many = "api 1\nlua a\n";
  for (int i = 0; i < 16; i++) many += "motion charlotte " + std::to_string(i) + " 1\n";
  CHECK(parse(many.c_str()) && m.nmotions == 16, "motions: 16 lines");
  many += "motion charlotte 99 1\n";
#ifdef HOD_FORK_HOST
  for (int i = 100; i < 1000; i++) many += "motion charlotte " + std::to_string(i) + " 2\n";
  CHECK(parse(many.c_str()) && m.nmotions == 917 && m.motions[916].action == 999, "motions: 917 lines (OpenHoD)");
  manifest_free(&m);
#else
  CHECK(!parse(many.c_str()) && strstr(why, "more than 16"), "motions: 17 lines");
#endif

  // load: registered with the template; an unknown template, an action past the table and a second mod refused
  std::string d = mod_dir("mot1");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nmotion charlotte 45 53\nmotion charlotte 46 54\n");
  write_text(d + "\\main.lua", "x = 1\n");
  d = mod_dir("mot2");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nmotion charlotte 46 16\n");
  write_text(d + "\\main.lua", "x = 1\n");
  d = mod_dir("mot3");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nmotion nosuch 1 1\n");
  write_text(d + "\\main.lua", "x = 1\n");
  d = mod_dir("mot4");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nmotion charlotte 1000 1\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run("mot1,mot2,mot3,mot4") == 1 && logged("2 base-module motion(s) (hodmotions 1)"), "motions: mot1 loads");
  CHECK(logged("motion charlotte 46 is also another mod's") && logged("no character host template of that name") &&
            logged("past its motion table (268 entries)"), "motions: the three refusals logged");
  const charhost::Template* t = charhost::template_named("charlotte");
  int32_t id[16];
  uint32_t an[16];
  CHECK(base_motions_for(t, id, an, 16) == 2 && id[0] == 45 && an[0] == 53 && id[1] == 46 && an[1] == 54,
        "motions: mot1's two entries live");
  CHECK(base_motions_for(charhost::template_named("soma"), id, an, 16) == 0, "motions: none for another template");
  find("mot1")->mod.off.store(true);
  CHECK(base_motions_for(t, id, an, 16) == 0, "motions: an off mod's entries are not written");
  reset();
  CHECK(g_bmo_count.load() == 0, "motions: the records' drop empties the table");
  d = mod_dir("mot5");   // (refused after its motion lines went in, by its script: its claim goes with it)
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nmotion charlotte 47 5\n");
  write_text(d + "\\main.lua", "x = (\n");
  d = mod_dir("mot6");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\nmotion charlotte 47 6\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run("mot5,mot6") == 1 && !logged("motion charlotte 47 is also another mod's") &&
            base_motions_for(t, id, an, 16) == 1 && id[0] == 47 && an[0] == 6,
        "motions: a mod refused later claims nothing");
  reset();

  // the merge on one player's table
  uint32_t tab[268] = {};
  for (int i = 0; i < 268; i++) tab[i] = (uint32_t)i;
  tab[45] = 30, tab[46] = 29;
  auto rd = [&](int32_t i) { return tab[i]; };
  int writes = 0;
  auto wr = [&](int32_t i, uint32_t v) { tab[i] = v, writes++; };
  BaseMotionRec recs[2] = {};
  BaseMotionRec* r = base_motion_rec(recs, 2, 0x1000, 0xAAAA, 1);
  int32_t want[3] = {45, 46, 300};
  uint32_t to[3] = {53, 54, 1};
  CHECK(base_motion_apply(*r, 268, want, to, 3, rd, wr) == 2 && tab[45] == 53 && tab[46] == 54 && r->n == 2,
        "merge: written, an id past the table skipped");
  CHECK(base_motion_apply(*r, 268, want, to, 3, rd, wr) == 0, "merge: nothing again when the words hold");
  tab[46] = 29;   // (the game made a fresh copy behind the same address: written again, the old word kept)
  CHECK(base_motion_apply(*r, 268, want, to, 2, rd, wr) == 1 && tab[46] == 54, "merge: a changed word written again");
  CHECK(base_motion_apply(*r, 268, want, to, 1, rd, wr) == 1 && tab[46] == 29 && tab[45] == 53 && r->n == 1,
        "merge: an id no longer wanted gets its old word back");
  tab[45] = 77;   // (someone else's value now: not ours to undo)
  CHECK(base_motion_apply(*r, 268, want, to, 0, rd, wr) == 0 && tab[45] == 77 && r->n == 0,
        "merge: a word that no longer holds ours is left");
  BaseMotionRec* r2 = base_motion_rec(recs, 2, 0x2000, 0xAAAA, 2);
  CHECK(r2 != r && base_motion_rec(recs, 2, 0x1000, 0xAAAA, 3) == r, "rec: one per entity");
  BaseMotionRec* r3 = base_motion_rec(recs, 2, 0x3000, 0xAAAA, 4);
  CHECK(r3 == r2 && r3->entity == 0x3000 && r3->n == 0, "rec: a full table takes the oldest");
  r->n = 1, r->id[0] = 5;
  CHECK(base_motion_rec(recs, 2, 0x1000, 0xBBBB, 5) == r && r->n == 0, "rec: another module behind the address resets");
}

int main() {
  thread_init();
  if (!clock_calibrate()) return printf("no clock\n"), 2;
  char cwd[MAX_PATH];
  GetFullPathNameA("out\\loader_tmp", MAX_PATH, cwd, nullptr);
  g_root = cwd;
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_list();
  test_manifest();
  test_lua();
  test_wasm();
  test_init_dirty();
  test_motions();
  reset();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  if (g_fail) printf("--- log ---\n%s", g_log.c_str());
  return g_fail ? 1 : 0;
}
