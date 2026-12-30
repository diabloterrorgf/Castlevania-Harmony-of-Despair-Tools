// Step 5 of script values: items and characters in hod.store and hod.shared, and the calls that came with it:
// hod.stage_uuid, {shot = "<name>"}, hod.text without a store (test_bh_values_calls.inc includes this).
static const char kStoreUuidLine[] = "uuid bbbbbbbb111122223333444444444444\n";
static void store_on(LoadedMod* m) {   // (as after the store event, with nothing on the disk)
  g_store.on = true, g_store.late_off = false, g_store.lock_state = 1;
  if (m->mod.store) m->mod.store->ready = true, m->mod.store->status = SS_OK;
}
static std::string store_raw(LoadedMod* m, const char* key) {
  char b[2048];
  const uint32_t n = store_copy_value(m->mod, key, strlen(key), b, sizeof b);
  return n <= sizeof b ? std::string(b, n) : "";
}
static void store_run(LoadedMod* m, const char* lua) {
  if (luaL_dostring(m->lua->L, lua)) CHECK(false, (std::string("store script: ") + lua_tostring(m->lua->L, -1)).c_str());
  lua_settop(m->lua->L, 0);
}
static bool f_stage_uuid(uint8_t*, char out[37]) { return snprintf(out, 37, "dddddddd-0000-0000-0000-000000000042"), true; }
static bool f_shot_of(uint8_t*, uint32_t slot, const char* module, uint32_t* category, uint32_t* id) {
  if (!strcmp(module, "dll/shot/dllshotmine.dll")) return !slot && (*category = 11, *id = 0x80000007u, true);
  return slot == 0x87A00000u && !module[0] && (*category = 11, *id = 0x4068, true);
}
static int t_shot_table(lua_State* L) {   // (as hod.spawn_shot)
  lua_item_table(L, 1, "fn", "kind", "id", true, false, true);
  return 1;
}
static void test_values_store() {
  players_reset();
  const std::string d = mod_dir("vstore"), o = mod_dir("vstore1");
  write_text(d + "\\behaviour.txt", std::string("api 2\n") + kStoreUuidLine + "lua main\ndata items\n");
  write_text(d + "\\items.json", own_items());
  write_text(d + "\\main.lua", kT);
  write_text(o + "\\behaviour.txt", "api 1\nuuid cccccccc111122223333444444444444\nlua main\n");
  write_text(o + "\\main.lua", kT);
  CHECK(run2("vstore,vstore1") == 2, "store: both mods load");
  LoadedMod *m = find("vstore"), *old = find("vstore1");
  if (!m || !m->lua || !m->mod.store || !old || !old->lua || !old->mod.store) return (void)printf("%s\n", g_log.c_str());
  const bool was_on = g_store.on;
  const int was_lock = g_store.lock_state;
  store_on(m), store_on(old);
  store_run(m, R"LUA(
conf, hero, gone = hod.item("game:weapon/confodere"), hod.character("cccccccc-0000-0000-0000-000000000777"), hod.item("game:weapon/zz")
local s = hod.store
T("an item", s.set("item", conf) == true and s.get("item") == conf)
T("a character", s.set("who", hero) == true and s.get("who") == hero)
T("an extension item", s.set("far", hod.item("far")) == true and s.get("far") == hod.item("far"))
T("in a list", s.set("list", {conf, gone, 5, "text"}) == true)
T("in a table", s.set("bag", {best = conf, other = gone, n = 2}) == true)
local l = s.get("list")
T("a list back", l[1] == conf and l[2] == gone and l[3] == 5 and l[4] == "text" and #l == 4)
T("a table back", s.get("bag").best == conf and s.get("bag").n == 2)
T("one result when all is there", select("#", s.get("bag")) == 1 and select("#", s.get("item")) == 1)
local ok, why = s.set("bad", "hoditem:mine")
T("a string of the mod's own with the word", ok == false and why:find("can't begin with", 1, true) ~= nil and s.get("bad") == nil)
T("in a table too", s.set("bad", {"hodchar:" .. hero.uuid}) == false)
T("words like it are fine", s.set("like", "hoditems") == true and s.get("like") == "hoditems" and s.set("like2", "Hoditem:x") == true)
ok, why = s.set("bad", hod.character("cccccccc-0000-0000-0000-000000000777").uuid)
T("a UUID as text stays text", ok == true and s.get("bad") == hero.uuid)
local h = hod.shared
h.set("item", conf) h.set("t", {a = hero, b = gone, 7})
T("shared: a value", h.get("item") == conf)
T("shared: in a table", h.get("t").a == hero and h.get("t").b == gone and h.get("t")[1] == 7)
h.set("word", "hoditem:mine")
T("shared: any string", h.get("word") == "hoditem:mine")
E("shared: no value as a key", "table keys are strings or integers", h.set, "k", {[conf] = 1})
)LUA");
  script_results(m, "store", 16);
  const std::string I = "\"hoditem:aaaaaaaa-0000-0000-0000-000000000042\"", Z = "\"hoditem:aaaaaaaa-0000-0000-0000-000000000043\"";
  CHECK(store_raw(m, "item") == I && store_raw(m, "who") == "\"hodchar:cccccccc-0000-0000-0000-000000000777\"", "store: the text is the UUID");
  CHECK(store_raw(m, "list") == "[" + I + "," + Z + ",5,\"text\"]" && store_raw(m, "bag") == "{\"best\":" + I + ",\"n\":2,\"other\":" + Z + "}",
        "store: a list's and a table's text");

  // a start with other numbers, and one without zz's package
  g_item_moved[0x42] = 0x44, g_item_gone.insert(0x43);
  store_run(m, R"LUA(
local s = hod.store
moved = hod.item("game:weapon/confodere")
T("another number, the same item", moved ~= conf and s.get("item") == moved)
s.set("zz", "x")
local l, why = s.get("list")
T("a list with one that isn't installed", l[1] == moved and l[2] == nil and l[3] == 5 and l[4] == "text" and why == "not installed")
local b, w2 = s.get("bag")
T("a table with one", b.best == moved and b.other == nil and b.n == 2 and w2 == "not installed")
)LUA");
  StoreText* t = stext_new(Z.data(), (uint32_t)Z.size());
  const char* why = nullptr;
  CHECK(t && store_put(m->mod, "lost", 4, t, &why), "store: a value of a mod that is off, as the file has it");
  store_run(m, "local v, why = hod.store.get('lost') T('alone: nil and why', v == nil and why == 'not installed')");
  CHECK(store_raw(m, "lost") == Z && store_raw(m, "list").find(Z) != std::string::npos, "store: reading leaves the stored text");
  g_item_gone.clear();
  store_run(m, "T('on again: there again', hod.store.get('lost') == hod.item('game:weapon/zz') and select('#', hod.store.get('list')) == 1)");
  g_item_moved.clear();
  script_results(m, "store, another start", 5);

  store_run(old, R"LUA(
local s = hod.store
T("api 1: any string", s.set("a", "hoditem:aaaaaaaa-0000-0000-0000-000000000042") == true)
T("api 1: a string back", s.get("a") == "hoditem:aaaaaaaa-0000-0000-0000-000000000042" and select("#", s.get("a")) == 1)
T("api 1: no stage_uuid", hod.stage_uuid == nil)
)LUA");
  script_results(old, "store", 3);

  const char good[] = "{\"a\":\"hoditem:aaaaaaaa-0000-0000-0000-000000000042\",\"hoditem:k\":\"x\\\"\"}";
  CHECK(store_values_ok(good, sizeof good - 1), "store wasm: a whole value, and a key with the word");
  auto bad = [](const char* s) { return !store_values_ok(s, strlen(s)); };
  CHECK(bad("\"hoditem:x\"") && bad("[1,\"hodchar:\"]") && bad("\"hoditem:AAAAAAAA-0000-0000-0000-000000000042\"") && !bad("\"x\\\\\"") &&
            !bad("5") && !bad("\"\""),
        "store wasm: half a value and an upper case one are refused");

  // hod.stage_uuid and the mod's own shots
  store_run(m, "T('no stage: nil', hod.stage_uuid() == nil)");
  bhfork::g_stage_uuid = &f_stage_uuid, bhfork::g_shot_of = &f_shot_of;
  EnemyDecl& s0 = *g_enemy_decls.at(0);
  EnemyDecl& s1 = *g_enemy_decls.at(1);
  const int was = g_nenemy_decls;
  s0 = {}, s1 = {};
  snprintf(s0.id, sizeof s0.id, "bolt"), s0.mod = m->mod.index, s0.slot = 0x87A00000u, s0.shot = true;
  snprintf(s1.id, sizeof s1.id, "unloaded"), s1.mod = m->mod.index, s1.slot = 0x87B00000u, s1.shot = true;
  g_nenemy_decls = 2;
  uint32_t category = 0, id = 0;
  ThreadState* ts0 = ts();
  uint8_t* base0 = ts0->game_base;
  static uint8_t page[64];
  ts0->game_base = page;
  CHECK(own_shot_named(m->mod, "bolt", 4, &category, &id) == 1 && category == 11 && id == 0x4068, "shot: the module's own key");
  CHECK(own_shot_named(m->mod, "unloaded", 8, &category, &id) == -1 && own_shot_named(m->mod, "nope", 4, &category, &id) == 0 &&
            own_shot_named(old->mod, "bolt", 4, &category, &id) == 0,
        "shot: not loaded, no such name, another mod's");
  s1.slot = 0, snprintf(s1.module, sizeof s1.module, "dll/shot/dllshotmine.dll");
  CHECK(own_shot_named(m->mod, "unloaded", 8, &category, &id) == 1 && id == 0x80000007u, "shot: a module line's, by its file");
  s1 = {};
  snprintf(s1.id, sizeof s1.id, "unloaded"), s1.mod = m->mod.index, s1.slot = 0x87B00000u, s1.shot = true;
  lua_register(m->lua->L, "STABLE", t_shot_table), lua_register(m->lua->L, "NTABLE", t_item_table);
  store_run(m, R"LUA(
T("the stage's UUID", hod.stage_uuid() == "dddddddd-0000-0000-0000-000000000042")
local mine = {shot = "bolt", x = 3}
local t = STABLE(mine)
T("a shot by name", t.kind == 11 and t.id == 0x4068 and t.x == 3 and t.shot == nil and mine.shot == "bolt" and mine.kind == nil)
T("an item still", STABLE({item = "far"}).id == 101)
E("no such shot", "the mod has no shot named \"nope\"", STABLE, {shot = "nope"})
E("not loaded", "the game doesn't have the shot \"unloaded\" now", STABLE, {shot = "unloaded"})
E("no string", "shot is the name of one of the mod's own shots, not a number", STABLE, {shot = 5})
E("shot and item", "no item beside it", STABLE, {shot = "bolt", item = "far"})
E("shot and id", "no id beside it", STABLE, {shot = "bolt", id = 5})
E("a call that makes no shot", "item (a value or a name) is needed", NTABLE, {shot = "bolt"})
)LUA");
  script_results(m, "shots", 10);
  ts0->game_base = base0;
  g_nenemy_decls = was, s0 = {}, s1 = {};
  CHECK(!m->mod.off.load() && !old->mod.off.load(), "store: the mods are still on");
  g_store.on = was_on, g_store.lock_state = was_lock;
  bhfork::g_shot_of = nullptr;

  // a mod_uuid line alone: texts without a store
  g_text_key_id = &f_text_key_id;
  menu_mod("vuuid", "api 2\nmod_uuid bbbbbbbb111122223333444444444444\n", R"LUA(
T("hod.text without a store", hod.text("help.ring") ~= nil)
T("the store is off", hod.store.status() == "off" and hod.store.ready() == false)
)LUA");
  CHECK(run2("vuuid") == 1, "mod_uuid: the mod loads");
  if (LoadedMod* n = find("vuuid"); n && n->lua) script_results(n, "mod_uuid", 2);
  menu_mod("vuuid2", "api 2\nmod_uuid bbbb\n", "");
  CHECK(run2("vuuid2") == 0 && has("mod_uuid <32 lower-case hex digits>, once"), "mod_uuid: another form is refused");

  g_menu_uuid = kStoreUuidLine;
  values_wasm("store", "store: 36 1 1 1 1 1 1 0 1", false);
  CHECK(menu_label(MI_TEXT, 1451) == "'from wasm'", "item_text_str: the row");
  values_wasm("shared-number", "hod.shared_set_value: the value is an item, a character or a text, not a number", true);
  values_wasm("text-str-item", "hod.item_text_str: an item is a value of the import item, not a number", true);
  g_menu_uuid = "";
  g_text_key_id = nullptr, bhfork::g_stage_uuid = nullptr;
}
