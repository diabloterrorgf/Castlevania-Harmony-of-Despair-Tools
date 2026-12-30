// Many behaviour mods in one start (T-recomp-fork-behaviour-mod-caps): 200 mods with a script each, listed in
// behaviour\mods.txt (HOD_BEHAVIOUR=@mods.txt). Every mod's handlers run, also those of mod 64 and up; a busy lock
// queues the right mod's handlers and no other's; declared misses, stores, reloads and stage clears reach every mod;
// the sets of mods that hear an event (bh_heard.h) say the same as a walk over all mods, after each of these; a chain
// built inside a handler's game call leaves the outer one alone. Then what idle mods cost a frame (printed only).
// Run from tools\hodproxy\tests\harness (opens out\evmod.wasm, writes out\manymods_tmp).
#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <map>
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
static SRWLOCK g_log_lk = SRWLOCK_INIT;
static void sink(const char* line) {
  AcquireSRWLockExclusive(&g_log_lk);
  g_log += line;
  g_log += "\n";
  ReleaseSRWLockExclusive(&g_log_lk);
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }
static size_t count_of(const char* s) {
  size_t n = 0;
  for (size_t p = 0; (p = g_log.find(s, p)) != std::string::npos; p++) n++;
  return n;
}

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
  for (int i = 0; i < g_nmods; i++) {
    loaded_free(g_mods[i]);
  }
  g_nmods = 0;
  g_log.clear();
  g_frame_no = 0;
  g_frame_done = 0;
  g_tick_acc = 0;
  reload_reset();
}
static int run(const char* list) {
  reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  return load_mods(kApiVersion, sink);
}
static LoadedMod* find(const char* id) {
  for (int i = 0; i < g_nmods; i++)
    if (!strcmp(g_mods[i]->mod.id, id)) return g_mods[i];
  return nullptr;
}
static lua_Integer gint(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  lua_Integer v = lua_tointeger(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static int32_t wi(LoadedMod* m, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}
// One game frame: the stage task's update (the mark), then n players' updates of dt seconds
static void frame(double dt, int players = 2) {
  ev_frame_mark();
  for (int p = 0; p < players; p++) ev_player_update(dt);
}

static const int kMany = 200;
static std::string many_id(int i) {
  char s[16];
  snprintf(s, sizeof s, "many-%03d", i);
  return s;
}
// behaviour\mods.txt with the given text, and a start that reads it
static int run_list(const std::string& text) {
  CreateDirectoryA((g_root + "\\behaviour").c_str(), nullptr);
  write_text(g_root + "\\behaviour\\mods.txt", text);
  return run("@mods.txt");
}
// The sets say what a walk over every mod's handlers and declared misses says, for every event
static bool heard_right(const char* when) {
  std::string why;
  bool ok = heard_check(&why);
  if (!ok) printf("  %s: %s\n", when, why.c_str());
  return ok;
}

static const char kManyLua[] = R"(
  frames, ticks, starts, mine, casts, items, timer, marks = 0, 0, 0, 0, 0, 0, 0, 0
  hod.on('frame', function(p, d) frames = frames + 1 end)
  hod.on('frame', function(p, d) mine = mine + 1 end, {filter = {player = true}})
  hod.on('tick', function(p, d) ticks = ticks + 1 end)
  hod.on('cast', function() casts = casts + 1 end, {filter = {kind = 6}})
  hod.on('stage_start', function()
    starts = starts + 1
    hod.on('remove', function() end)
    hod.every(1/60, function() timer = timer + 1 end)
  end)
)";

static bool many_setup() {
  std::string list;
  FILE* f = fopen("out\\evmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  for (int i = 0; i < kMany; i++) {
    std::string d = mod_dir(many_id(i).c_str());
    bool wasm = i % 10 == 9;
    write_text(d + "\\behaviour.txt", wasm ? "api 1\ndebug 1\nlua main\nwasm ev\n" : "api 1\ndebug 1\nlua main\n");
    write_text(d + "\\main.lua", i == 150 ? std::string(kManyLua) +
                                                "hod.on('cast', function() end, {miss = 'refuse', filter = {kind = 2}})\n"
                                          : std::string(kManyLua));
    if (wasm) write_file(d + "\\ev.wasm", w.data(), n);
    list += many_id(i) + "\r\n";
  }
  return n > 0 && run_list(list) == kMany && g_nmods == kMany;
}

static void test_list_file() {
  std::string d = mod_dir("one");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run_list("\xEF\xBB\xBFone\n\n one \nBad_Id") == 1 && g_nmods == 1 && logged("one listed twice") &&
            logged("\"Bad_Id\" is not a mod id"),
        "list file: a line each, blanks and a byte order mark skipped, no last line end needed");
  CHECK(run_list("") == 0 && g_nmods == 0, "list file: empty, no mods");
  DeleteFileA((g_root + "\\behaviour\\mods.txt").c_str());
  CHECK(run("@mods.txt") == 0 && g_nmods == 0 && logged("mods.txt") && logged("no mods loaded"),
        "list file: missing, said in the log");
  CHECK(run("@other.txt") == 0 && g_nmods == 0 && logged("no mods loaded"), "list file: only mods.txt is one");
  std::string longv;
  for (int i = 0; i < 300; i++) longv += "nosuch-" + std::to_string(i) + ",";
  CHECK(run((longv + "one").c_str()) == 1 && g_nmods == 301 && find("one") && !find("one")->mod.off.load(),
        "the comma form: over 2047 characters, 301 mods");
}

static void test_many() {
  if (!many_setup()) {
    CHECK(false, "many: 200 mods load");
    for (int i = 0; i < g_nmods; i++)
      if (g_mods[i]->mod.off.load()) printf("  off: %s\n", g_mods[i]->mod.id);
    printf("%.2000s\n", g_log.c_str());
    return;
  }
  CHECK(true, "many: 200 mods load");
  CHECK(heard_right("after the load"), "many: the sets after the load");
  ev_stage_enter(); ev_stage_start();
  CHECK(heard_right("after stage_start"), "many: the sets after stage_start");
  auto upd = [](double dt) {
    ev_frame_mark();
    ev_before_update(dt, 0x1000, 0);
    ev_player_update(dt, 0x1000, 0);
  };
  auto all = [](const char* name, lua_Integer want) {
    int bad = 0;
    for (int i = 0; i < g_nmods; i++) {
      lua_Integer v = gint(g_mods[i], name);
      if (v != want && !bad++) printf("  %s: %s is %lld, not %lld\n", g_mods[i]->mod.id, name, (long long)v, (long long)want);
    }
    return !bad;
  };
  for (int i = 0; i < 3; i++) upd(1.0 / 60);
  CHECK(all("starts", 1) && all("frames", 3) && all("ticks", 3) && all("timer", 3), "many: every mod's handlers and timers run");
  CHECK(all("mine", 3), "many: every mod's player handler runs");
  int wasm_ok = 0;
  for (int i = 9; i < kMany; i += 10) wasm_ok += wi(g_mods[i], "frames") == 3;
  CHECK(wasm_ok == kMany / 10, "many: every WebAssembly handler runs");

  // busy locks at mods 70 and 130: theirs are queued and run at the next drain, nobody else's twice
  g_mods[70]->mod.lock.owner.store(1), g_mods[130]->mod.lock.owner.store(1);
  upd(1.0 / 60);
  g_mods[70]->mod.lock.owner.store(0), g_mods[130]->mod.lock.owner.store(0);
  CHECK(gint(g_mods[70], "frames") == 3 && gint(g_mods[130], "frames") == 3 && gint(g_mods[6], "frames") == 4 &&
            gint(g_mods[2], "frames") == 4 && gint(g_mods[199], "frames") == 4,
        "many: a busy mod 70 and 130 wait, the others run");
  upd(1.0 / 60);
  for (int i = 0; i < 3; i++) ev_menu(0, -1);
  CHECK(all("frames", 5) && all("mine", 5), "many: the queued runs reach mods 70 and 130 only");

  // a cast: every mod's filter; a busy mod 150 gives its declared miss
  ev_cast(0x1000, 0, 6, 5, 1);
  CHECK(all("casts", 1), "many: a cast reaches every mod");
  g_mods[150]->mod.lock.owner.store(1);
  uint8_t busy = ev_cast(0x1000, 0, 2, 5, 1);
  g_mods[150]->mod.lock.owner.store(0);
  CHECK(busy == CAST_REFUSE, "many: mod 150's declared miss");

  // a reload gives mod 190 an event nobody had and takes another away
  std::string d = g_root + "\\behaviour\\" + many_id(190);
  CHECK(!ev_has(EV_EQUIP), "many: nobody hears equip");
  write_text(d + "\\main.lua", "rooms, frames = 0, 0\nhod.on('equip', function() rooms = rooms + 1 end)\n");
  write_text(g_root + "\\behaviour\\reload.txt", many_id(190) + " 1 stage\n");
  ev_stage_end();
  CHECK(heard_right("after stage_end"), "many: the sets after the stage clear");
  ev_stage_enter(); ev_stage_start();
  CHECK(ev_has(EV_EQUIP) && heard_right("after the reload"), "many: the sets after a reload");
  upd(1.0 / 60);
  CHECK(gint(g_mods[190], "frames") == 0 && gint(g_mods[189], "frames") == 6, "many: the reloaded mod lost its frame handler");
  write_text(d + "\\main.lua", "this is not lua\n");
  write_text(g_root + "\\behaviour\\reload.txt", many_id(190) + " 2 stage\n");
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  CHECK(ev_has(EV_EQUIP) && heard_right("after the rollback"), "many: a reload that fails keeps the last good version's events");

  // a mod that fails is heard no more
  lua_getglobal(g_mods[190]->lua->L, "rooms");
  lua_pop(g_mods[190]->lua->L, 1);
  g_mods[190]->mod.off.store(true);
  CHECK(!ev_has(EV_EQUIP), "many: an event only an off mod hears has nobody");
  g_mods[190]->mod.off.store(false);
  ev_stage_end();
  reset();
}

// A handler's game call that fires another event on the same thread: the inner chain must leave the outer one alone
static int g_nest_depth;
static int nest_cast(lua_State*) {
  if (g_nest_depth++ == 0) ev_item_use(0x1000, 0, 13, 9, true);
  g_nest_depth--;
  return 0;
}
static void test_nested() {
  std::string list;
  for (int i = 0; i < 80; i++) {
    std::string id = "nest-" + std::to_string(100 + i), d = mod_dir(id.c_str());
    write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
    write_text(d + "\\main.lua",
               "casts, items = 0, 0\n"
               "hod.on('cast', function() casts = casts + 1 if nest then nest() end end)\n"
               "hod.on('item_use', function() items = items + 1 end, {order = -5})\n"
               "hod.on('item_use', function() items = items + 1 end, {order = 5})\n");
    list += id + "\n";
  }
  CHECK(run_list(list) == 80, "nested: 80 mods load");
  for (int i = 0; i < g_nmods; i++) {
    lua_pushcfunction(g_mods[i]->lua->L, nest_cast);
    lua_setglobal(g_mods[i]->lua->L, "nest");
  }
  ev_stage_enter(); ev_stage_start();
  ev_frame_mark();
  ev_player_update(1.0 / 60, 0x1000, 0);
  ev_cast(0x1000, 0, 6, 5, 1);
  int casts = 0;
  for (int i = 0; i < g_nmods; i++) casts += gint(g_mods[i], "casts") == 1;
  CHECK(casts == 80, "nested: an event fired inside a handler leaves the outer chain whole");
  if (casts != 80) printf("  %d of 80 mods ran once\n", casts);
  ev_stage_end();
  reset();
}

// Names, descriptions, menu values, claims and added rows of 200 mods: more than the 256 menu rows, 512 added rows and
// 32 hits of one rule there were
static std::string shown(uint32_t item) {
  uint32_t id = 0;
  if (!menu_item_name(item, &id)) return "<none>";
  if ((id & 0xFFFF0000u) != kNameTextBase) return "id " + std::to_string(id);
#ifdef HOD_FORK_HOST
  std::string own;
  if (menu_own_text(id & 0xFFFF, 4096, &own)) return own;
#endif
  char t[kItemNameBytes + 1];
  menu_name_text(id & 0xFFFF, t, sizeof t);
  return t;
}
static void test_rows() {
  std::string list;
  for (int i = 0; i < kMany; i++) {
    std::string id = "rows-" + std::to_string(100 + i), d = mod_dir(id.c_str()), n = std::to_string(i);
    std::string man = "api 1\nlua main\n";
#ifdef HOD_FORK_HOST
    const bool two = i % 2 == 1;   // (every second one an api 2 mod: texts of its own)
    if (two) {
      man = "api 2\nlua main\ndata items\n";
      write_text(d + "\\items.json", "{\"skill\": {\"kind\": \"consumable\", \"type\": 13, \"index\": " + std::to_string(500 + i) +
                                          ", \"id\": " + std::to_string(3000 + i) + ", \"cast\": 0},\n"
                                          "\"shared\": {\"kind\": \"consumable\", \"type\": 13, \"index\": 499, \"id\": 2999, \"cast\": 0}}\n");
    }
#else
    const bool two = false;
#endif
    for (int k = 0; k < 3; k++)
      man += "row 6 " + std::to_string(1000 + i * 3 + k) + "\nitem 13 " + std::to_string(1000 + i * 3 + k) + "\n";
    write_text(d + "\\behaviour.txt", man);
    std::string lua = "local n = " + n + "\n";
    if (two)
      lua += "ok = hod.item_name('skill', 'Skill ' .. n) and hod.item_text('skill', 'What skill ' .. n .. ' does') and\n"
             "  hod.item_name('shared', 'Mod ' .. n)\n";
    else
      lua += "ok = hod.item_name(3000 + n, 'Skill ' .. n) and hod.item_text(3000 + n, 70000 + n) and\n"
             "  hod.item_name(2999, 'Mod ' .. n)\n";
    lua += "ok = ok and hod.menu_value('str', {add = 1}) and hod.menu_value('lck', n)\n"
           "ok = ok and (n % 2 == 1 or\n"
           "  hod.claim_skill{kind = 6, index = 5, result = n == 198 and 'refuse' or 'handled', order = -n} ~= nil)\n";
    write_text(d + "\\main.lua", lua);
    list += id + "\n";
  }
  bool loaded = run_list(list) == kMany;
  CHECK(loaded, "rows: 200 mods with three added rows of both kinds load");
  if (!loaded) return (void)printf("%.3000s\n", g_log.c_str());
  int ok = 0, owners = 0, names = 0, texts = 0;
  for (int i = 0; i < kMany; i++) {
    lua_getglobal(g_mods[i]->lua->L, "ok");
    ok += lua_toboolean(g_mods[i]->lua->L, -1);
    lua_pop(g_mods[i]->lua->L, 1);
    for (int k = 0; k < 3; k++)
      owners += rules_row_owner(6, 1000 + i * 3 + k) == i && item_row_owner(13, 1000 + i * 3 + k) == i;
  }
  CHECK(ok == kMany, "rows: every mod's names, texts, values and claim are taken");
  CHECK(owners == kMany * 3, "rows: every added row has its owner");
  for (int i = 0; i < kMany; i += 2) {
    int32_t a = 0, b = 0;
    names += shown(3000 + i) == "Skill " + std::to_string(i);
    texts += menu_item_get(MI_TEXT, 3000 + i, &a, &b) && a == 70000 + i;
  }
  CHECK(names == 100 && texts == 100, "rows: the name and the description of every other mod");
#ifdef HOD_FORK_HOST
  names = texts = 0;
  for (size_t r = 0; r < g_mitems.size(); r++) {   // (each own text by its row, as the text lookup asks)
    const MenuItemEntry& m = g_mitems[r];
    std::string own, n = std::to_string(m.mod ? m.mod->index : 0);
    if (!m.mod || m.own.empty() || !menu_own_text((uint32_t)r, 4096, &own)) continue;
    names += m.kind == MI_NAME && own == "Skill " + n && shown(m.item) == own;
    texts += m.kind == MI_TEXT && own == "What skill " + n + " does";
  }
  CHECK(names == 100 && texts == 100, "rows: the api 2 mods' own names and descriptions");
#endif
  CHECK(shown(2999) == "Mod 199", "rows: the last mod in load order names a shared item");
  g_mods[199]->mod.off.store(true);
  CHECK(shown(2999) == "Mod 198", "rows: ... off, the one before it");
  g_mods[199]->mod.off.store(false);
  float w[kMenuValueWords] = {};
  uint32_t touched = 0;
  w[7] = 10;
  CHECK(menu_value_apply(3, w, &touched) && w[7] == 10 + kMany && w[11] == 199, "rows: 400 menu values, in load order");
  uint8_t ans = 0;
  float mp = 0;
  CHECK(ev_claims(6, 5, 0, &ans, &mp) && ans == CR_REFUSE, "rows: of 100 claims on one skill the first in order answers");
  // a mod record going takes its rows along, and they are used again
  const size_t size = g_mitems.size();
  const int used = g_mitems_n.load();
  menu_items_drop(&g_mods[10]->mod);
  CHECK(shown(3010) == "<none>" && shown(3012) == "Skill 12" && g_mitems_n.load() == used - 5, "rows: a mod's rows go with it");
  bool again = true;
  for (int i = 0; i < 5; i++) again = again && menu_item_set(&g_mods[10]->mod, MI_FOOTER, (MenuItemKey)(100 + i), false, i, i);
  CHECK(again && g_mitems.size() == size, "rows: freed rows are used again");
  // the text ids' 65536 rows: past them a string is refused, a row without one is not; off mods make room
  const Mod* m = &g_mods[0]->mod;

  for (uint32_t v = 0; g_mitems.size() < kMenuTextRows; v++)
    menu_item_set(m, (uint8_t)(MI_FOOTER + 10 + (v >> 13)), (MenuItemKey)(v & 0x1FFF), false, 1, 1);
  CHECK(menu_item_set(m, MI_FOOTER, 7000, false, 8, 9) && g_mitems.size() == kMenuTextRows + 1,
        "rows: past 65536 a row without a string is taken");
  CHECK(!menu_item_set(m, MI_NAME, 7001, false, 0, 1, "x", 1) && shown(7001) == "<none>", "rows: ... a string is refused");
  g_mods[20]->mod.off.store(true);
  CHECK(menu_item_set(m, MI_NAME, 7001, false, 0, 1, "x", 1) && shown(7001) == "x" && shown(3012) == "Skill 12",
        "rows: ... until a mod that is off gives up its own");
  int32_t a = 0, b = 0;
  CHECK(menu_item_set(m, MI_NAME, 7000, false, 5, 0) && menu_item_get(MI_FOOTER, 7000, &a, &b) && a == 8 && b == 9,
        "rows: the others stay as they were");
  reset();
  CHECK(g_mitems_n.load() == 0 && shown(7001) == "<none>", "rows: none left after the mods go");
}

#ifdef HOD_FORK_HOST
// One character's own data (T-recomp-fork-nolimit-char-data): it ended at 4 held rules, 8 hurt rules, 8 borrowed moves,
// 8 mechanics, 32 commands and 128 motions, a mod at 16 textures
static void test_full_char() {
  const std::string d = mod_dir("fullchar");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata assets\ndata characters\ndata moves\ndata cmds\n"
                                    "character hero 000000aa-0000-4000-8000-0000000000cc simon\n");
  auto list = [](int n, auto each) {
    std::string s;
    for (int i = 0; i < n; i++) s += (i ? ", " : "") + each(i);
    return s;
  };
  auto num = [](int v) { return std::to_string(v); };
  const std::string held = list(300, [&](int i) {   // (60 for each of five states, each with its own two motions)
    return "{\"state\": " + num(i / 60 + 2) + ", \"release\": 1, \"swing\": " + num(i % 60 * 2) + ", \"motion\": " +
           num(i % 60 * 2 + 1) + ", \"button\": \"whip\"}";
  });
  const std::string hurt = list(200, [&](int i) {
    return i < 199 ? "{\"kind\": " + num(i % 13 + 1) + ", \"from\": " + num(i % 14 + 2) + ", \"state\": " + num(i % 20 + 2) + "}"
                   : "{\"native\": 27, \"state\": 35}";
  });
  const std::string borrow = list(16, [&](int i) {
    return "{\"name\": \"b" + num(i) + "\", \"from\": \"charlotte\", \"state\": " + num(i + 5) + "}";
  });
  std::string mech = "{\"from\": \"julius\", \"group\": \"whip_alt\"}";
  int nmech = 1;
  for (int i = 0; i < charhost::kNumGroups; i++)   // (the groups that cast need no borrowed move)
    if (charhost::kGroups[i].start == charhost::GroupStart::casts)
      mech += std::string(", {\"from\": \"") + charhost::kGroups[i].donor + "\", \"group\": \"" + charhost::kGroups[i].name + "\"}", nmech++;
  write_text(d + "\\characters.json", "{\"hero\": {\"host\": \"simon\", \"motions\": \"moves\", \"commands\": \"cmds\", \"held\": [" + held +
                                          "], \"hurt\": [" + hurt + "], \"borrow\": [" + borrow + "], \"mechanics\": [" + mech + "]}}");
  const charhost::Template& t = *charhost::template_named("simon");
  const int nmo = t.motion_count + t.nfree;
  write_text(d + "\\moves.json", "{" + list(nmo, [&](int i) {
    return i < t.nfree ? "\"new" + num(i) + "\": {\"anim\": " + num(i) + "}"
                       : "\"old" + num(i - t.nfree) + "\": {\"action\": " + num(i - t.nfree) + ", \"anim\": 7}";
  }) + "}");
  write_text(d + "\\cmds.json", "{\"martial_query\": [" + list(64, [&](int i) {
    return "{\"command\": " + num(i) + ", \"art\": " + num(100 + i) + ", \"type\": 9}";
  }) + "]}");
  write_text(d + "\\assets.json", "{\"textures\": {" + list(100, [&](int i) {
    return "\"t" + num(i) + "\": {\"path\": \"data/opd/skill/p_tx" + num(i / 16) + ".opd\", \"frame\": " + num(i % 16) + "}";
  }) + "}}");
  write_text(d + "\\main.lua", R"(
    n = 0
    for i = 0, 99 do local s, f = hod.texture('t' .. i) if s == i // 16 + 1 and f == i % 16 then n = n + 1 end end
    for i = 1, 20 do hod.hurt_rule{character = 'hero', native = 28, state = 34} end
  )");
  const bool on = run_list("fullchar\n") == 1;
  CHECK(on, "full character: it loads");
  if (!on) return (void)printf("%.3000s\n", g_log.c_str());
  LoadedMod* m = g_mods[0];
  const HostChar& c = m->mod.chars[0];
  CHECK(gint(m, "n") == 100 && m->mod.ntex == 100, "full character: 100 textures");
  CHECK(c.nheld == 300 && c.held[299].state == 6 && c.held[299].motion == 119 && c.nborrow == 16 && c.borrow[15].slot == 0 && c.nmech == nmech,
        "full character: 300 held rules, 16 borrowed moves, every group that casts");
  CHECK(c.nmotions == nmo && nmo > 300 && c.ncmd == 64 && c.cmd[63].art == 163, "full character: every motion and command");
  bool ids = true;
  for (int i = 0; i < nmo; i++) ids = ids && c.motions[i].id == (i < t.nfree ? (int)t.free_motions[i] : i - t.nfree);
  CHECK(ids, "full character: each motion's id");
  CHECK(c.nhurt == 220 && char_hurt_rules(c, 0, 27, 3) == 35 && char_hurt_rules(c, 0, 28, 3) == 34 &&
            char_hurt_rules(c, 2, 0, 2) == 16 && char_hurt_rules(c, 1, 0, 2) == 2,
        "full character: 220 hurt rules, the last ones answer too");
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 3; i++) frame(1.0 / 60);
  ev_stage_end();
  CHECK(!m->mod.off.load(), "full character: still on after a stage");
  reset();
}
// One frame's draws (T-recomp-fork-nolimit-frame-draws): 512 pictures and 2,048 corners a player and mod, 16,384 quads and
// 1,024 texts for all mods' overlay
static void test_big_draws() {
  const std::string d = mod_dir("draws");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run_list("draws\n") == 1, "draws: loaded");
  Mod& m = g_mods[0]->mod;
  DrawList& list = m.draws[0];
  int queued = 0;
  for (int f = 1; f <= 5; f++) {   // (every buffer grows; each frame starts again)
    g_frame_no = (uint32_t)f;
    queued = 0;
    for (int i = 0; i < 5000; i++) queued += draw_queue(m, &list, draw_cmd(3, (uint32_t)i % 7, i, f));
    for (int i = 0; i < 1000; i++) {
      QuadVert v[8] = {};
      for (int k = 0; k < 8; k++) v[k].x = (float)(i * 8 + k), v[k].color = (uint32_t)f;
      queued += draw_queue(m, &list, draw_cmd(4, 0, 0, 0), v, 8);
    }
    ev_draws_publish(0);
  }
  struct Seen {
    int n = 0, corners = 0;
    bool right = true;
  } seen;
  auto sink = [](void* ud, const DrawCmd& c, const QuadVert* v) {
    Seen& s = *(Seen*)ud;
    if (c.kind == 1)
      for (uint32_t k = 0; k < c.quad_count; k++) s.right = s.right && v[k].x == (float)s.corners++ && v[k].color == 5;
    else s.right = s.right && c.x == (float)s.n && c.y == 5;
    s.n++;
  };
  ev_owner_draws(0, 1, sink, &seen);
  CHECK(queued == 6000 && seen.n == 6000 && seen.corners == 8000 && seen.right, "draws: 6,000 draws and 8,000 corners reach the owner draw");
  int added = 0;
  static ovl::LQuad q[4];
  for (int i = 0; i < 10000; i++) {
    for (int k = 0; k < 4; k++) q[k].x[0] = (float)(i * 4 + k);
    added += ovl::add_quads(77, q, 4) * 4;
  }
  for (int i = 0; i < 3000; i++) {
    ovl::LText t = {};
    t.x = (float)i;
    added += ovl::add_text(77, t);
  }
  ovl::publish(77);
  static ovl::List out;
  bool right = ovl::snapshot(&out) && out.nq == 40000 && out.nt == 3000 && added == 43000;
  for (int i = 0; right && i < 40000; i++) right = out.q[i].x[0] == (float)i;
  for (int i = 0; right && i < 3000; i++) right = out.t[i].x == (float)i;
  CHECK(right, "draws: 40,000 overlay quads and 3,000 texts reach the layer");
  ovl::publish(200);
  reset();
}
// The small tables all mods share (bh_grow.h; T-recomp-fork-nolimit-shared-small): each held 64 or 256 rows for every mod
// together. 200 mods fill each of them past that, and every row is found again
static uint8_t g_tab_ovl[256][256];
static int tab_cell(uint8_t*, int op, int32_t cx, int32_t cy, uint32_t* stamp) {
  const uint8_t code = (uint8_t)(op >> 8);
  const bool on = cx >= 0 && cy >= 0 && cx < 256 && cy < 256;
  op &= 0xFF;
  if (op == SOLID_READ) return on ? g_tab_ovl[cy][cx] : 3;
  if (!on) return 0;
  if (op == SOLID_FILL) return g_tab_ovl[cy][cx] ? 0 : (g_tab_ovl[cy][cx] = code, *stamp = 1, 1);
  if (g_tab_ovl[cy][cx] != code) return 0;
  if (op == SOLID_CLEAR) g_tab_ovl[cy][cx] = 0;
  return 1;
}
// One mod's own lists, each held at 64 rows (32 data files, 32 spawn lines): a big item pack passes them alone
static void test_big_mod() {
  const std::string d = mod_dir("bigmod");
  std::string man = "api 1\nlua main\n";
  for (int i = 0; i < 100; i++) {
    man += "data d" + std::to_string(i) + "\nspawn enemy" + std::to_string(i) + "\n";
    write_text(d + "\\d" + std::to_string(i) + ".json", "{\"n\": " + std::to_string(i) + "}");
  }
  for (int i = 0; i < 1000; i++) man += "row 1 " + std::to_string(2000 + i) + "\nitem 13 " + std::to_string(2000 + i) + "\n";
  write_text(d + "\\behaviour.txt", man);
  write_text(d + "\\main.lua", R"(
    n, sum = 0, 0
    for i = 0, 499 do
      if hod.claim_skill{kind = 1, index = 2000 + i, result = 'handled'} then n = n + 1 end
      if hod.claim_skill{kind = 5, index = i, result = 'refuse'} then n = n + 1 end
    end
    for i = 0, 99 do sum = sum + hod.data('d' .. i).n end
  )");
  const bool loaded = run_list("bigmod\n") == 1;
  CHECK(loaded, "big mod: 1,000 rows of each kind, 100 data files and 100 spawn lines load");
  if (!loaded) return (void)printf("%.3000s\n", g_log.c_str());
  LoadedMod* m = g_mods[0];
  CHECK(gint(m, "n") == 1000 && gint(m, "sum") == 4950, "big mod: its claims and data files");
  CHECK(m->mod.rules.claims.n == 1500 && rules_row_owner(1, 2999) == 0 && item_row_owner(13, 2999) == 0, "big mod: rows and claims");
  CHECK(m->nspawn == 100 && !strcmp(m->spawn[99].s, "enemy99"), "big mod: its spawn lines");
  int handled = 0, refused = 0, last = 0;
  rules_read(m->mod.rules.t_claims, [&](const ClaimSnap* s) {
    for (int i = 0; i < s->n; i++) handled += s->r[i].result == CR_HANDLED, refused += s->r[i].result == CR_REFUSE;
    last = s->r[s->n - 1].index;
  });
  CHECK(handled == 500 && refused == 1000 && last == 499, "big mod: what the cast hooks read");
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 3; i++) frame(1.0 / 60);
  ev_stage_end();
  CHECK(m->mod.rules.claims.n == 1500 && !m->mod.off.load(), "big mod: the same after a stage");
  reset();
}
// One mod's scripts, handlers, timers, pure functions, binary files and rules (T-recomp-fork-nolimit-mod-counts): they
// ended at 16, 64, 256, 8, 8 and 64. The Lua part of the mod; go() runs in its first player frame
static const char kCountsLua[] = R"(
  runs, bad, last, fired, tbad, tlast, done = 0, 0, -1, 0, 0, 0, 0
  libs = 0
  for i = 1, 20 do libs = libs + require('lib' .. i) end
  bins = 0
  for i = 1, 20 do bins = bins + #hod.bytes('b' .. i) end
  -- 500 handlers of one event, registered in a mixed order: they run by (order, registration)
  for i = 0, 499 do
    local order = (i * 7) % 50
    local rank = order * 1000 + i
    hod.on('frame', function()
      runs = runs + 1
      if rank < last then bad = bad + 1 end
      last = rank
    end, {order = order})
  end
  hod.on('stage_end', function() last = -1 end)
  for i = 1, 100 do hod.on('cast', function() end, {miss = i == 100 and 'refuse' or 'handled', order = -i, filter = {kind = 2, index = i}}) end
  -- 1,000 timers, all due at once: they run in the order they were made
  local ids = {}
  for i = 1, 1000 do
    ids[i] = hod.every(1/60, function(id)
      fired = fired + 1
      if id < tlast and tlast ~= ids[1000] then tbad = tbad + 1 end
      tlast = id
    end)
  end
  hs, as, ms = {}, {}, {}
  function go(p)
    for i = 1, 300 do
      hs[i] = hod.damage_rule{target = p, scale = 1, order = i}
      as[i] = hod.attack_rule{player = p, scale = 1, order = i}
      ms[i] = hod.modifier{stat = 'str', player = p, add = 1}
      if hs[i] and as[i] and ms[i] then done = done + 1 end
    end
  end
  function uses()
    local n = 0
    for i = 1, 300 do n = n + (hod.rule_uses(hs[i]) or 0) * 1000 + (hod.rule_uses(as[i]) or 0) end
    return n
  end
  function drop()   -- every second one goes; the counts of the others stay
    for i = 2, 300, 2 do hod.withdraw(hs[i]); hod.withdraw(ms[i]) end
    for i = 1, 100 do hod.attack_rule{player = me, scale = 1, seconds = 1/60} end
  end
  hod.on('tick', function(p)
    if step == 1 then go(p); me = p end
    if step == 2 then drop() end
    if step == 3 then used = uses() end
    if step == 4 then for i = 1, 100 do hod.attack_rule{player = p, scale = 1, seconds = 1/60} end end
    step = 0
  end, {filter = {player = true}})
)";
static std::vector<uint8_t> read_out(const char* name) {
  std::vector<uint8_t> w(1u << 20);
  FILE* f = fopen((std::string("out\\") + name).c_str(), "rb");
  w.resize(f ? fread(w.data(), 1, w.size(), f) : 0);
  if (f) fclose(f);
  return w;
}
static bool counts_setup(bool pure) {
  const std::string d = mod_dir("counts");
  const std::vector<uint8_t> w = read_out("manycounts.wasm"), pw = read_out("puremod.wasm");
  std::string man = "api 1\ndebug 1\nlua main\n";
  for (int i = 1; i <= 20; i++) {
    const std::string k = std::to_string(i);
    man += "lua lib" + k + "\nbin b" + k + "\n";
    write_text(d + "\\lib" + k + ".lua", "return " + k + "\n");
    write_text(d + "\\b" + k + ".bin", std::string((size_t)i, 'x'));
  }
  for (int i = 0; i < 60; i++) {
    man += "wasm w" + std::to_string(i) + "\n";
    write_file(d + "\\w" + std::to_string(i) + ".wasm", w.data(), w.size());
  }
  if (pure) {
    man += "wasm pm\n";
    write_file(d + "\\pm.wasm", pw.data(), pw.size());
    for (int i = 0; i < 40; i++) man += "pure p" + std::to_string(i) + " pm " + (i % 2 ? "stat_curve native curve\n" : "damage_formula native dmg\n");
  }
  write_text(d + "\\behaviour.txt", man);
  write_text(d + "\\main.lua", kCountsLua);
  return !w.empty() && !pw.empty() && run_list("counts\n") == 1;
}
static void counts_frame(int step = 0) {
  lua_State* L = g_mods[0]->lua->L;
  lua_pushinteger(L, step);
  lua_setglobal(L, "step");
  ev_frame_mark();
  ev_before_update(1.0 / 60, 0x1000, 0);
  ev_player_update(1.0 / 60, 0x1000, 0);
}
static int counts_wasm(const char* fn) {   // (what every module but one counted, or -1)
  LoadedMod* m = g_mods[0];
  int32_t v = 0;
  for (int w = 0; w < 60; w++) {
    IM3Function f = nullptr;
    int32_t r = -2;
    const void* rv[1] = {&r};
    if (wm_call(m->wasm[(size_t)w], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return -1;
    wm_get_results(m->wasm[(size_t)w], f, 1, rv);
    if (w && r != v) return -1;
    v = r;
  }
  return v;
}
static void test_big_counts() {
  for (int pure = 0; pure < 2; pure++) {
    if (!counts_setup(pure != 0)) {
      CHECK(false, "counts: a mod with 81 scripts loads");
      printf("%.3000s\n", g_log.c_str());
      return;
    }
    LoadedMod* m = g_mods[0];
    CHECK(m->nwasm == 60 + pure && gint(m, "libs") == 210 && gint(m, "bins") == 210, "counts: 21 Lua scripts, 60 modules, 20 binary files");
    CHECK(m->lua->nhandlers == 602 && m->mod.nhandlers == 602 + 60 * 21, "counts: 1,862 handlers");
    CHECK(heard_right("counts"), "counts: the event sets");
    ev_stage_enter(); ev_stage_start();
    counts_frame();
    CHECK(gint(m, "runs") == 500 && gint(m, "bad") == 0, "counts: 500 frame handlers run in their order");
    CHECK(gint(m, "fired") == 1000 && gint(m, "tbad") == 0, "counts: 1,000 timers fire in their order");
    CHECK(counts_wasm("frames") == 20 && counts_wasm("ticks") == 20, "counts: every module's handlers and timers");
    ev_cast(0x1000, 0, 6, 5, 1);
    CHECK(counts_wasm("casts") == 1, "counts: every module's cast handler");
    m->mod.lock.owner.store(1);
    const uint8_t miss = ev_cast(0x1000, 0, 2, 100, 1), other = ev_cast(0x1000, 0, 2, 7, 1);
    m->mod.lock.owner.store(0);
    CHECK(miss == CAST_REFUSE && other == CAST_HANDLED, "counts: the 100th declared miss answers for a busy mod");

    counts_frame(1);
    CHECK(gint(m, "done") == 300 && m->mod.rules.damage.n == 300 && m->mod.rules.attack.n == 300 && m->mod.rules.mods.n == 300,
          "counts: 300 rules of each kind");
    const uint64_t p = g_players[0].h;
    double amount = 10, str = 0;
    uint32_t status = 0;
    bool cancel = false;
    ev_damage_rules(p, &amount, 0, &status, &cancel);
    ev_attack_rules(p, 0x7000);
    ev_modifiers(MS_STR, p, -1, &str);
    CHECK(amount == 10 && str == 300, "counts: every rule applies");
    counts_frame(3);
    CHECK(gint(m, "used") == 300300, "counts: each rule counts its own uses");
    counts_frame(2);
    CHECK(m->mod.rules.damage.n == 150 && m->mod.rules.mods.n == 150 && m->mod.rules.attack.n == 400, "counts: half of them withdrawn");
    ev_damage_rules(p, &amount, 0, &status, &cancel);
    ev_attack_rules(p, 0x7004);
    counts_frame(3);
    CHECK(gint(m, "used") == 150 * 2000 + 600, "counts: the others' counts stay");
    Sleep(40);   // (the 100 rules of 1/60 s are over)
    for (int i = 0; i < 6; i++) counts_frame(4), Sleep(40);
    CHECK(m->mod.rules.attack.n <= 700, "counts: rules whose time is over make room");
    int32_t pair[2] = {1, 2}, bodies = 0;
    for (int i = 1; i <= 100; i++) bodies += rules_body(m->mod, 0x100000u + (uint64_t)i, i, false, pair, 1);
    int32_t frame_no = 1, pal = -1;
    bool hide = false;
    CHECK(bodies == 100 && ev_body_override(0x100000u + 100, &frame_no, &pal, &hide) && frame_no == 2 && pal == 100, "counts: 100 body overrides");
    if (pure) {
      CHECK(m->pure && m->pure->nfn == 40 && m->pure->nmod == 1, "counts: 40 pure functions of one module");
      PureVal a[3] = {};
      double first = 0, late = 0;
      a[0].d = 100;
      CHECK(pure_call(*m->pure, 0, a, &first, false) && pure_call(*m->pure, 38, a, &late, false) && first == late, "counts: the 39th answers as the first");
      const int32_t at[2] = {0, 25};
      CHECK(pure_baked(m->pure->fn[39], at, &late), "counts: the 40th is baked");
    } else {   // (a mod with pure functions reloads at a new start only)
      const std::string d = g_root + "\\behaviour\\counts";
      write_text(g_root + "\\behaviour\\reload.txt", "counts 1 stage\n");
      ev_stage_end();
      ev_stage_enter(); ev_stage_start();
      counts_frame();
      CHECK(m->reloads == 1 && !m->mod.off.load() && gint(m, "runs") == 500 && gint(m, "fired") == 1000 && counts_wasm("frames") == 20,
            "counts: a reload makes all of them again");
      write_text(d + "\\main.lua", "error('no')\n");
      write_text(g_root + "\\behaviour\\reload.txt", "counts 2 stage\n");
      ev_stage_end();
      ev_stage_enter(); ev_stage_start();
      counts_frame();
      CHECK(!m->mod.off.load() && gint(m, "runs") == 500 && counts_wasm("frames") == 20 && m->mod.nhandlers == 1862,
            "counts: a reload that fails puts the last good version back");
      // the 16 MB hold the timers too
      int slot = 0, n = 0;
      while ((slot = timers_new_slot(m->mod.timers, m->mod.mem)) >= 0) m->mod.timers.t[slot].kind = TK_WASM, n++;
      CHECK(n > 10000 && m->mod.mem.total.load() <= m->mod.mem.cap, "counts: timers end with the mod's memory");
      timers_clear(m->mod.timers);
    }
    ev_stage_end();
    CHECK(m->mod.rules.attack.n == 0 && m->mod.rules.damage.n == 0, "counts: a stage's rules end with it");
    reset();
  }
}
// A module's bytes with other memory limits (pages below 16,384, two bytes each)
static std::vector<uint8_t> with_pages(const std::vector<uint8_t>& w, int least, int most) {
  std::vector<uint8_t> out(w.begin(), w.begin() + 8);
  for (size_t p = 8; p < w.size();) {
    size_t q = p + 1, n = 0;
    for (int sh = 0;; sh += 7) {
      n |= (size_t)(w[q] & 0x7F) << sh;
      if (!(w[q++] & 0x80)) break;
    }
    if (w[p] == 5) {
      for (int b : {5, 6, 1, 1, (least & 0x7F) | 0x80, least >> 7, (most & 0x7F) | 0x80, most >> 7}) out.push_back((uint8_t)b);
    } else {
      out.insert(out.end(), w.begin() + (long long)p, w.begin() + (long long)(q + n));
    }
    p = q + n;
  }
  return out;
}
// Lists count in the 16 MB past the old counts only, and a module's memory.grow knows what they took
static void test_full_module() {
  const std::string d = mod_dir("full");
  const std::vector<uint8_t> w = read_out("manycounts.wasm");
  CHECK(!w.empty(), "full module: its file");
  if (w.empty()) return;
  write_text(d + "\\behaviour.txt", "api 1\nwasm w\n");
  auto start = [&](int least) {
    const std::vector<uint8_t> x = with_pages(w, least, 256);
    write_file(d + "\\w.wasm", x.data(), x.size());
    return run_list("full\n") == 1 && !g_mods[0]->mod.off.load();
  };
  auto call = [&](const char* fn, int32_t n, int32_t pages) {
    const void* av[2] = {&n, &pages};
    IM3Function f = nullptr;
    int32_t r = -99;
    const void* rv[1] = {&r};
    if (wm_call(g_mods[0]->wasm[0], fn, 2, av, kWasmLoadUnits, 1000, &f) == WCALL_OK) wm_get_results(g_mods[0]->wasm[0], f, 1, rv);
    return r;
  };
  CHECK(start(256), "full module: 256 pages at the start, and its 20 timers");
  if (!g_mods[0]->mod.off.load()) {
    Mod& m = g_mods[0]->mod;
    int rules = 0;
    for (int i = 0; i < 65; i++) {
      Modifier x = {};
      x.stat = MS_STR, x.source = kAnySource, x.scale = 1;
      rules += rules_modifier(m, x) != 0;
    }
    CHECK(call("timers_grow", 200, 0) == 256 && rules == 64 && m.mem.total.load() == m.mem.cap && !m.off.load(),
          "full module: 220 timers and 64 rules as before, the 65th says no");
  }
  for (const char* fn : {"timers_grow", "grow_timers"}) {
    CHECK(start(240), "full module: 240 pages");
    const int32_t r = call(fn, fn[0] == 't' ? 1000 : 200, 16), one = call(fn, 0, 1);
    Mod& m = g_mods[0]->mod;
    CHECK(!m.off.load() && m.mem.total.load() <= m.mem.cap, "full module: timers and memory.grow in one call keep the mod on");
    CHECK(fn[0] == 't' ? r == -1 && one == 240 : r == 240 && one == -1, "full module: what doesn't fit is refused");
    if (fn[0] == 't') CHECK(m.timers.cap == 1024, "full module: its 1,020 timers");
  }
  reset();
}
// A mod that makes rules without end is told nil before the handle table of all mods is full: the enemies that appear still
// get their handles
static void test_leak() {
  const std::string d = mod_dir("leak");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", "x = 1\n");
  CHECK(run_list("leak\n") == 1, "leak: loaded");
  LoadedMod* m = g_mods[0];
  m->mod.mem.cap = (size_t)1 << 30;   // (the table, not the memory, is asked here)
  const uint32_t script0 = g_handles.script;
  int made = 0;
  std::vector<uint64_t> hs;
  for (;; made++) {   // (as rules_modifier does, without a snapshot of all of them each time)
    const uint64_t h = rule_make_handle(m->mod, K_MODIFIER, RT_MODIFIER, (uint32_t)made + 1, 0);
    if (!h) break;
    hs.push_back(h);
  }
  int objects = 0;
  for (int i = 0; i < 10000; i++) {
    const uint64_t h = handle_make(g_handles, K_ENEMY, 0xFFFF, -1, 0x900000u + (uint32_t)i, now_ms());
    objects += h != 0;
    if (h) hs.push_back(h);
  }
  CHECK(made > 40000 && made <= 49152 && objects == 10000, "leak: rules end, 10,000 enemies still get handles");
  for (uint64_t h : hs) handle_release(g_handles, h, now_ms());
  CHECK(g_handles.script == script0, "leak: the count goes back");
  reset();
  handles_init(g_handles, 1u << 16);   // (nothing has a handle now: a fresh table, not one whose slots are all just freed)
}
// One mod's own values (T-recomp-fork-nolimit-mod-values): hod.shared ended at 256 keys, 256 KB and 256 entries a table,
// hod.vars at 64 keys an object, a stored table at 256 entries
static const char kValuesLua[] = R"(
  local S = hod.shared
  for i = 1, 5000 do S.set('key' .. i, i) end
  function look()
    good = 0
    for i = 1, 5000 do if S.get('key' .. i) == i then good = good + 1 end end
  end
  function table_()
    local t = {}
    for i = 1, 5000 do t[i] = i * 2 end
    S.set('t', t)
    local g = S.get('t')
    big = 0
    for i = 1, 5000 do if g[i] == i * 2 then big = big + 1 end end
  end
  function gone()
    for i = 1, 5000, 2 do S.set('key' .. i, nil) end
    left = 0
    for i = 1, 5000 do if S.get('key' .. i) == (i % 2 == 0 and i or nil) then left = left + 1 end end
  end
  function full()
    local s = string.rep('v', 4096)
    kept = 0
    while true do
      local ok, e = pcall(S.set, 'f' .. kept, s)
      if not ok then why = e break end
      kept = kept + 1
    end
  end
  function vars(p)
    local v = hod.vars(p)
    for i = 1, 500 do v['v' .. i] = i end
    nv = 0
    for k, x in pairs(v) do nv = nv + x end
    v.v7 = nil
    seven = v.v7 == nil and v.v8 == 8
  end
  hod.on('tick', function(p) if step == 1 then vars(p) end end, {filter = {player = true}})
)";
static void test_big_values() {
  const std::string d = mod_dir("values");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kValuesLua);
  const bool on = run_list("values\n") == 1;
  CHECK(on, "values: a mod with 5,000 shared keys loads");
  if (!on) return (void)printf("%.2000s\n", g_log.c_str());
  LoadedMod* m = g_mods[0];
  auto go = [&](const char* fn) { return lm_call_global(m->lua, fn, 0, 0, kLoadBudget * 10, 2000) == ENTRY_OK; };
  CHECK(go("look") && gint(m, "good") == 5000 && m->mod.shared.nkeys == 5000, "values: each is found");
  CHECK(go("table_") && gint(m, "big") == 5000, "values: a shared table of 5,000 entries");
  CHECK(go("gone") && gint(m, "left") == 5000 && m->mod.shared.nkeys == 2501, "values: half of them taken away, the others stay");
  counts_frame(1);
  CHECK(gint(m, "nv") == 500 * 501 / 2 && lua_getglobal(m->lua->L, "seven") == LUA_TBOOLEAN && lua_toboolean(m->lua->L, -1),
        "values: 500 vars on one player");
  lua_pop(m->lua->L, 1);
  CHECK(go("full") && gint(m, "kept") > 2000 && m->mod.mem.total.load() <= m->mod.mem.cap && !m->mod.off.load(),
        "values: the mod's 16 MB end it, and the script is told");
  shared_free(m->mod.shared, m->mod);
  CHECK(!m->mod.shared.nkeys && !m->mod.shared.cap, "values: freed");

  // the table by hash against a plain map: keys come, change and go in a mixed order
  std::map<std::string, uint32_t> want;
  uint32_t r = 12345;
  bool same = true;
  const size_t mem0 = m->mod.mem.total.load();
  for (int i = 0; i < 40000; i++) {
    r = r * 1664525u + 1013904223u;
    const std::string k = "k" + std::to_string((r >> 8) % 700);
    if ((r >> 24) % 5 < 3) {
      uint8_t* b = (uint8_t*)malloc(1 + (r >> 20) % 9);
      const uint32_t n = 1 + (r >> 20) % 9;
      const char* why = nullptr;
      same = same && shared_put(m->mod.shared, m->mod, k.data(), k.size(), b, n, &why);
      want[k] = n;
    } else {
      const int at = shared_find(m->mod.shared, k.data(), k.size());
      same = same && (at >= 0) == (want.count(k) == 1);
      if (at >= 0) shared_drop(m->mod.shared, m->mod, at), want.erase(k);
    }
  }
  size_t bytes = 0;
  for (int i = 0; i < 700; i++) {
    const std::string k = "k" + std::to_string(i);
    const int at = shared_find(m->mod.shared, k.data(), k.size());
    const auto w = want.find(k);
    same = same && (at >= 0) == (w != want.end()) && (at < 0 || m->mod.shared.s[at].blen == w->second);
    if (at >= 0) bytes += k.size() + w->second + kSharedKeyCost;
  }
  CHECK(same && m->mod.shared.nkeys == (int)want.size() && m->mod.shared.bytes == bytes && m->mod.mem.total.load() == mem0 + bytes,
        "values: 40,000 changes, the store and its memory count as a plain map says");
  // a stored table
  lua_State* L = m->lua->L;
  lua_newtable(L);
  for (int i = 1; i <= 5000; i++) lua_pushinteger(L, i), lua_rawseti(L, -2, i);
  SBuild b = {nullptr, 0, 0, true};
  SlKv* kv = nullptr;
  int kv_cap = 0;
  uint32_t nodes = 0;
  const char* why = nullptr;
  const bool put = sl_value(L, lua_gettop(L), b, kv, kv_cap, &nodes, &why);
  uint32_t root = 0;
  char w2[160] = "";
  DataSet* ds = put ? store_parse((const uint8_t*)b.p, b.n, &root, w2, sizeof w2) : nullptr;
  SBuild back = {nullptr, 0, 0, true};
  nodes = 0;
  CHECK(put && ds && store_value_from(ds, root, back, &nodes, &why) && back.n == b.n && !memcmp(back.p, b.p, b.n),
        "values: a stored table of 5,000 entries, written and read again");
  data_free(ds);
  free(kv), free(b.p), free(back.p);
  lua_settop(L, 0);
  reset();
}
// A character pack: 40 characters with scripts in one mod (it was 4: the older game's seats)
static void test_big_cast() {
  const std::string d = mod_dir("bigcast");
  std::string man = "api 1\nlua main\n", lua = "n = 0\n";
  for (int i = 0; i < 40; i++) {
    char u[40];
    snprintf(u, sizeof u, "%08x-0000-4000-8000-0000000000cc", i + 1);
    man += "character hero" + std::to_string(i) + " " + u + " charlotte\n";
    lua += "if hod.claim_skill{kind = 1, index = " + std::to_string(i) + ", result = 'refuse', character = 'hero" + std::to_string(i) +
           "'} then n = n + 1 end\nhod.state{id = 'dash', character = 'hero" + std::to_string(i) + "', enter = function() end}\n";
  }
  write_text(d + "\\behaviour.txt", man);
  write_text(d + "\\main.lua", lua);
  const bool loaded = run_list("bigcast\n") == 1;
  CHECK(loaded, "big cast: 40 characters with scripts in one mod load");
  if (!loaded) return (void)printf("%.3000s\n", g_log.c_str());
  LoadedMod* m = g_mods[0];
  bool right = m->mod.nchars == 40 && m->mod.rules.claims.n == 40 && gint(m, "n") == 40;
  for (int i = 0; right && i < 40; i++)
    right = m->mod.rules.claims.r[i].char1 == i + 1 && m->mod.chars[i].nstates == 1 && m->lua->char_id_refs[i][0] != LUA_NOREF &&
            m->mod.chars[i].name == "hero" + std::to_string(i);
  CHECK(right, "big cast: each one's claim and script state");
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 3; i++) frame(1.0 / 60);
  ev_stage_end();
  CHECK(!m->mod.off.load(), "big cast: still on after a stage");
  reset();
}
static void test_shared_tables() {
  std::string list;
  for (int i = 0; i < kMany; i++) {
    std::string id = "tabs-" + std::to_string(100 + i), d = mod_dir(id.c_str()), man = "api 1\nlua main\n";
    if (i < 13)   // (every entry of Charlotte's motion table but the last few, 20 lines a mod)
      for (int k = 0; k < 20; k++) man += "motion charlotte " + std::to_string(i * 20 + k) + " " + std::to_string(500 + i) + "\n";
    write_text(d + "\\behaviour.txt", man);
    write_text(d + "\\main.lua", "ok = true\nfor a = 0, 9 do ok = ok and hod.menu_text('martial.' .. a, 'mod " + std::to_string(i) + "') end\n");
    list += id + "\n";
  }
  const bool loaded = run_list(list) == kMany;
  CHECK(loaded, "tables: 200 mods with menu texts and motion lines load");
  if (!loaded) return (void)printf("%.3000s\n", g_log.c_str());

  int ok = 0;
  for (int i = 0; i < kMany; i++) {
    lua_getglobal(g_mods[i]->lua->L, "ok");
    ok += lua_toboolean(g_mods[i]->lua->L, -1);
    lua_pop(g_mods[i]->lua->L, 1);
  }
  char text[kMenuTextBytes + 1];
  CHECK(ok == kMany && g_mtext.n == 2000 && menu_martial_text(9, 'A', text) && !strcmp(text, "mod 199"),
        "tables: 2,000 menu texts, the last mod's shown");

  const charhost::Template* t = charhost::template_named("charlotte");
  static int32_t id[kMotionWords];
  static uint32_t anim[kMotionWords];
  int n = base_motions_for(t, id, anim, kMotionWords);
  static uint32_t tab[268];
  for (int i = 0; i < 268; i++) tab[i] = (uint32_t)i;
  auto rd = [&](int32_t i) { return tab[i]; };
  auto wr = [&](int32_t i, uint32_t v) { tab[i] = v; };
  static BaseMotionRec rec;
  CHECK(n == 260 && base_motion_apply(rec, 268, id, anim, n, rd, wr) == 260 && tab[0] == 500 && tab[259] == 512 && tab[260] == 260,
        "tables: 260 motions of 13 mods on one character");
  CHECK(base_motion_apply(rec, 268, id, anim, 0, rd, wr) == 260 && tab[0] == 0 && tab[259] == 259, "tables: and back");

  // menu pictures: 10 rows of each mod, the mods' rows set in reverse; drawn in load order
  for (int k = 0; k < 10; k++)
    for (int i = kMany - 1; i >= 0; i--) {
      MenuDrawRow r = {};
      r.mod = &g_mods[i]->mod, r.screen = MS_SELECT, r.x = (float)k;
      snprintf(r.name, sizeof r.name, "r%d", k);
      ok += menu_draw_set(r, false);
    }
  std::vector<MenuDrawRow> rows(3000);
  n = menu_draw_snapshot(MS_SELECT, rows.data(), 3000);
  bool sorted = n == 2000;
  for (int i = 0; sorted && i < n; i++) sorted = rows[(size_t)i].mod == &g_mods[i / 10]->mod && rows[(size_t)i].x == (float)(i % 10);
  CHECK(ok == kMany + 2000 && g_mdraw_n.load() == 2000 && sorted, "tables: 2,000 menu pictures, in load order");
  CHECK(menu_draw_clear(&g_mods[7]->mod, -1) == 10 && g_mdraw_n.load() == 1990, "tables: one mod's withdrawn");

  // fills: 5,000 enemies, 25 of each mod
  Grow<FillLive, kMaxFills> live = {};
  const uint64_t now = now_ms();
  ok = 0;
  for (int i = 0; i < 5000; i++) ok += fill_set(g_mods[i % kMany]->mod, obj_get(0x100000u + 16u * (uint32_t)i, K_ENEMY), i, 60, now);
  bool right = fill_live(live, now) == 5000;
  for (const FillLive& f : live) right = right && f.guest == 0x100000u + 16u * f.rgb;
  CHECK(ok == 5000 && right, "tables: 5,000 filled enemies");
  CHECK(!logged("limit: enemy_fill"), "tables: no fill limit told");
  fill_clear();
  CHECK(fill_live(live, now) == 0, "tables: the fills cleared");
  live.release();

  // hurt boxes and touch boxes of one player object
  static const HurtboxPick pk = {HB_REPLACE, false, {-1, -2, 1, 0}, {}};
  const float box[4] = {-1, -2, 1, 0};
  uint64_t first = 0;
  ok = 0;
  for (int i = 0; i < kMany; i++) {
    HurtboxPick p = pk;
    p.box[0] = (float)-i;
    const uint64_t h = hurtbox_make(g_mods[i]->mod, 0x9000, 0, p);
    if (i == kMany - 1) first = h;
    ok += h != 0 && touch_make(g_mods[i]->mod, 0x9000, 0, box, TT_ENEMY, 0) != 0;
  }
  HurtboxPick got;
  CHECK(ok == kMany && g_hurtbox_live.load() == kMany && g_touch_live.load() == kMany && hurtbox_for(0x9000, &got) &&
            got.box[0] == -199,
        "tables: 200 hurt boxes of one player, the newest used");
  CHECK(hurtbox_withdraw(g_mods[kMany - 1]->mod, first) && hurtbox_for(0x9000, &got) && got.box[0] == -198,
        "tables: the one before it when that is withdrawn");
  hurtbox_clear();
  CHECK(!hurtbox_for(0x9000, &got) && !g_touch_live.load(), "tables: the boxes cleared");

  // solid cells: a 200 x 200 block, a row of each mod; asked for as every probe asks
  static uint8_t base[16];
  ThreadState* ts0 = ts();
  auto* cell = g_game.cell;
  auto* gb = ts0->game_base;
  g_game.cell = tab_cell, ts0->game_base = base;
  int cells = 0;
  for (int i = 0; i < kMany; i++) {
    const int32_t r[4] = {0, i, 199, i};
    cells += solid_fill(&g_mods[i]->mod, 0, r, 3600);
  }
  LARGE_INTEGER a, b, f;
  QueryPerformanceFrequency(&f), QueryPerformanceCounter(&a);
  int hits = 0;
  for (int k = 0; k < 100000; k++) hits += solid_at(k % 256, (k / 256) % 256);
  QueryPerformanceCounter(&b);
  printf("solid_at with 40,000 cells: %.0f ns\n", (double)(b.QuadPart - a.QuadPart) * 1e9 / (double)f.QuadPart / 100000);
  int want = 0;
  for (int k = 0; k < 100000; k++) want += k % 256 < 200 && (k / 256) % 256 < 200;
  CHECK(cells == 40000 && g_solid_n.load() == 40000 && hits == want, "tables: 40,000 solid cells");
  const int32_t two[4] = {10, 20, 11, 20};
  CHECK(solid_clear_owner(&g_mods[20]->mod, 0, two) == 2 && !solid_at(10, 20) && solid_at(12, 20) && !g_tab_ovl[20][11],
        "tables: two of them cleared");
  CHECK(solid_fill(&g_mods[21]->mod, 0, two, 3600) == 2 && solid_at(10, 20), "tables: free for another mod");
  solid_clear();
  int left = 0;
  for (auto& row : g_tab_ovl)
    for (uint8_t v : row) left += v != 0;
  CHECK(!g_solid_n.load() && !left && !solid_at(12, 20), "tables: every cell empty again");
  g_game.cell = cell, ts0->game_base = gb;

  // menu palettes: 600 characters
  std::vector<HostChar> chars(600);
  for (int i = 0; i < 600; i++) {
    snprintf(chars[(size_t)i].uuid, sizeof chars[0].uuid, "%08x-0000-4000-8000-000000000001", i * 7919 + 1);
    chars[(size_t)i].seat = 300 + i;
    menu_palette_put(&g_mods[0]->mod, chars[(size_t)i], 0, i % 256);
  }
  ok = 0;
  for (int i = 0; i < 600; i++) {
    char tag[10], stem[16];
    bhfork::voice_tag(chars[(size_t)i].uuid, tag);
    snprintf(stem, sizeof stem, "p_c%s", tag + 1);
    ok += menupal_seat_of_hash(menupal_fnv1(stem)) == 300 + i;
  }
  CHECK(ok == 600, "tables: 600 characters with menu palettes, each found by its body");
  for (uint32_t i = 0; i < g_menupal_nbody.load(); i++) g_menupal_body[i].c.store(nullptr);   // (chars goes)
  reset();
  CHECK(!g_mdraw_n.load() && !g_bmo_count.load(), "tables: rows go with their mods");
}
#endif

// What n mods with the given script cost one frame of one player (microseconds, the middle of 300 frames)
static double frame_cost(int n, const char* src) {
  std::string list;
  for (int i = 0; i < n; i++) {
    std::string id = "cost-" + std::to_string(100 + i), d = mod_dir(id.c_str());
    write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
    write_text(d + "\\main.lua", src);
    list += id + "\n";
  }
  if (run_list(list) != n) return -1;
  ev_stage_enter(); ev_stage_start();
  std::vector<double> t;
  LARGE_INTEGER a, b, hz;
  QueryPerformanceFrequency(&hz);
  for (int i = 0; i < 300; i++) {
    QueryPerformanceCounter(&a);
    ev_frame_mark();
    ev_before_update(1.0 / 60, 0x1000, 0);
    ev_player_update(1.0 / 60, 0x1000, 0);
    for (int k = 0; k < 50; k++) ev_cast(0x1000, 0, 6, 5, 1);   // (a hot hook: 50 a frame)
    QueryPerformanceCounter(&b);
    t.push_back((double)(b.QuadPart - a.QuadPart) * 1e6 / (double)hz.QuadPart);
  }
  ev_stage_end();
  reset();
  std::sort(t.begin(), t.end());
  return t[t.size() / 2];
}
static void measure() {
  static const struct { const char *name, *src; } kinds[] = {
      {"idle (an item_use handler only)", "hod.on('item_use', function() end)\n"},
      {"a frame handler", "n = 0\nhod.on('frame', function() n = n + 1 end)\n"},
      {"a cast handler with a filter", "hod.on('cast', function() end, {filter = {kind = 1}})\n"},
      {"a timer", "hod.every(1, function() end)\n"},
  };
  for (auto& k : kinds)
    printf("cost: %-34s 1 mod %7.1f us, 64 mods %7.1f us, 200 mods %7.1f us a frame\n", k.name, frame_cost(1, k.src),
           frame_cost(64, k.src), frame_cost(200, k.src));
  printf("size: LoadedMod %zu KB, LuaMod %zu KB\n", sizeof(LoadedMod) >> 10, sizeof(LuaMod) >> 10);
}

#ifdef HOD_FORK_HOST
// The last fixed counts of the engine (T-recomp-fork-nolimit-handles and the rest of OPENHOD_LIMITS.md section 8)
static void test_many_handles() {   // (the table: 65,536 before)
  reset();
  handles_init(g_handles, kHandlesCap);
  const int n = 200000;
  const uint64_t t0 = now_ms();
  std::vector<uint64_t> hs;
  std::vector<int32_t> names;
  int live = 0, back = 0, wide = 0;
  for (int i = 0; i < n; i++) hs.push_back(handle_make(g_handles, K_ENEMY, 0xFFFF, -1, 0x900000u + (uint32_t)i, t0));
  for (int i = 0; i < n; i++) {
    HandleSlot s;
    live += handle_get(g_handles, hs[(size_t)i], K_ENEMY, &s) && s.ref == 0x900000u + (uint32_t)i;
    names.push_back(wasm_handle(hs[(size_t)i]));
    back += names.back() && handle_of_wasm(names.back()) == hs[(size_t)i];
    wide += names.back() >= (int32_t)kWasmWideTag;
  }
  CHECK(live == n && back == n && wide == n - 65535, "handles: 200,000 live ones, each found again by Lua's and WebAssembly's form");
  std::vector<int32_t> sorted = names;
  std::sort(sorted.begin(), sorted.end());
  CHECK(std::unique(sorted.begin(), sorted.end()) == sorted.end() && wasm_handle(hs[(size_t)n - 1]) == names.back(), "handles: no two have one name, and it stays");
  int stale = 0, others = 0, fresh = 0;
  for (int i = 1; i < n; i += 2) handle_release(g_handles, hs[(size_t)i], t0);
  for (int i = 0; i < n; i++) (i & 1 ? stale : others) += handle_of_wasm(names[(size_t)i]) == (i & 1 ? 0 : hs[(size_t)i]);
  CHECK(stale == n / 2 && others == n / 2 && !wasm_handle(hs[(size_t)n - 1]), "handles: a released one's name is nobody's, the others keep theirs");
  for (int i = 1; i < n; i += 2) {   // (a second later: the same places, in the order they went)
    const uint64_t h = handle_make(g_handles, K_SHOT, 0xFFFF, -1, 1, t0 + 2000);
    const int32_t w = wasm_handle(h);
    fresh += handle_index(h) == handle_index(hs[(size_t)i]) && w != names[(size_t)i] && handle_of_wasm(w) == h && !handle_of_wasm(names[(size_t)i]);
  }
  CHECK(fresh == n / 2 && g_handles.used == (uint32_t)n + 1, "handles: a place used again has another name");
}
static const char kLastLua[] = R"(
  hod.on('tick', function(p)
    if step == 1 then
      M = hod.modifier{stat = 'str', player = p, add = 1}
      set = hod.set_modifier(M, {add = 5}) and 1 or 0
      local map, tint = {}, {period = 1}
      for i = 0, 499 do map[i] = 1000 + i end
      for i = 1, 40 do tint[i] = i end
      body = hod.body_override(p, {frame_map = map, tint = tint}) and 1 or 0
      bad = select(2, pcall(hod.body_override, p, {tint = {1, nil, 3}}))
    elseif step == 2 then
      gone = hod.withdraw(M) and not hod.withdraw(M) and 1 or 0
      clear = hod.body_override(p, {}) and 1 or 0
    end
    step = 0
  end, {filter = {player = true}})
)";
static void test_last_counts() {
  test_many_handles();   // (its 200,000 stay: what the mod gets now lies past 65,535)
  const std::string d = mod_dir("lastc");
  const std::vector<uint8_t> w = read_out("manycounts.wasm");
  std::string man = "api 1\ndebug 1\nlua main\nwasm w\nenemy e 86000000 beside\n";
  for (int i = 0; i < 500; i++) man += "field e setup attributes or " + std::to_string(i + 1) + "\n";
  write_text(d + "\\behaviour.txt", man);
  write_text(d + "\\main.lua", kLastLua);
  write_file(d + "\\w.wasm", w.data(), w.size());
  if (run_list("lastc\n") != 1) {
    CHECK(false, "last counts: the mod loads");
    return (void)printf("%.3000s\n", g_log.c_str());
  }
  LoadedMod* m = g_mods[0];
  auto call = [&](const char* fn, int32_t a, int32_t b) {
    const void* av[2] = {&a, &b};
    IM3Function f = nullptr;
    int32_t r = -99;
    const void* rv[1] = {&r};
    if (wm_call(m->wasm[0], fn, 2, av, kWasmHandlerUnits, 200, &f) == WCALL_OK) wm_get_results(m->wasm[0], f, 1, rv);
    return r;
  };
  const EnemyDecl& e = g_enemy_decls[0];
  CHECK(g_nenemy_decls == 1 && e.nfields == 500 && e.fields[0].vals[0] == 1 && e.fields[499].vals[0] == 500, "last counts: 500 field lines of one enemy");

  ev_stage_enter(); ev_stage_start();
  counts_frame(1);
  const uint64_t p = g_players[0].h;
  const int32_t wp = wasm_handle(p);
  double str = 0;
  ev_modifiers(MS_STR, p, -1, &str);
  CHECK(handle_index(p) > 65535 && gint(m, "set") == 1 && str == 5, "last counts: a player and a rule past the 65,535th handle, in Lua");
  const int32_t rule = call("rule_make", wp, MS_STR);
  str = 0;
  ev_modifiers(MS_STR, p, -1, &str);
  CHECK(rule > 0 && str == 6 && call("rule_drop", rule, 0) == 1 && call("rule_drop", rule, 0) == 0, "last counts: the same in WebAssembly");

  auto drawn = [&](int32_t frame_no, uint32_t* tint) {
    int32_t pal = -1;
    bool hide = false;
    ev_body_override(p, &frame_no, &pal, &hide, nullptr, tint);
    return frame_no;
  };
  uint32_t tint = 0;
  lua_getglobal(m->lua->L, "bad");
  const std::string bad = lua_tostring(m->lua->L, -1) ? lua_tostring(m->lua->L, -1) : "";
  lua_pop(m->lua->L, 1);
  CHECK(gint(m, "body") == 1 && drawn(0, &tint) == 1000 && drawn(499, &tint) == 1499 && drawn(500, &tint) == 500 && tint <= 40 &&
            bad.find("tint is {colour") != std::string::npos, "last counts: a frame map of 500 frames and 40 colours");
  CHECK(call("body", wp, 500) == 1 && drawn(499, &tint) == 2499 && !(tint & 0xFF00FF), "last counts: the same from WebAssembly, in its place");
  CHECK(call("body", wp, 1) == 1 && drawn(0, &tint) == 2000 && drawn(1, &tint) == 1 && m->mod.rules.body.wn == 42, "last counts: a shorter one leaves nothing behind");
  counts_frame(2);
  CHECK(gint(m, "gone") == 1 && gint(m, "clear") == 1 && drawn(0, &tint) == 0 && m->mod.rules.body.wn == 0, "last counts: withdrawn and cleared");

  write_text(d + "\\main.lua", std::string(kLastLua) + "again = 1\n");
  write_text(g_root + "\\behaviour\\reload.txt", "lastc 1 stage\n");
  ev_stage_end();
  ev_stage_enter(); ev_stage_start();
  counts_frame();
  CHECK(m->reloads == 1 && gint(m, "again") == 1 && g_enemy_decls[0].nfields == 500, "last counts: a reload with the same field lines");

  // hurt times (64 targets before)
  const uint64_t t0 = now_ms();
  int known = 0, gone = 0;
  for (int i = 0; i < 5000; i++) rules_note_hurt(handle_pack(K_ENEMY, (uint32_t)i + 1, 7), t0);
  for (int i = 0; i < 5000; i++) known += rules_last_hurt(handle_pack(K_ENEMY, (uint32_t)i + 1, 7)) == t0, gone += !rules_last_hurt(handle_pack(K_ENEMY, (uint32_t)i + 1, 8));
  CHECK(known == 5000 && gone == 5000, "last counts: 5,000 enemies hurt at once keep their time, a new one in the same place has none");
  for (int k = 1; k <= 50; k++)
    for (int i = 0; i < 1000; i++) rules_note_hurt(handle_pack(K_ENEMY, (uint32_t)(k * 10000 + i), 7), t0 + 30000 * (uint64_t)k);
  CHECK(rules_last_hurt(handle_pack(K_ENEMY, 500999, 7)) == t0 + 1500000 && g_hurt_stamps.cap <= 65536, "last counts: old times make room");
  rules_hurt_stamps_clear();

  // the queues (256 before)
  DeferSet s;
  defer_init(s);
  EmitArg a[1] = {{EmitArg::NIL, {}}};
  uint64_t last = 0;
  int popped = 0;
  bool order = true;
  auto pop = [&](int most) {
    Deferred q;
    for (int i = 0; i < most && defer_peek(m->mod, s, 2, 1, &q) && defer_pop(s, 2, q.order); i++) order = order && q.order > last, last = q.order, popped++;
  };
  for (int i = 0; i < 5000; i++) defer_notify(s, 2, DC_LOSSY, EV_FRAME, a, 1, 0, -1, 0, nullptr, 0, 1);
  pop(3000);
  for (int i = 0; i < 5000; i++) defer_notify(s, 2, DC_NOTE, EV_FRAME, a, 1, 0, -1, 0, nullptr, 0, 1);
  CHECK(defer_count(s, 2) == 7000, "last counts: what waits");
  pop(100000);
  CHECK(popped == 10000 && order && !s.evicted && !s.dropped && !s.nqueued.load(), "last counts: 10,000 events of a frame, none lost, in order");
  defer_free(m->mod, s);

  // the collision requests of a frame (1,024 before)
  bhcv::reset();
  auto rec = [](uint32_t shape, float x) {
    bhcv::Rec r = {};
    r.kind = 1, r.shape = shape, r.v[0] = r.bx0 = x, r.v[2] = r.bx1 = x + 1, r.v[3] = r.by1 = 1;
    return r;
  };
  for (uint32_t i = 0; i < 5000; i++) bhcv::record(30, rec(0x1000 + 4 * i, (float)i));
  for (uint32_t i = 0; i < 5000; i++) bhcv::record(30, rec(0x1000 + 4 * i, (float)i + 0.5f));   // (each moved: the same records)
  std::vector<bhcv::Rec> got(6000);
  int at = 0;
  const int n = bhcv::take(31, got.data(), 6000);
  for (int i = 0; i < n; i++) at += got[(size_t)i].shape == 0x1000u + 4 * (uint32_t)i && got[(size_t)i].bx0 == (float)i + 0.5f;
  CHECK(bhcv::count(31) == 5000 && n == 5000 && at == 5000, "last counts: 5,000 collision requests of a frame");
  bhcv::record(31, rec(0x1000, 9)), bhcv::record(32, rec(0x1000, 8)), bhcv::record(32, rec(0x1004, 8));
  CHECK(bhcv::count(33) == 2 && bhcv::count(32) == 1, "last counts: the next frames start empty");
  bhcv::reset();

  // hod.input.hold_for (16 before)
  InputHold in = {};
  in.guest = 0x1000, in.mod = &m->mod, in.first = 16, in.with = 8, in.window = 1, in.nstates = 1;
  std::vector<int32_t> ids;
  int ended = 0;
  for (int i = 0; i < 300; i++) in.states[0] = i, ids.push_back(ihold_add(in));
  CHECK(ihold_add(in) == ids.back() && g_ihold_n.load() == 300, "last counts: the same hold again is the one there is");
  std::vector<int32_t> one = ids;
  std::sort(one.begin(), one.end());
  CHECK(one[0] > 0 && std::unique(one.begin(), one.end()) == one.end() && g_ihold_n.load() == 300, "last counts: 300 holds");
  for (int32_t id : ids) ended += ihold_release(&m->mod, id) && !ihold_release(&m->mod, id);
  const int32_t next = ihold_add(in);
  CHECK(ended == 300 && next > 0 && next != ids[0] && !ihold_release(&m->mod, ids[0]) && ihold_release(&m->mod, next) && !g_ihold_n.load(),
        "last counts: each ends once, and a place used again is another hold");
  ev_stage_end();
  reset();
}
#endif

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  if (argc > 1 && !strcmp(argv[1], "--load")) {   // (a start the Mod Loader wrote: HOD_BEHAVIOUR, HOD_FEATURE_DATA)
    const int loaded = load_mods(kApiVersion, sink);
    for (int i = 0; i < g_nmods; i++)
      if (g_mods[i]->mod.off.load()) return printf("%.4000s\n%d of %d loaded\n", g_log.c_str(), loaded, g_nmods), 1;
    ev_stage_enter(); ev_stage_start();
    for (int i = 0; i < 3; i++) frame(1.0 / 60);
    ev_stage_end();
    int off = 0;
    for (int i = 0; i < g_nmods; i++) off += g_mods[i]->mod.off.load();
    if (off) printf("%.4000s\n", g_log.c_str());
    return printf("%d of %d loaded\n", loaded - off, g_nmods), off != 0;
  }
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\manymods_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  test_list_file();
  test_many();
  test_nested();
  measure();
  test_rows();
#ifdef HOD_FORK_HOST
  test_big_mod();
  test_big_counts();
  test_full_module();
  test_leak();
  test_big_values();
  test_big_cast();
  test_full_char();
  test_big_draws();
  test_shared_tables();
  test_last_counts();
#endif
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
