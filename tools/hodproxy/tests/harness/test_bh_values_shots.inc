// The mod's own shots by name (T-recomp-fork-enemy-slots step 6.3): {shot = "<name>"} and the import shot for a module line,
// whose id is a key above 0xFFFF, in enemy_shot, preload_shot, spawn_shot and the preload lines; the WebAssembly value at a
// declaration past 16 bits; names of two mods; what no script can reach (test_bh_values_calls.inc includes this).
static std::map<std::string, std::pair<uint32_t, uint32_t>> g_shot_keys;   // module path -> category, key ("": the slot line's)
static bool f_shot_key(uint8_t* base, uint32_t slot, const char* module, uint32_t* category, uint32_t* id) {
  auto it = g_shot_keys.find(module);
  return base == g_fake_base && !slot == !!module[0] && it != g_shot_keys.end() && (*category = it->second.first, *id = it->second.second, true);
}
static const char kShotLines[] =
    "enemy bat module dll/enemy/dll_vbat.dll instead\npreload bat shot far\n"
    "shot near module dll/shot/dllshotnear.dll beside\nshot slotted 87A00000 beside\n"
    "shot far module dll/shot/dllshotfar.dll beside\nshot gone module dll/shot/dllshotgone.dll beside\n"
    "shot soul module dll/shot/dllshotsoul.dll beside\n";
static void shots_stand(int decl) {   // (an enemy of declaration 0 and a shot of declaration `decl`)
  for (auto& e : g_e) e = {0x40009000, -1, {}, 0, 0, 0, 0};
  g_e[0] = {0x40001000, 0, {}, 0, 0, 0, 0};
  double f0[EF_COUNT] = {300, 400, 0, 0, 1, 50, 60, 1, 90, 210, 0};
  memcpy(g_e[0].f, f0, sizeof f0);
  g_s[0] = {0x50001000, decl, {11, 12, 3, 4, 0, (double)g_e[0].guest}, 0, 0, 0, 0};
  g_s[1] = {0x50002000, -1, {}, 0, 0, 0, 0};
  g_shot_reqs.clear(), g_spawns.clear(), g_preloads.clear();
}
static void shots_think(int decl) {
  GameScope scope(&g_ctx_tag, g_fake_base);
  ev_enemy_think(g_e[0].guest, 0, 1.0 / 60);
  ev_shot_think(g_s[0].guest, decl, 1.0 / 60);
}
static bool shot_req(size_t i, uint32_t category, uint32_t id) {
  return i < g_shot_reqs.size() && g_shot_reqs[i].r.category == category && g_shot_reqs[i].r.id == id;
}
static bool asked_for(uint32_t category, uint32_t id) {
  return std::count(g_preloads.begin(), g_preloads.end(), std::make_pair(category, id)) == 1;
}
// Moves the mod's shot line `name` to declaration `to`, as if so many lines came before it: every element below is there, empty
static bool shot_moved(const Mod& m, const char* name, int to) {
  const int from = own_shot_decl(m, name, strlen(name));
  if (from < 0) return false;
  for (int i = 0; i <= to; i++)
    if (!g_enemy_decls.at((size_t)i)) return false;
  for (int i = g_nenemy_decls; i < to; i++) g_enemy_decls.at((size_t)i)->mod = 0xFFFF;
  *g_enemy_decls.at((size_t)to) = g_enemy_decls[from];
  g_enemy_decls.at((size_t)from)->mod = 0xFFFF;
  g_nenemy_decls = to + 1;
  return true;
}
static LoadedMod* shots_wasm(const char* x) {
  const std::string id = std::string("vw") + x, d = mod_dir(id.c_str());
  write_text(d + "\\behaviour.txt", std::string("api 2\nwasm main\ndata items\n") + kShotLines);
  write_text(d + "\\items.json", own_items((std::string("\"case-") + x + "\": {\"type\": 4, \"index\": 500, \"id\": 1051},\n").c_str()));
  write_text(d + "\\main.wasm", read_text("out/values.wasm"));
  g_log.clear();
  CHECK(run2(id.c_str()) == 1, (id + ": the mod loads").c_str());
  return find(id.c_str());
}
static const char kShotsLua[] = R"LUA(
hod.on("think", function(e)
  T("enemy_shot: a module line's", hod.enemy_shot(e, {shot = "near", x = 5}) == true)
  T("enemy_shot: a slot line's", hod.enemy_shot(e, {shot = "slotted"}) == true)
  T("enemy_shot: the game's own", hod.enemy_shot(e, {id = 0x4068}) == true)
  T("enemy_shot: another category", hod.enemy_shot(e, {shot = "soul"}) == true)
  E("enemy_shot: not loaded", "the game doesn't have the shot \"gone\" now", hod.enemy_shot, e, {shot = "gone"})
  E("enemy_shot: no such shot", "the mod has no shot named \"nope\"", hod.enemy_shot, e, {shot = "nope"})
  E("enemy_shot: an enemy's name", "the mod has no shot named \"bat\"", hod.enemy_shot, e, {shot = "bat"})
  E("enemy_shot: -1", "id must be a whole number 0..0xFFFF", hod.enemy_shot, e, {id = -1})
  E("enemy_shot: a key as a number", "id must be a whole number 0..0xFFFF", hod.enemy_shot, e, {id = 0x80000001})
  E("enemy_shot: 32 bits of -1", "id must be a whole number 0..0xFFFF", hod.enemy_shot, e, {id = 0xFFFFFFFF})
  T("preload_shot: a shot", hod.preload_shot{shot = "near"} == true and hod.preload_shot{shot = "near"} == true)
  T("preload_shot: an item in a table", hod.preload_shot{item = "far"} == true)
  E("preload_shot: not loaded", "the game doesn't have the shot \"gone\" now", hod.preload_shot, {shot = "gone"})
  E("preload_shot: both", "no item beside it", hod.preload_shot, {shot = "near", item = "far"})
  E("preload_shot: a number", "the table takes shot or item alone", hod.preload_shot, {category = 11, id = 5})
  E("preload_shot: nothing", "item (a value or a name) is needed", hod.preload_shot, {})
end)
hod.on("shot_think", function(s)
  T("spawn_shot: a key of category 11", hod.spawn_shot(s, {shot = "near", x = 1, y = 2}) ~= nil)
  T("spawn_shot: a slot line's", hod.spawn_shot(s, {shot = "slotted"}) ~= nil)
  E("spawn_shot: a skill's shot", "name the item, not the shot ({item =", hod.spawn_shot, s, {shot = "soul"})
end)
)LUA";
static void test_values_shots() {
  players_reset();
  g_game.enemy_decl = &mock_enemy_decl, g_game.enemy_field = &mock_enemy_field, g_game.enemy_op = &mock_enemy_op;
  g_game.enemy_shot = &mock_enemy_shot, g_game.shot_decl = &mock_shot_decl, g_game.shot_field = &mock_shot_field;
  g_game.shot_op = &mock_shot_op, g_game.spawn_shot = &mock_spawn_shot;
  g_game.shot_preload = &mock_shot_preload, g_game.stage_name = &mock_stage_name;
  bhfork::g_shot_of = &f_shot_key;
  g_shot_keys = {{"dll/shot/dllshotnear.dll", {11, 0x80000001u}}, {"dll/shot/dllshotfar.dll", {11, 0xFFFF7FFFu}},
                 {"dll/shot/dllshotsoul.dll", {0, 0x80000003u}}, {"dll/shot/dllshotother.dll", {11, 0x80000004u}}, {"", {8, 26}}};
  const std::string d = mod_dir("vshots"), o = mod_dir("vshots2");
  write_text(d + "\\behaviour.txt", std::string("api 2\nlua main\ndata items\n") + kShotLines);
  write_text(d + "\\items.json", own_items());
  write_text(d + "\\main.lua", std::string(kT) + kShotsLua);
  write_text(o + "\\behaviour.txt", "api 2\nlua main\nshot near module dll/shot/dllshotother.dll beside\n");
  write_text(o + "\\main.lua", std::string(kT) + R"LUA(
hod.on("shot_think", function(s) T("another mod's shot of that name", hod.spawn_shot(s, {shot = "near"}) ~= nil) end)
)LUA");
  CHECK(run2("vshots,vshots2") == 2 && g_nenemy_decls == 7, "shots: two mods with a shot of one name load");
  LoadedMod *m = find("vshots"), *m2 = find("vshots2");
  if (!m || !m->lua || !m2 || !m2->lua || g_nenemy_decls != 7) return (void)printf("%s\n", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  shots_stand(1);
  shots_think(1);
  script_results(m, "shots by name", 19);
  CHECK(g_shot_reqs.size() == 4 && shot_req(0, 11, 0x80000001u) && shot_req(1, 8, 26) && shot_req(2, 11, 0x4068) && shot_req(3, 0, 0x80000003u),
        "enemy_shot: the whole 32 bits of a key in the request");
  CHECK(g_preloads.size() == 2 && asked_for(11, 0x80000001u) && asked_for(3, 101), "preload_shot: the key, once a stage; the item");
  CHECK(g_spawns.size() == 2 && g_spawns[0].r.kind == 11 && g_spawns[0].r.id == 0x80000001u && g_spawns[1].r.kind == 8 && g_spawns[1].r.id == 26,
        "spawn_shot: the key; a slot line's as ever");
  shots_stand(6);
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_shot_think(g_s[0].guest, 6, 1.0 / 60);
  }
  script_results(m2, "shots by name, the other mod", 1);
  CHECK(g_spawns.size() == 1 && g_spawns[0].r.id == 0x80000004u, "shots: each mod's name is its own shot");
  // a value of WebAssembly: whose it is
  uint32_t category = 0, id = 0;
  ThreadState* t = ts();
  uint8_t* base0 = t->game_base;
  t->game_base = g_fake_base;
  auto value = [&](const Mod& of, uint32_t decl) { return own_shot_value(of, bhfork::wasm_of_own_shot(decl), &category, &id); };
  CHECK(value(m->mod, 1) == 1 && id == 0x80000001u && value(m2->mod, 6) == 1 && id == 0x80000004u, "shot value: the mod's own");
  CHECK(!value(m2->mod, 1) && !value(m->mod, 6) && !value(m->mod, 0) && !value(m->mod, 7) && !value(m->mod, 0xFFFFFF) && value(m->mod, 4) == -1,
        "shot value: another mod's, an enemy line's, none's: refused; not loaded now");
  CHECK(own_shot_value(m2->mod, bhfork::wasm_of_shot(8, 26), &category, &id) == 1 && category == 8 && id == 26, "shot value: the old form");
  t->game_base = base0;
  CHECK(bhfork::wasm_of_own_shot(0x1000000) == 0 && bhfork::wasm_is_shot(bhfork::wasm_of_own_shot(0)) && !bhfork::wasm_is_item(0x51000000) &&
            !bhfork::wasm_is_char(0x51000000) && !bhfork::wasm_is_shot(0x52000000) && !bhfork::wasm_is_shot(0x500C0000),
        "shot value: its tag is no other value's");
  ev_stage_end();

  // declaration 70,000: past 16 bits, from Lua and from WebAssembly
  const int kFar = 70000;
  CHECK(shot_moved(m->mod, "near", kFar), "shots: declaration 70,000");
  g_log.clear();
  ev_stage_enter(); ev_stage_start();
  shots_stand(kFar);
  shots_think(kFar);
  CHECK(shot_req(0, 11, 0x80000001u) && g_spawns.size() == 2 && g_spawns[0].r.id == 0x80000001u, "shots: Lua names declaration 70,000");
  ev_stage_end();

  LoadedMod* w = shots_wasm("shots");
  if (!w || !shot_moved(w->mod, "far", kFar)) return (void)printf("%s\n", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  shots_stand(kFar);
  shots_think(kFar), shots_think(kFar);
  char want[160];
  snprintf(want, sizeof want, "think: %u 1 %u 0 0 1 1 1 1", 0x51000000u | (uint32_t)kFar, (unsigned)bhfork::wasm_of_shot(8, 26));
  CHECK(has(want) && has("shot: 1") && !w->mod.off.load(), want);
  if (!has(want)) printf("%s\n", g_log.c_str());
  CHECK(g_shot_reqs.size() == 6 && shot_req(0, 11, 0xFFFF7FFFu) && shot_req(1, 8, 26) && shot_req(2, 11, 77) && shot_req(3, 11, 0xFFFF7FFFu) &&
            g_spawns.size() == 2 && g_spawns[0].r.kind == 11 && g_spawns[0].r.id == 0xFFFF7FFFu && asked_for(11, 0xFFFF7FFFu),
        "shots wasm: the key reaches the game's calls");
  // a value held while the game no longer has the shot: each call answers "not done", the mod stays on
  g_shot_keys.erase("dll/shot/dllshotfar.dll");
  shots_stand(kFar);
  g_log.clear();
  {
    GameScope scope(&g_ctx_tag, g_fake_base);
    ev_enemy_think(g_e[0].guest, 0, 1.0 / 60);
  }
  snprintf(want, sizeof want, "think: 0 0 %u 0 0 0 1 -1 1", (unsigned)bhfork::wasm_of_shot(8, 26));
  CHECK(has(want) && !w->mod.off.load() && g_shot_reqs.size() == 2 && g_preloads.empty(), want);
  if (!has(want)) printf("%s\n", g_log.c_str());
  ev_stage_end();
  const struct {
    const char *x, *why;
  } bad[] = {{"shot-enemy", "hod.enemy_shot: the shot is not one of this mod's"}, {"shot-past", "hod.enemy_shot: the shot is not one of this mod's"},
             {"shot-key", "hod.enemy_shot: id must be 0..0xFFFF"}, {"shot-none", "hod.enemy_shot: id must be 0..0xFFFF"},
             {"shot-soul", "hod.spawn_shot: the game looks up a skill's shot by its item"}};
  for (auto& b : bad) {
    LoadedMod* n = shots_wasm(b.x);
    if (!n) continue;
    ev_stage_enter(); ev_stage_start();
    shots_stand(1);
    shots_think(1);
    CHECK(n->mod.off.load() && has(b.why) && g_shot_reqs.empty() && g_spawns.empty(), (std::string("shots wasm ") + b.x + ": " + b.why).c_str());
    if (!has(b.why)) printf("%s\n", g_log.c_str());
    ev_stage_end();
  }
  bhfork::g_shot_of = nullptr;
  g_nenemy_decls = 0;
}
