// Tests of the deferred actions and queued notifications (bh_deferred.h, item 6): queue order, caps and the eviction
// classes, a Lua entry's pending actions, stage drops; and in the event driver: busy-lock notifications queued and
// delivered at their owner's drain (Lua and WASM, filters kept), actions run with no mod lock held at the owner's
// drain, hod.deferred / WASM deferred. Run from tools\hodproxy\tests\harness (opens out\defmod.wasm, writes out\deferred_tmp).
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
  g_log += line;
  g_log += "\n";
}
static bool logged(const char* s) { return g_log.find(s) != std::string::npos; }

// --- the queue itself ---------------------------------------------------------------------------------------------------

static int g_ran, g_released, g_last_owner, g_last_val;
static bool g_lock_free, g_in_update;
static void act(Mod& m, int owner, void* payload, bool run) {
  (void)m;
  int v;
  memcpy(&v, payload, sizeof v);
  if (run) {
    g_ran++;
    g_last_owner = owner;
    g_last_val = v;
    g_lock_free = ts()->held_mod == nullptr;
    g_in_update = ts()->in_owner_update;
  } else {
    g_released++;
  }
}

static void test_queue() {
  Mod m;
  mod_init(m, "q", 0, sink);
  DeferSet& s = m.defer;
  EmitArg a[1] = {{EmitArg::INT, {}}};
  // order across actions and notifications of one owner
  int v = 1;
  CHECK(defer_action(s, 3, act, &v, sizeof v, false, 1), "queue: an action");
  a[0].i = 7;
  CHECK(defer_notify(s, 3, DC_NOTE, EV_SPAWN, a, 1, 5, -1, 0, nullptr, 0, 1), "queue: a notification");
  v = 2;
  defer_action(s, 3, act, &v, sizeof v, false, 1);
  Deferred d;
  int kinds[3] = {-1, -1, -1};
  for (int i = 0; i < 3 && defer_peek(m, s, 3, 1, &d); i++) {
    kinds[i] = d.cls == DC_ACTION ? (int)*(int*)d.payload : 100 + (int)d.args[0].i;
    defer_pop(s, 3, d.order);
  }
  CHECK(kinds[0] == 1 && kinds[1] == 107 && kinds[2] == 2 && s.nqueued.load() == 0, "queue: one order for both kinds");
  CHECK(!defer_peek(m, s, 3, 1, &d) && !defer_peek(m, s, 4, 1, &d), "queue: empty, other owners empty");
  CHECK(!defer_action(s, 17, act, &v, 4, false, 1) && !defer_action(s, -1, act, &v, 4, false, 1) &&
            !defer_action(s, 0, act, &v, kDeferPayload + 1, false, 1),
        "queue: bad owner or payload refused");

  // action cap: 256 per owner, then refused (fn not called)
  int ok = 0;
  for (int i = 0; i < kDeferCap + 5; i++) ok += defer_action(s, 0, act, &i, sizeof i, false, 1);
  CHECK(ok == kDeferCap && s.refused == 5 && g_released == 0, "queue: 256 actions per owner, then refused");
  CHECK(defer_action(s, 1, act, &v, 4, false, 1), "queue: another owner has its own 256");
  g_released = 0;
  int n = defer_clear(m, s, 0);
  CHECK(n == kDeferCap && g_released == kDeferCap && s.nqueued.load() == 1, "queue: clear one owner releases its actions");
  defer_clear(m, s);
  CHECK(s.nqueued.load() == 0 && g_released == kDeferCap + 1, "queue: clear all");

  // eviction classes (v0.10)
  for (int i = 0; i < kNotifyCap; i++) {
    a[0].i = i;
    defer_notify(s, 2, i == 0 ? DC_NOTE : DC_LOSSY, EV_FRAME, a, 1, 0, -1, 0, nullptr, 0, 1);
  }
  CHECK(defer_notify(s, 2, DC_LOSSY, EV_FRAME, a, 1, 0, -1, 0, nullptr, 0, 1) && s.evicted == 1,
        "evict: a lossy one evicts the oldest lossy");
  defer_peek(m, s, 2, 1, &d);
  CHECK(d.cls == DC_NOTE && d.args[0].i == 0, "evict: the plain one stays first");
  defer_clear(m, s);
  s.evicted = 0;
  for (int i = 0; i < kNotifyCap; i++) defer_notify(s, 2, DC_NOTE, EV_SPAWN, a, 1, 0, -1, 0, nullptr, 0, 1);
  CHECK(!defer_notify(s, 2, DC_LOSSY, EV_FRAME, a, 1, 0, -1, 0, nullptr, 0, 1) && s.dropped == 1,
        "evict: a lossy one never evicts a plain one (it is dropped)");
  CHECK(defer_notify(s, 2, DC_KEEP, EV_DEATH, a, 1, 0, -1, 0, nullptr, 0, 1) && s.evicted == 1,
        "evict: a keep one evicts the oldest plain one");
  CHECK(defer_notify(s, 2, DC_NOTE, EV_SPAWN, a, 1, 0, -1, 0, nullptr, 0, 1) && s.evicted == 2,
        "evict: a plain one evicts the oldest plain one");
  defer_clear(m, s);
  for (int i = 0; i < kNotifyCap; i++) defer_notify(s, 2, DC_KEEP, EV_DEATH, a, 1, 0, -1, 0, nullptr, 0, 1);
  CHECK(!defer_notify(s, 2, DC_KEEP, EV_DEATH, a, 1, 0, -1, 0, nullptr, 0, 1) &&
            !defer_notify(s, 2, DC_NOTE, EV_SPAWN, a, 1, 0, -1, 0, nullptr, 0, 1),
        "evict: keep ones are never evicted (a full queue of them refuses)");
  defer_clear(m, s);

  // a Lua entry's pending actions: never drained; kept or discarded at the entry's end
  g_released = g_ran = 0;
  v = 9;
  defer_action(s, 0, act, &v, 4, true, 1);
  CHECK(!defer_peek(m, s, 0, 1, &d) && s.npending == 1, "pending: not drained while its entry runs");
  defer_settle(m, s, true);
  CHECK(defer_peek(m, s, 0, 1, &d) && s.npending == 0, "pending: kept when the entry ends cleanly");
  defer_clear(m, s);
  g_released = 0;
  for (int i = 0; i < 40; i++) defer_action(s, i % 3, act, &i, 4, true, 1);
  defer_action(s, 1, act, &v, 4, false, 1);
  defer_settle(m, s, false);
  CHECK(g_released == 40 && s.npending == 0 && s.nqueued.load() == 1, "pending: discarded (and released) on a stop");
  defer_clear(m, s);

  // another stage's entries are dropped at the peek
  g_released = 0;
  s.dropped = 0;
  defer_action(s, 0, act, &v, 4, false, 1);
  a[0].i = 1;
  defer_notify(s, 0, DC_NOTE, EV_SPAWN, a, 1, 0, -1, 0, nullptr, 0, 1);
  CHECK(!defer_peek(m, s, 0, 2, &d) && g_released == 1 && s.nqueued.load() == 0 && s.dropped == 2,
        "stage: a stale stage's entries go (actions released)");
  defer_free(m, s);
  CHECK(!s.act[0].q && !s.note[2].q, "free: rings freed");
}

// --- in the event driver ------------------------------------------------------------------------------------------------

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
static lua_Integer gint(LoadedMod* m, const char* name) {
  lua_getglobal(m->lua->L, name);
  lua_Integer v = lua_tointeger(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static int gbool(LoadedMod* m, const char* name) {   // -1 nil, 0 false, 1 true
  lua_getglobal(m->lua->L, name);
  int v = lua_isnil(m->lua->L, -1) ? -1 : lua_toboolean(m->lua->L, -1);
  lua_pop(m->lua->L, 1);
  return v;
}
static void gset(LoadedMod* m, const char* name, lua_Integer v) {
  lua_pushinteger(m->lua->L, v);
  lua_setglobal(m->lua->L, name);
}
static int32_t wi(LoadedMod* m, const char* fn) {
  IM3Function f = nullptr;
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK) return INT32_MIN;
  int32_t r = 0;
  const void* rv[1] = {&r};
  if (m3_GetRetCount(f) == 1) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}

// qact(owner, value): a test action queued from Lua (pending while the entry runs, as an API action will be)
static int l_qact(lua_State* L) {
  LuaMod* lm = lm_of(L);
  int owner = (int)luaL_checkinteger(L, 1), v = (int)luaL_checkinteger(L, 2);
  lua_pushboolean(L, defer_action(lm->mod->defer, owner, act, &v, sizeof v, lm->active, g_stage_gen.load()));
  return 1;
}

static const char kLua[] = R"(
  frames, pframes, spawns_all, spawns_enemy = 0, 0, 0, 0
  hod.on('frame', function(p, d)
    frames = frames + 1
    def_g = hod.deferred()
    if act_owner then qact(act_owner, act_val or 0) act_owner = nil end
    if act_err then qact(0, 99) error('boom') end
  end)
  hod.on('frame', function(p)
    pframes = pframes + 1
    def_p = hod.deferred()
    def_own = hod.deferred(p)
    if first and first ~= p then def_other = hod.deferred(first) end
    first = first or p
  end, {filter = {player = true}})
  hod.on('spawn', function(h) spawns_all = spawns_all + 1 end)
  hod.on('spawn', function(h) spawns_enemy = spawns_enemy + 1 end, {filter = {kind = 'enemy'}})
  def_load = hod.deferred()
)";

static void upd(uint32_t g, int32_t i) { ev_player_update(1.0 / 60, g, i); }
static void frame2() {
  ev_frame_mark();
  upd(0x1000, 0);
  upd(0x2000, 1);
}

static void test_driver() {
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\deferred_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  std::string a = mod_dir("da"), b = mod_dir("dw");
  write_text(a + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(a + "\\main.lua", kLua);
  FILE* f = fopen("out\\defmod.wasm", "rb");
  std::vector<uint8_t> w(65536);
  size_t n = f ? fread(w.data(), 1, w.size(), f) : 0;
  if (f) fclose(f);
  CHECK(n > 0, "driver: out\\defmod.wasm");
  write_file(b + "\\dw.wasm", w.data(), n);
  write_text(b + "\\behaviour.txt", "api 1\nwasm dw\n");
  CHECK(run("da,dw") == 2, "driver: both mods load");
  LoadedMod* ma = find("da");
  LoadedMod* mb = find("dw");
  if (!ma || !mb || !ma->lua || mb->nwasm != 1) return;
  lua_register(ma->lua->L, "qact", l_qact);
  CHECK(gbool(ma, "def_load") == 1, "deferred: true at load");
  CHECK(wi(mb, "def_now") == 1 && wi(mb, "def_bad") == 1, "deferred (WASM): outside an update, and a bad handle");

  ev_stage_start();
  frame2();
  CHECK(gint(ma, "frames") == 1 && gint(ma, "pframes") == 2 && wi(mb, "frames") == 1, "driver: a normal frame");
  CHECK(gbool(ma, "def_g") == 1 && wi(mb, "def_frame") == 1, "deferred: true in a global handler (Lua, WASM)");
  CHECK(gbool(ma, "def_p") == 0 && gbool(ma, "def_own") == 0 && gbool(ma, "def_other") == 1,
        "deferred: false in the player's own update (itself or no object), true for another player");

  // busy locks: the handlers are queued, then delivered at their owner's next drain
  ma->mod.lock.owner.store(1);
  mb->mod.lock.owner.store(1);
  frame2();
  ma->mod.lock.owner.store(0);
  mb->mod.lock.owner.store(0);
  CHECK(gint(ma, "frames") == 1 && gint(ma, "pframes") == 2 && wi(mb, "frames") == 1, "busy: nothing ran");
  CHECK(ma->mod.defer.nqueued.load() == 3 && mb->mod.defer.nqueued.load() == 1,
        "busy: queued (global + 2 players; WASM global)");
  frame2();
  CHECK(gint(ma, "frames") == 3 && wi(mb, "frames") == 3, "busy: the global frame delivered at the global drain");
  CHECK(gint(ma, "pframes") == 6, "busy: each player's frame delivered at its own drain (filtered handlers only)");
  CHECK(ma->mod.defer.nqueued.load() == 0 && mb->mod.defer.nqueued.load() == 0, "busy: queues empty");

  // a still-busy lock at the drain leaves the entry queued (in order)
  ma->mod.lock.owner.store(1);
  frame2();
  frame2();
  ma->mod.lock.owner.store(0);
  CHECK(gint(ma, "frames") == 3 && ma->mod.defer.nqueued.load() == 6, "busy: kept while the lock stays busy");
  frame2();
  CHECK(gint(ma, "frames") == 6 && gint(ma, "pframes") == 12, "busy: all delivered once free");

  // object events: a queued spawn keeps its kind filter
  ma->mod.lock.owner.store(1);
  ev_obj_spawn(0x5000, K_ENEMY);
  ev_obj_spawn(0x6000, K_SHOT);
  frame2();
  ma->mod.lock.owner.store(0);
  CHECK(gint(ma, "spawns_all") == 0, "spawn: queued while busy");
  frame2();
  CHECK(gint(ma, "spawns_all") == 2 && gint(ma, "spawns_enemy") == 1, "spawn: delivered with its kind filter");

  // menus: the menu frame point drains the global queue (WASM handler queued while busy)
  mb->mod.lock.owner.store(1);
  ev_menu(MS_EQUIP, -1);
  mb->mod.lock.owner.store(0);
  CHECK(wi(mb, "menus") == 0, "menu: queued while busy");
  ev_menu(MS_EQUIP, -1);
  CHECK(wi(mb, "menus") == 2, "menu: the queued one delivered at the next menu frame point, then the new one");

  // actions: queued in a global handler for player 0, run at the end of player 0's update with no mod lock held
  g_ran = g_released = 0;
  gset(ma, "act_owner", 0);
  gset(ma, "act_val", 41);
  ev_frame_mark();
  upd(0x1000, 0);
  CHECK(g_ran == 1 && g_last_owner == 0 && g_last_val == 41 && g_lock_free && g_in_update,
        "action: run at the owner's drain (its update, no mod lock)");
  upd(0x2000, 1);
  gset(ma, "act_owner", kOwnerGlobal);
  gset(ma, "act_val", 42);
  frame2();
  CHECK(g_ran == 2 && g_last_owner == kOwnerGlobal && g_last_val == 42 && g_lock_free && !g_in_update,
        "action: a global one at the global drain");
  gset(ma, "act_owner", 1);
  gset(ma, "act_val", 43);
  ev_frame_mark();
  upd(0x1000, 0);
  CHECK(g_ran == 2, "action: another player's waits for that player's update");
  upd(0x2000, 1);
  CHECK(g_ran == 3 && g_last_owner == 1 && g_last_val == 43, "action: run at player 1's drain");

  // stage_end drops what is left (released) and logs it
  gset(ma, "act_owner", 5);
  frame2();
  CHECK(g_ran == 3 && ma->mod.defer.nqueued.load() == 1, "stage: an action for an absent player waits");
  ev_stage_end();
  CHECK(g_released == 1 && ma->mod.defer.nqueued.load() == 0 && logged("deferred queues this stage: 1 left"),
        "stage: stage_end drops (and releases) it, logged");

  // a stopped entry's actions are discarded, never run
  ev_stage_start();
  gset(ma, "act_err", 1);
  frame2();
  CHECK(g_ran == 3 && g_released == 2 && ma->mod.off.load(), "stop: the failed entry's action released, not run");
  ev_stage_end();
  reset();
}

int main() {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  test_queue();
  test_driver();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
